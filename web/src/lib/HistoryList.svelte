<script>
  import { untrack } from 'svelte';
  import { api } from './api.js';
  import HistoryChanges from './HistoryChanges.svelte';
  import { historyIcon, historyText } from './history.js';
  import { t, tn, tServer } from './i18n.js';
  import { href } from './router.svelte.js';
  import { app, fail, undo, undoGroup } from './state.svelte.js';
  import Button from './ui/Button.svelte';
  import Empty from './ui/Empty.svelte';
  import Icon from './ui/Icon.svelte';
  import { timeAgo } from './util.js';

  /** Saved changes, newest first, one line per album and action, with what changed and Undo. album: only that album or artist. */
  let { album = null, kind = 'all', q = '', onundone = undefined, showAlbum = true } = $props();
  let items = $state(null);
  let busy = $state('');
  let open = $state({}); // lines showing their before and after

  const PAGE = 100;
  let more = $state(false), loading = $state(false);
  let asked = 0; // only the latest answer counts: typing in the filter sends several requests

  /** The newest entries; older: the page after the last one shown. */
  async function load(older = false, count = PAGE) {
    const mine = ++asked;
    const params = new URLSearchParams({ kind, q, limit: String(count), grouped: '1' });
    if (album) params.set('album', album);
    if (older) params.set('before', items[items.length - 1].ids.at(-1));
    loading = true;
    try {
      const page = await api('/api/history?' + params);
      if (mine !== asked) return;
      items = older ? [...items, ...page] : page;
      more = page.length === count;
    } catch (err) { fail(err); items ??= []; } finally { if (mine === asked) loading = false; }
  }
  $effect(() => { album; kind; q; app.when; untrack(() => load()); });
  const shown = $derived(items || []);
  const day = (ts) => new Date(ts.replace(' ', 'T')).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
  const linkFor = (h) => (['artist', 'logo', 'artist-info'].includes(h.kind) ? href('artist', { name: h.album }) : h.album.startsWith('(') || (h.kind === 'duplicate' && !h.undone) ? null : href('album', { path: h.album }));

  async function doUndo(h) {
    const n = h.ids.length;
    if (!window.confirm(t('Restore the previous state of these files?') + (n > 1 ? `\n\n${tn(n, '{n} change', '{n} changes')}` : ''))) return;
    busy = h.id;
    try { await (n > 1 ? undoGroup(h.ids) : undo(h.id)); await load(false, Math.min(1000, Math.max(PAGE, items.length))); onundone?.(); } catch (err) { fail(err); } finally { busy = ''; }
  }
</script>

{#if items === null}
  <div class="list">{#each [1, 2, 3, 4] as i (i)}<div class="skeleton" style="height:60px"></div>{/each}</div>
{:else if !shown.length}
  <Empty icon="history" title={t('No changes saved yet.')} text={t('Every change Edda writes is listed here and can be undone.')} />
{:else}
  <div class="hl">
    {#each shown as h, i (h.id)}
      {#if i === 0 || day(h.ts) !== day(shown[i - 1].ts)}<div class="day label">{day(h.ts)}</div>{/if}
      <div class={['he', {undone: h.undone}]}>
        <span class="hi"><Icon name={historyIcon(h)} size={20} /></span>
        <div class="t grow">
          <div class="ellipsis">{historyText(h)}</div>
          <div class="tiny muted ellipsis">
            {#if showAlbum}{#if linkFor(h)}<a href={linkFor(h)}>{tServer(h.album)}</a>{:else}{tServer(h.album)}{/if} · {/if}{h.ts.slice(11, 16)} · {timeAgo(h.ts)}{h.ids.length > 1 ? ' · ' + tn(h.ids.length, '{n} change', '{n} changes') : ''}{h.undone ? ' · ' + t('undone') : ''}
          </div>
        </div>
        <div class="acts">
          <Button variant="text" size="s" icon={open[h.id] ? 'keyboard_arrow_up' : 'keyboard_arrow_down'} aria-expanded={!!open[h.id]} onclick={() => (open[h.id] = !open[h.id])}>{t('Changes')}</Button>
          {#if !h.undone && !app.cfg.readOnly}<Button variant="text" size="s" icon="undo" busy={busy === h.id} onclick={() => doUndo(h)}>{t('Undo')}</Button>{/if}
        </div>
      </div>
      {#if open[h.id]}<HistoryChanges ids={h.ids} />{/if}
    {/each}
    {#if more}<div class="row older"><Button variant="text" busy={loading} onclick={() => load(true)}>{t('Show more')}</Button></div>{/if}
  </div>
{/if}

<style>
  .hl { display: flex; flex-direction: column; }
  .older { justify-content: center; padding-top: 8px; }
  .day { padding: 16px 8px 6px; }
  .day:first-child { padding-top: 0; }
  .he { display: flex; align-items: center; gap: 14px; padding: 10px 8px; border-radius: 18px; min-width: 0; }
  .he:hover { background: color-mix(in srgb, var(--on) 4%, transparent); }
  .acts { display: flex; gap: 4px; flex: none; }
  /* A phone: the buttons go under the text instead of squeezing it. */
  @media (max-width: 600px) {
    .he { flex-wrap: wrap; row-gap: 2px; }
    .t { flex-basis: calc(100% - 54px); }
    .acts { margin-left: auto; }
  }
  .undone { opacity: .55; }
  .hi { width: 40px; height: 40px; border-radius: 14px; background: var(--s-high); color: var(--on-var); display: flex; align-items: center; justify-content: center; flex: none; }
</style>
