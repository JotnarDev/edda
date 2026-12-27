"""Settings saved from the UI, Navidrome (rescan and playlists), genres with images, and what Skald reads of them."""
import json
import os
import stat
from urllib.parse import parse_qs, urlparse

import mutagen
import pytest

from conftest import DATA, MUSIC, data_url, image_bytes, reindex, tags_of

ND = "http://navidrome:4533/rest/"
ONE = "Artist A/Album One"
TWO = "Artist A/Album Two"


def ok(**body):
    return {"subsonic-response": {"status": "ok", "version": "1.16.1", "serverVersion": "0.53.3", **body}}


def query(call) -> dict:
    return parse_qs(urlparse(str(call.request.url)).query)


@pytest.fixture
def navidrome(client, monkeypatch):
    for k in ("NAVIDROME_URL", "NAVIDROME_USER", "NAVIDROME_PASSWORD", "NAVIDROME_RESCAN", "NAVIDROME_PLAYLISTS"):
        monkeypatch.delenv(k, raising=False)
    r = client.post("/api/settings", json={"values": {"navidrome_url": "http://navidrome:4533", "navidrome_user": "admin",
                                                      "navidrome_password": "secret"}})
    assert r.status_code == 200, r.text


def set_genre(album: str, value):
    for f in (MUSIC / album).iterdir():
        m = mutagen.File(f, easy=True)
        if m is not None:
            m.tags["genre"] = value
            m.save()


# ---------------------------------------------------------------- settings

def test_settings_hide_the_password_and_keep_the_file_private(client, navidrome):
    s = client.get("/api/settings").json()
    assert s["navidrome_url"]["value"] == "http://navidrome:4533" and s["navidrome_password"]["value"] is True
    assert "secret" not in json.dumps(s)
    f = DATA / "settings.json"
    assert stat.S_IMODE(os.stat(f).st_mode) == 0o600
    # an empty password keeps the saved one
    client.post("/api/settings", json={"values": {"navidrome_password": ""}})
    assert json.loads(f.read_text())["navidrome_password"] == "secret"


def test_environment_settings_are_locked(client, monkeypatch):
    monkeypatch.setenv("NAVIDROME_URL", "http://from-env:4533")
    s = client.get("/api/settings").json()
    assert s["navidrome_url"] == {"value": "http://from-env:4533", "locked": True, "env": "NAVIDROME_URL"}
    r = client.post("/api/settings", json={"values": {"navidrome_url": "http://other"}})
    assert r.status_code == 400 and "NAVIDROME_URL" in r.json()["detail"]
    assert client.post("/api/settings", json={"values": {"nope": 1}}).status_code == 400


# ---------------------------------------------------------------- Navidrome

def test_status_uses_a_salted_token_not_the_password(client, navidrome, no_network):
    route = no_network.get(ND + "ping").respond(200, json=ok())
    r = client.get("/api/navidrome/status").json()
    assert r == {"connected": True, "version": "0.53.3", "type": ""}
    q = query(route.calls.last)
    assert q["u"] == ["admin"] and "p" not in q and len(q["t"][0]) == 32 and q["s"]
    assert client.get("/api/config").json()["navidrome"] is True


def test_not_connected(client):
    assert client.get("/api/navidrome/status").json() == {"connected": False}
    assert client.get("/api/playlists").status_code == 400


def test_saving_tags_asks_navidrome_to_rescan(client, navidrome, no_network):
    scan = no_network.get(ND + "startScan").respond(200, json=ok())
    r = client.post("/api/save", json={"album": ONE, "changes": [{"file": f"{ONE}/01 - First.mp3", "tags": {"title": "New"}}]})
    assert r.status_code == 200 and scan.called
    client.post("/api/settings", json={"values": {"navidrome_rescan": False}})
    scan.reset()
    client.post("/api/save", json={"album": ONE, "changes": [{"file": f"{ONE}/01 - First.mp3", "tags": {"title": "Newer"}}]})
    assert not scan.called


def test_a_rescan_failure_does_not_fail_the_save(client, navidrome, no_network):
    no_network.get(ND + "startScan").respond(500)
    r = client.post("/api/save", json={"album": ONE, "changes": [{"file": f"{ONE}/01 - First.mp3", "tags": {"title": "X"}}]})
    assert r.status_code == 200 and r.json()["written"] == 1


PLAYLISTS = ok(playlists={"playlist": [
    {"id": "p1", "name": "Road Trip", "songCount": 2, "duration": 400, "public": True, "owner": "admin", "coverArt": "pl-p1"},
    {"id": "p2", "name": "Focus", "songCount": 1, "duration": 200, "public": False, "owner": "admin"},
    {"id": "p3", "name": "Party", "songCount": 9, "duration": 900, "public": True, "owner": "admin"},
]})


def test_playlists_with_skald_options(client, navidrome, no_network):
    no_network.get(ND + "getPlaylists").respond(200, json=PLAYLISTS)
    no_network.get(ND + "getPlaylist").respond(200, json=ok(playlist={"id": "p3", "name": "Party", "entry": [
        {"id": "s1", "title": "Song", "artist": "Artist A", "album": "Album One", "duration": 3, "coverArt": "al-1"}]}))
    lists = client.get("/api/playlists").json()["playlists"]
    assert [p["name"] for p in lists] == ["Road Trip", "Focus", "Party"] and not any(p["skald"] for p in lists)
    client.post("/api/playlists/p3", json={"skald": True, "order": 1, "offline": True})
    client.post("/api/playlists/p1", json={"skald": True, "order": 2})
    p = client.get("/api/playlists/p3").json()
    assert p["skald"] and p["offline"] and p["entries"][0]["title"] == "Song"
    shown = client.get("/api/skald/playlists").json()["playlists"]
    assert [(p["name"], p["offline"]) for p in shown] == [("Party", True), ("Road Trip", False)]


def test_replacing_songs_and_renaming(client, navidrome, no_network):
    create = no_network.get(ND + "createPlaylist").respond(200, json=ok(playlist={"id": "p1"}))
    upd = no_network.get(ND + "updatePlaylist").respond(200, json=ok())
    no_network.get(ND + "getPlaylist").respond(200, json=ok(playlist={"id": "p1", "name": "Trip", "entry": []}))
    r = client.post("/api/playlists/p1", json={"name": "Trip", "public": False, "songs": ["s3", "s1", "s2"]})
    assert r.status_code == 200, r.text
    assert query(upd.calls.last)["name"] == ["Trip"] and query(upd.calls.last)["public"] == ["false"]
    q = query(create.calls.last)
    assert q["playlistId"] == ["p1"] and q["songId"] == ["s3", "s1", "s2"]  # order kept


def test_playlist_editing_can_be_turned_off(client, navidrome):
    client.post("/api/settings", json={"values": {"navidrome_playlists": False}})
    assert client.post("/api/playlists", json={"name": "New"}).status_code == 403
    assert client.post("/api/playlists/p1", json={"songs": []}).status_code == 403


def test_navidrome_errors_are_reported(client, navidrome, no_network):
    no_network.get(ND + "getPlaylists").respond(200, json={"subsonic-response": {
        "status": "failed", "error": {"code": 40, "message": "Wrong username or password"}}})
    r = client.get("/api/playlists")
    assert r.status_code == 502 and "Wrong username" in r.json()["detail"]


# ---------------------------------------------------------------- genres

def test_genres_group_spellings_and_count(client):
    set_genre(TWO, "Hip Hop")
    set_genre("Artist B/Mixed Bag", ["hip-hop", "Jazz"])
    set_genre(ONE, "Rock")
    reindex()
    g = client.get("/api/genres").json()
    by = {x["key"]: x for x in g["genres"]}
    assert set(by) == {"hiphop", "jazz", "rock"}
    assert sorted(by["hiphop"]["spellings"]) == ["Hip Hop", "hip-hop"] and by["hiphop"]["albums"] == 2
    assert g["duplicates"] == [{"key": "hiphop", "spellings": by["hiphop"]["spellings"]}]
    assert by["rock"]["tracks"] == 2 and by["rock"]["artists"] == 1


def test_merge_rewrites_tags_and_undo_restores_them(client):
    set_genre(TWO, "Hip Hop")
    set_genre(ONE, ["hiphop", "Rock"])
    reindex()
    r = client.post("/api/genres/rename", json={"names": ["Hip Hop", "hiphop"], "to": "Hip-Hop"}).json()
    assert r["written"] == 3 and r["albums"] == 2 and not r["errors"]
    assert tags_of(f"{ONE}/01 - First.mp3")["genre"] == ["Hip-Hop", "Rock"]
    assert tags_of(f"{TWO}/01 - Only.flac")["genre"] == ["Hip-Hop"]
    g = client.get("/api/genres").json()
    assert not g["duplicates"] and {x["name"] for x in g["genres"]} == {"Hip-Hop", "Rock"}
    for hid in r["history_ids"]:
        assert client.post(f"/api/undo/{hid}").status_code == 200
    assert tags_of(f"{ONE}/01 - First.mp3")["genre"] == ["hiphop", "Rock"]
    assert tags_of(f"{TWO}/01 - Only.flac")["genre"] == ["Hip Hop"]
    kinds = {h["kind"] for h in client.get("/api/history").json()}
    assert "genre" in kinds


def test_genre_images(client):
    r = client.post("/api/genres/image", json={"key": "Rock", "data": data_url(image_bytes((300, 300)))})
    assert r.status_code == 200 and r.json()["image"] is True
    img = client.get("/api/genres/image", params={"key": "rock"})
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    r = client.post("/api/genres/image", json={"key": "rock", "colour": "#14605A"})
    assert r.json()["colour"] == "#14605A"
    assert client.post("/api/genres/image", json={"key": "rock", "colour": "teal"}).status_code == 400
    skald = client.get("/api/skald/genres").json()["genres"]
    assert skald[0]["name"] == "Rock" and skald[0]["imageUrl"].startswith("/api/genres/image?key=rock&v=")
    client.delete("/api/genres/image", params={"key": "rock"})
    assert client.get("/api/genres/image", params={"key": "rock"}).status_code == 404


def test_genre_image_from_covers(client):
    set_genre(TWO, "Rock")  # Album Two has a cover.jpg
    reindex()
    r = client.post("/api/genres/image", json={"key": "rock", "from_covers": True})
    assert r.status_code == 200 and r.json()["image"] is True
    assert client.post("/api/genres/image", json={"key": "nothing", "from_covers": True}).status_code == 404


def test_image_follows_a_rename(client):
    client.post("/api/genres/image", json={"key": "rock", "data": data_url(image_bytes((300, 300)))})
    client.post("/api/genres/rename", json={"names": ["Rock"], "to": "Classic Rock"})
    by = {x["key"]: x for x in client.get("/api/genres").json()["genres"]}
    assert by["classicrock"]["image"] is True and by["classicrock"]["name"] == "Classic Rock"


def test_every_genre_gets_a_card_colour_and_cover(client):
    set_genre(ONE, "Rock")  # Album One: no cover
    set_genre(TWO, "Rock")  # Album Two: cover.jpg
    reindex()
    g = client.get("/api/genres").json()
    rock = next(x for x in g["genres"] if x["key"] == "rock")
    assert rock["colour"] in g["palette"] and rock["colourChosen"] is False
    assert client.get("/api/genres").json()["genres"][0]["colour"] == rock["colour"]  # always the same one
    assert rock["cover"]["path"] == TWO and rock["coverChosen"] is False and rock["withCover"] == 1
    assert [a["path"] for a in client.get("/api/genres/albums", params={"key": "rock"}).json()["albums"]] == [TWO]
    # a colour of your own, and back to the automatic one
    assert client.post("/api/genres/image", json={"key": "rock", "colour": "#123456"}).json()["colour"] == "#123456"
    assert client.post("/api/genres/image", json={"key": "rock", "colour": ""}).json()["colour"] == rock["colour"]


def test_choose_the_genre_cover(client):
    set_genre(ONE, "Rock")
    set_genre(TWO, "Rock")
    reindex()
    assert client.post("/api/genres/cover", json={"key": "rock", "album": ONE}).status_code == 400  # no cover
    r = client.post("/api/genres/cover", json={"key": "rock", "album": TWO}).json()
    assert r["cover"]["path"] == TWO and r["coverChosen"] is True
    skald = next(x for x in client.get("/api/skald/genres").json()["genres"] if x["key"] == "rock")
    assert skald["coverUrl"].startswith("/api/cover?file=Artist%20A/Album%20Two/") and skald["colour"].startswith("#")
    assert skald["coverAlbum"]["path"] == TWO and skald["imageUrl"] is None
    assert client.post("/api/genres/cover", json={"key": "rock", "album": ""}).json()["coverChosen"] is False


def test_cover_mosaics_go_back_to_cards_but_own_images_stay(client):
    set_genre(ONE, "Jazz")
    set_genre(TWO, "Rock")
    reindex()
    client.post("/api/genres/image", json={"key": "rock", "from_covers": True})
    client.post("/api/genres/image", json={"key": "jazz", "data": data_url(image_bytes((300, 300)))})
    g = client.get("/api/genres").json()
    assert g["mosaics"] == 1 and {x["key"]: x["mosaic"] for x in g["genres"]} == {"rock": True, "jazz": False}
    assert client.post("/api/genres/cards").json() == {"removed": 1}
    by = {x["key"]: x for x in client.get("/api/genres").json()["genres"]}
    assert by["rock"]["image"] is False and by["jazz"]["image"] is True


def test_old_unmarked_mosaics_are_recognised_by_size(client):
    set_genre(TWO, "Rock")
    reindex()
    d = DATA / "genres"
    d.mkdir(parents=True, exist_ok=True)
    (d / "rock.jpg").write_bytes(image_bytes((600, 600), fmt="JPEG"))
    assert client.get("/api/genres").json()["mosaics"] == 1
