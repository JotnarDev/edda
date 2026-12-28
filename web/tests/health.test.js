import assert from 'node:assert/strict';
import { test } from 'node:test';
import { lyCovered, lyricsFull } from '../src/lib/health.js';

const al = (ly) => ({ ly: { synced: 0, plain: 0, instrumental: 0, none: 0, ...ly } });

test('plain lyrics are lyrics: an album does not need them synchronized', () => {
  assert.equal(lyricsFull(al({ synced: 3, plain: 2, instrumental: 1 })), true);
  assert.equal(lyCovered(al({ synced: 3, plain: 2, instrumental: 1 }).ly), 6);
});

test('a song without any lyrics leaves the album incomplete', () => {
  assert.equal(lyricsFull(al({ synced: 3, none: 1 })), false);
  assert.equal(lyricsFull(al({})), false);
});
