"""Batch edit: regular expressions, letter case, one spelling of "feat." and copying a field to another."""
import pytest

from conftest import MUSIC, reindex, tags_of
from edda.formats import open_file

ONE = "Artist A/Album One"
FIRST, SECOND = f"{ONE}/01 - First.mp3", f"{ONE}/02 - Second.mp3"


def put(path, **tags):
    m = open_file(MUSIC / path)
    for k, v in tags.items():
        if v:
            m.tags[k] = v
        else:
            m.tags.pop(k, None)
    m.save()
    reindex()


def apply(client, ops, albums=(ONE,)):
    r = client.post("/api/batch/apply", json={"albums": list(albums), "ops": ops})
    assert r.status_code == 200, r.text
    return r.json()


def get(path, field):
    return "; ".join(tags_of(path).get(field, []))


def undo(client, res):
    for d in res["done"]:
        assert client.post(f"/api/undo/{d['history_id']}").status_code == 200


def test_regex_with_groups_and_undo(client):
    put(FIRST, title="01. First (Remaster)")
    res = apply(client, {"replace": [{"field": "title", "find": r"^(\d+)\.\s+(.*?)\s*\(remaster\)$", "to": r"\2 [\1]", "regex": True}]})
    assert get(FIRST, "title") == "First [01]"
    undo(client, res)
    assert get(FIRST, "title") == "01. First (Remaster)"


def test_regex_on_whole_values_of_a_list(client):
    put(FIRST, genre=["Alt Rock", "Metal"])
    apply(client, {"replace": [{"field": "genre", "find": r"alt[ -]?rock", "to": "Alternative Rock", "regex": True, "whole": True}]})
    assert tags_of(FIRST)["genre"] == ["Alternative Rock", "Metal"]


@pytest.mark.parametrize("find,to", [("(", "x"), ("(a)", r"\2")])
def test_a_bad_pattern_is_refused(client, find, to):
    put(FIRST, title="aaa")
    ops = {"replace": [{"field": "title", "find": find, "to": to, "regex": True}]}
    assert client.post("/api/batch/preview", json={"albums": [ONE], "ops": ops}).status_code == 400
    assert get(FIRST, "title") == "aaa"


def test_a_pattern_that_never_ends_is_cut(client):
    put(FIRST, title="a" * 60 + "!")
    ops = {"replace": [{"field": "title", "find": r"(a|aa)+$", "to": "", "regex": True}]}
    r = client.post("/api/batch/preview", json={"albums": [ONE], "ops": ops})
    assert r.status_code == 400 and "too long" in r.json()["detail"]


@pytest.mark.parametrize("mode,before,after", [
    ("title", "the sound of the underground", "The Sound of the Underground"),
    ("title", "DIRTY DEEDS (AND DONE CHEAP)", "Dirty Deeds (And Done Cheap)"),
    ("title", "back in the USA with McCartney and AC/DC", "Back in the USA with McCartney and AC/DC"),
    ("title", "PART III", "Part III"),
    ("title", "rock-n-roll: the 2nd wave", "Rock-N-Roll: The 2nd Wave"),
    ("sentence", "The Sound Of The USA", "The sound of the USA"),
    ("sentence", "WHAT I SAID", "What I said"),
    ("upper", "abc ñ", "ABC Ñ"),
    ("lower", "ABC Ñ", "abc ñ"),
])
def test_letter_case(client, mode, before, after):
    put(FIRST, title=before)
    apply(client, {"case": [{"field": "title", "mode": mode}]})
    assert get(FIRST, "title") == after


@pytest.mark.parametrize("artist,title,new_artist,new_title", [
    ("A ft. B", "Song", "A feat. B", "Song"),
    ("A (Featuring B)", "Song", "A feat. B", "Song"),
    ("A", "Song (feat. B)", "A feat. B", "Song"),
    ("A", "Song [ft B] (Remix)", "A feat. B", "Song (Remix)"),
    ("A feat B", "Song", "A feat B", "Song"),                 # no dot, no brackets: it may be a name
    ("Little Feat", "A Feat of Strength", "Little Feat", "A Feat of Strength"),
    ("Little Feat Band", "Six ft. Under", "Little Feat Band", "Six ft. Under"),
    ("A feat. B", "Song (ft. b)", "A feat. B", "Song"),
])
def test_feat_in_the_artist(client, artist, title, new_artist, new_title):
    put(FIRST, artist=artist, title=title)
    apply(client, {"feat": "artist"})
    assert (get(FIRST, "artist"), get(FIRST, "title")) == (new_artist, new_title)
    assert get(FIRST, "albumartist") == "Artist A"


@pytest.mark.parametrize("artist,title,new_artist,new_title", [
    ("A feat. B", "Song", "A", "Song (feat. B)"),
    ("A ft. B", "Song (Live)", "A", "Song (Live) (feat. B)"),
    ("A", "Song (Ft B) (Remix)", "A", "Song (feat. B) (Remix)"),
])
def test_feat_in_the_title(client, artist, title, new_artist, new_title):
    put(FIRST, artist=artist, title=title)
    res = apply(client, {"feat": "title"})
    assert (get(FIRST, "artist"), get(FIRST, "title")) == (new_artist, new_title)
    undo(client, res)
    assert (get(FIRST, "artist"), get(FIRST, "title")) == (artist, title)


@pytest.mark.parametrize("first,second", [("", ""), ("Artist A", "Someone Else")])
def test_feat_is_not_applied_without_one_album_artist(client, first, second):
    put(FIRST, albumartist=first, artist="A ft. B")
    put(SECOND, albumartist=second)
    plan = client.post("/api/batch/preview", json={"albums": [ONE], "ops": {"feat": "artist"}}).json()["plans"][0]
    assert not plan["files"] and "album artist" in plan["warning"]
    apply(client, {"feat": "artist"})
    assert get(FIRST, "artist") == "A ft. B"


def test_copy_a_field(client):
    put(FIRST, artist="Bach")
    put(SECOND, artist="Gould", composer="Someone")
    res = apply(client, {"copy": [{"source": "artist", "target": "composer", "only_empty": True}]})
    assert (get(FIRST, "composer"), get(SECOND, "composer")) == ("Bach", "Someone")
    apply(client, {"copy": [{"source": "artist", "target": "composer"}]})
    assert get(SECOND, "composer") == "Gould"
    undo(client, res)


def test_copying_an_empty_field_erases_nothing(client):
    put(FIRST, composer="Keep")
    apply(client, {"copy": [{"source": "comment", "target": "composer"}]})
    assert get(FIRST, "composer") == "Keep"


def test_unknown_fields_are_refused(client):
    for ops in ({"case": [{"field": "nope", "mode": "upper"}]}, {"copy": [{"source": "title", "target": "nope"}]}):
        assert client.post("/api/batch/preview", json={"albums": [ONE], "ops": ops}).status_code == 400
