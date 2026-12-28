"""The same album twice (two folders, or an MP3 and a FLAC copy): list them and set the extra ones aside.

Nothing is deleted: a copy moves to MUSIC_DIR/.edda-trash/<id>/, and undo in History puts it back.
"""
import os
import time
import uuid
from itertools import combinations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import m3u
from .config import AUDIO, MUSIC, TRASH
from .formats import is_lossless, open_file
from .library import _index
from .navidrome import rescan_after_save
from .organize import _reindex, _rewrite_history
from .paths import audio_files, disc_dirs, rel, safe
from .store import _lock, log_entry
from .text import fold

router = APIRouter()


def _norm(text: str) -> str:
    """Case, accents and punctuation aside. Editions stay: a deluxe release is not a duplicate by its name."""
    return fold(text)


def _describe(a: dict) -> dict:
    """One copy of an album: what it takes to choose which one to keep."""
    titles, formats, rates, size, lossless = set(), set(), [], 0, True
    for f in audio_files(safe(a["path"])):
        size += f.stat().st_size
        formats.add(f.suffix[1:].upper())
        try:
            m = open_file(f)
        except Exception:
            m = None
        title = (m.tags.get("title") if m is not None and m.tags is not None else None) or [f.stem]
        titles.add(_norm(str(title[0])))
        info = getattr(m, "info", None)
        if getattr(info, "bitrate", None):
            rates.append(info.bitrate)
        lossless &= is_lossless(f, info)
    return {"path": a["path"], "album": a["album"], "artist": a.get("albumartist") or a.get("artist", ""),
            "tracks": a["tracks"], "first": a["first"], "cv": a.get("cv", 0), "formats": sorted(formats),
            "bitrate": round(sum(rates) / len(rates) / 1000) if rates else None, "size": size, "lossless": lossless,
            "matched": bool(a.get("mbid")), "cover": "no cover" not in a.get("problems", []), "titles": titles}


def _same(a: dict, b: dict) -> bool:
    """Mostly the same songs. This keeps disc 1 and disc 2 of one release apart."""
    x, y = a["titles"], b["titles"]
    return bool(x and y) and len(x & y) / min(len(x), len(y)) >= 0.8 and min(len(x), len(y)) / max(len(x), len(y)) >= 0.8


def _best(c: dict):
    return c["tracks"], c["lossless"], c["bitrate"] or 0, c["matched"], c["cover"]


def groups() -> list[dict]:
    keys: dict = {}
    for a in _index["albums"]:
        artist, album = _norm(a.get("albumartist") or a.get("artist", "")), _norm(a["album"])
        if a.get("mbid"):
            keys.setdefault(("id", a["mbid"]), []).append(a)
        if artist and album:
            keys.setdefault(("name", artist, album), []).append(a)
    described, links = {}, {}
    for found in keys.values():
        if len(found) < 2:
            continue
        for a in found:
            if a["path"] not in described:
                try:
                    described[a["path"]] = _describe(a)
                except (OSError, HTTPException):
                    described[a["path"]] = {"titles": set()}
        for a, b in combinations(found, 2):
            if _same(described[a["path"]], described[b["path"]]):
                links.setdefault(a["path"], set()).add(b["path"])
                links.setdefault(b["path"], set()).add(a["path"])
    out, seen = [], set()
    for start in sorted(links):
        if start in seen:
            continue
        todo, group = [start], []
        seen.add(start)
        while todo:
            path = todo.pop()
            group.append(described[path])
            for other in links[path] - seen:
                seen.add(other)
                todo.append(other)
        group.sort(key=_best, reverse=True)
        out.append({"best": group[0]["path"], "copies": [{k: v for k, v in c.items() if k != "titles"} for c in group]})
    return out


def _trash_size() -> dict:
    files = [f for f in TRASH.rglob("*") if f.is_file() and f.suffix.lower() in AUDIO] if TRASH.is_dir() else []
    return {"files": len(files), "size": sum(f.stat().st_size for f in files), "folder": TRASH.name}


@router.get("/api/duplicates")
def duplicates():
    return {"groups": groups(), "trash": _trash_size()}


class RemoveRequest(BaseModel):
    keep: str
    remove: list[str]


@router.post("/api/duplicates/remove")
def remove(req: RemoveRequest):
    with _lock:
        # checked again here: only copies of the album being kept can be set aside
        group = next((g for g in groups() if any(c["path"] == req.keep for c in g["copies"])), None)
        copies = {c["path"] for c in group["copies"]} if group else set()
        if not req.remove or req.keep in req.remove or not copies.issuperset(req.remove):
            raise HTTPException(409, "these are no longer copies of the same album: look again")
        for path in req.remove:
            folder = safe(path)
            own = disc_dirs(folder)  # its discs go with it; any other folder with music does not
            if folder == MUSIC or any(f.suffix.lower() in AUDIO for d in folder.iterdir() if d.is_dir() and d not in own
                                      for f in d.rglob("*")):
                raise HTTPException(409, f"{path!r} has other albums inside: move it by hand")
        done, errors = [], []
        for path in req.remove:
            hid = uuid.uuid4().hex[:12]
            dest = TRASH / hid / path
            lists = m3u.playlists()
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                (TRASH / ".ndignore").touch()  # Navidrome skips hidden folders, and this file makes sure
                os.rename(safe(path), dest)
            except OSError as e:
                raise HTTPException(500, f"could not move {path!r}: {e.strerror or e}") from e
            log_entry({"id": hid, "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": path, "kind": "duplicate",
                       "files": [], "trash": rel(dest), "playlists": m3u.follow(lists, {path: rel(dest)}, hid, errors)})
            _rewrite_history({path: rel(dest)}, hid)  # older entries of this copy follow its files
            _reindex(path, None)
            done.append(path)
    rescan_after_save()
    return {"removed": done, **({"errors": errors} if errors else {})}


def restore(e: dict, failed: list[str]) -> int:
    """Put a set-aside copy back (called by /api/undo with the write lock held)."""
    source, back = safe(e["trash"]), safe(e["album"])
    if not source.is_dir():
        raise HTTPException(409, f"{e['album']!r} is no longer in the trash folder")
    if back.exists():
        raise HTTPException(409, f"{e['album']!r} exists again, so the album cannot go back there")
    back.parent.mkdir(parents=True, exist_ok=True)
    lists = m3u.playlists()
    os.rename(source, back)
    m3u.restore(lists, e.get("playlists", []), {e["trash"]: e["album"]}, e["id"], failed)
    _rewrite_history({e["trash"]: e["album"]}, e["id"])
    _reindex(e["trash"], e["album"])
    return len(audio_files(back))
