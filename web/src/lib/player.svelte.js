// One player for the whole app: a queue of songs from the list where Play was pressed. It keeps playing across screens.
import { t } from './i18n.js';
import { toast } from './state.svelte.js';
import { enc } from './util.js';

export const player = $state({ file: '', title: '', artist: '', playing: false, time: 0, duration: 0 });

let audio, queue = [], at = 0;

function element() {
  if (audio) return audio;
  audio = new Audio();
  audio.preload = 'auto';
  audio.onplay = () => (player.playing = true);
  audio.onpause = () => (player.playing = false);
  audio.ontimeupdate = () => (player.time = audio.currentTime);
  audio.ondurationchange = () => (player.duration = audio.duration || 0);
  audio.onended = () => step(1);
  audio.onerror = () => {
    player.playing = false;
    if (player.file) toast(t('This browser cannot play {format} files.', { format: player.file.split('.').pop().toUpperCase() }));
  };
  return audio;
}

function start() {
  const s = queue[at];
  Object.assign(player, { file: s.file, title: s.title || s.file.split('/').pop(), artist: s.artist || '', time: 0, duration: s.length || 0 });
  const a = element();
  a.src = '/api/audio?file=' + enc(s.file);
  a.play().catch(() => {}); // the error handler says why
}

/** songs: [{ file, title, artist, length }]. Pressing it again on the song that is loaded pauses or resumes. */
export function play(songs, index) {
  if (songs[index].file === player.file) return toggle();
  queue = songs; at = index;
  start();
}
export function toggle() {
  if (!player.file) return;
  const a = element();
  if (a.paused) a.play().catch(() => {}); else a.pause();
}
export function step(by) {
  if (!queue[at + by]) return;
  at += by;
  start();
}
export const seek = (seconds) => { if (audio) audio.currentTime = seconds; };
export function stop() {
  audio?.pause();
  if (audio) audio.removeAttribute('src');
  Object.assign(player, { file: '', playing: false });
}
