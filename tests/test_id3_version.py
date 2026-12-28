"""Saving keeps an MP3's ID3 version, and every frame it had."""
from mutagen.id3 import ID3, IPLS, TDAT, TIT2, TMCL, TPE1, TSOP, TSST, TXXX, TYER

from conftest import MUSIC, data_url, image_bytes

ONE = "Artist A/Album One"
MP3 = f"{ONE}/01 - First.mp3"


def make_v23(*extra):
    f = MUSIC / MP3
    tags = ID3(f)
    tags.clear()
    for frame in (TIT2(encoding=1, text="First"), TPE1(encoding=1, text="Artist A"), TYER(encoding=0, text="1970"),
                  TDAT(encoding=0, text="1302"), TSOP(encoding=1, text="A, Artist"),
                  TSST(encoding=1, text="The live one"), TXXX(encoding=1, desc="MOOD", text="calm"), *extra):
        tags.add(frame)
    tags.save(f, v2_version=3)
    return f


def raw(f):
    return ID3(f, translate=False)


def save(client, tags, **extra):
    r = client.post("/api/save", json={"album": ONE, "changes": [{"file": MP3, "tags": tags}], **extra})
    assert r.status_code == 200 and not r.json()["errors"], r.text
    return r.json()


def check(f):
    t = raw(f)
    assert t.version[:2] == (2, 3)
    assert t["TYER"].text == ["1970"] and t["TDAT"].text == ["1302"]
    assert t["TSOP"].text == ["A, Artist"] and t["TSST"].text == ["The live one"]
    assert t["TXXX:MOOD"].text == ["calm"]
    return t


def test_saving_tags_keeps_v23_and_its_frames(client):
    f = make_v23()
    save(client, {"title": "New"})
    assert str(check(f)["TIT2"]) == "New"


def test_undo_keeps_v23_too(client):
    f = make_v23()
    client.post(f"/api/undo/{save(client, {'title': 'New'})['history_id']}")
    assert str(check(f)["TIT2"]) == "First"


def test_cover_and_replaygain_keep_v23(client):
    from edda.replaygain import write_gain
    f = make_v23()
    save(client, {}, cover_data=data_url(image_bytes()))
    check(f)
    write_gain(f, {"replaygain_track_gain": "-3.00 dB"})
    check(f)


def test_several_values_stay_several_in_v23(client):
    f = make_v23()
    save(client, {"artist": "Sleep; Om"})
    assert ID3(f)["TPE1"].text == ["Sleep", "Om"]


def test_a_full_original_date_is_not_cut_to_the_year(client):
    f = make_v23()
    save(client, {"originaldate": "1969-02-13"})
    save(client, {"title": "Again"})
    assert str(ID3(f)["TDOR"].text[0]) == "1969-02-13"
    assert raw(f)["TORY"].text == ["1969"]


def test_year_and_month_and_performers_survive(client):
    f = make_v23(TMCL(encoding=1, people=[["guitar", "Matt"]]), IPLS(encoding=1, people=[["producer", "Billy"]]))
    save(client, {"date": "1991-03"})
    assert str(ID3(f)["TDRC"].text[0]) == "1991-03"
    assert raw(f)["TMCL"].people == [["guitar", "Matt"]]
    assert raw(f)["IPLS"].people == [["producer", "Billy"]]


def test_v24_files_stay_v24(client):
    save(client, {"title": "New"})
    assert ID3(MUSIC / MP3).version[:2] == (2, 4)
