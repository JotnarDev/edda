<script>
  import { onDestroy, onMount } from 'svelte';
  import { api, post } from '../lib/api.js';
  import { t, tn, tServer } from '../lib/i18n.js';
  import { lyCovered, lyTotal } from '../lib/health.js';
  import { checksOf } from '../lib/review.js';
  import ReviewTabs from '../lib/ReviewTabs.svelte';
  import { href } from '../lib/router.svelte.js';
  import { app, fail, refresh, toast } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Chip from '../lib/ui/Chip.svelte';
  import Cover from '../lib/ui/Cover.svelte';
  import Empty from '../lib/ui/Empty.svelte';
  import FilterChip from '../lib/ui/FilterChip.svelte';
  import IconButton from '../lib/ui/IconButton.svelte';
  import Segmented from '../lib/ui/Segmented.svelte';
  import Switch from '../lib/ui/Switch.svelte';
  import { coverUrl, timeAgo } from '../lib/util.js';

  let days = $state(Number(localStorage.getItem('arrivalsDays')) || 30);
  let albums = $state(null);
  let job = $state(null);
  let filter = $state('todo');
  let organize = $state(localStorage.getItem('arrivalsOrganize') === '1');
  let timer;

  /** What an album still lacks; empty = finished. */
  const missing = (a) => [
    !a.matched && t('MusicBrainz'), !a.cover && t('cover'),
    lyTotal(a.ly) && lyCovered(a.ly, checksOf(app.dash)) < lyTotal(a.ly) && t('lyrics {d}/{n}', { d: lyCovered(a.ly, checksOf(app.dash)), n: lyTotal(a.ly) }),
    a.problems.some((p) => p !== 'no cover') && t('tags'),
  ].filter(Boolean);
  const todo = $derived((albums || []).filter((a) => !a.done && missing(a).length));
  const list = $derived(filter === 'todo' ? todo : albums || []);
  const fresh = $derived(todo.filter((a) => !a.processed));

  async function load() {
    try {
      const r = await api('/api/arrivals?days=' + days);
      albums = r.albums; job = r.job;
      if (job.running) poll();
    } catch (err) { fail(err); albums = []; }
  }
  onMount(load);
  onDestroy(() => clearTimeout(timer));
  $effect(() => { localStorage.setItem('arrivalsDays', String(days)); });
  $effect(() => { localStorage.setItem('arrivalsOrganize', organize ? '1' : '0'); });

  function poll() {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      try {
        job = await api('/api/arrivals/job');
        if (job.running) return poll();
        toast(tn(job.done, '{n} album processed.', '{n} albums processed.'), { label: t('History'), run: () => (location.hash = href('history')) });
        await refresh();
        await load();
      } catch (err) { fail(err); }
    }, 1500);
  }

  async function process(paths) {
    if (!paths.length) return;
    try {
      await post('/api/arrivals/process', { albums: paths, organize });
      job = { running: true, done: 0, total: paths.length, current: paths[0], log: [], results: {} };
      poll();
    } catch (err) { fail(err); }
  }

  async function markDone(a, done = true) {
    try {
      await post('/api/arrivals/done', { albums: [a.path], done });
      a.done = done;
    } catch (err) { fail(err); }
  }
</script>

<!-- icons: check undo -->
<div class="page">
  <header class="page-head">
    <div class="grow"><h1>{t('To review')}</h1>
      <p>{t('Albums that reached the library lately. Process finishes them for you: tags, MusicBrainz, cover and lyrics. Anything unclear is left for you to check.')}</p></div>
    <Segmented label={t('Period')} bind:value={days} onchange={() => { albums = null; load(); }}
      options={[{ value: 7, label: t('7 days') }, { value: 30, label: t('30 days') }, { value: 90, label: t('90 days') }]} />
  </header>

  <ReviewTabs current="arrivals" />

  <section class="card tight opts">
    <div class="d grow"><b>{t('Also organize folders and file names')}</b><span class="small muted">{t('With the template from Organize, after the tags are fixed.')} <a href={href('organize')}>{t('Organize')}</a></span></div>
    <Switch bind:checked={organize} label={t('Also organize folders and file names')} />
    {#if job?.running}
      <Button variant="neutral" icon="stop" onclick={() => post('/api/arrivals/stop').catch(fail)}>{t('Stop')} · {job.done}/{job.total}</Button>
    {:else}
      <Button icon="wand_stars" disabled={!todo.length || app.cfg.readOnly} onclick={() => process((fresh.length ? fresh : todo).map((a) => a.path))}>
        {fresh.length || !todo.length ? tn(fresh.length, 'Process {n} new album', 'Process {n} new albums') : tn(todo.length, 'Try {n} again', 'Try {n} again')}
      </Button>
    {/if}
  </section>

  {#if job?.running}
    <div class="card tight job">
      <div class="row"><b class="grow ellipsis">{t('Working on {album}…', { album: job.current })}</b><span class="small muted">{job.done}/{job.total}</span></div>
      <progress max={job.total} value={job.done}></progress>
    </div>
  {/if}

  <div class="row">
    <FilterChip selected={filter === 'todo'} count={todo.length} onclick={() => (filter = 'todo')}>{t('To finish')}</FilterChip>
    <FilterChip selected={filter === 'all'} count={albums?.length ?? null} onclick={() => (filter = 'all')}>{t('All recent')}</FilterChip>
  </div>

  {#if albums === null}
    <div class="list">{#each [1, 2, 3] as i (i)}<div class="skeleton" style="height:72px"></div>{/each}</div>
  {:else if !list.length}
    <Empty icon="celebration" title={filter === 'todo' ? t('Everything that arrived is finished') : t('Nothing arrived in this period')}
      text={t('Albums copied into the music folder (for example by your download bot) show up here within a minute.')} />
  {:else}
    <div class="card tight">
      {#each list as a (a.path)}
        {const miss = $derived(missing(a))}
        {const res = $derived(job?.results?.[a.path])}
        <div class="ar">
          <a class="li" href={href('album', { path: a.path })}>
            <Cover src={coverUrl(a.first, 96, a.cv)} name={a.album} size={52} radius="12px" />
            <span class="t">
              <span class="n">{a.album}</span>
              <span class="s">{[a.albumartist || a.artist, a.date, timeAgo(a.seen * 1000)].filter(Boolean).join(' · ')}</span>
              {#if res}<span class="s res">{res.map(tServer).join(' · ')}</span>{/if}
            </span>
          </a>
          <div class="chips">
            {#if a.done}<Chip tone="ok" icon="check">{t('checked')}</Chip>
            {:else if !miss.length}<Chip tone="ok" icon="check">{t('complete')}</Chip>
            {:else}{#each miss as m (m)}<Chip tone="warn">{m.includes('/') ? m : t('no {what}', { what: m })}</Chip>{/each}{/if}
          </div>
          <div class="acts">
            {#if !a.done && miss.length && !job?.running}<Button variant="text" size="s" icon="wand_stars" disabled={app.cfg.readOnly} onclick={() => process([a.path])}>{a.processed ? t('Again') : t('Process')}</Button>{/if}
            <IconButton icon={a.done ? 'undo' : 'check'} label={a.done ? t('Back to the list') : t('Mark as checked')} onclick={() => markDone(a, !a.done)} />
          </div>
        </div>
      {/each}
    </div>
  {/if}
</div>

<style>
  .opts { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
  .opts .d b { display: block; font-weight: 550; }
  .opts .d .small { display: block; margin-top: 2px; }
  .job progress { width: 100%; margin-top: 8px; }
  .ar { display: flex; align-items: center; gap: 8px 12px; flex-wrap: wrap; padding-right: 4px; }
  .ar .li { flex: 1 1 320px; }
  .ar .t { display: flex; flex-direction: column; }
  .ar .s { display: block; }
  .res { color: var(--on-var) !important; font-style: italic; white-space: normal !important; }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; }
  .acts { display: flex; align-items: center; gap: 4px; margin-left: auto; }
  @media (max-width: 840px) { .chips { padding-left: 78px; } }
</style>
