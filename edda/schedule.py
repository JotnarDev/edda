"""Process new arrivals every day at a chosen time, then say how it went.

Only albums that arrive after the schedule is switched on are touched: turning it on never rewrites older ones.
State in DATA_DIR/schedule.json.
"""
import json
import threading
import time

from . import arrivals, config, settings
from .library import _index
from .notify import send_later
from .store import stopping

PENDING = ("not matched", "still no cover", "error", "not moved", "could not be written")


def _file():
    return config.DATA / "schedule.json"


def _read() -> dict:
    try:
        return json.loads(_file().read_text())
    except (OSError, ValueError):
        return {}


def _write(data: dict):
    tmp = _file().with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(_file())


def tick(now: float | None = None) -> list[str]:
    """Run today's processing if it is time. Returns the albums it processed."""
    now = now or time.time()
    at = settings.get("process_at")
    state = _read()
    if not at or config.READ_ONLY:
        if state:
            _file().unlink(missing_ok=True)
        return []
    today, clock = time.strftime("%Y-%m-%d", time.localtime(now)), time.strftime("%H:%M", time.localtime(now))
    if state.get("at") != at:  # just switched on, or moved: a time already past today waits for tomorrow
        _write({"at": at, "since": state.get("since", int(now)), "last": today if clock >= at else ""})
        return []
    if clock < at or state.get("last") == today or arrivals._job["running"] or not _index["ready"]:
        return []
    seen = arrivals._read()
    albums = [a["path"] for a in _index["albums"]
              if (d := seen.get(a["path"])) and d["seen"] >= state["since"] and not d.get("processed") and not d.get("done")]
    _write({**state, "last": today})
    if albums:
        arrivals._job["running"] = True  # claimed before anyone else starts it
        arrivals.run(albums, settings.get("process_organize"))
        results = arrivals._job["results"]
        pending = sum(1 for did in results.values() if any(p in line for line in did for p in PENDING))
        send_later("processed", n=len(results), pending=pending)
    return albums


def _loop():
    while not stopping.wait(30):
        try:
            tick()
        except Exception as e:  # keep going whatever happens
            print("Edda: scheduled processing failed:", e, flush=True)


def start():
    threading.Thread(target=_loop, daemon=True).start()
