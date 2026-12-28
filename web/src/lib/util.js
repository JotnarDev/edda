import { t } from './i18n.js';

export const enc = encodeURIComponent;
export const fmtLen = (s) => (s ? `${Math.floor(s / 60)}:${String(Math.round(s) % 60).padStart(2, '0')}` : '');
export function fmtDur(s) {
  if (!s) return '';
  const h = Math.floor(s / 3600), m = Math.round((s % 3600) / 60);
  return h ? t('{h} h {m} min', { h, m }) : t('{m} min', { m });
}
export const coverUrl = (first, size = 300, cv = 0) => `/api/cover?file=${enc(first)}&size=${size}&v=${cv || 0}`;
export const artistImg = (name, size = 0, stamp = 0) => `/api/artist/image?name=${enc(name)}${size ? '&size=' + size : ''}${stamp ? '&t=' + stamp : ''}`;

// Tonal pairs (container, on-container) from the shared palette, picked by name so each album keeps its colour.
const TONES = [
  ['#5C4300', '#FFDEA8'], ['#14605A', '#B4F1E5'], ['#46518C', '#DDE1FF'], ['#5C1D1A', '#FFDAD6'],
  ['#364379', '#DDE1FF'], ['#0E4A44', '#A0F2E4'], ['#3A3F55', '#C2C5DD'], ['#5A1632', '#FFD9E2'],
];
export function tone(name = '') {
  let h = 0;
  for (const c of String(name)) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return TONES[h % TONES.length];
}
export const initials = (s = '') => (String(s).replace(/^(the|los|las|el|la|les|die)\s+/i, '').trim()[0] || '?').toUpperCase();

/** An image file from an input, drop or paste -> { data (base64 URL), preview (blob URL) }. */
export function readImage(file, maxBytes = 25e6) {
  return new Promise((resolve, reject) => {
    if (!file || !(file.type.startsWith('image/') || file.name?.toLowerCase().endsWith('.svg'))) {
      reject(new Error(t('Pick an image file (JPG, PNG, WebP).'))); return;
    }
    if (file.size > maxBytes) { reject(new Error(t('Image larger than {n} MB.', { n: Math.round(maxBytes / 1e6) }))); return; }
    const fr = new FileReader();
    fr.onload = () => resolve({ data: fr.result, preview: URL.createObjectURL(file) });
    fr.onerror = () => reject(fr.error);
    fr.readAsDataURL(file);
  });
}
export const imageFromClipboard = (e) => [...(e.clipboardData?.items || [])].find((i) => i.type.startsWith('image/'))?.getAsFile();

export function timeAgo(ts) {
  const d = typeof ts === 'string' ? new Date(ts.replace(' ', 'T')) : new Date(ts);
  const s = (Date.now() - d.getTime()) / 1000;
  if (s < 60) return t('just now');
  if (s < 3600) return t('{n} min ago', { n: Math.floor(s / 60) });
  if (s < 86400) return t('{n} h ago', { n: Math.floor(s / 3600) });
  if (s < 86400 * 7) return t('{n} d ago', { n: Math.floor(s / 86400) });
  return d.toLocaleDateString();
}

export const LABELS = () => ({
  album: t('Album'), albumartist: t('Album artist'), date: t('Release date'), originaldate: t('Original date'), genre: t('Genre'),
  compilation: t('Compilation (1 = yes)'), musicbrainz_albumtype: t('Release type'), organization: t('Label'),
  catalognumber: t('Catalog number'), releasecountry: t('Country'), media: t('Media'), albumartistsort: t('Album artist sort'),
  albumsort: t('Album sort'), musicbrainz_albumid: t('MB release ID'), musicbrainz_releasegroupid: t('MB release group ID'),
  musicbrainz_albumartistid: t('MB album artist ID'), tracknumber: '#', discnumber: t('Disc'), title: t('Title'),
  artist: t('Artist'), artistsort: t('Artist sort'), titlesort: t('Title sort'), discsubtitle: t('Disc subtitle'),
  musicbrainz_trackid: t('MB recording ID'), musicbrainz_releasetrackid: t('MB track ID'), musicbrainz_artistid: t('MB artist ID'),
  composer: t('Composer'), conductor: t('Conductor'), performer: t('Performer (instrument)'), comment: t('Comment'),
  isrc: 'ISRC', bpm: 'BPM', rating: t('Rating (1–5)'),
});
