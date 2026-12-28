"""Organize never leaves a song hidden under a temporary name."""
import os

import mutagen

from conftest import MUSIC, reindex
from edda import organize

ALBUM = "Artist A/Album One"
SONGS = sorted(["01 - First.mp3", "02 - Second.mp3"])


def apply(client):
    return client.post("/api/organize/apply", json={"albums": [ALBUM]}).json()


def test_a_long_title_in_a_wide_script_fits(client):
    m = mutagen.File(MUSIC / ALBUM / SONGS[1], easy=True)
    m["title"] = "あ" * 100
    m["tracknumber"] = "2"
    m.save()
    reindex()
    r = apply(client)
    assert not r["errors"] and not r["skipped"], r
    names = sorted(os.listdir(MUSIC / ALBUM))
    assert names[1].startswith("02 - ああ") and names[1].endswith(".mp3") and len(names[1].encode()) <= 255


def test_a_rename_that_fails_halfway_leaves_every_name_as_it_was(client, monkeypatch):
    for i, name in enumerate(SONGS, 1):
        m = mutagen.File(MUSIC / ALBUM / name, easy=True)
        m["title"] = f"New {i}"
        m.save()
    reindex()
    real = os.rename

    def fails(a, b):
        if str(b).endswith("New 2.mp3"):
            raise OSError(28, "No space left on device")
        real(a, b)

    monkeypatch.setattr(organize.os, "rename", fails)
    r = apply(client)
    assert r["errors"] and not r["done"]
    assert sorted(os.listdir(MUSIC / ALBUM)) == SONGS
