# Edda — logo and identity

**Idea:** the "dd" of Edda drawn as two beamed quavers (♫). A note with its stem up has its head on the left
of the stem, exactly like a "d", so one shape reads both ways. The **symbol** is the quavers alone; the
**wordmark** is E + ♫ + a, built from the same stroke and curves.

Everything is generated from one set of measurements in [`build.py`](build.py) (`python3 branding/build.py`
rewrites `logo/edda-symbol*.svg` and `logo/edda-wordmark*.svg`). The other files were exported from those.

## Files

| Use | File |
|---|---|
| Wordmark (headers, README, website) | `logo/edda-wordmark.svg` · `-black` · `-white` · `-mono-ff5a4f` · `-mono-c8322b` (+ 1200 px PNGs) |
| Wordmark on dark, drawn thinner | `logo/edda-wordmark-reversed.svg` |
| Symbol (icons, avatars) | `logo/edda-symbol.svg` · `-black` · `-white` · `-mono-*` · `-square` (+ 512 px PNGs) |
| Symbol for 16–32 px | `logo/edda-symbol-small.svg` (thicker stroke, bigger counters) |
| Symbol on dark, drawn thinner | `logo/edda-symbol-reversed.svg` |
| App icon | `logo/edda-symbol-app-icon.svg` / `-512.png` (ink quavers on a coral tile) |
| Web / PWA icons | `web/`: `favicon.ico`, `favicon.svg` (ink in light mode, coral in dark mode), `favicon-16/32/48.png`, `apple-touch-icon.png`, `icon-192/512.png`, `maskable-512.png`, `site.webmanifest`, `head-snippet.html` |
| Presentation | `presentation/edda-board.html`, `presentation/slide-1…5.png` (regenerate from `board-spec.json`) |
| Palette | `palette.svg` |

## Colour

![palette](palette.svg)

| Name | HEX | RGB | CMYK (approx.) | Use |
|---|---|---|---|---|
| Ink | `#16161D` | 22 22 29 | 24 24 0 89 | Logo on light backgrounds, text, dark surfaces |
| Coral | `#FF5A4F` | 255 90 79 | 0 65 69 0 | The brand colour: logo on dark, app tile, accents |
| Deep coral | `#C8322B` | 200 50 43 | 0 75 79 22 | Coral on light backgrounds and as text (5.0:1 on paper) |
| Paper | `#FAF8F5` | 250 248 245 | 0 1 2 2 | Light background |

Contrast: coral on ink 5.9:1, ink on coral 5.9:1, ink on paper 17:1. **Coral on white is only 2.9:1**:
on light backgrounds use ink or deep coral, never coral. No Pantone match has been checked yet: pick it
against a physical swatch book before anything is printed.

## Rules

- **Symbol or wordmark, not both side by side**: the quavers would appear twice. Wordmark where there is room,
  symbol where it has to be an icon.
- **Clear space**: half the height of a bowl (24 units on the 256 grid, about ⅙ of the wordmark height) on
  every side.
- **Minimum sizes**: wordmark 72 px wide (20 px tall); symbol 16 px, using `edda-symbol-small.svg` below 32 px.
- **Backgrounds**: ink on paper/white, coral or white on ink, ink on coral. On photos, only on a calm dark or
  light area, in white or ink.
- **Don't**: re-type the name in a font (the letters are drawn), stretch or rotate, outline, add shadows or
  gradients, put coral on white, change the spacing between letters, or use the ♫ as a separate music icon
  next to the name.

## Notes

- The letters are custom paths: no font licence is involved.
- Only a name-collision search was done (GitHub and self-hosted music apps). Run a proper trademark search
  and a reverse image search before publishing.
- Not wired into the app yet: replacing `static/icon.svg` and the "Music Tags" name is part of phase 1.
