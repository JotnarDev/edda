"""Lyrics sidecar files (.lrc/.txt), instrumental marks and LRCLIB."""
import hashlib
import json
import random
import re
import shutil
import time
import uuid
from pathlib import Path

import httpx
import mutagen
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import config
from .changes import record
from .config import AUDIO, COVERS_BAK, LRCLIB, MUSIC, TRASH, UA
from .formats import ID3_FILES, open_file, open_id3
from .paths import album_dir, audio_files, rel, safe
from .store import _lock, log_entry, stopping

router = APIRouter()


# Music servers read Song.lrc first, then Song.txt, then embedded lyrics (Navidrome: ND_LYRICSPRIORITY).
# Here they can be checked, fetched from LRCLIB, edited and removed by hand.
LRC_LINE = re.compile(r"^\s*\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\]", re.M)
INSTRUMENTAL_MARK = "[re:Music Tags instrumental]"  # standard LRC "creator" tag, players ignore it
# Shown as the only lyric line of an instrumental song, so players show something friendly instead of nothing.
INSTRUMENTAL_LINES = [
    "No lyrics here. Just you, the riffs and your air guitar.",
    "Instrumental track: the singer is on a coffee break. Enjoy the music!",
    "Nothing to sing along to. Headbang along instead.",
    "This one speaks without words. Turn it up.",
    "Instrumental: the guitars are doing all the talking.",
    "No words needed. Close your eyes and let it play.",
    "Lyrics not found because there are none. Pure music ahead!",
    "The vocalist left the room. The band did not. Enjoy!",
    "Hum it, whistle it, drum on the table: it is instrumental.",
    "Zero words, one hundred percent music.",
    "Instrumental break: perfect moment for some air drums.",
    "Shh... no lyrics. Let the melody tell the story.",
    "Karaoke mode unavailable. Epic listening mode engaged.",
    "This song has no lyrics, only good vibes and loud amps.",
    "Instrumental: invent your own lyrics, nobody will know.",
]


def instrumental_lrc() -> str:
    return f"{INSTRUMENTAL_MARK}\n[00:00.00]{random.choice(INSTRUMENTAL_LINES)}\n"


def is_instrumental_lrc(text: str) -> bool:
    t = text.strip()
    return INSTRUMENTAL_MARK in t or (len(t) < 200 and not LRC_LINE.search(t))


def translation_lang() -> str:
    """File language of EDDA_TRANSLATE_TO (es-419 -> es), or "" when translations are off."""
    return config.TRANSLATE_TO.split("-")[0].lower()


def lyric_files(f: Path) -> dict:
    files = {"synced": f.with_suffix(".lrc"), "plain": f.with_suffix(".txt")}
    if translation_lang():  # "tr": translation with the same timestamps, Song.<lang>.lrc (most servers ignore it)
        files["tr"] = f.with_name(f"{f.stem}.{translation_lang()}.lrc")
    return files


def embedded_lyrics(f: Path) -> str:
    try:
        if f.suffix.lower() in ID3_FILES:
            return "\n".join(u.text for u in open_id3(f).getall("USLT")).strip()
        m = mutagen.File(f)
        if m is not None and m.tags is not None:
            for k in ("lyrics", "LYRICS", "unsyncedlyrics", "UNSYNCEDLYRICS", "\xa9lyr"):
                try:
                    v = m.tags.get(k)
                except Exception:
                    v = None
                if v:
                    return "\n".join(str(x) for x in v).strip()
    except Exception:
        pass
    return ""


def job_status() -> dict:
    """What an external lyrics job found per file (instrumental / none / plain…), keyed by path inside the library.
    Only with LYRICS_JOB_CACHE; Edda itself marks instrumentals with a .lrc when LRCLIB says so."""
    if not config.LYRICS_JOB_CACHE:
        return {}
    try:
        st = config.LYRICS_JOB_CACHE.stat().st_mtime
        if _job_cache.get("mtime") != st:
            _job_cache.update(mtime=st, data=json.loads(config.LYRICS_JOB_CACHE.read_text()))
        return _job_cache["data"]
    except (OSError, ValueError):
        return {}


_job_cache: dict = {}


def lyrics_state(f: Path, names: set | None = None) -> str:
    names = names if names is not None else {x.name for x in f.parent.iterdir()}
    if f.with_suffix(".lrc").name in names:
        lrc = f.with_suffix(".lrc")
        try:  # our instrumental file, or "[au: instrumental]"-style placeholders without timed lines
            if lrc.stat().st_size < 400 and is_instrumental_lrc(lrc.read_text(errors="replace")):
                return "instrumental"
        except OSError:
            pass
        return "synced"
    if f.with_suffix(".txt").name in names:
        return "plain"
    if job_status().get(rel(f), {}).get("status") == "instrumental":
        return "instrumental"
    return ""


def lrclib_get(path: str, params: dict):
    r = httpx.get(f"{LRCLIB}/{path}", params=params, headers={"User-Agent": UA}, timeout=20)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


def track_meta(f: Path) -> dict:
    m = open_file(f)
    t = lambda k: ((m.tags.get(k) if m is not None and m.tags is not None else None) or [""])[0].strip()
    return {"artist": t("artist") or t("albumartist"), "title": t("title") or f.stem, "album": t("album"),
            "duration": round(getattr(getattr(m, "info", None), "length", 0) or 0)}


def lrclib_hit(m: dict) -> dict | None:
    """Exact get (artist, title, album, length), else the search result closest in length."""
    p = {"artist_name": m["artist"], "track_name": m["title"]}
    hit = lrclib_get("get", {**p, "album_name": m["album"], "duration": m["duration"]}) if m["album"] and m["duration"] else None
    if not hit:
        res = [r for r in (lrclib_get("search", p) or []) if not m["duration"] or abs((r.get("duration") or 0) - m["duration"]) <= 4]
        res.sort(key=lambda r: (not r.get("syncedLyrics"), abs((r.get("duration") or 0) - m["duration"])))
        hit = res[0] if res else None
    return hit


def write_lyrics(f: Path, kind: str | None, text: str, entry: dict, only: str | None = None):
    """Back up the current .lrc/.txt into the history entry, then write the new file (or nothing, to remove)."""
    files = lyric_files(f)
    bak = COVERS_BAK / entry["id"] / "lyrics" / hashlib.sha1(rel(f.parent).encode()).hexdigest()[:10]
    moved = []
    for k, p in files.items():
        # A new plain text must also move the .lrc away, or the server keeps showing the .lrc.
        if only and k != only:  # removing just one of them (the translation)
            continue
        if p.exists() and (kind is None or k == kind or (kind == "plain" and k == "synced")):
            bak.mkdir(parents=True, exist_ok=True)
            shutil.move(p, bak / p.name)
            moved.append(p.name)
    written = None
    if kind:
        files[kind].write_text(text.strip() + "\n", encoding="utf-8")
        written = files[kind].name
    done = {"dir": rel(f.parent), "moved": moved, "written": written, "bak": bak.name}
    entry.setdefault("lyrics", []).append(done)
    record({"album": rel(f.parent), "lyrics": [done]})  # now: a long job logs its entry much later





@router.get("/api/lyrics")
def get_lyrics(file: str):
    f = safe(file)
    if not f.is_file():
        raise HTTPException(404, "file not found")
    out = {k: (p.read_text(encoding="utf-8", errors="replace") if p.exists() else None) for k, p in lyric_files(f).items()}
    return {**out, "embedded": embedded_lyrics(f) or None, "state": lyrics_state(f),
            "instrumentalLines": INSTRUMENTAL_LINES,
            "job": job_status().get(rel(f), {}).get("status"), "meta": track_meta(f)}


@router.get("/api/lyrics/search")
def search_lyrics(file: str, artist: str = "", title: str = "", album: str = ""):
    m = track_meta(safe(file))
    artist, title = artist.strip() or m["artist"], title.strip() or m["title"]
    try:
        res = lrclib_get("search", {"artist_name": artist, "track_name": title}) or []
        if not res:  # free text is more forgiving with typos and "(Remastered)"-style titles
            res = lrclib_get("search", {"q": f"{artist} {title}"}) or []
    except httpx.HTTPError as e:
        raise HTTPException(502, f"LRCLIB did not answer: {e}") from e
    dur = m["duration"]
    res.sort(key=lambda r: (abs((r.get("duration") or 0) - dur) > 4, not r.get("syncedLyrics"),
                            album.strip().lower() not in (r.get("albumName") or "").lower() if album.strip() else False,
                            abs((r.get("duration") or 0) - dur)))
    keep = ("id", "trackName", "artistName", "albumName", "duration", "instrumental", "syncedLyrics", "plainLyrics")
    return {"duration": dur, "results": [{k: r.get(k) for k in keep} for r in res[:20]]}


class LyricsRequest(BaseModel):
    file: str
    text: str = ""
    remove: bool = False
    instrumental: bool = False


@router.post("/api/lyrics")
def set_lyrics(req: LyricsRequest):
    f = safe(req.file)
    if not f.is_file():
        raise HTTPException(404, "file not found")
    text = instrumental_lrc() if req.instrumental else req.text.strip()
    if not req.remove and not text:
        raise HTTPException(400, "no lyrics: use Remove to delete them")
    kind = None if req.remove else ("synced" if LRC_LINE.search(text) else "plain")
    entry = {"id": uuid.uuid4().hex[:12], "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": rel(album_dir(f)),
             "kind": "lyrics", "files": [], "what": f.stem}
    with _lock:
        write_lyrics(f, kind, text, entry)
        log_entry(entry)
    return {"state": lyrics_state(f), "kind": kind}


@router.post("/api/lyrics/upgrade-instrumentals")
def upgrade_instrumentals():
    """Old "[au: instrumental]" placeholders (players show nothing) -> our file with a friendly line. One undo."""
    entry = {"id": uuid.uuid4().hex[:12], "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": "(whole library)",
             "kind": "lyrics", "files": [], "what": "instrumental placeholders upgraded"}
    n = 0
    with _lock:
        for lrc in MUSIC.rglob("*.lrc"):
            if TRASH in lrc.parents:
                continue
            try:
                t = lrc.read_text(errors="replace")
            except OSError:
                continue
            if len(t) < 400 and INSTRUMENTAL_MARK not in t and is_instrumental_lrc(t):
                audio = next((lrc.with_suffix(x) for x in AUDIO if lrc.with_suffix(x).exists()), None)
                if audio:
                    write_lyrics(audio, "synced", instrumental_lrc(), entry)
                    n += 1
        if n:
            log_entry(entry)
    return {"upgraded": n}


class FetchLyricsRequest(BaseModel):
    album: str
    replace_plain: bool = True  # try to upgrade .txt to synced .lrc


@router.post("/api/lyrics/fetch-album")
def fetch_album_lyrics(req: FetchLyricsRequest):
    """Fill the tracks of one album that have no .lrc from LRCLIB (instrumentals get a .lrc with a friendly line)."""
    folder = safe(req.album)
    entry = {"id": uuid.uuid4().hex[:12], "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": req.album,
             "kind": "lyrics", "files": [], "what": "fetched from LRCLIB"}
    stats = {"synced": 0, "plain": 0, "instrumental": 0, "none": 0, "had": 0, "errors": []}
    for f in audio_files(folder):
        if stopping.is_set():
            break  # what was written so far still gets its history entry below
        state = lyrics_state(f)
        if state == "synced" or (state == "instrumental" and f.with_suffix(".lrc").exists()) or (state == "plain" and not req.replace_plain):
            stats["had"] += 1
            continue
        try:
            hit = lrclib_hit(track_meta(f))
        except Exception as e:
            stats["errors"].append(f"{f.name}: {e}")
            continue
        with _lock:
            if hit and hit.get("instrumental"):
                if state != "instrumental":
                    write_lyrics(f, "synced", instrumental_lrc(), entry)
                stats["instrumental"] += 1
            elif hit and hit.get("syncedLyrics"):
                write_lyrics(f, "synced", hit["syncedLyrics"], entry)
                stats["synced"] += 1
            elif hit and hit.get("plainLyrics") and state != "plain":
                write_lyrics(f, "plain", hit["plainLyrics"], entry)
                stats["plain"] += 1
            else:
                stats["none" if state != "plain" else "had"] += 1
        time.sleep(0.3)  # be polite to LRCLIB
    if entry.get("lyrics"):
        with _lock:
            log_entry(entry)
    return stats
