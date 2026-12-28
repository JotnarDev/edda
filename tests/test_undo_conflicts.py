"""Undoing an old change never overwrites or deletes what came after it."""
import mutagen
from mutagen.flac import FLAC

from conftest import MUSIC, data_url, image_bytes, reindex, tags_of

ALBUM = "Artist A/Album Two"
SONG = f"{ALBUM}/01 - Only.flac"
LRC = MUSIC / ALBUM / "01 - Only.lrc"


def save(client, tags=None, **extra):
    r = client.post("/api/save", json={"album": ALBUM, "changes": [{"file": SONG, "tags": tags or {}}], **extra})
    assert r.status_code == 200 and not r.json()["errors"], r.text
    return r.json()["history_id"]


def lyrics(client, text=None):
    body = {"file": SONG, "text": text} if text else {"file": SONG, "remove": True}
    assert client.post("/api/lyrics", json=body).status_code == 200
    return client.get("/api/history").json()[0]["id"]


def undo(client, hid):
    return client.post(f"/api/undo/{hid}")


def test_a_later_edit_of_the_same_field_blocks_and_is_kept(client):
    old = save(client, {"title": "one"})
    new = save(client, {"title": "two"})
    r = undo(client, old)
    assert r.status_code == 409 and "Undo these first" in r.json()["detail"]
    assert tags_of(SONG)["title"] == ["two"]
    assert undo(client, new).status_code == 200 and undo(client, old).status_code == 200
    assert tags_of(SONG)["title"] == ["Only"]


def test_a_value_that_came_back_still_blocks(client):
    old = save(client, {"title": "x"})
    save(client, {"title": "y"})
    save(client, {"title": "x"})
    assert undo(client, old).status_code == 409


def test_other_fields_do_not_block(client):
    old = save(client, {"title": "one"})
    save(client, {"genre": "Doom"})
    assert undo(client, old).status_code == 200
    assert tags_of(SONG)["title"] == ["Only"] and tags_of(SONG)["genre"] == ["Doom"]


def test_an_edit_made_by_another_program_is_kept(client):
    old = save(client, {"title": "one"})
    m = mutagen.File(MUSIC / SONG, easy=True)
    m["title"] = "from elsewhere"
    m.save()
    assert undo(client, old).status_code == 409
    assert tags_of(SONG)["title"] == ["from elsewhere"]


def test_newer_lyrics_are_not_deleted(client):
    old = lyrics(client, "first words")
    lyrics(client, "better words")
    assert undo(client, old).status_code == 409
    assert LRC.with_suffix(".txt").read_text() == "better words\n"


def test_lyrics_edited_by_hand_are_not_deleted(client):
    old = lyrics(client, "first words")
    LRC.with_suffix(".txt").write_text("typed in an editor\n")
    assert undo(client, old).status_code == 409
    assert LRC.with_suffix(".txt").read_text() == "typed in an editor\n"


def test_a_newer_cover_is_not_replaced(client):
    old = save(client, cover_data=data_url(image_bytes(color=(10, 10, 10, 255))))
    save(client, cover_data=data_url(image_bytes(color=(0, 250, 0, 255))))
    now = FLAC(MUSIC / SONG).pictures[0].data
    assert undo(client, old).status_code == 409
    assert FLAC(MUSIC / SONG).pictures[0].data == now


def test_an_undone_entry_is_not_applied_twice(client):
    old = save(client, {"title": "one"})
    undo(client, old)
    save(client, {"title": "two"})
    assert undo(client, old).json()["restored"] == 0
    assert tags_of(SONG)["title"] == ["two"]


def organize(client, template):
    r = client.post("/api/organize/apply", json={"albums": [ALBUM], "template": template}).json()
    return r["done"][0]


def test_old_lyrics_can_still_be_undone_after_renaming(client):
    reindex()
    lyrics(client, "kept words")
    newer = lyrics(client, "newer words")
    moved = organize(client, "{albumartist}/{album} ({year})/{track}. {title}")
    assert undo(client, newer).status_code == 200
    assert (MUSIC / moved["to"] / "01. Only.txt").read_text() == "kept words\n"


def test_undoing_a_rename_keeps_a_file_that_took_the_old_name(client):
    moved = organize(client, "{albumartist}/{album}/{track}. {title}")
    (MUSIC / SONG).write_bytes(b"something new")
    assert undo(client, moved["history_id"]).status_code == 409
    assert (MUSIC / SONG).read_bytes() == b"something new"


def test_lyrics_added_after_a_rename_follow_the_song_back(client):
    moved = organize(client, "{albumartist}/{album}/{track}. {title}")
    client.post("/api/lyrics", json={"file": f"{ALBUM}/01. Only.flac", "text": "added later"})
    added = client.get("/api/history").json()[0]["id"]
    assert undo(client, moved["history_id"]).status_code == 200
    assert LRC.with_suffix(".txt").read_text() == "added later\n"
    assert undo(client, added).status_code == 200 and not LRC.with_suffix(".txt").exists()


def test_an_older_rename_waits_for_the_newer_one(client):
    first = organize(client, "{albumartist}/{album}/{track}. {title}")
    organize(client, "{albumartist}/{album}/{track} {title}")
    assert undo(client, first["history_id"]).status_code == 409
    assert (MUSIC / ALBUM / "01 Only.flac").exists()


def test_an_old_entry_whose_picture_backup_is_gone_is_not_half_undone(client):
    from edda.store import log_entry
    log_entry({"id": "old1", "ts": "2026-01-01 00:00:00", "album": ALBUM, "cover": True,
               "files": [{"file": SONG, "before": {"title": "Was"}, "had_cover": True}]})
    assert undo(client, "old1").status_code == 409
    assert tags_of(SONG)["title"] == ["Only"]
