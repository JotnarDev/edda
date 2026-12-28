"""The library index (album = folder with audio files) and reading tags."""
import json
import os
import threading
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException

from .config import AUDIO, DATA, MUSIC, TRASH
from .covers import album_images, cover_quality, cover_version, has_cover
from .formats import open_file
from .lyrics import lyrics_state, translation_lang
from .paths import album_dir, audio_files, disc_dirs, disc_number, rel, safe

router = APIRouter()


# Fields shown and editable in the UI (mutagen "easy" keys). Album-level ones are shared by all tracks.
ALBUM_FIELDS = [
    "album", "albumartist", "date", "originaldate", "genre", "compilation", "musicbrainz_albumtype",
    "organization", "catalognumber", "releasecountry", "media", "albumartistsort", "albumsort",
    "musicbrainz_albumid", "musicbrainz_releasegroupid", "musicbrainz_albumartistid",
]
TRACK_FIELDS = [
    "tracknumber", "discnumber", "title", "artist", "artistsort", "titlesort", "discsubtitle",
    "musicbrainz_trackid", "musicbrainz_releasetrackid", "musicbrainz_artistid",
    "composer", "conductor", "performer", "comment", "isrc", "bpm", "rating",
]
FIELDS = ALBUM_FIELDS + TRACK_FIELDS
_index = {"albums": [], "ready": False, "when": 0}


def read_tags(f: Path) -> dict:
    try:
        m = open_file(f)
    except Exception as e:  # unreadable file: show it, don't crash the album
        return {"file": rel(f), "error": str(e), "tags": {}}
    tags = {}
    if m is not None and m.tags is not None:
        for k in FIELDS:
            try:
                v = m.tags.get(k)
            except Exception:
                v = None
            if v:
                tags[k] = "; ".join(str(x) for x in v)
    length = round(m.info.length) if m is not None and getattr(m, "info", None) else None
    bitrate = getattr(getattr(m, "info", None), "bitrate", None)
    return {"file": rel(f), "name": f.name, "length": length, "writable": os.access(f, os.W_OK),
            "bitrate": round(bitrate / 1000) if bitrate else None, "cover": has_cover(f), "tags": tags,
            "rate": getattr(getattr(m, "info", None), "sample_rate", None),
            "bits": getattr(getattr(m, "info", None), "bits_per_sample", None) or None}


def track_order(t: dict):
    def num(v):
        try:
            return int(str(v or "").split("/")[0])
        except ValueError:
            return 9999
    folder = disc_number(Path(t.get("file", "")).parent.name)
    return (num(t["tags"].get("discnumber")) if t["tags"].get("discnumber") else folder or 1,
            num(t["tags"].get("tracknumber")), t.get("name", ""))


def album_problems(tracks: list) -> list:
    """Things that make music servers split or mis-sort an album."""
    out = []
    if not tracks:
        return out
    for k, label in (("album", "album"), ("albumartist", "album artist"), ("date", "year")):
        vals = {t["tags"].get(k, "") for t in tracks}
        if k == "date":  # only the year matters: 2007 and 2007-07-17 are the same album year
            vals = {v[:4] for v in vals}
        if vals == {""}:
            out.append(f"no {label}")
        elif len(vals) > 1:
            out.append(f"{label} differs between tracks")
    if any(not t["tags"].get("tracknumber") for t in tracks):
        out.append("missing track numbers")
    if not any(t.get("cover") for t in tracks) and not album_images(album_dir(MUSIC / tracks[0]["file"])):
        out.append("no cover")
    locked = sum(1 for t in tracks if t.get("writable") is False)
    if locked:  # saving would fail: say so now (fix with chown/chmod, or PUID/PGID in Docker)
        out.append(f"{locked} file{'s' if locked > 1 else ''} not writable")
    return out


def newest(files) -> int:
    """When the most recently changed audio file was written: tags edited by another program change this,
    not the folder's own date."""
    return max((f.stat().st_mtime_ns for f in files), default=0)


def folder_mtime(folder: Path) -> int:
    """Changes when files are added to or removed from the album."""
    return int(max(d.stat().st_mtime for d in [folder, *disc_dirs(folder)]))


def lyric_states(files) -> list[tuple[str, set]]:
    """(lyrics state, names in its folder) for each song."""
    names: dict = {}
    out = []
    for f in files:
        here = names.setdefault(f.parent, {x.name for x in f.parent.iterdir()})
        out.append((lyrics_state(f, here), here))
    return out


def album_entry(folder: Path, aud: list) -> dict:
    tracks = [read_tags(folder / f) for f in aud]
    t0 = tracks[0]["tags"]
    states = lyric_states(folder / f for f in aud)
    ly = {"synced": 0, "plain": 0, "instrumental": 0, "none": 0}
    for state, _ in states:
        ly[state or "none"] += 1
    tr = translation_lang()
    ly["tr"] = sum(1 for f, (_, names) in zip(aud, states, strict=True) if f"{Path(f).stem}.{tr}.lrc" in names) if tr else 0
    entry = {"ly": ly,
        "path": rel(folder), "folder": folder.name, "first": tracks[0]["file"],
        "artist": folder.parent.name if folder.parent != MUSIC else "",
        "album": t0.get("album", folder.name), "albumartist": t0.get("albumartist", ""),
        "date": t0.get("date", "")[:4], "genre": t0.get("genre", ""), "tracks": len(tracks),
        "rgid": t0.get("musicbrainz_releasegroupid", "").split(";")[0].strip(),
        "mbid": t0.get("musicbrainz_albumid", ""), "problems": album_problems(tracks),
        "artistid": t0.get("musicbrainz_albumartistid", "").split(";")[0].strip(),
        "cv": cover_version(folder, MUSIC / tracks[0]["file"]),
        "cq": cover_quality(MUSIC / tracks[0]["file"]),
        "dm": folder_mtime(folder),
        "am": newest(folder / f for f in aud),
    }
    from .tracks import note  # here: tracks reads through this module
    note(entry, tracks, states)
    return entry


_index_lock = threading.Lock()


def build_index(full: bool = True):
    """full=True re-reads every album; full=False only folders that are new or whose files changed."""
    with _index_lock:
        old = {} if full else {a["path"]: a for a in _index["albums"]}
        albums, changed = [], full
        for root, dirs, files in os.walk(MUSIC):
            dirs[:] = sorted(d for d in dirs if d != TRASH.name)
            aud = [f for f in sorted(files) if Path(f).suffix.lower() in AUDIO]
            discs = [] if aud else disc_dirs(Path(root))
            if discs:  # one album: do not list the disc folders again
                names = {d.name for d in discs}
                dirs[:] = [d for d in dirs if d not in names]
                aud = [f.relative_to(root).as_posix() for f in audio_files(Path(root))]
            if not aud:
                continue
            folder = Path(root)
            prev = old.pop(rel(folder), None)
            try:
                if (prev and prev.get("dm") == folder_mtime(folder) and prev.get("tracks") == len(aud)
                        and prev.get("am") == newest(folder / f for f in aud)):
                    albums.append(prev)
                    continue
                albums.append(album_entry(folder, aud))
                changed = True
            except OSError:
                continue
        if old:  # folders that disappeared
            changed = True
        if not changed:
            return
        _index.update(albums=albums, ready=True, when=time.time())
        from .arrivals import note  # here: arrivals reads the index
        note(albums)
        locked = [a["path"] for a in albums if any(p.endswith("not writable") for p in a["problems"])]
        if locked and full:
            print(f"Edda: {len(locked)} album(s) have files this user cannot write, e.g. {locked[0]!r}. "
                  "Saving to them will fail: fix the owner/permissions, or set PUID/PGID.", flush=True)
        try:  # cache so the list shows instantly after a restart
            tmp = DATA / "index.tmp"
            tmp.write_text(json.dumps(albums, ensure_ascii=False))
            tmp.replace(DATA / "index.json")  # never half a cache: rebuilding it takes minutes on a NAS
        except OSError:
            pass
        from .tracks import persist
        persist()


def watch_library():
    """Picks up albums copied into /music without pressing Rescan."""
    while True:
        time.sleep(60)
        try:
            build_index(full=False)
        except Exception as e:  # keep watching whatever happens
            print("watch_library:", e, flush=True)


def refresh_album_in_index(path: str):
    folder = safe(path)
    tracks = [read_tags(f) for f in audio_files(folder)]
    for a in _index["albums"]:
        if a["path"] == path and tracks:
            t0 = tracks[0]["tags"]
            a.update(album=t0.get("album", folder.name), albumartist=t0.get("albumartist", ""),
                     date=t0.get("date", "")[:4], genre=t0.get("genre", ""), mbid=t0.get("musicbrainz_albumid", ""),
                     artistid=t0.get("musicbrainz_albumartistid", "").split(";")[0].strip(),
                     problems=album_problems(tracks),
                     cv=cover_version(folder, MUSIC / tracks[0]["file"]),
                     cq=cover_quality(MUSIC / tracks[0]["file"]),
                     dm=folder_mtime(folder), am=newest(audio_files(folder)))
    _index["when"] = time.time()


# ---------------------------------------------------------------- library

@router.get("/api/albums")
def albums():
    return {"ready": _index["ready"], "albums": _index["albums"], "when": _index.get("when", 0)}


@router.post("/api/rescan")
def rescan():
    threading.Thread(target=build_index, daemon=True).start()
    return {"ok": True}


@router.get("/api/album")
def album(path: str):
    folder = safe(path)
    if not folder.is_dir():
        raise HTTPException(404, "folder not found")
    tracks = sorted((read_tags(f) for f in audio_files(folder)), key=track_order)
    tr = translation_lang()
    for t, (state, names) in zip(tracks, lyric_states(MUSIC / t["file"] for t in tracks), strict=True):
        t["lyrics"] = state
        t["tr"] = bool(tr) and f"{Path(t['file']).stem}.{tr}.lrc" in names
    return {"path": path, "folder": folder.name, "tracks": tracks, "problems": album_problems(tracks),
            "album_fields": ALBUM_FIELDS, "track_fields": TRACK_FIELDS}
