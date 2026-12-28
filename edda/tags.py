"""How tag values are read and written: several values stay several values."""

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
