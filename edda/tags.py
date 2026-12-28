"""How tag values are read and written: several values stay several values, and MP3 files keep their ID3 version."""

from mutagen.easyid3 import EasyID3
from mutagen.easymp4 import EasyMP4Tags
from mutagen.id3 import ID3, ID3NoHeaderError

from .formats import raw_id3

# Fields that may hold several values. In the interface and the API they are one text joined with "; ";
# every other field is kept whole, semicolons and all.
MULTI = {
    "genre", "artist", "albumartist", "artistsort", "albumartistsort", "organization", "catalognumber",
    "releasecountry", "media", "musicbrainz_albumtype", "musicbrainz_artistid", "musicbrainz_albumartistid",
}


def join(values: list[str]) -> str:
    return "; ".join(values)


def split(field: str, text: str) -> list[str]:
    text = (text or "").strip()
    if field in MULTI:
        return [v.strip() for v in text.split(";") if v.strip()]
    return [text] if text else []


def values(m, field: str) -> list[str]:
    """The values a file holds for a field, as a list (empty when it has none)."""
    return [str(v) for v in (m.tags.get(field) or [])]


def put(m, field: str, new: list[str]):
    if new:
        m.tags[field] = new
    elif field in m.tags:
        del m.tags[field]


def restore(m, before: dict):
    """Write back what a history entry saved: lists, or the joined text older versions saved."""
    for field, old in before.items():
        if isinstance(old, str):  # entries from 0.1.0: only genre and artist were ever split again
            old = [v.strip() for v in old.split(";")] if old and field in ("genre", "artist") else [old] if old else []
        put(m, field, old)


# ------------------------------------------------------------------ ID3 versions

# Frames ID3v2.3 does not define but that taggers write there anyway; mutagen would delete them when converting.
_NEWER = ("ASPI", "EQU2", "RVA2", "SEEK", "SIGN", "TDEN", "TDRL", "TDTG", "TMCL", "TMOO", "TPRO",
          "TSOA", "TSOP", "TSOT", "TSST")
_OLDER = ("RVAD", "EQUA", "TRDA", "TSIZ")  # v2.3 frames mutagen drops while reading


def _fits_v23(frame) -> bool:
    """Whether TYER/TDAT/TIME (or TORY, a year alone) can hold this date without cutting it."""
    if len(frame.text) != 1:
        return False
    d = frame.text[0]
    if frame.FrameID == "TDOR":
        return not d.month
    return not (d.month and not d.day) and d.second in (None, 0) and not (d.hour is not None and d.minute is None)


def save_id3(id3: ID3, f):
    """Save in the version the file already has: a v2.3 tag is not turned into v2.4."""
    if id3.version[0] != 2 or id3.version[1] >= 4:  # v2.4, or no ID3v2 yet
        id3.save(f)
        return
    keep = [fr for fr in id3.values() if fr.FrameID in _NEWER]
    keep += [fr for fr in id3.values() if fr.FrameID in ("TDRC", "TDOR") and not _fits_v23(fr)]
    try:
        stored = raw_id3(f)
    except ID3NoHeaderError:
        stored = None
    keep += [fr for fr in (stored or {}).values() if fr.FrameID in _OLDER]
    id3.delall("TMCL")  # or it would be merged into IPLS with the other credits
    id3.update_to_v23()
    for frame in keep:
        id3.add(frame)
    id3.save(f, v2_version=3, v23_sep=None)  # None: several values stay apart (null separated)


def save(m, f):
    """m.save() for a file opened with open_file(f)."""
    if isinstance(m.tags, EasyID3):
        save_id3(m.tags._EasyID3__id3, f)
    else:
        m.save()


# ------------------------------------------------------------------ keys mutagen's easy interfaces lack

def _mp4_compilation():
    """MP4 keeps it as a yes/no atom."""
    def get(tags, key):
        return ["1"] if tags["cpil"] else ["0"]

    def put(tags, key, value):
        tags["cpil"] = str(value[0] if isinstance(value, list) else value).strip() in ("1", "true", "yes")

    def delete(tags, key):
        del tags["cpil"]

    EasyMP4Tags.RegisterKey("compilation", get, put, delete)


_mp4_compilation()
for _key, _name in (("originaldate", "originaldate"), ("organization", "LABEL"), ("catalognumber", "CATALOGNUMBER"),
                    ("media", "MEDIA"), ("discsubtitle", "DISCSUBTITLE"),
                    ("musicbrainz_releasegroupid", "MusicBrainz Release Group Id"),
                    ("musicbrainz_releasetrackid", "MusicBrainz Release Track Id")):
    EasyMP4Tags.RegisterFreeformKey(_key, _name)
