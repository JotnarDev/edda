"""The same song twice, found by its sound and by its name; setting a copy aside can be undone."""
from audio_samples import convert, make, melody, needs_tools, set_tags

from conftest import MUSIC, reindex

pytestmark = needs_tools
A, B = "Artist D/Studio", "Artist D/Best Of"


def library():
    one = make(f"{A}/01 - Tune.flac", melody(3), title="Tune", artist="Artist D", album="Studio")
    make(f"{A}/02 - Other.flac", melody(7), title="Other", artist="Artist D", album="Studio")
    convert(one, f"{B}/05 - Tune.mp3", "-b:a", "128k")
    set_tags(f"{B}/05 - Tune.mp3", title="Tune (2009 Remaster)", album="Best Of")
    (MUSIC / B / "05 - Tune.lrc").write_text("[00:01.00]la\n")
    make(f"{B}/06 - Else.mp3", melody(5), title="Other", artist="Artist D", album="Best Of")
    reindex()


def scan(client):
    from edda import songs
    songs.run(songs.all_songs())
    return client.get("/api/duplicates/songs").json()["groups"]


def files(group):
    return [c["path"] for c in group["copies"]]


def test_found_by_sound_and_by_name(client):
    library()
    by_kind = {g["kind"]: g for g in scan(client) if "Artist D" in files(g)[0]}
    assert files(by_kind["audio"]) == [f"{A}/01 - Tune.flac", f"{B}/05 - Tune.mp3"]  # the lossless one first
    best = by_kind["audio"]["copies"][0]
    assert best["lossless"] and best["rate"] == 44100 and best["bits"]
    assert files(by_kind["title"]) == [f"{A}/02 - Other.flac", f"{B}/06 - Else.mp3"]


def test_set_aside_with_its_lyrics_and_back(client):
    library()
    (MUSIC / "mix.m3u").write_text(f"{B}/05 - Tune.mp3\n")
    scan(client)
    r = client.post("/api/duplicates/songs/remove", json={"keep": f"{A}/01 - Tune.flac", "remove": [f"{B}/05 - Tune.mp3"]})
    assert r.status_code == 200, r.text
    assert not (MUSIC / B / "05 - Tune.mp3").exists() and not (MUSIC / B / "05 - Tune.lrc").exists()
    assert (MUSIC / B / "06 - Else.mp3").is_file()
    entry = client.get("/api/history").json()[0]
    assert (MUSIC / ".edda-trash" / entry["id"] / B / "05 - Tune.lrc").is_file()
    assert ".edda-trash" in (MUSIC / "mix.m3u").read_text()
    assert not [g for g in client.get("/api/duplicates/songs").json()["groups"] if g["kind"] == "audio"]
    assert client.post(f"/api/undo/{entry['id']}").status_code == 200
    assert (MUSIC / B / "05 - Tune.mp3").is_file() and (MUSIC / B / "05 - Tune.lrc").is_file()
    assert (MUSIC / "mix.m3u").read_text() == f"{B}/05 - Tune.mp3\n"


def test_only_copies_of_the_kept_song_can_be_set_aside(client):
    library()
    scan(client)
    for remove in ([f"{A}/02 - Other.flac"], [f"{A}/01 - Tune.flac"], []):
        r = client.post("/api/duplicates/songs/remove", json={"keep": f"{A}/01 - Tune.flac", "remove": remove})
        assert r.status_code == 409
    assert (MUSIC / A / "02 - Other.flac").is_file()


def test_undo_is_refused_after_the_album_moved(client):
    library()
    scan(client)
    client.post("/api/duplicates/songs/remove", json={"keep": f"{A}/01 - Tune.flac", "remove": [f"{B}/05 - Tune.mp3"]})
    hid = client.get("/api/history").json()[0]["id"]
    r = client.post("/api/organize/apply", json={"albums": [B], "template": "Sorted/{album}/{title}"}).json()
    assert r["done"], r
    assert client.post(f"/api/undo/{hid}").status_code == 409
