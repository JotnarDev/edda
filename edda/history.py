"""History listing and undo of every kind of change."""
import hashlib
import shutil

import mutagen
from fastapi import APIRouter, HTTPException

from .config import COVERS_BAK
from .covers import remove_cover, write_cover
from .duplicates import restore
from .library import refresh_album_in_index
from .navidrome import rescan_after_save
from .organize import undo_rename
from .paths import artist_dir, safe
from .replaygain import write_gain
from .store import _lock, history_entries, rewrite_history

router = APIRouter()


@router.get("/api/history")
def history(album: str | None = None):
    items = [e for e in history_entries() if not album or e["album"] == album]
    return [{"id": e["id"], "ts": e["ts"], "album": e["album"], "files": len(e["files"] or e.get("replaygain") or e.get("nfo") or []),
     "kind": e.get("kind", "album"),
             "cover": e.get("cover"), "lyrics": len(e.get("lyrics", [])), "what": e.get("what", ""),
             "undone": e.get("undone", False)} for e in reversed(items[-200:])]


@router.post("/api/undo/{hid}")
def undo(hid: str):
    entries = history_entries()
    e = next((x for x in entries if x["id"] == hid), None)
    if not e:
        raise HTTPException(404, "not found")
    if e.get("rename") or e.get("trash"):  # a move: the paths of the other entries change with it, re-read them after
        with _lock:
            if e.get("undone"):
                return {"restored": 0}
            restored = undo_rename(e) if e.get("rename") else restore(e)
            entries = history_entries()
            for x in entries:
                if x["id"] == hid:
                    x["undone"] = True
            rewrite_history(entries)
        rescan_after_save()
        return {"restored": restored}
    restored = 0
    with _lock:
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
                src = COVERS_BAK / hid / "lyrics" / hashlib.sha1(ly["dir"].encode()).hexdigest()[:10] / name
                if not src.exists():  # entries saved before backups were split per folder
                    src = COVERS_BAK / hid / "lyrics" / name
                if src.exists() and not (d / name).exists():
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
            m = mutagen.File(f, easy=True)
            for k, v in fe["before"].items():
                if v:
                    m.tags[k] = [x.strip() for x in v.split(";")] if k in ("genre", "artist") else v
                elif k in m.tags:
                    del m.tags[k]
            m.save()
            bak = COVERS_BAK / hid / (f.name + ".img")
            if e.get("cover") and bak.exists():
                data = bak.read_bytes()
                mime = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
                write_cover(f, data, mime, COVERS_BAK / (hid + "-undo"))
            elif e.get("cover") and fe.get("had_cover") is False:
                remove_cover(f)
            restored += 1
        fold = e.get("folder")
        if fold:
            folder = safe(e["album"])
            (folder / fold["written"]).unlink(missing_ok=True)
            for name in fold["moved"]:
                src = COVERS_BAK / hid / "folder" / name
                if src.exists() and not (folder / name).exists():
                    shutil.move(src, folder / name)
        e["undone"] = True
        rewrite_history(entries)
    if not (e.get("artist") or e.get("logo") or e.get("info") is not None or e.get("lyrics") or e.get("nfo")):
        refresh_album_in_index(e["album"])
    return {"restored": restored}
