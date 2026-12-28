"""What a history entry changed, as before and after, for the History screen."""
import hashlib

from fastapi import APIRouter

from . import tags as tagio
from .changes import lyrics_backup
from .config import MUSIC
from .store import history_entries

router = APIRouter()
TEXT = 600  # characters of a lyrics or NFO file worth showing


def _read(path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:TEXT] if path else None
    except OSError:
        return None


def _gain(v) -> str | None:
    return ", ".join(f"{k}={x}" for k, x in sorted((v or {}).items()) if x is not None) or None


def _changes(e: dict):
    """(file, field, before, after). None: there was nothing, or it is no longer known."""
    for fe in e.get("files") or []:
        for field, old in fe.get("before", {}).items():
            new = fe.get("after", {}).get(field)
            yield (fe["file"], field, tagio.join(old) if isinstance(old, list) else old,
                   None if new is None else tagio.join(new))
        if fe.get("pics") or (e.get("cover") and fe.get("had_cover") is not None):
            yield fe["file"], "cover", None, None
    for fe in e.get("replaygain") or []:
        yield fe["file"], "replaygain", _gain(fe.get("before")), _gain(fe.get("after", {}).get("replaygain"))
    for ly in e.get("lyrics") or []:
        for name in dict.fromkeys(n for n in [*ly["moved"], ly.get("written")] if n):
            old = _read(lyrics_backup(e["id"], ly, name)) if name in ly["moved"] else None
            new = None
            path = MUSIC / ly["dir"] / name
            # shown only if the file still holds what this entry wrote
            if name == ly.get("written") and path.is_file() \
                    and hashlib.sha1(path.read_bytes()).hexdigest() == ly.get("after", {}).get(name):
                new = _read(path)
            yield f"{ly['dir']}/{name}", "lyrics", old, new
    for n in e.get("nfo") or []:
        yield n["path"], "nfo", (n.get("before") or "")[:TEXT] or None, None
    r = e.get("rename")
    if r:
        if r["from"] != r["to"]:
            yield r["to"], "folder", r["from"], r["to"]
        for a, b in r["pairs"]:
            if a != b:
                yield f"{r['to']}/{b}", "file", a, b


@router.get("/api/history/changes")
def changes(ids: str, limit: int = 500):
    """ids: comma separated. Several entries read as one change: the oldest "before" and the newest "after"."""
    wanted = set(ids.split(","))
    out: dict = {}
    for e in history_entries():  # oldest first
        if e["id"] not in wanted:
            continue
        for file, field, before, after in _changes(e):
            row = out.get((file, field))
            if row:
                row["after"] = after
            else:
                out[file, field] = {"file": file, "field": field, "before": before, "after": after}
    return {"changes": list(out.values())[:limit], "total": len(out)}
