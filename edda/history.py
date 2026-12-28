"""History listing and undo of every kind of change."""
import shutil

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from . import songs
from . import tags as tagio
from .changes import check_group, check_undo, lyrics_backup
from .config import COVERS_BAK
from .covers import remove_cover, restore_pictures, write_cover
from .duplicates import restore
from .formats import open_file
from .library import refresh_album_in_index
from .navidrome import rescan_after_save
from .organize import undo_rename
from .paths import artist_dir, safe
from .replaygain import write_gain
from .store import _lock, history_entries, rewrite_history

router = APIRouter()


# the filters of the History screen -> which entry kinds they show ("album": tags and covers, saved without a kind)
KINDS = {"tags": {"album"}, "artist": {"artist", "logo", "artist-info"}}


def _summary(e: dict) -> dict:
    return {"id": e["id"], "ts": e["ts"], "album": e["album"],
            "files": len(e["files"] or e.get("replaygain") or e.get("nfo") or []), "kind": e.get("kind", "album"),
            "cover": e.get("cover"), "lyrics": len(e.get("lyrics", [])), "what": e.get("what", ""),
            "undone": e.get("undone", False)}


def _group_key(e: dict) -> tuple:
    """Entries next to each other with the same key are one line of the grouped history: same album, same
    action, same day. Moves are never grouped: each one changes the paths the others speak of."""
    kind = e.get("kind", "album")
    if kind in ("rename", "duplicate"):
        return (e["id"],)
    what = e.get("what", "")
    action = ("translation" if "translat" in what else "") if kind == "lyrics" else what
    return (e["album"], kind, action, e["ts"][:10], e.get("undone", False))


def _paths(e: dict) -> set:
    return {x["file"] for k in ("files", "replaygain") for x in e.get(k) or []} | {n["path"] for n in e.get("nfo") or []}


def _group(members: list[dict]) -> dict:
    """members: newest first."""
    out = _summary(members[0])
    whats = {e.get("what", "") for e in members}
    out.update(ids=[e["id"] for e in members], files=len(set().union(*map(_paths, members))),
               lyrics=sum(len(e.get("lyrics", [])) for e in members), cover=any(e.get("cover") for e in members),
               what=whats.pop() if len(whats) == 1 else "")
    return out


@router.get("/api/history")
def history(album: str | None = None, kind: str = "all", q: str = "", before: str = "",
            limit: int = Query(200, ge=1, le=1000), grouped: bool = False):
    """Newest first. before=<id of the last one shown> gives the next page. grouped=1: one item per album and
    action, with the ids of its entries (limit then counts items, and before is the last id of the last one)."""
    entries = history_entries()
    if before:  # by position, so it does not matter whether that entry matches the filters
        entries = entries[:next((i for i, e in enumerate(entries) if e["id"] == before), 0)]
    wanted, q = KINDS.get(kind, {kind}), q.strip().casefold()
    groups: list = []
    last = None
    for e in reversed(entries):
        if (album and e["album"] != album) or (kind != "all" and e.get("kind", "album") not in wanted) \
                or (q and q not in f"{e['album']} {e.get('what', '')}".casefold()):
            continue
        key = _group_key(e) if grouped else (e["id"],)
        if key == last:
            groups[-1].append(e)
            continue
        if len(groups) == limit:
            break
        groups.append([e])
        last = key
    return [_group(g) if grouped else _summary(g[0]) for g in groups]


@router.post("/api/undo/{hid}")
def undo(hid: str):
    with _lock:
        entries = history_entries()
        e = next((x for x in entries if x["id"] == hid), None)
        if not e:
            raise HTTPException(404, "not found")
        if e.get("undone"):
            return {"restored": 0}
        check_undo(e, entries)
        warnings = []
        moved = bool(e.get("rename") or e.get("trash"))  # the paths of the other entries change with it
        if moved:
            if e.get("rename"):
                restored = undo_rename(e, warnings)
            else:  # an album or one song, set aside as a duplicate
                restored = songs.restore(e, warnings) if e.get("moves") else restore(e, warnings)
            entries = history_entries()  # re-read: the move rewrote them
            next(x for x in entries if x["id"] == hid)["undone"] = True
            rewrite_history(entries)
        else:
            restored = _restore(e, hid)
            e["undone"] = True
            rewrite_history(entries)
    if moved:
        rescan_after_save()
    elif not (e.get("artist") or e.get("logo") or e.get("info") is not None or e.get("lyrics") or e.get("nfo")):
        refresh_album_in_index(e["album"])
    return {"restored": restored, **({"warnings": warnings} if warnings else {})}


class Group(BaseModel):
    ids: list[str]


@router.post("/api/undo-group")
def undo_group(req: Group):
    """Undo several entries, newest first. Nothing is touched if something newer is in the way of any of them.
    If one fails halfway, the ones already undone stay undone and "error" says why it stopped."""
    with _lock:
        entries = history_entries()
        wanted = set(req.ids)
        group = [e for e in reversed(entries) if e["id"] in wanted and not e.get("undone")]
        check_group([e for e in group if not (e.get("rename") or e.get("moves"))], entries)
    restored, done, warnings, error = 0, 0, [], None
    for e in group:
        try:
            r = undo(e["id"])
        except HTTPException as err:
            if not done:
                raise
            error = err.detail
            break
        restored += r["restored"]
        warnings += r.get("warnings", [])
        done += 1
    out = {"restored": restored, "done": done, "total": len(group), "warnings": warnings}
    return {**out, "error": error} if error else out


def _restore(e: dict, hid: str) -> int:
    """Put files back as they were (called with the write lock held, after check_undo)."""
    restored = 0
    info = e.get("info")
    if info is not None:
        path = artist_dir(e["album"]) / "artist.json"
        if info.get("before") is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(info["before"])
        restored = 1
    logo = e.get("logo")
    if logo:
        d = artist_dir(e["album"])
        if logo.get("written"):
            (d / logo["written"]).unlink(missing_ok=True)
        for name in logo["moved"]:
            src = COVERS_BAK / hid / "logo" / name
            if src.exists() and not (d / name).exists():
                shutil.move(src, d / name)
        restored = 1
    for ly in e.get("lyrics", []):
        d = safe(ly["dir"])
        if ly.get("written"):
            (d / ly["written"]).unlink(missing_ok=True)
        for name in ly["moved"]:
            src = lyrics_backup(hid, ly, name)
            if src and not (d / name).exists():
                d.mkdir(parents=True, exist_ok=True)
                shutil.move(src, d / name)
        restored += 1
    art = e.get("artist")
    if art:
        d = artist_dir(e["album"])
        (d / art["written"]).unlink(missing_ok=True)
        for name in art["moved"]:
            src = COVERS_BAK / hid / "artist" / name
            if src.exists() and not (d / name).exists():
                shutil.move(src, d / name)
        restored = 1
    for n in e.get("nfo", []):
        path = safe(n["path"])
        if n["before"] is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(n["before"])
        restored += 1
    for fe in e.get("replaygain", []):
        write_gain(safe(fe["file"]), fe["before"])
        restored += 1
    for fe in e["files"]:
        f = safe(fe["file"])
        m = open_file(f)
        tagio.restore(m, fe["before"])
        tagio.save(m, f)
        bak = COVERS_BAK / hid / (f.name + ".img")
        if fe.get("pics"):
            restore_pictures(f, COVERS_BAK / hid / fe["pics"])
        elif e.get("cover") and bak.exists():
            data = bak.read_bytes()
            mime = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
            write_cover(f, data, mime, COVERS_BAK / (hid + "-undo"))
        elif e.get("cover") and fe.get("had_cover") is False:
            remove_cover(f)
        restored += 1
    fold = e.get("folder")
    if fold:
        folder = safe(e["album"])
        for name in [fold["written"], *fold.get("also", [])]:
            (folder / name).unlink(missing_ok=True)
        for name in fold["moved"]:
            src = COVERS_BAK / hid / "folder" / name
            if src.exists() and not (folder / name).exists():
                shutil.move(src, folder / name)
    return restored
