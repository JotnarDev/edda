"""Downloads stay on the internet, security headers, and no public API docs."""
import pytest

from conftest import MUSIC, data_url, image_bytes, tags_of
from edda import config, covers, library

PRIVATE = ["http://192.168.1.1/", "http://127.0.0.1/a.png", "http://[::1]/", "http://169.254.169.254/",
           "http://100.64.0.1/", "http://[::ffff:127.0.0.1]/", "https://example.com:4533/a.png"]


def preview(client, url, **kw):
    return client.get("/api/preview", params={"url": url}, **kw)


@pytest.mark.parametrize("url", PRIVATE)
def test_links_into_the_home_network_are_refused(client, no_network, url):
    r = preview(client, url)
    assert r.status_code == 400 and r.json()["detail"] == "could not download the image"
    assert not no_network.calls


def test_a_name_that_points_home_is_refused(client, no_network, monkeypatch):
    monkeypatch.setattr(covers, "_addresses", lambda host: ["93.184.216.34", "10.0.0.5"])
    assert preview(client, "https://example.com/a.png").status_code == 400
    assert not no_network.calls


def test_redirects_are_followed_only_while_they_stay_public(client, no_network):
    no_network.get("https://example.com/ok").respond(302, headers={"location": "/a.png"})
    no_network.get("https://example.com/a.png").respond(200, content=image_bytes(fmt="PNG"))
    assert preview(client, "https://example.com/ok").status_code == 200
    home = no_network.get("http://192.168.1.1/admin").respond(200)
    no_network.get("https://example.com/bad").respond(302, headers={"location": "http://192.168.1.1/admin"})
    assert preview(client, "https://example.com/bad").status_code == 400
    assert not home.called


def test_the_api_token_cannot_make_the_server_fetch_links(client, monkeypatch):
    monkeypatch.setattr(config, "AUTH_MODE", "password")
    monkeypatch.setattr(config, "API_TOKEN", "tok")
    r = preview(client, "https://example.com/a.png", headers={"Authorization": "Bearer tok"})
    assert r.status_code == 403


def test_headers_on_every_answer(client):
    for path in ("/api/albums", "/healthz", "/api/nothing"):
        h = client.get(path).headers
        assert "script-src 'self'" in h["content-security-policy"] and "frame-ancestors 'none'" in h["content-security-policy"]
        assert h["x-content-type-options"] == "nosniff" and h["referrer-policy"] == "same-origin"


def test_an_svg_logo_is_sandboxed(client):
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    client.post("/api/artist/logo", json={"name": "Artist A", "data": data_url(svg, "image/svg+xml")})
    r = client.get("/api/artist/logo", params={"name": "Artist A"})
    assert r.headers["content-security-policy"].endswith("sandbox")


def test_no_public_api_docs(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_tags_changed_by_another_program_are_noticed(client):
    import mutagen

    f = MUSIC / "Artist A/Album One/01 - First.mp3"
    m = mutagen.File(f, easy=True)
    m.tags["genre"] = "Doom"
    m.save()
    assert tags_of("Artist A/Album One/01 - First.mp3")["genre"] == ["Doom"]
    library.build_index(full=False)  # what the watcher runs; the folder's date did not change
    albums = {a["path"]: a for a in client.get("/api/albums").json()["albums"]}
    assert albums["Artist A/Album One"]["genre"] == "Doom"
