<script>
  import { t } from '../lib/i18n.js';
  import { app } from '../lib/state.svelte.js';
  import IconButton from '../lib/ui/IconButton.svelte';
  import { fmtLen, LABELS } from '../lib/util.js';
  import LyricsState from './LyricsState.svelte';

  let { ed, focus = '', onlyrics } = $props();
  const L = LABELS();
  const MAIN_ALBUM = ['album', 'albumartist', 'date', 'genre', 'originaldate', 'musicbrainz_albumtype', 'organization', 'compilation'];
  const MAIN_TRACK = ['tracknumber', 'discnumber', 'title', 'artist'];
  const extraAlbum = $derived(ed.data.album_fields.filter((f) => !MAIN_ALBUM.includes(f)));
  const extraTrack = $derived(ed.data.track_fields.filter((f) => !MAIN_TRACK.includes(f)));
  let open = $state({});
  let moreAlbum = $state(false);
  const genres = $derived([...new Set(app.albums.flatMap((a) => String(a.genre || '').split(';').map((g) => g.trim()).filter(Boolean)))].sort());

  $effect(() => {
    if (!focus) return;
    const el = document.querySelector(`[data-af="${focus}"]`);
    el?.focus(); el?.scrollIntoView({ block: 'center' });
  });
</script>

<section class="card">
  <div class="card-head"><h3>{t('Album')}</h3><span class="small muted">{t('Applies to every track')}</span></div>
  <div class="grid-fields">
    {#each MAIN_ALBUM as f (f)}
      {const v = $derived(ed.albumVal(f))}
      <label class="field"><span>{L[f] || f}</span>
        <input data-af={f} value={v ?? ''} placeholder={v === null ? t('(differs between tracks)') : ''} class={{changed: ed.albumChanged(f)}} list={f === 'genre' ? 'genre-list' : undefined} oninput={(e) => ed.setAlbum(f, e.currentTarget.value)} readonly={app.cfg.readOnly} />
      </label>
    {/each}
  </div>
  <datalist id="genre-list">{#each genres as g (g)}<option value={g}></option>{/each}</datalist>
  <button type="button" class="more" onclick={() => (moreAlbum = !moreAlbum)} aria-expanded={moreAlbum}>
    {moreAlbum ? t('Fewer album fields') : t('More album fields')} ({extraAlbum.length})
  </button>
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
  <div class="card-head"><h3>{t('Tracks')}</h3></div>
  <div class="thead" aria-hidden="true"><span>#</span><span>{t('Disc')}</span><span>{t('Title')}</span><span>{t('Artist')}</span><span>{t('Time')}</span><span>{t('Lyrics')}</span><span></span></div>
  {#each ed.data.tracks as tr, i (tr.file)}
    <div class="trow">
      <input class={['input', 'num', {changed: ed.trackChanged(i, 'tracknumber')}]} aria-label="#" value={ed.trackVal(i, 'tracknumber')} oninput={(e) => ed.setTrack(i, 'tracknumber', e.currentTarget.value)} readonly={app.cfg.readOnly} />
      <input class={['input', 'num', {changed: ed.trackChanged(i, 'discnumber')}]} aria-label={t('Disc')} value={ed.trackVal(i, 'discnumber')} oninput={(e) => ed.setTrack(i, 'discnumber', e.currentTarget.value)} readonly={app.cfg.readOnly} />
      <div class="ttl">
        <input class={['input', {changed: ed.trackChanged(i, 'title')}]} aria-label={t('Title')} placeholder={t('No title')} value={ed.trackVal(i, 'title')} oninput={(e) => ed.setTrack(i, 'title', e.currentTarget.value)} readonly={app.cfg.readOnly} />
        <span class="file tiny muted ellipsis">{tr.name}{tr.bitrate ? ' · ' + tr.bitrate + ' kbps' : ''}{#if tr.error} · <span class="err">{tr.error}</span>{/if}{#if tr.writable === false} · <span class="err">{t('not writable')}</span>{/if}</span>
      </div>
      <input class={['input', 'art', {changed: ed.trackChanged(i, 'artist')}]} aria-label={t('Artist')} placeholder={t('No artist')} value={ed.trackVal(i, 'artist')} oninput={(e) => ed.setTrack(i, 'artist', e.currentTarget.value)} readonly={app.cfg.readOnly} />
      <span class="len small muted">{fmtLen(tr.length)}</span>
      <span class="ly"><LyricsState track={tr} onclick={() => onlyrics(i)} /></span>
      <IconButton icon={open[i] ? 'keyboard_arrow_up' : 'more_horiz'} label={t('More fields')} onclick={() => (open[i] = !open[i])} />
      {#if open[i]}
        <div class="extra grid-fields">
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
  .more { border: 0; background: transparent; color: var(--primary-text); font-weight: 600; padding: 16px 0 8px; font-size: 14px; }
  .tracks { padding: 20px 16px; }
  .tracks .card-head { padding: 0 8px; }
  .thead, .trow { display: grid; grid-template-columns: 64px 64px minmax(0, 2fr) minmax(0, 1.2fr) 72px 128px 40px; gap: 8px; align-items: center; }
  .thead { padding: 0 8px 8px; font-size: 12px; font-weight: 600; color: var(--outline); text-transform: uppercase; letter-spacing: .06em; }
  .trow { padding: 6px 8px; border-radius: 18px; }
  .trow:hover { background: color-mix(in srgb, var(--on) 3%, transparent); }
  .trow .input { height: 44px; padding: 0 12px; border-radius: 14px; background: transparent; }
  .trow .input:hover { background: var(--s-high); }
  .trow .input:focus { background: var(--s-highest); }
  .num { text-align: center; padding: 0 4px !important; }
  .ttl { min-width: 0; display: flex; flex-direction: column; }
  .file { padding: 0 12px; }
  .len { text-align: right; font-variant-numeric: tabular-nums; }
  .extra { grid-column: 1 / -1; padding: 12px 8px 16px; }
  @media (max-width: 1000px) {
    .thead { display: none; }
    .trow { grid-template-columns: 52px minmax(0, 1fr) 40px; grid-template-areas: 'n t m' 'n a m' 'n l m'; row-gap: 2px; background: var(--s); margin-bottom: 8px; padding: 8px; }
    .trow > :nth-child(1) { grid-area: n; align-self: start; }
    .trow > :nth-child(2) { display: none; }
    .ttl { grid-area: t; }
    .art { grid-area: a; }
    .len { display: none; }
    .ly { grid-area: l; padding-left: 12px; }
    .trow > :global(.ib) { grid-area: m; align-self: start; }
    .extra { grid-column: 1 / -1; grid-row: 4; }
  }
</style>
