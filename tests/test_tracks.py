"""The per-song index of the table view and the filters saved from it."""
import os
import time

from conftest import MUSIC
from edda.library import build_index

ALBUM = "Artist A/Album One"
ONE = f"{ALBUM}/01 - First.mp3"


def table(client):
    r = client.get("/api/tracks")
    assert r.status_code == 200, r.text
    d = r.json()
    return d, {row[0]: dict(zip(d["columns"], row, strict=True)) for row in d["rows"]}


def test_one_row_per_song(client):
    build_index()
    d, rows = table(client)
    assert d["pending"] == 0 and len(rows) == 6
    one = rows[ONE]
    assert (one["folder"], one["title"], one["genre"], one["format"]) == (ALBUM, "First", "Rock", "MP3")
    assert one["rate"] > 0 and one["bits"] is None
    assert rows["Artist A/Album Two/01 - Only.flac"]["bits"] == 16


def test_rows_follow_a_save_and_new_lyrics(client):
    build_index()
    table(client)
    assert client.post("/api/save", json={"album": ALBUM, "changes": [{"file": ONE, "tags": {"composer": "Bach"}}]}).status_code == 200
    assert table(client)[1][ONE]["composer"] == "Bach"
    (MUSIC / ONE).with_suffix(".lrc").write_text("[00:01.00]a\n")
    later = time.time() + 5  # the folder date is kept in whole seconds
    os.utime((MUSIC / ONE).parent, (later, later))
    build_index(full=False)
    assert table(client)[1][ONE]["lyrics"] == "synced"


def test_saved_filters(client):
    assert client.get("/api/filters").json() == {"filters": []}
    mine = [{"name": "Jazz hi-res", "filter": {"format": ["FLAC"], "from": 1950}}]
    assert client.put("/api/filters", json={"filters": mine}).status_code == 200
    assert client.get("/api/filters").json() == {"filters": mine}
    assert client.put("/api/filters", json={"filters": [{"name": "", "filter": {}}]}).status_code == 422
