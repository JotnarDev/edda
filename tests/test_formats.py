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


def with_info(f, **chunks):
    """A silent WAV with a RIFF INFO list and no ID3, as old programs tag them."""
    def chunk(key, data):
        return key + len(data).to_bytes(4, "little") + data + b"\0" * (len(data) % 2)
    wav = (FIXTURES / "silence.wav").read_bytes()
    info = chunk(b"LIST", b"INFO" + b"".join(chunk(k.encode(), v + b"\0") for k, v in chunks.items()))
    body = wav[8:] + b"\0" * (len(wav) % 2) + info
    f.parent.mkdir(parents=True)
    f.write_bytes(b"RIFF" + len(body).to_bytes(4, "little") + body)
    reindex()
    return f


OLD = {"title": "Caf\u00e9", "artist": "A; B", "album": "Old", "tracknumber": "7", "genre": "Jazz"}


def old_wav():
    return with_info(MUSIC / ALBUM / "01 - Song.wav", INAM="Caf\u00e9".encode("cp1252"), IART=b"A; B", IPRD=b"Old",
                     IPRT=b"7", IGNR=b"Jazz")


def test_wav_info_tags_are_read_without_touching_the_file(client):
    f = old_wav()
    before = f.read_bytes()
    assert read(client) == OLD
    assert f.read_bytes() == before


def test_changing_one_field_of_a_wav_with_info_keeps_the_others_and_undoes(client):
    f = old_wav()
    hid = save(client, f, {"title": "New"})
    assert read(client) == {**OLD, "title": "New"}
    undo(client, hid)
    assert read(client) == OLD


def test_a_cover_on_a_wav_with_info_keeps_its_tags(client):
    f = old_wav()
    hid = save(client, f, cover_data=data_url(image_bytes()))
    assert read(client) == OLD and covers.has_cover(f)
    undo(client, hid)
    assert read(client) == OLD and not covers.has_cover(f)


def test_id3_wins_over_info(client):
    f = old_wav()
    audio = WAVE(f)
    audio.add_tags()
    audio.tags.save(f)
    reindex()
    assert read(client) == {}
