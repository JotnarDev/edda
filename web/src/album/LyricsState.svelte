<script>
  import { t } from '../lib/i18n.js';
  import { app, trName } from '../lib/state.svelte.js';
  let { track, onclick } = $props();
  const S = $derived({ synced: [t('Synced'), 'ok'], plain: [t('Plain'), 'mid'], instrumental: [t('Instrumental'), 'mid'], '': [t('None'), 'none'] }[track.lyrics || '']);
</script>

<span class="wrap">
  <button type="button" class="ly {S[1]}" {onclick} title={t('See, search or edit the lyrics')}>{S[0]}</button>
  {#if track.tr}<span class="tr" title={t('Has a translation ({lang})', { lang: trName() })}>{(app.cfg.translateFile || '').toUpperCase()}</span>{/if}
</span>

<style>
  .wrap { display: inline-flex; align-items: center; gap: 6px; }
  .ly { height: 30px; padding: 0 12px; border-radius: 15px; border: 0; font-size: 12px; font-weight: 650; white-space: nowrap; }
  .ok { background: var(--ok-c); color: var(--ok); }
  .mid { background: var(--warn-c); color: var(--warn); }
  .none { background: transparent; color: var(--on-var); box-shadow: inset 0 0 0 1px var(--outline-var); }
  .ly:hover { filter: brightness(1.15); }
  .tr { font-size: 11px; font-weight: 700; padding: 3px 7px; border-radius: 8px; background: var(--skald-c); color: var(--on-skald-c); }
</style>
