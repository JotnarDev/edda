"""The same song twice: by its sound (Chromaprint fingerprints, made and compared here) and by artist and title.

Setting a copy aside moves it, with its lyrics, to MUSIC_DIR/.edda-trash/<id>/; undo in History puts it back.
"""
import array
import json
import os
import shutil
import sqlite3
import subprocess
import threading
import time
import uuid
from itertools import combinations
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import integrity, m3u
from .config import DATA, MUSIC, TRASH
from .formats import is_lossless, open_file
from .library import _index
from .navidrome import rescan_after_save
from .organize import _reindex, _rewrite_history, sidecars
from .paths import album_dir, audio_files, rel, safe
from .store import _lock, log_entry
from .text import fold

router = APIRouter()
_job = {"running": False, "done": 0, "total": 0, "current": "", "stop": False}
_guard = threading.Lock()
SECONDS = 60          # of each song that are fingerprinted
SAME_SOUND = 0.85     # share of equal bits; different recordings stay near 0.5
MAX_OFFSET = 40       # items (about 5 s) one copy may start later than the other


def available() -> bool:
    return shutil.which("fpcalc") is not None


# ------------------------------------------------------------------ fingerprints

def _db() -> sqlite3.Connection:
    db = sqlite3.connect(DATA / "fingerprints.db")
    db.execute("CREATE TABLE IF NOT EXISTS fp (path TEXT PRIMARY KEY, size INTEGER, mtime INTEGER, duration REAL, data BLOB)")
    return db


def fingerprint(f: Path) -> tuple[float, array.array]:
    r = subprocess.run(["fpcalc", "-raw", "-json", "-length", str(SECONDS), str(f)], capture_output=True, timeout=120,
                       check=False)
    try:
        out = json.loads(r.stdout)
        return float(out["duration"]), array.array("I", (x & 0xFFFFFFFF for x in out["fingerprint"]))
    except (ValueError, KeyError):
        return 0.0, array.array("I")  # unreadable: the integrity check is what reports it


def similarity(a: array.array, b: array.array) -> float:
    """The share of equal bits at the best alignment of the two."""
    shortest, best = min(len(a), len(b)), 0.0
    if shortest < 40:  # a few seconds say nothing
        return 0.0
    for offset in sorted(range(-MAX_OFFSET, MAX_OFFSET + 1), key=abs):
        x, y = (a[offset:], b) if offset >= 0 else (a, b[-offset:])
        n = min(len(x), len(y))
        if n < shortest * 0.6:
            continue
        different = sum((p ^ q).bit_count() for p, q in zip(x, y, strict=False))
        best = max(best, 1 - different / (32 * n))
        if best >= 0.97:
            break
    return best


def _keys(data: array.array) -> list[int]:
    """A sample of the fingerprint that two copies of one recording mostly share: who to compare with whom."""
    distinct = {x >> 12 for x in data}
    if len(distinct) < 8:  # silence, or one long tone: everything would match it
        return []
    return sorted(distinct, key=lambda v: (v * 2654435761) & 0xFFFFFFFF)[:60]


def _by_sound(prints: dict[str, tuple]) -> list[list[str]]:
    index: dict[int, list[str]] = {}
    shared: dict[tuple, int] = {}
    for path, (_, data) in sorted(prints.items()):
        for key in _keys(data):
            others = index.setdefault(key, [])
            if len(others) <= 200:  # a key this common tells nothing
                for other in others:
                    shared[(other, path)] = shared.get((other, path), 0) + 1
                others.append(path)
    pairs = [(a, b) for (a, b), n in shared.items()
             if n >= 3 and abs(prints[a][0] - prints[b][0]) <= 7 and similarity(prints[a][1], prints[b][1]) >= SAME_SOUND]
    return _join(pairs)


def _join(pairs: list[tuple[str, str]]) -> list[list[str]]:
    parent: dict[str, str] = {}

    def root(x):
        while parent.setdefault(x, x) != x:
            x = parent[x] = parent[parent[x]]
        return x

    for a, b in pairs:
        parent[root(a)] = root(b)
    groups: dict[str, list[str]] = {}
    for x in parent:
        groups.setdefault(root(x), []).append(x)
    return [sorted(g) for g in groups.values()]


# ------------------------------------------------------------------ grouping

def _describe(path: str, duration: float) -> dict:
    f = MUSIC / path
    try:
        m = open_file(f)
    except Exception:
        m = None
    tags = m.tags if m is not None and m.tags is not None else {}
    info = getattr(m, "info", None)

    def first(key):
        return str((tags.get(key) or [""])[0])

    return {"path": path, "album": first("album"), "artist": first("artist"), "title": first("title") or f.stem,
            "duration": round(duration or getattr(info, "length", 0) or 0), "format": f.suffix[1:].upper(),
            "lossless": info is not None and is_lossless(f, info), "bits": getattr(info, "bits_per_sample", 0) or 0,
            "rate": getattr(info, "sample_rate", 0) or 0,
            "bitrate": round((getattr(info, "bitrate", 0) or 0) / 1000), "size": f.stat().st_size}


def _best(c: dict):
    real = c["lossless"] and not c["suspect"]
    return real, c["bits"] if real else 0, c["rate"] if real else 0, c["bitrate"]


def _groups(prints: dict[str, tuple]) -> list[dict]:
    found = [("audio", g) for g in _by_sound(prints)]
    together = {frozenset(p) for _, g in found for p in combinations(g, 2)}
    named: dict[tuple, list[str]] = {}
    described = {}
    for path, (duration, _) in prints.items():
        try:
            c = described[path] = _describe(path, duration)
        except OSError:
            continue
        key = fold(c["artist"]), fold(c["title"])
        if all(key):
            named.setdefault(key, []).append(path)
    pairs = [(a, b) for g in named.values() for a, b in combinations(g, 2)
             if frozenset((a, b)) not in together and abs(described[a]["duration"] - described[b]["duration"]) <= 5]
    found += [("title", g) for g in _join(pairs)]
    suspect = integrity.suspects()
    out = []
    for kind, paths in found:
        copies = [{**described[p], "suspect": p in suspect} for p in paths if p in described]
        if len(copies) > 1:
            out.append({"kind": kind, "copies": sorted(copies, key=_best, reverse=True)})
    return sorted(out, key=lambda g: (g["kind"], g["copies"][0]["artist"].casefold(), g["copies"][0]["title"].casefold()))


# ------------------------------------------------------------------ the job

def all_songs() -> list[str]:
    out = []
    for a in _index["albums"]:
        try:
            out += [rel(f) for f in audio_files(safe(a["path"]))]
        except (OSError, HTTPException):
            pass
    return out


def _result_file() -> Path:
    return DATA / "song-duplicates.json"


def _result() -> list[dict]:
    try:
        return json.loads(_result_file().read_text())
    except (OSError, ValueError):
        return []


def run(files: list[str]):
    _job.update(running=True, done=0, total=len(files), current="", stop=False)
    try:
        prints = {}
        db = _db()
        try:
            for path in files:
                if _job["stop"]:
                    return  # half a library would show half the duplicates: keep the last full result
                _job["current"] = path
                try:
                    st = (MUSIC / path).stat()
                    row = db.execute("SELECT size, mtime, duration, data FROM fp WHERE path = ?", (path,)).fetchone()
                    if row and row[:2] == (st.st_size, st.st_mtime_ns):
                        prints[path] = row[2], array.array("I", row[3])
                    else:
                        duration, data = fingerprint(MUSIC / path)
                        prints[path] = duration, data
                        with db:
                            db.execute("INSERT OR REPLACE INTO fp VALUES (?, ?, ?, ?, ?)",
                                       (path, st.st_size, st.st_mtime_ns, duration, data.tobytes()))
                except (OSError, subprocess.TimeoutExpired):
                    pass
                _job["done"] += 1
        finally:
            db.close()
        _job["current"] = ""
        _result_file().write_text(json.dumps(_groups(prints)))
    finally:
        _job.update(running=False, current="")


@router.post("/api/duplicates/songs")
def start():
    if not available():
        raise HTTPException(400, "fpcalc is not installed")
    with _guard:
        if _job["running"]:
            raise HTTPException(409, "already running")
        files = all_songs()
        _job.update(running=True, done=0, total=len(files))
    threading.Thread(target=run, args=(files,), daemon=True).start()
    return {"ok": True}


def _current() -> list[dict]:
    """The last result without the files that are gone since."""
    groups = [{**g, "copies": [c for c in g["copies"] if (MUSIC / c["path"]).is_file()]} for g in _result()]
    return [g for g in groups if len(g["copies"]) > 1]


@router.get("/api/duplicates/songs")
def status():
    return {**_job, "available": available(), "scanned": _result_file().exists(), "groups": _current()}


@router.post("/api/duplicates/songs/stop")
def stop():
    _job["stop"] = True
    return {"ok": True}


class RemoveRequest(BaseModel):
    keep: str
    remove: list[str]


@router.post("/api/duplicates/songs/remove")
def remove(req: RemoveRequest):
    errors, done = [], []
    with _lock:
        # only copies of the song being kept can be set aside
        copies = [{c["path"] for c in g["copies"]} for g in _current()]
        if not req.remove or req.keep in req.remove or not any({req.keep, *req.remove} <= c for c in copies):
            raise HTTPException(409, "these are no longer copies of the same song: look again")
        for path in req.remove:
            f = safe(path)
            album = album_dir(f)
            names = sorted(x.name for x in f.parent.iterdir() if x.is_file())
            hid = uuid.uuid4().hex[:12]
            moves = []
            try:
                (TRASH / hid).mkdir(parents=True, exist_ok=True)
                (TRASH / ".ndignore").touch()
                for name in [f.name, *sidecars(f, names)]:
                    source = f.parent / name
                    moves.append([rel(source), rel(TRASH / hid / rel(source))])
                lists = m3u.playlists()
                move_all(moves)
            except OSError as e:
                raise HTTPException(500, f"could not move {path!r}: {e.strerror or e}") from e
            log_entry({"id": hid, "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": rel(album), "kind": "duplicate",
                       "what": f.name, "files": [], "trash": moves[0][1], "moves": moves,
                       "playlists": m3u.follow(lists, dict(moves), hid, errors)})
            _rewrite_history(dict(moves), hid)  # older entries of this song follow it
            _reindex(rel(album), rel(album))
            done.append(path)
    rescan_after_save()
    return {"removed": done, **({"errors": errors} if errors else {})}


def move_all(moves: list[list[str]]):
    """All or nothing: a song must not end up apart from its lyrics."""
    done = []
    try:
        for a, b in moves:
            (MUSIC / b).parent.mkdir(parents=True, exist_ok=True)
            os.rename(MUSIC / a, MUSIC / b)
            done.append((a, b))
    except OSError:
        for a, b in reversed(done):
            os.rename(MUSIC / b, MUSIC / a)
        raise


def restore(e: dict, failed: list[str]) -> int:
    """Put a set-aside song back (called by /api/undo with the write lock held)."""
    moves = e["moves"]
    for a, b in moves:
        if not safe(b).is_file():
            raise HTTPException(409, f"Not undone: {b} is no longer there")
        if safe(a).exists():
            raise HTTPException(409, f"Not undone: {a!r} exists again, and it would be overwritten")
    lists = m3u.playlists()
    back = [[b, a] for a, b in moves]
    move_all(back)
    m3u.restore(lists, e.get("playlists", []), dict(back), e["id"], failed)
    _rewrite_history(dict(back), e["id"])
    _reindex(e["album"], e["album"])
    return 1
