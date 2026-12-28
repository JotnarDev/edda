"""Corrupt, cut short and suspect lossless files are reported; nothing in the library is written."""
import pytest
from audio_samples import NOISE, convert, make, needs_tools

from conftest import MUSIC, reindex

pytestmark = needs_tools
ALBUM = "Artist C/Check"


def check(client, **extra):
    from edda import integrity
    reindex()
    integrity.run(integrity.songs_of([ALBUM]), extra.get("redo", False))
    return {p["file"].rsplit("/", 1)[1]: p for p in client.get("/api/integrity").json()["problems"]}


@pytest.mark.parametrize("ext", ["flac", "wav", "mp3", "m4a"])
def test_a_good_file_has_no_problem(client, ext):
    make(f"{ALBUM}/good.{ext}", NOISE.format(seconds=8), *(["-b:a", "320k"] if ext in ("mp3", "m4a") else []))
    assert check(client) == {}


@pytest.mark.parametrize("ext", ["flac", "wav", "mp3", "m4a"])
def test_a_file_cut_short(client, ext):
    f = make(f"{ALBUM}/cut.{ext}", NOISE.format(seconds=10), *(["-movflags", "+faststart"] if ext == "m4a" else []))
    f.write_bytes(f.read_bytes()[: f.stat().st_size * 6 // 10])
    before = f.read_bytes()
    got = check(client)[f.name]
    assert got["status"] in ("truncated", "broken"), got
    assert f.read_bytes() == before


def test_damage_in_the_middle(client):
    f = make(f"{ALBUM}/bad.flac", NOISE.format(seconds=8))
    data = bytearray(f.read_bytes())
    data[len(data) // 2: len(data) // 2 + 4000] = bytes(range(256)) * 15 + bytes(160)
    f.write_bytes(bytes(data))
    assert check(client)["bad.flac"]["status"] == "broken"


def test_a_file_that_is_not_audio(client):
    (MUSIC / ALBUM).mkdir(parents=True)
    (MUSIC / ALBUM / "junk.flac").write_bytes(b"not music at all" * 100)
    assert check(client)["junk.flac"]["status"] == "broken"


def test_a_flac_made_from_an_mp3_is_suspect(client, tmp_path):
    original = make(f"{ALBUM}/real.flac", NOISE.format(seconds=20))
    lossy = convert(original, "../lossy.mp3", "-b:a", "128k")
    convert(lossy, f"{ALBUM}/fake.flac")
    lossy.unlink()
    got = check(client)
    assert list(got) == ["fake.flac"] and got["fake.flac"]["status"] == "suspect", got
    assert "kHz" in got["fake.flac"]["detail"]


def test_unchanged_files_are_not_decoded_again(client, monkeypatch):
    from edda import integrity
    f = make(f"{ALBUM}/good.flac", NOISE.format(seconds=5))
    assert check(client) == {}
    monkeypatch.setattr(integrity, "check", lambda f: {"status": "broken", "detail": "again"})
    assert check(client) == {}
    assert check(client, redo=True)[f.name]["status"] == "broken"
