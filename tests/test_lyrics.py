"""Lyrics sidecar files (.lrc/.txt), LRCLIB, instrumental marks, translations."""
import json

from conftest import JOB_CACHE, MUSIC, reindex
from edda import lyrics
from edda.skald import api as skald

ONE = "Artist A/Album One"
MP3_1 = f"{ONE}/01 - First.mp3"
LRC_1 = MUSIC / ONE / "01 - First.lrc"
TXT_1 = MUSIC / ONE / "01 - First.txt"
ES_1 = MUSIC / ONE / "01 - First.es.lrc"
SYNCED = "[00:01.00]Hello\n[00:02.50]World\n"
GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent"


def gemini_answer(text: str) -> dict:
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


def test_synced_then_plain_then_undo(client):
    r = client.post("/api/lyrics", json={"file": MP3_1, "text": SYNCED})
    assert r.json() == {"state": "synced", "kind": "synced"}
    assert LRC_1.read_text() == SYNCED

    r = client.post("/api/lyrics", json={"file": MP3_1, "text": "Just words"})
    assert r.json()["kind"] == "plain"
    assert TXT_1.read_text() == "Just words\n"
    assert not LRC_1.exists()  # moved away, or Navidrome would keep showing it

    hid = client.get("/api/history").json()[0]["id"]
    client.post(f"/api/undo/{hid}")
    assert LRC_1.read_text() == SYNCED
    assert not TXT_1.exists()


def test_remove_lyrics(client):
    LRC_1.write_text(SYNCED)
    r = client.post("/api/lyrics", json={"file": MP3_1, "remove": True})
    assert r.json() == {"state": "", "kind": None}
    assert not LRC_1.exists()
    assert client.post("/api/lyrics", json={"file": MP3_1, "text": "  "}).status_code == 400


def test_instrumental_mark(client):
    r = client.post("/api/lyrics", json={"file": MP3_1, "instrumental": True})
    assert r.json()["state"] == "instrumental"
    text = LRC_1.read_text()
    assert lyrics.INSTRUMENTAL_MARK in text
    assert any(line in text for line in lyrics.INSTRUMENTAL_LINES)


def test_get_lyrics_reports_files_and_meta(client):
    LRC_1.write_text(SYNCED)
    body = client.get("/api/lyrics", params={"file": MP3_1}).json()
    assert body["synced"] == SYNCED and body["plain"] is None and body["state"] == "synced"
    assert body["meta"] == {"artist": "Artist A", "title": "First", "album": "Album One", "duration": 1}


def test_nightly_job_cache_marks_instrumentals(client):
    JOB_CACHE.write_text(json.dumps({MP3_1: {"status": "instrumental"}}))
    body = client.get("/api/lyrics", params={"file": MP3_1}).json()
    assert body["state"] == "instrumental" and body["job"] == "instrumental"


def test_missing_job_cache_is_fine(client):
    assert not JOB_CACHE.exists()
    assert client.get("/api/lyrics", params={"file": MP3_1}).json()["job"] is None


def test_index_counts_lyrics(client):
    LRC_1.write_text(SYNCED)
    ES_1.write_text("[00:01.00]Hola\n")
    reindex()
    a = next(a for a in client.get("/api/albums").json()["albums"] if a["path"] == ONE)
    assert a["ly"] == {"synced": 1, "plain": 0, "instrumental": 0, "none": 1, "tr": 1}


def test_fetch_album_from_lrclib(client, no_network):
    def lrclib(request):
        title = request.url.params.get("track_name")
        if title == "First":
            return httpx_response(200, {"syncedLyrics": SYNCED, "duration": 1})
        return httpx_response(200, {"instrumental": True, "duration": 1})

    no_network.get("https://lrclib.net/api/get").mock(side_effect=lrclib)
    r = client.post("/api/lyrics/fetch-album", json={"album": ONE})
    assert r.status_code == 200
    stats = r.json()
    assert stats["synced"] == 1 and stats["instrumental"] == 1 and stats["errors"] == []
    assert LRC_1.read_text() == SYNCED
    assert client.get("/api/history").json()[0]["lyrics"] == 2


def test_fetch_album_falls_back_to_search(client, no_network):
    no_network.get("https://lrclib.net/api/get").respond(404)
    no_network.get("https://lrclib.net/api/search").respond(200, json=[
        {"duration": 60, "syncedLyrics": "[00:01.00]Too long"},
        {"duration": 2, "plainLyrics": "Close enough"},
    ])
    stats = client.post("/api/lyrics/fetch-album", json={"album": ONE}).json()
    assert stats["plain"] == 2
    assert TXT_1.read_text() == "Close enough\n"


def test_lyrics_search_sorts_by_duration(client, no_network):
    no_network.get("https://lrclib.net/api/search").respond(200, json=[
        {"id": 1, "duration": 99, "syncedLyrics": "x"},
        {"id": 2, "duration": 1, "plainLyrics": "y"},
        {"id": 3, "duration": 1, "syncedLyrics": "z"},
    ])
    res = client.get("/api/lyrics/search", params={"file": MP3_1}).json()
    assert [r["id"] for r in res["results"]] == [3, 2, 1]


def test_upgrade_old_instrumental_placeholders(client):
    LRC_1.write_text("[au: instrumental]\n")
    assert client.post("/api/lyrics/upgrade-instrumentals").json() == {"upgraded": 1}
    assert lyrics.INSTRUMENTAL_MARK in LRC_1.read_text()


def test_translation_with_ai_keeps_timestamps(client, no_network):
    LRC_1.write_text("[ar:Artist A]\n" + SYNCED)
    no_network.post(GEMINI).respond(200, json=gemini_answer(json.dumps({"lines": ["Hola", "Mundo"]})))
    r = client.post("/api/translation", json={"file": MP3_1, "ai": True})
    assert r.status_code == 200, r.text
    assert ES_1.read_text() == "[re:Music Tags translation es]\n[00:01.00]Hola\n[00:02.50]Mundo\n"
    body = r.json()
    assert body["same"] is False and body["source"] == "synced"


def test_translation_already_in_spanish(client, no_network):
    LRC_1.write_text(SYNCED)
    no_network.post(GEMINI).respond(200, json=gemini_answer('{"same": true}'))
    r = client.post("/api/translation", json={"file": MP3_1, "ai": True})
    assert r.json()["same"] is True


def test_translation_with_wrong_line_count_fails(client, no_network):
    LRC_1.write_text(SYNCED)
    no_network.post(GEMINI).respond(200, json=gemini_answer('{"lines": ["solo una"]}'))
    assert client.post("/api/translation", json={"file": MP3_1, "ai": True}).status_code == 502
    assert not ES_1.exists()


def test_manual_translation_and_remove(client):
    LRC_1.write_text(SYNCED)
    client.post("/api/translation", json={"file": MP3_1, "text": "[00:01.00]Hola"})
    assert ES_1.exists()
    client.post("/api/translation", json={"file": MP3_1, "remove": True})
    assert not ES_1.exists()
    assert LRC_1.exists()  # removing the translation leaves the lyrics alone


def test_skald_translation_by_path_and_by_names(client):
    ES_1.write_text("[re:Music Tags translation es]\n[00:01.00]Hola\n[00:02.50]Mundo\n")
    by_path = client.get("/api/skald/translation", params={"path": MP3_1}).json()
    assert by_path["synced"] is True
    assert by_path["lines"] == [{"start": 1000, "text": "Hola"}, {"start": 2500, "text": "Mundo"}]
    by_names = client.get("/api/skald/translation",
                          params={"artist": "Artist A", "album": "Album One", "title": "First"}).json()
    assert by_names["file"] == MP3_1
    assert client.get("/api/skald/translation", params={"path": f"{ONE}/02 - Second.mp3"}).status_code == 404


def test_parse_lrc_handles_several_stamps_per_line():
    assert skald.parse_lrc("[00:01.5][00:03.25]Echo\n[ti:x]\n") == [
        {"start": 1500, "text": "Echo"}, {"start": 3250, "text": "Echo"}]


def httpx_response(status, payload):
    import httpx
    return httpx.Response(status, json=payload)
