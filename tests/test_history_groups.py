"""History grouped by album and action, its before and after, and undoing a whole group."""
from conftest import MUSIC, tags_of

ALBUM = "Artist A/Album One"
ONE, TWO = f"{ALBUM}/01 - First.mp3", f"{ALBUM}/02 - Second.mp3"


def lyrics(client, file, text):
    r = client.post("/api/lyrics", json={"file": file, "text": text})
    assert r.status_code == 200, r.text


def title(client, value):
    r = client.post("/api/save", json={"album": ALBUM, "changes": [{"file": ONE, "tags": {"title": value}}]})
    assert r.status_code == 200, r.text


def grouped(client, **params):
    return client.get("/api/history", params={"grouped": 1, **params}).json()


def lrc(file):
    return (MUSIC / file).with_suffix(".lrc")


def test_songs_saved_one_by_one_are_one_line(client):
    lyrics(client, ONE, "[00:01.00]a")
    lyrics(client, TWO, "[00:01.00]b")
    title(client, "New")
    items = grouped(client)
    assert [(h["kind"], h["lyrics"], len(h["ids"])) for h in items] == [("album", 0, 1), ("lyrics", 2, 2)]
    assert len(client.get("/api/history").json()) == 3  # without grouping, as before


def test_a_group_is_not_cut_by_the_page_size(client):
    title(client, "New")
    for i in range(5):
        lyrics(client, ONE, f"[00:01.00]{i}")
    first = grouped(client, limit=1)
    assert len(first[0]["ids"]) == 5
    assert [h["kind"] for h in grouped(client, limit=1, before=first[0]["ids"][-1])] == ["album"]


def test_before_and_after_of_a_group(client):
    title(client, "One")
    title(client, "Two")
    ids = ",".join(grouped(client)[0]["ids"])
    got = client.get("/api/history/changes", params={"ids": ids}).json()
    assert got["changes"] == [{"file": ONE, "field": "title", "before": "First", "after": "Two"}]


def test_before_and_after_of_lyrics(client):
    lyrics(client, ONE, "[00:01.00]old")
    lyrics(client, ONE, "[00:01.00]new")
    newest = client.get("/api/history").json()[0]["id"]
    [c] = client.get("/api/history/changes", params={"ids": newest}).json()["changes"]
    assert (c["field"], c["before"].strip(), c["after"].strip()) == ("lyrics", "[00:01.00]old", "[00:01.00]new")


def test_undo_a_group_that_touched_the_same_file_twice(client):
    title(client, "One")
    title(client, "Two")
    r = client.post("/api/undo-group", json={"ids": grouped(client)[0]["ids"]})
    assert r.status_code == 200, r.text
    assert r.json()["done"] == 2
    assert tags_of(ONE)["title"] == ["First"]
    assert grouped(client)[0]["undone"] is True


def test_undo_a_group_of_lyrics(client):
    lyrics(client, ONE, "[00:01.00]a")
    lyrics(client, TWO, "[00:01.00]b")
    assert client.post("/api/undo-group", json={"ids": grouped(client)[0]["ids"]}).status_code == 200
    assert not lrc(ONE).exists() and not lrc(TWO).exists()


def test_a_newer_change_outside_the_group_blocks_all_of_it(client):
    lyrics(client, ONE, "[00:01.00]a")
    lyrics(client, TWO, "[00:01.00]b")
    old = grouped(client)[0]["ids"]
    title(client, "New")
    lyrics(client, ONE, "[00:01.00]newer")
    r = client.post("/api/undo-group", json={"ids": old})
    assert r.status_code == 409
    assert lrc(TWO).exists()  # not even the part nothing was in the way of
