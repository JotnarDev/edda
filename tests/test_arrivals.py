"""New arrivals: first-seen dates, and processing (tidy, sure MusicBrainz match, cover, lyrics, organize)."""
import json
import shutil
import threading
import time

from conftest import DATA, FIXTURES, MUSIC, image_bytes, tags_of
from edda import arrivals, library

MB = "https://musicbrainz.org/ws/2"
ONE = "Artist A/Album One"
AID = "aaaaaaaa-0000-0000-0000-000000000001"


def seen():
    return json.loads((DATA / "arrivals.json").read_text())


def search_hit(id_="rel-1", title="Album One", tracks=2, score=100):
    return {"releases": [{"id": id_, "title": title, "date": "2001-05-02", "status": "Official", "score": score,
                          "artist-credit": [{"name": "Artist A", "artist": {"id": AID, "name": "Artist A"}}],
                          "media": [{"format": "CD", "track-count": tracks}], "release-group": {"primary-type": "Album"}}]}


def release_detail(id_="rel-1", titles=("First", "Second"), front=True):
    ac = [{"name": "Artist A", "joinphrase": "", "artist": {"id": AID, "name": "Artist A", "sort-name": "A, Artist"}}]
    return {"id": id_, "title": "Album One", "date": "2001-05-02", "country": "NO", "artist-credit": ac,
            "release-group": {"id": "rg-1", "primary-type": "Album", "first-release-date": "2001-05-02", "genres": []},
            "label-info": [{"label": {"name": "Label"}, "catalog-number": "CAT1"}], "genres": [],
            "cover-art-archive": {"front": front},
            "media": [{"position": 1, "format": "CD", "track-count": len(titles), "tracks": [
                {"id": f"t{i}", "position": i + 1, "title": t, "length": 1000, "recording": {"id": f"rec{i}"}}
                for i, t in enumerate(titles)]}]}


def mock_world(net, titles=("First", "Second"), hit=None):
    net.get("https://itunes.apple.com/search").respond(200, json={"results": []})
    net.get("https://api.deezer.com/search/album").respond(200, json={"data": []})
    net.get(f"{MB}/release").respond(200, json=hit or search_hit())
    net.get(f"{MB}/release/rel-1").respond(200, json=release_detail(titles=titles))
    net.get("https://coverartarchive.org/release/rel-1/front-1200").respond(200, content=image_bytes(), headers={"content-type": "image/jpeg"})
    net.get("https://lrclib.net/api/get").respond(200, json={"syncedLyrics": "[00:01.00]la", "instrumental": False})


def test_first_index_dates_existing_albums_and_new_ones_get_now(client):
    first = seen()
    assert set(first) == {a["path"] for a in library._index["albums"]}
    assert all(v["seen"] <= time.time() for v in first.values())
    new = MUSIC / "Artist C/Fresh"
    new.mkdir(parents=True)
    shutil.copy(FIXTURES / "silence.mp3", new / "01.mp3")
    library.build_index(full=False)
    assert seen()["Artist C/Fresh"]["seen"] >= int(time.time()) - 5
    albums = client.get("/api/arrivals").json()["albums"]
    assert "Artist C/Fresh" in [a["path"] for a in albums]
    assert albums[0]["seen"] >= albums[-1]["seen"]  # newest first


def test_process_matches_surely_adds_cover_and_lyrics(client, no_network):
    mock_world(no_network)
    arrivals.run([ONE], organize=False)
    log = arrivals._job["log"][0]
    assert "matched on MusicBrainz + cover" in log and "lyrics for 2 song(s)" in log, log
    assert next(a for a in library._index["albums"] if a["path"] == ONE)["ly"]["synced"] == 2
    t = tags_of(f"{ONE}/01 - First.mp3")
    assert t["musicbrainz_albumid"] == ["rel-1"] and t["musicbrainz_trackid"] == ["rec0"]
    assert t["title"] == ["First"] and t["album"] == ["Album One"]  # names are left alone
    assert t["organization"] == ["Label"]
    assert (MUSIC / ONE / "01 - First.lrc").exists()
    hist = [json.loads(x)["what"] for x in (DATA / "history.jsonl").read_text().splitlines()]
    assert "New arrival: MusicBrainz" in hist and "fetched from LRCLIB" in hist
    assert seen()[ONE]["processed"]


def test_prefers_the_pressing_with_the_files_date_and_keeps_that_date(client, no_network):
    cassette = search_hit()["releases"][0] | {"id": "tape", "date": "1997-06-16", "media": [{"format": "Cassette", "track-count": 2}]}
    cd = search_hit()["releases"][0] | {"media": [{"format": "CD", "track-count": 2}], "score": 95}
    mock_world(no_network, hit={"releases": [cassette, cd]})
    arrivals.run([ONE], organize=False)
    t = tags_of(f"{ONE}/01 - First.mp3")
    assert t["musicbrainz_albumid"] == ["rel-1"] and t["date"] == ["2001-05-02"]


def test_unsure_match_writes_nothing_from_musicbrainz(client, no_network):
    mock_world(no_network, titles=("Something", "Else Entirely"))
    arrivals.run([ONE], organize=False)
    assert "not matched (the track titles do not match" in arrivals._job["log"][0]
    assert "musicbrainz_albumid" not in tags_of(f"{ONE}/01 - First.mp3")
    no_network.get(f"{MB}/release").respond(200, json=search_hit(title="Another Album"))
    arrivals.run([ONE], organize=False)
    assert "no release with the same title" in arrivals._job["log"][0]


def test_tidy_runs_first_and_organize_keeps_the_arrival_date(client, no_network):
    no_network.get(f"{MB}/release").respond(200, json={"releases": []})
    no_network.get("https://lrclib.net/api/get").respond(404)
    no_network.get("https://lrclib.net/api/search").respond(200, json=[])
    bag = "Artist B/Mixed Bag"
    before = seen()[bag]["seen"]
    client.post("/api/settings", json={"values": {"rename_template": "{albumartist}/{album} ({year})/{track} {title}"}})
    arrivals.run([bag], organize=True)
    log = arrivals._job["log"][0]
    assert "tidied" in log and "moved to Artist B/Mixed Bag (2010)" in log, log
    assert tags_of("Artist B/Mixed Bag (2010)/03 Vorbis.ogg")["album"] == ["Mixed Bag"]
    assert seen()["Artist B/Mixed Bag (2010)"]["seen"] == before


def test_api_runs_in_background_and_marks_done(client, no_network, monkeypatch):
    calls = []
    monkeypatch.setattr(arrivals, "run", lambda albums, organize: calls.append((albums, organize)))
    assert client.post("/api/arrivals/process", json={"albums": [ONE], "organize": True}).status_code == 200
    for t in threading.enumerate():
        if t is not threading.current_thread() and t.daemon:
            t.join(timeout=2)
    assert calls == [([ONE], True)]
    assert client.post("/api/arrivals/process", json={"albums": ["../etc"]}).status_code == 400
    assert client.post("/api/arrivals/done", json={"albums": [ONE]}).status_code == 200
    assert next(a for a in client.get("/api/arrivals").json()["albums"] if a["path"] == ONE)["done"] is True
