"""The whole history can be reached, a page at a time, filtered on the server."""
from edda.store import log_entry


def fill(n):
    for i in range(n):
        kind = {"kind": "lyrics"} if i % 100 == 0 else {}
        log_entry({"id": f"e{i:04d}", "ts": "2026-01-01 00:00:00", "album": f"Artist/Album {i}", "files": [], **kind})


def get(client, **params):
    r = client.get("/api/history", params=params)
    assert r.status_code == 200, r.text
    return [h["id"] for h in r.json()]


def test_older_pages_are_reachable(client):
    fill(450)
    seen, before = [], None
    while True:
        page = get(client, limit=200, **({"before": before} if before else {}))
        seen += page
        assert len(seen) <= 450, "the same page came back"
        if len(page) < 200:
            break
        before = page[-1]
    assert seen == [f"e{i:04d}" for i in range(449, -1, -1)]


def test_filters_look_at_the_whole_history(client):
    fill(450)
    assert get(client, kind="lyrics") == ["e0400", "e0300", "e0200", "e0100", "e0000"]
    assert get(client, q="album 7", limit=5) == ["e0079", "e0078", "e0077", "e0076", "e0075"]
    assert get(client, q="ALBUM 3", kind="tags", limit=1000)[-1] == "e0003"


def test_the_default_answer_is_the_same_as_before(client):
    fill(250)
    assert len(get(client)) == 200
