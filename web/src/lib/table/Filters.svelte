<script>
  import { onMount } from 'svelte';
  import { api } from '../api.js';
  import { fmtNum, t, tn } from '../i18n.js';
  import { app, fail, toast } from '../state.svelte.js';
  import Button from '../ui/Button.svelte';
  import Dialog from '../ui/Dialog.svelte';
  import Icon from '../ui/Icon.svelte';
  import IconButton from '../ui/IconButton.svelte';
  import Menu from '../ui/Menu.svelte';
  import { choices, composersOf, EMPTY_FILTER, genresOf, isFiltering, quality } from './data.js';

  /** The filters of the table. All of them apply at once; inside one, any chosen value will do. */
  let { rows, filter = $bindable() } = $props();

  const QUALITY = $derived({ hires: t('Hi-res lossless'), lossless: t('Lossless'), high: t('Lossy, 256 kbps or more'), low: t('Lossy, under 256 kbps') });
  const groups = $derived([
    { key: 'format', label: t('Format'), values: choices(rows, (r) => [r.format]) },
    { key: 'quality', label: t('Quality'), values: choices(rows, (r) => [quality(r)]), name: (v) => QUALITY[v] },
    { key: 'genre', label: t('Genre'), values: choices(rows, genresOf), find: true },
    { key: 'composer', label: t('Composer'), values: choices(rows, composersOf), find: true },
  ]);
  let find = $state({});
  const set = (patch) => (filter = { ...filter, ...patch });
  const toggle = (key, v) => set({ [key]: filter[key].includes(v) ? filter[key].filter((x) => x !== v) : [...filter[key], v] });
  const summary = (g) => (filter[g.key].length ? `${g.label}: ${filter[g.key].map((v) => g.name?.(v) || v).join(', ')}` : g.label);
  const years = $derived(filter.from || filter.to ? `${t('Year')}: ${filter.from || '…'}–${filter.to || '…'}` : t('Year'));
  const matching = (g) => (find[g.key] ? g.values.filter(([v]) => v.toLowerCase().includes(find[g.key].toLowerCase())) : g.values);

  // ---------------- saved on the server, so they are there from any device
  let saved = $state.raw([]);
  let naming = $state(false), name = $state('');
  onMount(async () => { try { saved = (await api('/api/filters')).filters; } catch { /* the table works without them */ } });
  async function store(filters) {
    saved = (await api('/api/filters', { method: 'PUT', body: JSON.stringify({ filters }) })).filters;
  }
  async function save(e) {
    e.preventDefault();
    const n = name.trim();
    if (!n) return;
    try {
      await store([...saved.filter((s) => s.name !== n), { name: n, filter }]);
      naming = false;
      toast(t('Filter saved.'));
    } catch (err) { fail(err); }
  }
</script>

<!-- icons: filter_list star keyboard_arrow_down -->
<div class="filters" role="group" aria-label={t('Filters')}>
  <label class="search"><Icon name="filter_list" size={18} /><input type="search" value={filter.text} oninput={(e) => set({ text: e.currentTarget.value })} placeholder={t('Filter songs…')} aria-label={t('Filter songs…')} /></label>
  {#each groups as g (g.key)}
    <Menu label={summary(g)} on={filter[g.key].length > 0}>
      {#if g.find && g.values.length > 8}<input class="input" type="search" bind:value={find[g.key]} placeholder={t('Search')} aria-label={t('Search')} />{/if}
      {#each matching(g).slice(0, 200) as [v, n] (v)}
        <label class="opt"><input type="checkbox" checked={filter[g.key].includes(v)} onchange={() => toggle(g.key, v)} /><span class="grow ellipsis">{g.name?.(v) || v}</span><span class="n">{fmtNum(n)}</span></label>
      {:else}<p class="small muted">{t('Nothing matches.')}</p>{/each}
      {#if matching(g).length > 200}<p class="small muted">{t('…and {n} more', { n: fmtNum(matching(g).length - 200) })}</p>{/if}
    </Menu>
  {/each}
  <Menu label={years} on={!!(filter.from || filter.to)}>
    <label class="field"><span>{t('From year')}</span><input class="input" type="number" inputmode="numeric" value={filter.from} oninput={(e) => set({ from: e.currentTarget.value })} /></label>
    <label class="field"><span>{t('To year')}</span><input class="input" type="number" inputmode="numeric" value={filter.to} oninput={(e) => set({ to: e.currentTarget.value })} /></label>
  </Menu>
  <span class="grow"></span>
  <Menu label={t('Saved filters')} icon="star">
    {#snippet children(close)}
      {#each saved as s (s.name)}
        <div class="row-s">
          <button type="button" class="apply grow ellipsis" onclick={() => { filter = { ...EMPTY_FILTER(), ...s.filter }; close(); }}>{s.name}</button>
          <IconButton icon="close" size={32} label={t('Delete the filter {name}', { name: s.name })} disabled={app.cfg.readOnly} onclick={() => store(saved.filter((x) => x.name !== s.name)).catch(fail)} />
        </div>
      {:else}<p class="small muted">{t('No saved filters yet.')}</p>{/each}
    {/snippet}
  </Menu>
  {#if isFiltering(filter)}
    <Button variant="text" size="s" disabled={app.cfg.readOnly} onclick={() => { name = ''; naming = true; }}>{t('Save this filter')}</Button>
    <Button variant="text" size="s" onclick={() => (filter = EMPTY_FILTER())}>{t('Clear filters')}</Button>
  {/if}
</div>

<Dialog bind:open={naming} title={t('Save this filter')}>
  <form id="save-filter" onsubmit={save}><label class="field"><span>{t('Name')}</span><input class="input" bind:value={name} maxlength="80" /></label></form>
  {#snippet actions()}
    <Button variant="text" onclick={() => (naming = false)}>{t('Cancel')}</Button>
    <Button type="submit" form="save-filter" disabled={!name.trim()}>{t('Save')}</Button>
  {/snippet}
</Dialog>

<style>
  .filters { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .search { display: flex; align-items: center; gap: 8px; height: 36px; padding: 0 14px; border-radius: var(--r-full); background: var(--s-low); color: var(--on-var); flex: 0 1 240px; min-width: 160px; }
  .search:focus-within { outline: 2px solid var(--primary-text); }
  .search input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; color: var(--on); }
  .opt { display: flex; align-items: center; gap: 8px; padding: 6px; border-radius: var(--r-xs); font-size: 14px; }
  .opt:hover { background: color-mix(in srgb, var(--on) 6%, transparent); }
  .opt input { accent-color: var(--primary); margin: 0; }
  .n { font-size: 12px; color: var(--on-var); font-variant-numeric: tabular-nums; }
  .row-s { display: flex; align-items: center; gap: 4px; }
  .apply { border: 0; background: transparent; color: var(--on); text-align: left; padding: 8px 6px; border-radius: var(--r-xs); }
  .apply:hover { background: color-mix(in srgb, var(--on) 6%, transparent); }
</style>
