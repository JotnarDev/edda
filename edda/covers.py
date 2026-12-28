"""Album covers: embedded pictures, folder images, normalizing, thumbnails, downloads."""
import base64
import hashlib
import io
import ipaddress
import json
import socket
import uuid
from pathlib import Path

import httpx
import mutagen
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from mutagen.apev2 import BINARY, APEValue
from mutagen.asf import ASFByteArrayAttribute
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC
from mutagen.mp4 import MP4, MP4Cover
from PIL import Image

from .caching import cached_bytes, cached_file
from .config import FOLDER_COVER_NAMES, IMAGES, MAX_COVER, THUMBS, UA
from .formats import ID3_FILES, open_file, open_id3
from .paths import album_dir, disc_dirs, safe
from .tags import save_id3

router = APIRouter()
MAX_REDIRECTS = 5


OGG = (".ogg", ".opus")

# A picture is {"type", "mime", "desc", "data", ...}; type 3 is the front cover. None: the format has no types and
# this is the one players show (the first of an m4a, the old COVERART comment of Ogg).
_FLAC_EXTRA = ("width", "height", "depth", "colors")


def _from_block(p: Picture) -> dict:
    return {"type": int(p.type), "mime": p.mime, "desc": p.desc, "data": p.data, **{k: getattr(p, k) for k in _FLAC_EXTRA}}


def _to_block(d: dict) -> Picture:
    p = Picture()
    p.type, p.mime, p.desc, p.data = d["type"], d["mime"], d["desc"], d["data"]
    for k in _FLAC_EXTRA:
        setattr(p, k, d.get(k, 0))
    return p


# APEv2 names a picture by its item: "Cover Art (Front)"; the value is a file name, a null and the image.
_APE_TYPES = {"cover art (front)": 3, "cover art (back)": 4, "cover art (leaflet)": 5, "cover art (media)": 6}


def _mime(data: bytes) -> str:
    return "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"


def _ape_pictures(tags) -> list[dict]:
    out = []
    for key, value in (tags or {}).items():
        if key.lower().startswith("cover art ("):
            desc, _, data = bytes(value.value).partition(b"\0")
            out.append({"type": _APE_TYPES.get(key.lower(), 0), "mime": _mime(data), "desc": desc.decode(errors="replace"),
                        "data": data, "key": key})
    return sorted(out, key=lambda p: p["key"].lower())


def _asf_text(data: bytes, start: int) -> tuple[str, int]:
    """A UTF-16 text ending in two nulls, and where the next thing begins."""
    end = start
    while data[end:end + 2] not in (b"\0\0", b""):
        end += 2
    return data[start:end].decode("utf-16-le", errors="replace"), end + 2


def _asf_picture(value: bytes) -> dict:
    """WM/Picture: type, size, mime, description, image."""
    size = int.from_bytes(value[1:5], "little")
    mime, at = _asf_text(value, 5)
    desc, at = _asf_text(value, at)
    return {"type": value[0], "mime": mime, "desc": desc, "data": value[at:at + size]}


def _write_mapped(f: Path, ext: str, pictures: list[dict]):
    song = open_file(f).audio
    if song.tags is None:
        song.add_tags()
    if ext == ".wma":
        if "WM/Picture" in song.tags:
            del song.tags["WM/Picture"]
        values = [ASFByteArrayAttribute(bytes([d["type"]]) + len(d["data"]).to_bytes(4, "little")
                                        + f"{d['mime']}\0{d['desc']}\0".encode("utf-16-le") + d["data"]) for d in pictures]
        if values:
            song.tags["WM/Picture"] = values
    else:
        for key in [k for k in song.tags if k.lower().startswith("cover art (")]:
            del song.tags[key]
        for d in pictures:
            name = d["desc"] if "key" in d else d["desc"] + (".png" if d["mime"] == "image/png" else ".jpg")
            key = d.get("key") or next((k.title() for k, kind in _APE_TYPES.items() if kind == d["type"]), "Cover Art (Other)")
            song.tags[key] = APEValue(name.encode() + b"\0" + d["data"], BINARY)
    song.save()


def read_pictures(f: Path) -> list[dict]:
    """Every picture inside a song, as the file keeps them."""
    ext = f.suffix.lower()
    if ext in ID3_FILES:
        return [{"type": int(p.type), "mime": p.mime, "desc": p.desc, "data": p.data, "encoding": int(p.encoding)}
                for p in open_id3(f).getall("APIC")]
    if ext in (".wv", ".ape"):
        return _ape_pictures(open_file(f).audio.tags)
    if ext == ".wma":
        return [_asf_picture(bytes(v.value)) for v in (open_file(f).audio.tags or {}).get("WM/Picture", [])]
    if ext == ".flac":
        return [_from_block(p) for p in FLAC(f).pictures]
    if ext == ".m4a":
        return [{"type": None if i == 0 else 0, "mime": "image/png" if c.imageformat == MP4Cover.FORMAT_PNG else "image/jpeg",
                 "desc": "", "data": bytes(c), "format": int(c.imageformat)}
                for i, c in enumerate((MP4(f).tags or {}).get("covr", []))]
    if ext in OGG:  # base64 FLAC picture blocks in the comments; COVERART is the old way
        tags = mutagen.File(f).tags or {}
        blocks = [_from_block(Picture(base64.b64decode(b))) for b in tags.get("metadata_block_picture", [])]
        mimes = list(tags.get("coverartmime", []))
        return blocks + [{"type": None, "mime": mimes[i] if i < len(mimes) else "", "desc": "",
                          "data": base64.b64decode(b), "legacy": True} for i, b in enumerate(tags.get("coverart", []))]
    return []


def write_pictures(f: Path, pictures: list[dict]):
    """Make these the pictures of a song: all of them, and no others."""
    ext = f.suffix.lower()
    if ext in ID3_FILES:
        id3 = open_id3(f)
        id3.delall("APIC")
        for d in pictures:
            id3.add(APIC(encoding=d.get("encoding", 3), mime=d["mime"], type=d["type"], desc=d["desc"], data=d["data"]))
        save_id3(id3, f)
        return
    if ext in (".wv", ".ape", ".wma"):
        _write_mapped(f, ext, pictures)
        return
    if ext not in (".flac", ".m4a", *OGG):
        raise ValueError(f"cannot write a cover into {ext} files")
    song = FLAC(f) if ext == ".flac" else MP4(f) if ext == ".m4a" else mutagen.File(f)
    if ext == ".flac":
        song.clear_pictures()
        for d in pictures:
            song.add_picture(_to_block(d))
    else:
        if song.tags is None:
            song.add_tags()
        for key in ("covr",) if ext == ".m4a" else ("metadata_block_picture", "coverart", "coverartmime"):
            if key in song.tags:
                del song.tags[key]
        if ext == ".m4a":
            if pictures:
                song.tags["covr"] = [MP4Cover(d["data"], imageformat=d["format"]) for d in pictures]
        else:
            blocks = [base64.b64encode(_to_block(d).write()).decode() for d in pictures if not d.get("legacy")]
            old = [d for d in pictures if d.get("legacy")]
            if blocks:
                song.tags["metadata_block_picture"] = blocks
            if old:
                song.tags["coverart"] = [base64.b64encode(d["data"]).decode() for d in old]
                if any(d["mime"] for d in old):
                    song.tags["coverartmime"] = [d["mime"] for d in old]
    song.save()


def _front(pictures: list[dict]) -> list[int]:
    """Which pictures are the cover: those marked front; else a first one of no particular kind. A back cover or
    a booklet page on its own is not a cover."""
    marked = [i for i, p in enumerate(pictures) if p["type"] in (3, None)]
    return marked or ([0] if pictures and pictures[0]["type"] == 0 else [])


def _pictures(f: Path) -> list:
    """The image data of a song's pictures, the cover first."""
    pictures = read_pictures(f)
    front = _front(pictures)
    return [pictures[i]["data"] for i in front] + [p["data"] for i, p in enumerate(pictures) if i not in front]


def _with_cover(pictures: list[dict], img: bytes | None, mime: str) -> list[dict]:
    """The pictures with the cover replaced (img=None: without a cover); everything else stays."""
    front = _front(pictures)
    rest = [p for i, p in enumerate(pictures) if i not in front]
    if not img:
        return rest
    desc, n = "Cover", 1
    while any(p["desc"] == desc for p in rest):  # MP3 keeps one picture per description
        n += 1
        desc = f"Cover {n}"
    png = mime == "image/png"
    new = {"type": 3, "mime": mime, "desc": desc, "data": img,
           "format": int(MP4Cover.FORMAT_PNG if png else MP4Cover.FORMAT_JPEG)}
    return [new, *rest]


def has_cover(f: Path) -> bool:
    try:
        return bool(read_pictures(f))
    except Exception:
        return False


def folder_images(folder: Path) -> list:
    """cover.*, folder.*, front.* image files in an album folder (Navidrome prefers them to embedded art)."""
    return sorted(f for f in folder.iterdir()
                  if f.is_file() and f.suffix.lower() in IMAGES and f.stem.lower() in FOLDER_COVER_NAMES)


def album_images(folder: Path) -> list:
    """Cover images of an album, those in its disc folders too."""
    return [f for d in [folder, *disc_dirs(folder)] for f in folder_images(d)]


def song_images(f: Path) -> list:
    """The folder images a song is shown with: its own folder's first, else the album's."""
    return folder_images(f.parent) or album_images(album_dir(f))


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
        return int(max([first.stat().st_mtime] + [f.stat().st_mtime for f in [*folder_images(folder), *song_images(first)]]))
    except OSError:
        return 0


def cover_bytes(f: Path):
    """Album cover for a track: the folder image wins over the embedded one (same order as Navidrome)."""
    imgs = song_images(f)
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
    write_pictures(f, _with_cover(read_pictures(f), None, ""))


def write_cover(f: Path, img: bytes, mime: str, backup_dir: Path) -> str:
    """Put the cover into the song. Every picture it had is kept in backup_dir (for undo), under the returned name."""
    old = read_pictures(f)
    name = hashlib.sha1(str(f).encode()).hexdigest()[:16] + ".pics.json"
    backup_dir.mkdir(parents=True, exist_ok=True)
    (backup_dir / name).write_text(json.dumps([{**p, "data": base64.b64encode(p["data"]).decode()} for p in old]))
    write_pictures(f, _with_cover(old, img, mime))
    return name


def restore_pictures(f: Path, backup: Path):
    write_pictures(f, [{**p, "data": base64.b64decode(p["data"])} for p in json.loads(backup.read_text())])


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
