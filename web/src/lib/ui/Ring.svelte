<script>
  /** Circular progress, 0..100. */
  let { value = 0, size = 160, stroke = 14, children } = $props();
  const r = $derived((size - stroke) / 2);
  const c = $derived(2 * Math.PI * r);
  const colour = $derived(value >= 80 ? 'var(--ok)' : value >= 50 ? 'var(--warn)' : 'var(--primary)');
</script>

<div class="ring" style:width="{size}px" style:height="{size}px" role="img" aria-label="{value}%">
  <svg viewBox="0 0 {size} {size}" width={size} height={size}>
    <circle cx={size / 2} cy={size / 2} {r} fill="none" stroke="var(--s-highest)" stroke-width={stroke} />
    <circle cx={size / 2} cy={size / 2} {r} fill="none" stroke={colour} stroke-width={stroke} stroke-linecap="round"
      stroke-dasharray={c} stroke-dashoffset={c * (1 - value / 100)} transform="rotate(-90 {size / 2} {size / 2})" class="arc" />
  </svg>
  <div class="in">{@render children?.()}</div>
</div>

<style>
  .ring { position: relative; flex: none; }
  .arc { transition: stroke-dashoffset 1s var(--ease); }
  .in { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; }
</style>
