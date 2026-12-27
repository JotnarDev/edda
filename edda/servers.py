"""Other servers: Jellyfin and Plex rescan after a save, and Lidarr fetches albums that are missing."""
import threading

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import settings
from .config import UA

router = APIRouter()


def _call(name: str, method: str, path: str, **kw):
    """One request to a configured server. name: jellyfin, plex or lidarr."""
    url, key = settings.get(f"{name}_url"), settings.get("plex_token" if name == "plex" else f"{name}_key")
    label = name.title()
    if not (url and key):
        raise HTTPException(400, f"{label} is not connected: add it in Settings")
    auth = {"jellyfin": {"Authorization": f'MediaBrowser Token="{key}"'},
            "plex": {"X-Plex-Token": key}, "lidarr": {"X-Api-Key": key}}[name]
    try:
        r = httpx.request(method, url.rstrip("/") + path, headers={"User-Agent": UA, "Accept": "application/json", **auth},
                          timeout=20, **kw)
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise HTTPException(502, f"{label} did not answer ({type(e).__name__})") from None
    if r.status_code >= 300:
        try:  # Lidarr explains a refused request
            why = "; ".join(x["errorMessage"] for x in r.json())
        except (ValueError, KeyError, TypeError):
            why = ""
        raise HTTPException(502, f"{label} answered {r.status_code}" + (f": {why}" if why else ""))
    try:
        return r.json()
    except ValueError:
        return None


def _plex_music() -> list:
    found = _call("plex", "GET", "/library/sections") or {}
    return [d["key"] for d in found.get("MediaContainer", {}).get("Directory", []) if d.get("type") == "artist"]


def _refresh():
    for name, ask in (("jellyfin", lambda: _call("jellyfin", "POST", "/Library/Refresh")),
                      ("plex", lambda: [_call("plex", "GET", f"/library/sections/{k}/refresh") for k in _plex_music()])):
        if settings.get(f"{name}_url"):
            try:
                ask()
            except Exception as e:  # never fails the save
                print(f"Edda: {name} was not asked to rescan: {getattr(e, 'detail', None) or e}", flush=True)


def rescan():
    """Ask Jellyfin and Plex to rescan, without making the save wait for them."""
    if settings.get("jellyfin_url") or settings.get("plex_url"):
        threading.Thread(target=_refresh, daemon=True).start()


@router.get("/api/servers/{name}/test")
def test(name: str):
    if name == "jellyfin":
        return {"detail": (_call(name, "GET", "/System/Info") or {}).get("Version", "")}
    if name == "plex":
        return {"detail": f"{len(_plex_music())}"}
    if name == "lidarr":
        return {"detail": (_call(name, "GET", "/api/v1/system/status") or {}).get("version", "")}
    raise HTTPException(404, "unknown server")


class LidarrAlbum(BaseModel):
    release_group: str
    artist: str  # MusicBrainz artist ID


@router.post("/api/lidarr/album")
def lidarr_album(req: LidarrAlbum):
    """Monitor one album in Lidarr and search for it, adding it (and its artist) if Lidarr lacks it."""
    found = _call("lidarr", "GET", "/api/v1/album", params={"foreignAlbumId": req.release_group})
    if found:
        ids = [found[0]["id"]]
        _call("lidarr", "PUT", "/api/v1/album/monitor", json={"albumIds": ids, "monitored": True})
        _call("lidarr", "POST", "/api/v1/command", json={"name": "AlbumSearch", "albumIds": ids})
        return {"added": False}
    roots = [r for r in _call("lidarr", "GET", "/api/v1/rootfolder") or [] if r.get("accessible", True)]
    if not roots:
        raise HTTPException(502, "Lidarr has no usable root folder")
    root = roots[0]
    _call("lidarr", "POST", "/api/v1/album", json={
        "foreignAlbumId": req.release_group, "monitored": True, "addOptions": {"searchForNewAlbum": True},
        "artist": {"foreignArtistId": req.artist, "monitored": True, "rootFolderPath": root["path"],
                   "qualityProfileId": root["defaultQualityProfileId"],
                   "metadataProfileId": root["defaultMetadataProfileId"],
                   # only this album: not the artist's whole discography
                   # "unknown" with a list monitors just those; "none" would leave the artist unmonitored
                   "monitorNewItems": "none",
                   "addOptions": {"monitor": "unknown", "albumsToMonitor": [req.release_group],
                                  "searchForMissingAlbums": False}},
    })
    return {"added": True}
