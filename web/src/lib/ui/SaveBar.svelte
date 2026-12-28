<script>
  import { t } from '../i18n.js';
  import { shortcut } from '../keys.js';
  import { app } from '../state.svelte.js';
  import Button from './Button.svelte';
  /** Floating bar shown while there are unsaved changes. */
  let { show = false, text = '', onsave, ondiscard, busy = false, saveLabel = '' } = $props();
  function key(e) {
    if (!show || busy || app.cfg.readOnly || shortcut(e) !== 's') return;
    e.preventDefault();
    onsave?.();
  }
</script>

<svelte:window onkeydown={key} />

{#if show}
  <div class="savebar" role="region" aria-label={t('Unsaved changes')}>
    <span class="dot" aria-hidden="true"></span>
    <span class="txt">{text}</span>
    <Button variant="text" onclick={ondiscard} disabled={busy}>{t('Discard')}</Button>
    <Button icon="save" onclick={onsave} {busy} disabled={app.cfg.readOnly} title={app.cfg.readOnly ? t('Edda is in read-only mode') : undefined}>{saveLabel || t('Save to files')}</Button>
  </div>
{/if}

<style>
  .savebar { position: fixed; z-index: 30; left: 50%; bottom: calc(24px + var(--player-h, 0px)); transform: translateX(calc(-50% + var(--nav-offset, 0px) / 2)); display: flex; align-items: center; gap: 12px;
    padding: 10px 10px 10px 20px; border-radius: var(--r-full); background: var(--s-highest); box-shadow: var(--shadow); max-width: calc(100vw - 32px);
    animation: up .35s var(--ease-spring); }
  @keyframes up { from { transform: translate(calc(-50% + var(--nav-offset, 0px) / 2), 40px); opacity: 0; } }
  .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--primary); flex: none; }
  .txt { font-size: 14px; font-weight: 550; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
  @media (max-width: 840px) {
    .savebar { bottom: calc(88px + env(safe-area-inset-bottom) + var(--player-h, 0px)); left: 12px; right: 12px; transform: none; border-radius: 24px; }
    @keyframes up { from { transform: translateY(40px); opacity: 0; } }
  }
</style>
