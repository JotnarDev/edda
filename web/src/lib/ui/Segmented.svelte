<script>
  let { options, value = $bindable(), label, onchange = undefined } = $props();
</script>

<div class="seg" role="radiogroup" aria-label={label}>
  {#each options as o (o.value)}
    <button type="button" role="radio" aria-checked={value === o.value} class={{on: value === o.value}} onclick={() => { value = o.value; onchange?.(o.value); }}>{o.label}</button>
  {/each}
</div>

<style>
  .seg { display: inline-flex; gap: 4px; padding: 4px; border-radius: var(--r-full); background: var(--s-lowest); flex-wrap: wrap; }
  button { height: 36px; padding: 0 16px; border-radius: var(--r-full); border: 0; background: transparent; color: var(--on-var); font-weight: 550; font-size: 14px;
    transition: background .2s var(--ease), color .2s; }
  button:hover:not(.on) { background: color-mix(in srgb, var(--on) 6%, transparent); }
  .on { background: var(--primary-c); color: var(--on-primary-c); }
</style>
