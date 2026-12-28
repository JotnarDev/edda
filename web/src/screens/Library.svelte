<script module>
  const left = { q: '', filter: 'all', shown: 120, scroll: 0 }; // what the last visit looked like
</script>

<script>
  import { onMount, tick, untrack } from 'svelte';
  import { fmtNum, t, tn, tServer } from '../lib/i18n.js';
  import { confirmLeave, href, route } from '../lib/router.svelte.js';
  import TrackTable from '../lib/table/TrackTable.svelte';
  import { app } from '../lib/state.svelte.js';
  import Cover from '../lib/ui/Cover.svelte';
  import Empty from '../lib/ui/Empty.svelte';
  import FilterChip from '../lib/ui/FilterChip.svelte';
  import Icon from '../lib/ui/Icon.svelte';
  import IconButton from '../lib/ui/IconButton.svelte';
  import { coverUrl } from '../lib/util.js';

  const fresh = route.params.q !== undefined || route.params.f !== undefined; // a link asked for something else
  let q = $state(fresh ? route.params.q || '' : left.q);
  let filter = $state(fresh ? route.params.f || 'all' : left.filter);
  let sort = $state(route.params.sort || localStorage.getItem('libSort') || 'artist');
  let view = $state(localStorage.getItem('libView') || 'grid');
  let compact = $state(localStorage.getItem('libCompact') === '1'); // low rows and small covers
  $effect(() => { localStorage.setItem('libCompact', compact ? '1' : '0'); });
  let shown = $state(fresh ? 120 : left.shown);
  let sentinel = $state();
  $effect(() => { localStorage.setItem('libSort', sort); localStorage.setItem('libView', view); });
  /** Leaving the table drops what was not saved: ask first. */
  const setView = (v) => { if (v !== view && (view !== 'table' || confirmLeave())) view = v; };
  $effect(() => { if (route.params.q !== undefined) q = route.params.q; });

  const lyFull = (a) => a.ly && a.ly.synced + a.ly.instrumental === a.tracks;
  const FILTERS = $derived([
    ['all', t('All'), () => true],
    ['problems', t('Tag problems'), (a) => a.problems.some((p) => p !== 'no cover')],
    ['nocover', t('No cover'), (a) => a.problems.includes('no cover')],
    ['lowcover', t('Low-quality cover'), (a) => !!a.cq],
    ['nomb', t('Not on MusicBrainz'), (a) => !a.mbid],
    ['lyrics', t('Missing lyrics'), (a) => !lyFull(a)],
    ['nogenre', t('No genre'), (a) => !a.genre],
  ]);
  const SORTS = $derived([['artist', t('Artist')], ['recent', t('Recently added')], ['year', t('Year')], ['title', t('Title')]]);
  const norm = (s) => String(s || '').normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
  const counts = $derived(Object.fromEntries(FILTERS.map(([k, , f]) => [k, app.albums.filter(f).length])));
  const items = $derived.by(() => {
    const f = FILTERS.find((x) => x[0] === filter)?.[2] || (() => true);
    const s = norm(q.trim());
    const list = app.albums.filter((a) => f(a) && (!s || norm(`${a.artist} ${a.album} ${a.albumartist} ${a.folder} ${a.genre}`).includes(s)));
    const by = {
      artist: (a, b) => a.artist.localeCompare(b.artist, undefined, { sensitivity: 'base' }) || (a.date || '9999').localeCompare(b.date || '9999'),
      recent: (a, b) => (b.dm || 0) - (a.dm || 0),
      year: (a, b) => (b.date || '').localeCompare(a.date || ''),
      title: (a, b) => a.album.localeCompare(b.album, undefined, { sensitivity: 'base' }),
    }[sort];
    return [...list].sort(by);
  });
  let listed = untrack(() => `${q}|${filter}|${sort}`);
  $effect(() => { const now = `${q}|${filter}|${sort}`; if (now !== listed) { listed = now; shown = 120; } });
  $effect(() => { left.q = q; left.filter = filter; left.shown = shown; });
  const remember = () => (left.scroll = window.scrollY);
  onMount(() => { if (!fresh) tick().then(() => window.scrollTo(0, left.scroll)); });
  $effect(() => { app.order = items.map((a) => a.path); });
  $effect(() => {
    if (!sentinel) return;
    const io = new IntersectionObserver((e) => { if (e[0].isIntersecting) shown += 120; }, { rootMargin: '800px' });
    io.observe(sentinel);
    return () => io.disconnect();
  });
  // the mark on a cover: shape and text, not only colour
  const MARK = $derived({ bad: { icon: 'error', text: t('Tag problems') }, warn: { icon: 'warning', text: t('Missing cover, MusicBrainz or lyrics') } });
  const status = (a) => (a.problems.some((p) => p !== 'no cover') ? 'bad' : a.problems.length || !a.mbid || !lyFull(a) ? 'warn' : 'ok');
</script>

<!-- icons: error warning -->
{#snippet legend()}
  <p class="legend small muted">
    {#each ['warn', 'bad'] as s (s)}<span><span class="st {s}" aria-hidden="true"><Icon name={MARK[s].icon} size={14} fill /></span>{MARK[s].text}</span>{/each}
  </p>
{/snippet}

{#snippet mark(a)}
  {const s = $derived(status(a))}
  {#if s !== 'ok'}<span class="st {s}" role="img" aria-label={MARK[s].text} title={MARK[s].text}><Icon name={MARK[s].icon} size={14} fill /></span>{/if}
{/snippet}

<div class={['page', {table: view === 'table'}]}>
  <header class="page-head">
    <div class="grow"><h1>{t('Library')}</h1>
      <p>{tn(app.albums.length, '{n} album', '{n} albums')} · {tn(new Set(app.albums.map((a) => a.artist)).size, '{n} artist', '{n} artists')}</p></div>
    {#if view !== 'table'}
    <label class="filter"><Icon name="filter_list" size={20} /><input bind:value={q} type="search" placeholder={t('Filter albums…')} aria-label={t('Filter albums…')} /></label>
    <select class="input sort" bind:value={sort} aria-label={t('Sort by')}>
      {#each SORTS as [k, l] (k)}<option value={k}>{l}</option>{/each}
    </select>
    {/if}
    <div class="views">
      <IconButton icon="density_small" label={t('Compact mode')} selected={compact} onclick={() => (compact = !compact)} />
      <span class="sep" aria-hidden="true"></span>
      <IconButton icon="grid_view" label={t('Grid')} selected={view === 'grid'} onclick={() => setView('grid')} />
      <IconButton icon="view_list" label={t('List')} selected={view === 'list'} onclick={() => setView('list')} />
      <IconButton icon="table_rows" label={t('Table')} selected={view === 'table'} onclick={() => setView('table')} />
    </div>
  </header>

  {#if view === 'table'}
    <TrackTable {compact} />
  {:else}
  <div class="chips">
    {#each FILTERS as [k, l] (k)}
      <FilterChip selected={filter === k} count={k === 'all' ? null : counts[k]} disabled={k !== 'all' && k !== filter && !counts[k]} onclick={() => (filter = k)}>{l}</FilterChip>
    {/each}
  </div>

  {#if !app.ready && !app.albums.length}
    <Empty icon="hourglass_top" title={t('Reading the library…')} text={t('The first time takes a minute.')} />
  {:else if !items.length}
    <Empty icon="search_off" title={t('Nothing matches.')} text={t('Try another word or filter.')} />
  {:else if view === 'grid'}
    {@render legend()}
    <div class={['grid', {compact}]}>
      {#each items.slice(0, shown) as a (a.path)}
        <a class="alb" onclick={remember} href={href('album', { path: a.path })} title={a.problems.map(tServer).join(', ')}>
          <div class="cw"><Cover src={coverUrl(a.first, 300, a.cv)} name={a.album} radius="20px" />
            {@render mark(a)}</div>
          <span class="n ellipsis">{a.album}</span>
          <span class="s ellipsis">{a.albumartist || a.artist}{a.date ? ' · ' + a.date : ''}</span>
        </a>
      {/each}
    </div>
  {:else}
    {@render legend()}
    <div class={['card tight list', {compact}]}>
      {#each items.slice(0, shown) as a (a.path)}
        <a class="li" onclick={remember} href={href('album', { path: a.path })}>
          <Cover src={coverUrl(a.first, 96, a.cv)} name={a.album} size={compact ? 28 : 48} radius={compact ? '6px' : '12px'} />
          <span class="t"><span class="n">{a.album}</span><span class="s">{a.albumartist || a.artist}{a.date ? ' · ' + a.date : ''} · {tn(a.tracks, '{n} track', '{n} tracks')}</span></span>
          <span class="probs small">{#each a.problems.slice(0, 2) as p (p)}<span class="pr">{tServer(p)}</span>{/each}</span>
          {@render mark(a)}
        </a>
      {/each}
    </div>
  {/if}
  {#if shown < items.length}<div bind:this={sentinel} class="muted small more">{t('Loading more…')} {fmtNum(shown)} / {fmtNum(items.length)}</div>{/if}
  {/if}
</div>

<style>
  .filter { display: flex; align-items: center; gap: 8px; height: 48px; padding: 0 16px; border-radius: var(--r-full); background: var(--s-low); color: var(--on-var); flex: 0 1 280px; min-width: 160px; }
  .filter input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; color: var(--on); }
  .sort { width: auto; flex: none; border-radius: var(--r-full); background-color: var(--s-low); }
  .sep { width: 1px; margin: 8px 4px; background: var(--outline-var); }
  /* The table takes what is left of the screen and scrolls inside, so the page itself does not move. */
  @media (min-width: 841px) and (min-height: 620px) {
    .page.table { height: calc(100dvh - var(--top-h) - var(--player-h, 0px)); padding-bottom: 16px; gap: 12px; }
    .page.table > :global(.tt) { flex: 1 1 0; height: auto; min-height: 200px; }
    .page.table > :global(:not(.tt)) { flex: none; }
  }
  .views { display: flex; gap: 2px; background: var(--s-low); border-radius: var(--r-full); padding: 4px; }
  .chips { display: flex; gap: 8px; overflow-x: auto; scrollbar-width: none; margin-top: -8px; }
  .chips::-webkit-scrollbar { display: none; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(172px, 1fr)); gap: 24px 20px; }
  .alb { display: flex; flex-direction: column; gap: 2px; color: var(--on); text-decoration: none; min-width: 0; }
  .alb:hover { text-decoration: none; }
  .cw { position: relative; margin-bottom: 8px; }
  .cw :global(.cov) { width: 100%; transition: transform .25s var(--ease), border-radius .25s var(--ease); }
  .alb:hover .cw :global(.cov) { transform: translateY(-3px); border-radius: 28px !important; box-shadow: var(--shadow); }
  .n { font-weight: 600; font-size: 14px; }
  .s { font-size: 13px; color: var(--on-var); }
  .st { width: 22px; height: 22px; border-radius: 50%; flex: none; display: inline-flex; align-items: center; justify-content: center; }
  .cw .st { position: absolute; right: 8px; bottom: 8px; box-shadow: 0 0 0 2px var(--bg); }
  .st.warn { background: var(--warn-c); color: var(--warn); }
  .st.bad { background: var(--bad-c); color: var(--bad); }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 20px; margin: -8px 0; }
  .legend > span { display: inline-flex; align-items: center; gap: 6px; }
  .list { padding: 8px; }
  .grid.compact { grid-template-columns: repeat(auto-fill, minmax(112px, 1fr)); gap: 12px 10px; }
  .grid.compact .cw { margin-bottom: 4px; }
  .grid.compact .n { font-size: 13px; }
  .grid.compact .s { font-size: 12px; }
  .list.compact .li { min-height: 0; padding-block: 2px; }
  .list.compact .t { display: flex; flex-direction: row; gap: 12px; align-items: baseline; }
  .list.compact .pr { padding: 0 8px; }
  .probs { display: flex; gap: 6px; flex: none; }
  .pr { background: var(--s-high); color: var(--on-var); padding: 3px 10px; border-radius: 12px; white-space: nowrap; }
  .more { text-align: center; padding: 24px; }
  @media (max-width: 840px) {
    .filter { flex: 1 1 100%; order: 3; }
    .sort { flex: 1 1 0; min-width: 0; }
    .grid { grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 18px 14px; }
    .probs { display: none; }
  }
</style>
