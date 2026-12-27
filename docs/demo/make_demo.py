"""Builds the made-up music library of the screenshots: invented artists, drawn covers, silent songs.

    python3 docs/demo/make_demo.py /tmp/demo-music          (needs ffmpeg, Pillow and mutagen)

Everything is fictional, so the pictures can be published. One album is left messy on purpose ("before")."""
import math
import random
import subprocess
import sys
import uuid
from pathlib import Path

from mutagen.easyid3 import EasyID3
from mutagen.id3 import APIC, ID3
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MESSY = "Vellamar/Tidal Archive"
LIBRARY = {  # artist: (genre, [(album, year, style, colours, track names)])
    "Vellamar": ("Post-Rock", [
        ("Tidal Archive", 2019, "waves", ("#0f2a3f", "#ff5a4f", "#f3e9d2"),
         ["Low Water", "Salt Ledger", "The Harbour Clock", "Undertow Letters", "Lighthouse Static", "Ebb"]),
        ("Northing", 2022, "sun", ("#f3e9d2", "#c8322b", "#16161d"),
         ["Compass Rose", "Fair Winds", "Polar Night", "Magnetic", "Landfall"])]),
    "Orla Quist": ("Folk", [
        ("Paper Orchard", 2017, "rings", ("#2f4a34", "#f5bd6f", "#f3e9d2"),
         ["Windfall", "Ladder Song", "Bruised Fruit", "Grafting", "First Frost"]),
        ("Kitchen Radio", 2021, "grid", ("#f5bd6f", "#5c1d1a", "#fff4e0"),
         ["Kettle", "Long Wave", "Sunday Forecast", "Dial Tone"])]),
    "Ferrum Choir": ("Doom Metal", [
        ("Anvil Hymns", 2015, "peaks", ("#16161d", "#90909a", "#ff5a4f"),
         ["Bellows", "Slag and Ember", "The Ninth Hammer", "Quench"]),
        ("Cinder Mass", 2020, "rings", ("#3a1010", "#ff5a4f", "#ffb4ab"),
         ["Ash Procession", "Cold Forge", "Iron Vigil", "Last Spark"])]),
    "Marea Lenta": ("Bossa Nova", [
        ("Azul de Tarde", 2018, "sun", ("#006a60", "#f5bd6f", "#f3e9d2"),
         ["La Orilla", "Café sin Prisa", "Sombra Larga", "Regreso"])]),
    "The Salt Cartographers": ("Ambient", [
        ("Dry Seas", 2023, "peaks", ("#dde1ff", "#364379", "#c8322b"),
         ["Basin", "Mirage Survey", "Contour Lines", "White Flats"])]),
    "Juno Pastel": ("Synthpop", [
        ("Soft Machines", 2024, "grid", ("#364379", "#ff8fb1", "#dde1ff"),
         ["Polaroid Heart", "Night Bus", "Neon Lull", "Replay", "Goodnight Signal"])]),
}
LYRICS = """The tide keeps its own ledger
Every grain of salt accounted for
I left the porch light burning
For a boat that has no oars
Write it down before the water
Takes the ink and takes the shore"""


def cover(title, artist, style, colours, size=1200):
    bg, fg, ink = colours
    im = Image.new("RGB", (size, size), bg)
    d = ImageDraw.Draw(im)
    rnd = random.Random(title)
    if style == "waves":
        for k in range(9):
            y = size * .32 + k * size * .065
            d.line([(x, y + math.sin(x / 95 + k * .7) * 34) for x in range(-20, size + 20, 8)], fill=fg if k % 2 else ink, width=16)
    elif style == "sun":
        r = size * .27
        d.ellipse([size / 2 - r, size * .3, size / 2 + r, size * .3 + 2 * r], fill=fg)
        for k in range(6):
            y = size * .56 + k * size * .05
            d.rectangle([0, y, size, y + 6 + k * 4], fill=bg)
    elif style == "rings":
        for k in range(8, 0, -1):
            r = k * size * .05
            d.ellipse([size / 2 - r, size * .57 - r, size / 2 + r, size * .57 + r], outline=fg if k % 2 else ink, width=14)
    elif style == "grid":
        cell = size // 8
        for x in range(1, 7):
            for y in range(3, 7):
                if rnd.random() < .6:
                    d.rounded_rectangle([x * cell + 12, y * cell + 12, (x + 1) * cell - 12, (y + 1) * cell - 12], 28, fill=fg)
    else:  # peaks
        for k, colour in enumerate((fg, ink, fg)):
            base = size * (.72 + k * .1)
            x, pts = -100, [(-100, size)]
            while x < size + 200:
                pts += [(x, base), (x + 110, base - rnd.randint(120, 330))]
                x += 220
            d.polygon(pts + [(size + 200, size)], fill=colour if k < 2 else bg)
    light = sum(Image.new("RGB", (1, 1), bg).getpixel((0, 0))) > 380
    text = "#16161d" if light else "#f7f2ea"
    big = ImageFont.truetype(FONT, 92)
    while d.textlength(title.upper(), font=big) > size - 160:
        big = ImageFont.truetype(FONT, big.size - 4)
    d.text((80, 80), title.upper(), font=big, fill=text)
    d.text((82, 80 + big.size + 22), artist, font=ImageFont.truetype(FONT, 44), fill=text)
    return im


def main(out: Path):
    silence = {}

    def song(path, seconds):
        if seconds not in silence:
            silence[seconds] = subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono", "-t", str(seconds), "-b:a", "16k",
                 "-f", "mp3", "-"], capture_output=True, check=True).stdout
        path.write_bytes(silence[seconds])

    for artist, (genre, albums) in LIBRARY.items():
        for album, year, style, colours, names in albums:
            d = out / artist / album
            d.mkdir(parents=True, exist_ok=True)
            messy = f"{artist}/{album}" == MESSY
            art = d / ".art.jpg"
            cover(album, artist, style, colours).save(art, quality=90)
            data = art.read_bytes()
            art.unlink()
            mbid = str(uuid.uuid5(uuid.NAMESPACE_URL, album))
            for n, name in enumerate(names, 1):
                f = d / (f"track{n:02} final.mp3" if messy else f"{n:02} - {name}.mp3")
                song(f, 180 + (len(name) * 7 + n * 11) % 140)
                tags = EasyID3()
                tags.update(artist=artist, title=name, genre=genre)
                if messy:
                    tags["album"] = album if n % 2 else album.lower() + " (rip)"
                    tags["date"] = str(year if n < 4 else year + 1)
                else:
                    tags.update(album=album, albumartist=artist, date=str(year), tracknumber=f"{n}/{len(names)}",
                                musicbrainz_albumid=mbid)
                tags.save(f)
                if not messy:
                    id3 = ID3(f)
                    id3.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=data))
                    id3.save(f)
                    if not (artist == "Ferrum Choir" and n == 2) and not (album == "Northing" and n > 2):
                        lines = LYRICS.split("\n")
                        f.with_suffix(".lrc").write_text("".join(f"[00:{12 + i * 7:02}.00]{t}\n" for i, t in enumerate(lines)))
        photo = cover(artist, genre, "rings" if len(artist) % 2 else "sun", albums[0][3], 800)
        photo.save(out / artist / "artist.jpg", quality=88)
    # one plain lyric, to show the synchronizer
    first = out / "Vellamar/Northing/03 - Polar Night.mp3"
    first.with_suffix(".txt").write_text(LYRICS + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
