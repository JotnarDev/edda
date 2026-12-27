<p align="center"><img src="branding/logo/edda-wordmark.svg" alt="Edda" height="72"></p>

<p align="center"><b>Your music library, in order.</b><br>
A self-hosted web app to fix tags, covers, lyrics and artist info, with MusicBrainz at hand and an undo for everything.</p>

---

Edda works on the music folder your player already reads (Navidrome, Jellyfin, Plex…). Each album is a folder; you
open it in the browser, compare it with MusicBrainz, pick what to apply and save it into the files. Every change is
logged with the previous values, so any of them can be undone later, even weeks after.

## Features

- **Tags** by album or by track (MP3, FLAC, M4A, Ogg Vorbis, Opus), with the problems that make players split or
  mis-sort an album flagged in the list (different album names or years between tracks, missing track numbers,
  no cover, files Edda cannot write).
- **MusicBrainz**: search the release, see it next to your files field by field and apply only what you choose.
  Covers from the Cover Art Archive (and, if you turn them on, digital ones from iTunes and Deezer), or upload one,
  or paste a link.
- **Lyrics** from LRCLIB as `.lrc` (synced) or `.txt` files next to the songs, fetched per album or edited by hand,
  instrumental songs marked as such. Plain lyrics can be synchronized by tapping each line while the song plays.
  Optional translation with AI, keeping the timestamps.
- **Artists**: photo (Wikidata/Commons), logo (TheAudioDB, fanart.tv, Commons), years, country, genre and a short
  summary (optionally written by AI from MusicBrainz and Wikipedia), and the **discography** with what is missing.
- **Dashboard** of what every artist and album has and lacks, and **auto-fill** for the whole library in the
  background.
- **Genres**: every genre in your tags with its albums, spellings that look like the same genre (merge them in one
  step), renaming, and an image or colour per genre (upload, link, or a mosaic of its covers).
- **Playlists** of Navidrome: create, rename, reorder, add and remove songs, and choose which ones Skald shows on
  its home screen.
- **New arrivals**: albums that reached the library lately (copied by hand or by a download bot) with what each one
  still lacks, and one button that finishes them: album tags made the same, MusicBrainz IDs and details when one
  release clearly is that album (same tracks, title and artist; names and the files' date are kept), the cover from
  the Cover Art Archive and lyrics from LRCLIB, and optionally Organize. Anything unclear is left for you.
- **Batch edit**: the same change on many albums (make album tags the same on every track, number tracks without a
  number, set a field, replace text), with a field-by-field diff of every file before anything is written.
- **Organize**: rename folders and files from their tags with a template (`{albumartist}/{album}/[{disc}-]{track} - {title}`),
  with a preview of every album that would change and every conflict before anything moves. Lyrics and other files
  of each song move with it, and the artist photo and logo follow the artist's last album.
- **Undo everything** from the history: tags, covers, lyrics, photos, logos, artist info, genre changes and moves.
- A dashboard interface for desktop and phone, light or dark, in **English and Spanish**.

## Android tablet app

`android/build.sh` builds a small APK that shows your Edda full screen (Android 11+, needs the Android SDK).
Install it with `adb install -r android/build/edda.apk`; it asks for the address once and keeps you logged in.

## Install (Docker)

```bash
mkdir edda && cd edda
curl -LO https://raw.githubusercontent.com/JotnarDev/edda/main/compose.example.yml
curl -L -o .env https://raw.githubusercontent.com/JotnarDev/edda/main/.env.example
mv compose.example.yml compose.yml
# edit compose.yml: the path to your music and the port; edit .env: PUID/PGID and what else you need
docker compose up -d
docker compose logs edda | grep "created the login"   # the first password
```

Then open `http://your-server:8000` and log in. Change the password with
`docker exec -it edda python -m edda.auth passwd`, or set `EDDA_PASSWORD` in `.env`.

**Permissions.** Edda writes tags into your music files, so they must be writable by the user it runs as
(`PUID`/`PGID`, default 1000:1000). Check with `ls -ln /path/to/music`. Albums with files it cannot write are
flagged with "not writable", and it says so in the log at startup. Edda never changes the owner of your music
folder; it only takes over its own `/data` folder.

**Try it safely first** with `EDDA_READ_ONLY=true`: everything works except saving.

### Without Docker

Python 3.12+ and Node 22+ (only to build the interface once):

```bash
pip install -r requirements.txt
(cd web && npm ci && npm run build)     # writes the interface to static/
MUSIC_DIR=/path/to/music DATA_DIR=./data uvicorn edda.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

## Everyday use

Keyboard: <kbd>/</kbd> searches, <kbd>s</kbd> saves, <kbd>z</kbd> undoes the last change (it asks first), <kbd>j</kbd> and
<kbd>k</kbd> move to the next and previous album.

Edda can be installed on a phone or desktop (**Add to home screen** / **Install**). Browsers only offer a real install
over HTTPS or on `localhost`; over plain HTTP you get a shortcut.

**Library care.** *Duplicates* lists albums you have twice and moves the copy you pick to `.edda-trash/` in your music
folder (undo brings it back; delete that folder yourself to free the space). *ReplayGain* (on an album or in Batch
edit) writes track and album gain. Covers under 500 px or heavily compressed show up in *To review*.

**Automation.** Edda can process new arrivals every day at a set time and tell you through a webhook (ntfy,
Discord, Telegram or plain JSON), ask Jellyfin and Plex to rescan after it changes your files, ask Lidarr for an album
missing from a discography, and write `album.nfo` / `artist.nfo`. Settings → Automation also downloads and restores a
backup of the data folder (history, settings, genres, playlist options; no passwords, no music).

## Configuration

All settings are environment variables; [`.env.example`](.env.example) documents each one. The main ones:

| Variable | Default | |
|---|---|---|
| `MUSIC_DIR` / `DATA_DIR` | `/music` / `/data` | Music folder; Edda's own data (history, backups, caches) |
| `PUID` / `PGID` | `1000` / `1000` | User the container runs as (Docker only) |
| `EDDA_AUTH` | `password` | `password` (login page), `proxy` (trust `EDDA_PROXY_HEADER` from your reverse proxy) or `none` |
| `EDDA_TRUSTED_PROXIES` | — | Address or network of your reverse proxy; required with `proxy` |
| `EDDA_USERNAME` / `EDDA_PASSWORD` | `admin` / random | Empty password: one is generated and printed in the log once. Your own needs 8 characters or more |
| `EDDA_API_TOKEN` | off | Read-only access for players and scripts: `Authorization: Bearer <token>` |
| `EDDA_READ_ONLY` | `false` | Never write to the music folder |
| `EDDA_CONTACT` | project URL | Contact sent in the User-Agent to MusicBrainz and other services |
| `EDDA_AI_PROVIDER` | auto | `gemini`, `openai` (any OpenAI-compatible API: OpenAI, OpenRouter, Ollama, LM Studio…) or `none` |
| `GEMINI_API_KEY` / `EDDA_AI_API_KEY` | off | Key for the AI (Gemini's free tier works; a local Ollama needs none) |
| `EDDA_AI_BASE_URL` / `EDDA_AI_MODEL` | — | OpenAI-compatible endpoint (e.g. `http://ollama:11434/v1`) and model |
| `EDDA_RENAME_TEMPLATE` | `{albumartist}/{album}/[{disc}-]{track} - {title}` | How **Organize** names folders and files; also set from the interface |
| `EDDA_TRANSLATE_TO` | off | Language to translate lyrics into (`es`, `de`, `pt-BR`…), saved as `Song.<lang>.lrc` |
| `EDDA_SKALD` | `false` | Turn on the Skald integration (see below) |
| `NAVIDROME_URL` / `_USER` / `_PASSWORD` | off | Navidrome connection; easier from **Settings** in the interface |
| `ACOUSTID_API_KEY` / `ACOUSTID_USER_KEY` | off | Identify albums by their sound ([AcoustID](https://acoustid.org), non-commercial) |
| `FANART_API_KEY` | off | More artist logos from fanart.tv |

Without an AI, everything else works: the AI buttons are just not shown.
With `EDDA_AUTH=proxy` the header is only believed from `EDDA_TRUSTED_PROXIES`; anything else is asked to log in.
`EDDA_AUTH=none` is for trusted networks only.

## Where things are written

- Tags and embedded covers: into the audio files.
- `cover.jpg`/`folder.jpg` (only replaced when one already exists), `Song.lrc`/`Song.txt` lyrics, `Song.<lang>.lrc`
  translations, `Artist/artist.jpg`, `Artist/logo.png`, `Artist/artist.json`: next to the music, where players look.
- Folder and file names change only when you apply something in **Organize**. Navidrome 0.55 and later keep play
  counts, stars and playlists of moved songs (its IDs come from the tags, not the path); other servers may not.
- History (`history.jsonl`), backups of everything replaced, caches and the login: in `DATA_DIR`. Back it up if you
  want to keep the undo history.

## Integrations

- **Navidrome** (or another Subsonic server): connect it in Settings (or with `NAVIDROME_*`). Edda then asks it to
  rescan right after each save, so changes show up in seconds, and the Playlists section manages its playlists.
  Settings saved from the interface go to `DATA_DIR/settings.json`, readable only by Edda; a setting given as an
  environment variable wins and is shown locked.
- **Skald** (Android player): with `EDDA_SKALD=true`, endpoints under `/api/skald/*` for artist info, logo,
  discography, lyrics translations, genre images and the playlists for its home screen, and logo previews sized
  like Skald's. Give Skald an `EDDA_API_TOKEN`.
- **External lyrics job**: `LYRICS_JOB_CACHE` can point to the JSON cache of a job that knows which songs are
  instrumental. Not needed: Edda marks instrumentals itself when LRCLIB says so.

## Services used

MusicBrainz and the Cover Art Archive, iTunes and Deezer (cover suggestions, only with `EDDA_DIGITAL_COVERS=1`; check their terms first), LRCLIB, Wikidata, Wikipedia and Wikimedia Commons, TheAudioDB, and
optionally fanart.tv and the AI you configure. Edda asks MusicBrainz at most once per second, as their rules require.

## Development

```bash
scripts/test.sh            # pytest + ruff in a python:3.13 container
scripts/test.sh -k undo -x # any pytest arguments
```

The tests build a small fake library from the silent files in `tests/fixtures` and mock every outside service.

The interface is a Svelte 5 + Vite app in [`web/`](web):

```bash
cd web && npm ci
npm run dev        # http://localhost:5173, with /api sent to Edda on 127.0.0.1:8000
npm run build      # into ../static, which Edda serves (the Docker image does this for you)
npm run check      # svelte-check
node scripts/i18n.mjs   # interface texts without a Spanish translation in public/i18n/es.json
```

Icons are Material Symbols Rounded, inlined by `scripts/icons.mjs` (run by `dev` and `build`) with only the ones
the code uses. Texts are written in English with `t('…')`; the English text is the key in `es.json`.
The logo and icons are generated by [`branding/build.py`](branding/build.py); see [`branding/README.md`](branding/README.md).

## License

[GNU AGPL-3.0](LICENSE). You can use, study, change and share Edda; if you run a modified version as a service for
others, you must offer them its source code too.
