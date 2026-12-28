/** Which of the three a MusicBrainz edition is, from its format text ("CD", "12\" Vinyl", "CD, DVD-Video"). */
export const MEDIA = ['vinyl', 'cd', 'digital', 'other'];

export function mediaKinds(format) {
  const out = new Set();
  for (const f of String(format || '').split(', ')) {
    out.add(/vinyl/i.test(f) ? 'vinyl' : /CD/.test(f) ? 'cd' : /digital/i.test(f) ? 'digital' : 'other');
  }
  return [...out];
}
