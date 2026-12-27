<script>
  // A genre card, drawn like Skald draws it: the genre's colour, its name, and one album cover tilted in the
  // corner. An uploaded image replaces the colour and the cover.
  import { coverUrl, enc } from './util.js';

  let { genre: g, large = false } = $props();
  let broken = $state(false);
  const img = $derived(g.image ? `/api/genres/image?key=${enc(g.key)}&v=${g.iv}` : '');
  $effect(() => { g.cover?.first; broken = false; });
</script>

<div class={['card-g', { large, own: !!img }]} style:--gc={g.colour}>
  {#if img}
    <img class="own-img" src={img} alt="" loading="lazy" />
  {:else if g.cover && !broken}
    <img class="tilt" src={coverUrl(g.cover.first, large ? 400 : 240, g.cover.cv)} alt="" loading="lazy" onerror={() => (broken = true)} />
  {/if}
  <span class="gn round">{g.name}</span>
</div>

<style>
  .card-g { position: relative; aspect-ratio: 16 / 10; overflow: hidden; background: var(--gc); container-type: inline-size; isolation: isolate; }
  .gn { position: absolute; top: 7cqi; left: 7cqi; right: 36cqi; z-index: 2; color: #fff; font-size: clamp(14px, 9.5cqi, 32px);
    font-weight: 700; line-height: 1.02; letter-spacing: -.01em; overflow-wrap: anywhere; hyphens: auto; }
  .tilt { position: absolute; width: 46cqi; height: 46cqi; right: -7cqi; bottom: -6cqi; object-fit: cover; border-radius: 6cqi;
    transform: rotate(25deg); box-shadow: 0 2cqi 6cqi rgb(0 0 0 / .35); transition: transform .3s var(--ease-spring); }
  :global(.gc:hover) .tilt, .card-g:hover .tilt { transform: rotate(18deg) scale(1.04); }
  .own-img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
  .own::after { content: ''; position: absolute; inset: 0; z-index: 1; background: linear-gradient(rgb(0 0 0 / .45), transparent 55%); }
  .own .gn { text-shadow: 0 1px 8px rgb(0 0 0 / .35); }
</style>
