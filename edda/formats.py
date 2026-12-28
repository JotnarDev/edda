"""One way to open any song: open_file(f).tags takes Edda's field names whatever the format calls them.

MP3, FLAC, M4A, Ogg and Opus: mutagen's "easy" interface. WAV, AIFF and DSF carry an ID3 tag, seen through the same
easy interface as MP3; a WAV without one may still have the older RIFF INFO list.
WavPack and Monkey's Audio (APEv2) and WMA (ASF) get the names MusicBrainz Picard writes.
"""
import re
from collections.abc import MutableMapping
from pathlib import Path

import mutagen
from mutagen.aiff import AIFF
from mutagen.asf import ASF, ASFDWordAttribute
from mutagen.dsf import DSF
from mutagen.easyid3 import EasyID3
from mutagen.easymp4 import EasyMP4Tags
from mutagen.flac import FLAC
from mutagen.id3 import COMM, ID3, POPM, TMCL, ID3NoHeaderError
from mutagen.monkeysaudio import MonkeysAudio
from mutagen.mp4 import MP4FreeForm
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis
from mutagen.wave import WAVE
from mutagen.wavpack import WavPack

CHUNKED = {".wav": WAVE, ".aiff": AIFF, ".aif": AIFF, ".dsf": DSF}  # an ID3 tag inside the file
ID3_FILES = (".mp3", *CHUNKED)

# field: (APEv2 name, ASF name)
_NAMES = {
    "album": ("Album", "WM/AlbumTitle"), "albumartist": ("Album Artist", "WM/AlbumArtist"), "date": ("Year", "WM/Year"),
    "originaldate": ("originaldate", "WM/OriginalReleaseTime"), "genre": ("Genre", "WM/Genre"),
    "compilation": ("Compilation", "WM/IsCompilation"),
    "musicbrainz_albumtype": ("MUSICBRAINZ_ALBUMTYPE", "MusicBrainz/Album Type"),
    "organization": ("Label", "WM/Publisher"), "catalognumber": ("CatalogNumber", "WM/CatalogNo"),
    "releasecountry": ("RELEASECOUNTRY", "MusicBrainz/Album Release Country"), "media": ("Media", "WM/Media"),
    "albumartistsort": ("ALBUMARTISTSORT", "WM/AlbumArtistSortOrder"), "albumsort": ("ALBUMSORT", "WM/AlbumSortOrder"),
    "musicbrainz_albumid": ("MUSICBRAINZ_ALBUMID", "MusicBrainz/Album Id"),
    "musicbrainz_releasegroupid": ("MUSICBRAINZ_RELEASEGROUPID", "MusicBrainz/Release Group Id"),
    "musicbrainz_albumartistid": ("MUSICBRAINZ_ALBUMARTISTID", "MusicBrainz/Album Artist Id"),
    "tracknumber": ("Track", "WM/TrackNumber"), "discnumber": ("Disc", "WM/PartOfSet"), "title": ("Title", "Title"),
    "artist": ("Artist", "Author"), "artistsort": ("ARTISTSORT", "WM/ArtistSortOrder"),
    "titlesort": ("TITLESORT", "WM/TitleSortOrder"), "discsubtitle": ("DiscSubtitle", "WM/SetSubTitle"),
    "musicbrainz_trackid": ("MUSICBRAINZ_TRACKID", "MusicBrainz/Track Id"),
    "musicbrainz_releasetrackid": ("MUSICBRAINZ_RELEASETRACKID", "MusicBrainz/Release Track Id"),
    "musicbrainz_artistid": ("MUSICBRAINZ_ARTISTID", "MusicBrainz/Artist Id"),
    "composer": ("Composer", "WM/Composer"), "conductor": ("Conductor", "WM/Conductor"),
    "performer": ("Performer", "Performer"), "comment": ("Comment", "Description"), "isrc": ("ISRC", "WM/ISRC"),
    "bpm": ("BPM", "WM/BeatsPerMinute"), "rating": ("Rating", "WM/SharedUserRating"),
}
APE = {field: ape for field, (ape, _) in _NAMES.items()}
WMA = {field: asf for field, (_, asf) in _NAMES.items()}
VORBIS = {field: field for field in _NAMES}
MAPPED = {".wv": (WavPack, APE), ".ape": (MonkeysAudio, APE), ".wma": (ASF, WMA),
          ".flac": (FLAC, VORBIS), ".ogg": (OggVorbis, VORBIS), ".opus": (OggOpus, VORBIS)}

# ------------------------------------------------------------------ ratings

# A rating is "1" to "5" stars. Each format stores its own numbers; a value between them, set by another program,
# reads as "3 (150)" so that saving it again (or undoing) puts back exactly that number.
POPM_STARS = (1, 64, 128, 196, 255)  # MP3 and the other ID3 files (the Windows convention)
PERCENT_STARS = (20, 40, 60, 80, 100)  # Vorbis comments, APEv2, MP4
WMA_STARS = (1, 25, 50, 75, 99)
_RATING = re.compile(r"^\s*([1-5])(?:\s*\((\d{1,3})\))?\s*$")


def rating_text(raw, scale: tuple) -> str:
    try:
        raw = int(str(raw).strip())
    except ValueError:
        return str(raw)
    if raw <= 0:
        return ""
    stars = min(range(5), key=lambda i: abs(scale[i] - raw)) + 1
    return str(stars) if raw in scale else f"{stars} ({raw})"


def rating_number(value, scale: tuple) -> int:
    m = _RATING.match(str(value[0] if isinstance(value, list) else value))
    if not m:
        raise ValueError("the rating must be 1 to 5")
    return int(m.group(2)) if m.group(2) else scale[int(m.group(1)) - 1]


class _Keys(MutableMapping):
    """A file's own tags under Edda's field names, values as lists."""

    def __init__(self, tags, names: dict):
        self.raw, self.names = tags, names

    def __getitem__(self, field):
        value = self.raw[self.names[field]]
        if isinstance(value, list):  # Vorbis and ASF: one entry per value
            values = [str(v) for v in value]
        else:
            values = str(value).split("\0")  # APEv2: null separated
        if field == "rating":
            values = [x for x in (rating_text(values[0], self._scale()),) if x]
            if not values:
                raise KeyError(field)
        return values

    def __setitem__(self, field, value):
        value = [value] if isinstance(value, str) else list(value)
        if field == "rating":
            number = rating_number(value, self._scale())
            value = [ASFDWordAttribute(number)] if self.names is WMA else [str(number)]
        self.raw[self.names[field]] = value

    def _scale(self) -> tuple:
        return WMA_STARS if self.names is WMA else PERCENT_STARS

    def __delitem__(self, field):
        del self.raw[self.names[field]]

    def __iter__(self):
        return (field for field, name in self.names.items() if name in self.raw)

    def __len__(self):
        return sum(1 for _ in self)


class _Mapped:
    def __init__(self, audio, names: dict):
        self.audio, self.names, self.info = audio, names, audio.info
        self.tags = None if audio.tags is None else _Keys(audio.tags, names)

    def add_tags(self):
        self.audio.add_tags()
        self.tags = _Keys(self.audio.tags, self.names)

    def save(self):
        self.audio.save()


def _easy(id3: ID3) -> EasyID3:
    easy = EasyID3()
    easy._EasyID3__id3 = id3
    return easy


# ------------------------------------------------------------------ RIFF INFO, the old tags of WAV files

_INFO = {b"INAM": "title", b"IART": "artist", b"IPRD": "album", b"ICRD": "date", b"IGNR": "genre",
         b"ICMT": "comment", b"IPRT": "tracknumber", b"ITRK": "tracknumber", b"IMUS": "composer"}


def _text(raw: bytes) -> str:
    raw = raw.split(b"\0")[0]
    try:
        return raw.decode("utf-8").strip()
    except UnicodeDecodeError:  # no encoding is declared: what is not UTF-8 is almost always Windows
        return raw.decode("cp1252", errors="replace").strip()


def riff_info(f) -> dict:
    """field -> text, from the LIST INFO chunk. The sound is skipped over, never read."""
    found = {}
    with open(f, "rb") as h:
        head = h.read(12)
        if head[:4] != b"RIFF" or head[8:] != b"WAVE":
            return found
        while len(chunk := h.read(8)) == 8:
            size = int.from_bytes(chunk[4:], "little")
            after = h.tell() + size + size % 2  # chunks start on even bytes
            if chunk[:4] == b"LIST" and h.read(4) == b"INFO":
                data, at = h.read(min(max(size - 4, 0), 1_000_000)), 0
                while at + 8 <= len(data):
                    key, length = data[at:at + 4], int.from_bytes(data[at + 4:at + 8], "little")
                    value = _text(data[at + 8:at + 8 + length])
                    if key in _INFO and value:
                        found.setdefault(_INFO[key], value)
                    at += 8 + length + length % 2
            h.seek(after)
    return found


def _add_id3(audio, f) -> None:
    """A new ID3 tag, starting from what INFO says: it is what gets read from now on, so nothing may be left behind."""
    audio.add_tags()
    if Path(f).suffix.lower() == ".wav":
        easy = _easy(audio.tags)
        for field, text in riff_info(f).items():
            several = field in ("artist", "genre", "composer")
            easy[field] = [v.strip() for v in text.split(";") if v.strip()] if several else [text]


class _Chunked:
    def __init__(self, audio, f):
        self.audio, self.info = audio, audio.info
        if audio.tags is None and Path(f).suffix.lower() == ".wav" and riff_info(f):
            _add_id3(audio, f)  # in memory only: the file changes when something is saved
        self.tags = None if audio.tags is None else _easy(audio.tags)

    def add_tags(self):
        self.audio.add_tags()
        self.tags = _easy(self.audio.tags)


def open_file(f):
    """Like mutagen.File(f, easy=True): None for something that is not a song; raises for a damaged one."""
    ext = Path(f).suffix.lower()
    if ext in CHUNKED:
        return _Chunked(CHUNKED[ext](f), f)
    if ext in MAPPED:
        cls, names = MAPPED[ext]
        return _Mapped(cls(f), names)
    return mutagen.File(f, easy=True)


LOSSLESS = {".flac", ".wav", ".aiff", ".aif", ".dsf", ".wv", ".ape"}


def is_lossless(f, info) -> bool:
    """By the extension, or by the codec where the container holds both kinds (ALAC in M4A, WMA Lossless)."""
    return (Path(f).suffix.lower() in LOSSLESS or getattr(info, "codec", "") == "alac"
            or "Lossless" in getattr(info, "codec_name", ""))


def open_id3(f) -> ID3:
    """The ID3 tag of an MP3, WAV, AIFF or DSF file; an empty one, ready to be saved, when it has none."""
    ext = Path(f).suffix.lower()
    if ext == ".mp3":
        try:
            return ID3(f)
        except ID3NoHeaderError:
            return ID3()
    audio = CHUNKED[ext](f)
    if audio.tags is None:
        _add_id3(audio, f)
    return audio.tags


def raw_id3(f) -> ID3 | None:
    """The tag as stored, frames not translated to v2.4."""
    ext = Path(f).suffix.lower()
    return CHUNKED[ext](f, translate=False).tags if ext in CHUNKED else ID3(f, translate=False)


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


# Text keys: MP4 atoms and freeform names.
EasyMP4Tags.RegisterTextKey("composer", "\xa9wrt")
for _key, _name in (("conductor", "CONDUCTOR"), ("performer", "PERFORMER"), ("isrc", "ISRC")):
    EasyMP4Tags.RegisterFreeformKey(_key, _name)


def _mp4_rating():
    atom = "----:com.apple.iTunes:RATING"

    def get(tags, key):
        text = rating_text(bytes(tags[atom][0]).decode(errors="replace"), PERCENT_STARS)
        if not text:
            raise KeyError(key)
        return [text]

    def put(tags, key, value):
        tags[atom] = [MP4FreeForm(str(rating_number(value, PERCENT_STARS)).encode())]

    def delete(tags, key):
        del tags[atom]

    EasyMP4Tags.RegisterKey("rating", get, put, delete)


def _id3_rating():
    """POPM: the first one in the file. Its owner and play count are left as they are."""
    def first(id3):
        frames = id3.getall("POPM")
        if not frames:
            raise KeyError("rating")
        return frames[0]

    def get(id3, key):
        text = rating_text(first(id3).rating, POPM_STARS)
        if not text:
            raise KeyError(key)
        return [text]

    def put(id3, key, value):
        number = rating_number(value, POPM_STARS)
        if id3.getall("POPM"):
            first(id3).rating = number
        else:
            id3.add(POPM(email="", rating=number))

    def delete(id3, key):
        frame = first(id3)
        if getattr(frame, "count", 0):
            frame.rating = 0
        else:
            del id3[frame.HashKey]

    EasyID3.RegisterKey("rating", get, put, delete)


def _id3_comment():
    """The comment without a description: the others (iTunNORM and such) belong to programs."""
    def first(id3):
        frame = next((f for f in id3.getall("COMM") if not f.desc), None)
        if frame is None:
            raise KeyError("comment")
        return frame

    def get(id3, key):
        return [str(x) for x in first(id3).text]

    def put(id3, key, value):
        value = [value] if isinstance(value, str) else list(value)
        try:
            frame = first(id3)
            frame.encoding, frame.text = 3, value
        except KeyError:
            id3.add(COMM(encoding=3, lang="eng", desc="", text=value))

    def delete(id3, key):
        del id3[first(id3).HashKey]

    EasyID3.RegisterKey("comment", get, put, delete)


def _id3_performer():
    """TMCL pairs, written "Name (instrument)"."""
    def get(id3, key):
        people = [p for f in id3.getall("TMCL") for p in f.people]
        if not people:
            raise KeyError(key)
        return [f"{name} ({part})" if part else name for part, name in people]

    def put(id3, key, value):
        people = []
        for text in [value] if isinstance(value, str) else value:
            m = re.match(r"^(.*?)\s*\(([^()]*)\)$", text)
            people.append([m.group(2), m.group(1)] if m else ["", text])
        id3.delall("TMCL")
        id3.add(TMCL(encoding=3, people=people))

    def delete(id3, key):
        if not id3.getall("TMCL"):
            raise KeyError(key)
        id3.delall("TMCL")

    EasyID3.RegisterKey("performer", get, put, delete)


_mp4_rating()
_id3_rating()
_id3_comment()
_id3_performer()
