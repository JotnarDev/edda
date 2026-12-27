"""AcoustID: find the MusicBrainz release of an album from how its songs sound (for files with poor tags).

fpcalc (Chromaprint) makes a fingerprint of each file; only that and the length are sent to acoustid.org, and only
when someone presses the button. The answer has the same shape as the MusicBrainz search.
"""
import json
import shutil
import subprocess
import time

import httpx
from fastapi import APIRouter, HTTPException

from . import config
from .paths import audio_files, safe

router = APIRouter()
URL = "https://api.acoustid.org/v2/lookup"
MAX_TRACKS = 40


def available() -> bool:
    return bool(config.ACOUSTID_KEY) and shutil.which("fpcalc") is not None


def fingerprint(f) -> dict | None:
    r = subprocess.run(["fpcalc", "-json", str(f)], capture_output=True, text=True, errors="replace", timeout=120)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def lookup(print_: dict) -> list:
    headers = {"User-Agent": config.UA, "Acoustid-App-Key": config.ACOUSTID_KEY}
    if config.ACOUSTID_USER_KEY:
        headers["Acoustid-User-Key"] = config.ACOUSTID_USER_KEY
    try:
        r = httpx.post(URL, headers=headers, timeout=30, data={
            "format": "json", "meta": "recordings releases releasegroups",
            "duration": str(int(print_["duration"])), "fingerprint": print_["fingerprint"]})
        body = r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise HTTPException(503, "AcoustID is not available, try again later") from e
    if r.status_code == 429:
        raise HTTPException(503, "AcoustID is busy, try again in a few seconds")
    if body.get("status") != "ok":
        raise HTTPException(502, f"AcoustID: {(body.get('error') or {}).get('message', 'unknown error')}")
    return body.get("results") or []


def _releases(recording: dict):
    """(release, release group) pairs, wherever the answer put the releases."""
    for group in recording.get("releasegroups") or []:
        for release in group.get("releases") or []:
            yield release, group
    for release in recording.get("releases") or []:
        yield release, {}


def _date(value) -> str:
    if not isinstance(value, dict):
        return value or ""
    return "-".join(f"{value[k]:02d}" for k in ("year", "month", "day") if value.get(k))


@router.get("/api/acoustid")
def identify(album: str):
    if not available():
        raise HTTPException(400, "AcoustID is not set up (ACOUSTID_API_KEY)")
    files = audio_files(safe(album))[:MAX_TRACKS]
    found: dict = {}  # release id -> what is known about it, and which files are on it
    for i, f in enumerate(files):
        print_ = fingerprint(f)
        if not print_:
            continue
        if i:
            time.sleep(0.35)  # AcoustID allows 3 requests per second
        for result in lookup(print_):
            if result.get("score", 0) < 0.5:
                continue
            for recording in result.get("recordings") or []:
                for release, group in _releases(recording):
                    if not release.get("id"):
                        continue
                    info = found.setdefault(release["id"], {"release": release, "group": group,
                                                            "recording": recording, "files": set()})
                    info["files"].add(i)
    out = []
    for rid, info in found.items():
        release, group = info["release"], info["group"]
        artists = release.get("artists") or group.get("artists") or info["recording"].get("artists") or []
        n = release.get("track_count") or 0
        out.append({
            "id": rid, "title": release.get("title") or group.get("title", ""),
            "artist": "".join(a.get("name", "") + a.get("joinphrase", "") for a in artists),
            "date": _date(release.get("date")), "country": release.get("country", ""), "tracks": n,
            "format": ", ".join(sorted({m.get("format", "?") for m in release.get("mediums") or []})),
            "type": group.get("type", ""), "status": "", "label": "",
            "score": round(100 * len(info["files"]) / len(files)), "same_count": n == len(files),
            "recognized": len(info["files"]),
        })
    out.sort(key=lambda x: (-x["recognized"], not x["same_count"], x["type"] != "Album", x["date"] or "9999"))
    return out[:15]
