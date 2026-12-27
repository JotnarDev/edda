"""Digital (store) covers from iTunes and Deezer, next to the scans of the Cover Art Archive.

Only artist and album title are sent, without an account or a key. Off unless EDDA_DIGITAL_COVERS=1. A match by
name is not proof: the single and the album, or two editions, can share a title. So people choose, and only the
automatic step for new arrivals picks one by itself: same track count and a picture that looks like the Cover Art
Archive's front.
"""
import io
import re
import unicodedata

import httpx
from fastapi import APIRouter, HTTPException
from PIL import Image, ImageChops, ImageStat

from . import config
from .covers import fetch_image

router = APIRouter()
ITUNES = "https://itunes.apple.com/search"
DEEZER = "https://api.deezer.com/search/album"
PER_SOURCE = 3
ALIKE = 20  # mean difference per channel (0-255) under which two pictures are the same artwork


def _norm(text: str, short: bool = False) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    if short:  # "(2015 Remaster)", "[Deluxe]", "- Single"
        text = _strip(text)
    return re.sub(r"[\W_]", "", text.replace("&", "and"))


def _strip(title: str) -> str:
    return re.sub(r"\s*[\(\[][^\)\]]*[\)\]]|\s+- (single|ep)$", "", title, flags=re.I).strip() or title


def _get(url: str, params: dict) -> dict:
    try:
        r = httpx.get(url, params=params, headers={"User-Agent": config.UA}, timeout=15)
        data = r.json() if r.status_code == 200 else {}
    except (httpx.HTTPError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _itunes(artist: str, album: str) -> list[dict]:
    data = _get(ITUNES, {"term": f"{artist} {_strip(album)}", "entity": "album", "limit": 50})
    return [{"source": "iTunes", "artist": x.get("artistName", ""), "title": x.get("collectionName", ""),
             "tracks": x.get("trackCount") or 0,
             "thumb": x["artworkUrl100"].replace("100x100bb", "300x300bb"),
             "full": x["artworkUrl100"].replace("100x100bb", f"{config.MAX_COVER}x{config.MAX_COVER}bb")}
            for x in data.get("results", []) if x.get("artworkUrl100")]


def _deezer(artist: str, album: str) -> list[dict]:
    a, b = artist.replace('"', " "), _strip(album).replace('"', " ")
    data = _get(DEEZER, {"q": f'artist:"{a}" album:"{b}"', "limit": 50})
    return [{"source": "Deezer", "artist": (x.get("artist") or {}).get("name", ""), "title": x.get("title", ""),
             "tracks": x.get("nb_tracks") or 0, "thumb": x.get("cover_medium") or x["cover_xl"], "full": x["cover_xl"]}
            for x in data.get("data", []) if x.get("cover_xl")]


def digital_covers(artist: str, album: str, tracks: int = 0) -> list[dict]:
    """Covers of releases with this artist and title; the same edition and track count first."""
    if not (config.DIGITAL_COVERS and artist.strip() and album.strip()):
        return []
    out = []
    for search in (_itunes, _deezer):
        found = []
        for x in search(artist, album):
            if _norm(x["artist"]) != _norm(artist) or _norm(x["title"], True) != _norm(album, True):
                continue
            found.append({**x, "same_tracks": bool(tracks) and x["tracks"] == tracks,
                          "same_title": _norm(x["title"]) == _norm(album)})
        found.sort(key=lambda x: (not x["same_tracks"], not x["same_title"]))
        out += found[:PER_SOURCE]
    return sorted(out, key=lambda x: (not x["same_tracks"], not x["same_title"]))  # stable: iTunes before Deezer


def _small(raw: bytes) -> Image.Image:
    return Image.open(io.BytesIO(raw)).convert("RGB").resize((16, 16), Image.Resampling.BOX)


def look_alike(a: bytes, b: bytes) -> bool:
    diff = ImageStat.Stat(ImageChops.difference(_small(a), _small(b))).mean
    return sum(diff) / len(diff) < ALIKE


def sure_digital_cover(artist: str, album: str, tracks: int, reference_url: str) -> str | None:
    """The link of a digital cover that is safely the same artwork as `reference_url`, or None."""
    candidates = [x for x in digital_covers(artist, album, tracks) if x["same_tracks"]]
    if not candidates:
        return None
    try:
        reference = fetch_image(reference_url)
        for x in candidates:
            if look_alike(reference, fetch_image(x["full"])):
                return x["full"]
    except (HTTPException, OSError):  # no picture to compare with: leave the choice to a person
        pass
    return None


@router.get("/api/covers/digital")
def covers_digital(artist: str, album: str, tracks: int = 0):
    return digital_covers(artist, album, tracks)
