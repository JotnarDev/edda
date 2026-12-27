"""Digital covers from iTunes and Deezer."""
import httpx
import pytest
from test_arrivals import ONE, mock_world

from conftest import MUSIC, image_bytes
from edda import arrivals, config, covers, digital

ITUNES = "https://itunes.apple.com/search"
DEEZER = "https://api.deezer.com/search/album"
APPLE = "https://is1-ssl.mzstatic.com/a/100x100bb.jpg"
BIG = "https://is1-ssl.mzstatic.com/a/1400x1400bb.jpg"


def itunes(title="Album One", artist="Artist A", tracks=2):
    return {"results": [{"artistName": artist, "collectionName": title, "trackCount": tracks, "artworkUrl100": APPLE}]}


def mock_stores(net, apple=None, deezer=None):
    net.get(ITUNES).mock(return_value=httpx.Response(200, json=apple or itunes()))
    net.get(DEEZER).mock(return_value=httpx.Response(200, json=deezer or {"data": []}))


def test_off_unless_turned_on():
    assert config.DIGITAL_COVERS is False


@pytest.fixture
def turned_on(monkeypatch):
    monkeypatch.setattr(config, "DIGITAL_COVERS", True)


def test_lists_only_matching_releases_with_the_same_track_count_first(client, no_network, turned_on):
    deezer = {"data": [
        {"artist": {"name": "Artist A"}, "title": "Album One (Deluxe)", "nb_tracks": 9, "cover_xl": "https://d/deluxe.jpg"},
        {"artist": {"name": "Somebody Else"}, "title": "Album One", "nb_tracks": 2, "cover_xl": "https://d/other.jpg"},
        {"artist": {"name": "Artist A"}, "title": "Another Album", "nb_tracks": 2, "cover_xl": "https://d/no.jpg"}]}
    mock_stores(no_network, deezer=deezer)
    got = client.get("/api/covers/digital", params={"artist": "Artist A", "album": "Album One", "tracks": 2}).json()
    assert [(x["source"], x["full"], x["same_tracks"]) for x in got] == [("iTunes", BIG, True), ("Deezer", "https://d/deluxe.jpg", False)]


def test_a_store_that_fails_is_skipped(client, no_network, turned_on):
    no_network.get(ITUNES).respond(503)
    no_network.get(DEEZER).respond(200, content=b"not json")
    assert client.get("/api/covers/digital", params={"artist": "Artist A", "album": "Album One"}).json() == []


def test_can_be_turned_off(client, monkeypatch):
    monkeypatch.setattr(config, "DIGITAL_COVERS", False)  # no_network would fail any call
    assert client.get("/api/covers/digital", params={"artist": "Artist A", "album": "Album One"}).json() == []


def process(net, store_colour):
    mock_world(net)
    mock_stores(net)
    net.get(BIG).respond(200, content=image_bytes(size=(1000, 1000), color=store_colour))
    arrivals.run([ONE], organize=False)
    return covers.Image.open(covers.io.BytesIO(covers.cover_bytes(MUSIC / ONE / "01 - First.mp3")))


def test_new_arrival_takes_the_digital_picture_when_it_is_the_same_artwork(client, no_network, turned_on):
    reference = covers.Image.open(covers.io.BytesIO(image_bytes())).convert("RGB")
    assert process(no_network, reference.getpixel((0, 0))).size == (1000, 1000)


def test_new_arrival_keeps_the_archive_front_when_the_store_shows_something_else(client, no_network, turned_on):
    assert process(no_network, (250, 250, 0, 255)).size != (1000, 1000)


def test_look_alike_tells_colour_variants_apart():
    green, white = image_bytes(color=(40, 200, 40, 255)), image_bytes(color=(235, 235, 235, 255))
    assert digital.look_alike(green, green) and not digital.look_alike(green, white)
