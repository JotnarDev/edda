<p align="center"><img src="docs/screenshots/en-banner.webp" alt="Edda — your music library, in order." width="100%"></p>

<p align="center">
  <a href="https://github.com/JotnarDev/edda/releases"><img alt="Latest version" src="https://img.shields.io/github/v/tag/JotnarDev/edda?label=version&color=1A73E8"></a>
  <a href="https://jotnardev.github.io/edda/"><img alt="Website" src="https://img.shields.io/badge/Website-jotnardev.github.io-5C1D1A"></a>
  <a href="https://github.com/JotnarDev/edda/stargazers"><img alt="Stars" src="https://img.shields.io/github/stars/JotnarDev/edda?color=FFC21A"></a>
  <a href="https://github.com/JotnarDev/edda/issues"><img alt="Issues" src="https://img.shields.io/github/issues/JotnarDev/edda"></a>
  <a href="https://github.com/JotnarDev/edda/pkgs/container/edda"><img alt="Docker amd64 arm64" src="https://img.shields.io/badge/Docker-amd64%20%7C%20arm64-2496ED?logo=docker&logoColor=white"></a>
  <a href="LICENSE"><img alt="AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-5C1D1A"></a>
  <a href="https://ko-fi.com/jotnardev"><img alt="Ko-fi" src="https://img.shields.io/badge/Support_me-Ko--fi-FF5A4F?logo=kofi&logoColor=white"></a>
</p>

<p align="center">
  <a href="docs/configuration.md#install"><img alt="Install with Docker" width="360" src="https://img.shields.io/badge/Install%20with%20Docker-FF5A4F?style=for-the-badge&logo=docker&logoColor=white"></a>
  <br>
  <sub>amd64 and arm64 · no cloud account · your files stay on your server</sub>
</p>

<p align="center">If you like it, a ⭐ helps more people find it.</p>

<p align="center">🇪🇸 <a href="README.es.md">Versión en español</a></p>

For people who still keep their own music. Edda is a self-hosted web app that fixes tags, covers, lyrics and
file names on your server — and every change can be undone.

<img src="docs/screenshots/en-home.webp" alt="Your music library, in order.">

## From a messy folder to a shelved record

Track numbers missing, two spellings of the album, no cover. Edda flags it, you fix it, the files are updated.

| Before | After |
|---|---|
| <img src="docs/screenshots/en-before.webp" alt="Before"> | <img src="docs/screenshots/en-after.webp" alt="After"> |

## What you get

### See what your collection needs

A health score for the whole library and a list of what to fix: covers, lyrics, tags, artist info. Much of it fills in by itself, and only when the match is certain.

### Browse it like a record shelf

Every album by its cover, with filters for what is missing. Compare any of them with MusicBrainz field by field and apply only what you choose.

<img src="docs/screenshots/en-library.webp" alt="Browse it like a record shelf" width="800">

### Folders and names that make sense

Rename from the tags with your own template. You see every move and every conflict before anything happens.

<img src="docs/screenshots/en-organize.webp" alt="Folders and names that make sense" width="800">

### Lyrics that follow the song

Fetch them from LRCLIB, or synchronize them yourself by tapping each line while it plays.

<img src="docs/screenshots/en-sync.webp" alt="Lyrics that follow the song" width="800">

### Thousands of albums, one table

One row per song. Sort, filter by format, quality, year, genre or composer, select many and edit them at once. You
review every change before it is written. Press `?` for the keyboard shortcuts.

### Undo anything, even weeks later

Tags, covers, lyrics, renames: the history keeps what was there before.

<img src="docs/screenshots/en-history.webp" alt="Undo anything, even weeks later" width="800">

Also: batch edits with a diff, genres cleanup, discographies with what you are missing, duplicates, a check for broken files, ReplayGain,
Navidrome playlists, MP3 · FLAC · M4A · Ogg · Opus · WAV · AIFF · DSF · WavPack · APE · WMA, made for the desktop, English and Spanish.

<sub>Album covers in the pictures belong to their owners and are shown only to illustrate how Edda works.</sub>

## Install in five minutes

You need a server with Docker. Save this as `compose.yml` and change the music path:

```yaml
services:
  edda:
    image: ghcr.io/jotnardev/edda:latest
    container_name: edda
    restart: unless-stopped
    ports: ["8000:8000"]
    volumes:
      - /path/to/your/music:/music   # the folder Navidrome, Jellyfin or Plex already read
      - ./data:/data                 # undo history and backups
```

```bash
docker compose up -d
```

Then open `http://your-server:8000`. The first password is printed in the log:

```bash
docker compose logs edda | grep "created the login"
```

Want to look around without touching anything? Add `EDDA_READ_ONLY: "true"` under `environment:`. Edda needs write
access to your music to save; see [permissions and every option](docs/configuration.md).

## Your files stay yours

- Runs on your machine. No cloud account, no telemetry.
- Music files are only written when you apply something, or by the automation you turn on.
- To look things up it asks MusicBrainz, the Cover Art Archive, LRCLIB, Wikipedia and Wikidata; [the full list](docs/configuration.md#services-used).
- AI is optional. Without it everything else works.

## Listen with Skald

[**Skald**](https://github.com/JotnarDev/skald) is the companion Android player for your Navidrome and Audiobookshelf
server. With `EDDA_SKALD=true` it shows the artist photos, logos, discographies and lyrics translations you keep in Edda.

## Help

Found a bug or have an idea? [Open an issue](https://github.com/JotnarDev/edda/issues/new/choose). Want to build it
with us? Read [CONTRIBUTING](CONTRIBUTING.md). Security reports go [in private](SECURITY.md).

## Support Edda

Edda is free. If it helps you keep your collection in order, you can [invite me to a coffee on Ko-fi](https://ko-fi.com/jotnardev).

## License

[GNU AGPL-3.0](LICENSE): free to use, study, change and share.
