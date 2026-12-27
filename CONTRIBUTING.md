# Contributing

Bug reports, ideas, translations and code are all welcome. For anything large, open an issue first so we can agree on
it before you spend time.

## Run it

```bash
scripts/test.sh                      # pytest + ruff in a python:3.13 container
cd web && npm ci && npm run dev      # the interface on :5173, with /api sent to Edda on 127.0.0.1:8000
npm run check && node scripts/i18n.mjs --check
```

## Rules of the house

- An album is a folder.
- **Every change to a music file can be undone from the history.** No exceptions.
- MusicBrainz is the only source of metadata; anything applied automatically must be a sure match.
- Tests mock every outside service (respx); the audio in `tests/fixtures` is silence.
- Interface texts are written in English with `t('…')`; add the Spanish one to `web/public/i18n/es.json`.
- Never commit `.env` or keys, and do not attach copyrighted music or covers to issues or tests.

By contributing you agree that your work is published under the [AGPL-3.0](LICENSE).
