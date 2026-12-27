"""ReplayGain, duplicate albums, low-quality covers and AcoustID, each with its undo where it writes."""
import shutil
import subprocess

import httpx
import mutagen
import pytest

from conftest import MUSIC, image_bytes, reindex
from edda import acoustid, config, covers, replaygain

ALBUM = "Artist B/Mixed Bag"
ONE, COPY = "Artist A/Album One", "Artist A/Album One (copy)"


def history(client):
    return client.get("/api/history").json()


def fake_rsgain(args, **kw):
    """The table rsgain prints: one row per file in the order given, then the album."""
    rows = ["Filename\tLoudness (LUFS)\tGain (dB)\tPeak"]
    rows += [f"f{i}\t-20.00\t{i}.50\t0.500000\t-6.0\tSample\tN" for i, _ in enumerate(args[4:])]
    rows.append("Album\t-19.00\t9.25\t0.750000\t-2.5\tSample\tN")
    return subprocess.CompletedProcess(args, 0, "\n".join(rows) + "\n", "")


@pytest.mark.parametrize("name", ["a.m4a", "b.opus", "c.ogg", "../../Artist A/Album Two/01 - Only.flac",
                                  "../../Artist A/Album One/01 - First.mp3"])
def test_gain_tags_are_written_and_removed_in_every_format(name):
    f = (MUSIC / ALBUM / name).resolve()
    empty = dict.fromkeys(replaygain.KEYS)
    assert replaygain.read_gain(f) == empty
    values = {k: f"{i}.00 dB" for i, k in enumerate(replaygain.KEYS)}
    replaygain.write_gain(f, values)
    assert replaygain.read_gain(f) == values
    assert mutagen.File(f, easy=True).tags["title"]  # nothing else is lost
    replaygain.write_gain(f, empty)
    assert replaygain.read_gain(f) == empty


def test_replaygain_an_album_and_undo_it(client, monkeypatch):
    monkeypatch.setattr(replaygain.subprocess, "run", fake_rsgain)
    f = MUSIC / ALBUM / "a.m4a"
    old = {**dict.fromkeys(replaygain.KEYS), "replaygain_track_gain": "-1.00 dB"}
    replaygain.write_gain(f, old)
    assert replaygain.gain_album(ALBUM) == "ReplayGain written to 3 file(s)"
    assert replaygain.read_gain(f) == {"replaygain_track_gain": "0.50 dB", "replaygain_track_peak": "0.500000",
                                       "replaygain_album_gain": "9.25 dB", "replaygain_album_peak": "0.750000"}
    assert replaygain.gain_album(ALBUM) == "already has ReplayGain"
    entry = history(client)[0]
    assert entry["kind"] == "replaygain" and entry["files"] == 3
    assert client.post(f"/api/undo/{entry['id']}").json() == {"restored": 3}
    assert replaygain.read_gain(f) == old


def test_replaygain_that_cannot_read_a_file_writes_nothing(client, monkeypatch):
    monkeypatch.setattr(replaygain.subprocess, "run",
                        lambda args, **kw: subprocess.CompletedProcess(args, 1, "", "broken file\n"))
    with pytest.raises(ValueError, match="broken file"):
        replaygain.gain_album(ALBUM)
    assert history(client) == []


def copy_of_album_one():
    shutil.copytree(MUSIC / ONE, MUSIC / COPY)
    reindex()


def paths(client):
    return {a["path"] for a in client.get("/api/albums").json()["albums"]}


def test_a_duplicate_is_set_aside_and_comes_back(client):
    assert client.get("/api/duplicates").json()["groups"] == []
    client.post("/api/save", json={"album": COPY.replace(" (copy)", ""), "changes": []})
    copy_of_album_one()
    saved = client.post("/api/save", json={"album": COPY, "changes": [
        {"file": f"{COPY}/01 - First.mp3", "tags": {"genre": "Metal"}}]}).json()["history_id"]
    group, = client.get("/api/duplicates").json()["groups"]
    assert {c["path"] for c in group["copies"]} == {ONE, COPY}
    assert client.post("/api/duplicates/remove", json={"keep": ONE, "remove": [COPY]}).json() == {"removed": [COPY]}
    assert COPY not in paths(client) and not (MUSIC / COPY).exists()
    assert client.get("/api/duplicates").json()["trash"]["files"] == 2
    reindex()
    assert paths(client) == {ONE, "Artist A/Album Two", ALBUM}  # the trash folder is not part of the library
    entry = history(client)[0]
    assert entry["kind"] == "duplicate" and entry["album"] == COPY
    assert client.post(f"/api/undo/{entry['id']}").status_code == 200
    assert COPY in paths(client) and client.get("/api/duplicates").json()["trash"]["files"] == 0
    assert client.post(f"/api/undo/{saved}").status_code == 200  # older changes of the copy still undo


def test_only_real_copies_can_be_set_aside(client):
    copy_of_album_one()
    for keep, remove in ((ONE, [ONE]), (ONE, ["Artist A/Album Two"]), (ONE, []), (ALBUM, [COPY])):
        assert client.post("/api/duplicates/remove", json={"keep": keep, "remove": remove}).status_code == 409
    assert (MUSIC / COPY).exists() and history(client) == []


def test_two_discs_of_one_release_are_not_duplicates(client):
    copy_of_album_one()
    for i, f in enumerate(sorted((MUSIC / COPY).iterdir())):
        m = mutagen.File(f, easy=True)
        m.tags["title"] = f"Other song {i}"
        m.save()
    reindex()
    assert client.get("/api/duplicates").json()["groups"] == []


def test_low_quality_covers_are_flagged(client):
    folder = MUSIC / "Artist A/Album Two"
    track = folder / "01 - Only.flac"
    (folder / "cover.jpg").write_bytes(image_bytes(size=(300, 300)))
    assert covers.cover_quality(track) == "small"
    (folder / "cover.jpg").write_bytes(image_bytes(size=(1200, 1200)))  # one flat colour: a few bytes
    assert covers.cover_quality(track) == "compressed"
    reindex()
    row = next(a for a in client.get("/api/dashboard").json()["artists"][0]["albums"] if a["album"] == "Album Two")
    assert row["cq"] == "compressed"
    assert covers.cover_quality(MUSIC / ONE / "01 - First.mp3") == ""  # no cover is another problem


def test_acoustid_ranks_the_releases_the_songs_are_on(client, no_network, monkeypatch):
    assert client.get("/api/acoustid", params={"album": ONE}).status_code == 400  # not set up
    monkeypatch.setattr(config, "ACOUSTID_KEY", "app-key")
    monkeypatch.setattr(config, "ACOUSTID_USER_KEY", "user-key")
    monkeypatch.setattr(acoustid, "available", lambda: True)
    monkeypatch.setattr(acoustid, "fingerprint", lambda f: {"duration": 180.4, "fingerprint": "AQAB"})
    album = {"id": "rel-album", "track_count": 2, "country": "CA", "date": {"year": 2001, "month": 5}}
    hits = {"id": "rel-hits", "title": "Greatest Hits", "track_count": 20}

    def answer(*releases):
        return httpx.Response(200, json={"status": "ok", "results": [{"score": 0.9, "recordings": [{
            "artists": [{"name": "Artist A"}],
            "releasegroups": [{"type": "Album", "title": "Album One", "releases": list(releases)}]}]}]})

    route = no_network.post(acoustid.URL).mock(side_effect=[answer(album, hits), answer(album)])
    first, second = client.get("/api/acoustid", params={"album": ONE}).json()
    assert first["id"] == "rel-album" and first["recognized"] == 2 and first["score"] == 100 and first["same_count"]
    assert (first["title"], first["artist"], first["date"]) == ("Album One", "Artist A", "2001-05")
    assert second["id"] == "rel-hits" and second["recognized"] == 1
    sent = route.calls[0].request
    assert sent.headers["acoustid-app-key"] == "app-key" and sent.headers["acoustid-user-key"] == "user-key"
    assert "app-key" not in str(sent.url) and b"duration=180" in sent.content


@pytest.mark.parametrize("response, status", [
    (httpx.Response(429, json={"status": "error"}), 503),
    (httpx.Response(400, json={"status": "error", "error": {"message": "invalid key"}}), 502),
    (httpx.Response(500, text="oops"), 503),
])
def test_acoustid_errors_are_told(client, no_network, monkeypatch, response, status):
    monkeypatch.setattr(acoustid, "available", lambda: True)
    monkeypatch.setattr(acoustid, "fingerprint", lambda f: {"duration": 180, "fingerprint": "AQAB"})
    no_network.post(acoustid.URL).mock(return_value=response)
    assert client.get("/api/acoustid", params={"album": ONE}).status_code == status


def test_the_interface_learns_the_version_and_build(client, monkeypatch):
    monkeypatch.setattr(config, "BUILD", "abc1234")
    cfg = client.get("/api/config").json()
    assert cfg["version"] and cfg["build"] == "abc1234"
