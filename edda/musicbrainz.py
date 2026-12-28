"""MusicBrainz: release search and mapping to tags, artist facts, discographies."""
import json
import re
import threading
import time

import httpx
from fastapi import APIRouter, HTTPException

from .config import DISCO_FILE, MB, UA
from .library import _index
from .text import fold

router = APIRouter()
_mb_lock = threading.Lock()
_mb_last = [0.0]
UNAVAILABLE = "MusicBrainz is not available, try again later"


def retry_after(r: httpx.Response, attempt: int) -> float:
    """Seconds to wait before asking again: the server's Retry-After if it sent one, else a growing back-off."""
    try:
        return min(max(float(r.headers.get("Retry-After", "")), 1.0), 10.0)
    except ValueError:
        return min(2 + attempt * 1.5, 7)


def mb_get(path: str, params: dict):
    for attempt in range(7):
        with _mb_lock:  # MusicBrainz allows 1 request per second
            wait = 1.1 - (time.time() - _mb_last[0])
            if wait > 0:
                time.sleep(wait)
            _mb_last[0] = time.time()
        try:
            r = httpx.get(f"{MB}/{path}", params={**params, "fmt": "json"}, headers={"User-Agent": UA}, timeout=30)
        except httpx.HTTPError as e:
            raise HTTPException(503, UNAVAILABLE) from e
        if r.status_code not in (503, 429):
            break
        time.sleep(retry_after(r, attempt))  # busy: back off and retry
    if r.status_code in (503, 429):
        raise HTTPException(503, "MusicBrainz is busy, try again in a few seconds")
    if r.status_code == 404:
        raise HTTPException(404, "release not found on MusicBrainz")
    if r.status_code >= 500:
        raise HTTPException(503, UNAVAILABLE)
    r.raise_for_status()
    return r.json()


def credit(ac) -> str:
    return "".join(a.get("name", a["artist"]["name"]) + a.get("joinphrase", "") for a in ac or [])


# Genre words MusicBrainz writes in lower case that are initials.
ACRONYMS = {"aor", "dj", "diy", "ebm", "edm", "idm", "mpb", "nwobhm", "nyhc", "r&b", "uk", "us"}


def genre_name(name: str, every_word: bool = True) -> str:
    """MusicBrainz's "uk garage" -> "UK Garage" (every_word=False: "UK garage")."""
    out = []
    for i, word in enumerate(re.split(r"([ \-/(]+)", name)):  # odd pieces are what separates the words
        if word.casefold() in ACRONYMS:
            word = word.upper()
        elif every_word or i == 0:
            word = word[:1].upper() + word[1:]
        out.append(word)
    return "".join(out)


@router.get("/api/mb/search")
def mb_search(artist: str = "", album: str = "", tracks: int = 0, year: str = "", editions: bool = True):
    def esc(s):
        return s.replace('"', "")
    def query(title):
        q = f'release:"{esc(title)}"' + (f' AND artist:"{esc(artist)}"' if artist else "")
        return mb_get("release", {"query": q, "limit": 100})
    data = query(album)
    # Store/streaming names add edition notes MusicBrainz keeps out of the title:
    # "Human (Deluxe Version)", "Leprosy [Remastered]", "Symbolic - 2008 Remaster"...
    base = re.sub(r"\s*[\(\[][^\)\]]*(deluxe|remaster|reissue|edition|version|expanded|bonus|anniversary)[^\)\]]*[\)\]]", "", album, flags=re.I)
    base = re.sub(r"\s+-\s+.*(deluxe|remaster|reissue|edition|version).*$", "", base, flags=re.I).strip()
    if not data.get("releases") and base and base != album:
        data = query(base)
    if not data.get("releases") and (base or album):  # last try: fuzzy words, survives typos
        words = re.findall(r"\w+", base or album)
        q = "release:(" + " ".join(w + "~" for w in words) + ")" + (f' AND artist:"{esc(artist)}"' if artist else "")
        data = mb_get("release", {"query": q, "limit": 100})
    out = []
    # The 15 closest, and beyond them only other editions of the same title, so vinyl, CD and digital all show up
    # without unrelated albums that happen to have the same number of tracks.
    found = data.get("releases", [])
    # editions=False: only the 15 closest, for whoever picks one without asking.
    for r in found[:15] + [r for r in found[15:] if editions and r.get("score", 0) >= 90]:
        n = sum(m.get("track-count", 0) for m in r.get("media", []))
        out.append({
            "id": r["id"], "title": r.get("title"), "artist": credit(r.get("artist-credit")),
            "date": r.get("date", ""), "country": r.get("country", ""), "tracks": n,
            "format": ", ".join(sorted({m.get("format", "?") for m in r.get("media", [])})),
            "type": (r.get("release-group") or {}).get("primary-type", ""),
            "status": r.get("status", ""), "score": r.get("score", 0),
            "label": ", ".join(l["label"]["name"] for l in r.get("label-info", []) if l.get("label")),
            "same_count": bool(tracks) and n == tracks,
        })
    # Best first: same number of tracks, then same year as the files, official, then MusicBrainz score.
    out.sort(key=lambda x: (not x["same_count"], not (year and x["date"].startswith(year)),
                            x["status"] != "Official", -x["score"]))
    return out


@router.get("/api/mb/release/{mbid}")
def mb_release(mbid: str):
    r = mb_get(f"release/{mbid}", {"inc": "recordings artist-credits labels release-groups genres media"})
    rg = r.get("release-group") or {}
    genres = sorted(rg.get("genres", []) + r.get("genres", []), key=lambda g: -g.get("count", 0))
    genre_names = []
    for g in genres:
        if g["name"] not in genre_names:
            genre_names.append(genre_name(g["name"]))
    labels = [l for l in r.get("label-info", []) if l.get("label")]
    aac = r.get("artist-credit") or []
    album = {
        "album": r.get("title", ""), "albumartist": credit(aac), "date": r.get("date", ""),
        "originaldate": rg.get("first-release-date", ""),
        "musicbrainz_albumtype": (rg.get("primary-type") or "").lower(),
        "organization": labels[0]["label"]["name"] if labels else "",
        "catalognumber": (labels[0].get("catalog-number") or "") if labels else "",
        "releasecountry": r.get("country", "") or "",
        "media": (r.get("media") or [{}])[0].get("format", "") or "",
        "musicbrainz_albumid": r["id"], "musicbrainz_releasegroupid": rg.get("id", ""),
        "musicbrainz_albumartistid": "; ".join(a["artist"]["id"] for a in aac),
        "albumartistsort": "".join(a["artist"].get("sort-name", "") + a.get("joinphrase", "") for a in aac),
        "compilation": "1" if any(a["artist"]["id"] == "89ad4ac3-39f7-470e-963a-56509c546377" for a in aac) else "",
        "genre": "; ".join(genre_names[:3]),
    }
    media = r.get("media", [])
    tracks = []
    for m in media:
        for t in m.get("tracks", []):
            ac = t.get("artist-credit") or t.get("recording", {}).get("artist-credit") or aac
            tracks.append({
                "disc": m.get("position", 1), "number": t.get("position"),
                "length": round((t.get("length") or 0) / 1000) or None,
                "tags": {
                    "tracknumber": f'{t.get("position")}/{m.get("track-count")}',
                    "discnumber": f'{m.get("position", 1)}/{len(media)}',
                    "title": t.get("title", ""), "artist": credit(ac),
                    "artistsort": "".join(a["artist"].get("sort-name", "") + a.get("joinphrase", "") for a in ac),
                    "discsubtitle": m.get("title", "") or "",
                    "musicbrainz_trackid": t.get("recording", {}).get("id", ""),
                    "musicbrainz_releasetrackid": t.get("id", ""),
                    "musicbrainz_artistid": "; ".join(a["artist"]["id"] for a in ac),
                },
            })
    cover = None
    if (r.get("cover-art-archive") or {}).get("front"):
        cover = {"thumb": f"https://coverartarchive.org/release/{r['id']}/front-250",
                 "full": f"https://coverartarchive.org/release/{r['id']}/front-1200"}
    return {"id": r["id"], "url": f"https://musicbrainz.org/release/{r['id']}", "album": album,
            "tracks": tracks, "cover": cover}


@router.get("/api/mb/artist")
def mb_artist(name: str = "", mbid: str = ""):
    """Start/end year, still active and where the artist is from, for the artist info card."""
    if not mbid:
        if not name:
            raise HTTPException(400, "no artist")
        r = mb_get("artist", {"query": f'artist:"{name.replace(chr(34), "")}"', "limit": 5})
        hits = [a for a in r.get("artists", []) if int(a.get("score", 0)) >= 90]
        if not hits:
            raise HTTPException(404, "artist not found on MusicBrainz")
        mbid = hits[0]["id"]
    a = mb_get(f"artist/{mbid}", {"inc": "genres+url-rels"})
    life = a.get("life-span") or {}
    begin_area = (a.get("begin-area") or {}).get("name") or ""
    area = (a.get("area") or {}).get("name") or ""
    country = ", ".join(x for x in (begin_area, area) if x) if begin_area != area else area
    kind = {"Group": "Band", "Person": "Artist", "Orchestra": "Orchestra", "Choir": "Choir"}.get(a.get("type") or "", "")
    ended = bool(life.get("ended"))
    top = sorted(a.get("genres") or [], key=lambda g: -int(g.get("count") or 0))[:3]  # most voted first
    genre = ", ".join(genre_name(g["name"], every_word=False) for g in top if g.get("name"))
    qid = next(((r.get("url") or {}).get("resource", "").rsplit("/", 1)[-1] for r in a.get("relations", [])
                if r.get("type") == "wikidata"), "")
    return {"genre": genre, "qid": qid, "mbid": mbid, "name": a.get("name", ""), "started": (life.get("begin") or "")[:4],
            "ended": (life.get("end") or "")[:4] if ended else "", "active": not ended, "country": country, "type": kind,
            "url": f"https://musicbrainz.org/artist/{mbid}"}


EDITION = re.compile(r"\s*[\(\[][^\)\]]*(deluxe|remaster|reissue|edition|version|expanded|bonus|anniversary)[^\)\]]*[\)\]]", re.I)


def norm_title(t: str) -> str:
    t = EDITION.sub("", t or "")
    t = re.sub(r"\s+-\s+.*(deluxe|remaster|reissue|edition|version).*$", "", t, flags=re.I)
    return fold(t)


try:  # survives restarts: MusicBrainz is slow, the dashboard reads this
    _saved = json.loads(DISCO_FILE.read_text())
    _disco_cache: dict = {k: tuple(v) for k, v in _saved.get("groups", {}).items()}  # artist mbid -> (time, release groups)
    _disco_names: dict = _saved.get("names", {})  # artist folder -> MusicBrainz artist id
except (OSError, ValueError):
    _disco_cache, _disco_names = {}, {}


def save_disco_cache():
    try:
        DISCO_FILE.write_text(json.dumps({"groups": _disco_cache, "names": _disco_names}))
    except OSError:
        pass
_disco_dates: dict = {}  # release group id -> full first release date


@router.get("/api/mb/discography")
def mb_discography(name: str, mbid: str = "", cached_only: bool = False):
    """Every release group of the artist on MusicBrainz, marked with whether the library has it.
    cached_only: answer from the saved copy, whatever its age, or None (never asks MusicBrainz)."""
    mbid = mbid or _disco_names.get(name, "")
    if cached_only:
        if mbid not in _disco_cache:
            return None
        return disco_match(name, mbid, _disco_cache[mbid][1])
    if not mbid:
        r = mb_get("artist", {"query": f'artist:"{name.replace(chr(34), "")}"', "limit": 5})
        hits = [a for a in r.get("artists", []) if int(a.get("score", 0)) >= 90]
        if not hits:
            raise HTTPException(404, "artist not found on MusicBrainz")
        mbid = hits[0]["id"]
    hit = _disco_cache.get(mbid)
    if hit and time.time() - hit[0] < 86400:
        groups = hit[1]
    else:
        groups, offset = [], 0
        while True:
            r = mb_get("release-group", {"artist": mbid, "limit": 100, "offset": offset})
            groups += r.get("release-groups", [])
            offset += 100
            if offset >= r.get("release-group-count", 0) or offset >= 500:
                break
        _disco_cache[mbid] = (time.time(), groups)
        _disco_names[name] = mbid
        save_disco_cache()
    _disco_names.setdefault(name, mbid)
    return disco_match(name, mbid, groups)


def disco_match(name: str, mbid: str, groups: list) -> dict:
    local = [a for a in _index["albums"] if a["path"].split("/")[0] == name]
    by_rg = {a["rgid"]: a for a in local if a.get("rgid")}
    by_title = {}
    for a in local:
        if norm_title(a["album"]):
            by_title.setdefault(norm_title(a["album"]), a)
    used, out = set(), []
    for g in groups:
        a = by_rg.get(g["id"]) or by_title.get(norm_title(g.get("title", "")))
        if a:
            used.add(a["path"])
        sec = g.get("secondary-types") or []
        _disco_dates[g["id"]] = g.get("first-release-date") or ""
        out.append({"id": g["id"], "title": g.get("title", ""), "year": (g.get("first-release-date") or "")[:4],
                    "type": g.get("primary-type") or "Other", "secondary": sec,
                    "have": a["path"] if a else None, "how": ("id" if a and a.get("rgid") == g["id"] else "title") if a else None})
    out.sort(key=lambda g: (g["year"] or "9999", g["title"].lower()))
    extra = [{"path": a["path"], "album": a["album"], "date": a["date"]} for a in local if a["path"] not in used]
    return {"mbid": mbid, "url": f"https://musicbrainz.org/artist/{mbid}", "groups": out, "unmatched": extra}
