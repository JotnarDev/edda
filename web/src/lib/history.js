import { t, tn, tServer } from './i18n.js';

/** One line saying what a history entry changed. */
export function historyText(h) {
  switch (h.kind) {
    case 'artist': return t('Artist photo');
    case 'logo': return t('Artist logo');
    case 'artist-info': return t('Artist info');
    case 'genre': return tServer(h.what || t('Genre'));
    case 'replaygain': return `ReplayGain · ${tn(h.files, '{n} file', '{n} files')}`;
    case 'nfo': return `NFO · ${tn(h.files, '{n} file', '{n} files')}`;
    case 'duplicate': return h.what ? t('Set aside as repeated: {file}', { file: h.what }) : t('Duplicate copy set aside');
    case 'rename': return h.what ? t('Moved from {path}', { path: h.what }) : t('Files renamed');
    case 'lyrics': return [t('Lyrics'), h.what ? tServer(h.what) : '', h.lyrics > 1 ? tn(h.lyrics, '{n} song', '{n} songs') : ''].filter(Boolean).join(' · ');
    default: return (h.what ? tServer(h.what) + ' · ' : '') + tn(h.files, 'Tags of {n} file', 'Tags of {n} files') + (h.cover ? ' · ' + t('cover') : '');
  }
}
// icons: person title info category lyrics image sell drive_file_move graphic_eq file_copy description
export const historyIcon = (h) => ({ artist: 'person', logo: 'title', 'artist-info': 'info', genre: 'category', lyrics: 'lyrics', rename: 'drive_file_move', replaygain: 'graphic_eq', duplicate: 'file_copy', nfo: 'description' })[h.kind] || (h.cover ? 'image' : 'sell');
