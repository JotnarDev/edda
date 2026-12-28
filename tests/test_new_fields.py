"""Composer, conductor, performer, comment, ISRC, BPM and rating, in every format."""
from pathlib import Path

import mutagen
import pytest
from mutagen.flac import FLAC
from mutagen.id3 import COMM, ID3, POPM

from conftest import MUSIC, reindex
from edda import formats, tags

EXT = ["mp3", "flac", "m4a", "ogg", "opus", "wav", "aiff", "dsf", "wv", "ape", "wma"]
FIXTURES = Path(__file__).parent / "fixtures"
ALBUM = "Artist N/Album"
NEW = {"composer": "Bach; Gould", "conductor": "Kleiber", "performer": "Glenn Gould (piano); Ann", "comment": "A; B",
       "isrc": "USRC17607839", "bpm": "120", "rating": "4"}


def make(ext):
    f = MUSIC / ALBUM / f"01 - Song.{ext}"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes((FIXTURES / f"silence.{ext}").read_bytes())
    reindex()
    return f


def read(client):
    return client.get("/api/album", params={"path": ALBUM}).json()["tracks"][0]["tags"]


def save(client, f, changes):
    r = client.post("/api/save", json={"album": ALBUM, "changes": [{"file": str(f.relative_to(MUSIC)), "tags": changes}]}).json()
    assert not r["errors"], r
    return r["history_id"]


def undo(client, hid):
    assert client.post(f"/api/undo/{hid}").status_code == 200


@pytest.mark.parametrize("ext", EXT)
def test_written_read_and_undone(client, ext):
    f = make(ext)
    hid = save(client, f, NEW)
    got = read(client)
    assert {k: got.get(k) for k in NEW} == NEW
    assert tags.values(formats.open_file(f), "composer") == ["Bach", "Gould"]
    assert tags.values(formats.open_file(f), "comment") == ["A; B"]
    undo(client, hid)
    assert not set(NEW) & set(read(client))


def test_an_mp3_rating_from_another_program_comes_back_exactly(client):
    f = make("mp3")
    id3 = ID3(f)
    id3.add(POPM(email="player@example.org", rating=150, count=7))
    id3.save(f)
    assert read(client)["rating"] == "3 (150)"
    hid = save(client, f, {"rating": "5"})
    (p,) = ID3(f).getall("POPM")
    assert (p.email, p.rating, p.count) == ("player@example.org", 255, 7)
    undo(client, hid)
    assert ID3(f)["POPM:player@example.org"].rating == 150


def test_removing_a_rating_keeps_the_play_count(client):
    f = make("mp3")
    id3 = ID3(f)
    id3.add(POPM(email="x", rating=196, count=3))
    id3.save(f)
    save(client, f, {"rating": ""})
    assert ID3(f)["POPM:x"].count == 3 and "rating" not in read(client)


def test_other_mp3_comments_are_left_alone(client):
    f = make("mp3")
    id3 = ID3(f)
    id3.add(COMM(encoding=3, lang="eng", desc="iTunNORM", text="0000"))
    id3.save(f)
    hid = save(client, f, {"comment": "mine"})
    assert ID3(f)["COMM:iTunNORM:eng"].text == ["0000"] and read(client)["comment"] == "mine"
    undo(client, hid)
    assert ID3(f)["COMM:iTunNORM:eng"].text == ["0000"] and "comment" not in read(client)


def test_vorbis_ratings_are_on_a_hundred(client):
    f = make("flac")
    save(client, f, {"rating": "3"})
    assert FLAC(f)["rating"] == ["60"]
    m = mutagen.File(f)
    m["rating"] = "85"
    m.save()
    assert read(client)["rating"] == "4 (85)"


def test_a_rating_out_of_range_is_refused(client):
    f = make("flac")
    r = client.post("/api/save", json={"album": ALBUM, "changes": [{"file": str(f.relative_to(MUSIC)), "tags": {"rating": "9"}}]})
    assert "rating" in r.json()["errors"][0]
