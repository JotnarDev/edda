"""Saving tag and cover changes to the music files."""
import base64
import shutil
import time
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import tags as tagio
from .config import COVERS_BAK
from .covers import fetch_image, folder_images, has_cover, normalize_image, write_cover
from .formats import open_file
from .library import FIELDS, refresh_album_in_index
from .navidrome import rescan_after_save
from .paths import audio_files, disc_dirs, rel, safe
from .store import _lock, log_entry

router = APIRouter()


class TrackChange(BaseModel):
    file: str
    tags: dict  # field -> new value ("" removes the tag)


class SaveRequest(BaseModel):
    album: str
    changes: list[TrackChange]
    cover_url: str | None = None   # image URL (Cover Art Archive or any https link) to use as the cover
    cover_data: str | None = None  # or an uploaded image, base64
    what: str = ""                 # optional label for the history ("Batch edit: …")



@router.post("/api/save")
def save(req: SaveRequest):
    res = write_album(req)
    if res["written"]:
        rescan_after_save()
    return res


def write_album(req: SaveRequest) -> dict:
    """Write one album's changes and log them for undo (no Navidrome rescan: callers ask once at the end)."""
    safe(req.album)
    folder = safe(req.album)
    img = mime = None
    if req.cover_data:
        raw = base64.b64decode(req.cover_data.split(",")[-1])
        if len(raw) > 25_000_000:
            raise HTTPException(400, "image larger than 25 MB")
        img, mime = normalize_image(raw)
    elif req.cover_url:
        img, mime = normalize_image(fetch_image(req.cover_url))
    entry = {"id": uuid.uuid4().hex[:12], "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": req.album,
             "cover": bool(img), "files": []}
    if req.what:
        entry["what"] = req.what
    if img:  # cover changes go to every track of the album, even ones without tag changes
        listed = {c.file for c in req.changes}
        req.changes += [TrackChange(file=rel(f), tags={}) for f in audio_files(folder) if rel(f) not in listed]
    written, errors = 0, []
    with _lock:
        for ch in req.changes:
            f = safe(ch.file)
            try:
                m = open_file(f)
                if m is None:
                    raise ValueError("unsupported file")
                if m.tags is None:
                    m.add_tags()
                before = {}
                for k, v in ch.tags.items():
                    if k not in FIELDS:
                        continue
                    old = tagio.values(m, k)
                    if (v or "").strip() == tagio.join(old):
                        continue  # untouched: rewriting it could split or join what is there
                    before[k] = old
                    tagio.put(m, k, tagio.split(k, v))
                if before:
                    tagio.save(m, f)
                # Logged as soon as the tags are on disk: if the cover fails, they can still be undone.
                done = {"file": ch.file, "before": before, "had_cover": None}
                entry["files"].append(done)
                if img:
                    had = has_cover(f)
                    done["pics"] = write_cover(f, img, mime, COVERS_BAK / entry["id"])
                    done["had_cover"] = had
                written += 1
            except Exception as e:
                errors.append(f"{ch.file}: {e}")
        if img:  # replace cover.*/folder.*/front.* too, or Navidrome keeps showing the old one
            moved, added = [], []
            for d in [folder, *disc_dirs(folder)]:
                old = folder_images(d)
                if not old:
                    continue
                for o in old:
                    name = o.relative_to(folder).as_posix()
                    bak = COVERS_BAK / entry["id"] / "folder" / name
                    bak.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(o, bak)
                    moved.append(name)
                new = d / ("cover.png" if mime == "image/png" else "cover.jpg")
                new.write_bytes(img)
                added.append(new.relative_to(folder).as_posix())
            if added:
                entry["folder"] = {"moved": moved, "written": added[0]}
                if added[1:]:
                    entry["folder"]["also"] = added[1:]
        log_entry(entry)
    refresh_album_in_index(req.album)
    return {"written": written, "errors": errors, "history_id": entry["id"]}
