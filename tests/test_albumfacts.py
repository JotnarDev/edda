"""Skald's "about this album": Wikipedia intro via MusicBrainz + Wikidata, and one fun fact from the AI."""
import httpx
import pytest

from edda.skald import facts as albumfacts

MB = "https://musicbrainz.org/ws/2"
GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent"
INTRO = "Album One is the debut album by Artist A. It was recorded in a lighthouse over three nights."


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    """No saved facts between tests, and the background lookup runs right away."""
    monkeypatch.setattr(albumfacts, "_facts", {})
    monkeypatch.setattr(albumfacts, "_queued", set())

    class Now:
        def __init__(self, target, args, daemon):
            self.run = lambda: target(*args)

        def start(self):
            self.run()
    monkeypatch.setattr(albumfacts.threading, "Thread", Now)


def wiki(no_network, rgid="rg-one", title="Album One (album)"):
    no_network.get(f"{MB}/release-group/{rgid}").respond(200, json={"relations": [
        {"type": "wikidata", "url": {"resource": "https://www.wikidata.org/wiki/Q123"}}]})
    no_network.get("https://www.wikidata.org/wiki/Special:EntityData/Q123.json").respond(
        200, json={"entities": {"Q123": {"sitelinks": {"enwiki": {"title": title}}}}})
    no_network.get(url__startswith="https://en.wikipedia.org/api/rest_v1/page/summary/").respond(200, json={"extract": INTRO})


def ai(no_network, text):
    return no_network.post(GEMINI).respond(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def test_fact_from_the_album_tags_and_kept(client, no_network):
    wiki(no_network)
    call = ai(no_network, '"Artist A recorded it in a lighthouse over three nights."')
    first = client.get("/api/skald/album", params={"artist": "Artist A", "album": "Album One"})
    assert first.status_code == 202 and first.json() == {"pending": True}
    got = client.get("/api/skald/album", params={"artist": "artist a", "album": "Album One"}).json()
    assert got == {"fact": "Artist A recorded it in a lighthouse over three nights.", "about": INTRO,
                   "url": "https://en.wikipedia.org/wiki/Album_One_%28album%29"}
    client.get("/api/skald/album", params={"artist": "Artist A", "album": "Album One"})
    assert call.call_count == 1  # saved: asked once


def test_search_when_the_tags_have_no_ids_and_none_means_no_fact(client, no_network):
    search = no_network.get(f"{MB}/release-group").respond(200, json={"release-groups": [
        {"id": "rg-single", "score": 100, "primary-type": "Single", "count": 9},
        {"id": "rg-stub", "score": 100, "primary-type": "Album", "count": 1},
        {"id": "rg-live", "score": 100, "primary-type": "Album", "secondary-types": ["Live"], "count": 20},
        {"id": "rg-two", "score": 100, "primary-type": "Album", "count": 14},
        {"id": "rg-weak", "score": 40, "primary-type": "Album", "count": 50}]})
    wiki(no_network, rgid="rg-two")
    ai(no_network, "NONE")
    client.get("/api/skald/album", params={"artist": "Artist A", "album": "Album Two"})
    got = client.get("/api/skald/album", params={"artist": "Artist A", "album": "Album Two"}).json()
    assert got["fact"] == "" and got["about"] == INTRO
    assert 'releasegroup:"Album Two"' in search.calls[0].request.url.params["query"]


def test_nothing_on_wikipedia_and_network_trouble(client, no_network):
    no_network.get(f"{MB}/release-group").respond(200, json={"release-groups": []})
    client.get("/api/skald/album", params={"artist": "Nobody", "album": "Nothing"})
    assert client.get("/api/skald/album", params={"artist": "Nobody", "album": "Nothing"}).json() == {
        "fact": "", "about": "", "url": ""}

    no_network.get(f"{MB}/release-group/rg-one").respond(500)
    client.get("/api/skald/album", params={"artist": "Artist A", "album": "Album One"})
    assert albumfacts._facts[albumfacts.fact_key("Artist A", "Album One")]["failed"]
    # Not asked again for ten minutes: Skald gets nothing to show meanwhile.
    assert client.get("/api/skald/album", params={"artist": "Artist A", "album": "Album One"}).json()["about"] == ""


def test_needs_both_names(client):
    assert client.get("/api/skald/album", params={"artist": "Artist A"}).status_code == 400


def test_a_busy_ai_keeps_the_intro_and_the_fact_is_asked_again(client, no_network):
    wiki(no_network)
    answer = {"candidates": [{"content": {"parts": [{"text": "Recorded in a lighthouse."}]}}]}
    no_network.post(GEMINI).mock(side_effect=[httpx.Response(500), httpx.Response(200, json=answer)])
    client.get("/api/skald/album", params={"artist": "Artist A", "album": "Album One"})
    got = client.get("/api/skald/album", params={"artist": "Artist A", "album": "Album One"}).json()
    assert got["fact"] == "" and got["about"] == INTRO
    key = albumfacts.fact_key("Artist A", "Album One")
    albumfacts._facts[key]["t"] -= albumfacts.RETRY_FAILED + 1  # ten minutes later
    assert client.get("/api/skald/album", params={"artist": "Artist A", "album": "Album One"}).json()["about"] == INTRO
    assert albumfacts._facts[key]["fact"] == "Recorded in a lighthouse." and "ai_failed" not in albumfacts._facts[key]


ONE = "Artist A/Album One"


def test_edda_page_shows_edits_and_looks_up_again(client, no_network):
    wiki(no_network)
    ai(no_network, "Recorded in a lighthouse.")
    got = client.get("/api/album/facts", params={"path": ONE}).json()
    assert got["artist"] == "Artist A" and got["album"] == "Album One" and got["fact"] == "Recorded in a lighthouse."

    mine = client.post("/api/album/facts", json={"path": ONE, "fact": " My own fact. ", "about": "My text."}).json()
    assert mine["manual"] and mine["fact"] == "My own fact."
    # Skald gets your text, and it is never replaced by a lookup
    assert client.get("/api/skald/album", params={"artist": "Artist A", "album": "Album One"}).json() == {
        "fact": "My own fact.", "about": "My text.", "url": ""}
    albumfacts._facts[albumfacts.fact_key("Artist A", "Album One")]["t"] = 0
    assert client.get("/api/album/facts", params={"path": ONE}).json()["fact"] == "My own fact."

    again = client.post("/api/album/facts/refresh", json={"path": ONE}).json()
    assert not again["manual"] and again["fact"] == "Recorded in a lighthouse." and again["url"].startswith("https://en.wikipedia.org/")
    assert client.get("/api/album/facts", params={"path": "Nope/Nothing"}).status_code == 404


def test_nothing_of_it_runs_with_skald_off(client, no_network, monkeypatch):
    """The fun facts belong to the Skald module: off means no endpoint and no lookup."""
    from edda import config
    monkeypatch.setattr(config, "SKALD", False)
    album = {"path": "Artist A/Album One"}
    assert client.get("/api/album/facts", params=album).status_code == 404
    assert client.post("/api/album/facts", json={**album, "fact": "x"}).status_code == 404
    assert client.post("/api/album/facts/refresh", json=album).status_code == 404
    assert client.get("/api/skald/album", params={"artist": "Artist A", "album": "Album One"}).status_code == 404
    assert not no_network.calls
