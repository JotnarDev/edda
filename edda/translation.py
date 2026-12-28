"""Lyrics translation with the AI into EDDA_TRANSLATE_TO, same timestamps as the original, in Song.<lang>.lrc."""
import json
import re
import threading
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import config
from .ai import ask_ai
from .lyrics import LRC_LINE, embedded_lyrics, is_instrumental_lrc, lyric_files, track_meta, write_lyrics
from .paths import album_dir, audio_files, rel, safe
from .store import _lock, log_entry

router = APIRouter()


# Marks written in the files. They keep the old "Music Tags" name: existing libraries already have them.
SAME_LANG_PREFIX = "[re:Music Tags original already in "
TRANSLATION_MARK = re.compile(r"^\[re:Music Tags translation [\w-]+\]\n?")
# What the AI is asked for. Any other code is passed as it is (the models know most of them).
LANG_NAMES = {
    "es": "Spanish", "es-419": "natural Latin American Spanish", "es-es": "European Spanish", "en": "English",
    "de": "German", "fr": "French", "it": "Italian", "pt": "Portuguese", "pt-br": "Brazilian Portuguese",
    "nl": "Dutch", "sv": "Swedish", "no": "Norwegian", "nb": "Norwegian", "da": "Danish", "fi": "Finnish",
    "is": "Icelandic", "pl": "Polish", "cs": "Czech", "ru": "Russian", "uk": "Ukrainian", "tr": "Turkish",
    "el": "Greek", "ja": "Japanese", "ko": "Korean", "zh": "Chinese", "ar": "Arabic", "he": "Hebrew", "hi": "Hindi",
}


def target() -> tuple[str, str]:
    """(file language, name for the AI) of EDDA_TRANSLATE_TO. es-419 is saved as Song.es.lrc."""
    code = config.TRANSLATE_TO
    return code.split("-")[0].lower(), LANG_NAMES.get(code.lower(), LANG_NAMES.get(code.split("-")[0].lower(), code))


def same_mark() -> str:
    return f"{SAME_LANG_PREFIX}{target()[1].split()[-1]}]"


def is_same(text: str | None) -> bool:
    return bool(text and SAME_LANG_PREFIX in text)


def translation_file(f: Path) -> Path:
    return lyric_files(f)["tr"]


def enabled():
    if not config.TRANSLATE_TO:
        raise HTTPException(404, "translations are off: set EDDA_TRANSLATE_TO")
STAMPS = re.compile(r"^((?:\s*\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\])+)(.*)$")
META = re.compile(r"^\s*\[[a-z]{2,}:.*\]\s*$", re.I)  # [ar:...], [re:...], [au: instrumental]


def source_lyrics(f: Path) -> tuple[str, str]:
    """(kind, text) of what Navidrome would show: .lrc, else .txt, else embedded. Instrumental -> ("", "")."""
    files = lyric_files(f)
    if files["synced"].exists():
        t = files["synced"].read_text(errors="replace")
        return ("", "") if is_instrumental_lrc(t) else ("synced", t)
    if files["plain"].exists():
        return "plain", files["plain"].read_text(errors="replace")
    emb = embedded_lyrics(f)
    return ("synced" if LRC_LINE.search(emb) else "plain", emb) if emb else ("", "")


def translate_text(kind: str, text: str, title: str, artist: str) -> str:
    """Translate line by line and put the timestamps back. Returns the Song.<lang>.lrc content."""
    rows = []  # (stamps, text)
    for line in text.splitlines():
        if META.match(line):
            continue
        m = STAMPS.match(line) if kind == "synced" else None
        rows.append((m.group(1).strip(), m.group(2).strip()) if m else ("", line.strip()))
    lines = [t for _, t in rows]
    if not any(lines):
        raise HTTPException(400, "these lyrics have no text to translate")
    numbered = "\n".join(f"{i + 1}|{t}" for i, t in enumerate(lines))
    lang, name = target()
    prompt = (f"Translate the lyrics of the song \"{title}\" by {artist} into {name}.\n"
              "Rules: keep the meaning and tone, not word for word; keep proper names, place names and invented or "
              "mythological terms as they are; an empty line stays empty; translate each numbered line on its own "
              "(the lines are synced to the music, never merge or split them).\n"
              f"If the lyrics are already in {name.split()[-1]}, answer exactly {{\"same\": true}}.\n"
              f"Otherwise answer JSON {{\"lines\": [...]}} with exactly {len(lines)} strings, one per numbered line, "
              "in the same order, without the numbers.\n\n" + numbered)
    for _attempt in range(2):
        try:
            data = json.loads(ask_ai(prompt, as_json=True))
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("same"):
            return same_mark() + "\n"
        out = data.get("lines") if isinstance(data, dict) else data
        if isinstance(out, list) and len(out) == len(lines):
            res = [f"{st}{str(t).strip()}" if st else str(t).strip() for (st, _), t in zip(rows, out, strict=False)]
            return f"[re:Music Tags translation {lang}]\n" + "\n".join(res).strip() + "\n"
    raise HTTPException(502, "the AI answer did not keep one line per line, try again")


def translate_song(f: Path, entry: dict) -> str:
    """Translate one song and save Song.<lang>.lrc. Returns "done", "same" or "skip" (no lyrics / instrumental)."""
    kind, text = source_lyrics(f)
    if not kind:
        return "skip"
    m = track_meta(f)
    out = translate_text(kind, text, m["title"], m["artist"])
    with _lock:
        write_lyrics(f, "tr", out, entry)
    return "same" if is_same(out) else "done"


@router.get("/api/translation")
def get_translation(file: str):
    enabled()
    f = safe(file)
    p = translation_file(f)
    t = p.read_text(errors="replace") if p.exists() else None
    kind, _ = source_lyrics(f)
    return {"text": t, "same": is_same(t), "source": kind, "lang": target()[0]}


class TranslationRequest(BaseModel):
    file: str
    text: str = ""
    remove: bool = False
    ai: bool = False  # translate now with the AI (and save)


@router.post("/api/translation")
def set_translation(req: TranslationRequest):
    enabled()
    f = safe(req.file)
    if not f.is_file():
        raise HTTPException(404, "file not found")
    entry = {"id": uuid.uuid4().hex[:12], "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": rel(album_dir(f)),
             "kind": "lyrics", "files": [], "what": f"{f.stem} · translation ({target()[0]})"}
    if req.ai:
        r = translate_song(f, entry)
        if r == "skip":
            raise HTTPException(400, "no lyrics to translate (or the song is instrumental)")
    else:
        if not req.remove and not req.text.strip():
            raise HTTPException(400, "empty translation: use Remove")
        with _lock:
            write_lyrics(f, None if req.remove else "tr", req.text, entry, only="tr" if req.remove else None)
    if entry.get("lyrics"):
        log_entry(entry)
    return get_translation(req.file)


_tr = {"running": False, "album": "", "done": 0, "total": 0, "current": "", "log": [], "stop": False}


def translate_album_run(album: str, redo: bool):
    folder = safe(album)
    files = audio_files(folder)
    entry = {"id": uuid.uuid4().hex[:12], "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": album,
             "kind": "lyrics", "files": [], "what": f"translated ({target()[0]})"}
    _tr.update(running=True, album=album, done=0, total=len(files), log=[], stop=False)
    try:
        for f in files:
            if _tr["stop"]:
                _tr["log"].append("Stopped.")
                break
            _tr["current"] = f.stem
            if translation_file(f).exists() and not redo:
                _tr["log"].append(f"{f.stem}: already translated")
            else:
                try:
                    r = translate_song(f, entry)
                    _tr["log"].append(f"{f.stem}: " + {"done": "translated", "same": "already in that language", "skip": "no lyrics / instrumental"}[r])
                except HTTPException as e:
                    _tr["log"].append(f"{f.stem}: {e.detail}")
                    if e.status_code == 429:
                        _tr["log"].append("AI rate limit reached: the rest stays for later (only missing ones are done next time).")
                        break
            _tr["done"] += 1
    finally:
        if entry.get("lyrics"):
            log_entry(entry)
        _tr.update(running=False, current="")


class TranslateAlbumRequest(BaseModel):
    album: str
    redo: bool = False


@router.post("/api/translation/album")
def translate_album(req: TranslateAlbumRequest):
    enabled()
    if _tr["running"]:
        raise HTTPException(409, f"already translating {_tr['album']}")
    safe(req.album)
    threading.Thread(target=translate_album_run, args=(req.album, req.redo), daemon=True).start()
    return {"ok": True}


@router.get("/api/translation/album")
def translate_album_status():
    return {**_tr, "log": _tr["log"][-200:]}


@router.post("/api/translation/album/stop")
def translate_album_stop():
    _tr["stop"] = True
    return {"ok": True}
