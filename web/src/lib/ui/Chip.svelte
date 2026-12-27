<script>
  import Icon from './Icon.svelte';
  /** tone: neutral | ok | warn | bad | primary | skald | teal | outline */
  let { tone = 'neutral', icon = null, title = undefined, children } = $props();
</script>

<span class="chip {tone}" {title}>{#if icon}<Icon name={icon} size={16} />{/if}{@render children?.()}</span>

<style>
  .chip { display: inline-flex; align-items: center; gap: 6px; height: 28px; padding: 0 12px; border-radius: var(--r-full);
    font-size: 13px; font-weight: 550; white-space: nowrap; max-width: 100%; overflow: hidden; text-overflow: ellipsis; }
  .neutral { background: var(--s-high); color: var(--on-var); }
  .ok { background: var(--ok-c); color: var(--ok); }
  .warn { background: var(--warn-c); color: var(--warn); }
  .bad { background: var(--bad-c); color: var(--bad); }
  .primary { background: var(--primary-c); color: var(--on-primary-c); }
  .skald { background: var(--skald-c); color: var(--on-skald-c); }
  .teal { background: var(--teal-c); color: var(--on-teal-c); }
  .outline { background: transparent; box-shadow: inset 0 0 0 1px var(--outline-var); color: var(--on-var); }
</style>
