<script module>
  // Pictures, not emoji: Windows draws flag emoji as two letters. Each file is only fetched when shown.
  const FILES = import.meta.glob('../../../node_modules/flag-icons/flags/4x3/*.svg', { query: '?url&no-inline', import: 'default', eager: true });
  const URLS = Object.fromEntries(Object.entries(FILES).map(([path, url]) => [path.match(/([^/]+)\.svg$/)[1], url]));
  const STAND_IN = { XE: 'eu' };
</script>

<script>
  import { lang } from '../i18n.js';
  import { countryName } from '../countries.js';
  import Icon from './Icon.svelte';

  /** The flag of a release country; hovering says which one. Without a flag, the code stays as text. */
  let { code } = $props();
  const name = $derived(countryName(code, lang));
  const url = $derived(URLS[STAND_IN[code] || code.toLowerCase()]);
</script>

<!-- icons: public -->
{#if code === 'XW'}<span class="flag world" role="img" aria-label={name} title={name}><Icon name="public" size={16} /></span>
{:else if url}<img class="flag" src={url} alt={name} title={name} width="20" height="15" />
{:else}<abbr title={name}>{code}</abbr>{/if}

<style>
  .flag { display: inline-block; vertical-align: -2px; }
  img.flag { border-radius: 3px; box-shadow: 0 0 0 1px var(--outline-var); object-fit: cover; }
  .world { vertical-align: -3px; }
  abbr { text-decoration: none; }
</style>
