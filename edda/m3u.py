"""Keep .m3u / .m3u8 files pointing at the songs when Edda moves them, and put them back on undo.

`moves` maps old to new paths inside the library, for files and folders. Before anything is moved, take playlists();
afterwards follow() rewrites the lines that no longer lead to the same song and keeps a copy of each file it
changes; restore() writes that copy back, or, if the playlist was edited since, only moves its lines back.
"""
import hashlib
import os
import re
import shutil
import uuid
from pathlib import Path

from .config import COVERS_BAK, MUSIC

EXT = (".m3u", ".m3u8")
_BOM = b"\xef\xbb\xbf"


def playlists() -> list[str]:
    """Every playlist file in the library, outside hidden folders."""
    found = []
    for folder, dirs, files in os.walk(MUSIC):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            if name.lower().endswith(EXT) and not name.startswith(".") and not os.path.islink(os.path.join(folder, name)):
                found.append(os.path.relpath(os.path.join(folder, name), MUSIC))
    return sorted(found)


def _mover(moves: dict):
    folders = sorted(moves, key=len, reverse=True)

    def move(path: str) -> str:
        if path in moves:
            return moves[path]
        a = next((a for a in folders if path.startswith(a + "/")), None)
        return moves[a] + path[len(a):] if a else path

    return move


def _decode(raw: bytes) -> tuple[str, str, bytes]:
    bom = _BOM if raw.startswith(_BOM) else b""
    for encoding in ("utf-8", "cp1252", "latin-1"):
        try:
            return raw[len(bom):].decode(encoding), encoding, bom
        except UnicodeDecodeError:
            pass
    raise ValueError("unreadable")  # latin-1 reads anything: never reached


def _rewrite(raw: bytes, was: str, now: str, move) -> bytes:
    """The file's bytes with its lines following the moves; `was` and `now` are the playlist's own old and new paths."""
    text, encoding, bom = _decode(raw)
    root, changed = f"{MUSIC}/", False
    lines = re.split(r"(\r\n|\n|\r)", text)  # the line endings stay as they are
    for i in range(0, len(lines), 2):
        line = lines[i]
        entry = line.strip()
        if not entry or entry.startswith("#") or "://" in entry or re.match(r"^[A-Za-z]:", entry):
            continue
        sep = "\\" if "\\" in entry and "/" not in entry else "/"
        path = entry.replace("\\", "/")
        absolute = path.startswith("/")
        if absolute:
            if not path.startswith(root):
                continue
            song = os.path.normpath(path[len(root):])
        else:
            song = os.path.normpath(os.path.join(os.path.dirname(was), path))
            if song.startswith(".."):
                continue
        target = move(song)
        leads_to = song if absolute else os.path.normpath(os.path.join(os.path.dirname(now), path))
        if leads_to == target:
            continue
        new = root + target if absolute else os.path.relpath(target, os.path.dirname(now) or ".")
        lines[i] = line.replace(entry, new.replace("/", sep))
        changed = True
    if not changed:
        return raw
    text = "".join(lines)
    try:
        return bom + text.encode(encoding)
    except UnicodeEncodeError:  # a new name the old encoding cannot write
        return text.encode("utf-8")


def _replace(path: Path, data: bytes):
    """All or nothing: a disk that fills up must not leave half a playlist."""
    tmp = path.with_name(f".edda-{uuid.uuid4().hex[:8]}")
    try:
        tmp.write_bytes(data)
        shutil.copymode(path, tmp)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def follow(lists: list[str], moves: dict, hid: str, failed: list[str]) -> list[dict]:
    """After a move: rewrite the playlists, returning what restore() needs. Problems are added to `failed`."""
    move, records = _mover(moves), []
    for was in lists:
        now = move(was)
        f = MUSIC / now
        try:
            raw = f.read_bytes()
            data = _rewrite(raw, was, now, move)
            if data == raw:
                continue
            backup = COVERS_BAK / hid / "playlists" / str(len(records))
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_bytes(raw)
            _replace(f, data)
            records.append({"from": was, "to": now, "bak": backup.name, "after": _sha(data)})
        except OSError as e:
            failed.append(f"{now}: playlist not updated ({e.strerror or e})")
    return records


def restore(lists: list[str], records: list[dict], moves: dict, hid: str, failed: list[str]):
    """After moving back (`moves` is the way back; `lists` were taken before it)."""
    move = _mover(moves)
    ours = {r["to"]: r for r in records}
    for was in sorted({*lists, *ours}):
        now = move(was)
        f = MUSIC / now
        try:
            if not f.is_file():
                continue
            raw = f.read_bytes()
            record = ours.get(was)
            backup = COVERS_BAK / hid / "playlists" / record["bak"] if record else None
            if record and _sha(raw) == record["after"] and backup.is_file():
                data = backup.read_bytes()
            else:
                data = _rewrite(raw, was, now, move)
            if data != raw:
                _replace(f, data)
        except OSError as e:
            failed.append(f"{now}: playlist not updated ({e.strerror or e})")
