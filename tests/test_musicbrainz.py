"""MusicBrainz search/release mapping, retries, discography matching, AI summary, dashboard."""
import json

import httpx
import respx

from conftest import MUSIC
from edda import autofill
from edda.config import DATA

MB = "https://musicbrainz.org/ws/2"
ARTIST_ID = "aaaaaaaa-0000-0000-0000-000000000001"
GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent"


def release(id_, tracks, date="2001", status="Official", score=100):
    return {"id": id_, "title": "Album One", "date": date, "country": "NO", "status": status, "score": score,
            "artist-credit": [{"name": "Artist A", "artist": {"id": ARTIST_ID, "name": "Artist A"}}],
            "media": [{"format": "CD", "track-count": tracks}], "release-group": {"primary-type": "Album"},
            "label-info": [{"label": {"name": "Label"}}]}


def test_search_puts_same_track_count_and_year_first(client, no_network):
    no_network.get(f"{MB}/release").respond(200, json={"releases": [
        release("wrong-count", 10, score=100), release("other-year", 2, date="2015"), release("best", 2, date="2001-05-02"),
    ]})
    r = client.get("/api/mb/search", params={"artist": "Artist A", "album": "Album One", "tracks": 2, "year": "2001"})
    assert [x["id"] for x in r.json()] == ["best", "other-year", "wrong-count"]


def test_search_retries_without_edition_notes(client, no_network):
    queries = []

    def answer(request):
        q = request.url.params["query"]
        queries.append(q)
        return httpx.Response(200, json={"releases": [release("x", 2)] if "Deluxe" not in q else []})

    no_network.get(f"{MB}/release").mock(side_effect=answer)
    r = client.get("/api/mb/search", params={"artist": "Artist A", "album": "Album One (Deluxe Edition)"})
    assert [x["id"] for x in r.json()] == ["x"]
    assert queries[1] == 'release:"Album One" AND artist:"Artist A"'


def test_busy_musicbrainz_is_retried_then_reported(client, no_network):
    route = no_network.get(f"{MB}/release/abc").mock(side_effect=[httpx.Response(503), httpx.Response(503),
                                                                  httpx.Response(200, json=release("abc", 2))])
    assert client.get("/api/mb/release/abc").status_code == 200
    assert route.call_count == 3
    no_network.get(f"{MB}/release/busy").respond(503)
    assert client.get("/api/mb/release/busy").status_code == 503
    no_network.get(f"{MB}/release/gone").respond(404)
    assert client.get("/api/mb/release/gone").status_code == 404


def test_user_agent_is_sent(client, no_network):
    route = no_network.get(f"{MB}/release/abc").respond(200, json=release("abc", 2))
    client.get("/api/mb/release/abc")
    assert route.calls.last.request.headers["user-agent"].startswith("Edda/")


def test_release_is_mapped_to_tag_fields(client, no_network):
    rel = release("rel-1", 2)
    rel.update({"release-group": {"id": "rg-1", "primary-type": "Album", "first-release-date": "2000-01-01",
                                  "genres": [{"name": "black metal", "count": 5}]},
                "label-info": [{"label": {"name": "Label"}, "catalog-number": "CAT 1"}],
                "cover-art-archive": {"front": True},
                "media": [{"position": 1, "format": "CD", "track-count": 2, "tracks": [
                    {"id": "t1", "position": 1, "title": "First", "length": 61000, "recording": {"id": "rec1"}},
                    {"id": "t2", "position": 2, "title": "Second", "length": 1000, "recording": {"id": "rec2"}},
                ]}]})
    no_network.get(f"{MB}/release/rel-1").respond(200, json=rel)
    body = client.get("/api/mb/release/rel-1").json()
    a = body["album"]
    assert a["album"] == "Album One" and a["albumartist"] == "Artist A"
    assert a["originaldate"] == "2000-01-01" and a["musicbrainz_albumtype"] == "album"
    assert a["organization"] == "Label" and a["catalognumber"] == "CAT 1"
    assert a["musicbrainz_releasegroupid"] == "rg-1" and a["genre"] == "Black Metal"
    assert a["musicbrainz_albumartistid"] == ARTIST_ID
    t1 = body["tracks"][0]
    assert t1["length"] == 61
    assert t1["tags"]["tracknumber"] == "1/2" and t1["tags"]["discnumber"] == "1/1"
    assert t1["tags"]["musicbrainz_trackid"] == "rec1" and t1["tags"]["musicbrainz_releasetrackid"] == "t1"
    assert body["cover"]["full"].endswith("/rel-1/front-1200")


def test_mb_artist_facts(client, no_network):
    no_network.get(f"{MB}/artist/{ARTIST_ID}").respond(200, json={
        "name": "Artist A", "type": "Group", "life-span": {"begin": "1991-02", "ended": True, "end": "2004"},
        "area": {"name": "Norway"}, "begin-area": {"name": "Bergen"},
        "genres": [{"name": "black metal", "count": 3}, {"name": "folk", "count": 9}],
        "relations": [{"type": "wikidata", "url": {"resource": "https://www.wikidata.org/wiki/Q42"}}]})
    r = client.get("/api/mb/artist", params={"mbid": ARTIST_ID}).json()
    assert r["type"] == "Band" and r["started"] == "1991" and r["ended"] == "2004" and r["active"] is False
    assert r["country"] == "Bergen, Norway" and r["genre"] == "Folk, Black metal" and r["qid"] == "Q42"


def disco_groups():
    return {"release-group-count": 3, "release-groups": [
        {"id": "rg-one", "title": "Album One", "primary-type": "Album", "first-release-date": "2001-05-02"},
        {"id": "rg-two", "title": "Album Two (Remastered)", "primary-type": "Album", "first-release-date": "2005"},
        {"id": "rg-three", "title": "Missing One", "primary-type": "Album", "first-release-date": "2008"},
        {"id": "rg-live", "title": "Live", "primary-type": "Album", "secondary-types": ["Live"], "first-release-date": "2009"},
        {"id": "rg-future", "title": "Next", "primary-type": "Album", "first-release-date": "2999-01-01"},
    ]}


def test_discography_matches_by_id_then_title_and_is_cached(client, no_network):
    route = no_network.get(f"{MB}/release-group").respond(200, json=disco_groups())
    r = client.get("/api/mb/discography", params={"name": "Artist A", "mbid": ARTIST_ID}).json()
    have = {g["id"]: (g["have"], g["how"]) for g in r["groups"]}
    assert have["rg-one"] == ("Artist A/Album One", "id")
    assert have["rg-two"] == ("Artist A/Album Two", "title")
    assert have["rg-three"] == (None, None)
    assert r["unmatched"] == []
    client.get("/api/mb/discography", params={"name": "Artist A", "mbid": ARTIST_ID})
    assert route.call_count == 1  # second time from the cache
    assert json.loads((DATA / "discography-cache.json").read_text())["names"] == {"Artist A": ARTIST_ID}


def test_skald_discography_summary(client, no_network):
    no_network.get(f"{MB}/release-group").respond(200, json=disco_groups())
    r = client.get("/api/skald/discography", params={"name": "Artist A"}).json()
    assert r["artistMbid"] == ARTIST_ID
    assert r["summary"]["studio"] == {"have": 2, "total": 3}  # the future one is not counted
    assert r["summary"]["live"] == {"have": 0, "total": 1}
    assert r["complete"] is False
    future = next(g for g in r["groups"] if g["id"] == "rg-future")
    assert future["upcoming"] is True


def test_dashboard_uses_only_the_saved_discography(client, no_network):
    d = client.get("/api/dashboard").json()
    a = next(x for x in d["artists"] if x["name"] == "Artist A")
    assert a["disco"] is None and a["mbid"] == ARTIST_ID
    assert [x["album"] for x in a["albums"]] == ["Album One", "Album Two"]
    assert a["albums"][1]["cover"] is True and a["albums"][0]["cover"] is False

    no_network.get(f"{MB}/release-group").respond(200, json=disco_groups())
    client.get("/api/mb/discography", params={"name": "Artist A", "mbid": ARTIST_ID})
    a = next(x for x in client.get("/api/dashboard").json()["artists"] if x["name"] == "Artist A")
    assert a["disco"]["have"] == 2 and a["disco"]["total"] == 3
    assert a["disco"]["missing"] == [{"title": "Missing One", "year": "2008"}]


def test_ai_summary_uses_musicbrainz_and_wikipedia(client, no_network):
    no_network.get(f"{MB}/artist/{ARTIST_ID}").respond(200, json={
        "name": "Artist A", "type": "Group", "life-span": {"begin": "1991"},
        "relations": [{"type": "wikidata", "url": {"resource": "https://www.wikidata.org/wiki/Q42"}}]})
    no_network.get("https://www.wikidata.org/wiki/Special:EntityData/Q42.json").respond(
        200, json={"entities": {"Q42": {"sitelinks": {"enwiki": {"title": "Artist A"}}}}})
    no_network.get("https://en.wikipedia.org/api/rest_v1/page/summary/Artist_A").respond(200, json={"extract": "A band."})
    gem = no_network.post(GEMINI).respond(200, json={"candidates": [{"content": {"parts": [{"text": '"**A** band from 1991."'}]}}]})
    r = client.post("/api/artist/ai-summary", json={"name": "Artist A", "mbid": ARTIST_ID}).json()
    assert r == {"summary": "A band from 1991.", "grounded": True, "model": "test-model"}
    prompt = json.loads(gem.calls.last.request.content)["contents"][0]["parts"][0]["text"]
    assert "Wikipedia: A band." in prompt and "started: 1991" in prompt


def test_autofill_fills_facts_and_summary(client, no_network):
    no_network.get(f"{MB}/artist/{ARTIST_ID}").respond(200, json={
        "name": "Artist A", "type": "Group", "life-span": {"begin": "1991"}, "area": {"name": "Norway"},
        "genres": [{"name": "rock", "count": 1}]})
    no_network.post(GEMINI).respond(200, json={"candidates": [{"content": {"parts": [{"text": "Summary."}]}}]})
    no_network.get(url__startswith="https://www.theaudiodb.com/").respond(200, json={"artists": None})
    autofill.autofill_run(autofill.AutoFillRequest(names=["Artist A"]))
    info = json.loads((MUSIC / "Artist A/artist.json").read_text())
    assert info["summary"] == "Summary." and info["country"] == "Norway" and info["type"] == "Band"
    status = client.get("/api/artists/autofill").json()
    assert status["running"] is False and status["done"] == 1
    assert "facts" in status["log"][0] and "no usable logo found" in status["log"][0]


@respx.mock
def test_search_lists_more_editions_of_the_same_title_only(client):
    near = [{"id": f"n{i}", "title": "Album One", "score": 100 - i} for i in range(15)]
    more = [{"id": "vinyl", "title": "Album One", "score": 95, "media": [{"format": '12" Vinyl'}]},
            {"id": "unrelated", "title": "Something else", "score": 40}]
    respx.get(url__startswith="https://musicbrainz.org/ws/2/release").respond(json={"releases": near + more})
    found = {r["id"] for r in client.get("/api/mb/search", params={"album": "Album One"}).json()}
    assert "vinyl" in found and "unrelated" not in found and len(found) == 16
    closest = client.get("/api/mb/search", params={"album": "Album One", "editions": False}).json()
    assert len(closest) == 15 and "vinyl" not in {r["id"] for r in closest}
