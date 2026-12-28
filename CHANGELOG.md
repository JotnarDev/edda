# Changelog

## 0.2.2 (2026-12-28)

- MusicBrainz editions show the flag of their country; hovering says which one.

## 0.2.1 (2026-12-28)

- MusicBrainz editions can be filtered by vinyl, CD or digital, and more editions of the same title are listed.
- Fix: on phones the MusicBrainz results no longer run off the screen.

## 0.2.0 (2026-12-28)

### Faster to work with a big library

- Table view with one row per song: choose and sort the columns, edit in the cell, and review every change before it is written.
- Select songs with Ctrl, Shift or the keyboard and edit them all at once.
- Filters by format, quality, year, genre and composer that combine and can be saved.
- Play songs from the table or the album; the player stays while you move around.
- Compact mode, visible text on the top-bar buttons, and `?` lists the keyboard shortcuts.
- Cover marks have an icon and a legend, not only a colour.
- The menu is grouped (Explore, Tidy up, Control), phones get a bottom bar, and New arrivals moved under To review.
- History groups the changes by album and action, shows before and after, and undoes a whole group.
- The album page shows the songs without scrolling.

### Tags, files and safety

- The health score counts what you choose; by default only the albums, and lyrics need not be synchronized.
- Skald is a module of its own: with `EDDA_SKALD` off, the albums' "About" facts no longer run either.
- File check: finds broken and cut-short files, and lossless files that look made from a lossy copy. The Docker image now includes ffmpeg and flac.
- Repeated songs: found by their sound and by artist and title; a copy is set aside with its lyrics, and History puts it back.
- Batch edit: regular expressions, letter case, one spelling of "feat.", copy a field, and tags from file names.
- Organize: composer, disc subtitle, release type, catalogue number, format and quality in templates.
- `.m3u` playlists follow songs that are renamed or set aside, and undo puts them back.
- New fields: composer, conductor, performer, comment, ISRC, BPM and rating.
- New formats: WAV, AIFF, DSF, WavPack, Monkey's Audio and WMA.
- WAV files tagged the old way (RIFF INFO) are read; the first change copies those values into an ID3 tag.
- The history is paged and filtered on the server: no more 200-entry limit.
- Fix: label, catalog number, original date and other fields could not be saved into m4a files.
- Undo never overwrites or deletes something newer: it says which changes to undo first. An undone entry is not
  applied twice.
- Changing the cover keeps the other embedded pictures (back cover, booklet, disc), and undo restores all of them.
- Fields with several values stay separate values when saving and undoing.
- MP3 files keep their ID3 version: v2.3 is no longer rewritten as v2.4.
- Titles in Japanese, Russian, Korean, Greek and other scripts are no longer taken for one another.
- `CD1` / `CD2` subfolders are one multi-disc album.
- Fix: renaming to a very long name could leave a song hidden under a temporary name.
- Genres: `Pop/Rock` is one genre (a switch in Settings splits on `/` again), acronyms such as `EDM` keep their
  capitals, and genres written in other scripts are no longer merged with others.

## 0.1.0 (2026-12-27)

First version meant for other people, extracted from a home server setup.

- Fix: covers are now read and written in m4a, Ogg Vorbis and Opus files too (saving used to report success
  without writing anything).
- A discreet link to support Edda on Ko-fi, next to Settings and in About.
- Synchronize plain lyrics yourself: play the song in Edda, tap when each line starts, adjust and save as `.lrc`.
- Fix: a new cover no longer shows as missing right after saving, messages no longer cover the save button, the
  cover picker does not reopen by itself, and a slow answer no longer shows another album. Previous / next album
  buttons; the Library keeps its search, filter and position.
- Digital covers from iTunes and Deezer can be suggested before the Cover Art Archive's scans (off by default:
  `EDDA_DIGITAL_COVERS=1`).
- New name and identity: **Edda** (logo, icons, coral-on-ink theme).
- Login page by default (`EDDA_AUTH=password`), or a trusted reverse-proxy header, or none; read-only API token
  for players and scripts; read-only mode (`EDDA_READ_ONLY`).
- Docker image runs as `PUID`/`PGID` (default 1000:1000) instead of root, with a healthcheck; albums with files that
  user cannot write are flagged, and the log says so at startup.
- User-Agent `Edda/<version> ( <contact> )` (`EDDA_CONTACT`), and MusicBrainz' `Retry-After` is respected.
- Fix: one unreadable audio file no longer breaks the album view, saving and the whole library index.
- Interface in English and Spanish (browser language or the menu in the header).
- AI from Gemini or any OpenAI-compatible API (OpenAI, OpenRouter, a local Ollama…), or none: AI buttons hide
  when there is no AI.
- Lyrics translation into any language (`EDDA_TRANSLATE_TO`, `Song.<lang>.lrc`), off by default.
- The Skald integration is optional (`EDDA_SKALD`), and so is the external lyrics job cache; texts talk about
  "your music server" instead of Navidrome only.
- New interface (Svelte 5 + Vite, Material 3 look shared with Skald): a dashboard with the library's health and
  what to review next, a review queue with one-click fixes, a responsive desktop layout, light and dark themes,
  global search (Ctrl K) and a history with filters.
- Genres section: merge spellings of the same genre, rename, and give each genre an image or colour (also served to
  Skald). Genre changes are undoable like any other.
- Navidrome connection from Settings: rescan right after saving, and a Playlists section to manage its playlists and
  pick the ones Skald shows on its home screen.
- New arrivals: when each album first showed up, and a background job that tidies tags, matches MusicBrainz only
  when sure, adds the cover and lyrics, and can organize; every step is an undoable history entry.
- Batch edit: unify album tags, number tracks, set fields and replace text on many albums, with a diff preview; one
  undoable history entry per album. The review queue links tag problems to it.
- Organize: rename and move albums from a template, with a preview, conflicts listed before anything moves, sidecars
  (lyrics, translations) moving with their songs, the history and genre choices following the new paths, and undo.
- Licensed under the GNU AGPL-3.0.
- Tests (pytest, every outside service mocked), CI, and image publishing to GHCR on version tags.
