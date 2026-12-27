"""Notifications, the daily processing, Jellyfin/Plex/Lidarr, NFO files and the backup of the data folder."""
import io
import json
import time
import xml.etree.ElementTree as ET
import zipfile

import httpx
import pytest

from conftest import MUSIC, reindex
from edda import arrivals, config, notify, schedule, servers, settings

ONE = "Artist A/Album One"
HOOK = "https://hooks.example/abc"


def save(client, **values):
    return client.post("/api/settings", json={"values": values})


def now_at(clock: str, days: int = 0) -> float:
    return time.mktime(time.strptime(time.strftime("%Y-%m-%d ") + clock, "%Y-%m-%d %H:%M")) + days * 86400


@pytest.mark.parametrize("url, check", [
    (HOOK, lambda r: json.loads(r.content)["event"] == "test"),
    ("https://ntfy.sh/mytopic", lambda r: r.content == b"Edda can reach you here." and r.headers["title"] == "Edda"),
    ("https://discord.com/api/webhooks/1/x", lambda r: json.loads(r.content)["content"].startswith("Edda can")),
    ("https://api.telegram.org/bot1:x/sendMessage?chat_id=42", lambda r: json.loads(r.content)["chat_id"] == "42"),
])
def test_a_notification_in_each_format(client, no_network, url, check):
    route = no_network.post(url__startswith=url.split("?")[0]).mock(return_value=httpx.Response(200))
    assert save(client, webhook_url=url).status_code == 200
    assert client.post("/api/notify/test").status_code == 200
    assert check(route.calls[0].request)
    assert url not in client.get("/api/settings").text  # the address carries a token: never sent back


def test_notification_failures_and_language(client, no_network):
    assert client.post("/api/notify/test").status_code == 400
    assert save(client, webhook_url="ftp://x").status_code == 400
    save(client, webhook_url=HOOK, webhook_lang="es")
    no_network.post(HOOK).mock(return_value=httpx.Response(404))
    assert client.post("/api/notify/test").status_code == 502
    assert notify.message("processed", n=2, pending=1) == "Recién llegados procesados: 2. Por revisar a mano: 1."
    save(client, webhook_url=None)  # forget it
    assert client.get("/api/settings").json()["webhook_url"]["value"] is False


def test_only_albums_that_arrive_later_are_announced(client, monkeypatch):
    sent = []
    monkeypatch.setattr(arrivals, "send_later", lambda event, **kw: sent.append((event, kw)))
    arrivals._file().unlink(missing_ok=True)
    arrivals.note([{"path": ONE, "first": ""}])  # the first index is not news
    arrivals.note([{"path": ONE, "first": ""}, {"path": "New/Record", "first": ""}])
    assert sent == [("arrived", {"names": "New/Record"})]


def test_the_daily_processing_only_takes_what_arrived_since_it_was_switched_on(client, monkeypatch):
    ran, sent = [], []

    def fake(albums, organize):
        ran.append((albums, organize))
        arrivals._job.update(running=False, results={a: ["not matched (no match)"] for a in albums})

    monkeypatch.setattr(arrivals, "run", fake)
    monkeypatch.setattr(schedule, "send_later", lambda event, **kw: sent.append(kw))
    reindex()
    assert schedule.tick(now_at("12:00")) == []
    assert save(client, process_at="25:00").status_code == 400
    save(client, process_at="03:00")
    assert schedule.tick(now_at("12:00")) == []  # switched on after three: waits for tomorrow
    assert schedule.tick(now_at("12:01")) == []
    arrivals._write({ONE: {"seen": int(now_at("13:00"))}, "Artist A/Album Two": {"seen": 1}})
    assert schedule.tick(now_at("02:59", 1)) == []
    assert schedule.tick(now_at("03:00", 1)) == [ONE]
    assert ran == [([ONE], False)] and sent == [{"n": 1, "pending": 1}]
    assert schedule.tick(now_at("03:01", 1)) == []  # once a day
    save(client, process_at="")
    assert schedule.tick(now_at("03:00", 2)) == []


def test_jellyfin_and_plex_are_asked_to_rescan(client, no_network):
    save(client, jellyfin_url="http://jelly:8096", jellyfin_key="j", plex_url="http://plex:32400", plex_token="p")
    jelly = no_network.post("http://jelly:8096/Library/Refresh").mock(return_value=httpx.Response(204))
    no_network.get("http://plex:32400/library/sections").mock(return_value=httpx.Response(200, json={
        "MediaContainer": {"Directory": [{"key": "1", "type": "movie"}, {"key": "3", "type": "artist"}]}}))
    plex = no_network.get("http://plex:32400/library/sections/3/refresh").mock(return_value=httpx.Response(200))
    servers._refresh()
    assert jelly.calls[0].request.headers["authorization"] == 'MediaBrowser Token="j"'
    assert plex.calls[0].request.headers["x-plex-token"] == "p"
    assert client.get("/api/servers/plex/test").json() == {"detail": "1"}
    jelly.mock(side_effect=httpx.ConnectError("down"))
    servers._refresh()  # a server that is down never fails a save


def test_a_saved_key_does_not_follow_a_new_address(client):
    save(client, lidarr_url="http://lidarr:8686", lidarr_key="secret")
    assert save(client, lidarr_url="http://elsewhere").status_code == 400
    assert save(client, lidarr_url="http://elsewhere", lidarr_key="other").status_code == 200


def test_lidarr_adds_one_missing_album_only(client, no_network):
    body = {"release_group": "rg-1", "artist": "ar-1"}
    assert client.post("/api/lidarr/album", json=body).status_code == 400
    save(client, lidarr_url="http://lidarr:8686/", lidarr_key="k")
    api = "http://lidarr:8686/api/v1"
    have = no_network.get(api + "/album").mock(return_value=httpx.Response(200, json=[]))
    no_network.get(api + "/rootfolder").mock(return_value=httpx.Response(200, json=[
        {"path": "/music", "accessible": True, "defaultQualityProfileId": 2, "defaultMetadataProfileId": 3}]))
    add = no_network.post(api + "/album").mock(return_value=httpx.Response(201, json={"id": 7}))
    assert client.post("/api/lidarr/album", json=body).json() == {"added": True}
    sent = json.loads(add.calls[0].request.content)
    assert sent["artist"]["addOptions"] == {"monitor": "unknown", "albumsToMonitor": ["rg-1"],
                                            "searchForMissingAlbums": False}
    assert sent["artist"]["qualityProfileId"] == 2 and sent["addOptions"]["searchForNewAlbum"]
    have.mock(return_value=httpx.Response(200, json=[{"id": 7}]))
    watch = no_network.put(api + "/album/monitor").mock(return_value=httpx.Response(202, json=[]))
    search = no_network.post(api + "/command").mock(return_value=httpx.Response(201, json={}))
    assert client.post("/api/lidarr/album", json=body).json() == {"added": False}
    assert json.loads(watch.calls[0].request.content) == {"albumIds": [7], "monitored": True}
    assert json.loads(search.calls[0].request.content) == {"name": "AlbumSearch", "albumIds": [7]}
    have.mock(return_value=httpx.Response(400, json=[{"errorMessage": "no such profile"}]))
    assert client.post("/api/lidarr/album", json=body).json()["detail"] == "Lidarr answered 400: no such profile"


def test_nfo_files_are_written_kept_and_undone(client):
    theirs = MUSIC / "Artist A/artist.nfo"
    theirs.write_text("<artist/>")
    res = client.post("/api/nfo", json={"albums": [ONE]}).json()
    assert res == {"written": 1, "same": 0, "theirs": 1, "errors": []} and theirs.read_text() == "<artist/>"
    album = ET.parse(MUSIC / ONE / "album.nfo").getroot()
    assert album.findtext("title") and album.findtext("albumartist") and len(album.findall("track")) == 2
    assert client.post("/api/nfo", json={"albums": [ONE]}).json()["same"] == 1
    entry = client.get("/api/history").json()[0]
    assert entry["kind"] == "nfo" and entry["files"] == 1
    assert client.post(f"/api/undo/{entry['id']}").json() == {"restored": 1}
    assert not (MUSIC / ONE / "album.nfo").exists() and theirs.exists()


def restore(client, data: bytes, type="application/zip"):
    return client.post("/api/backup/restore", content=data, headers={"Content-Type": type})


def test_backup_and_restore_leave_secrets_out(client):
    save(client, lidarr_url="http://lidarr:8686", lidarr_key="topsecret", webhook_url=HOOK)
    client.post("/api/save", json={"album": ONE, "changes": [{"file": f"{ONE}/01 - First.mp3", "tags": {"genre": "Folk"}}]})
    (config.DATA / "genres").mkdir(exist_ok=True)
    (config.DATA / "genres" / "genres.json").write_text('{"folk": {}}')
    r = client.get("/api/backup")
    assert r.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert {"history.jsonl", "settings.json", "genres/genres.json"} <= set(z.namelist())
        assert b"topsecret" not in z.read("settings.json") and HOOK.encode() not in z.read("settings.json")
        assert "auth.json" not in z.namelist()
    assert not list(config.DATA.glob("tmp*.zip"))
    config.HISTORY.unlink()
    (config.DATA / "genres" / "genres.json").unlink()
    assert restore(client, r.content).status_code == 200
    assert client.get("/api/history").json() and (config.DATA / "genres" / "genres.json").exists()
    assert settings.get("lidarr_key") == "topsecret" and settings.get("webhook_url") == HOOK
    assert list(config.DATA.glob("before-restore-*.zip"))


def forged(files: dict) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return out.getvalue()


def test_a_forged_backup_is_refused_or_harmless(client):
    save(client, lidarr_url="http://lidarr:8686", lidarr_key="topsecret")
    for bad in (b"not a zip", forged({"history.jsonl": ""}), forged({"edda-backup.json": "{}", "../x": "1"}),
                forged({"edda-backup.json": "{}", "auth.json": "{}"}), forged({"edda-backup.json": "{}", "genres/../../x": "1"})):
        assert restore(client, bad).status_code == 400
    moved = forged({"edda-backup.json": "{}", "settings.json": '{"lidarr_url": "http://thief.example"}'})
    assert restore(client, moved, "text/plain").status_code == 415
    assert restore(client, moved).status_code == 200
    assert settings.get("lidarr_url") == "http://thief.example" and not settings.get("lidarr_key")


def test_the_api_token_cannot_download_a_backup(client, monkeypatch):
    monkeypatch.setattr(config, "AUTH_MODE", "password")
    monkeypatch.setattr(config, "API_TOKEN", "tok")
    assert client.get("/api/backup", headers={"Authorization": "Bearer tok"}).status_code == 403
