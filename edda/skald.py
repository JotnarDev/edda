"""Optional integration with Skald (Android player): what it reads under /api/skald/*. Only with EDDA_SKALD=true."""
import re
import time
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

from . import config
from .albumfacts import album_facts
from .artists import info_payload
from .config import MUSIC
from .genres import skald_genres
from .library import _index
from .lyrics import lyric_files, track_meta
from .musicbrainz import _disco_dates, mb_discography, norm_title
from .navidrome import skald_playlists
from .paths import artist_dir, audio_files, rel, safe
from .translation import META, STAMPS, is_same, target


def skald_on():
    if not config.SKALD:
        raise HTTPException(404, "the Skald integration is off (EDDA_SKALD)")


router = APIRouter(dependencies=[Depends(skald_on)])


def find_artist_folder(name: str, mbid: str = "") -> Path | None:
    """Navidrome's artist name (or MusicBrainz ID) -> the artist folder in /music."""
    if name:
        try:
            return artist_dir(name)  # also keeps ".." and "." inside the library
        except (HTTPException, ValueError):
            pass
        low = name.casefold()
        for d in MUSIC.iterdir():
            if d.is_dir() and d.name.casefold() == low:
                return d
    if mbid:
        for a in _index["albums"]:
            if a.get("artistid") == mbid:
                d = MUSIC / a["path"].split("/")[0]
                if d.is_dir():
                    return d
    return None


@router.get("/api/skald/artist")
def skald_artist(name: str = "", mbid: str = ""):
    """What Skald reads: the info and, if there is one, where to get the logo."""
    d = find_artist_folder(name.strip(), mbid.strip())
    if d is None:
        raise HTTPException(404, "artist folder not found")
    p = info_payload(d)
    p["folder"] = d.name
    p["logoUrl"] = f"/api/artist/logo?name={quote(d.name)}&v={p['logoVersion']}" if p["logo"] else None
    return p


SKALD_KINDS = ("studio", "ep", "single", "live", "compilation", "other")


def disco_kind(g: dict) -> str:
    sec = g["secondary"]
    if g["type"] == "Album" and not sec:
        return "studio"
    if g["type"] == "EP" and not sec:
        return "ep"
    if g["type"] == "Single" and not sec:
        return "single"
    if "Live" in sec:
        return "live"
    if "Compilation" in sec:
        return "compilation"
    return "other"


@router.get("/api/skald/discography")
def skald_discography(name: str = "", mbid: str = ""):
    """What Skald reads for "Discography 12/13" and "Not in your library": every MusicBrainz release group of
    the artist, with the matching album of the library (folder title, year, release MBID) when there is one.
    Kinds: studio, ep, single, live, compilation, other. upcoming = first release date still in the future.
    Errors: 404 artist folder or MusicBrainz artist not found; 503 MusicBrainz busy (retry later)."""
    d = find_artist_folder(name.strip(), mbid.strip())
    if d is None:
        raise HTTPException(404, "artist folder not found")
    local = {a["path"]: a for a in _index["albums"] if a["path"].split("/")[0] == d.name}
    ids = [a.get("artistid") for a in local.values() if a.get("artistid")]
    artist_mbid = max(set(ids), key=ids.count) if ids else mbid.strip()
    r = mb_discography(d.name, artist_mbid)
    today = time.strftime("%Y-%m-%d")
    groups, summary = [], {k: {"have": 0, "total": 0} for k in SKALD_KINDS}
    for g in r["groups"]:
        kind = disco_kind(g)
        a = local.get(g["have"]) if g["have"] else None
        date = (_disco_dates.get(g["id"]) or g["year"])
        upcoming = bool(date) and date > today and not a
        groups.append({"id": g["id"], "title": g["title"], "year": g["year"], "date": date, "kind": kind,
                       "type": g["type"], "secondary": g["secondary"], "upcoming": upcoming,
                       "coverUrl": f"https://coverartarchive.org/release-group/{g['id']}/front-250",
                       "have": {"title": a["album"], "year": a["date"], "releaseMbid": a.get("mbid", ""),
                                "releaseGroupMbid": a.get("rgid", ""), "folder": a["path"],
                                "matchedBy": g["how"]} if a else None})
        if not upcoming:
            summary[kind]["total"] += 1
            summary[kind]["have"] += bool(a)
    st = summary["studio"]
    return {"artist": d.name, "artistMbid": r["mbid"], "musicbrainzUrl": r["url"],
            "complete": st["total"] > 0 and st["have"] == st["total"], "summary": summary, "groups": groups,
            "unmatched": r["unmatched"], "cachedFor": 86400}


def find_track(artist: str, album: str, title: str) -> Path | None:
    """Skald knows a song by Navidrome's artist, album and title: find the file in /music."""
    na, nal, nt = norm_title(artist), norm_title(album), norm_title(title)
    cands = [a for a in _index["albums"] if norm_title(a["album"]) == nal or norm_title(a["folder"]) == nal]
    cands.sort(key=lambda a: norm_title(a["path"].split("/")[0]) != na and norm_title(a.get("albumartist", "")) != na)
    for a in cands:
        for f in audio_files(MUSIC / a["path"]):
            m = track_meta(f)
            if norm_title(m["title"]) == nt or (nt and norm_title(f.stem).endswith(nt)):
                return f
    return None


def parse_lrc(text: str) -> list:
    out = []
    for line in text.splitlines():
        m = STAMPS.match(line)
        if not m:
            continue
        for st in re.findall(r"\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]", m.group(1)):
            frac = (st[2] or "0").ljust(3, "0")[:3]
            out.append({"start": (int(st[0]) * 60 + int(st[1])) * 1000 + int(frac), "text": m.group(2).strip()})
    return sorted(out, key=lambda x: x["start"])


@router.get("/api/skald/translation")
def skald_translation(artist: str = "", album: str = "", title: str = "", path: str = ""):
    """What Skald reads to show the translated line (EDDA_TRANSLATE_TO) under each lyric line.
    path: the song path inside the library if Skald has it; else artist + album + title are matched.
    Answer: {lang, same, synced, lines: [{start (ms), text}], text}. 404 = no translation."""
    f = safe(path) if path else find_track(artist, album, title)
    if not f or not f.is_file():
        raise HTTPException(404, "song not found")
    p = lyric_files(f).get("tr")
    if not p or not p.exists():
        raise HTTPException(404, "no translation")
    t = p.read_text(errors="replace")
    lang = target()[0]
    if is_same(t):
        return {"lang": lang, "same": True, "synced": False, "lines": [], "text": ""}
    lines = parse_lrc(t)
    plain = "\n".join(l for l in t.splitlines() if not META.match(l)).strip()
    return {"lang": lang, "same": False, "synced": bool(lines), "lines": lines, "text": plain,
            "file": rel(f)}


@router.get("/api/skald/album")
def skald_album(artist: str = "", album: str = ""):
    """The album's Wikipedia intro and one fun fact. 202 while it is being looked up: ask again in a moment."""
    if not artist.strip() or not album.strip():
        raise HTTPException(400, "artist and album are needed")
    facts = album_facts(artist.strip(), album.strip())
    if facts is None:
        return JSONResponse({"pending": True}, status_code=202)
    return facts


@router.get("/api/skald/genres")
def skald_genre_list():
    """Every genre with its image (or colour) for Skald's browse-by-genre tiles."""
    return {"genres": skald_genres()}


@router.get("/api/skald/playlists")
def skald_playlist_list():
    """Navidrome playlists chosen for Skald's home screen, in order, with the offline flag."""
    return {"playlists": skald_playlists()}
