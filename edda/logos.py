"""Artist logos (logo.png/.svg): upload, candidates from TheAudioDB, fanart.tv and Commons."""
import base64
import hashlib
import io
import re
import shutil
import time
import uuid

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response
from PIL import Image
from pydantic import BaseModel

from .artists import info_payload
from .caching import cached_file
from .config import AUDIODB, COVERS_BAK, FANART_KEY, LOGO_CANDS, UA
from .covers import fetch_image
from .musicbrainz import mb_artist, norm_title
from .paths import artist_dir, artist_logos
from .store import _lock, log_entry
from .wiki import commons_url, wikidata

router = APIRouter()
LOGO_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'none'; sandbox"


class ArtistLogoRequest(BaseModel):
    name: str
    candidate: str | None = None  # id from /api/artist/logo-candidates (already trimmed PNG)
    white: bool = False
    url: str | None = None
    data: str | None = None
    remove: bool = False



@router.get("/api/artist/logo")
def get_artist_logo(request: Request, name: str):
    logos = artist_logos(artist_dir(name))
    if not logos:
        raise HTTPException(404, "no logo")
    f = logos[0]
    mime = {".svg": "image/svg+xml", ".webp": "image/webp"}.get(f.suffix.lower(), "image/png")
    # an SVG can carry scripts: opened on its own it gets an empty sandbox, so they never run
    return cached_file(request, f, {"Cache-Control": "no-cache", "Content-Security-Policy": LOGO_CSP}, mime)


@router.post("/api/artist/logo")
def set_artist_logo(req: ArtistLogoRequest):
    d = artist_dir(req.name)
    written = None
    if not req.remove and req.candidate:
        f = LOGO_CANDS / f"{re.sub(r'[^0-9a-f]', '', req.candidate)}.png"
        if not f.exists():
            raise HTTPException(400, "candidate expired, search again")
        save_logo_bytes(req.name, whiten(f.read_bytes()) if req.white else f.read_bytes(), ".png")
        return info_payload(d)
    if not req.remove:
        if req.data:
            raw = base64.b64decode(req.data.split(",")[-1])
        elif req.url:
            raw = fetch_image(req.url)
        else:
            raise HTTPException(400, "no image")
        if len(raw) > 10_000_000:
            raise HTTPException(400, "logo larger than 10 MB")
        head = raw[:400].lstrip().lower()
        if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in raw[:2000].lower()):
            data, ext = raw, ".svg"
        else:
            try:
                im = Image.open(io.BytesIO(raw))
                im.load()
            except Exception:
                raise HTTPException(400, "that file is not an image") from None
            im = im.convert("RGBA")
            box = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
            if box and box != (0, 0, *im.size):  # empty transparent margins make the logo look small in Skald
                im = im.crop(box)
            im.thumbnail((1600, 800))  # logos are wide: keep them sharp but small
            out = io.BytesIO()
            im.save(out, "PNG", optimize=True)
            data, ext = out.getvalue(), ".png"
        written = "logo" + ext
    entry = {"id": uuid.uuid4().hex[:12], "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": req.name,
             "kind": "logo", "files": []}
    with _lock:
        old = artist_logos(d)
        if not old and req.remove:
            return info_payload(d)
        bak = COVERS_BAK / entry["id"] / "logo"
        if old:
            bak.mkdir(parents=True, exist_ok=True)
            for o in old:
                shutil.move(o, bak / o.name)
        if written:
            (d / written).write_bytes(data)
        entry["logo"] = {"moved": [o.name for o in old], "written": written}
        log_entry(entry)
    return info_payload(d)


def analyze_logo(raw: bytes) -> dict | None:
    """Trim, measure and classify a logo image. Saved as PNG in LOGO_CANDS; returns its facts."""
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
    except Exception:
        return None
    has_alpha = im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)
    im = im.convert("RGBA")
    alpha = im.getchannel("A")
    box = alpha.point(lambda a: 255 if a > 8 else 0).getbbox()
    if not box:
        return None
    transparent = has_alpha and alpha.getextrema()[0] < 20
    im = im.crop(box)
    im.thumbnail((1600, 800))  # same limit as uploaded logos
    w, h = im.size
    small = im.copy()
    small.thumbnail((240, 240))
    lum = sat = n = 0
    for r, g, b, a in small.get_flattened_data():
        if a > 128:
            mx, mn = max(r, g, b), min(r, g, b)
            lum += (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
            sat += (mx - mn) / mx if mx else 0
            n += 1
    lum, sat = (lum / n, sat / n) if n else (0, 0)
    tone = "color" if sat > 0.3 and lum > 0.25 else "light" if lum > 0.6 else "dark" if lum < 0.35 else "grey"
    key = hashlib.sha1(raw).hexdigest()[:16]
    LOGO_CANDS.mkdir(parents=True, exist_ok=True)
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    (LOGO_CANDS / f"{key}.png").write_bytes(out.getvalue())
    ratio = w / h
    notes = []
    if not transparent:
        notes.append("no transparent background")
    if tone == "dark":
        notes.append("dark: used in white")
    if w < 600:
        notes.append("small")
    if ratio < 2:
        notes.append("almost square")
    score = (50 if transparent else -100) + {"light": 30, "color": 30, "grey": 10, "dark": 15}[tone] \
        + (20 if w >= 1000 else 10 if w >= 600 else -10) + (15 if 2.5 <= ratio <= 8 else 5 if ratio >= 1.5 else -10)
    return {"id": key, "w": w, "h": h, "ratio": round(ratio, 1), "transparent": transparent, "tone": tone,
            "white": tone == "dark", "score": score, "ok": transparent and w >= 500, "notes": notes}


def logo_sources(name: str, mbid: str = "") -> list:
    """Logo links from TheAudioDB, fanart.tv (if FANART_API_KEY is set) and Wikidata/Commons."""
    out = []
    try:
        q = {"i": mbid} if mbid else {"s": name}
        r = httpx.get(f"{AUDIODB}/{'artist-mb.php' if mbid else 'search.php'}", params=q, headers={"User-Agent": UA}, timeout=20).json()
        for a in (r.get("artists") or [])[:3]:
            if mbid or norm_title(a.get("strArtist", "")) == norm_title(name):
                if a.get("strArtistLogo"):
                    out.append(("TheAudioDB", a["strArtistLogo"]))
                if not mbid and a.get("strMusicBrainzID"):
                    mbid = a["strMusicBrainzID"]
    except (httpx.HTTPError, ValueError):
        pass
    if FANART_KEY and mbid:
        try:
            r = httpx.get(f"https://webservice.fanart.tv/v3/music/{mbid}", params={"api_key": FANART_KEY}, timeout=20).json()
            for k in ("hdmusiclogo", "musiclogo"):
                out += [("fanart.tv", x["url"]) for x in (r.get(k) or [])[:4] if x.get("url")]
        except (httpx.HTTPError, ValueError):
            pass
    try:
        qid = mb_artist(name, mbid).get("qid", "") if (mbid or name) else ""
        for c in wikidata(qid).get("claims", {}).get("P154", []):
            fn = c.get("mainsnak", {}).get("datavalue", {}).get("value")
            if fn:
                out.append(("Wikimedia Commons", commons_url(fn, 1400)))
    except HTTPException:
        pass
    seen, uniq = set(), []
    for src, url in out:
        if url not in seen:
            seen.add(url)
            uniq.append((src, url))
    return uniq


def logo_candidates_for(name: str, mbid: str = "") -> list:
    cands = []
    for src, url in logo_sources(name, mbid):
        try:
            info = analyze_logo(fetch_image(url))
        except HTTPException:
            continue
        # two services often serve the very same file: list it once (the dialog cannot show the same id twice)
        if info and all(c["id"] != info["id"] for c in cands):
            cands.append({**info, "source": src, "url": url})
    cands.sort(key=lambda c: -c["score"])
    return cands


@router.get("/api/artist/logo-candidates")
def artist_logo_candidates(name: str, mbid: str = ""):
    artist_dir(name)
    return {"candidates": logo_candidates_for(name, mbid)}


@router.get("/api/logo-candidate/{key}.png")
def logo_candidate(key: str, white: bool = False):
    f = LOGO_CANDS / f"{re.sub(r'[^0-9a-f]', '', key)}.png"
    if not f.exists():
        raise HTTPException(404, "candidate expired, search again")
    if not white:
        return FileResponse(f, media_type="image/png")
    return Response(whiten(f.read_bytes()), media_type="image/png")


def whiten(png: bytes) -> bytes:
    im = Image.open(io.BytesIO(png)).convert("RGBA")
    white = Image.new("RGBA", im.size, (255, 255, 255, 255))
    white.putalpha(im.getchannel("A"))
    out = io.BytesIO()
    white.save(out, "PNG", optimize=True)
    return out.getvalue()


def save_logo_bytes(name: str, data: bytes, ext: str, what: str = "") -> None:
    d = artist_dir(name)
    entry = {"id": uuid.uuid4().hex[:12], "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": name, "kind": "logo", "files": []}
    with _lock:
        old = artist_logos(d)
        bak = COVERS_BAK / entry["id"] / "logo"
        if old:
            bak.mkdir(parents=True, exist_ok=True)
            for o in old:
                shutil.move(o, bak / o.name)
        (d / ("logo" + ext)).write_bytes(data)
        entry["logo"] = {"moved": [o.name for o in old], "written": "logo" + ext}
        log_entry(entry)
