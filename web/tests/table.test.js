import assert from 'node:assert/strict';
import test from 'node:test';

import { applyFilter, EMPTY_FILTER, formatText, quality, saveBodies, select, sortRows, toRows } from '../src/lib/table/data.js';

const rows = toRows({
  columns: ['file', 'folder', 'title', 'artist', 'albumartist', 'album', 'tracknumber', 'discnumber', 'date', 'genre', 'composer', 'format', 'bitrate', 'rate', 'bits'],
  rows: [
    ['a/2.flac', 'a', 'Blue in Green', 'Miles', '', 'Kind of Blue', '2', '', '1959-08-17', 'Jazz; Modal', 'Davis', 'FLAC', 900, 96000, 24],
    ['a/10.flac', 'a', 'So What', 'Miles', '', 'Kind of Blue', '10', '', '1959', 'Jazz', 'Davis', 'FLAC', 800, 44100, 16],
    ['b/1.mp3', 'b', 'Plástico', 'Rubén', '', 'Siembra', '1', '', '1978', 'Salsa', 'Blades', 'MP3', 320, 44100, null],
  ],
});
const only = (patch) => applyFilter(rows, { ...EMPTY_FILTER(), ...patch }).map((r) => r.file);

test('quality and how a format is written', () => {
  assert.deepEqual(rows.map(quality), ['hires', 'lossless', 'high']);
  assert.deepEqual(rows.map(formatText), ['FLAC 24/96', 'FLAC 16/44', 'MP3 320']);
});

test('filters combine', () => {
  assert.deepEqual(only({ genre: ['Jazz', 'Salsa'], format: ['FLAC'] }), ['a/2.flac', 'a/10.flac']);
  assert.deepEqual(only({ from: '1960', to: '1980' }), ['b/1.mp3']);
  assert.deepEqual(only({ text: 'plastico ruben' }), ['b/1.mp3']);
  assert.deepEqual(only({ composer: ['Davis'], quality: ['hires'] }), ['a/2.flac']);
});

test('track numbers sort as numbers', () => {
  assert.deepEqual(sortRows(rows, 'tracknumber').map((r) => r.tracknumber), ['1', '2', '10']);
  assert.deepEqual(sortRows(rows, 'title', -1).map((r) => r.title), ['So What', 'Plástico', 'Blue in Green']);
});

test('ctrl toggles and shift selects a range', () => {
  const keys = ['a', 'b', 'c', 'd'];
  assert.deepEqual([...select(new Set(), keys, null, 1)], ['b']);
  assert.deepEqual([...select(new Set(['a']), keys, 'a', 2, { ctrl: true })], ['a', 'c']);
  assert.deepEqual([...select(new Set(['a', 'c']), keys, 'c', 2, { ctrl: true })], ['a']);
  assert.deepEqual([...select(new Set(['d']), keys, 'a', 2, { shift: true })], ['a', 'b', 'c']);
});

test('edits are saved album by album', () => {
  const edits = new Map([['a/2.flac', { genre: 'Modal' }], ['b/1.mp3', { title: 'x' }], ['a/10.flac', { genre: 'Modal' }]]);
  assert.deepEqual(saveBodies(edits, rows).map((b) => [b.album, b.changes.length]), [['a', 2], ['b', 1]]);
});
