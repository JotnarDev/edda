<script>
  import { t } from '../lib/i18n.js';
  import { shortcut } from '../lib/keys.js';
  import { player, seek, step, stop, toggle } from '../lib/player.svelte.js';
  import IconButton from '../lib/ui/IconButton.svelte';
  import { fmtLen } from '../lib/util.js';

  // p anywhere; Space when the focus is not on something that Space already works
  function key(e) {
    const k = shortcut(e);
    if (!player.file || (k !== 'p' && k !== ' ')) return;
    if (k === ' ' && e.target?.closest?.('button, a, input, summary, [role=grid], [role=tab]')) return;
    e.preventDefault();
    toggle();
  }
</script>

<svelte:window onkeydown={key} />

{#if player.file}
  <div class="player" role="region" aria-label={t('Player')}>
    <IconButton icon="skip_previous" label={t('Previous song')} onclick={() => step(-1)} />
    <IconButton icon={player.playing ? 'pause' : 'play_arrow'} fill variant="tonal" label={player.playing ? t('Pause') : t('Play')} onclick={toggle} />
    <IconButton icon="skip_next" label={t('Next song')} onclick={() => step(1)} />
    <span class="what"><b class="ellipsis">{player.title}</b><span class="ellipsis muted">{player.artist}</span></span>
    <span class="t muted">{fmtLen(player.time)}</span>
    <input type="range" min="0" max={player.duration || 0} step="1" value={player.time} aria-label={t('Position')} oninput={(e) => seek(+e.currentTarget.value)} />
    <span class="t muted">{fmtLen(player.duration)}</span>
    <IconButton icon="close" label={t('Stop')} onclick={stop} />
  </div>
{/if}

<style>
  .player { position: fixed; z-index: 35; left: var(--nav-offset, 0px); right: 0; bottom: 0; height: 64px; display: flex; align-items: center; gap: 8px; padding: 0 16px;
    background: var(--s-high); border-top: 1px solid var(--outline-var); }
  .what { display: flex; flex-direction: column; min-width: 0; flex: 0 1 260px; font-size: 13px; line-height: 1.3; }
  .t { font-size: 12px; font-variant-numeric: tabular-nums; }
  input { flex: 1; min-width: 40px; accent-color: var(--primary); }
  @media (max-width: 840px) {
    .player { bottom: calc(80px + env(safe-area-inset-bottom)); padding: 0 8px; gap: 2px; }
    .what { flex: 1; }
    input, .t { display: none; }
  }
</style>
