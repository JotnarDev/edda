"""album.nfo and artist.nfo (the Kodi / Jellyfin format) from the tags and the artist info.

A .nfo that Edda did not write is left alone; every write can be undone from History.
"""
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from .artists import read_info
from .config import MUSIC
from .library import read_tags, track_order
from .navidrome import rescan_after_save
from .paths import audio_files, rel, safe
from .store import _lock, log_entry

router = APIRouter()
MARK = "<!-- written by Edda -->"


def _xml(root: str, fields: list) -> str:
    top = ET.Element(root)
    for name, value in fields:
        if isinstance(value, list):  # nested element
            node = ET.SubElement(top, name)
            for k, v in value:
                ET.SubElement(node, k).text = _clean(v)
        elif value:
            ET.SubElement(top, name).text = _clean(value)
    ET.indent(top)
    return f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n{MARK}\n{ET.tostring(top, encoding="unicode")}\n'


def _clean(value) -> str:
    return "".join(c for c in str(value) if c in "\t\n\r" or c >= " ")  # XML forbids the other control characters


def _split(value: str) -> list:
    return [v.strip() for v in (value or "").split(";") if v.strip()]


def album_nfo(folder: Path) -> str | None:
    tracks = sorted((read_tags(f) for f in audio_files(folder)), key=track_order)
    if not tracks:
        return None
    t = tracks[0]["tags"]
    artist = t.get("albumartist") or t.get("artist", "")
    fields = [("title", t.get("album") or folder.name), ("artist", artist), ("albumartist", artist),
              ("year", t.get("date", "")[:4]), ("releasedate", t.get("date", "") if len(t.get("date", "")) == 10 else ""),
              *(("genre", g) for g in _split(t.get("genre"))), ("label", t.get("organization")),
              ("musicbrainzalbumid", t.get("musicbrainz_albumid")),
              ("musicbrainzreleasegroupid", t.get("musicbrainz_releasegroupid")),
              *(("musicbrainzalbumartistid", i) for i in _split(t.get("musicbrainz_albumartistid")))]
    for i, track in enumerate(tracks, 1):
        length = track.get("length")
        fields.append(("track", [("position", track["tags"].get("tracknumber", "").split("/")[0] or i),
                                 ("title", track["tags"].get("title") or Path(track["file"]).stem),
                                 ("duration", f"{length // 60}:{length % 60:02d}" if length else "")]))
    return _xml("album", fields)


def artist_nfo(folder: Path, mbid: str) -> str:
    info = read_info(folder)
    born = "born" if info.get("type") == "Artist" else "formed"
    return _xml("artist", [("name", folder.name), ("musicBrainzArtistID", mbid), ("type", info.get("type")),
                           *(("genre", g.strip()) for g in (info.get("genre") or "").split(",") if g.strip()),
                           (born, info.get("started")), ("died" if born == "born" else "disbanded", info.get("ended")),
                           ("biography", info.get("summary"))])


def _write(path: Path, text: str, entry: dict) -> str:
    """Returns "written", "same" or "theirs"."""
    before = path.read_text(errors="replace") if path.exists() else None
    if before == text:
        return "same"
    if before is not None and MARK not in before:
        return "theirs"
    path.write_text(text)
    entry["nfo"].append({"path": rel(path), "before": before})
    return "written"


class NfoRequest(BaseModel):
    albums: list[str]


@router.post("/api/nfo")
def write_nfo(req: NfoRequest):
    folders = [safe(a) for a in req.albums]
    entry = {"id": uuid.uuid4().hex[:12], "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
             "album": req.albums[0] if len(req.albums) == 1 else "(several albums)", "kind": "nfo", "files": [], "nfo": []}
    counts = {"written": 0, "same": 0, "theirs": 0}
    errors, artists = [], {}
    with _lock:
        for folder in folders:
            try:
                text = album_nfo(folder)
                if text is None:
                    continue
                counts[_write(folder / "album.nfo", text, entry)] += 1
                if folder.parent != MUSIC and folder != MUSIC:
                    mbid = read_tags(audio_files(folder)[0])["tags"].get("musicbrainz_albumartistid", "")
                    artists.setdefault(folder.parent, mbid.split(";")[0].strip())
            except OSError as e:
                errors.append(f"{rel(folder)}: {e.strerror or e}")
        for folder, mbid in artists.items():
            try:
                counts[_write(folder / "artist.nfo", artist_nfo(folder, mbid), entry)] += 1
            except OSError as e:
                errors.append(f"{rel(folder)}: {e.strerror or e}")
        if entry["nfo"]:
            log_entry(entry)
    if entry["nfo"]:
        rescan_after_save()
    return {**counts, "errors": errors}
