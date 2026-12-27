<script>
  import Icon from './Icon.svelte';
  let { icon = 'check_circle', title, text = '', children } = $props();
</script>

<div class="empty">
  <span class="ic"><Icon name={icon} size={32} /></span>
  <h3>{title}</h3>
  {#if text}<p class="muted">{text}</p>{/if}
  {@render children?.()}
</div>

<style>
  .empty { display: flex; flex-direction: column; align-items: center; text-align: center; gap: 10px; padding: 48px 16px; }
  .ic { width: 64px; height: 64px; border-radius: 22px; background: var(--primary-c); color: var(--on-primary-c); display: flex; align-items: center; justify-content: center; margin-bottom: 6px; }
  p { max-width: 440px; }
</style>
