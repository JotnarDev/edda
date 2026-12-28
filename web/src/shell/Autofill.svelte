<script>
  import { api, post } from '../lib/api.js';
  import { t, tServer } from '../lib/i18n.js';
  import { fetchLyrics, lyricsJob } from '../lib/jobs.svelte.js';
  import { checksOf, lyricsFull, lyTotal } from '../lib/review.js';
  import { app, fail, loadDash } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Dialog from '../lib/ui/Dialog.svelte';
  import Icon from '../lib/ui/Icon.svelte';
  import Switch from '../lib/ui/Switch.svelte';

  let st = $state(null);
  let facts = $state(true), summary = $state(app.cfg.ai), logo = $state(true), lyrics = $state(true);
  let timer;

  const lyricAlbums = $derived((app.dash?.artists || []).flatMap((a) => a.albums).filter((al) => lyTotal(al.ly) && !lyricsFull(al, checksOf(app.dash))).map((al) => al.path));
  const warm = $derived(app.dash?.discoWarm);

  async function poll() {
    clearTimeout(timer);
    try { st = await api('/api/artists/autofill'); } catch { return; }
    if (st.running || warm?.running) timer = setTimeout(async () => { await loadDash(); poll(); }, 2500);
  }
  $effect(() => { if (app.autofillOpen) poll(); return () => clearTimeout(timer); });

  async function start() {
    try {
      if (facts || summary || logo) await post('/api/artists/autofill', { facts, summary, logo, names: [] });
      if (lyrics && lyricAlbums.length) fetchLyrics(lyricAlbums);
      poll();
    } catch (err) { fail(err); }
  }
  async function discos() {
    await post('/api/dashboard/discographies');
    await loadDash();
    poll();
  }
  const busy = $derived(st?.running || lyricsJob.running);
</script>

<Dialog bind:open={app.autofillOpen} title={t('Fill in automatically')}>
  <p class="muted">{t('Edda looks things up for you and only fills what is empty. Everything can be undone from History.')}</p>
  <div class="opts">
    <div class="setting">
      <span class="ic"><Icon name="lyrics" /></span>
      <div class="d"><b>{t('Missing lyrics')}</b><span>{t('From LRCLIB, for {n} albums. Runs from this page: keep it open.', { n: lyricAlbums.length })}</span></div>
      <Switch bind:checked={lyrics} label={t('Missing lyrics')} disabled={busy} />
    </div>
    <div class="setting">
      <span class="ic"><Icon name="info" /></span>
      <div class="d"><b>{t('Artist facts')}</b><span>{t('Years, country, type and genre from MusicBrainz.')}</span></div>
      <Switch bind:checked={facts} label={t('Artist facts')} disabled={busy} />
    </div>
    {#if app.cfg.ai}
      <div class="setting">
        <span class="ic"><Icon name="wand_stars" /></span>
        <div class="d"><b>{t('Artist summaries')}</b><span>{t('About 50 words, written by AI from Wikipedia and MusicBrainz.')}</span></div>
        <Switch bind:checked={summary} label={t('Artist summaries')} disabled={busy} />
      </div>
    {/if}
    <div class="setting">
      <span class="ic"><Icon name="title" /></span>
      <div class="d"><b>{t('Logos')}</b><span>{st?.fanart ? t('Transparent logos from TheAudioDB, fanart.tv and Wikimedia Commons.') : t('Transparent logos from TheAudioDB and Wikimedia Commons.')}</span></div>
      <Switch bind:checked={logo} label={t('Logos')} disabled={busy} />
    </div>
  </div>

  {#if lyricsJob.running || lyricsJob.total}
    <div class="job">
      <div class="row"><b class="grow">{t('Lyrics')}</b><span class="small muted">{lyricsJob.done}/{lyricsJob.total}</span></div>
      <progress max={lyricsJob.total} value={lyricsJob.done}></progress>
      {#if lyricsJob.current}<div class="small muted ellipsis">{lyricsJob.current}</div>{/if}
    </div>
  {/if}
  {#if st && (st.running || st.total)}
    <div class="job">
      <div class="row"><b class="grow">{t('Artists')}</b><span class="small muted">{st.done}/{st.total}</span></div>
      <progress max={st.total} value={st.done}></progress>
      {#if st.current}<div class="small muted ellipsis">{st.current}</div>{/if}
      {#if st.log.length}<pre class="log">{st.log.slice().reverse().map(tServer).join('\n')}</pre>{/if}
    </div>
  {/if}

  <div class="setting disco">
    <span class="ic"><Icon name="album" /></span>
    <div class="d"><b>{t('Discographies')}</b><span>{warm?.running ? t('Checking {done}/{total}: {name}', { done: warm.done, total: warm.total, name: warm.current }) : t('Compare every artist with MusicBrainz to see which albums are missing (about 1 s per artist).')}</span></div>
    <Button variant="neutral" size="s" onclick={discos} disabled={warm?.running}>{t('Check')}</Button>
  </div>

  {#snippet actions()}
    {#if st?.running}<Button variant="text" onclick={() => post('/api/artists/autofill/stop')}>{t('Stop artists')}</Button>{/if}
    {#if lyricsJob.running}<Button variant="text" onclick={() => (lyricsJob.stop = true)}>{t('Stop lyrics')}</Button>{/if}
    <Button icon="wand_stars" onclick={start} disabled={busy || app.cfg.readOnly || !(facts || summary || logo || (lyrics && lyricAlbums.length))}>{t('Start')}</Button>
  {/snippet}
</Dialog>

<style>
  .opts { margin: 12px 0; }
  .ic { width: 40px; height: 40px; border-radius: 14px; background: var(--s-high); color: var(--on-var); display: flex; align-items: center; justify-content: center; flex: none; }
  .job { background: var(--s-low); border-radius: 20px; padding: 14px 16px; display: flex; flex-direction: column; gap: 8px; margin-bottom: 12px; }
  .log { margin: 0; max-height: 160px; overflow: auto; font: 12px/1.5 ui-monospace, monospace; color: var(--on-var); white-space: pre-wrap; }
  .disco { border-top: 1px solid var(--s-high); }
</style>
