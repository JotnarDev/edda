"""What each history entry touched, and whether it can be undone without losing anything newer.

Every entry keeps, next to what was there before, what it left behind ("after"). Undo refuses when a later entry
touched the same thing, or when the files no longer hold what the entry left.
"""
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from fastapi import HTTPException

from . import config
from . import tags as tagio
from .covers import read_pictures
from .formats import open_file

MISSING = object()


@dataclass
class Target:
    """One thing an entry changed: a field of a song, its pictures, its ReplayGain, or a whole sidecar file."""
    key: tuple
    now: Callable  # its current value
    holder: dict   # the part of the entry that keeps its "after"
    name: str
    path: Path
    before: object = MISSING


def _sha(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def _file(path: Path):
    return _sha(path.read_bytes()) if path.is_file() else None


def _field(path: Path, field: str):
    m = open_file(path)
    return tagio.values(m, field) if m.tags is not None else []


def _pictures(path: Path):
    return sorted(f"{p['type']}|{p['mime']}|{p['desc']}|{_sha(p['data'])}" for p in read_pictures(path))


def _gain(path: Path):
    from .replaygain import read_gain  # here: replaygain logs through the store, which reads this module
    return read_gain(path)


def _sidecar(holder: dict, folder: str, name: str) -> Target:
    path = config.MUSIC / folder / name
    return Target(("file", os.path.normpath(f"{folder}/{name}")), lambda: _file(path), holder, name, path)


def targets(e: dict):
    for fe in e.get("files") or []:
        path = config.MUSIC / fe["file"]
        for field, old in fe.get("before", {}).items():
            yield Target(("tag", fe["file"], field), lambda p=path, k=field: _field(p, k), fe, field, path,
                         old if isinstance(old, list) else MISSING)
        if fe.get("pics") or (e.get("cover") and fe.get("had_cover") is not None):
            yield Target(("pics", fe["file"]), lambda p=path: _pictures(p), fe, "pictures", path)
    for fe in e.get("replaygain") or []:
        path = config.MUSIC / fe["file"]
        yield Target(("gain", fe["file"]), lambda p=path: _gain(p), fe, "replaygain", path, fe["before"])
    sides = [(e["folder"], e["album"], [*e["folder"]["moved"], e["folder"]["written"], *e["folder"].get("also", [])])] if e.get("folder") else []
    sides += [(ly, ly["dir"], [*ly["moved"], ly.get("written")]) for ly in e.get("lyrics") or []]
    sides += [(e[k], e["album"], [*e[k]["moved"], e[k].get("written")]) for k in ("artist", "logo") if e.get(k)]
    if e.get("info") is not None:
        sides.append((e["info"], e["album"], ["artist.json"]))
    sides += [(n, os.path.dirname(n["path"]), [os.path.basename(n["path"])]) for n in e.get("nfo") or []]
    for holder, folder, names in sides:
        for name in dict.fromkeys(n for n in names if n):
            yield _sidecar(holder, folder, name)


def record(e: dict):
    """Note what the entry left behind, for anything not noted yet."""
    for t in targets(e):
        after = t.holder.setdefault("after", {})
        if t.name not in after:
            try:
                after[t.name] = t.now()
            except Exception:  # unreadable right now: undo will rely on the later entries alone
                pass


def _refuse(why: str):
    raise HTTPException(409, why)


def _describe(entries: list[dict]) -> str:
    shown = ", ".join(f"{x['ts']} · {x['album']} · {x.get('what') or x.get('kind', 'tags')}" for x in entries[:3])
    return shown + (f" (+{len(entries) - 3})" if len(entries) > 3 else "")


def _blocked(by: list[dict]):
    _refuse(f"Not undone, so that newer changes are kept. Undo these first: {_describe(by[::-1])}")


def _later(e: dict, entries: list[dict]) -> list[dict]:
    at = next(i for i, x in enumerate(entries) if x["id"] == e["id"])
    return [x for x in entries[at + 1:] if not x.get("undone")]


def check_group(group: list[dict], entries: list[dict]):
    """Raise 409 if something newer, outside the group, touched what the group did. Entries of the group may
    overlap: they are undone newest first."""
    ids = {e["id"] for e in group}
    by = {}
    for e in group:
        keys = {t.key for t in targets(e)}
        by.update({x["id"]: x for x in _later(e, entries) if x["id"] not in ids and keys & {t.key for t in targets(x)}})
    if by:
        _blocked([x for x in entries if x["id"] in by])


def check_undo(e: dict, entries: list[dict]):
    """Raise 409 before anything is written if undoing this entry would lose something."""
    later = _later(e, entries)
    if e.get("rename"):
        by = [x for x in later if (x.get("rename") and x["rename"]["from"] == e["rename"]["to"])
              or (x.get("trash") and x["album"] == e["rename"]["to"])]
        if by:
            _blocked(by)
        return
    if e.get("moves"):  # one song set aside: it goes back into the folder it came from
        by = [x for x in later if x.get("rename") and x["rename"]["from"] == e["album"]]
        if by:
            _blocked(by)
    mine = list(targets(e))
    keys = {t.key for t in mine}
    by = [x for x in later if keys & {t.key for t in targets(x)}]
    if by:
        _blocked(by)
    for t in mine:
        after = t.holder.get("after", {}).get(t.name, MISSING)
        if t.key[0] != "file" and not t.path.is_file():
            _refuse(f"Not undone: {t.key[1]} is no longer there")
        if t.key[0] != "file" and not os.access(t.path, os.W_OK):
            _refuse(f"Not undone: {t.key[1]} is not writable")
        if after is MISSING:  # entries from older versions: the later entries are all there is to go by
            continue
        now = t.now()
        if now != after and now != t.before:  # "before": an earlier undo got this far and then failed
            _refuse(f"Not undone: {t.key[1]} was changed since then, and that change would be lost")
    _check_backups(e)


def _check_backups(e: dict):
    """Everything undo puts back must still be in the backup folder."""
    base = config.COVERS_BAK / e["id"]
    for fe in e.get("files") or []:
        legacy = e.get("cover") and fe.get("had_cover") and not fe.get("pics")  # 0.1.0 saved one picture by name
        if (fe.get("pics") and not (base / fe["pics"]).is_file()) or \
                (legacy and not (base / (os.path.basename(fe["file"]) + ".img")).is_file()):
            _refuse("Not undone: the backup of the pictures is missing")
    for ly in e.get("lyrics") or []:
        for name in ly["moved"]:
            if not lyrics_backup(e["id"], ly, name):
                _refuse(f"Not undone: the backup of {name} is missing")
    for kind, holder in (("folder", e.get("folder")), ("artist", e.get("artist")), ("logo", e.get("logo"))):
        for name in (holder or {}).get("moved", []):
            if not (base / kind / name).is_file():
                _refuse(f"Not undone: the backup of {name} is missing")


def lyrics_backup(hid: str, ly: dict, name: str) -> Path | None:
    """The saved copy of a lyrics file. It is stored under the folder and name the song had at the time."""
    root = config.COVERS_BAK / hid / "lyrics"
    original = ly.get("bak_names", {}).get(name, name)
    for path in (root / (ly.get("bak") or _sha(ly["dir"].encode())[:10]) / original, root / original):
        if path.is_file():
            return path
    found = list(root.glob(f"*/{json.dumps(original)[1:-1]}")) if root.is_dir() else []
    return found[0] if len(found) == 1 else None
