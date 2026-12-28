"""One way to open any song: open_file(f).tags takes Edda's field names whatever the format calls them.

MP3, FLAC, M4A, Ogg and Opus: mutagen's "easy" interface. WAV, AIFF and DSF carry an ID3 tag, seen through the same
easy interface as MP3. WavPack and Monkey's Audio (APEv2) and WMA (ASF) get the names MusicBrainz Picard writes.
"""
from collections.abc import MutableMapping
from pathlib import Path

import mutagen
from mutagen.aiff import AIFF
from mutagen.asf import ASF
from mutagen.dsf import DSF
from mutagen.easyid3 import EasyID3
from mutagen.id3 import ID3, ID3NoHeaderError
from mutagen.monkeysaudio import MonkeysAudio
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
}
APE = {field: ape for field, (ape, _) in _NAMES.items()}
WMA = {field: asf for field, (_, asf) in _NAMES.items()}
MAPPED = {".wv": (WavPack, APE), ".ape": (MonkeysAudio, APE), ".wma": (ASF, WMA)}


class _Keys(MutableMapping):
    """A file's own tags under Edda's field names, values as lists."""

    def __init__(self, tags, names: dict):
        self.raw, self.names = tags, names

    def __getitem__(self, field):
        value = self.raw[self.names[field]]
        if isinstance(value, list):  # ASF: one attribute per value
            return [str(v) for v in value]
        return str(value).split("\0")  # APEv2: null separated

    def __setitem__(self, field, value):
        self.raw[self.names[field]] = [value] if isinstance(value, str) else list(value)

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


class _Chunked:
    def __init__(self, audio):
        self.audio, self.info = audio, audio.info
        self.tags = None if audio.tags is None else _easy(audio.tags)

    def add_tags(self):
        self.audio.add_tags()
        self.tags = _easy(self.audio.tags)


def open_file(f):
    """Like mutagen.File(f, easy=True): None for something that is not a song; raises for a damaged one."""
    ext = Path(f).suffix.lower()
    if ext in CHUNKED:
        return _Chunked(CHUNKED[ext](f))
    if ext in MAPPED:
        cls, names = MAPPED[ext]
        return _Mapped(cls(f), names)
    return mutagen.File(f, easy=True)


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
        audio.add_tags()
    return audio.tags


def raw_id3(f) -> ID3 | None:
    """The tag as stored, frames not translated to v2.4."""
    ext = Path(f).suffix.lower()
    return CHUNKED[ext](f, translate=False).tags if ext in CHUNKED else ID3(f, translate=False)
