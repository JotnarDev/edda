<script module>
  let focusNext = false; // the screen changes with the tab: the focus has to follow
</script>

<script>
  import { onMount } from 'svelte';
  import { t } from './i18n.js';
  import { queue, skipped } from './review.js';
  import { go } from './router.svelte.js';
  import { app } from './state.svelte.js';
  import Tabs from './ui/Tabs.svelte';

  /** To review is one place with two lists: what is pending and what arrived lately. */
  let { current } = $props();
  let box;
  const pending = $derived.by(() => { const s = skipped(); return queue(app.dash, app.cfg).filter((x) => !s.has(x.id)).length; });
  const items = $derived([
    { id: 'review', label: t('Pending'), icon: 'task_alt', badge: pending > 999 ? '999+' : pending },
    { id: 'arrivals', label: t('New arrivals'), icon: 'download_done' },
  ]);
  onMount(() => {
    if (!focusNext) return;
    focusNext = false;
    box.querySelector('[aria-selected="true"]')?.focus();
  });
</script>

<div bind:this={box}>
  <Tabs {items} bind:value={() => current, (id) => { if (id !== current) { focusNext = true; go(id); } }} label={t('To review')} />
</div>
