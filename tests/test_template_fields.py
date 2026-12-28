"""The newer renaming fields: composer, disc subtitle, release type, catalogue number, format and quality."""
import shutil

import pytest

from conftest import FIXTURES, MUSIC, reindex
from edda import tags as tagio
from edda.formats import open_file

ALBUM = "Artist T/Album"


def song(ext, **tags):
    f = MUSIC / ALBUM / f"song.{ext}"
    f.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIXTURES / f"silence.{ext}", f)
    m = open_file(f)
    if m.tags is None:
        m.add_tags()
    for k, v in {"title": "Song", "albumartist": "Artist T", "album": "Album", **tags}.items():
        m.tags[k] = v
    tagio.save(m, f)
    reindex()


def target(client, template):
    plan = client.post("/api/organize/preview", json={"albums": [ALBUM], "template": template}).json()["plans"][0]
    assert not plan["conflict"], plan
    return plan["files"][0]["to"]


@pytest.mark.parametrize("ext,expected", [
    ("flac", "FLAC 16bit 44.1kHz"), ("wav", "WAV 16bit 8kHz"), ("wv", "WavPack 8bit 8kHz"), ("dsf", "DSF DSD64"),
    ("mp3", "MP3 64kbps"), ("m4a", "AAC 64kbps"), ("opus", "Opus 0kbps"), ("ape", "APE 16bit 44.1kHz"),
])
def test_format_and_quality(client, ext, expected):
    song(ext)
    got = target(client, "{albumartist}/{album}/{format}[ {quality}]")
    if ext in ("mp3", "m4a", "opus"):  # the encoder's average is near, not exactly, what was asked for
        assert got.startswith(expected.split()[0] + " ") and got.endswith(f"kbps.{ext}")
    else:
        assert got == f"{expected}.{ext}"


def test_the_other_fields(client):
    song("flac", composer=["Bach", "Gould"], discsubtitle="Live", catalognumber="ABC-1", musicbrainz_albumtype=["album", "ep"])
    got = target(client, "{albumartist}/{album}/{composer} - {discsubtitle} - {releasetype} - {catalognumber}")
    assert got == "Bach, Gould - Live - Album, EP - ABC-1.flac"


def test_empty_optional_fields_vanish(client):
    song("flac")
    assert target(client, "{albumartist}/{album}/{title}[ ({composer})][ {catalognumber}]") == "Song.flac"
