"""The FastAPI app: every feature's router, the background indexer, and the web UI."""
import json
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import (
    __version__,
    acoustid,
    ai,
    arrivals,
    artists,
    audio,
    auth,
    autofill,
    backup,
    batch,
    config,
    covers,
    dashboard,
    digital,
    duplicates,
    genres,
    headers,
    history,
    historydetail,
    integrity,
    library,
    limits,
    logos,
    lyrics,
    musicbrainz,
    navidrome,
    nfo,
    notify,
    organize,
    replaygain,
    schedule,
    servers,
    settings,
    skald,
    songs,
    store,
    tracks,
    translation,
    writing,
)
from .config import DATA
from .library import _index, build_index, watch_library

STATIC = Path(__file__).resolve().parent.parent / "static"
SHUTDOWN_WAIT = 25  # seconds; the compose file gives 30 before Docker kills the container


def startup():
    DATA.mkdir(parents=True, exist_ok=True)
    auth.setup()
    cache = DATA / "index.json"
    if cache.exists():
        try:
            _index.update(albums=json.loads(cache.read_text()), ready=True)
        except ValueError:
            pass
    threading.Thread(target=build_index, daemon=True).start()
    threading.Thread(target=watch_library, daemon=True).start()
    schedule.start()


def finish_writes(timeout: float = SHUTDOWN_WAIT) -> bool:
    """Before the process ends: stop the background jobs, give them time to log what they wrote (undo needs it)
    and keep the write lock, so no file is left half written. False when time ran out."""
    deadline = time.monotonic() + timeout
    store.stopping.set()
    jobs = (autofill._auto, arrivals._job, translation._tr, replaygain._job, integrity._job, songs._job)
    for job in jobs:
        job["stop"] = True
    while any(job["running"] for job in jobs) and time.monotonic() < deadline:
        time.sleep(0.1)
    return store._lock.acquire(timeout=max(0.0, deadline - time.monotonic()))


@asynccontextmanager
async def lifespan(_app):
    store.stopping.clear()
    startup()
    yield
    if not finish_writes():
        print("Edda: stopping with a write still in progress", flush=True)


# no /docs or /openapi.json: they would list every endpoint to anyone who reaches the port
app = FastAPI(title="Edda", version=__version__, docs_url=None, redoc_url=None, openapi_url=None,
              lifespan=lifespan)
app.add_middleware(limits.BodyLimit)  # added first: innermost, so the login check still comes before it
app.middleware("http")(auth.guard)
app.middleware("http")(headers.add_headers)  # added last, so it also covers what the guard answers
for module in (auth, library, covers, writing, history, historydetail, artists, lyrics, logos, skald, musicbrainz, ai, autofill,
               translation, dashboard, genres, navidrome, settings, organize, batch, arrivals,
               duplicates, replaygain, acoustid, notify, servers, nfo, backup, digital, audio, integrity, songs, tracks):
    app.include_router(module.router)


@app.get("/api/config")
def ui_config():
    """What the interface shows or hides: optional services and integrations."""
    return {"version": __version__, "ai": ai.ai_enabled(), "aiProvider": config.AI_PROVIDER, "aiModel": config.AI_MODEL,
            "translateTo": config.TRANSLATE_TO, "translateFile": lyrics.translation_lang(), "skald": config.SKALD, "digitalCovers": config.DIGITAL_COVERS,
            "fanart": bool(config.FANART_KEY), "readOnly": config.READ_ONLY,
            "navidrome": navidrome.connected(), "authMode": config.AUTH_MODE, "apiToken": bool(config.API_TOKEN), "build": config.BUILD,
            "replaygain": replaygain.available(), "acoustid": acoustid.available(),
            "integrity": integrity.available(), "fingerprints": songs.available(),
            "lidarr": bool(settings.get("lidarr_url") and settings.get("lidarr_key"))}


@app.get("/healthz")
def healthz():
    return {"ok": True, "index_ready": _index["ready"]}


NOT_BUILT = """<!doctype html><html lang="en"><meta charset="utf-8"><title>Edda</title>
<body style="font-family:system-ui;background:#121318;color:#E3E1E9;padding:48px"><h1>Edda</h1>
<p>The web interface is not built yet. Run <code>npm ci &amp;&amp; npm run build</code> in <code>web/</code>,
or use the Docker image, which builds it for you. The API is running.</p></body></html>"""

if (STATIC / "index.html").exists():  # built by `npm run build` in web/ (the Docker image does it)
    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
else:
    @app.get("/", response_class=HTMLResponse)
    @app.get("/index.html", response_class=HTMLResponse)
    @app.get("/login.html", response_class=HTMLResponse)
    def not_built():
        return NOT_BUILT
