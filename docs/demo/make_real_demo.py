"""The library of the screenshots with real albums: covers from the Cover Art Archive and track names from
MusicBrainz, over silent songs. Nothing downloaded is committed; only the screenshots are.

    python3 docs/demo/make_real_demo.py /tmp/demo-music     (needs ffmpeg, Pillow and mutagen, and the internet)

Album covers belong to their owners; they appear only to show how Edda works. The lyrics are invented."""
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

from mutagen.easyid3 import EasyID3
from mutagen.id3 import APIC, ID3
from PIL import Image

CACHE = Path(tempfile.gettempdir()) / "edda-demo-cache"
AGENT = {"User-Agent": "edda-demo/0.1 (https://github.com/JotnarDev/edda)"}
MESSY = ("Fleetwood Mac", "Rumours")
ALBUMS = [  # artist, album, genre
    ("Pink Floyd", "The Dark Side of the Moon", "Progressive Rock"), ("Miles Davis", "Kind of Blue", "Jazz"),
    ("Radiohead", "OK Computer", "Alternative Rock"), ("Daft Punk", "Discovery", "House"),
    ("Fleetwood Mac", "Rumours", "Soft Rock"), ("Metallica", "Master of Puppets", "Thrash Metal"),
    ("Amy Winehouse", "Back to Black", "Soul"), ("Gorillaz", "Demon Days", "Alternative Hip Hop"),
    ("Iron Maiden", "Powerslave", "Heavy Metal"), ("Massive Attack", "Mezzanine", "Trip Hop"),
    ("Soda Stereo", "Canción animal", "Rock en español"), ("Joy Division", "Unknown Pleasures", "Post-Punk"),
]
LYRICS = ["The tide keeps its own ledger", "Every grain of salt accounted for", "I left the porch light burning",
          "For a boat that has no oars"]


def get(url: str) -> bytes:
    """One polite request, kept in a cache so a second run does not ask again."""
    CACHE.mkdir(exist_ok=True)
    kept = CACHE / hashlib.sha1(url.encode()).hexdigest()
    if kept.exists():
        return kept.read_bytes()
    for attempt in range(60):
        try:
            time.sleep(1.5)  # MusicBrainz asks for one request a second
            data = urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60).read()
            kept.write_bytes(data)
            return data
        except OSError:
            if attempt == 59:
                raise
            time.sleep(min(3 + attempt, 20))  # "503": busy or too fast


def mb(path: str, **params):
    return json.loads(get(f"https://musicbrainz.org/ws/2/{path}?{urllib.parse.urlencode({**params, 'fmt': 'json'})}"))


def album_data(artist: str, album: str):
    group = mb("release-group", query=f'artist:"{artist}" AND releasegroup:"{album}" AND primarytype:album')["release-groups"][0]
    releases = mb("release", **{"release-group": group["id"], "status": "official", "inc": "recordings+media", "limit": 25})
    usual = [r for r in releases["releases"] if len(r["media"]) == 1 and r["media"][0].get("track-count")]
    common = Counter(r["media"][0]["track-count"] for r in usual).most_common(1)[0][0]  # not a single nor a deluxe edition
    release = min((r for r in usual if r["media"][0]["track-count"] == common), key=lambda r: r.get("date") or "9")
    tracks = [(t["title"], round((t.get("length") or 200000) / 1000)) for t in release["media"][0]["tracks"]]
    front = Image.open(io.BytesIO(get(f"https://coverartarchive.org/release-group/{group['id']}/front-1200"))).convert("RGB")
    out = io.BytesIO()
    front.save(out, "JPEG", quality=90)
    return release["id"], (group.get("first-release-date") or "")[:4], tracks, out.getvalue()


def main(out: Path):
    silence = {}

    def song(path, seconds):
        if seconds not in silence:
            silence[seconds] = subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono", "-t", str(seconds), "-b:a", "8k",
                 "-f", "mp3", "-"], capture_output=True, check=True).stdout
        path.write_bytes(silence[seconds])

    for number, (artist, album, genre) in enumerate(ALBUMS):
        mbid, year, tracks, data = album_data(artist, album)
        print(f"{artist} - {album}: {len(tracks)} tracks, {year}", flush=True)
        d = out / artist / album
        d.mkdir(parents=True, exist_ok=True)
        messy = (artist, album) == MESSY
        for n, (title, seconds) in enumerate(tracks, 1):
            safe = title.replace("/", "-")
            f = d / (f"track{n:02} final.mp3" if messy else f"{n:02} - {safe}.mp3")
            song(f, seconds)
            tags = EasyID3()
            tags.update(artist=artist, title=title, genre=genre)
            if messy:
                tags["album"] = album if n % 2 else album.lower() + " (rip)"
                tags["date"] = year if n < 5 else str(int(year) + 1)
            else:
                tags.update(album=album, albumartist=artist, date=year, tracknumber=f"{n}/{len(tracks)}", musicbrainz_albumid=mbid)
            tags.save(f)
            if messy:
                continue
            id3 = ID3(f)
            id3.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=data))
            id3.save(f)
            if not (number in (2, 5, 8) and n % 4 == 0):  # a few songs without lyrics, to show what Edda flags
                f.with_suffix(".lrc").write_text("".join(f"[00:{12 + i * 7:02}.00]{t}\n" for i, t in enumerate(LYRICS)))
        (out / artist / "artist.jpg").write_bytes(data)
        if messy:  # kept aside: what the "after" screenshot saves
            (out / ".after.json").write_text(json.dumps({"album": f"{artist}/{album}", "artist": artist, "title": album,
                                                         "year": year, "mbid": mbid, "tracks": len(tracks)}))
            (out / ".after.jpg").write_bytes(data)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
