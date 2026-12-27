<script>
  import { initials, tone } from '../util.js';
  /** An image with a tonal tile (initial on the album's colour) when there is none or it fails to load. */
  let { src = '', name = '', size = null, radius = 'var(--r-m)', round = false, class: cls = '', eager = false } = $props();
  let failed = $state(false);
  $effect(() => { src; failed = false; });
  const [bg, fg] = $derived(tone(name));
</script>

<div class={['cov', cls, {round}]} style:width={size ? size + 'px' : null} style:height={size ? size + 'px' : null} style:border-radius={round ? '50%' : radius} style:background={bg} style:color={fg}>
  {#if src && !failed}
    <img {src} alt="" loading={eager ? 'eager' : 'lazy'} decoding="async" onerror={() => (failed = true)} />
  {:else}
    <span class="ini" style:font-size={size ? Math.max(12, size * 0.4) + 'px' : null}>{initials(name)}</span>
  {/if}
</div>

<style>
  .cov { position: relative; overflow: hidden; flex: none; display: flex; align-items: center; justify-content: center; aspect-ratio: 1; }
  img { width: 100%; height: 100%; object-fit: cover; }
  .ini { font-weight: 650; font-variation-settings: 'ROND' 100; font-size: 32px; }
</style>
