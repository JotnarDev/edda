"""Album covers: embedded pictures, folder images, normalizing, thumbnails, downloads."""
import base64
import hashlib
import io
import ipaddress
import socket
import uuid
from pathlib import Path

import httpx
import mutagen
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, ID3NoHeaderError
from mutagen.mp4 import MP4, MP4Cover
from PIL import Image

from .caching import cached_bytes, cached_file
from .config import FOLDER_COVER_NAMES, IMAGES, MAX_COVER, THUMBS, UA
from .paths import safe
from .tags import save_id3

router = APIRouter()
MAX_REDIRECTS = 5


OGG = (".ogg", ".opus")


def _pictures(f: Path) -> list:
    """The pictures inside a song, in the place each format keeps them."""
    ext = f.suffix.lower()
    if ext == ".mp3":
        try:
            return [p.data for p in ID3(f).getall("APIC")]
        except ID3NoHeaderError:
            return []
    if ext == ".flac":
        return [p.data for p in FLAC(f).pictures]
    if ext == ".m4a":
        return [bytes(c) for c in (MP4(f).tags or {}).get("covr", [])]
    if ext in OGG:  # base64 FLAC picture blocks in the comments; COVERART is the old way
        tags = mutagen.File(f).tags or {}
        blocks = [Picture(base64.b64decode(b)).data for b in tags.get("metadata_block_picture", [])]
        return blocks or [base64.b64decode(b) for b in tags.get("coverart", [])]
    return []


def _set_picture(f: Path, img: bytes | None, mime: str = ""):
    """Replace every picture of a song with this one, or remove them (img=None)."""
    ext = f.suffix.lower()
    if ext == ".mp3":
        try:
            id3 = ID3(f)
        except ID3NoHeaderError:
            id3 = ID3()
        id3.delall("APIC")
        if img:
            id3.add(APIC(encoding=3, mime=mime, type=3, desc="Cover", data=img))
        save_id3(id3, f)
        return
    if ext not in (".flac", ".m4a", *OGG):
        raise ValueError(f"cannot write a cover into {ext} files")
    song = FLAC(f) if ext == ".flac" else MP4(f) if ext == ".m4a" else mutagen.File(f)
    pic = Picture()
    if img:
        pic.type, pic.mime, pic.data = 3, mime, img
    if ext == ".flac":
        song.clear_pictures()
        if img:
            song.add_picture(pic)
    else:
        if song.tags is None:
            song.add_tags()
        for key in ("covr",) if ext == ".m4a" else ("metadata_block_picture", "coverart", "coverartmime"):
            if key in song.tags:
                del song.tags[key]
        if img and ext == ".m4a":
            kind = MP4Cover.FORMAT_PNG if mime == "image/png" else MP4Cover.FORMAT_JPEG
            song.tags["covr"] = [MP4Cover(img, imageformat=kind)]
        elif img:
            song.tags["metadata_block_picture"] = [base64.b64encode(pic.write()).decode()]
    song.save()


def has_cover(f: Path) -> bool:
    try:
        return bool(_pictures(f))
    except Exception:
        return False


def folder_images(folder: Path) -> list:
    """cover.*, folder.*, front.* image files in an album folder (Navidrome prefers them to embedded art)."""
    return sorted(f for f in folder.iterdir()
                  if f.is_file() and f.suffix.lower() in IMAGES and f.stem.lower() in FOLDER_COVER_NAMES)


def normalize_image(raw: bytes, min_px: int = 200) -> tuple[bytes, str]:
    """Any image -> JPEG (or PNG if it has transparency), at most MAX_COVER px."""
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
    except Exception:
        raise HTTPException(400, "that file is not an image") from None
    if im.width < min_px or im.height < min_px:
        raise HTTPException(400, f"image too small ({im.width}x{im.height}); use at least 500x500")
    im.thumbnail((MAX_COVER, MAX_COVER))
    out = io.BytesIO()
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        if rgba.getchannel("A").getextrema()[0] < 255:  # really transparent: keep it as PNG
            rgba.save(out, "PNG", optimize=True)
            return out.getvalue(), "image/png"
    im.convert("RGB").save(out, "JPEG", quality=90, optimize=True)
    return out.getvalue(), "image/jpeg"


def cover_version(folder: Path, first: Path) -> int:
    """Changes whenever the album's cover could have changed (folder image or the first track)."""
    try:
        return int(max([first.stat().st_mtime] + [f.stat().st_mtime for f in folder_images(folder)]))
    except OSError:
        return 0


def cover_bytes(f: Path):
    """Album cover for a track: the folder image wins over the embedded one (same order as Navidrome)."""
    imgs = folder_images(f.parent)
    if imgs:
        return imgs[0].read_bytes()
    try:
        pics = _pictures(f)
    except Exception:
        return None
    return pics[0] if pics else None


def cover_quality(f: Path) -> str:
    """"small" under 500 px, "compressed" when so few bytes hold the picture that it shows, else ""."""
    data = cover_bytes(f)
    if data is None:
        return ""
    try:
        width, height = Image.open(io.BytesIO(data)).size  # reads the header only
    except Exception:
        return ""
    if min(width, height) < 500:
        return "small"
    return "compressed" if len(data) / (width * height) < 0.03 else ""


@router.get("/api/cover")
def cover(request: Request, file: str, size: int = 0, v: str = ""):
    """size=N gives a small cached WebP thumbnail; v= (cover version) lets the browser cache it for good."""
    f = safe(file)
    cache_hdr = {"Cache-Control": "public, max-age=31536000, immutable"} if v else {"Cache-Control": "no-cache"}
    if size:
        size = max(32, min(size, 600))
        key = hashlib.sha1(f"{f}|{cover_version(f.parent, f)}|{size}".encode()).hexdigest()
        thumb = THUMBS / f"{key}.webp"
        if not thumb.exists():
            data = cover_bytes(f)
            if data is None:
                raise HTTPException(404, "no cover")
            try:
                im = Image.open(io.BytesIO(data))
                im.thumbnail((size, size))
                THUMBS.mkdir(parents=True, exist_ok=True)
                tmp = thumb.with_name(f"{thumb.stem}.{uuid.uuid4().hex}.tmp")  # two requests may build it at once
                im.convert("RGB").save(tmp, "WEBP", quality=82)
                tmp.replace(thumb)
            except Exception:
                raise HTTPException(404, "bad cover") from None
        return cached_file(request, thumb, cache_hdr, "image/webp")
    data = cover_bytes(f)
    if data is None:
        raise HTTPException(404, "no cover")
    mime = "image/png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
    return cached_bytes(request, data, cache_hdr, mime)


def remove_cover(f: Path):
    _set_picture(f, None)


def write_cover(f: Path, img: bytes, mime: str, backup_dir: Path):
    """Put the picture into the song, keeping the one it had in backup_dir (for undo)."""
    old = _pictures(f)
    if old:
        backup_dir.mkdir(parents=True, exist_ok=True)
        (backup_dir / (f.name + ".img")).write_bytes(old[0])
    _set_picture(f, img, mime)


def _addresses(host: str) -> list[str]:
    try:
        return [info[4][0] for info in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)]
    except (OSError, UnicodeError):
        return []


def _allowed(url: httpx.URL) -> bool:
    """Only ordinary web servers on the internet: a pasted link must not reach the router, this machine or
    anything else on the home network (or a VPN). Checked again after every redirect."""
    if url.scheme not in ("http", "https") or url.port not in (None, 80, 443) or not url.host:
        return False
    ips = [ipaddress.ip_address(a.split("%")[0]) for a in _addresses(url.host)]
    return bool(ips) and all(ip.is_global and not ip.is_multicast for ip in ips)


def _download(url: str) -> bytes | None:
    """The body of a 200 answer, or None."""
    target = httpx.URL(url)
    for _ in range(MAX_REDIRECTS + 1):
        if not _allowed(target):
            return None
        with httpx.stream("GET", target, headers={"User-Agent": UA}, follow_redirects=False, timeout=60) as r:
            if r.has_redirect_location:
                target = target.join(r.headers["location"])
                continue
            if r.status_code != 200:
                return None
            data = bytearray()
            for chunk in r.iter_bytes():
                data += chunk
                if len(data) > 25_000_000:
                    raise HTTPException(400, "image larger than 25 MB")
            return bytes(data)
    return None


def fetch_image(url: str) -> bytes:
    if not url.startswith(("https://", "http://")):
        raise HTTPException(400, "the link must start with https://")
    tries = [url]
    if "coverartarchive.org" in url and "front-1200" in url:
        tries += [url.replace("front-1200", "front-500"), url.replace("front-1200", "front")]
    for u in tries:
        try:
            data = _download(u)
        except (httpx.HTTPError, httpx.InvalidURL):
            continue
        if data is not None:
            return data
    # one message for every failure: the difference between them would map the network
    raise HTTPException(400, "could not download the image")


def _https(url: str | None) -> str | None:
    """The Cover Art Archive still answers with http:// links, which the page's security policy blocks."""
    return "https://" + url[7:] if url and url.startswith("http://") else url


@router.get("/api/caa")
def caa(release: str = "", group: str = ""):
    """Every image the Cover Art Archive has for a release (and the release group's front)."""
    out = []
    for kind, mbid in (("release", release), ("release-group", group)):
        if not mbid:
            continue
        try:
            r = httpx.get(f"https://coverartarchive.org/{kind}/{mbid}", headers={"User-Agent": UA},
                          follow_redirects=True, timeout=30)
        except httpx.HTTPError:
            continue
        if r.status_code != 200:
            continue
        for im in r.json().get("images", []):
            th = im.get("thumbnails", {})
            full = _https(th.get("1200") or th.get("large") or im.get("image"))
            if any(x["full"] == full for x in out):
                continue
            out.append({"thumb": _https(th.get("250") or th.get("small") or im.get("image")), "full": full,
                        "types": ", ".join(im.get("types", [])) or "Other", "source": kind})
    return out


@router.get("/api/preview")
def preview(url: str, request: Request):
    """Show a pasted link through the server (avoids hotlink blocks), normalized like a real save."""
    if request.state.user == "token":  # it makes the server fetch any link: for people, not for scripts
        raise HTTPException(403, "log in first")
    img, mime = normalize_image(fetch_image(url))
    return Response(img, media_type=mime)
