"""Reading the library: index, album view, formats, covers, problems, path safety."""
import shutil

from conftest import MUSIC, image_bytes, reindex
from edda import covers, library
from edda.config import DATA


def albums_by_path(client):
    r = client.get("/api/albums")
    assert r.status_code == 200
    body = r.json()
    assert body["ready"] is True
    return {a["path"]: a for a in body["albums"]}


def test_index_lists_every_album_folder(client):
    albums = albums_by_path(client)
    assert set(albums) == {"Artist A/Album One", "Artist A/Album Two", "Artist B/Mixed Bag"}
    one = albums["Artist A/Album One"]
    assert one["artist"] == "Artist A"
    assert one["album"] == "Album One"
    assert one["date"] == "2001"
    assert one["genre"] == "Rock"
    assert one["tracks"] == 2
    assert one["rgid"] == "rg-one"
    assert one["artistid"] == "aaaaaaaa-0000-0000-0000-000000000001"
    assert one["first"] == "Artist A/Album One/01 - First.mp3"


def test_problems_are_detected(client):
    albums = albums_by_path(client)
    assert albums["Artist A/Album One"]["problems"] == ["no cover"]
    assert albums["Artist A/Album Two"]["problems"] == []  # cover.jpg in the folder counts
    mixed = albums["Artist B/Mixed Bag"]["problems"]
    assert "album differs between tracks" in mixed
    assert "missing track numbers" in mixed
    assert "no cover" in mixed


def test_album_view_sorts_tracks_and_reads_every_format(client):
    r = client.get("/api/album", params={"path": "Artist B/Mixed Bag"})
    assert r.status_code == 200
    body = r.json()
    titles = [t["tags"].get("title") for t in body["tracks"]]
    assert titles == ["Apple", "Opus", "Vorbis"]  # the one without a track number goes last
    for t in body["tracks"]:
        assert "error" not in t
        assert t["length"] == 1
    assert "album" in body["album_fields"] and "title" in body["track_fields"]


def test_album_view_of_missing_folder_is_404(client):
    assert client.get("/api/album", params={"path": "Nobody/Nothing"}).status_code == 404


def test_paths_outside_the_library_are_refused(client):
    for path in ("../etc", "/etc", "Artist A/../../etc"):
        r = client.get("/api/album", params={"path": path})
        assert r.status_code == 400, path
    assert client.get("/api/cover", params={"file": "../../etc/passwd"}).status_code == 400


def test_incremental_index_picks_up_new_and_removed_folders(client):
    shutil.copytree(MUSIC / "Artist A/Album One", MUSIC / "Artist C/New One")
    library.build_index(full=False)
    assert "Artist C/New One" in albums_by_path(client)
    shutil.rmtree(MUSIC / "Artist C")
    library.build_index(full=False)
    assert "Artist C/New One" not in albums_by_path(client)


def test_index_is_cached_on_disk():
    reindex()
    assert (DATA / "index.json").exists()


def test_folder_cover_wins_and_thumbnails_are_webp(client):
    r = client.get("/api/cover", params={"file": "Artist A/Album Two/01 - Only.flac"})
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content == (MUSIC / "Artist A/Album Two/cover.jpg").read_bytes()
    t = client.get("/api/cover", params={"file": "Artist A/Album Two/01 - Only.flac", "size": 100, "v": "1"})
    assert t.status_code == 200
    assert t.content[8:12] == b"WEBP"
    assert "immutable" in t.headers["cache-control"]


def test_cover_of_album_without_one_is_404(client):
    assert client.get("/api/cover", params={"file": "Artist A/Album One/01 - First.mp3"}).status_code == 404


def test_artist_page_lists_albums_and_most_common_mbid(client):
    r = client.get("/api/artist", params={"name": "Artist A"})
    assert r.status_code == 200
    body = r.json()
    assert body["mbid"] == "aaaaaaaa-0000-0000-0000-000000000001"
    assert {a["path"] for a in body["albums"]} == {"Artist A/Album One", "Artist A/Album Two"}
    assert body["image"] is False


def test_artist_endpoints_need_a_top_level_folder(client):
    assert client.get("/api/artist", params={"name": "Artist A/Album One"}).status_code == 400
    assert client.get("/api/artist", params={"name": "Nobody"}).status_code == 400


def test_healthz_and_static_page(client):
    assert client.get("/healthz").json() == {"ok": True, "index_ready": True}
    r = client.get("/")
    assert r.status_code == 200
    assert "<html" in r.text.lower()


def test_unreadable_file_is_reported_not_fatal(client):
    (MUSIC / "Artist A/Album One/03 - Broken.mp3").write_bytes(b"not audio at all" * 10)
    r = client.get("/api/album", params={"path": "Artist A/Album One"})
    assert r.status_code == 200
    assert len(r.json()["tracks"]) == 3
    reindex()  # one broken file used to make the whole library index fail
    assert len(albums_by_path(client)) == 3


def test_image_normalization():
    raw = image_bytes(size=(3000, 2000))
    out, mime = covers.normalize_image(raw)
    assert mime == "image/jpeg"
    import io

    from PIL import Image
    assert max(Image.open(io.BytesIO(out)).size) == covers.MAX_COVER
    png, mime = covers.normalize_image(image_bytes(size=(600, 600), color=(0, 0, 0, 0), fmt="PNG", mode="RGBA"))
    assert mime == "image/png"
