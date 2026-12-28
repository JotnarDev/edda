<script>
  import { onMount } from 'svelte';
  import { api } from './api.js';
  import { fmtNum, t, tServer } from './i18n.js';
  import Icon from './ui/Icon.svelte';
  import { LABELS } from './util.js';

  /** Before and after of the entries of one line of the history. */
  let { ids } = $props();
  let data = $state(null), err = $state('');
  const L = LABELS();
  const NAMES = { cover: t('Cover'), lyrics: t('Lyrics'), replaygain: 'ReplayGain', nfo: 'NFO', folder: t('Folder'), file: t('File name') };
  // the cover and the NFO are not kept as text: only that they changed is known
  const opaque = (c) => c.before === null && c.after === null;
  const value = (v) => (v === null ? '—' : v === '' ? t('(empty)') : v);

  onMount(async () => {
    try { data = await api('/api/history/changes?ids=' + ids.join(',')); } catch (e) { err = e.message; }
  });
</script>

<div class="hc">
  {#if err}
    <p class="small err">{tServer(err)}</p>
  {:else if !data}
    <div class="skeleton" style="height:32px"></div>
  {:else}
    {#each data.changes as c (c.file + c.field)}
      <div class="c">
        <span class="f ellipsis muted" title={c.file}>{c.file.split('/').pop()}</span>
        <span class="k">{NAMES[c.field] || L[c.field] || c.field}</span>
        {#if opaque(c)}
          <span class="muted">{t('changed')}</span><span></span><span></span>
        {:else}
          <span class="v old">{value(c.before)}</span>
          <Icon name="arrow_forward" size={14} />
          <span class="v">{value(c.after)}</span>
        {/if}
      </div>
    {:else}
      <p class="small muted">{t('No details were kept for this change.')}</p>
    {/each}
    {#if data.total > data.changes.length}<p class="small muted">{t('…and {n} more', { n: fmtNum(data.total - data.changes.length) })}</p>{/if}
  {/if}
</div>

<style>
  .hc { margin: 0 8px 8px 62px; padding: 8px 12px; border-radius: 14px; background: var(--s); display: flex; flex-direction: column; gap: 6px; max-height: 360px; overflow: auto; }
  .c { display: grid; grid-template-columns: minmax(0, 1.2fr) 130px minmax(0, 1fr) auto minmax(0, 1fr); gap: 10px; align-items: start; font-size: 13px; }
  .k { font-weight: 600; }
  .v { white-space: pre-line; overflow-wrap: anywhere; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 4; line-clamp: 4; overflow: hidden; }
  .old { color: var(--on-var); }
  @media (max-width: 840px) {
    .hc { margin-left: 8px; }
    .c { grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); }
    .c .f, .c .k { grid-column: 1 / -1; }
  }
</style>
