#!/bin/sh
# Regenerates the tiny silent audio files the tests copy into a fake library.
# Run from the repo root:  docker run --rm -v "$PWD/tests/fixtures:/out" -w /out alpine:3.20 sh make.sh
set -e
apk add --no-cache ffmpeg >/dev/null
gen() { ffmpeg -loglevel error -y -f lavfi -i anullsrc=r=44100:cl=stereo -t 1 "$@"; }
gen -c:a libmp3lame -b:a 64k silence.mp3
gen -c:a flac silence.flac
gen -c:a aac -b:a 64k silence.m4a
gen -c:a libopus -b:a 32k silence.opus
gen -c:a libvorbis -q:a 0 silence.ogg
chown "$(stat -c %u:%g make.sh)" silence.*  # not root-owned on the host
ls -l
