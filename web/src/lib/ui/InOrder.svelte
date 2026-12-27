<script>
  import { t } from '../i18n.js';
  import Icon from './Icon.svelte';
  import Logo from './Logo.svelte';
  /** Nothing to fix anywhere: the quavers, with a tick. compact: inside a dashboard card. */
  let { compact = false } = $props();
</script>

<div class={['order', {compact}]}>
  <span class="art" aria-hidden="true"><Logo variant="symbol" height={compact ? 44 : 72} /><span class="tick"><Icon name="check" size={compact ? 16 : 22} /></span></span>
  <h3>{t('Your library is in order')}</h3>
  <p class="muted">{t('New albums show up here when they need something.')}</p>
</div>

<style>
  .order { display: flex; flex-direction: column; align-items: center; text-align: center; gap: 10px; padding: 48px 16px; }
  .art { position: relative; width: 128px; height: 128px; border-radius: 44px; background: var(--primary-c); color: var(--on-primary-c);
    display: flex; align-items: center; justify-content: center; margin-bottom: 10px; }
  .art :global(svg[aria-label]) { display: block; }
  .tick { position: absolute; right: -8px; bottom: -8px; width: 40px; height: 40px; border-radius: 50%; background: var(--ok-c); color: var(--ok);
    display: flex; align-items: center; justify-content: center; border: 4px solid var(--bg); }
  .compact { padding: 20px 8px 12px; }
  .compact .art { width: 80px; height: 80px; border-radius: 28px; }
  .compact .tick { width: 30px; height: 30px; border-color: var(--s-low); }
</style>
