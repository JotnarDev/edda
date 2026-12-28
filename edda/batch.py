"""Batch edit: the same fixes on many albums, shown as a field-by-field diff before anything is written.

Operations, applied in this order to each album:
  from_name — tags read from the file and folder names with a template (only empty fields unless asked)
  unify   — album fields that differ between tracks (album, album artist, year…) take the most common value
  number  — tracks without a number are numbered after the others, in disc and file order ("3/12")
  set     — {field: value} on every track ("" removes the field)
  copy    — the value of one field into another (an empty one erases nothing)
  replace — find and replace in one field (whole value or part of it, plain text or a regular expression)
  case    — title, sentence, upper or lower case in one field
  feat    — guests written one way, in the track artist or the title; only with one album artist on every track
Each album is written as one history entry, so it can be undone like any save.
"""
import os
from collections import Counter
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .formats import open_file
from .fromname import compile_template, merge, read
from .library import ALBUM_FIELDS, FIELDS, track_order
from .navidrome import rescan_after_save
from .paths import audio_files, disc_number, rel, safe
from .tags import MULTI
from .textops import MODES, BadPattern, change_case, compile_pattern, feat, replace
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
    regex: bool = False


class Case(BaseModel):
    field: str
    mode: str


class Copy(BaseModel):
    source: str
    target: str
    only_empty: bool = False


class FromName(BaseModel):
    template: str
    only_empty: bool = True


class Ops(BaseModel):
    from_name: FromName | None = None
    unify: bool = False
    number: bool = False
    set: dict[str, str] = {}
    replace: list[Replace] = []
    copy_fields: list[Copy] = Field(default=[], alias="copy")
    case: list[Case] = []
    feat: str = ""            # "artist" or "title"


class BatchRequest(BaseModel):
    albums: list[str]
    ops: Ops


def check_ops(ops: Ops):
    named = [*ops.set, *(r.field for r in ops.replace), *(c.field for c in ops.case),
             *(k for c in ops.copy_fields for k in (c.source, c.target))]
    bad = [k for k in named if k not in FIELDS]
    if bad:
        raise HTTPException(400, f"unknown field: {', '.join(sorted(set(bad)))}")
    for r in ops.replace:
        if not r.find:
            raise HTTPException(400, "replace needs the text to find")
        if r.regex:
            try:
                compile_pattern(r.find)
            except BadPattern as e:
                raise HTTPException(400, str(e)) from None
    if any(c.mode not in MODES for c in ops.case) or ops.feat not in ("", "artist", "title"):
        raise HTTPException(400, "unknown kind of change")
    if ops.from_name:
        try:
            compile_template(ops.from_name.template)
        except BadPattern as e:
            raise HTTPException(400, str(e)) from None
    if not (ops.from_name or ops.unify or ops.number or ops.set or ops.replace or ops.copy_fields or ops.case or ops.feat):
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


def _put(tags: dict, field: str, value: str):
    if value.strip():
        tags[field] = value.strip()
    else:
        tags.pop(field, None)


def plan_album(path: str, ops: Ops) -> dict:
    folder = safe(path)
    if not folder.is_dir():
        raise HTTPException(404, f"folder not found: {path}")
    tracks = [{"file": rel(f), "name": f.relative_to(folder).as_posix(), "tags": _read(f)} for f in audio_files(folder)]
    tracks.sort(key=track_order)
    new = [dict(t["tags"]) for t in tracks]
    notes = []

    if ops.from_name:
        pattern, unread = compile_template(ops.from_name.template), 0
        for t, tags in zip(tracks, new, strict=True):
            found = read(pattern, os.path.splitext(t["file"])[0])
            unread += found is None
            for k, v in (found or {}).items():
                if not tags.get(k):
                    tags[k] = v
                elif not ops.from_name.only_empty:
                    tags[k] = merge(tags[k], v, k)
        if unread:
            notes.append(f"{unread} file name(s) do not match the template")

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

    for c in ops.copy_fields:
        for t in new:
            if t.get(c.source) and not (c.only_empty and t.get(c.target)):
                t[c.target] = t[c.source]

    for r in ops.replace:
        for t in new:
            if t.get(r.field):
                _put(t, r.field, replace(t[r.field], r.field, r.find, r.to, r.whole, r.ignore_case, r.regex))

    for c in ops.case:
        for t in new:
            if t.get(c.field):
                _put(t, c.field, change_case(t[c.field], c.field, c.mode))

    if ops.feat:
        owners = {t.get("albumartist", "") for t in new}
        if len(owners) != 1 or "" in owners:  # without it, "A feat. B" would split the album in players
            notes.append('"feat." not changed: give every track the same album artist first')
        else:
            for t in new:
                artist, title = feat(t.get("artist", ""), t.get("title", ""), ops.feat)
                _put(t, "artist", artist)
                _put(t, "title", title)

    files = []
    for t, after in zip(tracks, new, strict=True):
        diff = {k: [t["tags"].get(k, ""), after.get(k, "")] for k in FIELDS
                if t["tags"].get(k, "") != after.get(k, "")}
        if diff:
            files.append({"file": t["file"], "name": t["name"], "changes": diff})
    locked = [t["name"] for t in tracks if not os.access(folder / t["name"], os.W_OK)]
    if locked:
        notes.append(f"{len(locked)} file(s) look read-only")
    return {"album": path, "files": files, "tracks": len(tracks),
            "album_fields": sorted({k for f in files for k in f["changes"] if k in ALBUM_FIELDS}),
            "warning": " · ".join(notes) or None}


@router.post("/api/batch/preview")
def batch_preview(req: BatchRequest):
    check_ops(req.ops)
    plans = []
    for a in req.albums[:200]:
        try:
            plans.append(plan_album(a, req.ops))
        except BadPattern as e:
            raise HTTPException(400, str(e)) from None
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
        except BadPattern as e:  # the albums already written stay reported
            errors.append(str(e))
            break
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
