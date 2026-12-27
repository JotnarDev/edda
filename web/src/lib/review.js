// Library health and the review queue, both worked out from /api/dashboard.
import { t, tServer } from './i18n.js';

export const lyDone = (ly) => (ly ? ly.synced + ly.instrumental : 0);
export const lyTotal = (ly) => (ly ? ly.synced + ly.instrumental + ly.plain + ly.none : 0);
export const lyricsFull = (al) => lyTotal(al.ly) > 0 && lyDone(al.ly) === lyTotal(al.ly);
export const factsOk = (a) => Object.values(a.facts).every(Boolean);

/** Share of checks that pass, 0..100, and the counts behind it. */
export function health(dash, cfg) {
  if (!dash) return null;
  const A = dash.artists, albums = A.flatMap((a) => a.albums);
  const checks = [
    ...albums.flatMap((al) => [al.cover, al.mb, al.genre, !al.problems.length, lyricsFull(al)]),
    ...A.flatMap((a) => [a.photo, a.summary, factsOk(a), ...(cfg.skald ? [a.logo] : [])]),
  ];
  const ok = checks.filter(Boolean).length;
  const tracks = albums.reduce((s, al) => s + lyTotal(al.ly), 0);
  return {
    score: checks.length ? Math.round((100 * ok) / checks.length) : 100,
    artists: A.length, albums: albums.length, tracks,
    withLyrics: albums.reduce((s, al) => s + lyDone(al.ly), 0),
    matched: albums.filter((al) => al.mb).length,
    covers: albums.filter((al) => al.cover).length,
    tagsOk: albums.filter((al) => !al.problems.length).length,
    photos: A.filter((a) => a.photo).length,
  };
}

// Kinds of problem, most urgent first. fix: what the quick button does.
export const KINDS = {
  tags: { label: () => t('Tag problems'), icon: 'sell', tone: 'bad', rank: 0 },
  cover: { label: () => t('No cover'), icon: 'image', tone: 'warn', rank: 1 },
  coverq: { label: () => t('Low-quality cover'), icon: 'image', tone: 'neutral', rank: 6 },
  mb: { label: () => t('Not matched on MusicBrainz'), icon: 'travel_explore', tone: 'warn', rank: 2 },
  lyrics: { label: () => t('Missing lyrics'), icon: 'lyrics', tone: 'warn', rank: 3 },
  genre: { label: () => t('No genre'), icon: 'category', tone: 'warn', rank: 4 },
  photo: { label: () => t('No artist photo'), icon: 'person', tone: 'warn', rank: 5 },
  facts: { label: () => t('Artist info incomplete'), icon: 'info', tone: 'neutral', rank: 6 },
  summary: { label: () => t('No artist summary'), icon: 'notes', tone: 'neutral', rank: 7 },
  logo: { label: () => t('No logo'), icon: 'title', tone: 'neutral', rank: 8 },
  disco: { label: () => t('Discography incomplete'), icon: 'album', tone: 'neutral', rank: 9 },
};

/** Every open problem as one item: { id, kind, title, sub, artist, album, first, cv, detail }. */
export function queue(dash, cfg) {
  if (!dash) return [];
  const out = [];
  for (const a of dash.artists) {
    for (const al of a.albums) {
      const base = { artist: a.name, album: al.path, first: al.first, cv: al.cv, title: al.album, sub: `${a.name}${al.date ? ' · ' + al.date : ''}` };
      if (al.problems.length) out.push({ ...base, id: 'tags:' + al.path, kind: 'tags', detail: al.problems.map(tServer).join(', ') });
      if (!al.cover) out.push({ ...base, id: 'cover:' + al.path, kind: 'cover' });
      else if (al.cq) out.push({ ...base, id: 'coverq:' + al.path, kind: 'coverq', detail: al.cq === 'small' ? t('The cover is under 500 px') : t('The cover is heavily compressed') });
      if (!al.mb) out.push({ ...base, id: 'mb:' + al.path, kind: 'mb' });
      if (lyTotal(al.ly) && !lyricsFull(al)) {
        out.push({ ...base, id: 'lyrics:' + al.path, kind: 'lyrics', detail: t('{d} of {n} songs have synced lyrics', { d: lyDone(al.ly), n: lyTotal(al.ly) }) });
      }
      if (!al.genre) out.push({ ...base, id: 'genre:' + al.path, kind: 'genre' });
    }
    const base = { artist: a.name, title: a.name, sub: t('Artist'), isArtist: true, photo: a.photo };
    if (!a.photo) out.push({ ...base, id: 'photo:' + a.name, kind: 'photo' });
    if (!factsOk(a)) {
      const miss = Object.entries(a.facts).filter(([, v]) => !v).map(([k]) => ({ started: t('years'), country: t('country'), type: t('type'), genre: t('genre') })[k]);
      out.push({ ...base, id: 'facts:' + a.name, kind: 'facts', detail: t('Missing: {list}', { list: miss.join(', ') }) });
    }
    if (!a.summary && cfg.ai) out.push({ ...base, id: 'summary:' + a.name, kind: 'summary' });
    if (!a.logo && cfg.skald) out.push({ ...base, id: 'logo:' + a.name, kind: 'logo' });
    if (a.disco && a.disco.total && a.disco.have < a.disco.total) {
      out.push({ ...base, id: 'disco:' + a.name, kind: 'disco',
        detail: t('Missing: {list}', { list: a.disco.missing.map((m) => `${m.title}${m.year ? ' (' + m.year + ')' : ''}`).join(', ') }) });
    }
  }
  return out.sort((x, y) => KINDS[x.kind].rank - KINDS[y.kind].rank);
}

const SKIP_KEY = 'reviewSkipped';
export const skipped = () => new Set(JSON.parse(localStorage.getItem(SKIP_KEY) || '[]'));
export function skip(id, on = true) {
  const s = skipped();
  if (on) s.add(id); else s.delete(id);
  localStorage.setItem(SKIP_KEY, JSON.stringify([...s]));
}
export const clearSkipped = () => localStorage.removeItem(SKIP_KEY);
