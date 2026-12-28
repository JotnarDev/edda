import { fmtLen, LABELS } from '../util.js';
import { t, tServer } from '../i18n.js';
import { formatText, problemsOf } from './data.js';

/** Every column the table can show. edit: the tag a cell writes. off: hidden until asked for. */
export function columns() {
  const L = LABELS();
  return [
    { id: 'tracknumber', label: '#', width: '56px', edit: 'tracknumber' },
    { id: 'discnumber', label: L.discnumber, width: '60px', edit: 'discnumber', off: true },
    { id: 'title', label: L.title, width: 'minmax(160px, 2fr)', edit: 'title' },
    { id: 'artist', label: L.artist, width: 'minmax(110px, 1.2fr)', edit: 'artist' },
    { id: 'albumartist', label: L.albumartist, width: 'minmax(130px, 1.2fr)', edit: 'albumartist', off: true },
    { id: 'album', label: L.album, width: 'minmax(130px, 1.4fr)', edit: 'album' },
    { id: 'date', label: t('Date'), width: '100px', edit: 'date' },
    { id: 'genre', label: L.genre, width: 'minmax(90px, 1fr)', edit: 'genre' },
    { id: 'composer', label: L.composer, width: 'minmax(90px, 1fr)', edit: 'composer' },
    { id: 'format', label: t('Format'), width: '104px', text: formatText },
    { id: 'length', label: t('Time'), width: '92px', text: (r) => fmtLen(r.length), right: true },
    { id: 'lyrics', label: t('Lyrics'), width: '110px', off: true, text: (r) => tServer(r.lyrics || 'none') },
    { id: 'file', label: t('File name'), width: 'minmax(200px, 1.6fr)', off: true, text: (r) => r.file },
    { id: 'status', label: t('Status'), width: '80px', text: (r) => problemsOf(r).map(tServer).join(', ') },
  ];
}

const KEY = 'tableColumns';

/** The saved order and visibility, over the current list of columns (new ones keep their default). */
export function layout(all, saved = JSON.parse(localStorage.getItem(KEY) || '[]')) {
  const byId = new Map(all.map((c) => [c.id, c]));
  const out = saved.filter((s) => byId.has(s.id)).map((s) => ({ id: s.id, on: !!s.on }));
  const have = new Set(out.map((s) => s.id));
  all.forEach((c, i) => { if (!have.has(c.id)) out.splice(Math.min(i, out.length), 0, { id: c.id, on: !c.off }); });
  return out;
}
export const saveLayout = (list) => localStorage.setItem(KEY, JSON.stringify(list));
export const resetLayout = () => localStorage.removeItem(KEY);
