"""Dashboard: what every artist and album has and is missing."""
import threading
import time

from fastapi import APIRouter

from . import settings
from .artists import read_info
from .config import MUSIC
from .library import _index
from .musicbrainz import _disco_cache, _disco_dates, _disco_names, mb_discography
from .paths import artist_images, artist_logos

router = APIRouter()


_disco_warm = {"running": False, "done": 0, "total": 0, "current": ""}


def artist_mbid(name: str) -> str:
    ids = [a.get("artistid") for a in _index["albums"] if a["path"].split("/")[0] == name and a.get("artistid")]
    return max(set(ids), key=ids.count) if ids else ""


def warm_discographies(force: bool):
    names = sorted({a["path"].split("/")[0] for a in _index["albums"] if "/" in a["path"]}, key=str.lower)
    _disco_warm.update(running=True, done=0, total=len(names))
    try:
        for n in names:
            _disco_warm["current"] = n
            mbid = artist_mbid(n) or _disco_names.get(n, "")
            fresh = mbid in _disco_cache and time.time() - _disco_cache[mbid][0] < 7 * 86400
            if force or not fresh:
                try:
                    mb_discography(n, mbid)
                except Exception:
                    pass
            _disco_warm["done"] += 1
    finally:
        _disco_warm.update(running=False, current="")


@router.post("/api/dashboard/discographies")
def dashboard_discographies(force: bool = False):
    """Fetch every artist's MusicBrainz discography in the background (about 1 s per artist)."""
    if not _disco_warm["running"]:
        threading.Thread(target=warm_discographies, args=(force,), daemon=True).start()
    return _disco_warm


@router.get("/api/dashboard")
def dashboard():
    """One row per artist folder with what it has and what is missing, and the same for its albums."""
    by_artist: dict = {}
    for a in _index["albums"]:
        if "/" in a["path"]:
            by_artist.setdefault(a["path"].split("/")[0], []).append(a)
    artists = []
    for name in sorted(by_artist, key=str.lower):
        d = MUSIC / name
        info = read_info(d)
        albums = sorted(by_artist[name], key=lambda a: (a.get("date") or "9999", a["album"].lower()))
        disco = None
        try:
            r = mb_discography(name, artist_mbid(name), cached_only=True)
        except Exception:
            r = None
        if r:
            today = time.strftime("%Y-%m-%d")
            studio = [g for g in r["groups"] if g["type"] == "Album" and not g["secondary"]
                      and not (not g["have"] and (_disco_dates.get(g["id"]) or "") > today)]
            missing = [{"title": g["title"], "year": g["year"]} for g in studio if not g["have"]]
            disco = {"have": len(studio) - len(missing), "total": len(studio), "missing": missing,
                     "age": int(time.time() - _disco_cache[r["mbid"]][0])}
        ly = {"synced": 0, "plain": 0, "instrumental": 0, "none": 0, "tr": 0}
        for a in albums:
            for k, v in (a.get("ly") or {}).items():
                if k in ly:  # an index saved by an older version may still say "es"
                    ly[k] += v
        artists.append({
            "name": name, "photo": bool(artist_images(d)), "logo": bool(artist_logos(d)),
            "summary": bool(info.get("summary")),
            "facts": {k: bool(info.get(k)) for k in ("started", "country", "type", "genre")},
            "mbid": artist_mbid(name), "disco": disco, "lyrics": ly,
            "albums": [{"path": a["path"], "album": a["album"], "date": a.get("date", ""), "tracks": a["tracks"],
                        "first": a["first"], "cv": a.get("cv", 0), "cq": a.get("cq", ""), "cover": "no cover" not in a["problems"],
                        "mb": bool(a.get("mbid")), "genre": bool(a.get("genre")),
                        "problems": [p for p in a["problems"] if p != "no cover"], "ly": a.get("ly")} for a in albums],
        })
    return {"artists": artists, "ready": _index.get("ready", False), "discoWarm": _disco_warm,
            "checks": settings.health_checks()}
