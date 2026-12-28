<script>
  import Icon from './Icon.svelte';
  let { selected = false, onclick, count = null, icon = null, disabled = false, children } = $props();
</script>

<button type="button" class={['fc', {on: selected}]} aria-pressed={selected} {disabled} {onclick}>
  {#if selected}<Icon name="check" size={18} />{:else if icon}<Icon name={icon} size={18} />{/if}
  {@render children?.()}{#if count !== null}<span class="n">{count}</span>{/if}
</button>

<style>
  .fc { display: inline-flex; align-items: center; gap: 6px; height: 36px; padding: 0 14px; border-radius: var(--r-s); border: 0;
    background: transparent; box-shadow: inset 0 0 0 1px var(--outline-var); color: var(--on-var); font-size: 14px; font-weight: 550;
    white-space: nowrap; flex: none; transition: background .15s, color .15s; }
  .fc:hover { background: color-mix(in srgb, var(--on) 6%, transparent); }
  .fc:disabled { opacity: .4; background: transparent; cursor: default; }
  .on { background: var(--primary-c); color: var(--on-primary-c); box-shadow: none; }
  .on:hover { background: color-mix(in srgb, var(--primary-c) 88%, var(--on-primary-c)); }
  .n { font-size: 12px; opacity: .8; font-variant-numeric: tabular-nums; }
</style>
