<script>
  import { post } from '../lib/api.js';
  import { fmtNum, t, tn } from '../lib/i18n.js';
  import { fetchLyrics, lyricsJob } from '../lib/jobs.svelte.js';
  import { lyDone, lyTotal } from '../lib/review.js';
  import { href } from '../lib/router.svelte.js';
  import { app, fail, loadDash, toast, trName } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Cover from '../lib/ui/Cover.svelte';
  import Empty from '../lib/ui/Empty.svelte';
  import FilterChip from '../lib/ui/FilterChip.svelte';
  import { coverUrl } from '../lib/util.js';

  let filter = $state('incomplete');
  let upgrading = $state(false);
  const albums = $derived((app.dash?.artists || []).flatMap((a) => a.albums.map((al) => ({ ...al, artist: a.name }))));
  const sum = $derived(albums.reduce((s, al) => {
    const ly = al.ly || {};
    for (const k of ['synced', 'plain', 'instrumental', 'none', 'tr']) s[k] += ly[k] || 0;
    return s;
  }, { synced: 0, plain: 0, instrumental: 0, none: 0, tr: 0 }));
  const total = $derived(sum.synced + sum.plain + sum.instrumental + sum.none);
  const incomplete = $derived(albums.filter((al) => lyTotal(al.ly) && lyDone(al.ly) < lyTotal(al.ly)));
  const untranslated = $derived(albums.filter((al) => al.ly && (al.ly.tr || 0) < al.ly.synced + al.ly.plain));
  const list = $derived(filter === 'incomplete' ? incomplete : filter === 'tr' ? untranslated : albums);
  const pct = (a, b) => (b ? Math.round((100 * a) / b) : 0);

  async function upgrade() {
    upgrading = true;
    try {
      const r = await post('/api/lyrics/upgrade-instrumentals');
      toast(r.upgraded ? tn(r.upgraded, '{n} old instrumental placeholder upgraded.', '{n} old instrumental placeholders upgraded.') : t('No old instrumental placeholders found.'));
      loadDash();
    } catch (err) { fail(err); } finally { upgrading = false; }
  }
</script>

<div class="page">
  <header class="page-head">
    <div class="grow"><h1>{t('Lyrics')}</h1><p>{t('Synced lyrics from LRCLIB, saved next to each song so every player can show them.')}</p></div>
    {#if lyricsJob.running}
      <Button variant="neutral" icon="stop" onclick={() => (lyricsJob.stop = true)}>{t('Stop')} · {lyricsJob.done}/{lyricsJob.total}</Button>
    {:else}
      <Button icon="download" onclick={() => fetchLyrics(incomplete.map((a) => a.path))} disabled={!incomplete.length || app.cfg.readOnly}>{tn(incomplete.length, 'Fetch for {n} album', 'Fetch for {n} albums')}</Button>
    {/if}
  </header>

  {#if lyricsJob.running}
    <div class="card tight job"><div class="row"><b class="grow ellipsis">{t('Asking LRCLIB…')} {lyricsJob.current}</b><span class="small muted">{lyricsJob.done}/{lyricsJob.total}</span></div>
      <progress max={lyricsJob.total} value={lyricsJob.done}></progress></div>
  {/if}

  <div class="tiles">
    <div class="tile card"><span class="dot ok"></span><b class="round">{fmtNum(sum.synced)}</b><span>{t('Synced')}</span><small class="muted">{pct(sum.synced, total)}%</small></div>
    <div class="tile card"><span class="dot mid"></span><b class="round">{fmtNum(sum.instrumental)}</b><span>{t('Instrumental')}</span><small class="muted">{pct(sum.instrumental, total)}%</small></div>
    <div class="tile card"><span class="dot mid"></span><b class="round">{fmtNum(sum.plain)}</b><span>{t('Plain only')}</span><small class="muted">{pct(sum.plain, total)}%</small></div>
    <div class="tile card"><span class="dot bad"></span><b class="round">{fmtNum(sum.none)}</b><span>{t('Missing')}</span><small class="muted">{pct(sum.none, total)}%</small></div>
    {#if app.cfg.translateTo}<div class="tile card"><span class="dot sk"></span><b class="round">{fmtNum(sum.tr)}</b><span>{t('Translated ({lang})', { lang: trName() })}</span><small class="muted">{pct(sum.tr, sum.synced + sum.plain)}%</small></div>{/if}
  </div>

  <div class="row">
    <FilterChip selected={filter === 'incomplete'} count={incomplete.length} onclick={() => (filter = 'incomplete')}>{t('Incomplete')}</FilterChip>
    {#if app.cfg.translateTo}<FilterChip selected={filter === 'tr'} count={untranslated.length} onclick={() => (filter = 'tr')}>{t('Not translated')}</FilterChip>{/if}
    <FilterChip selected={filter === 'all'} onclick={() => (filter = 'all')}>{t('All albums')}</FilterChip>
    <span class="grow"></span>
    <Button variant="text" size="s" onclick={upgrade} busy={upgrading} disabled={app.cfg.readOnly} title={t('Old “[au: instrumental]” files show nothing in players: replace them with a friendly line')}>{t('Upgrade old instrumental files')}</Button>
  </div>

  {#if !app.dash}
    <div class="list">{#each [1, 2, 3] as i (i)}<div class="skeleton" style="height:64px"></div>{/each}</div>
  {:else if !list.length}
    <Empty icon="lyrics" title={t('Every song has its lyrics')} />
  {:else}
    <div class="card tight">
      {#each list.slice(0, 200) as al (al.path)}
        {const d = $derived(lyDone(al.ly))}
        {const n = $derived(lyTotal(al.ly))}
        <a class="li" href={href('album', { path: al.path, tab: 'lyrics' })}>
          <Cover src={coverUrl(al.first, 96, al.cv)} name={al.album} size={48} radius="12px" />
          <span class="t"><span class="n">{al.album}</span><span class="s">{al.artist}{al.date ? ' · ' + al.date : ''}</span></span>
          <span class="prog"><span class="small muted">{d}/{n}{app.cfg.translateTo && al.ly ? ` · ${(app.cfg.translateFile || '').toUpperCase()} ${al.ly.tr || 0}` : ''}</span>
            <span class={['bar', {ok: d === n}]}><i style:width="{pct(d, n)}%"></i></span></span>
        </a>
      {/each}
      {#if list.length > 200}<p class="small muted more">{t('…and {n} more', { n: list.length - 200 })}</p>{/if}
    </div>
  {/if}
</div>

<style>
  .job { display: flex; flex-direction: column; gap: 8px; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 16px; }
  .tile { display: flex; flex-direction: column; gap: 2px; padding: 20px; }
  .tile b { font-size: 30px; line-height: 1.1; margin-top: 8px; }
  .tile span:not(.dot) { color: var(--on-var); font-size: 14px; }
  .dot { width: 12px; height: 12px; border-radius: 50%; }
  .dot.ok { background: var(--ok); } .dot.mid { background: var(--warn); } .dot.bad { background: var(--bad); } .dot.sk { background: var(--skald); }
  .prog { display: flex; flex-direction: column; align-items: flex-end; gap: 6px; width: 140px; flex: none; }
  .prog .bar { width: 100%; }
  .more { padding: 12px; text-align: center; }
  @media (max-width: 640px) { .prog { width: 80px; } }
</style>
