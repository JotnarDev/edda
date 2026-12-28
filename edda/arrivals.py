"""New arrivals: albums that showed up in the library lately, and one button that finishes them.

Edda notes when it first sees each album folder (DATA_DIR/arrivals.json). "Process" runs, per album, what a person
would do by hand, and stops short of guessing:
  1. tidy      — album tags the same on every track, numbers for tracks without one (batch edit)
  2. match     — MusicBrainz, only when one release clearly is this album (same track count, title and artist,
                 track titles alike); then IDs, dates, label… are added and empty fields filled. Names stay as they are.
  3. cover     — the release's front from the Cover Art Archive, when the album has no cover; the same picture from
                 iTunes or Deezer instead when it surely is the same (digital.py)
  4. lyrics    — LRCLIB for songs without synced lyrics
  5. organize  — optional: folders and file names from the Organize template
Every write is a normal history entry, so each step can be undone. Unclear albums are left for the review queue.
"""
import json
import threading
import time
from difflib import SequenceMatcher

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import config
from .covers import folder_images
from .digital import sure_digital_cover
from .library import _index, track_order
from .musicbrainz import mb_release, mb_search, norm_title
from .navidrome import rescan_after_save
from .notify import send_later
from .paths import audio_files, disc_number, rel, safe

router = APIRouter()
_lock = threading.Lock()
_job = {"running": False, "done": 0, "total": 0, "current": "", "log": [], "stop": False, "results": {}}


def _file():
    return config.DATA / "arrivals.json"


def _read() -> dict:
    try:
        return json.loads(_file().read_text())
    except (OSError, ValueError):
        return {}


def _write(data: dict):
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    tmp.replace(f)


def _oldest(a: dict, now: int) -> int:
    """First run: guess when an album that is already there arrived. Writing lyrics touches the folder and saving
    tags touches the files, so the older of the two is the better guess."""
    times = [a.get("dm") or now]
    try:
        times.append(int((config.MUSIC / a["first"]).stat().st_mtime))
    except (OSError, KeyError):
        pass
    return int(min(times))


def note(albums: list[dict]):
    """Called after each index build: remember when each album folder was first seen."""
    with _lock:
        first = not _file().exists()
        data = _read()
        now = int(time.time())
        changed = first
        new = []
        for a in albums:
            if a["path"] not in data:
                discs = [v for k, v in data.items()  # listed disc by disc until now: the same album, not a new one
                         if k.startswith(a["path"] + "/") and disc_number(k[len(a["path"]) + 1:]) is not None]
                if discs:
                    data[a["path"]] = dict(min(discs, key=lambda v: v["seen"]))
                    changed = True
                    continue
                data[a["path"]] = {"seen": _oldest(a, now) if first else now}
                changed = True
                if not first:
                    new.append(a["path"])
        if changed:
            _write(data)
    if new:
        send_later("arrived", names=", ".join(new[:5]) + (f" (+{len(new) - 5})" if len(new) > 5 else ""))


def move(old: str, new: str):
    """Organize moved an album: it keeps its arrival date."""
    with _lock:
        data = _read()
        if old in data and old != new:
            data[new] = data.pop(old)
            _write(data)


# ------------------------------------------------------------------ the steps

def _sim(a: str, b: str) -> float:
    x, y = norm_title(a), norm_title(b)
    return SequenceMatcher(None, x, y).ratio() if x and y else 0.0


def _tracks(path: str) -> list[dict]:
    from .library import read_tags
    return sorted((read_tags(f) for f in audio_files(safe(path))), key=track_order)


def match_release(path: str, tracks: list[dict]) -> tuple[dict | None, str]:
    """The MusicBrainz release that is surely this album, or None and why not."""
    t0 = tracks[0]["tags"]
    artist = (t0.get("albumartist") or t0.get("artist") or "").split(";")[0].strip()
    album, year = t0.get("album", ""), t0.get("date", "")[:4]
    if not (artist and album):
        return None, "no album or artist tag to search with"
    cands = [c for c in mb_search(artist, album, len(tracks), year, editions=False) if c["same_count"]]
    sure = [c for c in cands if c["score"] >= 90 and _sim(c["title"], album) >= 0.85 and _sim(c["artist"], artist) >= 0.8]
    if not sure:
        return None, "no release with the same title, artist and number of tracks"
    # many pressings fit: prefer the files' own date, then CD or digital over vinyl and cassette
    day = t0.get("date", "")
    sure.sort(key=lambda c: (not (day and c["date"] == day), not any(f in c["format"] for f in ("CD", "Digital"))))
    # several pressings of the same album are fine: take the best ranked one whose track titles match
    for c in sure[:3]:
        rel_ = mb_release(c["id"])
        mb_tracks = rel_["tracks"]
        if len(mb_tracks) != len(tracks):
            continue
        alike = sum(_sim(a["tags"].get("title", ""), b["tags"]["title"]) >= 0.8 for a, b in zip(tracks, mb_tracks, strict=True))
        if alike >= max(1, round(0.8 * len(tracks))):
            return rel_, ""
    return None, "the track titles do not match the release closely enough"


# fields MusicBrainz knows better than a download store; names (album, artist, title) are left alone
MB_ALBUM = ["originaldate", "musicbrainz_albumtype", "organization", "catalognumber", "releasecountry", "media",
            "musicbrainz_albumid", "musicbrainz_releasegroupid", "musicbrainz_albumartistid", "albumartistsort"]
MB_TRACK = ["tracknumber", "discnumber", "artistsort", "musicbrainz_trackid", "musicbrainz_releasetrackid", "musicbrainz_artistid"]
FILL_ONLY = ["date", "genre", "compilation", "discsubtitle"]  # the files' date is the pressing you have


def match_changes(tracks: list[dict], release: dict) -> list:
    from .writing import TrackChange
    album = release["album"]
    out = []
    for t, m in zip(tracks, release["tracks"], strict=True):
        cur, want = t["tags"], {}
        for k in MB_ALBUM:
            if album.get(k):
                want[k] = album[k]
        for k in MB_TRACK:
            if m["tags"].get(k):
                want[k] = m["tags"][k]
        for k in FILL_ONLY:
            v = album.get(k) or m["tags"].get(k)
            if v and not cur.get(k):
                want[k] = v
        diff = {k: v for k, v in want.items() if (cur.get(k) or "") != v}
        if diff:
            out.append(TrackChange(file=t["file"], tags=diff))
    return out


def process_album(path: str, organize: bool) -> list[str]:
    from .batch import Ops
    from .batch import plan_album as batch_plan
    from .lyrics import FetchLyricsRequest, fetch_album_lyrics
    from .organize import _reindex, apply_plan, template
    from .organize import plan_album as organize_plan
    from .store import _lock as write_lock
    from .writing import SaveRequest, TrackChange, write_album

    did = []
    p = batch_plan(path, Ops(unify=True, number=True))
    if p["files"]:
        changes = [TrackChange(file=f["file"], tags={k: v[1] for k, v in f["changes"].items()}) for f in p["files"]]
        write_album(SaveRequest(album=path, changes=changes, what="New arrival: tidy"))
        did.append("tidied")

    tracks = _tracks(path)
    if not tracks:
        return did + ["no audio files"]
    folder = safe(path)
    covered = any(t.get("cover") for t in tracks) or bool(folder_images(folder))
    if tracks[0]["tags"].get("musicbrainz_albumid"):
        did.append("already matched")
    else:
        release, why = match_release(path, tracks)
        if release:
            changes = match_changes(tracks, release)
            cover_url = release["cover"]["full"] if release.get("cover") and not covered else None
            if cover_url:  # the store's picture of the same artwork beats a scan of the sleeve
                cover_url = sure_digital_cover(release["album"]["albumartist"], release["album"]["album"], len(tracks),
                                               cover_url) or cover_url
            if changes or cover_url:
                if not changes:  # a cover alone still needs one change entry per track
                    changes = [TrackChange(file=t["file"], tags={}) for t in tracks]
                res = write_album(SaveRequest(album=path, changes=changes, cover_url=cover_url, what="New arrival: MusicBrainz"))
                did.append("matched on MusicBrainz" + (" + cover" if cover_url else ""))
                if res["errors"]:
                    did.append(f"{len(res['errors'])} file(s) could not be written")
                covered = covered or bool(cover_url)
        else:
            did.append(f"not matched ({why})")
    if not covered:
        did.append("still no cover")

    st = fetch_album_lyrics(FetchLyricsRequest(album=path))
    got = st["synced"] + st["instrumental"] + st["plain"]
    if got:
        did.append(f"lyrics for {got} song(s)")
    if st["none"]:
        did.append(f"no lyrics for {st['none']} song(s)")
    if not got and not st["none"]:
        did.append("lyrics already there")

    if organize:
        with write_lock:
            op = organize_plan(path, template())
            if op["conflict"]:
                did.append(f"not moved ({op['conflict']})")
            elif op["changed"]:
                failed = []
                apply_plan(op, failed)  # keeps the arrival date under the new path
                did += [f"moved to {op['to']}", *failed]
                path = op["to"]
    _reindex(path, path)  # lyrics and covers changed too: the whole entry, not only the tags
    return did


def run(albums: list[str], organize: bool):
    _job.update(running=True, done=0, total=len(albums), log=[], stop=False, results={})
    try:
        for path in albums:
            if _job["stop"]:
                _job["log"].append("Stopped.")
                break
            _job["current"] = path
            try:
                did = process_album(path, organize)
            except HTTPException as e:
                did = [f"error: {e.detail}"]
            except Exception as e:  # one bad album must not stop the rest
                did = [f"error: {e}"]
            _job["results"][path] = did
            _job["log"].append(f"{path}: {', '.join(did)}")
            with _lock:
                data = _read()
                data.setdefault(path, {"seen": int(time.time())})["processed"] = int(time.time())
                _write(data)
            _job["done"] += 1
    finally:
        _job.update(running=False, current="")
        rescan_after_save()


# ------------------------------------------------------------------ API

@router.get("/api/arrivals")
def arrivals(days: int = 30):
    data = _read()
    since = time.time() - days * 86400
    out = []
    for a in _index["albums"]:
        d = data.get(a["path"])
        if not d or d["seen"] < since:
            continue
        out.append({**a, "seen": d["seen"], "processed": d.get("processed"), "done": d.get("done", False),
                    "matched": bool(a.get("mbid")), "cover": "no cover" not in a["problems"]})
    out.sort(key=lambda x: -x["seen"])
    return {"albums": out, "job": status()}


class ProcessRequest(BaseModel):
    albums: list[str]
    organize: bool = False


@router.post("/api/arrivals/process")
def arrivals_process(req: ProcessRequest):
    if _job["running"]:
        raise HTTPException(409, "already running")
    albums = [rel(safe(a)) for a in req.albums]
    threading.Thread(target=run, args=(albums, req.organize), daemon=True).start()
    return {"ok": True}


@router.get("/api/arrivals/job")
def status():
    return {**_job, "log": _job["log"][-200:]}


@router.post("/api/arrivals/stop")
def arrivals_stop():
    _job["stop"] = True
    return {"ok": True}


class DoneRequest(BaseModel):
    albums: list[str]
    done: bool = True


@router.post("/api/arrivals/done")
def arrivals_done(req: DoneRequest):
    """Checked by hand: the album leaves the "to finish" list (it stays in the recent list)."""
    with _lock:
        data = _read()
        for a in req.albums:
            data.setdefault(a, {"seen": int(time.time())})["done"] = req.done
        _write(data)
    return {"ok": True}

