<script>
  import { tick } from 'svelte';
  import { t } from '../lib/i18n.js';
  import { play, player } from '../lib/player.svelte.js';
  import { app } from '../lib/state.svelte.js';
  import IconButton from '../lib/ui/IconButton.svelte';
  import { fmtLen, LABELS } from '../lib/util.js';
  import LyricsState from './LyricsState.svelte';

  let { ed, focus = '', onlyrics } = $props();
  const L = LABELS();
  const songs = $derived(ed.data.tracks.map((x) => ({ file: x.file, title: x.tags.title, artist: x.tags.artist, length: x.length })));
  const sounding = (file) => player.file === file && player.playing;
  const format = (tr) => [tr.name.split('.').pop().toUpperCase(), tr.bitrate].filter(Boolean).join(' · ');
  const MAIN_ALBUM = ['album', 'albumartist', 'date', 'genre', 'originaldate', 'organization'];
  const MAIN_TRACK = ['tracknumber', 'discnumber', 'title', 'artist'];
  const extraAlbum = $derived(ed.data.album_fields.filter((f) => !MAIN_ALBUM.includes(f)));
  const extraTrack = $derived(ed.data.track_fields.filter((f) => !MAIN_TRACK.includes(f)));
  let open = $state({});
  let moreAlbum = $state(false);
  const genres = $derived([...new Set(app.albums.flatMap((a) => String(a.genre || '').split(';').map((g) => g.trim()).filter(Boolean)))].sort());

  $effect(() => {
    if (!focus) return;
    if (extraAlbum.includes(focus)) moreAlbum = true;
    tick().then(() => {
      const el = document.querySelector(`[data-af="${focus}"]`);
      el?.focus(); el?.scrollIntoView({ block: 'center' });
    });
  });
</script>

<section class="card album" aria-label={t('Album')} title={t('Applies to every track')}>
  <div class="main">
    {#each MAIN_ALBUM as f (f)}
      {const v = $derived(ed.albumVal(f))}
      <label class="field"><span>{L[f] || f}</span>
        <input data-af={f} value={v ?? ''} placeholder={v === null ? t('(differs between tracks)') : ''} class={{changed: ed.albumChanged(f)}} list={f === 'genre' ? 'genre-list' : undefined} oninput={(e) => ed.setAlbum(f, e.currentTarget.value)} readonly={app.cfg.readOnly} />
      </label>
    {/each}
    <button type="button" class="more" onclick={() => (moreAlbum = !moreAlbum)} aria-expanded={moreAlbum}>
      {moreAlbum ? t('Fewer album fields') : t('More album fields')} ({extraAlbum.length})
    </button>
  </div>
  <datalist id="genre-list">{#each genres as g (g)}<option value={g}></option>{/each}</datalist>
  {#if moreAlbum}
    <div class="grid-fields">
      {#each extraAlbum as f (f)}
        {const v = $derived(ed.albumVal(f))}
        <label class="field"><span>{L[f] || f}</span>
          <input data-af={f} value={v ?? ''} placeholder={v === null ? t('(differs between tracks)') : ''} class={{changed: ed.albumChanged(f)}} oninput={(e) => ed.setAlbum(f, e.currentTarget.value)} readonly={app.cfg.readOnly} />
        </label>
      {/each}
    </div>
  {/if}
</section>

<section class="card tracks">
  <h3 class="sr">{t('Tracks')}</h3>
  <div class="thead" aria-hidden="true"><span></span><span>#</span><span>{t('Disc')}</span><span>{t('Title')}</span><span>{t('Artist')}</span><span>{t('Format')}</span><span class="len">{t('Time')}</span><span>{t('Lyrics')}</span><span></span></div>
  {#each ed.data.tracks as tr, i (tr.file)}
    <div class={['trow', {now: player.file === tr.file}]}>
      <span class="pl"><IconButton icon={sounding(tr.file) ? 'pause' : 'play_arrow'} label={sounding(tr.file) ? t('Pause') : t('Play')} size={32} onclick={() => play(songs, i)} /></span>
      <input class={['input', 'num', {changed: ed.trackChanged(i, 'tracknumber')}]} aria-label="#" value={ed.trackVal(i, 'tracknumber')} oninput={(e) => ed.setTrack(i, 'tracknumber', e.currentTarget.value)} readonly={app.cfg.readOnly} />
      <input class={['input', 'num', {changed: ed.trackChanged(i, 'discnumber')}]} aria-label={t('Disc')} value={ed.trackVal(i, 'discnumber')} oninput={(e) => ed.setTrack(i, 'discnumber', e.currentTarget.value)} readonly={app.cfg.readOnly} />
      <div class="ttl" title={tr.name}>
        <input class={['input', {changed: ed.trackChanged(i, 'title')}]} aria-label={t('Title')} placeholder={t('No title')} value={ed.trackVal(i, 'title')} oninput={(e) => ed.setTrack(i, 'title', e.currentTarget.value)} readonly={app.cfg.readOnly} />
        <span class={['file tiny muted ellipsis', {warn: tr.error || tr.writable === false}]}>{tr.name}{tr.bitrate ? ' · ' + tr.bitrate + ' kbps' : ''}{#if tr.error} · <span class="err">{tr.error}</span>{/if}{#if tr.writable === false} · <span class="err">{t('not writable')}</span>{/if}</span>
      </div>
      <input class={['input', 'art', {changed: ed.trackChanged(i, 'artist')}]} aria-label={t('Artist')} placeholder={t('No artist')} value={ed.trackVal(i, 'artist')} oninput={(e) => ed.setTrack(i, 'artist', e.currentTarget.value)} readonly={app.cfg.readOnly} />
      <span class="fmt small muted ellipsis">{format(tr)}</span>
      <span class="len small muted">{fmtLen(tr.length)}</span>
      <span class="ly"><LyricsState track={tr} onclick={() => onlyrics(i)} /></span>
      <IconButton icon={open[i] ? 'keyboard_arrow_up' : 'more_horiz'} label={t('More fields')} onclick={() => (open[i] = !open[i])} />
      {#if open[i]}
        <div class="extra grid-fields">
          <p class="small muted name">{tr.name}</p>
          {#each extraTrack as f (f)}
            <label class="field"><span>{L[f] || f}</span>
              <input value={ed.trackVal(i, f)} class={{changed: ed.trackChanged(i, f)}} oninput={(e) => ed.setTrack(i, f, e.currentTarget.value)} readonly={app.cfg.readOnly} />
            </label>
          {/each}
        </div>
      {/if}
    </div>
  {/each}
</section>

<style>
  .main { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 8px; align-items: end; }
  .album :global(.grid-fields) { margin-top: 12px; }
  .more { border: 0; background: transparent; color: var(--primary-text); font-weight: 600; height: 40px; font-size: 13px; text-align: left; }
  .tracks { padding: 12px 8px; }
  .thead, .trow { display: grid; grid-template-columns: 32px 52px 52px minmax(0, 2fr) minmax(0, 1.2fr) 96px 72px 128px 40px; gap: 8px; align-items: center; }
  .thead { padding: 0 8px 4px; font-size: 12px; font-weight: 600; color: var(--outline); text-transform: uppercase; letter-spacing: .06em; }
  .trow { padding: 1px 8px; border-radius: 12px; }
  .trow:hover { background: color-mix(in srgb, var(--on) 3%, transparent); }
  .trow .input { height: 34px; padding: 0 10px; border-radius: 10px; background: transparent; }
  .trow .input:hover { background: var(--s-high); }
  .trow .input:focus { background: var(--s-highest); }
  .trow > :global(.ib) { height: 34px; }
  .trow.now { background: var(--s-high); }
  .num { text-align: center; padding: 0 4px !important; }
  .ttl { min-width: 0; display: flex; flex-direction: column; }
  .file { padding: 0 10px; }
  .len { text-align: right; font-variant-numeric: tabular-nums; }
  .extra { grid-column: 1 / -1; padding: 8px 8px 16px; }
  .name { grid-column: 1 / -1; margin: 0; overflow-wrap: anywhere; }
  @media (min-width: 841px) {
    .album { padding: 10px 12px; }
    .main :global(input) { height: 36px; border-radius: 10px; }
    .main span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  }
  @media (min-width: 1200px) { .main { grid-template-columns: minmax(0, 2fr) minmax(0, 1.5fr) minmax(0, 1.2fr) minmax(0, 1.5fr) repeat(2, minmax(0, 1fr)) auto; } }
  /* The file name is in the tooltip and under "More fields"; a line of its own only when something is wrong. */
  @media (min-width: 1001px) { .file:not(.warn) { display: none; } }
  @media (max-width: 1000px) {
    .thead { display: none; }
    .trow { grid-template-columns: 52px minmax(0, 1fr) 40px; grid-template-areas: 'n t m' 'p a m' 'p l m'; row-gap: 2px; background: var(--s); margin-bottom: 8px; padding: 8px; }
    .trow > :nth-child(1) { grid-area: p; justify-self: center; align-self: start; }
    .trow > :nth-child(2) { grid-area: n; align-self: start; }
    .trow > :nth-child(3) { display: none; }
    .trow .input { height: 44px; }
    .ttl { grid-area: t; }
    .art { grid-area: a; }
    .fmt, .len { display: none; }
    .ly { grid-area: l; padding-left: 12px; }
    .trow > :global(.ib) { grid-area: m; align-self: start; height: 40px; }
    .extra { grid-column: 1 / -1; grid-row: 4; }
  }
</style>
