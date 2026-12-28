#!/bin/sh
# Runs the tests, then the linter, in a throwaway python:3.13 container (the same Python as the image).
# Usage: scripts/test.sh [pytest args]     e.g. scripts/test.sh -k undo -x
set -e
cd "$(dirname "$0")/.."
exec docker run --rm -v "$PWD:/src" -w /src -v music-tags-pip:/root/.cache/pip -v edda-apk:/etc/apk/cache \
  -e PYTHONDONTWRITEBYTECODE=1 python:3.13-alpine sh -c \
  "apk add -q ffmpeg flac chromaprint && pip install -q --root-user-action=ignore -r requirements-dev.txt && python -m pytest -p no:cacheprovider $* ; s=\$?; ruff check --output-format concise . || s=1; exit \$s"
