// Long tasks that keep going while you move around the app: lyrics for many albums (one request per album).
import { api, post } from './api.js';
import { t, tn, tServer } from './i18n.js';
import { app, fail, loadDash, toast } from './state.svelte.js';

export const lyricsJob = $state({ running: false, done: 0, total: 0, current: '', stop: false, found: 0, errors: 0 });

/** Ask LRCLIB for every album in `paths`, one after another. */
export async function fetchLyrics(paths) {
  if (lyricsJob.running || !paths.length) return;
  Object.assign(lyricsJob, { running: true, done: 0, total: paths.length, current: '', stop: false, found: 0, errors: 0 });
  try {
    for (const p of paths) {
      if (lyricsJob.stop) break;
      lyricsJob.current = app.albums.find((a) => a.path === p)?.album || p;
      try {
        const r = await post('/api/lyrics/fetch-album', { album: p });
        lyricsJob.found += r.synced + r.plain + r.instrumental;
      } catch { lyricsJob.errors += 1; }
      lyricsJob.done += 1;
    }
  } finally {
    lyricsJob.running = false;
    lyricsJob.current = '';
    toast(t('Lyrics: {n} songs found in {a} albums.', { n: lyricsJob.found, a: lyricsJob.done }));
    loadDash();
  }
}

export const gainJob = $state({ running: false, done: 0, total: 0 });

/** ReplayGain for the albums in `paths`, on the server; this only follows it. */
export async function replayGain(paths) {
  if (gainJob.running || !paths.length) return;
  Object.assign(gainJob, { running: true, done: 0, total: paths.length });
  try {
    await post('/api/replaygain', { albums: paths });
    let st;
    do {
      await new Promise((r) => setTimeout(r, 1000));
      st = await api('/api/replaygain');
      Object.assign(gainJob, { done: st.done, total: st.total });
    } while (st.running);
    toast(paths.length === 1 && st.log.length ? tServer(st.log[0]) : t('ReplayGain finished: {n} albums checked.', { n: st.done }));
  } catch (e) { fail(e); } finally { gainJob.running = false; }
}

/** album.nfo and artist.nfo for the albums in `paths`. */
export async function writeNfo(paths) {
  try {
    const r = await post('/api/nfo', { albums: paths });
    const said = [tn(r.written, '{n} NFO file written.', '{n} NFO files written.')];
    if (r.theirs) said.push(tn(r.theirs, '{n} left alone: another program wrote it.', '{n} left alone: another program wrote them.'));
    if (r.errors.length) said.push(r.errors[0]);
    toast(said.join(' '));
  } catch (e) { fail(e); }
}
