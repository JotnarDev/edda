"""Playing a song for the lyrics synchronizer: ranges, only audio inside the library, not for the API token."""
from test_auth import MP3, fresh, login, mode  # noqa: F401  (mode is a fixture)

from conftest import MUSIC


def test_serves_the_song_and_parts_of_it(client):
    whole = client.get("/api/audio", params={"file": MP3})
    assert whole.status_code == 200 and whole.headers["content-type"] == "audio/mpeg"
    assert whole.content == (MUSIC / MP3).read_bytes()
    part = client.get("/api/audio", params={"file": MP3}, headers={"Range": "bytes=10-19"})
    assert part.status_code == 206 and part.content == whole.content[10:20]


def test_only_audio_inside_the_library(client):
    (MUSIC / "Artist A/Album One/notes.txt").write_text("private")
    assert client.get("/api/audio", params={"file": "Artist A/Album One/notes.txt"}).status_code == 404
    assert client.get("/api/audio", params={"file": "../outside.mp3"}).status_code == 400
    assert client.get("/api/audio", params={"file": "Artist A/missing.mp3"}).status_code == 404


def test_needs_a_login_and_refuses_the_api_token(mode):  # noqa: F811
    mode(password="s3cret-pass", token="tok-123")
    c = fresh()
    assert c.get("/api/audio", params={"file": MP3}).status_code == 401
    assert c.get("/api/audio", params={"file": MP3}, headers={"Authorization": "Bearer tok-123"}).status_code == 403
    assert login(c).status_code == 200
    assert c.get("/api/audio", params={"file": MP3}).status_code == 200
