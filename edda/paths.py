"""Library paths: keep every request inside MUSIC_DIR, and find files by role."""
from pathlib import Path

from fastapi import HTTPException

from .config import AUDIO, IMAGES, LOGO_EXT, MUSIC


def safe(rel: str) -> Path:
    p = (MUSIC / rel).resolve()
    if p != MUSIC and MUSIC not in p.parents:
        raise HTTPException(400, "path outside the library")
    return p


def rel(p: Path) -> str:
    return str(p.relative_to(MUSIC))


def audio_files(folder: Path):
    return sorted(f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in AUDIO)


def artist_dir(name: str) -> Path:
    d = safe(name)
    if d.parent != MUSIC or not d.is_dir():
        raise HTTPException(400, "not an artist folder")
    return d


def artist_images(d: Path) -> list:
    return sorted(f for f in d.iterdir() if f.is_file() and f.suffix.lower() in IMAGES and f.stem.lower() == "artist")


def artist_logos(d: Path) -> list:
    return sorted(f for f in d.iterdir() if f.is_file() and f.suffix.lower() in LOGO_EXT and f.stem.lower() == "logo")
