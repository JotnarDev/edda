<script>
  import Icon from './Icon.svelte';
  /** items: [{ id, label, icon?, badge? }] */
  let { items, value = $bindable(), label = 'Sections', onchange = undefined } = $props();
</script>

<div class="tabs" role="tablist" aria-label={label}>
  {#each items as it (it.id)}
    <button type="button" role="tab" aria-selected={value === it.id} class={{on: value === it.id}} onclick={() => { value = it.id; onchange?.(it.id); }}>
      {#if it.icon}<Icon name={it.icon} size={18} fill={value === it.id} />{/if}{it.label}
      {#if it.badge}<span class="b">{it.badge}</span>{/if}
    </button>
  {/each}
</div>

<style>
  .tabs { display: flex; gap: 4px; padding: 4px; border-radius: var(--r-full); background: var(--s-low); overflow-x: auto; scrollbar-width: none; max-width: 100%; width: fit-content; }
  .tabs::-webkit-scrollbar { display: none; }
  button { display: inline-flex; align-items: center; gap: 8px; height: 40px; padding: 0 18px; border-radius: var(--r-full); border: 0; background: transparent;
    color: var(--on-var); font-weight: 600; font-size: 14px; white-space: nowrap; flex: none; transition: background .2s var(--ease), color .2s; }
  button:hover:not(.on) { background: color-mix(in srgb, var(--on) 6%, transparent); }
  .on { background: var(--s-highest); color: var(--on); }
  .b { min-width: 20px; height: 20px; padding: 0 6px; border-radius: 10px; background: var(--primary); color: var(--on-primary); font-size: 11px; font-weight: 700;
    display: inline-flex; align-items: center; justify-content: center; }
</style>
