"""Find damaged and cut-short files by decoding them, and lossless files that look made from a lossy copy.

Read only: nothing in the library is ever written. ffmpeg decodes every format; FLAC files also pass `flac -t`,
which compares the sound with the checksum stored in the file. A "suspect" is an estimate from the spectrum (it
stops dead below what the sample rate allows), never proof: listen before acting.
"""
import array
import cmath
import json
import math
import os
import shutil
import subprocess
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .config import DATA, MUSIC
from .formats import is_lossless, open_file
from .library import _index
from .paths import audio_files, rel, safe

router = APIRouter()
_job = {"running": False, "done": 0, "total": 0, "current": "", "stop": False}
_lock = threading.Lock()
TIMEOUT = 600  # seconds for one file
FFT = 4096


def available() -> bool:
    return shutil.which("ffmpeg") is not None


def _state_file() -> Path:
    return DATA / "integrity.json"


def _state() -> dict:
    try:
        return json.loads(_state_file().read_text())
    except (OSError, ValueError):
        return {}


def _save(state: dict):
    tmp = _state_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    os.replace(tmp, _state_file())


# ------------------------------------------------------------------ one file

def _run(*cmd: str) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, timeout=TIMEOUT, check=False)


def _decode(f: Path) -> tuple[int, float, str]:
    """ffmpeg's exit code, the seconds it could decode and its complaints."""
    r = _run("ffmpeg", "-nostdin", "-v", "error", "-progress", "pipe:1", "-nostats", "-i", str(f), "-map", "0:a:0",
             "-f", "null", "-")
    seconds = 0.0
    for line in r.stdout.decode(errors="replace").splitlines():
        key, _, value = line.partition("=")
        if key == "out_time_us" and value.strip().isdigit():
            seconds = int(value) / 1_000_000
    errors = r.stderr.decode(errors="replace").strip().splitlines()
    return r.returncode, seconds, errors[0][:200] if errors else ""


def _fft(x: list) -> list:
    n = len(x)
    out, j = list(x), 0
    for i in range(1, n):  # bit reversal
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            out[i], out[j] = out[j], out[i]
    size = 2
    while size <= n:
        half = size // 2
        twiddles = [cmath.exp(-2j * math.pi * k / size) for k in range(half)]
        for start in range(0, n, size):
            for k in range(half):
                a, b = out[start + k], out[start + k + half] * twiddles[k]
                out[start + k], out[start + k + half] = a + b, a - b
        size *= 2
    return out


def _spectrum(f: Path, rate: int, length: float) -> list[float]:
    """Average power of each frequency over pieces of three excerpts, at the file's own sample rate."""
    window = [0.5 - 0.5 * math.cos(2 * math.pi * i / FFT) for i in range(FFT)]
    power, pieces = [0.0] * (FFT // 2), 0
    for at in (0.2, 0.5, 0.7):
        r = _run("ffmpeg", "-nostdin", "-v", "error", "-ss", f"{length * at:.2f}", "-t", "5", "-i", str(f),
                 "-map", "0:a:0", "-ac", "1", "-f", "s16le", "-")
        samples = array.array("h")
        samples.frombytes(r.stdout[: len(r.stdout) // 2 * 2])
        step = max(FFT, (len(samples) - FFT) // 16)
        for start in range(0, len(samples) - FFT + 1, step):
            bins = _fft([samples[start + i] * window[i] for i in range(FFT)])
            for i in range(FFT // 2):
                power[i] += abs(bins[i]) ** 2
            pieces += 1
    return [p / pieces for p in power] if pieces else []


def cutoff(power: list[float], rate: int) -> int | None:
    """The frequency where the sound stops dead (30 dB down, and nothing above comes back), if it does."""
    if not power or rate < 32000:
        return None
    width = rate / FFT
    band = max(1, round(250 / width))
    levels = [10 * math.log10(sum(power[i:i + band]) / band + 1e-9) for i in range(0, len(power) - band + 1, band)]
    hz = band * width
    loudest = max(levels)
    # above this a normal master is already filtered: a CD near 21 kHz, hi-res material up to half its rate
    top = 24500 if rate >= 88200 else min(20800, rate / 2 - 1200)
    for i in range(int(10000 / hz), len(levels)):
        edge = i * hz
        if edge > top:
            break
        below = sum(levels[i - 4:i]) / 4
        above = max(levels[i + 1:], default=below)
        if below - above >= 30 and below > loudest - 70:
            return round(edge)
    return None


def check(f: Path) -> dict:
    """{"status": "ok" | "broken" | "truncated" | "glitches" | "suspect", "detail": …}"""
    try:
        m = open_file(f)
        info = m.info if m is not None else None
    except Exception:
        info = None
    declared = getattr(info, "length", 0) or 0
    code, seconds, complaint = _decode(f)
    if not seconds:
        return {"status": "broken", "detail": complaint or "no sound could be decoded"}
    guessed = f.suffix.lower() == ".mp3" and str(getattr(info, "bitrate_mode", "")).endswith("UNKNOWN")
    if declared and seconds < declared - max(0.5, declared * (0.1 if guessed else 0.02)):
        return {"status": "truncated", "detail": f"only {seconds:.0f} of {declared:.0f} seconds play"}
    if code:
        return {"status": "broken", "detail": complaint or "the decoder gave up"}
    if f.suffix.lower() == ".flac" and shutil.which("flac"):
        r = _run("flac", "-t", "-s", str(f))
        if r.returncode:
            return {"status": "broken", "detail": "the FLAC test failed: the sound does not match its checksum"}
    if complaint:
        return {"status": "glitches", "detail": complaint}
    if info is not None and is_lossless(f, info) and f.suffix.lower() != ".dsf":
        rate = getattr(info, "sample_rate", 0) or 0
        hz = cutoff(_spectrum(f, rate, seconds), rate)
        if hz:
            return {"status": "suspect", "detail": f"the sound stops at {hz / 1000:.1f} kHz, as in a lossy copy"}
    return {"status": "ok", "detail": ""}


# ------------------------------------------------------------------ the job

def songs_of(albums: list[str]) -> list[str]:
    return [rel(f) for a in albums for f in audio_files(safe(a))]


def run(files: list[str], redo: bool):
    _job.update(running=True, done=0, total=len(files), current="", stop=False)
    try:
        with _lock:
            state = {p: v for p, v in _state().items() if (MUSIC / p).is_file()}
        for n, path in enumerate(files):
            if _job["stop"]:
                break
            _job["current"] = path
            try:
                st = (MUSIC / path).stat()
                known = state.get(path)
                if redo or not known or (known["size"], known["mtime"]) != (st.st_size, st.st_mtime_ns):
                    try:
                        found = check(MUSIC / path)
                    except subprocess.TimeoutExpired:
                        found = {"status": "broken", "detail": "decoding it never ended"}
                    state[path] = {**found, "size": st.st_size, "mtime": st.st_mtime_ns}
            except OSError:
                pass  # moved or deleted while checking
            _job["done"] += 1
            if n % 20 == 19:
                with _lock:
                    _save(state)
        with _lock:
            _save(state)
    finally:
        _job.update(running=False, current="")


def suspects() -> set[str]:
    """Lossless files that look lossy, for the duplicates to rank below the real thing."""
    return {p for p, v in _state().items() if v["status"] == "suspect"}


class CheckRequest(BaseModel):
    albums: list[str] = []  # empty = the whole library
    redo: bool = False


@router.post("/api/integrity")
def start(req: CheckRequest):
    if not available():
        raise HTTPException(400, "ffmpeg is not installed")
    with _lock:
        if _job["running"]:
            raise HTTPException(409, "already running")
        files = songs_of(req.albums or [a["path"] for a in _index["albums"]])
        _job.update(running=True, done=0, total=len(files))  # before the thread: the first poll sees it
    threading.Thread(target=run, args=(files, req.redo), daemon=True).start()
    return {"ok": True}


@router.get("/api/integrity")
def status():
    problems, checked = [], 0
    for path, v in sorted(_state().items()):
        try:
            st = (MUSIC / path).stat()
        except OSError:
            continue
        if (v["size"], v["mtime"]) != (st.st_size, st.st_mtime_ns):
            continue  # changed since: not checked any more
        checked += 1
        if v["status"] != "ok":
            problems.append({"file": path, "album": os.path.dirname(path), "status": v["status"], "detail": v["detail"]})
    return {**_job, "available": available(), "checked": checked, "problems": problems}


@router.post("/api/integrity/stop")
def stop():
    _job["stop"] = True
    return {"ok": True}
