"""Real sound, made on the spot with ffmpeg: the silent fixtures have no spectrum and no fingerprint."""
import shutil
import subprocess

import pytest

from conftest import MUSIC
from edda.formats import open_file

needs_tools = pytest.mark.skipif(not all(shutil.which(x) for x in ("ffmpeg", "flac", "fpcalc")),
                                 reason="needs ffmpeg, flac and fpcalc")
NOISE = "anoisesrc=r=44100:a=0.3:d={seconds}:seed=7"


def melody(speed: int, seconds: int = 20) -> str:
    """A different speed gives a different tune."""
    return (f"aevalsrc='0.4*sin(2*PI*t*220*pow(2\\,floor(mod(t*{speed}\\,12))/12))"
            f"+0.2*sin(2*PI*t*(330+110*floor(mod(t*{speed}/2\\,5))))':s=44100:d={seconds}")


def make(path: str, source: str, *options: str, **tags):
    f = MUSIC / path
    f.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", source, *options, str(f)], check=True)
    if tags:
        set_tags(path, **tags)
    return f


def convert(source, path: str, *options: str, **tags):
    f = MUSIC / path
    f.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(source), *options, str(f)], check=True)
    if tags:
        set_tags(path, **tags)
    return f


def set_tags(path: str, **tags):
    from edda import tags as tagio
    m = open_file(MUSIC / path)
    if m.tags is None:
        m.add_tags()
    for k, v in tags.items():
        m.tags[k] = v
    tagio.save(m, MUSIC / path)
