import assert from 'node:assert/strict';
import { test } from 'node:test';
import { artistComplete, DEFAULT_CHECKS, lyricsFull, results, score } from '../src/lib/health.js';

const ly = (v) => ({ synced: 0, plain: 0, instrumental: 0, none: 0, ...v });
const album = (v) => ({ cover: true, mb: true, genre: true, problems: [], ly: ly({ plain: 1 }), ...v });
const artist = (v) => ({ photo: false, logo: false, summary: false, facts: { started: false, country: false }, disco: null, albums: [album()], ...v });
const dash = (...artists) => ({ artists });

test('plain lyrics are lyrics unless synchronized ones are asked for', () => {
  const al = album({ ly: ly({ synced: 3, plain: 2, instrumental: 1 }) });
  assert.equal(lyricsFull(al, DEFAULT_CHECKS), true);
  assert.equal(lyricsFull(al, [...DEFAULT_CHECKS, 'synced']), false);
  assert.equal(lyricsFull(album({ ly: ly({ synced: 3, none: 1 }) }), DEFAULT_CHECKS), false);
  assert.equal(lyricsFull(album({ ly: ly() }), DEFAULT_CHECKS), false);
});

test('by default a missing photo, biography or logo takes nothing from the score', () => {
  assert.equal(score(results(dash(artist()), DEFAULT_CHECKS, true)), 100);
  assert.equal(artistComplete(artist(), DEFAULT_CHECKS, true), true);
});

test('what is chosen counts', () => {
  const r = results(dash(artist()), ['cover', 'photo'], false);
  assert.deepEqual(r, [true, false]);
  assert.equal(score(r), 50);
  assert.equal(artistComplete(artist(), ['photo'], false), false);
  assert.equal(artistComplete(artist({ photo: true }), ['photo'], false), true);
});

test('the logo only counts with Skald on, and nothing chosen is a full score', () => {
  assert.deepEqual(results(dash(artist()), ['logo'], false), []);
  assert.deepEqual(results(dash(artist()), ['logo'], true), [false]);
  assert.equal(score(results(dash(artist()), [], true)), 100);
});
