"""Batch edit: the same fixes on many albums, shown as a field-by-field diff before anything is written.

Operations, applied in this order to each album:
  unify   — album fields that differ between tracks (album, album artist, year…) take the most common value
  number  — tracks without a number are numbered after the others, in disc and file order ("3/12")
  set     — {field: value} on every track ("" removes the field)
  replace — find and replace text in one field (whole value or part of it, case-insensitive on request)
Each album is written as one history entry, so it can be undone like any save.
"""
import os
import re
from collections import Counter
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .formats import open_file
from .library import ALBUM_FIELDS, FIELDS, track_order
from .navidrome import rescan_after_save
from .paths import audio_files, disc_number, rel, safe
from .tags import MULTI
from .writing import SaveRequest, TrackChange, write_album

router = APIRouter()

UNIFY = ["album", "albumartist", "date", "genre", "compilation", "albumartistsort", "musicbrainz_albumid",
         "musicbrainz_albumartistid", "musicbrainz_releasegroupid"]

class Replace(BaseModel):
    field: str
    find: str
    to: str = ""
    whole: bool = False       # only when the whole value matches (e.g. a genre spelling)
    ignore_case: bool = True


class Ops(BaseModel):
    unify: bool = False
    number: bool = False
    set: dict[str, str] = {}
    replace: list[Replace] = []


class BatchRequest(BaseModel):
    albums: list[str]
    ops: Ops


def check_ops(ops: Ops):
    bad = [k for k in list(ops.set) + [r.field for r in ops.replace] if k not in FIELDS]
    if bad:
        raise HTTPException(400, f"unknown field: {', '.join(sorted(set(bad)))}")
    for r in ops.replace:
        if not r.find:
            raise HTTPException(400, "replace needs the text to find")
    if not (ops.unify or ops.number or ops.set or ops.replace):
        raise HTTPException(400, "choose at least one change")


def _read(f) -> dict:
    try:
        m = open_file(f)
    except Exception:
        return {}
    if m is None or m.tags is None:
        return {}
    out = {}
    for k in FIELDS:
        try:
            v = m.tags.get(k)
        except Exception:
            v = None
        if v:
            out[k] = "; ".join(str(x) for x in v)
    return out


def _year(v: str) -> str:
    return v[:4]


def _replace(value: str, r: Replace) -> str:
    flags = re.I if r.ignore_case else 0
    if r.whole:
        parts = [p.strip() for p in value.split(";")] if r.field in MULTI else [value]
        parts = [r.to if re.fullmatch(re.escape(r.find), p.strip(), flags) else p for p in parts]
        seen, out = set(), []
        for p in parts:  # merging two spellings must not leave "Rock; Rock"
            if p and p.lower() not in seen:
                seen.add(p.lower())
                out.append(p)
        return "; ".join(out)
    return re.sub(re.escape(r.find), lambda _: r.to, value, flags=flags)


def plan_album(path: str, ops: Ops) -> dict:
    folder = safe(path)
    if not folder.is_dir():
        raise HTTPException(404, f"folder not found: {path}")
    tracks = [{"file": rel(f), "name": f.relative_to(folder).as_posix(), "tags": _read(f)} for f in audio_files(folder)]
    tracks.sort(key=track_order)
    new = [dict(t["tags"]) for t in tracks]

    if ops.unify and len(tracks) > 1:
        for k in UNIFY:
            vals = [t.get(k, "") for t in new]
            key = _year if k == "date" else (lambda v: v)
            if len({key(v) for v in vals}) <= 1:
                continue
            # most common non-empty value; on a tie the first track's (the editor shows that one)
            counts = Counter(v for v in vals if v)
            if not counts:
                continue
            best = max(counts.items(), key=lambda kv: (kv[1], -vals.index(kv[0])))[0]
            for t in new:
                t[k] = best

    if ops.number:
        def num(v):
            try:
                return int(str(v or "").split("/")[0])
            except ValueError:
                return None
        by_disc: dict[str, list[int]] = {}
        for i, t in enumerate(new):
            folder_disc = disc_number(Path(tracks[i]["file"]).parent.name) or 1
            by_disc.setdefault((t.get("discnumber") or str(folder_disc)).split("/")[0], []).append(i)
        for idx in by_disc.values():
            used = {num(new[i].get("tracknumber")) for i in idx} - {None}
            total = len(idx)
            n = 1
            for i in idx:
                if num(new[i].get("tracknumber")) is None:
                    while n in used:
                        n += 1
                    new[i]["tracknumber"] = f"{n}/{total}"
                    used.add(n)

    for k, v in ops.set.items():
        v = (v or "").strip()
        for t in new:
            if v:
                t[k] = "; ".join(x.strip() for x in v.split(";") if x.strip()) if k in MULTI else v
            else:
                t.pop(k, None)

    for r in ops.replace:
        for t in new:
            if t.get(r.field):
                v = _replace(t[r.field], r).strip()
                if v:
                    t[r.field] = v
                else:
                    t.pop(r.field)

    files = []
    for t, after in zip(tracks, new, strict=True):
        diff = {k: [t["tags"].get(k, ""), after.get(k, "")] for k in FIELDS
                if t["tags"].get(k, "") != after.get(k, "")}
        if diff:
            files.append({"file": t["file"], "name": t["name"], "changes": diff})
    locked = [t["name"] for t in tracks if not os.access(folder / t["name"], os.W_OK)]
    return {"album": path, "files": files, "tracks": len(tracks),
            "album_fields": sorted({k for f in files for k in f["changes"] if k in ALBUM_FIELDS}),
            "warning": f"{len(locked)} file(s) look read-only" if locked else None}


@router.post("/api/batch/preview")
def batch_preview(req: BatchRequest):
    check_ops(req.ops)
    plans = []
    for a in req.albums[:200]:
        try:
            plans.append(plan_album(a, req.ops))
        except HTTPException as e:
            plans.append({"album": a, "files": [], "tracks": 0, "album_fields": [], "error": e.detail})
    return {"plans": plans}


@router.post("/api/batch/apply")
def batch_apply(req: BatchRequest):
    """Plans again on the server and writes each album as one undoable save."""
    check_ops(req.ops)
    done, errors = [], []
    for a in req.albums[:200]:
        try:
            p = plan_album(a, req.ops)
        except HTTPException as e:
            errors.append(f"{a}: {e.detail}")
            continue
        if not p["files"]:
            continue
        changes = [TrackChange(file=f["file"], tags={k: v[1] for k, v in f["changes"].items()}) for f in p["files"]]
        res = write_album(SaveRequest(album=a, changes=changes, what="Batch edit"))
        errors += res["errors"]
        if res["written"]:
            done.append({"album": a, "files": res["written"], "history_id": res["history_id"]})
    if done:
        rescan_after_save()
    return {"done": done, "errors": errors}
