"""Shared fixtures: a small fake library built from the silent files in tests/fixtures, an empty data
folder, and no real network (every outside call must be mocked with respx)."""
import base64
import io
import ipaddress
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import mutagen
import pytest
import respx
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
_TMP = Path(tempfile.mkdtemp(prefix="music-tags-tests-"))
MUSIC = _TMP / "music"
DATA = _TMP / "data"
JOB_CACHE = _TMP / "lyrics-job" / "cache.json"

# The app reads its configuration when it is imported: point it at the temporary folders first.
os.environ.update(MUSIC_DIR=str(MUSIC), DATA_DIR=str(DATA), LYRICS_JOB_CACHE=str(JOB_CACHE),
                  GEMINI_API_KEY="test-key", GEMINI_MODEL="test-model", FANART_API_KEY="",
                  EDDA_AUTH="none", EDDA_PASSWORD="", EDDA_API_TOKEN="", EDDA_READ_ONLY="",
                  EDDA_AI_PROVIDER="", EDDA_AI_API_KEY="", EDDA_AI_BASE_URL="", EDDA_AI_MODEL="",
                  EDDA_TRANSLATE_TO="es", EDDA_SKALD="true")
for d in (MUSIC, DATA, JOB_CACHE.parent):
    d.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from edda import autofill, covers, library, lyrics, musicbrainz, translation  # noqa: E402
from edda.main import app  # noqa: E402

# Album -> list of (file name, fixture, tags). Artist folders are the first path part.
LIBRARY = {
    "Artist A/Album One": [
        ("01 - First.mp3", "silence.mp3", {"title": "First", "tracknumber": "1/2"}),
        ("02 - Second.mp3", "silence.mp3", {"title": "Second", "tracknumber": "2/2"}),
    ],
    "Artist A/Album Two": [
        ("01 - Only.flac", "silence.flac", {"title": "Only", "tracknumber": "1"}),
    ],
    "Artist B/Mixed Bag": [
        ("a.m4a", "silence.m4a", {"title": "Apple", "tracknumber": "1", "album": "Mixed Bag"}),
        ("b.opus", "silence.opus", {"title": "Opus", "tracknumber": "2", "album": "Mixed Bag"}),
        ("c.ogg", "silence.ogg", {"title": "Vorbis", "album": "Something Else"}),
    ],
}
ALBUM_TAGS = {
    "Artist A/Album One": {"album": "Album One", "albumartist": "Artist A", "artist": "Artist A", "date": "2001-05-02",
                           "genre": "Rock", "musicbrainz_albumartistid": "aaaaaaaa-0000-0000-0000-000000000001",
                           "musicbrainz_releasegroupid": "rg-one"},
    "Artist A/Album Two": {"album": "Album Two", "albumartist": "Artist A", "artist": "Artist A", "date": "2005",
                           "musicbrainz_albumartistid": "aaaaaaaa-0000-0000-0000-000000000001"},
    "Artist B/Mixed Bag": {"albumartist": "Artist B", "artist": "Artist B", "date": "2010"},
}


def image_bytes(size=(600, 600), color=(200, 30, 30, 255), fmt="JPEG", mode="RGB") -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, color if mode == "RGBA" else color[:3]).save(out, fmt)
    return out.getvalue()


def data_url(raw: bytes, mime="image/jpeg") -> str:
    return f"data:{mime};base64," + base64.b64encode(raw).decode()


def tags_of(rel_path: str) -> dict:
    m = mutagen.File(MUSIC / rel_path, easy=True)
    return {k: list(v) for k, v in (m.tags or {}).items()}


def build_library():
    for album, tracks in LIBRARY.items():
        folder = MUSIC / album
        folder.mkdir(parents=True, exist_ok=True)
        for name, fixture, tags in tracks:
            f = folder / name
            shutil.copy(FIXTURES / fixture, f)
            m = mutagen.File(f, easy=True)
            if m.tags is None:
                m.add_tags()
            for k, v in {**ALBUM_TAGS[album], **tags}.items():
                m.tags[k] = v
            m.save()
    (MUSIC / "Artist A/Album Two/cover.jpg").write_bytes(image_bytes(color=(0, 0, 200, 255)))


def reset_state():
    """Forget everything the app keeps in memory between requests."""
    library._index.update(albums=[], ready=False, when=0)
    musicbrainz._disco_cache.clear()
    musicbrainz._disco_names.clear()
    musicbrainz._disco_dates.clear()
    lyrics._job_cache.clear()
    autofill._auto.update(running=False, done=0, total=0, current="", log=[], stop=False)
    translation._tr.update(running=False, album="", done=0, total=0, current="", log=[], stop=False)


@pytest.fixture(autouse=True)
def fresh_library():
    """A fresh copy of the fake library and an empty data folder for every test, already indexed."""
    for d in (MUSIC, DATA, JOB_CACHE.parent):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    build_library()
    reset_state()
    library.build_index()
    yield MUSIC


@pytest.fixture(autouse=True)
def no_network():
    """Any outside HTTP call that a test did not mock fails the test."""
    with respx.mock(assert_all_called=False) as router:
        yield router


@pytest.fixture(autouse=True)
def no_dns(monkeypatch):
    """Every host name is a public address; a literal address stays itself."""
    def addresses(host):
        try:
            return [str(ipaddress.ip_address(host))]
        except ValueError:
            return ["93.184.216.34"]
    monkeypatch.setattr(covers, "_addresses", addresses)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    """Rate limits and retry back-offs sleep for seconds: skip them."""
    monkeypatch.setattr(time, "sleep", lambda s: None)


@pytest.fixture
def client():
    # Not used as a context manager on purpose: the startup event would start the background
    # indexer and library watcher threads, and the tests index synchronously instead.
    return TestClient(app)


def reindex():
    library.build_index()
