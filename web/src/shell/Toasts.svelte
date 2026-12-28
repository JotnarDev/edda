<script>
  import { t } from '../lib/i18n.js';
  import { app, dismiss } from '../lib/state.svelte.js';
  import IconButton from '../lib/ui/IconButton.svelte';
</script>

<div class="toasts" aria-live="polite">
  {#each app.toasts as x (x.id)}
    <div class="toast">
      <span class="txt">{x.text}</span>
      {#if x.action}<button type="button" class="act" onclick={() => { dismiss(x.id); x.action.run(); }}>{x.action.label}</button>{/if}
      <IconButton icon="close" label={t('Close')} size={32} onclick={() => dismiss(x.id)} />
    </div>
  {/each}
</div>

<style>
  .toasts { position: fixed; z-index: 60; left: 50%; bottom: calc(24px + var(--player-h, 0px)); transform: translateX(-50%); display: flex; flex-direction: column; gap: 8px; width: min(560px, calc(100vw - 24px)); pointer-events: none; }
  .toast { pointer-events: auto; display: flex; align-items: center; gap: 8px; padding: 6px 6px 6px 18px; min-height: 48px; border-radius: var(--r-m);
    background: var(--on); color: var(--bg); box-shadow: var(--shadow); animation: in .3s var(--ease-spring); }
  .toast :global(.ib) { color: var(--bg); }
  @keyframes in { from { transform: translateY(16px); opacity: 0; } }
  .txt { flex: 1; font-size: 14px; }
  .act { border: 0; background: transparent; color: var(--inv-primary); font-weight: 700; padding: 8px 12px; border-radius: 12px; }
  .act:hover { background: color-mix(in srgb, var(--bg) 12%, transparent); }
  @media (max-width: 840px) { .toasts { bottom: calc(92px + env(safe-area-inset-bottom) + var(--player-h, 0px)); } }
  /* never on top of the save bar or the bottom navigation: that hid “Save to files” */
  :global(body:has(.savebar)) .toasts { bottom: calc(100px + var(--player-h, 0px)); }
  @media (max-width: 840px) {
    .toasts { bottom: calc(92px + env(safe-area-inset-bottom) + var(--player-h, 0px)); }
    :global(body:has(.savebar)) .toasts { bottom: calc(172px + env(safe-area-inset-bottom) + var(--player-h, 0px)); }
  }
</style>
