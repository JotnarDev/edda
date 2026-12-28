"""Genres in any script are told apart, and keep the colour and image they had."""
import json

import mutagen
import pytest

from conftest import DATA, MUSIC, reindex
from edda import genres

SONG = "Artist A/Album Two/01 - Only.flac"


def tag(*values):
    m = mutagen.File(MUSIC / SONG, easy=True)
    m["genre"] = list(values)
    m.save()
    reindex()


@pytest.mark.parametrize("a, b", [("Rock", "Rock ロック"), ("Поп", "Поп 2 й"), ("J-Pop がき", "J-Pop かき")])
def test_different_genres_have_different_keys(a, b):
    assert genres.key(a) != genres.key(b)


def test_spellings_of_one_genre_still_share_a_key():
    assert genres.key("Hip-Hop") == genres.key("hip hop") == "hiphop"
    assert genres.key("R&B") == "rb" and genres.key("Música") == "musica"
    assert genres.key(genres.key("Rock ロック")) == genres.key("Rock ロック")


def test_colour_and_image_follow_the_new_key(client):
    tag("Black Metal ø")
    d = DATA / "genres"
    d.mkdir(parents=True, exist_ok=True)
    (d / "genres.json").write_text(json.dumps({"blackmetal": {"colour": "#123456"}}))
    (d / "blackmetal.jpg").write_bytes(b"image")
    (g,) = [g for g in client.get("/api/genres").json()["genres"] if g["name"] == "Black Metal ø"]
    assert g["colour"] == "#123456" and g["image"] and (d / f"{g['key']}.jpg").read_bytes() == b"image"


def test_the_genre_that_still_owns_the_old_key_keeps_its_colour(client):
    tag("Rock ロック")  # "Artist A/Album One" already says "Rock"
    d = DATA / "genres"
    d.mkdir(parents=True, exist_ok=True)
    (d / "genres.json").write_text(json.dumps({"rock": {"colour": "#123456"}}))
    colours = {g["name"]: g["colour"] for g in client.get("/api/genres").json()["genres"]}
    assert colours["Rock"] == "#123456" and colours["Rock ロック"] != "#123456"


def test_turning_mosaics_into_cards_keeps_a_colour_being_moved(client):
    tag("Black Metal ø")
    d = DATA / "genres"
    d.mkdir(parents=True, exist_ok=True)
    (d / "genres.json").write_text(json.dumps({"blackmetal": {"colour": "#123456", "source": "covers"}}))
    (d / "blackmetal.jpg").write_bytes(b"image")
    assert client.post("/api/genres/cards").json() == {"removed": 1}
    (g,) = [g for g in client.get("/api/genres").json()["genres"] if g["name"] == "Black Metal ø"]
    assert g["colour"] == "#123456" and not g["image"]
