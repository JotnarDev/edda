"""Library paths: keep every request inside MUSIC_DIR, and find files by role."""
import re
from pathlib import Path

from fastapi import HTTPException

from .config import AUDIO, IMAGES, LOGO_EXT, MUSIC, TRASH
from .formats import open_file
from .text import fold


def safe(rel: str) -> Path:
    p = (MUSIC / rel).resolve()
    if p != MUSIC and MUSIC not in p.parents:
        raise HTTPException(400, "path outside the library")
    return p


def rel(p: Path) -> str:
    return str(p.relative_to(MUSIC))


def _own_audio(folder: Path):
    return sorted(f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in AUDIO)


DISC = re.compile(r"^(?:cd|dis[ck]|disco)[ _.\-]*0*(\d{1,2})(?:$|[ _.\-(\[].*)", re.I)


def disc_number(name: str) -> int | None:
    """2 for "CD2", "Disc 2" or "Disco 2 - Live"; None for any other folder name."""
    m = DISC.match(name)
    return int(m.group(1)) if m else None


def _album_tag(f: Path) -> str:
    try:
        m = open_file(f)
        return fold("; ".join((m.tags.get("album") if m is not None and m.tags is not None else None) or []))
    except Exception:
        return ""


def disc_dirs(folder: Path) -> list[Path]:
    """The CD1, CD2… subfolders that together make `folder` one album: it has no songs of its own, every subfolder
    with songs is named like a disc, and they carry the same album tag."""
    if folder == MUSIC or not folder.is_dir() or _own_audio(folder):
        return []
    discs = []
    for d in folder.iterdir():
        if d.is_dir() and d != TRASH:
            songs = _own_audio(d)
            if songs:
                if disc_number(d.name) is None:
                    return []
                discs.append((disc_number(d.name), d.name, d, songs[0]))
    if len(discs) < 2 or len({_album_tag(x[3]) for x in discs}) > 1:
        return []
    return [x[2] for x in sorted(discs)]


def audio_files(folder: Path):
    """An album's songs, disc by disc when they are in disc subfolders."""
    return _own_audio(folder) or [f for d in disc_dirs(folder) for f in _own_audio(d)]


def album_dir(f: Path) -> Path:
    """The album folder a song belongs to."""
    parent = f.parent
    if disc_number(parent.name) is not None and parent in disc_dirs(parent.parent):
        return parent.parent
    return parent


def artist_dir(name: str) -> Path:
    d = safe(name)
    if d.parent != MUSIC or not d.is_dir():
        raise HTTPException(400, "not an artist folder")
    return d


def artist_images(d: Path) -> list:
    return sorted(f for f in d.iterdir() if f.is_file() and f.suffix.lower() in IMAGES and f.stem.lower() == "artist")


def artist_logos(d: Path) -> list:
    return sorted(f for f in d.iterdir() if f.is_file() and f.suffix.lower() in LOGO_EXT and f.stem.lower() == "logo")
