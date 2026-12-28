import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mediaKinds } from '../src/lib/media.js';

test('editions are vinyl, CD, digital or other', () => {
  assert.deepEqual(mediaKinds('12" Vinyl'), ['vinyl']);
  for (const cd of ['CD', 'SHM-CD', 'Enhanced CD', 'Hybrid SACD']) assert.deepEqual(mediaKinds(cd), ['cd'], cd);
  assert.deepEqual(mediaKinds('Digital Media'), ['digital']);
  assert.deepEqual(mediaKinds('CD, DVD-Video'), ['cd', 'other']); // a box is in both
  for (const x of ['Cassette', '?', '']) assert.deepEqual(mediaKinds(x), ['other'], x);
});
