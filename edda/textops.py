"""Text fixes for batch edit: regular expressions with a time limit, letter case and one spelling of "feat."."""
import re

import regex

from .tags import MULTI

TIMEOUT = 0.5  # seconds for one value: a pattern that backtracks forever stops here
SMALL = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of", "on", "or", "the", "to", "vs", "with"}
MODES = ("title", "sentence", "upper", "lower")


class BadPattern(ValueError):
    pass


def compile_pattern(pattern: str, ignore_case: bool = True):
    try:
        return regex.compile(pattern, regex.IGNORECASE if ignore_case else 0)
    except regex.error as e:
        raise BadPattern(f"invalid regular expression: {e}") from None


def replace(value: str, field: str, find: str, to: str, whole: bool, ignore_case: bool, is_regex: bool) -> str:
    """Find and replace in one field; on a list, a "whole value" replacement looks at each value."""
    pattern = compile_pattern(find if is_regex else regex.escape(find), ignore_case)
    try:
        if not whole:
            return pattern.sub(to if is_regex else lambda _: to, value, timeout=TIMEOUT)
        out, seen = [], set()
        for part in value.split(";") if field in MULTI else [value]:
            part = part.strip()
            m = pattern.fullmatch(part, timeout=TIMEOUT)
            if m:
                part = m.expand(to) if is_regex else to
            if part and part.lower() not in seen:  # merging two spellings must not leave "Rock; Rock"
                seen.add(part.lower())
                out.append(part)
        return "; ".join(out)
    except TimeoutError:
        raise BadPattern("the regular expression takes too long: write it more simply") from None
    except (regex.error, IndexError) as e:
        raise BadPattern(f"invalid replacement: {e}") from None


# ------------------------------------------------------------------ letter case

_ROMAN = re.compile(r"^\W*[IVX]+\W*$")


def _cap(word: str) -> str:
    """Capitals at the start of the word and of each part of it ("Rock-N-Roll", "(And"); "2nd" stays."""
    return re.sub(r"(^[^\w]*|[-/(\[\"])(\w)", lambda m: m.group(1) + m.group(2).upper(), word)


def _case_one(value: str, mode: str) -> str:
    if mode == "upper":
        return value.upper()
    if mode == "lower":
        return value.lower()
    shouted = value == value.upper() and value != value.lower()  # all capitals say nothing about acronyms
    words = re.split(r"(\s+)", value)
    real = [i for i, w in enumerate(words) if w and not w.isspace()]
    after_break = True
    for i in real:
        word = words[i]
        start, after_break = after_break, word.endswith((":", "—", "–")) or word in ("-", "/")
        if shouted and _ROMAN.match(word):
            continue
        if not shouted and any(c.isupper() for c in word.lstrip("([\"'")[1:]):
            continue  # USA, McCartney, AC/DC, iTunes
        low = word.lower()
        if mode == "sentence":
            words[i] = _cap(low) if start else "I" if low == "i" else low
        elif low in SMALL and not start and i != real[-1]:
            words[i] = low
        else:
            words[i] = _cap(low)
    return "".join(words)


def change_case(value: str, field: str, mode: str) -> str:
    if field in MULTI:
        return "; ".join(_case_one(p.strip(), mode) for p in value.split(";") if p.strip())
    return _case_one(value, mode)


# ------------------------------------------------------------------ "feat."

# In brackets any spelling counts. Bare, it needs the dot or the whole word: "Little Feat Band" is a name, and in a
# title only "feat." is safe ("Six ft. Under").
_IN_BRACKETS = re.compile(r"\s*[(\[]\s*(?:feat|ft|featuring)\b\.?\s+([^()\[\]]+?)\s*[)\]]", re.I)
_BARE_ARTIST = re.compile(r"(?<=\S)\s+(?:feat\.|ft\.|featuring\s)\s*([^()\[\]]+?)(?=\s*[(\[]|$)", re.I)
_BARE_TITLE = re.compile(r"(?<=\S)\s+feat\.\s*([^()\[\]]+?)(?=\s*[(\[]|$)", re.I)


def _pull(text: str, bare) -> tuple[str, list[str]]:
    guests = []

    def take(m):
        guests.append(m.group(1).strip())
        return ""

    text = bare.sub(take, _IN_BRACKETS.sub(take, text))
    return text.strip(), guests


def feat(artist: str, title: str, target: str) -> tuple[str, str]:
    """Write guests one way: "A feat. B" in the artist, or "Song (feat. B)" in the title."""
    if not artist:
        return artist, title
    main_title, in_title = _pull(title, _BARE_TITLE)
    pulled = [_pull(p.strip(), _BARE_ARTIST) for p in artist.split(";") if p.strip()]
    mains, in_artist = [m for m, _ in pulled], [g for _, gs in pulled for g in gs]
    first = {}
    for g in in_artist + in_title:
        first.setdefault(g.casefold(), g)
    guests = list(first.values())
    if not guests or not all(mains):
        return artist, title
    names = ", ".join(guests)
    if target == "artist":
        mains[-1] += f" feat. {names}"
        return "; ".join(mains), main_title or title
    if not title:
        return artist, title
    if not in_artist:  # already in the title: only its spelling changes, where it is
        return artist, _BARE_TITLE.sub(r" (feat. \1)", _IN_BRACKETS.sub(r" (feat. \1)", title))
    return "; ".join(mains), f"{main_title} (feat. {names})"
