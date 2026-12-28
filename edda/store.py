"""The write lock and the history log (DATA_DIR/history.jsonl) that undo reads.

A crash or a full disk can leave a line half written. Such a line is skipped when reading, never deleted: the
rest of the history, and undo, keep working.
"""
import json
import os
import threading

from .config import HISTORY

_lock = threading.Lock()  # one writer at a time for music files and sidecars
stopping = threading.Event()  # Edda is shutting down: long jobs end after the file they are on
_warned: set = set()  # unreadable lines already reported


def _dump(entry: dict) -> bytes:
    return json.dumps(entry, ensure_ascii=False).encode()


def _parse(line: bytes) -> dict | None:
    try:
        entry = json.loads(line)
    except ValueError:  # includes a line cut in the middle of a character
        entry = None
    if isinstance(entry, dict) and "id" in entry:
        return entry
    if line not in _warned:
        _warned.add(line)
        print(f"Edda: skipping an unreadable line of {HISTORY}", flush=True)
    return None


def _lines() -> list[bytes]:
    if not HISTORY.exists():
        return []
    return [line for line in HISTORY.read_bytes().split(b"\n") if line.strip()]


def log_entry(entry: dict):
    from .changes import record  # here: it reads files through modules that log through this one
    record(entry)
    with HISTORY.open("a+b") as h:
        if h.seek(0, os.SEEK_END):
            h.seek(-1, os.SEEK_END)
            if h.read(1) != b"\n":  # the last write was cut short: do not glue this entry to it
                h.write(b"\n")
        h.write(_dump(entry) + b"\n")
        h.flush()
        os.fsync(h.fileno())


def history_entries():
    return [e for e in map(_parse, _lines()) if e is not None]


def rewrite_history(entries: list[dict]):
    """Save changed entries. All or nothing, and unreadable lines stay as they are."""
    changed = {e["id"]: e for e in entries}
    out = []
    for line in _lines():
        e = _parse(line)
        out.append(_dump(changed[e["id"]]) if e and e["id"] in changed else line)
    tmp = HISTORY.with_suffix(".tmp")
    with tmp.open("wb") as h:
        h.write(b"".join(line + b"\n" for line in out))
        h.flush()
        os.fsync(h.fileno())
    tmp.replace(HISTORY)
