<script>
  import Icon from './Icon.svelte';
  /** A button that opens a small panel. Escape or a click outside closes it. on: something is chosen inside. */
  let { label, on = false, icon = null, children } = $props();
  let open = $state(false);
  let box, button;
  const close = () => { open = false; button.focus(); };
  const outside = (e) => { if (open && !box.contains(e.target)) open = false; };
  function key(e) {
    if (!open || e.key !== 'Escape') return;
    e.stopPropagation();
    e.preventDefault();
    close();
  }
</script>

<svelte:window onpointerdown={outside} />

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="menu" bind:this={box} onkeydown={key} onfocusout={(e) => { if (e.relatedTarget && !box.contains(e.relatedTarget)) open = false; }}>
  <button type="button" bind:this={button} class={['fc', {on}]} aria-expanded={open} aria-haspopup="true" onclick={() => (open = !open)}>
    {#if icon}<Icon name={icon} size={18} />{/if}<span class="ellipsis">{label}</span><Icon name="keyboard_arrow_down" size={16} />
  </button>
  {#if open}<div class="panel">{@render children?.(close)}</div>{/if}
</div>

<style>
  .menu { position: relative; flex: none; }
  .fc { display: inline-flex; align-items: center; gap: 6px; height: 36px; max-width: 280px; padding: 0 10px 0 14px; border-radius: var(--r-s); border: 0; background: transparent;
    box-shadow: inset 0 0 0 1px var(--outline-var); color: var(--on-var); font-size: 14px; font-weight: 550; white-space: nowrap; }
  .fc:hover { background: color-mix(in srgb, var(--on) 6%, transparent); }
  .on { background: var(--primary-c); color: var(--on-primary-c); box-shadow: none; }
  .panel { position: absolute; z-index: 25; top: calc(100% + 4px); left: 0; min-width: 220px; max-width: min(340px, 86vw); max-height: 320px; overflow: auto; padding: 8px;
    background: var(--s-high); border-radius: var(--r-m); box-shadow: var(--shadow); display: flex; flex-direction: column; gap: 2px; }
  @media (max-width: 840px) { .panel { position: fixed; top: auto; left: 12px; right: 12px; bottom: calc(92px + env(safe-area-inset-bottom)); max-width: none; max-height: 50vh; z-index: 45; } }
</style>
