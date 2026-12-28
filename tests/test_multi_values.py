"""Fields with several values stay several values, when saving and when undoing."""
import mutagen

from conftest import MUSIC, tags_of

FLAC_1 = "Artist A/Album Two/01 - Only.flac"
ALBUM = "Artist A/Album Two"


def put(**tags):
    m = mutagen.File(MUSIC / FLAC_1, easy=True)
    for k, v in tags.items():
        m.tags[k] = v
    m.save()


def save(client, tags):
    r = client.post("/api/save", json={"album": ALBUM, "changes": [{"file": FLAC_1, "tags": tags}]})
    assert r.status_code == 200, r.text
    return r.json()


def undo(client, res):
    assert client.post(f"/api/undo/{res['history_id']}").status_code == 200


def test_undo_brings_back_separate_values(client):
    put(albumartist=["Sleep", "Om"], organization=["One", "Two"])
    undo(client, save(client, {"albumartist": "Other", "organization": "Three"}))
    t = tags_of(FLAC_1)
    assert t["albumartist"] == ["Sleep", "Om"] and t["organization"] == ["One", "Two"]


def test_joined_text_is_written_as_separate_values(client):
    save(client, {"musicbrainz_artistid": "id-1; id-2", "albumartist": "Sleep; Om"})
    t = tags_of(FLAC_1)
    assert t["musicbrainz_artistid"] == ["id-1", "id-2"] and t["albumartist"] == ["Sleep", "Om"]


def test_a_title_is_never_split(client):
    save(client, {"title": "Intro; Outro", "album": "A; B"})
    t = tags_of(FLAC_1)
    assert t["title"] == ["Intro; Outro"] and t["album"] == ["A; B"]


def test_a_value_sent_back_unchanged_is_left_alone(client):
    put(title=["Part; one", "Part two"])
    save(client, {"title": "Part; one; Part two", "genre": "Doom"})
    assert tags_of(FLAC_1)["title"] == ["Part; one", "Part two"]


def test_an_entry_written_by_an_older_version_still_undoes(client):
    from edda.store import log_entry
    log_entry({"id": "old1", "ts": "2026-01-01 00:00:00", "album": ALBUM, "cover": False,
               "files": [{"file": FLAC_1, "before": {"genre": "Rock; Metal", "title": "Was"}, "had_cover": None}]})
    assert client.post("/api/undo/old1").status_code == 200
    t = tags_of(FLAC_1)
    assert t["genre"] == ["Rock", "Metal"] and t["title"] == ["Was"]
