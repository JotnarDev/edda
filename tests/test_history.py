"""The history log survives a half-written line."""
from conftest import tags_of
from edda.config import HISTORY

MP3 = "Artist A/Album One/01 - First.mp3"


def save(client, title):
    r = client.post("/api/save", json={"album": "Artist A/Album One", "changes": [{"file": MP3, "tags": {"title": title}}]})
    assert r.status_code == 200


def test_a_broken_line_does_not_break_history_or_undo(client):
    save(client, "One")
    broken = b'{"id": "x", "album": "caf\xc3'  # cut in the middle of a character, without a newline
    with HISTORY.open("ab") as h:
        h.write(broken)
    save(client, "Two")

    items = client.get("/api/history").json()
    assert len(items) == 2
    assert client.post(f"/api/undo/{items[0]['id']}").status_code == 200
    assert tags_of(MP3)["title"] == ["One"]
    assert broken in HISTORY.read_bytes().split(b"\n")  # kept, not thrown away


def test_skald_artist_cannot_leave_the_library(client):
    for name in ("..", ".", "Artist A/.."):
        assert client.get("/api/skald/artist", params={"name": name}).status_code == 404
    assert client.get("/api/skald/artist", params={"name": "artist a"}).json()["folder"] == "Artist A"
