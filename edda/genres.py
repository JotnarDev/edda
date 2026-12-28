"""Genres: the ones in the library's tags, how each one looks, and renaming or merging them in the files.

A genre card is drawn by the interface (and by Skald) from three things: a colour, the genre's name and one album
cover from the library, tilted in a corner. Every genre gets a colour from PALETTE automatically (always the same
one) and a cover that changes every day, unless one is chosen. An uploaded image replaces the card.
Choices and images live in DATA_DIR/genres/ (not in the music folder): genres.json plus <key>.jpg|png.
Renaming rewrites the genre tag of every file that has it, with one history entry per album, so undo works.
"""
import base64
import io
import json
import re
import threading
import time
import unicodedata
import uuid
import zlib
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request
from PIL import Image
from pydantic import BaseModel

from . import config, settings
from .caching import cached_file
from .covers import cover_bytes, fetch_image, normalize_image
from .formats import open_file
from .library import _index, refresh_album_in_index
from .paths import audio_files, safe
from .store import _lock, log_entry
from .tags import save as save_tags
from .text import fold

router = APIRouter()
_meta_lock = threading.RLock()  # genre_list() takes it too, also from a holder


def key(name: str) -> str:
    """Same key for spellings of one genre: "Hip-Hop", "hip hop" and "HipHop" -> "hiphop". Also the image file name."""
    return fold(name, ampersand="").replace("/", "-")


def _ascii_key(name: str) -> str:
    """The key of 0.1.0, which dropped every letter outside ASCII."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().casefold()
    return re.sub(r"[^a-z0-9]+", "", s) or name.casefold().strip()


def separators() -> str:
    """";" separates genres. "/" is part of names such as "Pop/Rock" unless the setting says otherwise."""
    return "[;/]" if settings.get("genre_split_slash") else ";"


def split(value: str, sep: str) -> list:
    return [g.strip() for g in re.split(sep, value or "") if g.strip()]


def _dir():
    return config.DATA / "genres"


def read_meta() -> dict:
    try:
        return json.loads((_dir() / "genres.json").read_text())
    except (OSError, ValueError):
        return {}


def _write_meta(data: dict):
    d = _dir()
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "genres.tmp"
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    tmp.replace(d / "genres.json")


def _image_path(k: str):
    for ext in ("jpg", "png"):
        p = _dir() / f"{k}.{ext}"
        if p.exists():
            return p
    return None


# Saturated mid tones that keep white text readable, in Skald's Material 3 family.
PALETTE = ["#C8322B", "#B8451A", "#9A6200", "#5D7A1F", "#2E7D32", "#0F6E55", "#00777A", "#1F6FB2",
           "#4355B9", "#7B4DC8", "#A63F8A", "#8C1D40", "#6D4C41", "#5B5F75"]


def auto_colour(k: str) -> str:
    return PALETTE[zlib.crc32(k.encode()) % len(PALETTE)]


def _has_cover(a: dict) -> bool:
    return "no cover" not in a.get("problems", [])


def _pick_cover(k: str, albums: list, chosen: str):
    """The chosen album if it still has this genre; otherwise one of its albums with a cover, a different one each day."""
    with_cover = [a for a in albums if _has_cover(a)]
    pinned = next((a for a in with_cover if a["path"] == chosen), None) if chosen else None
    if pinned:
        return pinned, True
    if not with_cover:
        return None, False
    with_cover.sort(key=lambda a: a["path"])
    return with_cover[(zlib.crc32(k.encode()) + int(time.time() // 86400)) % len(with_cover)], False


def _album_out(a: dict) -> dict:
    return {"path": a["path"], "first": a["first"], "cv": a.get("cv", ""), "album": a.get("album", ""),
            "artist": a.get("albumartist") or a.get("artist") or ""}


def _is_mosaic(k: str, m: dict, img) -> bool:
    """An image made by "from covers" (before cards existed): those can go back to the card in one step."""
    if img is None:
        return False
    if m.get("source"):
        return m["source"] == "covers"
    try:  # older ones were not marked: the mosaic is always a 600x600 JPEG
        with Image.open(img) as im:
            return img.suffix == ".jpg" and im.size == (600, 600)
    except Exception:
        return False


def collect() -> list:
    """Every genre spelling in the index, with its albums."""
    found: dict = {}
    sep = separators()
    for a in _index["albums"]:
        for g in split(a.get("genre", ""), sep):
            e = found.setdefault(g, {"name": g, "albums": [], "artists": set(), "tracks": 0})
            e["albums"].append(a)
            e["artists"].add(a.get("albumartist") or a.get("artist") or "")
            e["tracks"] += a.get("tracks", 0)
    return list(found.values())


def _move_old_keys(spellings: list):
    """Colours, names and images saved under a 0.1.0 key follow the genre to its new one, unless another genre
    still answers to the old key: then they are that one's."""
    taken = {key(e["name"]) for e in spellings}
    with _meta_lock:
        meta, changed = read_meta(), False
        for e in spellings:
            new, old = key(e["name"]), _ascii_key(e["name"])
            if new == old or old in taken or "/" in old or new in meta or _image_path(new):
                continue
            image = _image_path(old)
            if image:
                image.rename(_dir() / f"{new}{image.suffix}")
            if old in meta:
                meta[new] = meta.pop(old)
                changed = True
        if changed:
            _write_meta(meta)


def genre_list() -> dict:
    spellings = collect()
    _move_old_keys(spellings)
    meta = read_meta()
    groups: dict = {}
    for e in spellings:
        groups.setdefault(key(e["name"]), []).append(e)
    out = []
    for k, group in groups.items():
        group.sort(key=lambda e: -len(e["albums"]))
        main = group[0]
        albums = [a for e in group for a in e["albums"]]
        m = meta.get(k, {})
        img = _image_path(k)
        cover, pinned = _pick_cover(k, albums, m.get("cover", ""))
        out.append({
            "key": k, "name": m.get("name") or main["name"], "spellings": [e["name"] for e in group],
            "albums": len(albums), "artists": len(set().union(*(e["artists"] for e in group)) - {""}),
            "tracks": sum(e["tracks"] for e in group), "colour": m.get("colour") or auto_colour(k),
            "colourChosen": bool(m.get("colour")), "cover": _album_out(cover) if cover else None, "coverChosen": pinned,
            "withCover": sum(1 for a in albums if _has_cover(a)),
            "image": bool(img), "iv": int(img.stat().st_mtime) if img else 0, "mosaic": _is_mosaic(k, m, img),
            "sample": [{"path": a["path"], "first": a["first"], "cv": a.get("cv", ""), "album": a.get("album", "")}
                       for a in albums[:4]],
        })
    out.sort(key=lambda g: (-g["albums"], g["name"].casefold()))
    dupes = [g for g in out if len(g["spellings"]) > 1]
    return {"genres": out, "duplicates": [{"key": g["key"], "spellings": g["spellings"]} for g in dupes],
            "withImage": sum(1 for g in out if g["image"]), "mosaics": sum(1 for g in out if g["mosaic"]),
            "palette": PALETTE}


def _albums_of(k: str) -> list:
    return [a for e in collect() if key(e["name"]) == k for a in e["albums"]]


@router.get("/api/genres")
def genres():
    return genre_list()


@router.get("/api/genres/albums")
def genre_albums(key: str):
    """The genre's albums that have a cover: the ones that can be shown on its card."""
    return {"albums": [_album_out(a) for a in sorted(_albums_of(key), key=lambda a: a["path"]) if _has_cover(a)]}


class GenreCover(BaseModel):
    key: str
    album: str = ""  # album path; "" goes back to a different cover each day


@router.post("/api/genres/cover")
def set_genre_cover(req: GenreCover):
    k = key(req.key)
    if req.album and not any(a["path"] == req.album and _has_cover(a) for a in _albums_of(k)):
        raise HTTPException(400, "that album has no cover or is not in this genre")
    with _meta_lock:
        meta = read_meta()
        meta.setdefault(k, {})["cover"] = req.album
        _write_meta(meta)
    return next((g for g in genre_list()["genres"] if g["key"] == k), {"key": k})


@router.get("/api/genres/image")
def genre_image(request: Request, key: str, v: str = ""):
    p = _image_path(key)
    if p is None:
        raise HTTPException(404, "no image")
    hdr = {"Cache-Control": "public, max-age=31536000, immutable"} if v else {"Cache-Control": "no-cache"}
    return cached_file(request, p, hdr)


class GenreImage(BaseModel):
    key: str
    name: str = ""
    data: str | None = None      # uploaded image, base64
    url: str | None = None       # a link
    from_covers: bool = False    # a 2x2 mosaic of the genre's album covers
    colour: str | None = None    # "#RRGGBB", or "" to clear


def _mosaic(k: str) -> bytes:
    g = next((g for g in genre_list()["genres"] if g["key"] == k), None)
    if g is None or not g["sample"]:
        raise HTTPException(404, "no albums with that genre")
    covers = []
    for s in g["sample"]:
        data = cover_bytes(safe(s["first"]))
        if data:
            try:
                covers.append(Image.open(io.BytesIO(data)).convert("RGB"))
            except Exception:
                continue
    if not covers:
        raise HTTPException(404, "none of its albums has a cover")
    size = 600
    out = Image.new("RGB", (size, size))
    if len(covers) < 4:  # one big cover looks better than a mosaic with holes
        out.paste(covers[0].resize((size, size)))
    else:
        for i, im in enumerate(covers[:4]):
            out.paste(im.resize((size // 2, size // 2)), ((i % 2) * size // 2, (i // 2) * size // 2))
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=88)
    return buf.getvalue()


@router.post("/api/genres/image")
def set_genre_image(req: GenreImage):
    k = key(req.key)
    img = mime = None
    if req.data:
        raw = base64.b64decode(req.data.split(",")[-1])
        if len(raw) > 25_000_000:
            raise HTTPException(400, "image larger than 25 MB")
        img, mime = normalize_image(raw, min_px=100)
    elif req.url:
        img, mime = normalize_image(fetch_image(req.url), min_px=100)
    elif req.from_covers:
        img, mime = _mosaic(k), "image/jpeg"
    with _meta_lock:
        meta = read_meta()
        m = meta.setdefault(k, {})
        if req.name.strip():
            m["name"] = req.name.strip()
        if req.colour is not None:
            if req.colour and not re.fullmatch(r"#[0-9a-fA-F]{6}", req.colour):
                raise HTTPException(400, "colour must look like #FF5A4F")
            m["colour"] = req.colour
        if img:
            m["source"] = "covers" if req.from_covers else "own"
            _dir().mkdir(parents=True, exist_ok=True)
            old = _image_path(k)
            if old:
                old.unlink()
            (_dir() / f"{k}.{'png' if mime == 'image/png' else 'jpg'}").write_bytes(img)
        _write_meta(meta)
    return next((g for g in genre_list()["genres"] if g["key"] == k), {"key": k})


@router.delete("/api/genres/image")
def delete_genre_image(key: str):
    p = _image_path(key)
    if p:
        p.unlink()
    with _meta_lock:
        meta = read_meta()
        if meta.get(key, {}).pop("source", None):
            _write_meta(meta)
    return {"ok": True}


@router.post("/api/genres/cards")
def mosaics_to_cards():
    """Removes the images made from covers, so those genres show the card (colour, name and a cover) instead."""
    n = 0
    with _meta_lock:
        genres = genre_list()["genres"]  # first: it may move saved entries to new keys
        meta = read_meta()
        for g in genres:
            p = _image_path(g["key"])
            if g["mosaic"] and p:
                p.unlink()
                meta.get(g["key"], {}).pop("source", None)
                n += 1
        _write_meta(meta)
    return {"removed": n}


class GenreRename(BaseModel):
    names: list[str]  # spellings to replace (one to rename, several to merge)
    to: str


@router.post("/api/genres/rename")
def rename(req: GenreRename):
    to = req.to.strip()
    olds = {n.strip() for n in req.names if n.strip()}
    if not to or not olds or ";" in to:
        raise HTTPException(400, "give the genres to change and one new name")
    olds_cf = {n.casefold() for n in olds}
    sep = separators()
    albums = [a for a in _index["albums"] if any(g.casefold() in olds_cf for g in split(a.get("genre", ""), sep))]
    written, errors, ids = 0, [], []
    with _lock:
        for a in albums:
            entry = {"id": uuid.uuid4().hex[:12], "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": a["path"],
                     "kind": "genre", "what": f"genre {', '.join(sorted(olds))} → {to}", "files": []}
            for f in audio_files(safe(a["path"])):
                try:
                    m = open_file(f)
                    if m is None or m.tags is None or "genre" not in m.tags:
                        continue
                    old = [str(x) for x in m.tags["genre"]]
                    new = []
                    for g in (x for v in old for x in split(v, sep)):
                        g = to if g.casefold() in olds_cf else g
                        if g.casefold() not in (n.casefold() for n in new):
                            new.append(g)
                    if new == old:
                        continue
                    m.tags["genre"] = new
                    save_tags(m, f)
                    entry["files"].append({"file": str(f.relative_to(config.MUSIC)), "before": {"genre": old}})
                    written += 1
                except Exception as e:
                    errors.append(f"{f.name}: {e}")
            if entry["files"]:
                log_entry(entry)
                ids.append(entry["id"])
    for a in albums:
        refresh_album_in_index(a["path"])
    with _meta_lock:  # the image follows the new name
        meta = read_meta()
        nk = key(to)
        for n in olds:
            ok = key(n)
            if ok != nk and ok in meta and nk not in meta:
                meta[nk] = meta.pop(ok)
                p = _image_path(ok)
                if p and not _image_path(nk):
                    p.rename(_dir() / f"{nk}{p.suffix}")
        meta.setdefault(nk, {})["name"] = to
        _write_meta(meta)
    from .navidrome import rescan_after_save
    rescan_after_save()
    return {"written": written, "albums": len(ids), "errors": errors, "history_ids": ids}


def skald_genres() -> list:
    """What Skald needs to draw the same card: colour, name and the cover (or the uploaded image instead)."""
    out = []
    for g in genre_list()["genres"]:
        c = g["cover"]
        out.append({"name": g["name"], "key": g["key"], "spellings": g["spellings"], "albums": g["albums"],
                    "colour": g["colour"],
                    "coverUrl": f"/api/cover?file={quote(c['first'])}&size=300&v={c['cv']}" if c else None,
                    "coverAlbum": {"album": c["album"], "artist": c["artist"], "path": c["path"]} if c else None,
                    "imageUrl": f"/api/genres/image?key={g['key']}&v={g['iv']}" if g["image"] else None})
    return out
