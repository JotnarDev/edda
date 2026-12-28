<script>
  import { t, tn } from '../lib/i18n.js';
  import ReviewItem from '../lib/ReviewItem.svelte';
  import ReviewTabs from '../lib/ReviewTabs.svelte';
  import { clearSkipped, KINDS, queue, skipped } from '../lib/review.js';
  import { href, route } from '../lib/router.svelte.js';
  import { app } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Empty from '../lib/ui/Empty.svelte';
  import InOrder from '../lib/ui/InOrder.svelte';
  import FilterChip from '../lib/ui/FilterChip.svelte';
  import Segmented from '../lib/ui/Segmented.svelte';

  let kind = $state(route.params.kind || 'all');
  let mode = $state(localStorage.getItem('reviewMode') || (matchMedia('(max-width: 840px)').matches ? 'one' : 'list'));
  let tick = $state(0);
  let shown = $state(60);
  $effect(() => localStorage.setItem('reviewMode', mode));
  $effect(() => { kind; shown = 60; });

  const all = $derived(queue(app.dash, app.cfg));
  const skip = $derived.by(() => { tick; return skipped(); });
  const open = $derived(all.filter((x) => !skip.has(x.id)));
  const nSkipped = $derived(all.length - open.length);
  const items = $derived(kind === 'all' ? open : open.filter((x) => x.kind === kind));
  const counts = $derived(Object.fromEntries(Object.keys(KINDS).map((k) => [k, open.filter((x) => x.kind === k).length])));
</script>

<div class="page">
  <header class="page-head">
    <div class="grow"><h1>{t('To review')}</h1>
      <p>{open.length ? tn(open.length, '{n} thing to look at', '{n} things to look at') : t('Nothing left to review.')}
        {#if nSkipped} · <button type="button" class="link" onclick={() => { clearSkipped(); tick++; }}>{tn(nSkipped, 'bring back {n} skipped', 'bring back {n} skipped')}</button>{/if}</p></div>
    <Segmented label={t('View')} bind:value={mode} options={[{ value: 'list', label: t('List') }, { value: 'one', label: t('One at a time') }]} />
    <Button variant="tonal" icon="wand_stars" onclick={() => (app.autofillOpen = true)}>{t('Fill in automatically')}</Button>
  </header>

  <ReviewTabs current="review" />

  <div class="chips">
    <FilterChip selected={kind === 'all'} onclick={() => (kind = 'all')}>{t('All')}</FilterChip>
    {#each Object.entries(KINDS) as [k, d] (k)}
      {#if counts[k]}<FilterChip selected={kind === k} count={counts[k]} icon={d.icon} onclick={() => (kind = k)}>{d.label()}</FilterChip>{/if}
    {/each}
    {#if kind === 'tags' && counts.tags > 1}<Button variant="text" size="s" icon="edit_note" href={href('batch', { filter: 'problems', fix: 1 })}>{t('Fix them all in batch')}</Button>{/if}
  </div>

  {#if !app.dash}
    <div class="list">{#each [1, 2, 3, 4, 5] as i (i)}<div class="skeleton" style="height:64px"></div>{/each}</div>
  {:else if !all.length}
    <InOrder />
  {:else if !items.length}
    <Empty icon="celebration" title={t('All done here')} text={t('Nothing in this list needs your attention. New albums show up here when they need something.')} />
  {:else if mode === 'one'}
    <div class="one">
      <p class="small muted pos">{t('{n} left', { n: items.length })}</p>
      {#key items[0].id}<ReviewItem item={items[0]} big onskip={() => tick++} ondone={() => tick++} />{/key}
      {#if items[1]}<p class="small muted next">{t('Next: {title} · {what}', { title: items[1].title, what: KINDS[items[1].kind].label() })}</p>{/if}
    </div>
  {:else}
    <div class="card tight">
      {#each items.slice(0, shown) as it (it.id)}<ReviewItem item={it} onskip={() => tick++} />{/each}
      {#if shown < items.length}<div class="more"><Button variant="text" onclick={() => (shown += 60)}>{t('Show more')} ({items.length - shown})</Button></div>{/if}
    </div>
  {/if}
</div>

<style>
  .chips { display: flex; gap: 8px; overflow-x: auto; scrollbar-width: none; margin-top: -8px; }
  .chips::-webkit-scrollbar { display: none; }
  .link { border: 0; background: transparent; color: var(--primary-text); padding: 0; font: inherit; font-weight: 600; }
  .one { max-width: 520px; width: 100%; margin: 0 auto; display: flex; flex-direction: column; gap: 12px; }
  .pos, .next { text-align: center; }
  .more { display: flex; justify-content: center; padding: 8px; }
</style>
