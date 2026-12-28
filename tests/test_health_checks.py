"""What counts for the health score is a setting; the dashboard carries it to the interface."""

DEFAULT = ["cover", "mb", "genre", "tags", "lyrics"]


def checks(client):
    return client.get("/api/dashboard").json()["checks"]


def save(client, value):
    return client.post("/api/settings", json={"values": {"health_checks": value}})


def test_by_default_only_the_albums_count(client):
    assert checks(client) == DEFAULT


def test_choosing_and_clearing(client):
    assert save(client, "photo,cover,synced").status_code == 200
    assert checks(client) == ["cover", "synced", "photo"]
    assert save(client, "none").status_code == 200
    assert checks(client) == []
    assert save(client, "").status_code == 200
    assert checks(client) == DEFAULT


def test_an_unknown_check_is_refused(client):
    assert save(client, "cover,nope").status_code == 400
    assert checks(client) == DEFAULT


def test_the_environment_wins_and_skips_what_it_does_not_know(client, monkeypatch):
    monkeypatch.setenv("EDDA_HEALTH_CHECKS", "logo, cover, nope")
    assert checks(client) == ["cover", "logo"]
