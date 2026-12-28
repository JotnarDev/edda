"""A slash is part of a genre's name, unless the setting says it separates two."""
import mutagen

from conftest import MUSIC, reindex, tags_of

SONG = "Artist A/Album Two/01 - Only.flac"


def tag(*values):
    m = mutagen.File(MUSIC / SONG, easy=True)
    m["genre"] = list(values)
    m.save()
    reindex()


def names(client):
    return {g["name"] for g in client.get("/api/genres").json()["genres"]}


def test_a_slash_is_part_of_the_name(client):
    tag("Pop/Rock")
    assert "Pop/Rock" in names(client) and "Pop" not in names(client)


def test_renaming_another_genre_leaves_it_whole(client):
    tag("Pop/Rock", "Doom")
    client.post("/api/genres/rename", json={"names": ["Doom"], "to": "Doom Metal"})
    assert tags_of(SONG)["genre"] == ["Pop/Rock", "Doom Metal"]


def test_splitting_on_slash_can_be_turned_on(client):
    tag("Pop/Rock")
    assert client.post("/api/settings", json={"values": {"genre_split_slash": True}}).status_code == 200
    assert {"Pop", "Rock"} <= names(client) and "Pop/Rock" not in names(client)
