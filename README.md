<p align="center"><img src="docs/screenshots/en-banner.webp" alt="Edda — your music library, in order." width="100%"></p>

<p align="center">
  <a href="docs/configuration.md#install"><img src="https://img.shields.io/badge/Docker-ready-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-AGPL--3.0-5C1D1A?style=for-the-badge" alt="AGPL-3.0"></a>
  <a href="https://ko-fi.com/jotnardev"><img src="https://img.shields.io/badge/Support_me-Ko--fi-FF5A4F?style=for-the-badge&logo=kofi&logoColor=white" alt="Ko-fi"></a>
</p>

<p align="center"><a href="https://jotnardev.github.io/edda/"><b>Website</b></a> · <a href="README.es.md"><b>Español</b></a></p>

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

### Undo anything, even weeks later

Tags, covers, lyrics, renames: the history keeps what was there before.

<img src="docs/screenshots/en-history.webp" alt="Undo anything, even weeks later" width="800">

Also: batch edits with a diff, genres cleanup, discographies with what you are missing, duplicates, ReplayGain,
Navidrome playlists, MP3 · FLAC · M4A · Ogg · Opus, made for the desktop, English and Spanish.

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
