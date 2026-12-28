"""Rename and move albums and tracks from a template, with a preview first and undo afterwards.

A template turns tags into a path inside the library: "{albumartist}/{album}/[{disc}-]{track} - {title}".
Everything up to the last "/" is the album folder, the rest is the file name (the extension is kept).
A part in [brackets] disappears when any field inside it is empty. An album is a folder, so all of its
tracks must land in the same folder; the folder is moved whole (covers and other files go with it) and
each track takes its sidecars (Song.lrc, Song.es.lrc…) along.
"""
import hashlib
import os
import re
import time
import unicodedata
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import arrivals, m3u, settings
from .config import AUDIO, MUSIC
from .formats import is_lossless, open_file
from .library import _index, _index_lock, album_entry, track_order
from .navidrome import rescan_after_save
from .paths import audio_files, disc_dirs, disc_number, rel, safe
from .store import _lock, history_entries, log_entry, rewrite_history

router = APIRouter()

DEFAULT_TEMPLATE = "{albumartist}/{album}/[{disc}-]{track} - {title}"
FIELDS = ("albumartist", "artist", "album", "title", "track", "disc", "year", "originalyear", "genre", "composer",
          "discsubtitle", "releasetype", "catalognumber", "format", "quality")
_FORMATS = {"aif": "AIFF", "wv": "WavPack", "opus": "Opus"}
_BITRATES = (64, 96, 128, 160, 192, 224, 256, 320)
_FIELD = re.compile(r"\{(\w+)\}")
_BAD = re.compile(r'[<>"|?*\x00-\x1f]')
MAX_PART = 120  # characters per folder or file name
MAX_BYTES = 200  # and bytes: disks stop at 255, and the extension (".es-419.lrc") goes on top


def template() -> str:
    return settings.get("rename_template") or DEFAULT_TEMPLATE


def check_template(tpl: str) -> str:
    tpl = (tpl or "").strip().strip("/")
    if not tpl:
        raise HTTPException(400, "the template is empty")
    unknown = sorted({f for f in _FIELD.findall(tpl) if f not in FIELDS})
    if unknown:
        raise HTTPException(400, f"unknown field: {', '.join(unknown)}")
    if "/" not in tpl:
        raise HTTPException(400, "the template needs a folder: albums are folders (e.g. {albumartist}/{album}/…)")
    if not _FIELD.search(tpl.rsplit("/", 1)[1]):
        raise HTTPException(400, "the file name needs at least one field, or every track gets the same name")
    if tpl.count("[") != tpl.count("]"):
        raise HTTPException(400, "a [ has no matching ]")
    return tpl


def clean(part: str) -> str:
    """One folder or file name that every filesystem and music server accepts."""
    part = unicodedata.normalize("NFC", part).replace(":", " -")
    part = _BAD.sub("", part.replace("/", "-").replace("\\", "-"))
    part = re.sub(r"\s+", " ", part).strip().strip(".").strip()
    part = part[:MAX_PART].encode()[:MAX_BYTES].decode(errors="ignore")  # not half a character
    return part.rstrip(" .") or "_"


def _first(tags: dict, key: str) -> str:
    v = tags.get(key)
    return str(v[0]).strip() if v else ""


def _num(v: str) -> int | None:
    try:
        return int(v.split("/")[0])
    except (ValueError, AttributeError):
        return None


def _format(f: Path, info) -> str:
    ext = f.suffix.lower().lstrip(".")
    if ext == "m4a":
        return "ALAC" if getattr(info, "codec", "") == "alac" else "AAC"
    return _FORMATS.get(ext, ext.upper())


def _quality(f: Path, info) -> str:
    """"24bit 96kHz" without loss, "DSD64", or the bitrate; empty when the file does not say."""
    rate = getattr(info, "sample_rate", 0) or 0
    bits = getattr(info, "bits_per_sample", 0) or 0
    if f.suffix.lower() == ".dsf":
        return f"DSD{round(rate / 44100)}" if rate else ""
    if is_lossless(f, info):
        return " ".join(x for x in (f"{bits}bit" if bits else "", f"{rate / 1000:g}kHz" if rate else "") if x)
    if str(getattr(info, "bitrate_mode", "")).endswith("VBR"):
        return "VBR"  # its average differs on every track, and an album is one folder
    kbps = (getattr(info, "bitrate", 0) or 0) / 1000
    if not kbps:
        return ""
    near = min(_BITRATES, key=lambda b: abs(b - kbps))
    return f"{near if abs(near - kbps) <= near * 0.06 else round(kbps)}kbps"


def _release_type(tags: dict) -> str:
    kinds = [str(v).strip() for v in tags.get("musicbrainz_albumtype") or []]
    return ", ".join("EP" if k.lower() == "ep" else k[:1].upper() + k[1:] for k in kinds if k)


def track_fields(f: Path, tags: dict, multi_disc: bool, info=None) -> dict:
    track, disc = _num(_first(tags, "tracknumber")), _num(_first(tags, "discnumber"))
    artist = _first(tags, "artist")
    return {
        "albumartist": _first(tags, "albumartist") or artist,
        "artist": artist,
        "album": _first(tags, "album"),
        "title": _first(tags, "title") or f.stem,
        "track": f"{track:02d}" if track is not None else "",
        "disc": str(disc) if multi_disc and disc is not None else "",
        "year": _first(tags, "date")[:4],
        "originalyear": (_first(tags, "originaldate") or _first(tags, "date"))[:4],
        "genre": _first(tags, "genre"),
        "composer": ", ".join(str(v).strip() for v in tags.get("composer") or []),
        "discsubtitle": _first(tags, "discsubtitle"),
        "releasetype": _release_type(tags),
        "catalognumber": _first(tags, "catalognumber"),
        "format": _format(f, info),
        "quality": _quality(f, info),
    }


def render(tpl: str, values: dict) -> str:
    """Fill the template; [optional] parts with an empty field vanish, empty fields elsewhere stay empty."""
    def opt(m):
        inner = m.group(1)
        return "" if any(not values.get(k) for k in _FIELD.findall(inner)) else inner
    out = re.sub(r"\[([^\[\]]*)\]", opt, tpl)
    # values are cleaned one by one so a "/" inside a tag never makes a new folder
    out = _FIELD.sub(lambda m: (values.get(m.group(1)) or "").replace("/", "\x01").replace("\\", "\x01"), out)
    return "/".join(clean(p.replace("\x01", "-")) for p in out.split("/"))


def sidecars(f: Path, names: list[str]) -> list[str]:
    """Files that belong to one track: same name, other extension (Song.lrc, Song.es-419.lrc, Song.txt)."""
    pre = f.stem + "."
    return [n for n in names if n != f.name and n.startswith(pre) and Path(n).suffix.lower() not in AUDIO]


def _sidecars_in(f: Path, names: list[str]) -> list[str]:
    """sidecars() for names given relative to the album folder."""
    base = {os.path.basename(n): n for n in names}
    return [base[n] for n in sidecars(f, list(base))]


def _extras(discs: list[Path], folder: Path, rows: list[dict], others: list[str], taken: set) -> list[list[str]]:
    """When the songs leave a disc folder, its booklets and images go up with them, unless the name is in use there."""
    staying = {os.path.dirname(r["to"]) for r in rows}
    used = {n.casefold() for n in others if "/" not in n} | {n.casefold() for n in taken}
    moves = []
    for name in others:
        where, base = os.path.split(name)
        if where and where not in staying and base.casefold() not in used:
            moves.append([name, base])
            used.add(base.casefold())
    return moves


def plan_album(path: str, tpl: str) -> dict:
    folder = safe(path)
    if not folder.is_dir():
        raise HTTPException(404, f"folder not found: {path}")
    files = audio_files(folder)
    tags, infos = {}, {}
    for f in files:
        try:
            m = open_file(f)
            tags[f] = dict(m.tags or {}) if m is not None else {}
            infos[f] = m.info if m is not None else None
        except Exception:
            tags[f] = {}
    discs = {_num(_first(t, "discnumber")) for t in tags.values()} - {None}
    multi = len(discs) > 1
    rows, dirs = [], set()
    discs_dirs = disc_dirs(folder)
    if discs_dirs:  # the folder says the disc of a song without the tag
        for f in files:
            if _num(_first(tags[f], "discnumber")) is None:
                tags[f]["discnumber"] = [str(disc_number(f.parent.name))]
        multi = True
    order = sorted(files, key=lambda f: track_order({"tags": {k: _first(tags[f], k) for k in ("discnumber", "tracknumber")},
                                                     "name": f.name}))
    for f in order:
        target = render(tpl, track_fields(f, tags[f], multi, infos.get(f)))
        d, name = target.rsplit("/", 1)
        dirs.add(d)
        rows.append({"from": f.relative_to(folder).as_posix(), "to": name + f.suffix, "dir": d})
    out = {"album": path, "to": path, "files": [], "extras": [], "conflict": None, "changed": False}
    if not rows:
        return out
    if len(dirs) > 1:
        parents = {os.path.dirname(d) for d in dirs}
        if len(parents) == 1 and all(disc_number(os.path.basename(d)) is not None for d in dirs):
            out["to"] = parents.pop()  # the template keeps disc folders inside the album
            for r in rows:
                r["to"] = f"{os.path.basename(r.pop('dir'))}/{r['to']}"
        else:
            out["conflict"] = "tracks would go to different folders: " + ", ".join(sorted(dirs)[:3])
            out["to"] = sorted(dirs)[0]
    else:
        out["to"] = dirs.pop()
    everything = sorted(x.relative_to(folder).as_posix() for d in [folder, *discs_dirs] for x in d.iterdir() if x.is_file())
    moving = {r["from"] for r in rows}
    for r, f in zip(rows, order, strict=True):
        r.pop("dir", None)
        here, new_stem = os.path.dirname(r["from"]), os.path.splitext(r["to"])[0]
        names = [n for n in everything if os.path.dirname(n) == here]
        r["sidecars"] = [[s, new_stem + os.path.basename(s)[len(f.stem):]] for s in _sidecars_in(f, names)]
    out["files"] = [r for r in rows if r["from"] != r["to"] or any(a != b for a, b in r["sidecars"])]
    finals = [r["to"] for r in rows] + [b for r in rows for _, b in r["sidecars"]]
    own = {a for r in rows for a, _ in r["sidecars"]}
    out["extras"] = _extras(discs_dirs, folder, rows, [n for n in everything if n not in moving | own], set(finals))
    out["changed"] = bool(out["files"] or out["extras"]) or out["to"] != path
    if out["conflict"]:
        return out
    dup = sorted({n for n in finals if finals.count(n) > 1})
    if dup:
        out["conflict"] = f"two files would be called {dup[0]!r}"
        return out
    staying = set(everything) - moving - own - {a for a, _ in out["extras"]}  # these keep their names
    clash = sorted(staying & set(finals))
    if clash:
        out["conflict"] = f"{clash[0]!r} already exists in the folder"
        return out
    if out["to"] != path:
        dest = MUSIC / out["to"]
        same_dir = dest.exists() and os.path.samefile(dest, folder)  # only the case changed
        if dest.exists() and not same_dir:
            out["conflict"] = f"the folder {out['to']!r} already exists"
        elif (folder in dest.parents) or (dest in folder.parents):
            out["conflict"] = "the album folder would move inside itself"
    return out


# ------------------------------------------------------------------ applying and undoing

def _rename_all(folder: Path, pairs: list[tuple[str, str]]):
    """Rename inside one folder in two steps, so swaps (a→b, b→a) and case-only changes work."""
    tmp, done = [], []

    def move(a: Path, b: Path):
        os.rename(a, b)
        done.append((a, b))

    try:
        for i, (a, b) in enumerate(pairs):
            if a == b:
                continue
            t = folder / f".edda-{i}-{uuid.uuid4().hex[:6]}"
            move(folder / a, t)
            tmp.append((t, b))
        for t, b in tmp:
            (folder / b).parent.mkdir(parents=True, exist_ok=True)
            move(t, folder / b)
    except OSError:  # all or nothing: a song left under a temporary name would vanish from the library
        for a, b in reversed(done):
            os.rename(b, a)
        raise
    for d in {os.path.dirname(a) for a, b in pairs if a != b} - {""}:  # disc folders left empty
        try:
            (folder / d).rmdir()
        except OSError:
            pass


def _move_dir(src: Path, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and os.path.samefile(src, dest):  # case-only change on a case-insensitive disk
        t = src.with_name(f".edda-{uuid.uuid4().hex[:6]}")
        os.rename(src, t)
        src = t
    os.rename(src, dest)


ARTIST_SIDECARS = re.compile(r"^(artist|logo)\.[a-z0-9]+$|^artist\.json$", re.I)


def _tidy(old_parent: Path, new_parent: Path) -> list[list[str]]:
    """After the last album leaves an artist folder: take the artist photo, logo and info along, drop the empty folder."""
    carried = []
    if old_parent == MUSIC or not old_parent.is_dir() or old_parent == new_parent:
        return carried
    left = list(old_parent.iterdir())
    if any(x.is_dir() for x in left) or any(x.suffix.lower() in AUDIO for x in left):
        return carried
    if new_parent != MUSIC and new_parent.parent == MUSIC and old_parent.parent == MUSIC:
        for x in left:
            if ARTIST_SIDECARS.match(x.name) and not (new_parent / x.name).exists():
                os.rename(x, new_parent / x.name)
                carried.append([rel(old_parent / x.name), rel(new_parent / x.name)])
    try:
        old_parent.rmdir()  # only if nothing else is left
    except OSError:
        pass
    return carried


def _rewrite_history(mapping: dict[str, str], skip: str):
    """Older history entries keep working after a move: their paths follow the files."""
    def m(p: str) -> str:
        if p in mapping:
            return mapping[p]
        for a, b in mapping.items():
            if p.startswith(a + "/"):
                return b + p[len(a):]
        return p
    entries = history_entries()
    for e in entries:
        if e["id"] == skip or e.get("rename") or e.get("trash"):
            continue
        e["album"] = m(e["album"])
        for fe in e.get("files", []):
            fe["file"] = m(fe["file"])
        for n in e.get("nfo", []):
            n["path"] = m(n["path"])
        for fe in e.get("replaygain", []):
            fe["file"] = m(fe["file"])
        for ly in e.get("lyrics", []):
            _move_lyrics(ly, mapping, m)
    rewrite_history(entries)


def _move_lyrics(ly: dict, mapping: dict, move):
    """Point a lyrics entry at the files' new names, remembering the ones its backups are saved under."""
    old_dir, new_dir, names = ly["dir"], move(ly["dir"]), {}
    stems = {}  # the songs renamed in that folder, so a sidecar that is not on disk now follows its song too
    for a, b in mapping.items():
        if os.path.dirname(a) == old_dir and Path(a).suffix.lower() in AUDIO:
            stems[Path(a).stem] = (Path(b).stem, os.path.dirname(b))
    for name in [*ly["moved"], ly.get("written")]:
        if not name:
            continue
        target = mapping.get(f"{old_dir}/{name}")
        stem = next((s for s in sorted(stems, key=len, reverse=True) if name.startswith(s + ".")), None)
        if target:
            names[name], new_dir = os.path.basename(target), os.path.dirname(target)
        elif stem:
            names[name], new_dir = stems[stem][0] + name[len(stem):], stems[stem][1]
        else:
            names[name] = name
    saved = ly.get("bak_names", {})
    ly.setdefault("bak", hashlib.sha1(old_dir.encode()).hexdigest()[:10])
    ly["bak_names"] = {names[n]: saved.get(n, n) for n in ly["moved"]}
    ly["moved"] = [names[n] for n in ly["moved"]]
    if ly.get("written"):
        ly["written"] = names[ly["written"]]
    if "after" in ly:
        ly["after"] = {names.get(n, n): v for n, v in ly["after"].items()}
    ly["dir"] = new_dir


def _rewrite_genres(old: str, new: str):
    from .genres import _meta_lock, _write_meta, read_meta
    with _meta_lock:
        meta = read_meta()
        hit = False
        for m in meta.values():
            if isinstance(m, dict) and m.get("cover") == old:
                m["cover"] = new
                hit = True
        if hit:
            _write_meta(meta)


def _reindex(old: str, new: str | None):
    """Swap the album in the index without a full rescan."""
    with _index_lock:
        albums = [a for a in _index["albums"] if a["path"] != old and a["path"] != new]
        if new:
            folder = MUSIC / new
            aud = [f.relative_to(folder).as_posix() for f in audio_files(folder)]
            if aud:
                albums.append(album_entry(folder, aud))
                albums.sort(key=lambda a: a["path"])
        _index.update(albums=albums, when=time.time())


def _file_map(old: str, new: str, files: list[dict]) -> dict[str, str]:
    mp = {old: new} if old != new else {}
    for r in files:
        mp[f"{old}/{r['from']}"] = f"{new}/{r['to']}"
        for a, b in r["sidecars"]:
            mp[f"{old}/{a}"] = f"{new}/{b}"
    return mp


def apply_plan(p: dict, failed: list[str]) -> dict:
    """Do one album's plan (already checked). Returns the history entry; playlists not updated go to `failed`."""
    old, new = p["album"], p["to"]
    folder = safe(old)
    pairs = [(r["from"], r["to"]) for r in p["files"]] + [(a, b) for r in p["files"] for a, b in r["sidecars"]]
    pairs += [(a, b) for a, b in p["extras"]]
    lists = m3u.playlists()  # where they are before anything moves
    _rename_all(folder, pairs)
    carried = []
    if new != old:
        dest = safe(new)
        try:
            _move_dir(folder, dest)
        except OSError:
            _rename_all(folder, [(b, a) for a, b in pairs])  # put the names back before failing
            raise
        carried = _tidy(folder.parent, dest.parent)
    entry = {"id": uuid.uuid4().hex[:12], "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "album": new, "kind": "rename",
             "what": old if old != new else "", "files": [],
             "rename": {"from": old, "to": new, "pairs": pairs, "carried": carried}}
    mapping = _file_map(old, new, p["files"])
    mapping.update({f"{old}/{a}": f"{new}/{b}" for a, b in p["extras"]})
    entry["playlists"] = m3u.follow(lists, mapping, entry["id"], failed)
    log_entry(entry)
    _rewrite_history(mapping, entry["id"])
    if new != old:
        _rewrite_genres(old, new)
        arrivals.move(old, new)
    _reindex(old, new)
    return entry


def undo_rename(e: dict, failed: list[str]) -> int:
    """Put an album back where it was (called by /api/undo with the write lock held)."""
    r = e["rename"]
    old, new = r["from"], r["to"]
    folder = safe(new)
    if not folder.is_dir():
        raise HTTPException(409, f"{new!r} is no longer there: it was moved or deleted after the rename")
    ours = {b for _, b in r["pairs"]}
    taken = [a for a, b in r["pairs"] if a != b and a not in ours and (folder / a).exists()
             and not ((folder / b).exists() and os.path.samefile(folder / a, folder / b))]
    if taken:
        raise HTTPException(409, f"Not undone: {taken[0]!r} exists again, and it would be overwritten")
    added = []  # lyrics written since the rename: they go back with their song
    for a, b in r["pairs"]:
        if Path(b).suffix.lower() in AUDIO and (folder / b).is_file():
            names = sorted(x.relative_to(folder).as_posix() for x in (folder / b).parent.iterdir() if x.is_file())
            for s in _sidecars_in(folder / b, names):
                if s not in ours:
                    target = os.path.splitext(a)[0] + os.path.basename(s)[len(Path(b).stem):]
                    if (folder / target).exists():
                        raise HTTPException(409, f"Not undone: {target!r} exists again, and it would be overwritten")
                    added.append((target, s))
    pairs = [*r["pairs"], *added]
    lists = m3u.playlists()
    if new != old:
        back = safe(old)
        if back.exists() and not os.path.samefile(back, folder):
            raise HTTPException(409, f"{old!r} exists again, so the album cannot go back there")
        for a, b in r.get("carried", []):  # the artist photo/logo go back to the artist folder first
            src, dst = safe(b), safe(a)
            if src.exists() and not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.rename(src, dst)
        _move_dir(folder, back)
        _tidy(folder.parent, back.parent)
        folder = back
    _rename_all(folder, [(b, a) for a, b in pairs if (folder / b).exists()])
    mapping = {new: old} if new != old else {}
    for a, b in pairs:
        mapping[f"{new}/{b}"] = f"{old}/{a}"
    m3u.restore(lists, e.get("playlists", []), mapping, e["id"], failed)
    _rewrite_history(mapping, e["id"])
    if new != old:
        _rewrite_genres(new, old)
        arrivals.move(new, old)
    _reindex(new, old)
    return len(r["pairs"]) or 1


# ------------------------------------------------------------------ API

class PreviewRequest(BaseModel):
    albums: list[str] = []      # album folders; empty = none (the UI pages through the library)
    template: str | None = None


@router.get("/api/organize")
def organize_info():
    return {"template": template(), "default": DEFAULT_TEMPLATE, "fields": list(FIELDS),
            "locked": settings.locked("rename_template"), "albums": len(_index["albums"])}


@router.post("/api/organize/preview")
def organize_preview(req: PreviewRequest):
    tpl = check_template(req.template or template())
    plans = []
    for a in req.albums[:200]:
        try:
            plans.append(plan_album(a, tpl))
        except HTTPException as e:
            plans.append({"album": a, "to": a, "files": [], "changed": False, "conflict": e.detail})
    return {"template": tpl, "plans": plans}


@router.post("/api/organize/apply")
def organize_apply(req: PreviewRequest):
    """Re-plans each album (never trusts the preview the browser saw) and moves the ones without conflicts."""
    tpl = check_template(req.template or template())
    done, skipped, errors = [], [], []
    with _lock:
        for a in req.albums[:200]:
            try:
                p = plan_album(a, tpl)
            except HTTPException as e:
                errors.append(f"{a}: {e.detail}")
                continue
            if p["conflict"]:
                skipped.append({"album": a, "conflict": p["conflict"]})
                continue
            if not p["changed"]:
                continue
            try:
                e = apply_plan(p, errors)
                done.append({"from": a, "to": p["to"], "history_id": e["id"]})
            except OSError as ex:
                errors.append(f"{a}: {ex.strerror or ex}")
    if done:
        rescan_after_save()
    return {"done": done, "skipped": skipped, "errors": errors}
