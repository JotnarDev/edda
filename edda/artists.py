"""Artist folders: photo (artist.*), info (artist.json), photo suggestions."""
import base64
import hashlib
import json
import re
import shutil
import time
import uuid
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Request
from PIL import Image
from pydantic import BaseModel

from .caching import cached_file
from .config import COVERS_BAK, THUMBS, UA
from .covers import fetch_image, normalize_image
from .library import _index
from .musicbrainz import mb_get
from .paths import artist_dir, artist_images, artist_logos
from .store import _lock, log_entry
from .wiki import commons_url

router = APIRouter()


@router.get("/api/artist")
def artist(name: str):
    d = artist_dir(name)
    albums = [a for a in _index["albums"] if a["path"].split("/")[0] == name]
    ids = [a.get("artistid") for a in albums if a.get("artistid")]
    return {"name": name, "image": bool(artist_images(d)), "albums": albums,
            "mbid": max(set(ids), key=ids.count) if ids else ""}


@router.get("/api/artist/image")
def artist_image(request: Request, name: str, size: int = 0):
    imgs = artist_images(artist_dir(name))
    if not imgs:
        raise HTTPException(404, "no artist photo")
    if size:  # small cached thumbnail for lists (dashboard)
        size = max(32, min(size, 600))
        key = hashlib.sha1(f"{imgs[0]}|{imgs[0].stat().st_mtime}|{size}".encode()).hexdigest()
        thumb = THUMBS / f"a-{key}.webp"
        if not thumb.exists():
            try:
                im = Image.open(imgs[0])
                im.thumbnail((size, size))
                THUMBS.mkdir(parents=True, exist_ok=True)
                tmp = thumb.with_name(f"{thumb.stem}.{uuid.uuid4().hex}.tmp")  # two requests may build it at once
                im.convert("RGB").save(tmp, "WEBP", quality=82)
                tmp.replace(thumb)
            except Exception:
                raise HTTPException(404, "bad photo") from None
        return cached_file(request, thumb, {"Cache-Control": "public, max-age=3600"}, "image/webp")
    return cached_file(request, imgs[0], {"Cache-Control": "no-cache"})



@router.get("/api/artist/suggest")
def artist_suggest(name: str, mbid: str = ""):
    """Photos for an artist: MusicBrainz -> Wikidata (P18 image) -> Wikimedia Commons."""
    artist_dir(name)
    candidates = []
    if mbid:
        candidates.append(mbid)
    else:
        found = mb_get("artist", {"query": f'artist:"{name.replace(chr(34), "")}"', "limit": 3})
        candidates = [a["id"] for a in found.get("artists", []) if a.get("score", 0) >= 90][:2]
    out = []
    for aid in candidates:
        a = mb_get(f"artist/{aid}", {"inc": "url-rels"})
        for rel_ in a.get("relations", []):
            url = (rel_.get("url") or {}).get("resource", "")
            if rel_.get("type") != "wikidata" or "/wiki/Q" not in url:
                continue
            qid = url.rsplit("/", 1)[-1]
            try:
                wd = httpx.get(f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json",
                               headers={"User-Agent": UA}, timeout=20).json()
            except (httpx.HTTPError, ValueError):
                continue
            claims = wd.get("entities", {}).get(qid, {}).get("claims", {})
            for prop, label in (("P18", "Photo"), ("P154", "Logo")):
                for c in claims.get(prop, []):
                    fn = c.get("mainsnak", {}).get("datavalue", {}).get("value")
                    if fn:
                        out.append({"thumb": commons_url(fn, 300), "full": commons_url(fn, 1400),
                                    "types": f"{label} · {a.get('name', '')}", "source": "wikimedia"})
    return {"mbid": candidates[0] if candidates else "", "images": out}


class ArtistImageRequest(BaseModel):
    name: str
    url: str | None = None
    data: str | None = None


@router.post("/api/artist/image")
def set_artist_image(req: ArtistImageRequest):
    d = artist_dir(req.name)
    if req.data:
        raw = base64.b64decode(req.data.split(",")[-1])
        if len(raw) > 25_000_000:
            raise HTTPException(400, "image larger than 25 MB")
    elif req.url:
        raw = fetch_image(req.url)
    else:
        raise HTTPException(400, "no image")
    img, mime = normalize_image(raw, min_px=300)
    entry = {"id": uuid.uuid4().hex[:12], "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": req.name,
             "kind": "artist", "cover": True, "files": []}
    with _lock:
        old = artist_images(d)
        bak = COVERS_BAK / entry["id"] / "artist"
        if old:
            bak.mkdir(parents=True, exist_ok=True)
            for o in old:
                shutil.move(o, bak / o.name)
        new = d / ("artist.png" if mime == "image/png" else "artist.jpg")
        new.write_bytes(img)
        entry["artist"] = {"moved": [o.name for o in old], "written": new.name}
        log_entry(entry)
    return {"ok": True, "history_id": entry["id"]}


INFO_FIELDS = ("summary", "started", "ended", "active", "country", "type", "genre")


def read_info(d: Path) -> dict:
    try:
        raw = json.loads((d / "artist.json").read_text())
        return {k: raw[k] for k in INFO_FIELDS if k in raw}
    except Exception:
        return {}


def info_payload(d: Path) -> dict:
    logos = artist_logos(d)
    info = {"summary": "", "started": "", "ended": "", "active": False, "country": "", "type": "", "genre": "", **read_info(d)}
    size = None
    if logos and logos[0].suffix.lower() != ".svg":
        try:
            with Image.open(logos[0]) as im:
                size = list(im.size)
        except Exception:
            pass
    return {**info, "logo": bool(logos), "logoVersion": int(logos[0].stat().st_mtime) if logos else 0,
            "logoSize": size, "logoSvg": bool(logos) and logos[0].suffix.lower() == ".svg"}


class ArtistInfoRequest(BaseModel):
    name: str
    summary: str = ""
    started: str = ""
    ended: str = ""
    active: bool = False
    country: str = ""
    type: str = ""
    genre: str = ""



def year(v: str) -> str:
    v = (v or "").strip()
    if v and not re.fullmatch(r"\d{4}", v):
        raise HTTPException(400, "years must have 4 digits, like 2019")
    return v


@router.get("/api/artist/info")
def get_artist_info(name: str):
    return info_payload(artist_dir(name))


@router.post("/api/artist/info")
def set_artist_info(req: ArtistInfoRequest):
    d = artist_dir(req.name)
    info = {"summary": req.summary.strip(), "started": year(req.started), "ended": "" if req.active else year(req.ended),
            "active": req.active, "country": req.country.strip(), "type": req.type.strip(),
            "genre": ", ".join(g.strip() for g in re.split(r"[;,]", req.genre) if g.strip())}
    if info["started"] and info["ended"] and info["ended"] < info["started"]:
        raise HTTPException(400, "the end year is before the start year")
    path = d / "artist.json"
    entry = {"id": uuid.uuid4().hex[:12], "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": req.name,
             "kind": "artist-info", "files": []}
    with _lock:
        entry["info"] = {"before": path.read_text() if path.exists() else None}
        if any(info[k] for k in INFO_FIELDS):
            path.write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n")
        else:
            path.unlink(missing_ok=True)
        log_entry(entry)
    return info_payload(d)
