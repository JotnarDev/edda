"""Save what only lives in DATA_DIR (undo history and the files it needs, settings, genres, Skald's playlists)
in one zip, and put it back.

Passwords, tokens and the login are left out. Restoring first saves what is there as before-restore-*.zip.
"""
import json
import os
import shutil
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from . import __version__, arrivals, config, settings, store
from .skald import facts as albumfacts

router = APIRouter()
FILES = ("history.jsonl", "settings.json", "playlists.json", "arrivals.json", "album-facts.json")
FOLDERS = ("genres", "covers-backup")
MANIFEST = "edda-backup.json"
MAX_RESTORE = 4_000_000_000  # bytes, of the zip as uploaded; four times that once unpacked


def _settings_without_secrets(path: Path) -> str:
    data = json.loads(path.read_text())
    return json.dumps({k: v for k, v in data.items() if k not in settings.SECRET}, indent=2)


def make_zip(target: Path):
    with store._lock, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:  # no write halfway while copying
        z.writestr(MANIFEST, json.dumps({"edda": __version__, "made": time.strftime("%Y-%m-%d %H:%M:%S")}))
        for name in FILES:
            path = config.DATA / name
            if not path.is_file():
                continue
            if name == "settings.json":
                z.writestr(name, _settings_without_secrets(path))
            else:
                z.write(path, name)
        for folder in FOLDERS:
            for path in sorted((config.DATA / folder).rglob("*")):
                if path.is_file() and not path.is_symlink():
                    z.write(path, path.relative_to(config.DATA).as_posix())


def _wanted(name: str) -> bool:
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or "\\" in name or not p.parts:
        return False
    return name in FILES or (len(p.parts) > 1 and p.parts[0] in FOLDERS)


def restore_zip(source: Path) -> int:
    try:
        z = zipfile.ZipFile(source)
    except zipfile.BadZipFile:
        raise HTTPException(400, "that file is not an Edda backup") from None
    with z:
        entries = [i for i in z.infolist() if not i.is_dir()]
        if MANIFEST not in z.namelist() or not all(_wanted(i.filename) for i in entries if i.filename != MANIFEST):
            raise HTTPException(400, "that file is not an Edda backup")
        size = sum(i.file_size for i in entries)
        if size > 4 * MAX_RESTORE or size > shutil.disk_usage(config.DATA).free:
            raise HTTPException(400, "not enough room in the data folder for that backup")
        safety = config.DATA / f"before-restore-{time.strftime('%Y%m%d-%H%M%S')}.zip"
        make_zip(safety)
        os.chmod(safety, 0o600)
        with store._lock:
            current = settings._read()
            for i in entries:
                if i.filename == MANIFEST:
                    continue
                target = config.DATA / i.filename
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_name(target.name + ".restoring")
                with z.open(i) as src, tmp.open("wb") as out:
                    shutil.copyfileobj(src, out)
                if i.filename == "settings.json":  # the saved passwords stay: the backup has none
                    merged = json.loads(tmp.read_text())
                    for k, v in current.items():
                        # a backup cannot send a saved password to another address
                        address = settings.GOES_TO.get(k)
                        if k in settings.SECRET and (not address or merged.get(address) == current.get(address)):
                            merged[k] = v
                    tmp.write_text(json.dumps(merged, indent=2))
                    os.chmod(tmp, 0o600)
                tmp.replace(target)
    try:
        albumfacts._facts.clear()
        albumfacts._facts.update(json.loads(config.ALBUM_FACTS_FILE.read_text()))
    except (OSError, ValueError):
        pass
    arrivals.note([])
    return len(entries) - 1


def _not_the_token(request: Request):
    if request.state.user == "token":
        raise HTTPException(403, "the API token cannot download a backup")


@router.get("/api/backup")
def download(request: Request):
    _not_the_token(request)
    fd, name = tempfile.mkstemp(suffix=".zip", dir=config.DATA)
    os.close(fd)
    try:
        make_zip(Path(name))
    except BaseException:
        os.unlink(name)
        raise
    return FileResponse(name, media_type="application/zip", filename=f"edda-backup-{time.strftime('%Y-%m-%d')}.zip",
                        background=BackgroundTask(os.unlink, name))


@router.post("/api/backup/restore")
async def restore(request: Request):
    """The zip is the request body."""
    if request.headers.get("content-type") != "application/zip":  # another website cannot send this type unasked
        raise HTTPException(415, "send the backup as application/zip")
    fd, name = tempfile.mkstemp(suffix=".zip", dir=config.DATA)
    try:
        with os.fdopen(fd, "wb") as out:
            async for chunk in request.stream():
                out.write(chunk)
        return {"files": await run_in_threadpool(restore_zip, Path(name))}
    finally:
        os.unlink(name)
