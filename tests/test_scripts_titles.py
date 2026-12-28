"""Titles in any script stay different from one another."""
import pytest

from conftest import MUSIC, reindex
from edda.arrivals import _sim
from edda.musicbrainz import disco_match, norm_title

DIFFERENT = [("天国", "地獄"), ("がき", "かき"), ("Война", "Воина"), ("Мир", "Миф"), ("서울", "부산"), ("Ζωή", "Αγάπη")]


@pytest.mark.parametrize("a, b", DIFFERENT)
def test_different_titles_differ(a, b):
    assert norm_title(a) != norm_title(b)
    assert _sim(a, b) < 0.85
    assert norm_title(a) and norm_title(a) == norm_title(f"{a} (Deluxe Edition)")


def test_latin_and_greek_accents_still_do_not_matter():
    assert norm_title("Motörhead & Co.") == norm_title("motorhead and co")
    assert norm_title("Αγάπη") == norm_title("ΑΓΑΠΗ")


def test_an_empty_title_matches_nothing():
    assert _sim("", "") == 0


def test_discography_does_not_mix_up_japanese_albums():
    d = MUSIC / "Artist J/地獄"
    d.mkdir(parents=True)
    (d / "01.flac").write_bytes((MUSIC / "Artist A/Album Two/01 - Only.flac").read_bytes())
    reindex()
    import mutagen
    m = mutagen.File(d / "01.flac", easy=True)
    m["album"] = "地獄"
    m.save()
    reindex()
    out = disco_match("Artist J", "x", [{"id": "1", "title": "天国"}, {"id": "2", "title": "地獄"}])
    assert {g["title"]: bool(g["have"]) for g in out["groups"]} == {"天国": False, "地獄": True}


def test_duplicates_and_store_covers_keep_kana_apart():
    from edda.digital import _norm as store
    from edda.duplicates import _norm as dup
    for f in (store, dup):
        assert f("がき") != f("かき")
