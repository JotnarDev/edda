// Lyrics lines and LRC timestamps.

/** The sung lines of a text: without timestamps, [ar:…]-style tags or empty lines. */
export const plainLines = (text) => text.split('\n')
  .map((l) => l.replace(/^(\s*\[\d{1,3}:\d{2}([.:]\d{1,3})?\])+/, '').trim())
  .filter((l) => l && !/^\[[a-z]+:.*\]$/i.test(l));

/** Seconds as mm:ss.xx. */
export function stamp(s) {
  const c = Math.max(0, Math.round(s * 100));
  const two = (n) => String(n).padStart(2, '0');
  return `${two(Math.floor(c / 6000))}:${two(Math.floor(c / 100) % 60)}.${two(c % 100)}`;
}

export const toLrc = (lines, times) => lines.map((l, i) => `[${stamp(times[i])}]${l}`).join('\n');
