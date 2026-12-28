"""One row per song for the table view, and the filters saved from it.

The rows come from the same reading that builds the album index, so nothing is read twice. They are cached in
DATA_DIR/tracks.json; an album whose row cache is missing or out of date is read again when the table asks."""
import gzip
import json
import threading
import time

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from .config import DATA
from .library import _index, lyric_states, read_tags
from .paths import audio_files, safe

router = APIRouter()

COLUMNS = ["file", "folder", "title", "artist", "albumartist", "album", "tracknumber", "discnumber", "date", "genre",
           "composer", "format", "bitrate", "rate", "bits", "length", "lyrics", "writable"]
_cache: dict = {}  # album path -> {"sig": [...], "rows": [...]}
_lock = threading.Lock()
_loaded = False
BUDGET = 4.0  # seconds one request may spend reading albums that are not cached; the client asks again


def signature(entry: dict) -> list:
    return [entry.get("dm"), entry.get("am"), entry.get("tracks")]


def rows_of(folder: str, tracks: list, states: list) -> list:
    out = []
    for tr, (state, _) in zip(tracks, states, strict=True):
        tags = tr["tags"]
        out.append([tr["file"], folder, *(tags.get(k, "") for k in COLUMNS[2:11]),
                    tr["file"].rsplit(".", 1)[-1].upper(), tr.get("bitrate"), tr.get("rate"), tr.get("bits"),
                    tr.get("length"), state or "", tr.get("writable", True)])
    return out


def note(entry: dict, tracks: list, states: list):
    """Called by the library every time it reads an album."""
    with _lock:
        _cache[entry["path"]] = {"sig": signature(entry), "rows": rows_of(entry["path"], tracks, states)}


def _load():
    global _loaded
    if _loaded:
        return
    _loaded = True
    try:
        saved = json.loads((DATA / "tracks.json").read_text())
        if saved.get("columns") == COLUMNS:
            for path, value in saved["albums"].items():
                _cache.setdefault(path, value)
    except (OSError, ValueError, KeyError, AttributeError):
        pass  # no cache yet, or from another version: read again


def persist():
    """Written next to index.json, after the library has been read."""
    with _lock:
        _load()
        alive = {a["path"] for a in _index["albums"]}
        for path in [p for p in _cache if p not in alive]:
            del _cache[path]
        try:
            tmp = DATA / "tracks.tmp"
            tmp.write_text(json.dumps({"columns": COLUMNS, "albums": _cache}, ensure_ascii=False))
            tmp.replace(DATA / "tracks.json")
        except OSError:
            pass


def _read(entry: dict):
    folder = safe(entry["path"])
    files = audio_files(folder)
    note(entry, [read_tags(f) for f in files], lyric_states(files))


@router.get("/api/tracks")
def tracks(request: Request):
    """Every song, as arrays in the order of "columns". pending: albums still to be read; ask again for them."""
    with _lock:
        _load()
    until, rows, pending = time.monotonic() + BUDGET, [], 0
    for entry in list(_index["albums"]):
        cached = _cache.get(entry["path"])
        if not cached or cached["sig"] != signature(entry):
            if time.monotonic() < until:
                try:
                    _read(entry)
                    cached = _cache[entry["path"]]
                except Exception:  # a folder that just moved or cannot be read
                    cached = None
            else:
                pending += 1
        if cached:
            rows += cached["rows"]
    body = json.dumps({"columns": COLUMNS, "rows": rows, "pending": pending, "ready": _index["ready"]},
                      ensure_ascii=False, separators=(",", ":")).encode()
    if "gzip" in request.headers.get("accept-encoding", ""):  # tens of thousands of songs: a tenth of the size
        return Response(gzip.compress(body, 4), media_type="application/json", headers={"Content-Encoding": "gzip"})
    return Response(body, media_type="application/json")


class SavedFilter(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    filter: dict


class SavedFilters(BaseModel):
    filters: list[SavedFilter] = Field(max_length=100)


@router.get("/api/filters")
def saved_filters():
    try:
        return {"filters": json.loads((DATA / "filters.json").read_text())}
    except (OSError, ValueError):
        return {"filters": []}


@router.put("/api/filters")
def save_filters(req: SavedFilters):
    tmp = DATA / "filters.tmp"
    tmp.write_text(json.dumps([f.model_dump() for f in req.filters], ensure_ascii=False))
    tmp.replace(DATA / "filters.json")
    return saved_filters()
