"""Writing tags and covers, the history log, and undo."""
import json

from mutagen.flac import FLAC
from mutagen.id3 import ID3

from conftest import DATA, MUSIC, data_url, image_bytes, tags_of

ONE = "Artist A/Album One"
MP3_1 = f"{ONE}/01 - First.mp3"
MP3_2 = f"{ONE}/02 - Second.mp3"
FLAC_1 = "Artist A/Album Two/01 - Only.flac"


def history_lines():
    p = DATA / "history.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def save(client, album, changes, **extra):
    r = client.post("/api/save", json={"album": album, "changes": changes, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_save_writes_tags_and_logs_previous_values(client):
    res = save(client, ONE, [{"file": MP3_1, "tags": {"title": "Primero", "genre": "Rock; Metal"}}])
    assert res["written"] == 1 and res["errors"] == []
    t = tags_of(MP3_1)
    assert t["title"] == ["Primero"]
    assert t["genre"] == ["Rock", "Metal"]  # ";" splits genre and artist into several values
    (entry,) = history_lines()
    assert entry["id"] == res["history_id"]
    assert entry["files"] == [{"file": MP3_1, "before": {"title": ["First"], "genre": ["Rock"]}, "had_cover": None,
                               "after": {"title": ["Primero"], "genre": ["Rock", "Metal"]}}]


def test_empty_value_removes_the_tag(client):
    save(client, ONE, [{"file": MP3_1, "tags": {"genre": ""}}])
    assert "genre" not in tags_of(MP3_1)


def test_unknown_fields_are_ignored(client):
    save(client, ONE, [{"file": MP3_1, "tags": {"comment": "hello", "title": "X"}}])
    t = tags_of(MP3_1)
    assert t["title"] == ["X"]
    assert "comment" not in t


def test_save_updates_the_index(client):
    save(client, ONE, [{"file": MP3_1, "tags": {"album": "Renamed"}}, {"file": MP3_2, "tags": {"album": "Renamed"}}])
    a = next(a for a in client.get("/api/albums").json()["albums"] if a["path"] == ONE)
    assert a["album"] == "Renamed"


def test_undo_restores_tags_and_marks_the_entry(client):
    res = save(client, ONE, [{"file": MP3_1, "tags": {"title": "Primero", "genre": ""}}])
    r = client.post(f"/api/undo/{res['history_id']}")
    assert r.status_code == 200 and r.json()["restored"] == 1
    t = tags_of(MP3_1)
    assert t["title"] == ["First"]
    assert t["genre"] == ["Rock"]
    h = client.get("/api/history").json()
    assert h[0]["undone"] is True
    assert h[0]["files"] == 1


def test_undo_of_unknown_id_is_404(client):
    assert client.post("/api/undo/doesnotexist").status_code == 404


def test_history_can_be_filtered_by_album(client):
    save(client, ONE, [{"file": MP3_1, "tags": {"title": "A"}}])
    save(client, "Artist A/Album Two", [{"file": FLAC_1, "tags": {"title": "B"}}])
    assert len(client.get("/api/history").json()) == 2
    only = client.get("/api/history", params={"album": ONE}).json()
    assert [e["album"] for e in only] == [ONE]


def test_flac_tags_round_trip(client):
    res = save(client, "Artist A/Album Two", [{"file": FLAC_1, "tags": {"date": "2006", "musicbrainz_albumid": "x-1"}}])
    assert tags_of(FLAC_1)["date"] == ["2006"]
    client.post(f"/api/undo/{res['history_id']}")
    t = tags_of(FLAC_1)
    assert t["date"] == ["2005"]
    assert "musicbrainz_albumid" not in t


def test_uploaded_cover_goes_to_every_track_and_the_folder(client):
    raw = image_bytes(size=(800, 800))
    res = save(client, ONE, [{"file": MP3_1, "tags": {}}], cover_data=data_url(raw))
    assert res["written"] == 2  # the other track gets the cover too
    for f in (MP3_1, MP3_2):
        assert ID3(MUSIC / f).getall("APIC")
    # Album One had no folder image: none is created (only existing ones are replaced)
    assert not (MUSIC / ONE / "cover.jpg").exists()
    a = next(a for a in client.get("/api/albums").json()["albums"] if a["path"] == ONE)
    assert "no cover" not in a["problems"]


def test_cover_replaces_folder_image_and_undo_brings_it_back(client):
    folder = MUSIC / "Artist A/Album Two"
    old_folder_img = (folder / "cover.jpg").read_bytes()
    new = image_bytes(size=(700, 700), color=(10, 200, 10, 255))
    res = save(client, "Artist A/Album Two", [], cover_data=data_url(new))
    assert FLAC(MUSIC / FLAC_1).pictures
    assert (folder / "cover.jpg").read_bytes() != old_folder_img
    entry = history_lines()[-1]
    assert entry["folder"]["moved"] == ["cover.jpg"] and entry["folder"]["written"] == "cover.jpg"

    client.post(f"/api/undo/{res['history_id']}")
    assert (folder / "cover.jpg").read_bytes() == old_folder_img
    assert not FLAC(MUSIC / FLAC_1).pictures  # it had no embedded picture before


def test_undo_restores_the_previous_embedded_cover(client):
    first = image_bytes(size=(600, 600), color=(255, 0, 0, 255))
    save(client, ONE, [], cover_data=data_url(first))
    before = ID3(MUSIC / MP3_1).getall("APIC")[0].data
    res = save(client, ONE, [], cover_data=data_url(image_bytes(size=(600, 600), color=(0, 255, 0, 255))))
    assert ID3(MUSIC / MP3_1).getall("APIC")[0].data != before
    client.post(f"/api/undo/{res['history_id']}")
    assert ID3(MUSIC / MP3_1).getall("APIC")[0].data == before


def test_cover_from_url_is_downloaded(client, no_network):
    url = "https://coverartarchive.org/release/abc/front-1200"
    no_network.get(url).respond(200, content=image_bytes())
    res = save(client, ONE, [], cover_url=url)
    assert res["written"] == 2


def test_cover_from_caa_falls_back_to_smaller_sizes(client, no_network):
    big = "https://coverartarchive.org/release/abc/front-1200"
    no_network.get(big).respond(404)
    no_network.get(big.replace("front-1200", "front-500")).respond(200, content=image_bytes())
    assert save(client, ONE, [], cover_url=big)["written"] == 2


def test_bad_images_are_refused(client):
    for payload, msg in ((data_url(b"hello"), "not an image"), (data_url(image_bytes(size=(100, 100))), "too small")):
        r = client.post("/api/save", json={"album": ONE, "changes": [], "cover_data": payload})
        assert r.status_code == 400 and msg in r.json()["detail"]
    r = client.post("/api/save", json={"album": ONE, "changes": [], "cover_url": "ftp://x/y.jpg"})
    assert r.status_code == 400


def test_errors_on_one_file_do_not_stop_the_others(client):
    (MUSIC / ONE / "03 - Broken.mp3").write_bytes(b"garbage" * 50)
    res = save(client, ONE, [{"file": f"{ONE}/03 - Broken.mp3", "tags": {"title": "x"}},
                             {"file": MP3_1, "tags": {"title": "ok"}}])
    assert res["written"] == 1
    assert len(res["errors"]) == 1
    assert tags_of(MP3_1)["title"] == ["ok"]


def test_preview_and_caa_listing(client, no_network):
    no_network.get("https://example.com/a.png").respond(200, content=image_bytes(fmt="PNG"))
    r = client.get("/api/preview", params={"url": "https://example.com/a.png"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    no_network.get("https://coverartarchive.org/release/r1").respond(200, json={"images": [
        {"image": "https://caa/full.jpg", "types": ["Front"], "thumbnails": {"250": "https://caa/250.jpg", "1200": "https://caa/1200.jpg"}},
    ]})
    no_network.get("https://coverartarchive.org/release-group/g1").respond(404)
    out = client.get("/api/caa", params={"release": "r1", "group": "g1"}).json()
    assert out == [{"thumb": "https://caa/250.jpg", "full": "https://caa/1200.jpg", "types": "Front", "source": "release"}]
