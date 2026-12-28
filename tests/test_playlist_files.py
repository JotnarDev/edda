""".m3u files follow the songs when albums are renamed or set aside, and undo puts them back byte for byte."""
import shutil

from conftest import MUSIC, reindex

ONE = "Artist A/Album One"
TPL = "{albumartist}/{album} ({year})/{track} {title}"
NEW = "Artist A/Album One (2001)"
COPY = "Artist A/Album One again"


def write(path, text, encoding="utf-8"):
    f = MUSIC / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(text.encode(encoding))
    reindex()
    return f


def organize(client, albums=(ONE,), template=TPL):
    r = client.post("/api/organize/apply", json={"albums": list(albums), "template": template}).json()
    assert r["done"] and not r["errors"], r
    return r


def undo(client, hid):
    r = client.post(f"/api/undo/{hid}")
    assert r.status_code == 200, r.text


def test_a_playlist_elsewhere_follows_and_comes_back_exactly(client):
    before = ("#EXTM3U\r\n#EXTINF:1,First\r\n../Artist A/Album One/01 - First.mp3\r\n"
              "..\\Artist A\\Album One\\02 - Second.mp3\r\n../Artist A/Album Two/01 - Only.flac\r\n"
              "http://radio/01 - First.mp3\r\n")
    f = write("Playlists/mix.m3u8", "\ufeff" + before)
    r = organize(client)
    assert f.read_bytes().decode("utf-8") == "\ufeff" + (
        before.replace("../Artist A/Album One/01 - First.mp3", f"../{NEW}/01 First.mp3")
        .replace("..\\Artist A\\Album One\\02 - Second.mp3", "..\\Artist A\\Album One (2001)\\02 Second.mp3"))
    undo(client, r["done"][0]["history_id"])
    assert f.read_bytes() == ("\ufeff" + before).encode()


def test_a_playlist_inside_the_album_moves_with_it(client):
    write(f"{ONE}/album.m3u", "01 - First.mp3\n./02 - Second.mp3\n../Album Two/01 - Only.flac\n")
    r = organize(client, template="Sorted/{albumartist}/{album}/{track} {title}")
    moved = MUSIC / "Sorted/Artist A/Album One/album.m3u"
    assert moved.read_text() == "01 First.mp3\n02 Second.mp3\n../../../Artist A/Album Two/01 - Only.flac\n"
    undo(client, r["done"][0]["history_id"])
    assert (MUSIC / f"{ONE}/album.m3u").read_text() == "01 - First.mp3\n./02 - Second.mp3\n../Album Two/01 - Only.flac\n"


def test_absolute_paths_and_latin1(client):
    f = write("mix.m3u", f"#café\n{MUSIC}/{ONE}/01 - First.mp3\n/elsewhere/01 - First.mp3\n", "cp1252")
    organize(client)
    assert f.read_bytes() == f"#café\n{MUSIC}/{NEW}/01 First.mp3\n/elsewhere/01 - First.mp3\n".encode("cp1252")


def test_edits_made_after_the_rename_survive_its_undo(client):
    f = write("mix.m3u", f"{ONE}/01 - First.mp3\n")
    r = organize(client)
    f.write_text(f.read_text() + f"{NEW}/02 Second.mp3\n")
    undo(client, r["done"][0]["history_id"])
    assert f.read_text() == f"{ONE}/01 - First.mp3\n{ONE}/02 - Second.mp3\n"


def test_a_playlist_made_after_the_rename_follows_the_undo(client):
    r = organize(client)
    f = write("new.m3u", f"{NEW}/01 First.mp3\n")
    undo(client, r["done"][0]["history_id"])
    assert f.read_text() == f"{ONE}/01 - First.mp3\n"


def test_two_albums_in_one_run(client):
    f = write("mix.m3u", f"{ONE}/01 - First.mp3\nArtist A/Album Two/01 - Only.flac\n")
    r = organize(client, albums=(ONE, "Artist A/Album Two"))
    assert f.read_text() == f"{NEW}/01 First.mp3\nArtist A/Album Two (2005)/01 Only.flac\n"
    for d in reversed(r["done"]):
        undo(client, d["history_id"])
    assert f.read_text() == f"{ONE}/01 - First.mp3\nArtist A/Album Two/01 - Only.flac\n"


def test_setting_a_copy_aside_and_back(client):
    before = f"{ONE}/01 - First.mp3\n"
    shutil.copytree(MUSIC / ONE, MUSIC / COPY)
    f = write("mix.m3u", before)
    r = client.post("/api/duplicates/remove", json={"keep": COPY, "remove": [ONE]})
    assert r.status_code == 200, r.text
    hid = client.get("/api/history").json()[0]["id"]
    assert f.read_text() == f".edda-trash/{hid}/{ONE}/01 - First.mp3\n"
    undo(client, hid)
    assert f.read_text() == before


def test_a_playlist_that_cannot_be_written_does_not_stop_the_move(client, monkeypatch):
    from edda import m3u
    write("mix.m3u", f"{ONE}/01 - First.mp3\n")

    def fail(*a):
        raise OSError(30, "Read-only file system")

    monkeypatch.setattr(m3u, "_replace", fail)
    r = client.post("/api/organize/apply", json={"albums": [ONE], "template": TPL}).json()
    assert r["done"] and "mix.m3u" in r["errors"][0]
    assert (MUSIC / NEW / "01 First.mp3").is_file()
