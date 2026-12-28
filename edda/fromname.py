"""Read tags out of file and folder names with an Organize-like template: "{albumartist}/{album}/{track} - {title}".

The template is matched against the end of the path, without the extension; a part in [brackets] may be missing.
"""
import re

import regex

from .textops import TIMEOUT, BadPattern

# template field -> the tag it fills (None: matched, but it is not a tag)
TAGS = {"albumartist": "albumartist", "artist": "artist", "album": "album", "title": "title", "track": "tracknumber",
        "disc": "discnumber", "year": "date", "originalyear": "originaldate", "genre": "genre", "composer": "composer",
        "discsubtitle": "discsubtitle", "releasetype": "musicbrainz_albumtype", "catalognumber": "catalognumber",
        "format": None, "quality": None}
_SHAPES = {"track": r"\d+", "disc": r"\d+", "year": r"\d{4}", "originalyear": r"\d{4}"}
_TOKEN = re.compile(r"(\{\w+\}|\[|\])")


def compile_template(template: str):
    template = template.strip().strip("/")
    if "{" not in template:
        raise BadPattern("the template is empty: use fields such as {track} and {title}")
    pattern, seen, depth, previous_field = "", set(), 0, False
    for token in filter(None, _TOKEN.split(template)):
        if token == "[":
            depth += 1
            pattern += "(?:"
        elif token == "]":
            depth -= 1
            if depth < 0:
                raise BadPattern("a [ has no matching ]")
            pattern += ")?"
        elif _TOKEN.fullmatch(token):
            name = token[1:-1]
            if name not in TAGS:
                raise BadPattern(f"unknown field: {name}")
            if previous_field:
                raise BadPattern("put some text between two fields, or they cannot be told apart")
            pattern += f"(?P={name})" if name in seen else f"(?P<{name}>{_SHAPES.get(name, '[^/]+?')})"
            seen.add(name)
            previous_field = True
        else:
            pattern += regex.escape(token)
            previous_field = False
    if depth:
        raise BadPattern("a [ has no matching ]")
    return regex.compile(f"(?:^|/){pattern}$", regex.IGNORECASE)


def read(pattern, path: str) -> dict | None:
    """The tags in this path (no extension), or None when it does not follow the template."""
    try:
        m = pattern.search(path, timeout=TIMEOUT)
    except TimeoutError:
        raise BadPattern("the template takes too long to match: write it more simply") from None
    if not m:
        return None
    out = {}
    for name, value in m.groupdict().items():
        value = (value or "").strip()
        if value and TAGS[name]:
            out[TAGS[name]] = str(int(value)) if name in ("track", "disc") else value
    return out


def merge(old: str, new: str, field: str) -> str:
    """A name says less than a tag: "3" must not drop the total of "3/12", nor "2001" the day of a date."""
    if field in ("tracknumber", "discnumber") and old.split("/")[0].lstrip("0") == new:
        return old
    if field in ("date", "originaldate") and old.startswith(new):
        return old
    return new
