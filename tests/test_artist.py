"""Artist photo, artist.json info, logo, and the Skald artist endpoint."""
import io
import json

from PIL import Image

from conftest import MUSIC, data_url, image_bytes

A = MUSIC / "Artist A"


def test_artist_photo_upload_and_undo(client):
    r = client.post("/api/artist/image", json={"name": "Artist A", "data": data_url(image_bytes(size=(500, 500)))})
    assert r.status_code == 200
    assert (A / "artist.jpg").exists()
    assert client.get("/api/artist", params={"name": "Artist A"}).json()["image"] is True
    assert client.get("/api/artist/image", params={"name": "Artist A"}).status_code == 200
    thumb = client.get("/api/artist/image", params={"name": "Artist A", "size": 64})
    assert thumb.status_code == 200 and thumb.content[8:12] == b"WEBP"

    client.post(f"/api/undo/{r.json()['history_id']}")
    assert not (A / "artist.jpg").exists()


def test_artist_photo_must_be_big_enough(client):
    r = client.post("/api/artist/image", json={"name": "Artist A", "data": data_url(image_bytes(size=(250, 250)))})
    assert r.status_code == 400


def test_artist_info_is_saved_validated_and_undone(client):
    empty = client.get("/api/artist/info", params={"name": "Artist A"}).json()
    assert empty["summary"] == "" and empty["logo"] is False

    r = client.post("/api/artist/info", json={"name": "Artist A", "summary": " A band. ", "started": "1999",
                                               "ended": "2010", "country": "Norway", "genre": "Black metal; Folk"})
    assert r.status_code == 200
    saved = json.loads((A / "artist.json").read_text())
    assert saved["summary"] == "A band."
    assert saved["genre"] == "Black metal, Folk"

    r = client.post("/api/artist/info", json={"name": "Artist A", "summary": "Changed", "active": True, "ended": "2010"})
    assert json.loads((A / "artist.json").read_text())["ended"] == ""  # active wins over an end year

    hid = client.get("/api/history").json()[0]["id"]
    client.post(f"/api/undo/{hid}")
    assert json.loads((A / "artist.json").read_text())["summary"] == "A band."
    hid = client.get("/api/history").json()[1]["id"]
    client.post(f"/api/undo/{hid}")
    assert not (A / "artist.json").exists()


def test_artist_info_year_checks(client):
    bad = client.post("/api/artist/info", json={"name": "Artist A", "started": "99"})
    assert bad.status_code == 400
    backwards = client.post("/api/artist/info", json={"name": "Artist A", "started": "2010", "ended": "2001"})
    assert backwards.status_code == 400


def test_logo_upload_trims_margins_and_undo(client):
    im = Image.new("RGBA", (1000, 400), (0, 0, 0, 0))
    im.paste((255, 255, 255, 255), (100, 100, 900, 300))
    out = io.BytesIO()
    im.save(out, "PNG")
    r = client.post("/api/artist/logo", json={"name": "Artist A", "data": data_url(out.getvalue(), "image/png")})
    assert r.status_code == 200
    body = r.json()
    assert body["logo"] is True and body["logoSize"] == [800, 200]
    logo = client.get("/api/artist/logo", params={"name": "Artist A"})
    assert logo.status_code == 200 and logo.headers["content-type"] == "image/png"

    hid = client.get("/api/history").json()[0]["id"]
    client.post(f"/api/undo/{hid}")
    assert not (A / "logo.png").exists()


def test_svg_logo_is_kept_as_is(client):
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="4"></svg>'
    r = client.post("/api/artist/logo", json={"name": "Artist A", "data": data_url(svg, "image/svg+xml")})
    assert r.json()["logoSvg"] is True
    assert (A / "logo.svg").read_bytes() == svg


def test_logo_remove(client):
    (A / "logo.png").write_bytes(image_bytes(fmt="PNG"))
    r = client.post("/api/artist/logo", json={"name": "Artist A", "remove": True})
    assert r.json()["logo"] is False
    assert not (A / "logo.png").exists()


def test_skald_artist_finds_the_folder_by_name_or_mbid(client):
    (A / "logo.png").write_bytes(image_bytes(fmt="PNG"))
    by_name = client.get("/api/skald/artist", params={"name": "artist a"}).json()
    assert by_name["folder"] == "Artist A"
    assert by_name["logoUrl"].startswith("/api/artist/logo?name=Artist%20A&v=")
    by_mbid = client.get("/api/skald/artist", params={"mbid": "aaaaaaaa-0000-0000-0000-000000000001"}).json()
    assert by_mbid["folder"] == "Artist A"
    assert client.get("/api/skald/artist", params={"name": "Nobody"}).status_code == 404


def test_logo_candidates_from_theaudiodb(client, no_network):
    logo = Image.new("RGBA", (1200, 300), (0, 0, 0, 0))
    logo.paste((250, 250, 250, 255), (50, 50, 1150, 250))
    buf = io.BytesIO()
    logo.save(buf, "PNG")
    no_network.get(url__startswith="https://www.theaudiodb.com/").respond(
        200, json={"artists": [{"strArtist": "Artist A", "strArtistLogo": "https://r2.theaudiodb.com/logo.png"},
                               {"strArtist": "Artist A", "strArtistLogo": "https://r2.theaudiodb.com/again.png"}]})
    no_network.get("https://r2.theaudiodb.com/logo.png").respond(200, content=buf.getvalue())
    no_network.get("https://r2.theaudiodb.com/again.png").respond(200, content=buf.getvalue())  # the same file
    no_network.get(url__startswith="https://musicbrainz.org/ws/2/artist").respond(200, json={"artists": []})
    r = client.get("/api/artist/logo-candidates", params={"name": "Artist A"})
    assert r.status_code == 200
    (cand,) = r.json()["candidates"]
    assert cand["source"] == "TheAudioDB" and cand["transparent"] is True and cand["ok"] is True
    assert client.get(f"/api/logo-candidate/{cand['id']}.png").status_code == 200
    r = client.post("/api/artist/logo", json={"name": "Artist A", "candidate": cand["id"], "white": True})
    assert r.json()["logo"] is True
