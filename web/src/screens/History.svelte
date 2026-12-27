<script>
  import HistoryList from '../lib/HistoryList.svelte';
  import { t } from '../lib/i18n.js';
  import FilterChip from '../lib/ui/FilterChip.svelte';
  import Icon from '../lib/ui/Icon.svelte';
  import { route } from '../lib/router.svelte.js';

  let kind = $state(route.params.kind || 'all');
  let q = $state('');
  const KINDS = $derived([['all', t('All')], ['tags', t('Tags and covers')], ['lyrics', t('Lyrics')], ['artist', t('Artists')], ['genre', t('Genres')], ['rename', t('Files and folders')]]);
</script>

<div class="page">
  <header class="page-head">
    <div class="grow"><h1>{t('History')}</h1><p>{t('Every change Edda writes to your files, newest first. Undo restores what was there before.')}</p></div>
    <label class="filter"><Icon name="filter_list" size={20} /><input bind:value={q} type="search" placeholder={t('Filter by album or artist…')} aria-label={t('Filter by album or artist…')} /></label>
  </header>
  <div class="row">{#each KINDS as [k, l] (k)}<FilterChip selected={kind === k} onclick={() => (kind = k)}>{l}</FilterChip>{/each}</div>
  <section class="card"><HistoryList {kind} {q} /></section>
</div>

<style>
  .filter { display: flex; align-items: center; gap: 8px; height: 48px; padding: 0 16px; border-radius: var(--r-full); background: var(--s-low); color: var(--on-var); flex: 0 1 320px; min-width: 160px; }
  .filter input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; color: var(--on); }
  @media (max-width: 840px) { .filter { flex: 1 1 100%; } }
</style>
