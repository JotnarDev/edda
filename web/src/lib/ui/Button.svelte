<script>
  import Icon from './Icon.svelte';
  /** variant: filled | tonal | neutral | text | outlined | danger · size: s | m | l */
  let { variant = 'filled', size = 'm', icon = null, href = null, type = 'button', disabled = false, busy = false,
    onclick = undefined, title = undefined, class: cls = '', children, ...rest } = $props();
  const iconSize = $derived(size === 's' ? 16 : 18);
</script>

{#if href}
  <a {href} class="btn {variant} {size} {cls}" {title} {...rest}>
    {#if icon}<Icon name={icon} size={iconSize} />{/if}{@render children?.()}
  </a>
{:else}
  <button {type} class="btn {variant} {size} {cls}" disabled={disabled || busy} {onclick} {title} aria-busy={busy || undefined} {...rest}>
    {#if busy}<span class="spin" aria-hidden="true"></span>{:else if icon}<Icon name={icon} size={iconSize} />{/if}{@render children?.()}
  </button>
{/if}

<style>
  .btn {
    display: inline-flex; align-items: center; justify-content: center; gap: 8px; border: 0; border-radius: var(--r-full);
    font-weight: 600; font-size: 14px; letter-spacing: .01em; white-space: nowrap; text-decoration: none; flex: none;
    transition: background .2s var(--ease), border-radius .25s var(--ease-spring), transform .1s var(--ease), box-shadow .2s;
    position: relative; user-select: none;
  }
  .btn:hover { text-decoration: none; }
  .btn:active:not(:disabled) { border-radius: var(--r-s); transform: scale(.98); }
  .s { height: 32px; padding: 0 14px; font-size: 13px; gap: 6px; }
  .m { height: 40px; padding: 0 20px; }
  .l { height: 48px; padding: 0 24px; font-size: 15px; }
  .filled { background: var(--primary); color: var(--on-primary); }
  .filled:hover:not(:disabled) { box-shadow: 0 1px 3px rgb(0 0 0 / .3); background: color-mix(in srgb, var(--primary) 90%, var(--on)); }
  .tonal { background: var(--primary-c); color: var(--on-primary-c); }
  .tonal:hover:not(:disabled) { background: color-mix(in srgb, var(--primary-c) 88%, var(--on-primary-c)); }
  .neutral { background: var(--s-high); color: var(--on); }
  .neutral:hover:not(:disabled) { background: var(--s-highest); }
  .text { background: transparent; color: var(--primary-text); padding-inline: 12px; }
  .text:hover:not(:disabled) { background: color-mix(in srgb, var(--primary-text) 10%, transparent); }
  .outlined { background: transparent; color: var(--on); box-shadow: inset 0 0 0 1px var(--outline-var); }
  .outlined:hover:not(:disabled) { background: color-mix(in srgb, var(--on) 6%, transparent); }
  .danger { background: transparent; color: var(--bad); padding-inline: 12px; }
  .danger:hover:not(:disabled) { background: color-mix(in srgb, var(--bad) 12%, transparent); }
  .btn:disabled { opacity: .45; }
  .spin { width: 16px; height: 16px; border-radius: 50%; border: 2px solid currentColor; border-right-color: transparent; animation: spin .8s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
</style>
