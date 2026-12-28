// The logic of the table view, free of the interface so that it can be tested with node.

/** The rows of /api/tracks (arrays) as objects. */
export const toRows = ({ columns, rows }) => rows.map((r) => Object.fromEntries(columns.map((c, i) => [c, r[i]])));

const LOSSLESS = new Set(['FLAC', 'WAV', 'AIFF', 'AIF', 'DSF', 'WV', 'APE']);

/** 'hires' | 'lossless' | 'high' | 'low'. M4A can be either: lossless ALAC runs far above what AAC reaches. */
export function quality(r) {
  if (LOSSLESS.has(r.format) || (r.format === 'M4A' && r.bitrate > 500)) {
    return r.format === 'DSF' || r.bits > 16 || r.rate > 48000 ? 'hires' : 'lossless';
  }
  return r.bitrate >= 256 ? 'high' : 'low';
}

/** "FLAC 24/96", "MP3 320". */
export function formatText(r) {
  const q = quality(r);
  if ((q === 'hires' || q === 'lossless') && r.bits && r.rate) return `${r.format} ${r.bits}/${Math.floor(r.rate / 1000)}`;
  return r.bitrate ? `${r.format} ${r.bitrate}` : r.format;
}

export const year = (r) => String(r.date || '').slice(0, 4);
export const genresOf = (r) => String(r.genre || '').split(';').map((g) => g.trim()).filter(Boolean);
export const composersOf = (r) => String(r.composer || '').split(';').map((g) => g.trim()).filter(Boolean);

/** What a song lacks, as keys of the interface's texts. */
export function problemsOf(r) {
  return [!r.title && 'no title', !r.artist && 'no artist', !r.album && 'no album', !r.tracknumber && 'missing track numbers',
    !year(r) && 'no year', r.writable === false && 'not writable'].filter(Boolean);
}

export const norm = (s) => String(s ?? '').normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

export const EMPTY_FILTER = () => ({ text: '', format: [], quality: [], genre: [], composer: [], from: '', to: '' });
export const isFiltering = (f) => !!(f.text || f.format.length || f.quality.length || f.genre.length || f.composer.length || f.from || f.to);

const haystacks = new WeakMap();
const haystack = (r) => {
  let h = haystacks.get(r);
  if (h === undefined) haystacks.set(r, (h = norm([r.title, r.artist, r.albumartist, r.album, r.genre, r.composer, r.file].join(' '))));
  return h;
};

/** Every filter must match; inside one filter, any of the chosen values. */
export function applyFilter(rows, f) {
  if (!isFiltering(f)) return rows;
  const words = norm(f.text).split(/\s+/).filter(Boolean);
  const format = new Set(f.format), qual = new Set(f.quality), genre = new Set(f.genre), composer = new Set(f.composer);
  const from = Number(f.from) || 0, to = Number(f.to) || 0;
  return rows.filter((r) => {
    if (format.size && !format.has(r.format)) return false;
    if (qual.size && !qual.has(quality(r))) return false;
    if (genre.size && !genresOf(r).some((g) => genre.has(g))) return false;
    if (composer.size && !composersOf(r).some((c) => composer.has(c))) return false;
    if (from || to) {
      const y = Number(year(r));
      if (!y || (from && y < from) || (to && y > to)) return false;
    }
    if (words.length) { const h = haystack(r); if (!words.every((w) => h.includes(w))) return false; }
    return true;
  });
}

/** [[value, how many songs], …] for the choices of a filter. */
export function choices(rows, valuesOf) {
  const n = new Map();
  for (const r of rows) for (const v of valuesOf(r)) n.set(v, (n.get(v) || 0) + 1);
  return [...n].sort((a, b) => a[0].localeCompare(b[0]));
}

const NUMERIC = new Set(['tracknumber', 'discnumber', 'bitrate', 'length']);
const collator = new Intl.Collator(undefined, { sensitivity: 'base', numeric: true });

/** Sorted copy. Ties keep the album order: folder, disc, track. */
export function sortRows(rows, key, dir = 1) {
  const value = key === 'format' ? formatText : (r) => r[key];
  const num = (v) => parseInt(v, 10) || 0;
  const main = NUMERIC.has(key) ? (a, b) => num(value(a)) - num(value(b)) : (a, b) => collator.compare(String(value(a) ?? ''), String(value(b) ?? ''));
  const album = (a, b) => collator.compare(a.folder, b.folder) || num(a.discnumber) - num(b.discnumber) || num(a.tracknumber) - num(b.tracknumber);
  return [...rows].sort((a, b) => dir * main(a, b) || album(a, b));
}

/** Click on a row: Ctrl toggles it, Shift selects from the anchor (and Ctrl+Shift adds that range). */
export function select(selected, keys, anchor, at, { ctrl = false, shift = false } = {}) {
  if (shift) {
    const from = Math.max(0, keys.indexOf(anchor));
    const out = new Set(ctrl ? selected : []);
    for (let i = Math.min(from, at); i <= Math.max(from, at); i++) out.add(keys[i]);
    return out;
  }
  const out = new Set(ctrl ? selected : []);
  if (ctrl && out.has(keys[at])) out.delete(keys[at]); else out.add(keys[at]);
  return out;
}

/** The pending edits (file -> {tag: value}) as one /api/save body per album. */
export function saveBodies(edits, rows) {
  const folder = new Map(rows.map((r) => [r.file, r.folder]));
  const out = new Map();
  for (const [file, tags] of edits) {
    const album = folder.get(file);
    if (album === undefined) continue;
    if (!out.has(album)) out.set(album, { album, changes: [] });
    out.get(album).changes.push({ file, tags });
  }
  return [...out.values()];
}
