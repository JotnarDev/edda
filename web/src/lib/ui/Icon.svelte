<script>
  // Material Symbols Rounded, as inline SVG (see scripts/icons.mjs): no icon font, no CDN.
  import icons from '../icons.js';
  let { name, fill = false, size = 24, class: cls = '' } = $props();
  const svg = $derived(icons[fill ? name + '-fill' : name] || icons[name] || '');
  // a name built at run time is not seen by scripts/icons.mjs: add it in a `// icons:` comment next to it
  $effect(() => { if (import.meta.env.DEV && name && !icons[name]) console.warn(`Icon "${name}" is not in icons.js`); });
</script>

<span class="ic {cls}" style:--s="{size}px" aria-hidden="true">{@html svg}</span>

<style>
  .ic { display: inline-flex; width: var(--s); height: var(--s); flex: none; }
  .ic :global(svg) { width: 100%; height: 100%; fill: currentColor; }
</style>
