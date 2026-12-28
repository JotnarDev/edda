<script>
  import { t, tn } from '../lib/i18n.js';
  import { artistComplete } from '../lib/health.js';
  import { checksOf, factsOk } from '../lib/review.js';
  import { href, route } from '../lib/router.svelte.js';
  import { app } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Cover from '../lib/ui/Cover.svelte';
  import Empty from '../lib/ui/Empty.svelte';
  import FilterChip from '../lib/ui/FilterChip.svelte';
  import Icon from '../lib/ui/Icon.svelte';
  import { artistImg } from '../lib/util.js';

  let q = $state('');
  let filter = $state(route.params.f || localStorage.getItem('artistFilter') || 'all');
  $effect(() => localStorage.setItem('artistFilter', filter));
  const A = $derived(app.dash?.artists || []);
  const checks = $derived(checksOf(app.dash));
  const complete = (a) => artistComplete(a, checks, app.cfg.skald);
  const FILTERS = $derived([
    ['all', t('All'), () => true],
    ['missing', t('Missing something'), (a) => !complete(a)],
    ['photo', t('No photo'), (a) => !a.photo],
    ...(app.cfg.skald ? [['logo', t('No logo'), (a) => !a.logo]] : []),
    ['summary', t('No summary'), (a) => !a.summary],
    ['facts', t('Info incomplete'), (a) => !factsOk(a)],
    ['disco', t('Discography incomplete'), (a) => a.disco && a.disco.have < a.disco.total],
  ]);
  const norm = (s) => String(s || '').normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
  const shown = $derived.by(() => {
    const f = FILTERS.find((x) => x[0] === filter)?.[2] || (() => true);
    const s = norm(q.trim());
    return A.filter((a) => f(a) && (!s || norm(a.name).includes(s)));
  });
  const counts = $derived(Object.fromEntries(FILTERS.map(([k, , f]) => [k, A.filter(f).length])));
  const warm = $derived(app.dash?.discoWarm);
  // icons: photo notes info title
</script>

<div class="page">
  <header class="page-head">
    <div class="grow"><h1>{t('Artists')}</h1><p>{tn(A.length, '{n} artist', '{n} artists')} · {tn(A.filter(complete).length, '{n} complete', '{n} complete')}</p></div>
    <label class="filter"><Icon name="filter_list" size={20} /><input bind:value={q} type="search" placeholder={t('Filter artists…')} aria-label={t('Filter artists…')} /></label>
    <Button variant="tonal" icon="wand_stars" onclick={() => (app.autofillOpen = true)}>{t('Fill in automatically')}</Button>
  </header>
  <div class="chips">
    {#each FILTERS as [k, l] (k)}<FilterChip selected={filter === k} count={k === 'all' ? null : counts[k]} onclick={() => (filter = k)}>{l}</FilterChip>{/each}
  </div>
  {#if warm?.running}<p class="small muted">{t('Checking discographies {done}/{total}: {name}', { done: warm.done, total: warm.total, name: warm.current })}</p>{/if}

  {#if !app.dash}
    <div class="grid">{#each Array(12) as _, i (i)}<div class="skeleton" style="aspect-ratio:.8"></div>{/each}</div>
  {:else if !shown.length}
    <Empty icon="person_search" title={t('Nothing here. 🎉')} />
  {:else}
    <div class="grid">
      {#each shown as a (a.name)}
        {const miss = $derived([checks.includes('photo') && !a.photo && 'photo', checks.includes('summary') && !a.summary && 'notes', checks.includes('facts') && !factsOk(a) && 'info',
          checks.includes('logo') && app.cfg.skald && !a.logo && 'title'].filter(Boolean))}
        <a class="art" href={href('artist', { name: a.name })}>
          <Cover src={a.photo ? artistImg(a.name, 300, app.stamp) : ''} name={a.name} round />
          <span class="n ellipsis">{a.name}</span>
          <span class="s">{tn(a.albums.length, '{n} album', '{n} albums')}{a.disco?.total ? ` · ${a.disco.have}/${a.disco.total}` : ''}</span>
          <span class="miss" aria-label={miss.length ? t('Missing something') : t('Complete')}>
            {#if complete(a)}<span class="okb"><Icon name="check" size={14} /></span>
            {:else}{#each miss as m (m)}<span class="mb" title={{ photo: t('No photo'), notes: t('No summary'), info: t('Info incomplete'), title: t('No logo') }[m]}><Icon name={m} size={14} /></span>{/each}{/if}
          </span>
        </a>
      {/each}
    </div>
  {/if}
</div>

<style>
  .filter { display: flex; align-items: center; gap: 8px; height: 48px; padding: 0 16px; border-radius: var(--r-full); background: var(--s-low); color: var(--on-var); flex: 0 1 280px; min-width: 160px; }
  .filter input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; color: var(--on); }
  .chips { display: flex; gap: 8px; overflow-x: auto; scrollbar-width: none; margin-top: -8px; }
  .chips::-webkit-scrollbar { display: none; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 16px; }
  .art { display: flex; flex-direction: column; align-items: center; text-align: center; gap: 4px; padding: 20px 14px 16px; border-radius: 28px; background: var(--s-low);
    color: var(--on); text-decoration: none; min-width: 0; transition: background .2s, transform .2s var(--ease); }
  .art:hover { background: var(--s); text-decoration: none; transform: translateY(-2px); }
  .art :global(.cov) { width: 72%; margin-bottom: 10px; }
  .n { font-weight: 650; max-width: 100%; }
  .s { font-size: 13px; color: var(--on-var); }
  .miss { display: flex; gap: 4px; margin-top: 6px; min-height: 24px; }
  .mb, .okb { width: 24px; height: 24px; border-radius: 8px; display: flex; align-items: center; justify-content: center; }
  .mb { background: var(--warn-c); color: var(--warn); }
  .okb { background: var(--ok-c); color: var(--ok); }
  @media (max-width: 840px) { .filter { flex: 1 1 100%; order: 3; } .grid { grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 12px; } }
</style>
