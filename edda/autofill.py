"""Fill what is empty for every artist (facts, AI summary, logo), in the background."""
import threading

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .ai import ai_enabled, ai_summary_for
from .artists import INFO_FIELDS, ArtistInfoRequest, info_payload, set_artist_info
from .config import FANART_KEY, LOGO_CANDS
from .library import _index
from .logos import logo_candidates_for, save_logo_bytes, whiten
from .musicbrainz import mb_artist
from .paths import artist_dir, artist_logos

router = APIRouter()


_auto = {"running": False, "done": 0, "total": 0, "current": "", "log": [], "stop": False}


class AutoFillRequest(BaseModel):
    facts: bool = True    # years, country, type, genre from MusicBrainz
    summary: bool = True  # AI summary
    logo: bool = True     # best transparent logo found
    names: list[str] = []  # empty = every artist folder


def autofill_run(req: AutoFillRequest):
    names = req.names or sorted({a["path"].split("/")[0] for a in _index["albums"] if "/" in a["path"]}, key=str.lower)
    _auto.update(running=True, done=0, total=len(names), log=[], stop=False)
    req.summary = req.summary and ai_enabled()  # no AI configured: fill the rest
    try:
        for name in names:
            if _auto["stop"]:
                _auto["log"].append("Stopped.")
                break
            _auto["current"] = name
            d = artist_dir(name)
            local = [a for a in _index["albums"] if a["path"].split("/")[0] == name]
            ids = [a.get("artistid") for a in local if a.get("artistid")]
            mbid = max(set(ids), key=ids.count) if ids else ""
            info = {k: v for k, v in info_payload(d).items() if k in INFO_FIELDS}
            changed, did = False, []
            try:
                if req.facts and not all(info.get(k) for k in ("started", "country", "type", "genre")):
                    f = mb_artist(name, mbid)
                    mbid = mbid or f.get("mbid", "")
                    for k in ("started", "country", "type", "genre"):
                        if not info.get(k) and f.get(k):
                            info[k] = f[k]
                            changed = True
                    if f.get("started") and not info.get("ended") and not info.get("active"):
                        info["active"], info["ended"] = f["active"], f["ended"]
                        changed = True
                    if changed:
                        did.append("facts")
                if req.summary and not info.get("summary"):
                    try:  # free tiers run out now and then: keep the facts and the logo anyway
                        info["summary"] = ai_summary_for(name, mbid)["summary"]
                        changed = True
                        did.append("summary")
                    except HTTPException as e:
                        did.append(f"no summary ({e.detail})")
                if changed:
                    set_artist_info(ArtistInfoRequest(name=name, **info))
                if req.logo and not artist_logos(d):
                    best = next((c for c in logo_candidates_for(name, mbid) if c["ok"]), None)
                    if best:
                        png = (LOGO_CANDS / f"{best['id']}.png").read_bytes()
                        save_logo_bytes(name, whiten(png) if best["white"] else png, ".png")
                        did.append(f"logo ({best['source']}{', made white' if best['white'] else ''})")
                    else:
                        did.append("no usable logo found")
                _auto["log"].append(f"{name}: {', '.join(did) if did else 'already complete'}")
            except HTTPException as e:
                _auto["log"].append(f"{name}: {e.detail}")
            except Exception as e:
                _auto["log"].append(f"{name}: error {e}")
            _auto["done"] += 1
    finally:
        _auto.update(running=False, current="")


@router.post("/api/artists/autofill")
def artists_autofill(req: AutoFillRequest):
    if _auto["running"]:
        raise HTTPException(409, "already running")
    threading.Thread(target=autofill_run, args=(req,), daemon=True).start()
    return {"ok": True}


@router.get("/api/artists/autofill")
def artists_autofill_status():
    return {**_auto, "log": _auto["log"][-300:], "ai": ai_enabled(), "fanart": bool(FANART_KEY)}


@router.post("/api/artists/autofill/stop")
def artists_autofill_stop():
    _auto["stop"] = True
    return {"ok": True}
