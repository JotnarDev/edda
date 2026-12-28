<script>
  import { api, post } from '../lib/api.js';
  import { fmtNum, t, tn, tServer } from '../lib/i18n.js';
  import { href } from '../lib/router.svelte.js';
  import { app, fail, refresh, toast } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Chip from '../lib/ui/Chip.svelte';
  import Cover from '../lib/ui/Cover.svelte';
  import Empty from '../lib/ui/Empty.svelte';
  import Tabs from '../lib/ui/Tabs.svelte';
  import SongDuplicates from './SongDuplicates.svelte';
  import { coverUrl } from '../lib/util.js';

  let data = $state(null);
  let keep = $state({}); // group's best path -> the path chosen to stay
  let busy = $state('');
  let tab = $state('albums');

  async function load() {
    try { data = await api('/api/duplicates'); } catch (e) { fail(e); data = { groups: [], trash: { files: 0 } }; }
  }
  $effect(() => { app.undone; app.when; load(); });
  const size = (bytes) => `${fmtNum(Math.round(bytes / 1e6))} MB`;

  async function setAside(g) {
    const stays = keep[g.best] || g.best;
    const others = g.copies.map((c) => c.path).filter((p) => p !== stays);
    const ask = `${tn(others.length, 'Set {n} copy aside?', 'Set {n} copies aside?')}\n\n${t('Keeping: {path}', { path: stays })}\n\n${t('The files move to .edda-trash in your music folder, and History can undo it. Your music server may drop play counts and playlist entries of the copy it loses.')}`;
    if (!window.confirm(ask)) return;
    busy = g.best;
    try {
      const r = await post('/api/duplicates/remove', { keep: stays, remove: others });
      toast([tn(others.length, '{n} copy set aside.', '{n} copies set aside.'), ...(r.errors || []).map(tServer)].join(' '));
      await Promise.all([load(), refresh()]);
    } catch (e) { fail(e); load(); } finally { busy = ''; }
  }
</script>

<div class="page">
  <header class="page-head"><div class="grow"><h1>{t('Duplicates')}</h1><p>{t('Albums and songs you have more than once. Pick the copy to keep; the others are set aside, not deleted.')}</p></div></header>

  <Tabs items={[{ id: 'albums', label: t('Albums') }, { id: 'songs', label: t('Songs') }]} bind:value={tab} />

  {#if tab === 'songs'}
    <SongDuplicates />
  {:else if !data}
    <div class="skeleton" style="height:180px"></div>
  {:else}
    {#each data.groups as g (g.best)}
      <section class="card">
        <div class="card-head"><h2>{g.copies[0].album} <span class="muted">— {g.copies[0].artist}</span></h2></div>
        <div class="list">
          {#each g.copies as c (c.path)}
            <label class={['li', 'copy', {sel: (keep[g.best] || g.best) === c.path}]}>
              <input type="radio" name={g.best} checked={(keep[g.best] || g.best) === c.path} onchange={() => (keep[g.best] = c.path)} />
              <Cover src={coverUrl(c.first, 96, c.cv)} name={c.album} size={48} radius="12px" />
              <span class="t"><span class="n"><a href={href('album', { path: c.path })}>{c.path}</a></span>
                <span class="s">{[c.formats.join(' + '), c.bitrate ? c.bitrate + ' kbps' : '', tn(c.tracks, '{n} track', '{n} tracks'), size(c.size)].filter(Boolean).join(' · ')}</span></span>
              {#if c.path === g.best}<Chip tone="ok" icon="check">{t('best quality')}</Chip>{/if}
              {#if c.lossless}<Chip>{t('lossless')}</Chip>{/if}
              {#if !c.matched}<Chip tone="warn">{t('not matched on MusicBrainz')}</Chip>{/if}
              {#if !c.cover}<Chip tone="warn">{t('No cover')}</Chip>{/if}
            </label>
          {/each}
        </div>
        <div class="row end"><Button icon="drive_file_move" busy={busy === g.best} disabled={app.cfg.readOnly || !!busy} onclick={() => setAside(g)}>{t('Keep the selected one')}</Button></div>
      </section>
    {:else}
      <Empty icon="check_circle" title={t('No duplicates')} text={t('Every album is in your library only once.')} />
    {/each}
    {#if data.trash.files}
      <p class="small muted">{tn(data.trash.files, '{n} file waits in the .edda-trash folder ({size}). Delete that folder yourself to free the space.', '{n} files wait in the .edda-trash folder ({size}). Delete that folder yourself to free the space.', { size: size(data.trash.size) })}</p>
    {/if}
  {/if}
</div>

<style>
  .copy { cursor: pointer; flex-wrap: wrap; }
  .copy input { width: 18px; height: 18px; accent-color: var(--primary); margin: 0; flex: none; }
  .copy .t { flex: 1 1 240px; }
  .end { justify-content: flex-end; padding-top: 12px; }
</style>
