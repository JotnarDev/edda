"""Changing the cover leaves the other embedded pictures alone, and undo restores every one."""
import base64

import mutagen
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3
from mutagen.mp4 import MP4, MP4Cover

from conftest import MUSIC, data_url, image_bytes

BACK, BOOK = (image_bytes(color=c) for c in ((0, 200, 0, 255), (0, 0, 200, 255)))
FRONT, NEW = (image_bytes(color=c) for c in ((200, 0, 0, 255), (10, 10, 10, 255)))


def block(data, kind, desc):
    p = Picture()
    p.type, p.mime, p.desc, p.data = kind, "image/jpeg", desc, data
    return p


def new_cover(client, album):
    r = client.post("/api/save", json={"album": album, "changes": [], "cover_data": data_url(NEW)})
    assert r.status_code == 200 and not r.json()["errors"], r.text
    return r.json()["history_id"]


def check(client, album, read):
    """read() -> [(kind, data)]. The new cover is the normalized copy of NEW: only its place is checked."""
    before = read()
    hid = new_cover(client, album)
    after = read()
    assert after[0][1] not in (FRONT, BACK, BOOK)
    assert [p for p in after[1:]] == before[1:]
    assert client.post(f"/api/undo/{hid}").status_code == 200
    assert read() == before


def test_flac(client):
    f = MUSIC / "Artist A/Album Two/01 - Only.flac"
    m = FLAC(f)
    for p in (block(FRONT, 3, "front"), block(BACK, 4, "Cover"), block(BOOK, 5, "booklet")):
        m.add_picture(p)
    m.save()
    check(client, "Artist A/Album Two", lambda: [(p.type, p.data) for p in FLAC(f).pictures])


def test_mp3_even_when_the_back_is_called_cover(client):
    f = MUSIC / "Artist A/Album One/01 - First.mp3"
    tags = ID3(f)
    tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="", data=FRONT))
    tags.add(APIC(encoding=3, mime="image/jpeg", type=4, desc="Cover", data=BACK))
    tags.save(f)
    check(client, "Artist A/Album One",
          lambda: sorted(((int(p.type), p.data) for p in ID3(f).getall("APIC")), key=lambda x: x[0]))


def test_a_back_cover_alone_is_not_taken_for_the_front(client):
    f = MUSIC / "Artist A/Album Two/01 - Only.flac"
    m = FLAC(f)
    m.add_picture(block(BACK, 4, "back"))
    m.save()
    new_cover(client, "Artist A/Album Two")
    assert [p.type for p in FLAC(f).pictures] == [3, 4]


def test_m4a(client):
    f = MUSIC / "Artist B/Mixed Bag/a.m4a"
    m = MP4(f)
    m["covr"] = [MP4Cover(FRONT), MP4Cover(BACK)]
    m.save()
    check(client, "Artist B/Mixed Bag", lambda: [(0, bytes(c)) for c in MP4(f)["covr"]])


def test_opus(client):
    f = MUSIC / "Artist B/Mixed Bag/b.opus"
    m = mutagen.File(f)
    m["metadata_block_picture"] = [base64.b64encode(block(d, t, str(t)).write()).decode()
                                   for d, t in ((FRONT, 3), (BACK, 4))]
    m.save()

    def read():
        pics = [Picture(base64.b64decode(b)) for b in mutagen.File(f)["metadata_block_picture"]]
        return [(p.type, p.data) for p in pics]
    check(client, "Artist B/Mixed Bag", read)


def test_an_old_backup_still_restores(client):
    from conftest import DATA
    from edda.store import log_entry
    f = "Artist A/Album Two/01 - Only.flac"
    new_cover(client, "Artist A/Album Two")
    bak = DATA / "covers-backup" / "old1"
    bak.mkdir(parents=True)
    (bak / "01 - Only.flac.img").write_bytes(FRONT)
    log_entry({"id": "old1", "ts": "2099-01-01 00:00:00", "album": "Artist A/Album Two", "cover": True,
               "files": [{"file": f, "before": {}, "had_cover": True}]})
    assert client.post("/api/undo/old1").status_code == 200
    assert FLAC(MUSIC / f).pictures[0].data == FRONT
