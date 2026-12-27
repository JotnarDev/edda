"""Image thumbnails are WebP, and a browser that already has an image is told so (304)."""
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from PIL import Image

from conftest import data_url, image_bytes

COVER = {"file": "Artist A/Album Two/01 - Only.flac"}


@pytest.mark.parametrize("params", [COVER, {**COVER, "size": 100}])
def test_covers_answer_not_modified(client, params):
    first = client.get("/api/cover", params=params)
    etag = first.headers["etag"]
    assert first.status_code == 200
    again = client.get("/api/cover", params=params, headers={"If-None-Match": f'W/{etag}, "other"'})
    assert again.status_code == 304 and not again.content and again.headers["etag"] == etag
    assert client.get("/api/cover", params=params, headers={"If-None-Match": '"other"'}).status_code == 200


def test_thumbnails_are_webp(client):
    client.post("/api/artist/image", json={"name": "Artist A", "data": data_url(image_bytes(size=(500, 500)))})
    for url, params in (("/api/cover", {**COVER, "size": 100}), ("/api/artist/image", {"name": "Artist A", "size": 64})):
        r = client.get(url, params=params)
        assert r.headers["content-type"] == "image/webp" and r.content[8:12] == b"WEBP"
    photo = client.get("/api/artist/image", params={"name": "Artist A"})
    assert client.get("/api/artist/image", params={"name": "Artist A"},
                      headers={"If-None-Match": photo.headers["etag"]}).status_code == 304


def test_two_requests_for_a_new_thumbnail_at_once_both_get_it(client, monkeypatch):
    """After a save the page asks for the new thumbnail twice almost at once: neither may get "bad cover"."""
    both_written = threading.Barrier(2, timeout=10)
    save = Image.Image.save

    def save_then_wait(self, *args, **kwargs):
        save(self, *args, **kwargs)
        both_written.wait()

    monkeypatch.setattr(Image.Image, "save", save_then_wait)
    with ThreadPoolExecutor(2) as pool:
        got = list(pool.map(lambda _: client.get("/api/cover", params={**COVER, "size": 100}), range(2)))
    assert [r.status_code for r in got] == [200, 200]
