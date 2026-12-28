"""ReplayGain: rsgain measures, Edda writes the tags itself (so the old values are kept and it can be undone)."""
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path

import mutagen
from fastapi import APIRouter, HTTPException
from mutagen.id3 import ID3, TXXX, ID3NoHeaderError
from mutagen.mp4 import MP4, MP4FreeForm
from pydantic import BaseModel

from .library import refresh_album_in_index
from .navidrome import rescan_after_save
from .paths import audio_files, rel, safe
from .store import _lock, log_entry
from .tags import save_id3

router = APIRouter()
KEYS = ("replaygain_track_gain", "replaygain_track_peak", "replaygain_album_gain", "replaygain_album_peak")
MP4_KEY = "----:com.apple.iTunes:"
_job = {"running": False, "done": 0, "total": 0, "current": "", "log": [], "stop": False}


def available() -> bool:
    return shutil.which("rsgain") is not None


def _id3(f: Path) -> ID3:
    try:
        return ID3(f)
    except ID3NoHeaderError:
        return ID3()


def read_gain(f: Path) -> dict:
    """The four ReplayGain values of one file, None where there is none."""
    ext = f.suffix.lower()
    if ext == ".mp3":
        found = {t.desc.lower(): str(t.text[0]) for t in _id3(f).getall("TXXX") if t.text}
    elif ext == ".m4a":
        tags = MP4(f).tags or {}
        found = {k[len(MP4_KEY):].lower(): bytes(v[0]).decode(errors="replace")
                 for k, v in tags.items() if k.startswith(MP4_KEY) and v}
    else:
        tags = mutagen.File(f).tags
        found = {k: tags[k][0] for k in KEYS if tags is not None and k in tags}
    return {k: found.get(k) for k in KEYS}


def write_gain(f: Path, values: dict):
    """Set the four values; None removes one. Nothing else in the file changes."""
    ext = f.suffix.lower()
    if ext == ".mp3":
        id3 = _id3(f)
        for t in list(id3.getall("TXXX")):
            if t.desc.lower() in values:
                del id3[t.HashKey]
        for k, v in values.items():
            if v is not None:
                id3.add(TXXX(encoding=3, desc=k, text=[v]))
        save_id3(id3, f)
        return
    m = MP4(f) if ext == ".m4a" else mutagen.File(f)
    if m.tags is None:
        m.add_tags()
    for k, v in values.items():
        key = MP4_KEY + k if ext == ".m4a" else k
        if v is not None:
            m.tags[key] = [MP4FreeForm(v.encode())] if ext == ".m4a" else [v]
        elif key in m.tags:
            del m.tags[key]
    m.save()


def measure(files: list[Path]) -> list[dict]:
    """The values to write for each file of one album, in the same order."""
    r = subprocess.run(["rsgain", "custom", "-a", "-O", *map(str, files)], capture_output=True, text=True,
                       errors="replace", timeout=1800)
    rows = [line.split("\t") for line in r.stdout.splitlines()[1:] if line.strip()]
    if r.returncode or len(rows) != len(files) + 1:
        raise ValueError((r.stderr or "rsgain could not read the files").strip().splitlines()[-1])

    def pair(row):  # file name, loudness, gain, peak...
        return f"{float(row[2]):.2f} dB", f"{float(row[3]):.6f}"

    album = pair(rows[-1])
    return [dict(zip(KEYS, (*pair(row), *album), strict=True)) for row in rows[:-1]]


def gain_album(path: str, redo: bool = False) -> str:
    """Measure and tag one album (folder) as one history entry. Returns what happened."""
    files = audio_files(safe(path))
    if not files:
        return "no audio files"
    if not redo and all(all(read_gain(f).values()) for f in files):
        return "already has ReplayGain"
    values = measure(files)
    entry = {"id": uuid.uuid4().hex[:12], "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": path,
             "kind": "replaygain", "files": [], "replaygain": []}
    errors = 0
    with _lock:
        for f, new in zip(files, values, strict=True):
            try:
                before = read_gain(f)
                write_gain(f, new)
                entry["replaygain"].append({"file": rel(f), "before": before})
            except Exception:
                errors += 1
        if entry["replaygain"]:
            log_entry(entry)
    refresh_album_in_index(path)
    n = len(entry["replaygain"])
    return f"ReplayGain written to {n} file(s)" + (f", {errors} could not be written" if errors else "")


def run(albums: list[str], redo: bool):
    _job.update(running=True, done=0, total=len(albums), log=[], stop=False)
    try:
        for path in albums:
            if _job["stop"]:
                _job["log"].append("Stopped.")
                break
            _job["current"] = path
            try:
                _job["log"].append(f"{path}: {gain_album(path, redo)}")
            except Exception as e:  # one bad album must not stop the rest
                _job["log"].append(f"{path}: error {getattr(e, 'detail', None) or e}")
            _job["done"] += 1
    finally:
        _job.update(running=False, current="")
        rescan_after_save()


class GainRequest(BaseModel):
    albums: list[str]
    redo: bool = False


@router.post("/api/replaygain")
def start(req: GainRequest):
    if not available():
        raise HTTPException(400, "rsgain is not installed")
    if _job["running"]:
        raise HTTPException(409, "already running")
    albums = [rel(safe(a)) for a in req.albums]
    _job.update(running=True, done=0, total=len(albums), log=[])  # before the thread: the first poll sees it
    threading.Thread(target=run, args=(albums, req.redo), daemon=True).start()
    return {"ok": True}


@router.get("/api/replaygain")
def status():
    return {**_job, "log": _job["log"][-200:]}


@router.post("/api/replaygain/stop")
def stop():
    _job["stop"] = True
    return {"ok": True}
