<script>
  import { api, post } from '../lib/api.js';
  import { t, tn, tServer } from '../lib/i18n.js';
  import { app, fail, toast, trName } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Chip from '../lib/ui/Chip.svelte';
  import LyricsState from './LyricsState.svelte';

  let { ed, onlyrics, reload } = $props();
  let fetching = $state(false);
  let job = $state(null);
  let timer;

  const tracks = $derived(ed.data.tracks);
  const n = $derived(tracks.length);
  const s = $derived(tracks.filter((x) => x.lyrics === 'synced').length);
  const p = $derived(tracks.filter((x) => x.lyrics === 'plain').length);
  const ins = $derived(tracks.filter((x) => x.lyrics === 'instrumental').length);
  const trd = $derived(tracks.filter((x) => x.tr).length);
  const canTr = $derived(app.cfg.translateTo && app.cfg.ai);

  async function fetchMissing() {
    fetching = true;
    try {
      const r = await post('/api/lyrics/fetch-album', { album: ed.data.path });
      const parts = [r.synced && t('{n} synced', { n: r.synced }), r.plain && t('{n} plain', { n: r.plain }), r.instrumental && t('{n} instrumental', { n: r.instrumental }), r.none && t('{n} not found', { n: r.none })].filter(Boolean);
      toast(parts.length ? t('Lyrics: {list}', { list: parts.join(', ') }) : t('Every song already had synced lyrics.'));
      await reload();
    } catch (err) { fail(err); } finally { fetching = false; }
  }
  async function poll() {
    clearTimeout(timer);
    job = await api('/api/translation/album');
    if (job.running) { timer = setTimeout(poll, 4000); return; }
    if (job.album === ed.data.path && job.total) {
      const last = job.log.filter((l) => /limit|Stopped/.test(l));
      if (last.length) toast(tServer(last[last.length - 1]));
      await reload();
    }
  }
  async function translateAll() {
    const todo = tracks.filter((x) => ['synced', 'plain'].includes(x.lyrics) && !x.tr).length;
    if (!todo) { toast(t('Every song with lyrics already has its translation.')); return; }
    try {
      await post('/api/translation/album', { album: ed.data.path });
      toast(tn(todo, 'Translating {n} song… (10–30 s each on free AI tiers)', 'Translating {n} songs… (10–30 s each on free AI tiers)'));
      poll();
    } catch (err) { fail(err); }
  }
  $effect(() => { if (canTr) api('/api/translation/album').then((j) => { job = j; if (j.running) poll(); }).catch(() => {}); return () => clearTimeout(timer); });
  const here = $derived(job?.running && job.album === ed.data.path);
</script>

<section class="card">
  <div class="card-head">
    <h3>{t('Lyrics')}</h3>
    <Button variant="tonal" icon="download" onclick={fetchMissing} busy={fetching} disabled={app.cfg.readOnly}>{t('Fetch missing lyrics')}</Button>
    {#if canTr}
      {#if here}<Button variant="neutral" icon="stop" onclick={() => post('/api/translation/album/stop')}>{t('Translating {done}/{total}… (stop)', { done: job.done, total: job.total })}</Button>
      {:else}<Button variant="neutral" icon="translate" onclick={translateAll} disabled={app.cfg.readOnly || job?.running}>{t('Translate album')}</Button>{/if}
    {/if}
  </div>
  <div class="row sum">
    <Chip tone={s + ins === n ? 'ok' : 'warn'}>{t('{s}/{n} synced', { s, n })}</Chip>
    {#if p}<Chip>{t('{n} plain', { n: p })}</Chip>{/if}
    {#if ins}<Chip>{t('{n} instrumental', { n: ins })}</Chip>{/if}
    {#if n - s - p - ins}<Chip tone="bad">{t('{n} missing', { n: n - s - p - ins })}</Chip>{/if}
    {#if app.cfg.translateTo}<Chip tone="skald" icon="translate">{trName()} {trd}/{s + p}</Chip>{/if}
  </div>
  {#if here}<progress max={job.total} value={job.done}></progress>{/if}
  <div class="list">
    {#each tracks as tr, i (tr.file)}
      <div class="li">
        <span class="no small muted">{ed.trackVal(i, 'tracknumber').split('/')[0] || '·'}</span>
        <span class="t"><span class="n">{ed.trackVal(i, 'title') || tr.name}</span><span class="s">{ed.trackVal(i, 'artist')}</span></span>
        <LyricsState track={tr} onclick={() => onlyrics(i)} />
      </div>
    {/each}
  </div>
  <p class="small muted foot">{t('Lyrics are saved next to each song as .lrc (synced) or .txt (plain), so every player can use them.')}</p>
</section>

<style>
  .sum { margin-bottom: 12px; }
  progress { margin-bottom: 12px; }
  .no { width: 28px; text-align: right; flex: none; font-variant-numeric: tabular-nums; }
  .foot { margin-top: 12px; }
</style>
