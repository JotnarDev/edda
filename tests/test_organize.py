"""Organize: rename and move albums from a template, with preview, conflicts and undo."""
import json

from conftest import DATA, MUSIC, tags_of
from edda import library

ONE = "Artist A/Album One"


def preview(client, albums, template=None):
    r = client.post("/api/organize/preview", json={"albums": albums, "template": template})
    assert r.status_code == 200, r.text
    return r.json()["plans"]


def apply(client, albums, template=None):
    r = client.post("/api/organize/apply", json={"albums": albums, "template": template})
    assert r.status_code == 200, r.text
    return r.json()


def history():
    p = DATA / "history.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def test_default_template_matches_a_tidy_album(client):
    (p,) = preview(client, [ONE])
    assert p["changed"] is False and p["conflict"] is None and p["to"] == ONE


def test_preview_does_not_touch_files(client):
    (p,) = preview(client, [ONE], "{albumartist}/{year} - {album}/{track}. {title}")
    assert p["to"] == "Artist A/2001 - Album One"
    assert [(f["from"], f["to"]) for f in p["files"]] == [("01 - First.mp3", "01. First.mp3"), ("02 - Second.mp3", "02. Second.mp3")]
    assert (MUSIC / ONE / "01 - First.mp3").exists() and not (MUSIC / "Artist A/2001 - Album One").exists()


def test_apply_moves_folder_files_and_sidecars_then_undo_puts_them_back(client):
    (MUSIC / ONE / "01 - First.lrc").write_text("[00:01.00]hi")
    (MUSIC / ONE / "01 - First.es.lrc").write_text("[00:01.00]hola")
    (MUSIC / ONE / "cover.jpg").write_bytes(b"img")
    res = apply(client, [ONE], "{albumartist}/{year} - {album}/{track}. {title}")
    new = "Artist A/2001 - Album One"
    assert res["done"][0]["to"] == new and res["errors"] == []
    d = MUSIC / new
    assert sorted(x.name for x in d.iterdir()) == ["01. First.es.lrc", "01. First.lrc", "01. First.mp3", "02. Second.mp3", "cover.jpg"]
    assert not (MUSIC / ONE).exists()
    assert tags_of(f"{new}/01. First.mp3")["title"] == ["First"]
    (again,) = preview(client, [new], "{albumartist}/{year} - {album}/{track}. {title}")
    assert again["changed"] is False and again["conflict"] is None  # its own sidecars are not a clash
    paths = {a["path"] for a in library._index["albums"]}
    assert new in paths and ONE not in paths

    r = client.post(f"/api/undo/{res['done'][0]['history_id']}")
    assert r.status_code == 200, r.text
    assert sorted(x.name for x in (MUSIC / ONE).iterdir()) == ["01 - First.es.lrc", "01 - First.lrc", "01 - First.mp3", "02 - Second.mp3", "cover.jpg"]
    assert not (MUSIC / new).exists()
    assert ONE in {a["path"] for a in library._index["albums"]}
    assert history()[-1]["undone"] is True


def test_older_history_follows_the_move_so_its_undo_still_works(client):
    r = client.post("/api/save", json={"album": ONE, "changes": [{"file": f"{ONE}/01 - First.mp3", "tags": {"title": "Uno"}}]})
    save_id = r.json()["history_id"]
    apply(client, [ONE], "{albumartist}/{album} [{year}]/{track} {title}")
    new = "Artist A/Album One 2001"
    saved = next(e for e in history() if e["id"] == save_id)
    assert saved["album"] == new and saved["files"][0]["file"] == f"{new}/01 Uno.mp3"
    assert client.post(f"/api/undo/{save_id}").status_code == 200
    assert tags_of(f"{new}/01 Uno.mp3")["title"] == ["First"]


def test_moving_to_a_new_artist_folder_takes_the_artist_photo_and_removes_the_empty_folder(client):
    (MUSIC / "Artist B/artist.jpg").write_bytes(b"photo")
    res = apply(client, ["Artist B/Mixed Bag"], "Someone Else/{album}/{track} {title}")
    assert res["skipped"] == [] or res["skipped"][0]["conflict"]
    # c.ogg has another album tag: the tracks would split between folders, so nothing moves
    assert res["skipped"][0]["conflict"].startswith("tracks would go to different folders")
    assert (MUSIC / "Artist B/Mixed Bag/a.m4a").exists()

    res = apply(client, ["Artist A/Album Two", ONE], "Band A/{album}/{track} {title}")
    assert len(res["done"]) == 2
    assert not (MUSIC / "Artist A").exists()
    assert (MUSIC / "Band A/Album One/01 First.mp3").exists()
    # undo in reverse order brings the artist folder back
    for d in reversed(res["done"]):
        assert client.post(f"/api/undo/{d['history_id']}").status_code == 200
    assert (MUSIC / ONE / "01 - First.mp3").exists() and not (MUSIC / "Band A").exists()


def test_artist_files_follow_the_last_album(client):
    (MUSIC / "Artist A/artist.jpg").write_bytes(b"photo")
    (MUSIC / "Artist A/logo.png").write_bytes(b"logo")
    res = apply(client, [ONE, "Artist A/Album Two"], "Band A/{album}/{track} {title}")
    assert len(res["done"]) == 2
    assert (MUSIC / "Band A/artist.jpg").read_bytes() == b"photo" and (MUSIC / "Band A/logo.png").exists()
    assert not (MUSIC / "Artist A").exists()
    for d in reversed(res["done"]):
        assert client.post(f"/api/undo/{d['history_id']}").status_code == 200
    assert (MUSIC / "Artist A/artist.jpg").exists() and (MUSIC / "Artist A/logo.png").exists()


def test_conflicts_are_reported_and_skipped(client):
    (p,) = preview(client, [ONE], "{albumartist}/Album Two/{track} - {title}")
    assert "already exists" in p["conflict"]
    (p,) = preview(client, [ONE], "{albumartist}/{album}/{album}")
    assert p["conflict"].startswith("two files would be called")
    res = apply(client, [ONE], "{albumartist}/Album Two/{track} - {title}")
    assert res["done"] == [] and res["skipped"]
    assert (MUSIC / ONE / "01 - First.mp3").exists()


def test_values_are_made_safe_for_paths(client):
    client.post("/api/save", json={"album": ONE, "changes": [
        {"file": f"{ONE}/01 - First.mp3", "tags": {"title": 'AC/DC: "Live"?', "album": "Album One"}}]})
    (p,) = preview(client, [ONE], "{albumartist}/{album}/{track} {title}")
    assert p["files"][0]["to"] == "01 AC-DC - Live.mp3"


def test_optional_parts_and_template_checks(client):
    (p,) = preview(client, ["Artist A/Album Two"], "{albumartist}/{album}[ ({genre})]/[{disc}-]{track} {title}")
    assert p["to"] == "Artist A/Album Two" and p["files"][0]["to"] == "01 Only.flac"
    for bad, msg in (("{album}", "needs a folder"), ("{artist}/{nope}/{title}", "unknown field"), ("{artist}/x", "needs at least one field")):
        r = client.post("/api/organize/preview", json={"albums": [ONE], "template": bad})
        assert r.status_code == 400 and msg in r.text


def test_template_setting_is_checked_and_used(client):
    assert client.post("/api/settings", json={"values": {"rename_template": "{album}"}}).status_code == 400
    assert client.post("/api/settings", json={"values": {"rename_template": "{albumartist}/{album}/{title}"}}).status_code == 200
    assert client.get("/api/organize").json()["template"] == "{albumartist}/{album}/{title}"
    (p,) = preview(client, [ONE])
    assert p["files"][0]["to"] == "First.mp3"


def test_genre_cover_choice_follows_the_album(client):
    (DATA / "genres").mkdir(parents=True, exist_ok=True)
    (DATA / "genres/genres.json").write_text(json.dumps({"rock": {"cover": ONE}}))
    apply(client, [ONE], "{albumartist}/{album} (remaster)/{track} - {title}")
    meta = json.loads((DATA / "genres/genres.json").read_text())
    assert meta["rock"]["cover"] == "Artist A/Album One (remaster)"


def test_preview_works_in_read_only_mode_but_apply_does_not(client, monkeypatch):
    from edda import config
    monkeypatch.setattr(config, "READ_ONLY", True)
    assert client.post("/api/organize/preview", json={"albums": [ONE]}).status_code == 200
    assert client.post("/api/organize/apply", json={"albums": [ONE]}).status_code == 403
