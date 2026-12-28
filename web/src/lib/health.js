// The rules behind the health score, the review queue and "complete": no browser or interface code, so they can be tested.

/** What counts unless Settings says otherwise: the albums. Artist extras and synchronized lyrics are a choice. */
export const DEFAULT_CHECKS = ['cover', 'mb', 'genre', 'tags', 'lyrics'];

export const lyDone = (ly) => (ly ? ly.synced + ly.instrumental : 0);
export const lyTotal = (ly) => (ly ? ly.synced + ly.instrumental + ly.plain + ly.none : 0);
/** Songs that have the lyrics asked of them: any kind, or synchronized ones with 'synced'. Instrumentals need none. */
export const lyCovered = (ly, checks) => (ly ? lyDone(ly) + (checks.includes('synced') ? 0 : ly.plain) : 0);
export const lyricsFull = (al, checks) => lyTotal(al.ly) > 0 && lyCovered(al.ly, checks) === lyTotal(al.ly);
export const factsOk = (a) => Object.values(a.facts).every(Boolean);

const ALBUM = { cover: (al) => al.cover, mb: (al) => al.mb, genre: (al) => al.genre, tags: (al) => !al.problems.length, lyrics: lyricsFull };
const ARTIST = { photo: (a) => a.photo, summary: (a) => a.summary, facts: factsOk, logo: (a) => a.logo };

const run = (rules, item, checks, skald) => Object.entries(rules)
  .filter(([k]) => checks.includes(k) && (k !== 'logo' || skald))
  .map(([, ok]) => !!ok(item, checks));

/** One pass or fail for every chosen check of every album and artist. */
export const results = (dash, checks, skald) => dash.artists.flatMap((a) => [
  ...a.albums.flatMap((al) => run(ALBUM, al, checks, skald)),
  ...run(ARTIST, a, checks, skald),
]);

export const score = (r) => (r.length ? Math.round((100 * r.filter(Boolean).length) / r.length) : 100);

export const artistComplete = (a, checks, skald) => (!a.disco || a.disco.have === a.disco.total)
  && results({ artists: [a] }, checks, skald).every(Boolean);
