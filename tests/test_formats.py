"""WAV, AIFF, DSF, WavPack, APE and WMA: tags, covers, ReplayGain and renaming, all undoable."""
from pathlib import Path

import pytest
from mutagen.id3 import ID3
from mutagen.wave import WAVE

from conftest import MUSIC, data_url, image_bytes, reindex
from edda import covers, formats, tags
from edda.library import FIELDS

EXT = ["wav", "aiff", "dsf", "wv", "ape", "wma"]
FIXTURES = Path(__file__).parent / "fixtures"
ALBUM = "Artist F/Album"


@pytest.fixture(params=EXT)
def song(request):
    f = MUSIC / ALBUM / f"01 - Song.{request.param}"
    f.parent.mkdir(parents=True)
    f.write_bytes((FIXTURES / f"silence.{request.param}").read_bytes())
    reindex()
    return f


def rel(f):
    return str(f.relative_to(MUSIC))


def read(client):
    return client.get("/api/album", params={"path": ALBUM}).json()["tracks"][0]["tags"]


def save(client, f, changes=None, **extra):
    r = client.post("/api/save", json={"album": ALBUM, "changes": [{"file": rel(f), "tags": changes or {}}], **extra})
    assert r.status_code == 200 and not r.json()["errors"], r.text
    return r.json()["history_id"]


def undo(client, hid):
    r = client.post(f"/api/undo/{hid}")
    assert r.status_code == 200, r.text


def value(field):
    return {"compilation": "1", "tracknumber": "3", "discnumber": "2", "date": "2001-02-03",
            "originaldate": "2000-01-02", "rating": "4", "bpm": "120"}.get(field, f"my {field}")


def test_every_field_is_written_and_undone(client, song):
    assert [a["path"] for a in client.get("/api/albums").json()["albums"] if a["path"] == ALBUM]
    hid = save(client, song, {f: value(f) for f in FIELDS})
    got = read(client)
    assert {f: got.get(f) for f in FIELDS} == {f: value(f) for f in FIELDS}
    undo(client, hid)
    assert read(client) == {}


def test_several_values_stay_several(client, song):
    save(client, song, {"albumartist": "Sleep; Om"})
    assert tags.values(formats.open_file(song), "albumartist") == ["Sleep", "Om"]


def test_cover_replaces_the_front_only_and_undoes(client, song):
    back = {"type": 4, "mime": "image/jpeg", "desc": "Back", "data": image_bytes(color=(0, 200, 0, 255))}
    covers.write_pictures(song, [back])
    before = covers.read_pictures(song)
    hid = save(client, song, cover_data=data_url(image_bytes()))
    after = covers.read_pictures(song)
    assert sorted(p["type"] for p in after) == [3, 4] and before[0]["data"] in [p["data"] for p in after]
    undo(client, hid)
    assert covers.read_pictures(song) == before


def test_replaygain_is_written_and_removed(song):
    from edda.replaygain import read_gain, write_gain
    write_gain(song, {"replaygain_track_gain": "-3.00 dB"})
    assert read_gain(song)["replaygain_track_gain"] == "-3.00 dB"
    write_gain(song, {"replaygain_track_gain": None})
    assert read_gain(song)["replaygain_track_gain"] is None


def test_organize_renames_it(client, song):
    save(client, song, {"title": "Named", "tracknumber": "1", "albumartist": "Artist F", "album": "Album"})
    r = client.post("/api/organize/apply", json={"albums": [ALBUM]}).json()
    assert not r["errors"] and not r["skipped"], r
    assert (MUSIC / ALBUM / f"01 - Named{song.suffix}").is_file()


def test_a_v23_wav_stays_v23(client):
    f = MUSIC / ALBUM / "01 - Song.wav"
    f.parent.mkdir(parents=True)
    f.write_bytes((FIXTURES / "silence.wav").read_bytes())
    audio = WAVE(f)
    audio.add_tags()
    audio.tags.save(f, v2_version=3)
    reindex()
    save(client, f, {"title": "New", "artist": "A; B"})
    loaded = WAVE(f, translate=False).tags
    assert isinstance(loaded, ID3) and loaded.version[:2] == (2, 3) and str(loaded["TIT2"]) == "New"
