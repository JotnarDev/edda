"""Navidrome through its Subsonic API: connection test, rescan after saving, and its playlists.

Playlists stay Navidrome's own, so every player sees the same ones. Edda only keeps, next to them, how Skald
shows each one (on the home screen, its position, offline) in DATA_DIR/playlists.json.
"""
import hashlib
import json
import secrets
import threading

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from . import config, servers, settings
from .config import UA

router = APIRouter()
_opts_lock = threading.Lock()


def connected() -> bool:
    return bool(settings.get("navidrome_url") and settings.get("navidrome_user"))


def call(method: str, params: list | dict | None = None, raw: bool = False):
    """One Subsonic call. params may be a list of pairs, for repeated keys like songId."""
    if not connected():
        raise HTTPException(400, "Navidrome is not connected: add it in Settings")
    salt = secrets.token_hex(6)
    token = hashlib.md5((settings.get("navidrome_password") + salt).encode()).hexdigest()
    base = [("u", settings.get("navidrome_user")), ("t", token), ("s", salt), ("v", "1.16.1"), ("c", "edda"), ("f", "json")]
    extra = list(params.items()) if isinstance(params, dict) else list(params or [])
    url = settings.get("navidrome_url").rstrip("/") + f"/rest/{method}"
    try:
        r = httpx.get(url, params=base + extra, headers={"User-Agent": UA}, timeout=20)
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Navidrome did not answer ({type(e).__name__})") from None
    if raw:
        if r.status_code != 200 or r.headers.get("content-type", "").startswith(("application/json", "text/xml")):
            raise HTTPException(404, "no image")
        return r
    try:
        body = r.json()["subsonic-response"]
    except (ValueError, KeyError):
        raise HTTPException(502, f"Navidrome answered {r.status_code}") from None
    if body.get("status") != "ok":
        raise HTTPException(502, f"Navidrome: {body.get('error', {}).get('message', 'error')}")
    return body


def rescan_after_save():
    """Ask Navidrome (and Jellyfin and Plex) to rescan, if connected and wanted. Never fails the save."""
    servers.rescan()
    if not (connected() and settings.get("navidrome_rescan")):
        return
    try:
        call("startScan")
    except HTTPException:
        pass


# ---------------------------------------------------------------- Skald options per playlist

def _opts_file():
    return config.DATA / "playlists.json"


def read_opts() -> dict:
    try:
        return json.loads(_opts_file().read_text())
    except (OSError, ValueError):
        return {}


def _write_opts(data: dict):
    f = _opts_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(f)


def _playlist_out(p: dict, opts: dict) -> dict:
    o = opts.get(p["id"], {})
    return {"id": p["id"], "name": p.get("name", ""), "comment": p.get("comment", ""), "songs": p.get("songCount", 0),
            "duration": p.get("duration", 0), "public": p.get("public", False), "owner": p.get("owner", ""),
            "cover": p.get("coverArt", ""), "readonly": p.get("readonly", False),
            "skald": bool(o.get("skald")), "offline": bool(o.get("offline")), "order": o.get("order")}


# ---------------------------------------------------------------- endpoints

@router.get("/api/navidrome/status")
def status():
    if not connected():
        return {"connected": False}
    body = call("ping")
    return {"connected": True, "version": body.get("serverVersion") or body.get("version", ""),
            "type": body.get("type", "")}


@router.get("/api/navidrome/cover")
def cover(id: str, size: int = 300):
    r = call("getCoverArt", {"id": id, "size": max(32, min(size, 1200))}, raw=True)
    return Response(r.content, media_type=r.headers.get("content-type", "image/jpeg"),
                    headers={"Cache-Control": "public, max-age=3600"})


def _playlists_on():
    if not settings.get("navidrome_playlists"):
        raise HTTPException(403, "editing playlists is off in Settings")


@router.get("/api/playlists")
def playlists():
    opts = read_opts()
    items = [_playlist_out(p, opts) for p in call("getPlaylists").get("playlists", {}).get("playlist", [])]
    return {"playlists": items}


@router.get("/api/playlists/{pid}")
def playlist(pid: str):
    p = call("getPlaylist", {"id": pid}).get("playlist", {})
    out = _playlist_out(p, read_opts())
    out["entries"] = [{"id": s["id"], "title": s.get("title", ""), "artist": s.get("artist", ""), "album": s.get("album", ""),
                       "duration": s.get("duration", 0), "cover": s.get("coverArt", ""), "path": s.get("path", "")}
                      for s in p.get("entry", [])]
    return out


class PlaylistCreate(BaseModel):
    name: str


@router.post("/api/playlists")
def create(req: PlaylistCreate):
    _playlists_on()
    if not req.name.strip():
        raise HTTPException(400, "a playlist needs a name")
    p = call("createPlaylist", {"name": req.name.strip()}).get("playlist", {})
    return {"id": p.get("id", "")}


class PlaylistUpdate(BaseModel):
    name: str | None = None
    comment: str | None = None
    public: bool | None = None
    songs: list[str] | None = None  # the whole list, in order (add, remove and reorder in one go)
    skald: bool | None = None
    offline: bool | None = None
    order: int | None = None


@router.post("/api/playlists/{pid}")
def update(pid: str, req: PlaylistUpdate):
    nd = {k: v for k, v in (("name", req.name), ("comment", req.comment)) if v is not None}
    if req.public is not None:
        nd["public"] = "true" if req.public else "false"
    if nd or req.songs is not None:
        _playlists_on()
    if nd:
        call("updatePlaylist", {"playlistId": pid, **nd})
    if req.songs is not None:  # createPlaylist with an id replaces its songs
        call("createPlaylist", [("playlistId", pid)] + [("songId", s) for s in req.songs])
    if req.skald is not None or req.offline is not None or req.order is not None:
        with _opts_lock:
            data = read_opts()
            o = data.setdefault(pid, {})
            for k in ("skald", "offline", "order"):
                if getattr(req, k) is not None:
                    o[k] = getattr(req, k)
            _write_opts(data)
    return playlist(pid)


@router.delete("/api/playlists/{pid}")
def delete(pid: str):
    _playlists_on()
    call("deletePlaylist", {"id": pid})
    with _opts_lock:
        data = read_opts()
        if data.pop(pid, None) is not None:
            _write_opts(data)
    return {"ok": True}


@router.get("/api/navidrome/search")
def search(q: str):
    songs = call("search3", {"query": q, "songCount": 20, "albumCount": 0, "artistCount": 0}).get("searchResult3", {}).get("song", [])
    return {"songs": [{"id": s["id"], "title": s.get("title", ""), "artist": s.get("artist", ""), "album": s.get("album", ""),
                       "duration": s.get("duration", 0), "cover": s.get("coverArt", "")} for s in songs]}


def skald_playlists() -> list:
    """Playlists Skald shows on its home screen, in their order."""
    opts = read_opts()
    if not connected() or not any(o.get("skald") for o in opts.values()):
        return []
    items = [_playlist_out(p, opts) for p in call("getPlaylists").get("playlists", {}).get("playlist", [])]
    shown = [p for p in items if p["skald"]]
    return sorted(shown, key=lambda p: (p["order"] is None, p["order"] or 0, p["name"].lower()))
