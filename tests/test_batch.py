"""Batch edit: diff preview, unify, numbering, set and replace, one undoable entry per album."""
import json

from conftest import DATA, MUSIC, tags_of
from edda import library

ONE = "Artist A/Album One"
TWO = "Artist A/Album Two"
BAG = "Artist B/Mixed Bag"


def preview(client, albums, **ops):
    r = client.post("/api/batch/preview", json={"albums": albums, "ops": ops})
    assert r.status_code == 200, r.text
    return r.json()["plans"]


def apply(client, albums, **ops):
    r = client.post("/api/batch/apply", json={"albums": albums, "ops": ops})
    assert r.status_code == 200, r.text
    return r.json()


def test_preview_shows_the_diff_and_writes_nothing(client):
    (p,) = preview(client, [ONE], set={"genre": "Alternative"})
    assert [f["changes"] for f in p["files"]] == [{"genre": ["Rock", "Alternative"]}] * 2
    assert p["album_fields"] == ["genre"]
    assert tags_of(f"{ONE}/01 - First.mp3")["genre"] == ["Rock"]


def test_unify_and_number_fix_the_mixed_album(client):
    assert any("differs" in x for x in next(a for a in library._index["albums"] if a["path"] == BAG)["problems"])
    (p,) = preview(client, [BAG], unify=True, number=True)
    c = {f["name"]: f["changes"] for f in p["files"]}
    assert c["c.ogg"] == {"album": ["Something Else", "Mixed Bag"], "tracknumber": ["", "3/3"]}
    res = apply(client, [BAG], unify=True, number=True)
    assert res["done"][0]["files"] == 1 and res["errors"] == []
    assert tags_of(f"{BAG}/c.ogg")["album"] == ["Mixed Bag"]
    assert next(a for a in library._index["albums"] if a["path"] == BAG)["problems"] == ["no cover"]  # only the cover is left


def test_set_and_replace_on_several_albums_then_undo_each(client):
    res = apply(client, [ONE, TWO], set={"albumartist": "Band A"}, replace=[{"field": "genre", "find": "rock", "to": "Rock & Roll", "whole": True}])
    assert [d["album"] for d in res["done"]] == [ONE, TWO]
    assert tags_of(f"{ONE}/01 - First.mp3")["genre"] == ["Rock & Roll"]
    assert tags_of(f"{TWO}/01 - Only.flac")["albumartist"] == ["Band A"]
    hist = [json.loads(x) for x in (DATA / "history.jsonl").read_text().splitlines()]
    assert [h["what"] for h in hist] == ["Batch edit", "Batch edit"]
    for d in res["done"]:
        assert client.post(f"/api/undo/{d['history_id']}").status_code == 200
    assert tags_of(f"{ONE}/01 - First.mp3")["genre"] == ["Rock"]
    assert tags_of(f"{TWO}/01 - Only.flac")["albumartist"] == ["Artist A"]


def test_whole_value_replace_merges_spellings_without_duplicates(client):
    apply(client, [ONE], set={"genre": "Hip-Hop; Hip Hop; Jazz"})
    (p,) = preview(client, [ONE], replace=[{"field": "genre", "find": "hip-hop", "to": "Hip Hop", "whole": True}])
    assert p["files"][0]["changes"]["genre"] == ["Hip-Hop; Hip Hop; Jazz", "Hip Hop; Jazz"]
    (p,) = preview(client, [ONE], replace=[{"field": "title", "find": "ir", "to": "IR"}])
    assert p["files"][0]["changes"]["title"] == ["First", "FIRst"]


def test_empty_set_removes_and_nothing_to_do_is_not_written(client):
    (p,) = preview(client, [ONE], set={"genre": ""})
    assert p["files"][0]["changes"]["genre"] == ["Rock", ""]
    res = apply(client, [ONE], set={"genre": "Rock"})  # already so
    assert res["done"] == [] and not (DATA / "history.jsonl").exists()


def test_bad_requests(client):
    for ops, msg in (({}, "at least one"), ({"set": {"nope": "x"}}, "unknown field"), ({"replace": [{"field": "title", "find": ""}]}, "text to find")):
        r = client.post("/api/batch/preview", json={"albums": [ONE], "ops": ops})
        assert r.status_code == 400 and msg in r.text
    (p,) = preview(client, ["Artist A/Missing"], unify=True)
    assert p["error"].startswith("folder not found")
    assert (MUSIC / ONE).exists()


def test_preview_allowed_in_read_only_mode(client, monkeypatch):
    from edda import config
    monkeypatch.setattr(config, "READ_ONLY", True)
    assert client.post("/api/batch/preview", json={"albums": [ONE], "ops": {"unify": True}}).status_code == 200
    assert client.post("/api/batch/apply", json={"albums": [ONE], "ops": {"unify": True}}).status_code == 403
