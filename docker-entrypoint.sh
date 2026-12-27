#!/bin/sh
# Runs Edda as PUID:PGID (default 1000:1000) so the files it writes belong to you, not root.
# The music files must be writable by that user; PUID=0 keeps root (not recommended).
set -e
PUID="${PUID:-1000}"
PGID="${PGID:-1000}"
DATA_DIR="${DATA_DIR:-/data}"

if [ "$(id -u)" = "0" ] && [ "$PUID" != "0" ]; then
  mkdir -p "$DATA_DIR"
  # Only the data folder is taken over; the music folder is never chowned.
  if [ "$(stat -c %u:%g "$DATA_DIR")" != "$PUID:$PGID" ]; then
    chown -R "$PUID:$PGID" "$DATA_DIR"
  fi
  exec su-exec "$PUID:$PGID" "$@"
fi
exec "$@"
