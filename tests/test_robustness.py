"""Stopping cleanly, MusicBrainz failures, oversized requests and the saved Navidrome password."""
import asyncio
import threading
import time

import httpx
import pytest

from edda import limits, lyrics, settings, store, translation
from edda.main import app, finish_writes, lifespan
from edda.musicbrainz import mb_get

real_sleep = time.sleep  # the no_sleep fixture replaces time.sleep


@pytest.fixture(autouse=True)
def not_stopping():
    yield
    store.stopping.clear()


def test_stopping_waits_for_the_write_in_progress():
    holding, finished = threading.Event(), []

    def write():
        with store._lock:
            holding.set()
            real_sleep(0.2)
            finished.append(True)

    threading.Thread(target=write).start()
    holding.wait()
    assert finish_writes(5)
    assert finished and not store._lock.acquire(blocking=False)  # held until the process ends
    store._lock.release()


def test_stopping_waits_for_a_job_to_log_its_work():
    translation._tr.update(running=True, stop=False)

    def job():
        while not translation._tr["stop"]:
            real_sleep(0.01)
        real_sleep(0.1)
        translation._tr["running"] = False

    threading.Thread(target=job).start()
    assert finish_writes(5)
    assert not translation._tr["running"]
    store._lock.release()


def test_stopping_gives_up_after_the_time_limit():
    with store._lock:
        assert not finish_writes(0.1)


def test_a_stopping_app_fetches_no_more_lyrics():
    store.stopping.set()
    assert lyrics.fetch_album_lyrics(lyrics.FetchLyricsRequest(album="Artist A/Album One"))["none"] == 0


def test_the_lifespan_runs_and_stops(monkeypatch):
    calls = []
    monkeypatch.setattr("edda.main.startup", lambda: calls.append("start"))
    monkeypatch.setattr("edda.main.finish_writes", lambda: calls.append("stop") or True)

    async def run():
        async with lifespan(app):
            calls.append("running")

    asyncio.run(run())
    assert calls == ["start", "running", "stop"]


@pytest.mark.parametrize("answer", [httpx.Response(500), httpx.Response(502), httpx.ConnectError("no route")])
def test_musicbrainz_failures_are_reported_as_unavailable(client, no_network, answer):
    route = no_network.get(url__startswith="https://musicbrainz.org/ws/2/release")
    route.mock(side_effect=answer) if isinstance(answer, Exception) else route.mock(return_value=answer)
    r = client.get("/api/mb/search", params={"album": "Album One"})
    assert r.status_code == 503 and "not available" in r.json()["detail"]
    with pytest.raises(Exception, match="not available"):
        mb_get("release/abc", {})


@pytest.mark.parametrize("path", ["/api/save", "/api/login"])
def test_a_huge_body_is_refused(client, path):
    headers = {"Content-Type": "application/json"}
    r = client.post(path, content=b"x" * (limits.MAX_BODY + 1), headers=headers)
    assert r.status_code == 413
    chunks = (b"x" * 1_000_000 for _ in range(41))  # sent in pieces, with no Content-Length
    r = client.post(path, content=chunks, headers=headers)
    assert r.status_code == 413 and "too large" in r.json()["detail"]
    assert r.headers["x-content-type-options"] == "nosniff"


def test_the_saved_navidrome_password_does_not_follow_a_new_address(client, no_network):
    def save(**values):
        return client.post("/api/settings", json={"values": values})

    first = {"navidrome_url": "http://navidrome:4533", "navidrome_user": "ana", "navidrome_password": "secret"}
    assert save(**first).status_code == 200
    assert save(navidrome_url="http://elsewhere:4533").status_code == 400
    assert save(navidrome_user="bob").status_code == 400
    assert settings.get("navidrome_url") == "http://navidrome:4533" and settings.get("navidrome_user") == "ana"
    assert save(navidrome_url="http://navidrome:4533/", navidrome_user="ana").status_code == 200  # the same server
    assert save(navidrome_rescan=False).status_code == 200
    assert save(navidrome_url="").status_code == 200  # disconnecting sends nothing anywhere
    assert save(navidrome_url="http://elsewhere:4533").status_code == 400  # not by way of an empty address either
    assert save(navidrome_url="http://elsewhere:4533", navidrome_password="secret").status_code == 200


def test_a_password_from_the_environment_stays_with_its_server(client, monkeypatch):
    monkeypatch.setenv("NAVIDROME_PASSWORD", "secret")
    r = client.post("/api/settings", json={"values": {"navidrome_url": "http://elsewhere:4533"}})
    assert r.status_code == 400 and "NAVIDROME_URL" in r.json()["detail"]
