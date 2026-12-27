<script>
  import Icon from './Icon.svelte';
  /** variant: standard | tonal | filled | neutral */
  let { icon, label, variant = 'standard', size = 40, fill = false, selected = false, href = null, disabled = false,
    onclick = undefined, badge = null, class: cls = '', ...rest } = $props();
</script>

{#if href}
  <a {href} class={['ib', variant, cls, {sel: selected}]} style:--b="{size}px" aria-label={label} title={label} {...rest}>
    <Icon name={icon} {fill} size={Math.round(size * 0.55)} />{#if badge}<span class="badge">{badge}</span>{/if}
  </a>
{:else}
  <button type="button" class={['ib', variant, cls, {sel: selected}]} style:--b="{size}px" aria-label={label} title={label} aria-pressed={selected || undefined} {disabled} {onclick} {...rest}>
    <Icon name={icon} {fill} size={Math.round(size * 0.55)} />{#if badge}<span class="badge">{badge}</span>{/if}
  </button>
{/if}

<style>
  .ib { width: var(--b); height: var(--b); border-radius: var(--r-full); border: 0; display: inline-flex; align-items: center; justify-content: center;
    background: transparent; color: var(--on-var); flex: none; position: relative; transition: background .15s, border-radius .25s var(--ease-spring); }
  .ib:hover:not(:disabled) { background: color-mix(in srgb, var(--on) 8%, transparent); text-decoration: none; }
  .ib:active:not(:disabled) { border-radius: var(--r-s); }
  .tonal { background: var(--primary-c); color: var(--on-primary-c); }
  .filled { background: var(--primary); color: var(--on-primary); }
  .neutral { background: var(--s-high); color: var(--on); }
  .neutral:hover:not(:disabled) { background: var(--s-highest); }
  .sel { background: var(--primary-c); color: var(--on-primary-c); }
  .ib:disabled { opacity: .4; }
  .badge { position: absolute; top: 2px; right: 0; min-width: 18px; height: 18px; padding: 0 5px; border-radius: 9px; background: var(--primary);
    color: var(--on-primary); font-size: 11px; font-weight: 700; display: flex; align-items: center; justify-content: center; }
</style>
