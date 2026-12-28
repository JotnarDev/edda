"""CD1 and CD2 subfolders are one album."""
import shutil

import mutagen
import pytest
from mutagen.flac import FLAC

from conftest import FIXTURES, MUSIC, data_url, image_bytes, reindex

WALL = "Band/The Wall"
ONE, TWO = f"{WALL}/CD1/01 - In.flac", f"{WALL}/CD2/01 - Out.flac"


def song(rel, **tags):
    f = MUSIC / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIXTURES / "silence.flac", f)
    m = mutagen.File(f, easy=True)
    for k, v in {"albumartist": "Band", "artist": "Band", "album": "The Wall", "date": "1979", **tags}.items():
        m[k] = v
    m.save()


@pytest.fixture(autouse=True)
def wall():
    song(TWO, title="Out", tracknumber="1")  # no disc numbers: the folders say which disc it is
    song(ONE, title="In", tracknumber="1")
    (MUSIC / f"{WALL}/CD1/01 - In.lrc").write_text("[00:01.00]in\n")
    (MUSIC / f"{WALL}/CD1/booklet.pdf").write_text("one")
    (MUSIC / f"{WALL}/CD2/cover.jpg").write_bytes(image_bytes())
    reindex()


def band(client):
    return [a for a in client.get("/api/albums").json()["albums"] if a["path"].startswith("Band")]


def tree():
    return sorted(str(p.relative_to(MUSIC / WALL)) for p in (MUSIC / WALL).rglob("*") if p.is_file())


def test_one_album_in_disc_order(client):
    (a,) = band(client)
    assert a["path"] == WALL and a["tracks"] == 2 and "no cover" not in a["problems"] and a["ly"]["synced"] == 1
    tracks = client.get("/api/album", params={"path": WALL}).json()["tracks"]
    assert [t["file"] for t in tracks] == [ONE, TWO] and tracks[0]["lyrics"] == "synced"


def test_folders_with_different_albums_stay_apart(client):
    m = mutagen.File(MUSIC / TWO, easy=True)
    m["album"] = "Another"
    m.save()
    reindex()
    assert [a["path"] for a in band(client)] == [f"{WALL}/CD1", f"{WALL}/CD2"]


def test_a_new_cover_reaches_both_discs_and_undoes(client):
    before = tree()
    old = (MUSIC / f"{WALL}/CD2/cover.jpg").read_bytes()
    r = client.post("/api/save", json={"album": WALL, "changes": [],
                                       "cover_data": data_url(image_bytes(color=(0, 0, 0, 255)))}).json()
    assert r["written"] == 2 and not r["errors"]
    assert (MUSIC / f"{WALL}/CD2/cover.jpg").read_bytes() != old
    assert client.post(f"/api/undo/{r['history_id']}").status_code == 200
    assert tree() == before and (MUSIC / f"{WALL}/CD2/cover.jpg").read_bytes() == old
    assert not FLAC(MUSIC / ONE).pictures


def test_organize_joins_the_discs_and_undo_puts_them_back(client):
    client.post("/api/lyrics", json={"file": ONE, "text": "[00:02.00]newer"})
    words = client.get("/api/history").json()[0]["id"]
    before = tree()
    r = client.post("/api/organize/apply", json={"albums": [WALL]}).json()
    assert not r["skipped"] and not r["errors"], r
    assert tree() == ["1-01 - In.flac", "1-01 - In.lrc", "2-01 - Out.flac", "booklet.pdf", "cover.jpg"]
    assert client.post(f"/api/undo/{r['done'][0]['history_id']}").status_code == 200
    assert tree() == before
    assert client.post(f"/api/undo/{words}").status_code == 200
    assert (MUSIC / f"{WALL}/CD1/01 - In.lrc").read_text() == "[00:01.00]in\n"


def test_an_older_lyrics_change_undoes_while_the_discs_are_joined(client):
    client.post("/api/lyrics", json={"file": ONE, "text": "[00:02.00]newer"})
    words = client.get("/api/history").json()[0]["id"]
    client.post("/api/organize/apply", json={"albums": [WALL]})
    assert client.post(f"/api/undo/{words}").status_code == 200
    assert (MUSIC / WALL / "1-01 - In.lrc").read_text() == "[00:01.00]in\n"


def test_a_template_can_keep_the_disc_folders(client):
    r = client.post("/api/organize/apply", json={"albums": [WALL], "template": "{albumartist}/{album}/CD{disc}/{title}"})
    assert not r.json()["skipped"], r.json()
    assert tree() == ["CD1/In.flac", "CD1/In.lrc", "CD1/booklet.pdf", "CD2/Out.flac", "CD2/cover.jpg"]


def test_extra_files_with_the_same_name_are_not_overwritten(client):
    (MUSIC / f"{WALL}/CD2/booklet.pdf").write_text("two")
    client.post("/api/organize/apply", json={"albums": [WALL]})
    kept = {p.read_text() for p in (MUSIC / WALL).rglob("booklet.pdf")}
    assert kept == {"one", "two"}


def test_batch_numbers_each_disc_on_its_own(client):
    for f in (ONE, TWO):
        m = mutagen.File(MUSIC / f, easy=True)
        del m["tracknumber"]
        m.save()
    r = client.post("/api/batch/preview", json={"albums": [WALL], "ops": {"number": True}}).json()
    assert [f["changes"]["tracknumber"][1] for f in r["plans"][0]["files"]] == ["1/1", "1/1"]


def test_an_album_already_known_disc_by_disc_is_not_a_new_arrival():
    from edda import arrivals
    arrivals._write({f"{WALL}/CD1": {"seen": 5, "processed": 6}, f"{WALL}/CD2": {"seen": 7}})
    arrivals.note([{"path": WALL, "first": ONE}])
    assert arrivals._read()[WALL] == {"seen": 5, "processed": 6}
