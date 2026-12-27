"""Builds the Edda logo SVGs from one set of measurements, so every variant stays consistent.

    python3 branding/build.py            # writes branding/logo/*.svg

The idea: the "dd" of Edda drawn as two beamed quavers (♫). A note with its stem up has the head on the
left of the stem, exactly like a "d". The symbol is the two quavers alone; the wordmark is E + ♫ + a.

Grid: 256-unit canvas, cap height 48 → baseline 204, one stroke width for stems, beam, bowls and the E,
all ends rounded with radius stroke/2 (Material-style). Variants only change the numbers:
  master   stroke 28, bowl radius 48     (counters 20)
  small    stroke 34, bowl radius 50     (for 16–32 px: bigger counters and gaps that do not close)
  reversed stroke 26, bowl radius 48     (white on dark looks heavier, so it is drawn thinner)
"""
from pathlib import Path

OUT = Path(__file__).resolve().parent / "logo"
TOP, BASE = 48, 204  # cap height / ascender top, baseline

INK = "#16161D"
CORAL = "#FF5A4F"


def f(x: float) -> str:
    return f"{x:g}"


def ring(cx, cy, r, s):
    """A bowl: outer circle with a real hole (evenodd)."""
    ri = r - s
    return (f"M{f(cx)} {f(cy - r)}a{f(r)} {f(r)} 0 1 0 0 {f(2 * r)}a{f(r)} {f(r)} 0 1 0 0 {f(-2 * r)}Z"
            f"M{f(cx)} {f(cy - ri)}a{f(ri)} {f(ri)} 0 1 1 0 {f(2 * ri)}a{f(ri)} {f(ri)} 0 1 1 0 {f(-2 * ri)}Z")


def quavers(x0: float, s: float, r: float, gap: float):
    """The two beamed quavers / "dd". x0 = left edge of the first bowl. Returns (path data, right edge)."""
    cy = BASE - r
    cx1 = x0 + r
    cx2 = cx1 + 2 * r + gap  # gap = space between the first stem and the second bowl
    h = s / 2
    l1, r2 = cx1 + r - s, cx2 + r  # left of the first stem, right of the second stem
    beam = (f"M{f(l1)} {f(TOP + h)}a{f(h)} {f(h)} 0 0 1 {f(h)} {f(-h)}H{f(r2 - h)}a{f(h)} {f(h)} 0 0 1 {f(h)} {f(h)}"
            f"V{f(BASE - h)}a{f(h)} {f(h)} 0 0 1 {f(-s)} 0V{f(TOP + s)}H{f(l1 + s)}V{f(BASE - h)}"
            f"a{f(h)} {f(h)} 0 0 1 {f(-s)} 0Z")
    return [ring(cx1, cy, r, s), ring(cx2, cy, r, s), beam], r2


def letter_e(x0: float, s: float):
    h = s / 2
    long_, mid = 104, 92  # arm lengths from the left edge (master proportions)
    my = (TOP + BASE) / 2 - h  # middle arm top
    d = (f"M{f(x0 + h)} {f(TOP)}H{f(x0 + long_ - h)}a{f(h)} {f(h)} 0 0 1 0 {f(s)}H{f(x0 + s)}V{f(my)}"
         f"H{f(x0 + mid - h)}a{f(h)} {f(h)} 0 0 1 0 {f(s)}H{f(x0 + s)}V{f(BASE - s)}H{f(x0 + long_ - h)}"
         f"a{f(h)} {f(h)} 0 0 1 0 {f(s)}H{f(x0 + h)}a{f(h)} {f(h)} 0 0 1 {f(-h)} {f(-h)}V{f(TOP + h)}"
         f"a{f(h)} {f(h)} 0 0 1 {f(h)} {f(-h)}Z")
    return d, x0 + long_


def letter_a(x0: float, s: float, r: float):
    cy = BASE - r
    cx = x0 + r
    h = s / 2
    stem = (f"M{f(cx + r - s)} {f(cy - r + h)}a{f(h)} {f(h)} 0 0 1 {f(s)} 0V{f(BASE - h)}"
            f"a{f(h)} {f(h)} 0 0 1 {f(-s)} 0Z")
    return [ring(cx, cy, r, s), stem], cx + r


def svg(width: float, paths: list, title: str, fill: str = INK) -> str:
    body = "\n".join(f'  <path fill-rule="evenodd" d="{p}"/>' for p in paths)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {f(width)} 256" fill="{fill}">\n'
            f"  <title>{title}</title>\n{body}\n</svg>\n")


def symbol(s, r, gap, title="Edda"):
    paths, right = quavers(0, s, r, gap)
    width = right
    pad = (256 - width) / 2  # centre the quavers on the square canvas
    paths, _ = quavers(pad, s, r, gap)
    return svg(256, paths, title)


def wordmark(s, r, gap, fill=INK, title="Edda"):
    x = 20
    e, right = letter_e(x, s)
    q, right = quavers(right + 24, s, r, gap)
    a, right = letter_a(right + 24, s, r)
    return svg(right + 20, [e, *q, *a], title, fill)


VARIANTS = {
    "master": dict(s=28, r=48, gap=20),
    "small": dict(s=34, r=50, gap=18),
    "reversed": dict(s=26, r=48, gap=22),
}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    m, sm, rv = VARIANTS["master"], VARIANTS["small"], VARIANTS["reversed"]
    files = {
        "edda-symbol.svg": symbol(**m),
        "edda-symbol-small.svg": symbol(**sm),
        "edda-wordmark.svg": wordmark(**m),
        "edda-wordmark-reversed.svg": wordmark(**rv, fill="#FFFFFF"),
    }
    rev = symbol(**rv).replace(f'fill="{INK}"', 'fill="#FFFFFF"')
    files["edda-symbol-reversed.svg"] = rev
    for name, text in files.items():
        (OUT / name).write_text(text)
        print("wrote", OUT / name)
