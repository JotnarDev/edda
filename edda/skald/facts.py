"""What Skald shows under an album, like a streaming app's "about this album": the Wikipedia intro and, when
an AI is configured, one fun fact taken from it. Looked up once in the background and kept in ALBUM_FACTS_FILE."""
import json
import logging
import re
import threading
import time
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import config
from ..ai import ai_enabled, ask_ai
from ..library import _index
from ..musicbrainz import mb_get, norm_title
from ..wiki import wikidata, wikipedia_intro

router = APIRouter()
RETRY_EMPTY = 30 * 86400  # an album with nothing on Wikipedia is asked again after a month
RETRY_FAILED = 600  # MusicBrainz (often "busy") or Wikipedia did not answer: try again in ten minutes

_lock = threading.Lock()
_queued: set = set()
try:
    _facts: dict = json.loads(config.ALBUM_FACTS_FILE.read_text())
except (OSError, ValueError):
    _facts = {}


def fact_key(artist: str, album: str) -> str:
    return f"{norm_title(artist)}|{norm_title(album)}"


def _save():
    try:
        config.ALBUM_FACTS_FILE.write_text(json.dumps(_facts, ensure_ascii=False))
    except OSError:
        pass


def _library_ids(artist: str, album: str) -> tuple[str, str]:
    """The release group / release MusicBrainz IDs from the album's own tags, when it is in the library."""
    a, t = norm_title(artist), norm_title(album)
    for e in _index["albums"]:
        if norm_title(e.get("album", "")) == t and a in (norm_title(e.get("albumartist", "")), norm_title(e.get("artist", ""))):
            return e.get("rgid", ""), e.get("mbid", "")
    return "", ""


def release_group(artist: str, album: str) -> str:
    rgid, mbid = _library_ids(artist, album)
    if rgid:
        return rgid
    if mbid:
        try:
            return (mb_get(f"release/{mbid}", {"inc": "release-groups"}).get("release-group") or {}).get("id", "")
        except HTTPException:
            pass
    def esc(s):
        return s.replace('"', "")
    r = mb_get("release-group", {"query": f'releasegroup:"{esc(album)}" AND artist:"{esc(artist)}"', "limit": 5})
    hits = [g for g in r.get("release-groups", []) if int(g.get("score", 0)) >= 90]
    # The studio album over a single, live or compilation of the same name, then the one with the most
    # releases: duplicates and stubs share the title but have one release and no links.
    hits.sort(key=lambda g: (g.get("primary-type") != "Album", bool(g.get("secondary-types")), -int(g.get("count") or 0)))
    return hits[0]["id"] if hits else ""


def _wikipedia(rgid: str) -> tuple[str, str]:
    """(intro, page URL) of the album's English Wikipedia article, via its Wikidata link on MusicBrainz."""
    g = mb_get(f"release-group/{rgid}", {"inc": "url-rels"})
    qid = next(((r.get("url") or {}).get("resource", "").rsplit("/", 1)[-1] for r in g.get("relations", [])
                if r.get("type") == "wikidata"), "")
    entity = wikidata(qid)
    title = (entity.get("sitelinks", {}).get("enwiki") or {}).get("title", "")
    if not title:
        return "", ""
    return wikipedia_intro(entity), f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"


def fun_fact(artist: str, album: str, intro: str) -> str:
    """One sentence from the intro that a listener would find surprising. Empty when the text has none."""
    prompt = (f'Below is the Wikipedia introduction of the album "{album}" by {artist}.\n'
              "Pick the single most surprising or curious fact in it and write it as one sentence of at most 30 "
              "words, in English, for the album page of a music player: plain text, no markdown, no quotes, "
              "do not start with \"Did you know\". Use only what the text says. If the text has nothing more "
              "interesting than the release date, genre or track list, answer exactly NONE.\n\n" + intro)
    text = re.sub(r"\s+", " ", ask_ai(prompt).replace("**", "")).strip().strip('"')
    return "" if not text or text.upper().startswith("NONE") else text


def lookup(artist: str, album: str) -> dict:
    rgid = release_group(artist, album)
    intro, url = _wikipedia(rgid) if rgid else ("", "")
    fact, ai_failed = "", False
    if intro and ai_enabled():
        try:
            fact = fun_fact(artist, album, intro)
        except HTTPException:
            ai_failed = True  # busy or over its limit: show the intro now, ask for the fact again later
    return {"fact": fact, "about": intro, "url": url, "rgid": rgid, **({"ai_failed": True} if ai_failed else {})}


def _work(key: str, artist: str, album: str):
    try:
        entry = {**lookup(artist, album), "t": time.time()}
    except Exception as e:  # noqa: BLE001 - network trouble of any kind: remember it briefly, try later
        logging.getLogger("edda").warning("album facts for %s / %s: %s", artist, album, getattr(e, "detail", None) or repr(e))
        entry = {"failed": True, "t": time.time()}
    with _lock:
        old = _facts.get(key) or {}
        if entry.get("failed") and old.get("about"):
            entry = {**old, "t": time.time()}  # keep what was found before; try again later
        _facts[key] = entry
        _queued.discard(key)
        _save()


def _fresh(e: dict | None) -> bool:
    if not e:
        return False
    if e.get("manual"):
        return True
    age = time.time() - e.get("t", 0)
    if e.get("failed") or e.get("ai_failed"):
        return age < RETRY_FAILED
    return bool(e.get("about")) or age < RETRY_EMPTY


def album_facts(artist: str, album: str) -> dict | None:
    """What is known, or None after starting the lookup in the background (MusicBrainz allows 1 call/s)."""
    key = fact_key(artist, album)
    with _lock:
        e = _facts.get(key)
        fresh = _fresh(e)
        start = not fresh and key not in _queued
        if start:
            _queued.add(key)
    if start:
        threading.Thread(target=_work, args=(key, artist, album), daemon=True).start()
    if fresh or (e and e.get("about")):  # an old intro is shown while the missing fact is asked for again
        return {k: e.get(k, "") for k in ("fact", "about", "url")}
    return None


# ---------- Edda's own album page: see, edit or look up again what Skald shows ----------

def _names(path: str) -> tuple[str, str]:
    """The artist and album names Skald asks with (Navidrome's), from the album's tags in the index."""
    e = next((a for a in _index["albums"] if a["path"] == path), None)
    if e is None:
        raise HTTPException(404, "album not found")
    return (e.get("albumartist") or e.get("artist") or "").split(";")[0].strip(), e.get("album") or e.get("folder", "")


def _view(key: str) -> dict:
    e = _facts.get(key) or {}
    return {"fact": e.get("fact", ""), "about": e.get("about", ""), "url": e.get("url", ""), "manual": bool(e.get("manual")),
            "searching": key in _queued, "found": bool(e) and not e.get("failed"), "failed": bool(e.get("failed")),
            "aiFailed": bool(e.get("ai_failed")), "ai": ai_enabled()}


@router.get("/api/album/facts")
def get_album_facts(path: str):
    """What Skald shows under this album. The first time it starts the lookup, like Skald does."""
    artist, album = _names(path)
    if artist and album:
        album_facts(artist, album)
    with _lock:
        return {"artist": artist, "album": album, **_view(fact_key(artist, album))}


class FactsRequest(BaseModel):
    path: str
    fact: str = ""
    about: str = ""
    url: str = ""


@router.post("/api/album/facts")
def set_album_facts(req: FactsRequest):
    """Your own text: kept as it is, never replaced by a lookup (until you ask for one)."""
    artist, album = _names(req.path)
    key = fact_key(artist, album)
    with _lock:
        _facts[key] = {"fact": req.fact.strip()[:400], "about": req.about.strip()[:4000], "url": req.url.strip()[:500],
                       "manual": True, "t": time.time()}
        _save()
        return {"artist": artist, "album": album, **_view(key)}


@router.post("/api/album/facts/refresh")
def refresh_album_facts(req: FactsRequest):
    """Forget what is saved (yours too) and look it up again on MusicBrainz, Wikipedia and the AI."""
    artist, album = _names(req.path)
    if not artist or not album:
        raise HTTPException(400, "the album needs an album artist and a title in its tags")
    key = fact_key(artist, album)
    with _lock:
        _facts.pop(key, None)
    album_facts(artist, album)
    with _lock:
        return {"artist": artist, "album": album, **_view(key)}
