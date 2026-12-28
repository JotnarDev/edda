"""Genres coming from MusicBrainz keep the capitals of their acronyms."""
import pytest

from edda.musicbrainz import genre_name


@pytest.mark.parametrize("given, shown", [
    ("edm", "EDM"), ("uk garage", "UK Garage"), ("contemporary r&b", "Contemporary R&B"), ("nwobhm", "NWOBHM"),
    ("hip-hop", "Hip-Hop"), ("rock'n'roll", "Rock'n'roll"), ("pop rock", "Pop Rock"), ("us power metal", "US Power Metal"),
])
def test_genre_names_from_musicbrainz(given, shown):
    assert genre_name(given) == shown


def test_artist_genres_stay_in_sentence_case():
    assert genre_name("heavy metal", every_word=False) == "Heavy metal"
    assert genre_name("uk hardcore", every_word=False) == "UK hardcore"
