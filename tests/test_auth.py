"""Login, sessions, proxy header, read-only API token, read-only mode, User-Agent, unwritable files."""
import json
import os

import httpx
import pytest
from fastapi.testclient import TestClient

from conftest import MUSIC, reindex
from edda import auth, config
from edda.main import app

MP3 = "Artist A/Album One/01 - First.mp3"
SAVE = {"album": "Artist A/Album One", "changes": [{"file": MP3, "tags": {"title": "X"}}]}


@pytest.fixture
def mode(monkeypatch):
    """Switch the access settings for one test, then run the startup step that reads them."""
    def set_(auth_mode="password", password="", token="", read_only=False, proxies=""):
        monkeypatch.setattr(config, "TRUSTED_PROXIES", proxies)
        monkeypatch.setattr(config, "AUTH_MODE", auth_mode)
        monkeypatch.setattr(config, "PASSWORD", password)
        monkeypatch.setattr(config, "API_TOKEN", token)
        monkeypatch.setattr(config, "READ_ONLY", read_only)
        auth._fails.clear()
        auth.setup()
    yield set_
    monkeypatch.undo()
    auth._state.clear()


def fresh(address="10.0.0.9"):
    return TestClient(app, client=(address, 5000))  # its own cookie jar


def login(c, password="s3cret-pass", user="admin", **kw):
    return c.post("/api/login", json={"username": user, "password": password}, **kw)


def test_password_mode_needs_a_login(mode):
    mode(password="s3cret-pass")
    c = fresh()
    assert c.get("/api/albums").status_code == 401
    r = c.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login.html"
    assert c.get("/login.html").status_code == 200  # the login page and its assets stay public
    assert c.get("/assets/main.js", follow_redirects=False).status_code == 404  # assets: public (and absent here)
    assert c.get("/healthz").status_code == 200
    assert c.get("/api/me").json() == {"user": None, "auth": "password", "readOnly": False}


def test_login_sets_a_session_and_logout_ends_it(mode):
    mode(password="s3cret-pass")
    c = fresh()
    assert c.post("/api/login", json={"username": "admin", "password": "nope"}).status_code == 401
    r = c.post("/api/login", json={"username": "admin", "password": "s3cret-pass"})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie
    assert c.get("/api/albums").status_code == 200
    assert c.get("/api/me").json()["user"] == "admin"
    assert c.post("/api/save", json=SAVE).status_code == 200
    c.post("/api/logout")
    assert c.get("/api/albums").status_code == 401


def test_forged_or_expired_sessions_are_refused(mode, monkeypatch):
    mode(password="s3cret-pass")
    good = auth.make_session("admin")
    assert auth.read_session(good) == "admin"
    payload, sig = good.rsplit(".", 1)
    assert auth.read_session(payload + "." + "0" * len(sig)) is None
    assert auth.read_session("garbage") is None
    monkeypatch.setattr(config, "SESSION_DAYS", -1)
    assert auth.read_session(auth.make_session("admin")) is None


def test_too_many_wrong_passwords_wait(mode):
    mode(password="s3cret-pass")
    c = fresh()
    for _ in range(5):
        c.post("/api/login", json={"username": "admin", "password": "wrong"})
    r = c.post("/api/login", json={"username": "admin", "password": "s3cret-pass"})
    assert r.status_code == 429


def test_generated_password_is_saved_hashed(mode, capsys):
    mode()  # no EDDA_PASSWORD
    out = capsys.readouterr().out
    pw = out.split("admin / ")[1].split()[0]
    stored = json.loads(config.AUTH_FILE.read_text())
    assert pw not in config.AUTH_FILE.read_text()
    assert auth.check_password(pw, stored["password"])
    assert oct(os.stat(config.AUTH_FILE).st_mode)[-3:] == "600"
    assert fresh().post("/api/login", json={"username": "admin", "password": pw}).status_code == 200
    mode()  # restart: the same login is kept, nothing new printed
    assert "created the login" not in capsys.readouterr().out


def test_api_token_reads_but_never_writes(mode):
    mode(password="s3cret-pass", token="tok-123")
    c = fresh()
    h = {"Authorization": "Bearer tok-123"}
    assert c.get("/api/skald/artist", params={"name": "Artist A"}, headers=h).status_code == 200
    assert c.post("/api/save", json=SAVE, headers=h).status_code == 403
    assert c.get("/api/albums", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_proxy_mode_trusts_the_header_only_from_the_proxy(mode):
    mode(auth_mode="proxy", proxies="172.18.0.0/16, 10.0.0.2")
    proxy, stranger = fresh("172.18.0.5"), fresh("192.168.1.50")
    name = {"Remote-User": "ana"}
    assert proxy.get("/api/albums").status_code == 401
    assert proxy.get("/api/albums", headers=name).status_code == 200
    assert fresh("::ffff:10.0.0.2").get("/api/albums", headers=name).status_code == 200
    assert stranger.get("/api/albums", headers=name).status_code == 401
    assert stranger.get("/api/albums", headers={**name, "X-Forwarded-For": "10.0.0.2"}).status_code == 401
    assert login(proxy).status_code == 400


@pytest.mark.parametrize("proxies", ["", "not-an-address"])
def test_proxy_mode_needs_the_proxy_addresses(mode, proxies):
    with pytest.raises(SystemExit):
        mode(auth_mode="proxy", proxies=proxies)


def test_a_short_password_stops_the_app(mode):
    with pytest.raises(SystemExit):
        mode(password="short")


def test_waits_grow_and_each_address_has_its_own(mode, monkeypatch):
    mode(password="s3cret-pass")
    now = [1_000_000.0]
    monkeypatch.setattr(auth.time, "time", lambda: now[0])
    c = fresh()
    for _ in range(5):
        assert login(c, "wrong").status_code == 401
    assert login(c).headers["retry-after"] == "30"
    assert login(fresh("10.0.0.10")).status_code == 200  # someone else is not held back
    now[0] += 31
    assert login(c, "wrong").status_code == 401
    assert login(c).headers["retry-after"] == "60"
    now[0] += 61
    assert login(c).status_code == 200  # the right password clears the count
    assert login(c, "wrong").status_code == 401


def test_guesses_from_many_addresses_slow_the_user_down_but_not_for_long(mode, monkeypatch):
    mode(password="s3cret-pass")
    now = [1_000_000.0]
    monkeypatch.setattr(auth.time, "time", lambda: now[0])
    for i in range(20):
        assert login(fresh(f"10.0.1.{i}"), "wrong").status_code == 401
    assert login(fresh("10.0.2.1")).status_code == 429
    now[0] += 61
    assert login(fresh("10.0.2.1")).status_code == 200


def test_forwarded_address_counts_only_behind_a_trusted_proxy(mode):
    mode(password="s3cret-pass", proxies="172.18.0.0/16")

    def wrong(c, visitor):
        return login(c, "wrong", headers={"X-Forwarded-For": visitor}).status_code

    direct = fresh("192.168.1.50")  # making up a new address each time changes nothing
    assert [wrong(direct, f"1.2.3.{i}") for i in range(6)][-1] == 429
    proxy = fresh("172.18.0.5")  # one visitor, who prefixes made-up addresses
    assert [wrong(proxy, f"9.9.9.{i}, 8.8.8.8") for i in range(6)][-1] == 429
    assert wrong(proxy, "8.8.4.4") == 401  # another visitor behind the same proxy


def test_closing_every_session(mode):
    mode(password="s3cret-pass", read_only=True, token="tok-123")
    one, two = fresh(), fresh()
    assert login(one).status_code == 200 and login(two).status_code == 200
    assert one.post("/api/sessions/end-all", headers={"Authorization": "Bearer tok-123"}).status_code == 403
    old = one.cookies[auth.COOKIE]
    assert one.post("/api/sessions/end-all").status_code == 200  # allowed in read-only mode
    assert two.get("/api/albums").status_code == 401
    assert auth.read_session(old) is None
    mode(password="s3cret-pass")  # a restart keeps them closed
    assert auth.read_session(old) is None
    assert login(two).status_code == 200 and two.get("/api/albums").status_code == 200


def test_changing_the_password_logs_everyone_out(mode, monkeypatch):
    mode()
    old = auth.make_session("admin")
    monkeypatch.setattr("builtins.input", lambda prompt: "")
    monkeypatch.setattr(auth.getpass, "getpass", lambda prompt: "another-pass")
    auth._passwd()
    mode()  # the restart the command asks for
    assert auth.read_session(old) is None


def test_read_only_mode_blocks_every_write(mode):
    mode(auth_mode="none", read_only=True)
    c = fresh()
    assert c.get("/api/albums").status_code == 200
    r = c.post("/api/save", json=SAVE)
    assert r.status_code == 403 and "read-only" in r.json()["detail"]
    assert c.post("/api/lyrics", json={"file": MP3, "text": "x"}).status_code == 403
    assert c.get("/api/me").json()["readOnly"] is True


def test_bad_auth_mode_stops_the_app(mode):
    with pytest.raises(SystemExit):
        mode(auth_mode="open-sesame")


def test_user_agent_names_edda_and_a_contact():
    assert config.UA.startswith("Edda/") and "github.com" in config.UA


def test_retry_after_is_respected(client, no_network, monkeypatch):
    waits = []
    import time
    monkeypatch.setattr(time, "sleep", waits.append)
    no_network.get("https://musicbrainz.org/ws/2/release/abc").mock(side_effect=[
        httpx.Response(503, headers={"Retry-After": "3"}), httpx.Response(200, json={"id": "abc"})])
    from edda.musicbrainz import mb_get
    assert mb_get("release/abc", {}) == {"id": "abc"}
    assert 3.0 in waits


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write anything")
def test_unwritable_files_are_flagged(client):
    os.chmod(MUSIC / MP3, 0o444)
    reindex()
    a = next(a for a in client.get("/api/albums").json()["albums"] if a["path"] == "Artist A/Album One")
    assert "1 file not writable" in a["problems"]
