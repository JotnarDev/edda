// What every screen shares: server config, the album index, the dashboard data and the toasts.
import { api, post } from './api.js';
import { t, tn, tServer } from './i18n.js';

export const app = $state({
  cfg: { ai: false, skald: false, translateTo: '', translateFile: '', navidrome: false, readOnly: false, fanart: false, version: '', build: '', replaygain: false, acoustid: false, lidarr: false },
  me: { user: null, auth: 'none', readOnly: false },
  albums: [],
  order: [], // album paths as the Library last listed them: j / k walk through this
  undone: 0, // bumped by every undo, so an open album reads its files again
  ready: false,
  when: 0,
  dash: null,
  stamp: 0, // bumped after a photo or cover changes, so <img> reload
  toasts: [],
  autofillOpen: false,
  navOpen: false,
});

let toastId = 0;
/** toast(text) or toast(text, { label, run }) for an action button such as Undo. */
export function toast(text, action = null, ms = 5000) {
  const id = ++toastId;
  app.toasts = [...app.toasts.slice(-2), { id, text, action }];
  setTimeout(() => dismiss(id), action ? ms + 3000 : ms);
}
export const dismiss = (id) => (app.toasts = app.toasts.filter((x) => x.id !== id));
export const fail = (err) => toast(t('Error: {msg}', { msg: err.message || err }));

export async function loadAlbums() {
  const d = await api('/api/albums');
  app.albums = d.albums;
  app.ready = d.ready;
  app.when = d.when || 0;
  if (!d.ready) setTimeout(loadAlbums, 3000);
  return d;
}
export async function loadDash() {
  app.dash = await api('/api/dashboard');
  return app.dash;
}
export async function refresh() {
  await Promise.all([loadAlbums(), loadDash()]);
}

/** Undo one history entry, with a toast; refreshes the shared data. */
export const undo = async (id) => restored(await post('/api/undo/' + id));
/** Undo the entries of one line of the history, newest first. */
export const undoGroup = async (ids) => restored(await post('/api/undo-group', { ids }));

async function restored(r) {
  const stopped = r.error ? [t('Undid {n} of {total}, then stopped.', { n: r.done, total: r.total }), tServer(r.error)] : [];
  toast([tn(r.restored, 'Restored {n} file.', 'Restored {n} files.'), ...(r.warnings || []).map(tServer), ...stopped].join(' '));
  app.stamp = Date.now();
  app.undone++;
  await refresh();
  return r;
}

export const trName = () => {
  if (!app.cfg.translateTo) return '';
  try { return new Intl.DisplayNames([document.documentElement.lang], { type: 'language' }).of(app.cfg.translateTo); } catch { return app.cfg.translateTo; }
};
