"""Comparing names: the same title written two ways matches, two different titles never do."""
import unicodedata


def fold(text: str, ampersand: str = "and") -> str:
    """Case, punctuation and the accents of Latin and Greek letters aside; every script is kept. Elsewhere a mark
    makes a different letter (が/か, й/и), so it stays. A name of punctuation alone ("!!!") stands for itself."""
    out, plain = [], False
    for c in unicodedata.normalize("NFKD", (text or "").casefold()):
        if not unicodedata.combining(c):
            plain = unicodedata.name(c, "").startswith(("LATIN", "GREEK"))
        elif plain:
            continue
        out.append(c)
    s = unicodedata.normalize("NFC", "".join(out)).replace("&", ampersand)
    kept = "".join(c for c in s if c.isalnum() or unicodedata.category(c).startswith("M"))
    return kept or "".join(s.split())
