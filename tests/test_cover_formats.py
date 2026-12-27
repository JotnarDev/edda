"""Covers are written, read, replaced, removed and undone in every format Edda tags."""
import io
from pathlib import Path

import mutagen
import pytest
from PIL import Image

from conftest import MUSIC, data_url, image_bytes, reindex, tags_of
from edda import covers, writing

ALBUM = "Artist A/Album Formats"
NAMES = ["a.mp3", "b.flac", "c.m4a", "d.ogg", "e.opus"]
FIXTURES = Path(__file__).parent / "fixtures"
RED, BLUE = image_bytes(color=(200, 30, 30)), image_bytes(color=(20, 40, 200))


@pytest.fixture
def album():
    d = MUSIC / ALBUM
    d.mkdir(parents=True)
    for name in NAMES:
        (d / name).write_bytes((FIXTURES / ("silence" + name[1:])).read_bytes())
    reindex()
    return d


def colour(data):
    r, _, b = Image.open(io.BytesIO(data)).convert("RGB").getpixel((5, 5))
    return "red" if r > b else "blue"


def save(client, img):
    r = client.post("/api/save", json={"album": ALBUM, "changes": [], "cover_data": data_url(img)})
    assert r.status_code == 200 and not r.json()["errors"], r.text
    return r.json()["history_id"]


@pytest.mark.parametrize("name", NAMES)
def test_a_cover_is_written_replaced_and_undone(client, album, name):
    f = album / name
    assert not covers.has_cover(f)
    first = save(client, RED)
    assert covers.has_cover(f) and colour(covers.cover_bytes(f)) == "red"
    assert mutagen.File(f) is not None  # the song is still a song
    second = save(client, BLUE)
    assert colour(covers.cover_bytes(f)) == "blue"
    assert client.post(f"/api/undo/{second}").status_code == 200
    assert colour(covers.cover_bytes(f)) == "red"
    assert client.post(f"/api/undo/{first}").status_code == 200
    assert not covers.has_cover(f)


def test_tags_saved_before_a_cover_fails_can_still_be_undone(client, album, monkeypatch):
    def fails(*args):
        raise OSError("disk full")

    monkeypatch.setattr(writing, "write_cover", fails)
    r = client.post("/api/save", json={"album": ALBUM, "changes": [{"file": f"{ALBUM}/a.mp3", "tags": {"title": "New"}}],
                                       "cover_data": data_url(RED)}).json()
    assert any("disk full" in e for e in r["errors"]) and tags_of(f"{ALBUM}/a.mp3")["title"] == ["New"]
    assert client.post(f"/api/undo/{r['history_id']}").status_code == 200
    assert "title" not in tags_of(f"{ALBUM}/a.mp3")
