<script>
  import { onDestroy } from 'svelte';
  import { api, del, post } from '../lib/api.js';
  import { t, tn } from '../lib/i18n.js';
  import { addGuard, href } from '../lib/router.svelte.js';
  import { app, fail, toast } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Chip from '../lib/ui/Chip.svelte';
  import Cover from '../lib/ui/Cover.svelte';
  import Dialog from '../lib/ui/Dialog.svelte';
  import Empty from '../lib/ui/Empty.svelte';
  import Icon from '../lib/ui/Icon.svelte';
  import IconButton from '../lib/ui/IconButton.svelte';
  import SaveBar from '../lib/ui/SaveBar.svelte';
  import Switch from '../lib/ui/Switch.svelte';
  import { enc, fmtDur, fmtLen } from '../lib/util.js';

  let lists = $state(null);
  let err = $state('');
  let sel = $state(null);
  let p = $state(null); // detail
  let songs = $state([]); // edited order
  let showDetail = $state(false); // phone
  let editOpen = $state(false), newOpen = $state(false);
  let form = $state({ name: '', comment: '', public: false });
  let newName = $state('');
  let saving = $state(false);
  let q = $state(''), found = $state([]), searching = $state(false);
  let dragFrom = $state(-1), dragOver = $state(-1);
  let searchTimer;

  const ndCover = (id, size = 300) => (id ? `/api/navidrome/cover?id=${enc(id)}&size=${size}` : '');
  const order = $derived(songs.map((s) => s.id).join(','));
  const savedOrder = $derived((p?.entries || []).map((s) => s.id).join(','));
  const dirty = $derived(!!p && order !== savedOrder);
  const removeGuard = addGuard(() => dirty);
  onDestroy(removeGuard);

  async function loadLists() {
    err = '';
    try {
      lists = (await api('/api/playlists')).playlists;
      if (!sel && lists.length && !matchMedia('(max-width: 900px)').matches) open(lists[0].id);
    } catch (e) { err = e.message; lists = []; }
  }
  async function open(id) {
    if (dirty && !window.confirm(t('You have unsaved changes. Discard them?'))) return;
    sel = id; showDetail = true; p = null;
    try { p = await api('/api/playlists/' + enc(id)); songs = [...p.entries]; } catch (e) { fail(e); }
  }
  $effect(() => { if (app.cfg.navidrome) loadLists(); });

  async function update(body, msg = '') {
    try {
      p = await post('/api/playlists/' + enc(p.id), body);
      songs = [...p.entries];
      lists = lists.map((x) => (x.id === p.id ? { ...x, ...p } : x));
      if (msg) toast(msg);
    } catch (e) { fail(e); }
  }
  async function saveSongs() {
    saving = true;
    await update({ songs: songs.map((s) => s.id) }, t('Playlist saved in Navidrome.'));
    saving = false;
  }
  async function create() {
    try {
      const r = await post('/api/playlists', { name: newName.trim() });
      newOpen = false; newName = '';
      await loadLists();
      if (r.id) open(r.id);
    } catch (e) { fail(e); }
  }
  async function remove() {
    if (!window.confirm(t('Delete the playlist “{name}” from Navidrome? This cannot be undone.', { name: p.name }))) return;
    try { await del('/api/playlists/' + enc(p.id)); p = null; sel = null; showDetail = false; await loadLists(); } catch (e) { fail(e); }
  }
  function search() {
    clearTimeout(searchTimer);
    if (!q.trim()) { found = []; return; }
    searchTimer = setTimeout(async () => {
      searching = true;
      try { found = (await api('/api/navidrome/search?q=' + enc(q.trim()))).songs; } catch (e) { fail(e); } finally { searching = false; }
    }, 300);
  }
  function move(from, to) {
    if (to < 0 || to >= songs.length || from === to) return;
    const s = [...songs];
    const [x] = s.splice(from, 1);
    s.splice(to, 0, x);
    songs = s;
  }
  const shownInSkald = $derived((lists || []).filter((x) => x.skald).sort((a, b) => (a.order ?? 99) - (b.order ?? 99)));
  const position = $derived(p ? shownInSkald.findIndex((x) => x.id === p.id) + 1 : 0);
  const locked = $derived(!!p?.readonly || app.cfg.readOnly);
</script>

<div class="page">
  {#if !app.cfg.navidrome}
    <header class="page-head"><div class="grow"><h1>{t('Playlists')}</h1></div></header>
    <Empty icon="dns" title={t('Connect Navidrome first')} text={t('Playlists live in Navidrome, so every player sees the same ones. Add its address and a user in Settings, and Edda can organise them and choose which ones Skald shows.')}>
      <Button icon="settings" href={href('settings', { s: 'apps' })}>{t('Open Settings')}</Button>
    </Empty>
  {:else}
    <header class="page-head">
      <div class="grow"><h1>{t('Playlists')}</h1>
        <p><Icon name="dns" size={16} /> {[t('From Navidrome'), lists && tn(lists.length, '{n} playlist', '{n} playlists'), lists && app.cfg.skald && t('{n} shown in Skald', { n: shownInSkald.length })].filter(Boolean).join(' · ')}</p></div>
      <Button icon="add" onclick={() => (newOpen = true)} disabled={app.cfg.readOnly}>{t('New playlist')}</Button>
    </header>

    {#if err}
      <Empty icon="cloud_off" title={t('Navidrome did not answer')} text={err}><Button variant="neutral" onclick={loadLists}>{t('Try again')}</Button></Empty>
    {:else if lists === null}
      <div class="skeleton" style="height:400px"></div>
    {:else if !lists.length}
      <Empty icon="queue_music" title={t('No playlists yet')} text={t('Create one here or in any Navidrome player.')} />
    {:else}
      <section class={['split', {detail: showDetail}]}>
        <div class="card tight plist">
          {#each lists as x (x.id)}
            <button type="button" class={['li', {sel: sel === x.id}]} onclick={() => open(x.id)}>
              <Cover src={ndCover(x.cover, 120)} name={x.name} size={52} radius="14px" />
              <span class="t"><span class="n">{x.name}</span><span class="s">{tn(x.songs, '{n} song', '{n} songs')} · {x.public ? t('public') : t('private')}</span></span>
              {#if app.cfg.skald}<span class={['eye', {on: x.skald}]} title={x.skald ? t('Shown in Skald') : t('Hidden in Skald')}><Icon name={x.skald ? 'visibility' : 'visibility_off'} size={20} /></span>{/if}
            </button>
          {/each}
        </div>

        <div class="pd">
          {#if showDetail}<div class="only-phone"><Button variant="text" icon="arrow_back" onclick={() => (showDetail = false)}>{t('Playlists')}</Button></div>{/if}
          {#if !p}
            {#if sel}<div class="skeleton" style="height:240px"></div>{/if}
          {:else}
            <div class="card phead">
              <div class="pcov">
                {#if p.cover}<img src={ndCover(p.cover, 400)} alt="" />
                {:else if songs.some((s) => s.cover)}{#each songs.filter((s) => s.cover).slice(0, 4) as s (s.id)}<img src={ndCover(s.cover, 200)} alt="" />{/each}
                {:else}<Cover name={p.name} size={176} radius="28px" />{/if}
              </div>
              <div class="grow pinfo">
                <span class="label">{[t('Playlist'), tn(songs.length, '{n} song', '{n} songs'), fmtDur(songs.reduce((a, s) => a + (s.duration || 0), 0))].filter(Boolean).join(' · ')}</span>
                <h2>{p.name}</h2>
                {#if p.comment}<p class="muted">{p.comment}</p>{/if}
                <div class="row">
                  <Chip>{p.public ? t('public') : t('private')}</Chip>{#if p.owner}<Chip>{t('Owner: {name}', { name: p.owner })}</Chip>{/if}
                  {#if p.readonly}<Chip tone="warn" icon="lock">{t('Owned by another user')}</Chip>{/if}
                </div>
                <div class="row">
                  <Button variant="neutral" icon="edit" disabled={locked} onclick={() => { form = { name: p.name, comment: p.comment, public: p.public }; editOpen = true; }}>{t('Name & description')}</Button>
                  <Button variant="danger" icon="delete" disabled={locked} onclick={remove}>{t('Delete')}</Button>
                </div>
              </div>
            </div>

            {#if app.cfg.skald}
              <div class="card skald">
                <div class="card-head"><span class="sk"><Icon name="play_arrow" fill size={20} /></span><h3>{t('In Skald')}</h3></div>
                <div class="setting"><div class="d"><b>{t('Show on the Skald home screen')}</b><span>{t('Skald lists the chosen playlists on its home screen, in this order.')}</span></div>
                  <Switch checked={p.skald} label={t('Show on the Skald home screen')} disabled={app.cfg.readOnly}
                    onchange={(v) => update({ skald: v, order: v ? shownInSkald.length + 1 : null })} /></div>
                <div class="setting"><div class="d"><b>{t('Download for offline on phones')}</b><span>{t('Skald keeps a copy on the phone to listen without connection.')}</span></div>
                  <Switch checked={p.offline} label={t('Download for offline on phones')} disabled={app.cfg.readOnly} onchange={(v) => update({ offline: v })} /></div>
                {#if p.skald}
                  <div class="setting"><div class="d"><b>{t('Position on the home screen')}</b></div>
                    <select class="input pos" value={position} aria-label={t('Position on the home screen')} disabled={app.cfg.readOnly}
                      onchange={async (e) => {
                        const to = +e.currentTarget.value, rest = shownInSkald.filter((x) => x.id !== p.id);
                        rest.splice(to - 1, 0, p);
                        for (const [i, x] of rest.entries()) if ((x.order ?? 0) !== i + 1) await post('/api/playlists/' + enc(x.id), { order: i + 1 });
                        await loadLists(); p = { ...p, order: to };
                      }}>
                      {#each shownInSkald as _, i (i)}<option value={i + 1}>{t('{n} of {total}', { n: i + 1, total: shownInSkald.length })}</option>{/each}
                    </select></div>
                {/if}
              </div>
            {/if}

            <div class="card songs">
              <div class="card-head"><h3>{t('Songs')}</h3>
                {#if !locked}
                  <div class="add">
                    <label class="addf"><Icon name="add" size={20} /><input bind:value={q} oninput={search} placeholder={t('Add songs…')} aria-label={t('Add songs…')} /></label>
                    {#if q.trim()}
                      <div class="pop">
                        {#if searching}<p class="small muted pad">{t('Searching…')}</p>{/if}
                        {#each found as s (s.id)}
                          {const inList = $derived(songs.some((x) => x.id === s.id))}
                          <button type="button" class="li" disabled={inList} onclick={() => { songs = [...songs, s]; }}>
                            <Cover src={ndCover(s.cover, 80)} name={s.album} size={36} radius="8px" />
                            <span class="t"><span class="n">{s.title}</span><span class="s">{s.artist} · {s.album}</span></span>
                            <Icon name={inList ? 'check' : 'add'} size={20} />
                          </button>
                        {:else}{#if !searching}<p class="small muted pad">{t('Nothing matches.')}</p>{/if}{/each}
                      </div>
                    {/if}
                  </div>
                {/if}
              </div>
              {#each songs as s, i (s.id + ':' + i)}
                <div class={['song', {over: dragOver === i, dragging: dragFrom === i}]} role="listitem" draggable={!locked} ondragstart={() => (dragFrom = i)} ondragend={() => { dragFrom = dragOver = -1; }} ondragover={(e) => { e.preventDefault(); dragOver = i; }} ondrop={(e) => { e.preventDefault(); move(dragFrom, i); dragFrom = dragOver = -1; }}>
                  {#if !locked}<span class="handle" aria-hidden="true"><Icon name="drag_indicator" size={20} /></span>{/if}
                  <Cover src={ndCover(s.cover, 80)} name={s.album} size={40} radius="10px" />
                  <span class="t grow"><span class="n ellipsis">{s.title}</span><span class="s ellipsis">{s.artist} · {s.album}</span></span>
                  <span class="small muted len">{fmtLen(s.duration)}</span>
                  {#if !locked}
                    <span class="mv">
                      <IconButton icon="arrow_upward" size={32} label={t('Move up')} disabled={i === 0} onclick={() => move(i, i - 1)} />
                      <IconButton icon="arrow_downward" size={32} label={t('Move down')} disabled={i === songs.length - 1} onclick={() => move(i, i + 1)} />
                    </span>
                    <IconButton icon="close" size={36} label={t('Remove from playlist')} onclick={() => (songs = songs.filter((_, j) => j !== i))} />
                  {/if}
                </div>
              {:else}<p class="muted small">{t('Empty playlist. Add songs with the box above.')}</p>{/each}
            </div>
          {/if}
        </div>
      </section>
    {/if}
  {/if}
</div>

<SaveBar show={dirty} text={t('Songs changed')} onsave={saveSongs} ondiscard={() => (songs = [...p.entries])} busy={saving} saveLabel={t('Save playlist')} />

<Dialog bind:open={editOpen} title={t('Name & description')}>
  <div class="stack">
    <label class="field"><span>{t('Name')}</span><input bind:value={form.name} /></label>
    <label class="field"><span>{t('Description')}</span><textarea rows="3" bind:value={form.comment}></textarea></label>
    <label class="check"><input type="checkbox" bind:checked={form.public} /> {t('Public: other Navidrome users can see it')}</label>
  </div>
  {#snippet actions()}
    <Button variant="text" onclick={() => (editOpen = false)}>{t('Cancel')}</Button>
    <Button disabled={!form.name.trim()} onclick={async () => { await update({ name: form.name.trim(), comment: form.comment, public: form.public }, t('Saved.')); editOpen = false; }}>{t('Save')}</Button>
  {/snippet}
</Dialog>
<Dialog bind:open={newOpen} title={t('New playlist')}>
  <label class="field"><span>{t('Name')}</span><input bind:value={newName} onkeydown={(e) => e.key === 'Enter' && newName.trim() && create()} /></label>
  {#snippet actions()}
    <Button variant="text" onclick={() => (newOpen = false)}>{t('Cancel')}</Button>
    <Button onclick={create} disabled={!newName.trim()}>{t('Create')}</Button>
  {/snippet}
</Dialog>

<style>
  .page-head p { display: flex; align-items: center; gap: 6px; }
  .split { display: grid; grid-template-columns: minmax(280px, 380px) minmax(0, 1fr); gap: 24px; align-items: start; }
  .plist { padding: 8px; position: sticky; top: calc(var(--top-h) + 8px); max-height: calc(100vh - var(--top-h) - 32px); overflow: auto; }
  .eye { color: var(--outline); display: flex; }
  .eye.on { color: var(--ok); }
  .pd { display: flex; flex-direction: column; gap: 24px; min-width: 0; }
  .phead { display: flex; gap: 24px; align-items: flex-end; flex-wrap: wrap; }
  .pcov { width: 176px; height: 176px; border-radius: 28px; overflow: hidden; display: grid; grid-template-columns: 1fr 1fr; background: var(--s-high); flex: none; }
  .pcov img { width: 100%; height: 100%; object-fit: cover; }
  .pcov > :global(:only-child) { grid-column: 1 / -1; grid-row: 1 / -1; width: 100%; height: 100%; }
  .pinfo { display: flex; flex-direction: column; gap: 10px; min-width: 240px; }
  .pinfo .label { color: var(--primary-text); }
  .pinfo h2 { font-size: 36px; }
  .sk { width: 36px; height: 36px; border-radius: 12px; background: var(--skald-c); color: var(--on-skald-c); display: flex; align-items: center; justify-content: center; }
  .skald .card-head h3 { flex: 1; }
  .pos { width: auto; }
  .songs { padding: 20px 12px; }
  .songs .card-head { padding: 0 12px; }
  .add { position: relative; }
  .addf { display: flex; align-items: center; gap: 8px; height: 40px; padding: 0 14px; border-radius: 20px; background: var(--s); color: var(--on-var); }
  .addf input { width: 200px; border: 0; outline: 0; background: transparent; color: var(--on); font-size: 14px; }
  .pop { position: absolute; right: 0; top: 46px; z-index: 10; width: min(420px, 80vw); max-height: 360px; overflow: auto; background: var(--s-high); border-radius: 20px; padding: 6px; box-shadow: var(--shadow); }
  .pop .li:disabled { opacity: .5; }
  .pad { padding: 10px 12px; }
  .song { display: flex; align-items: center; gap: 12px; padding: 6px 8px; border-radius: 16px; min-width: 0; }
  .song:hover { background: color-mix(in srgb, var(--on) 4%, transparent); }
  .song.over { box-shadow: inset 0 2px 0 var(--primary); }
  .song.dragging { opacity: .4; }
  .handle { color: var(--outline); cursor: grab; display: flex; }
  .song .t { min-width: 0; display: flex; flex-direction: column; }
  .song .n { font-size: 14px; font-weight: 550; }
  .song .s { font-size: 12px; color: var(--on-var); }
  .len { font-variant-numeric: tabular-nums; }
  .mv { display: flex; opacity: 0; transition: opacity .15s; }
  .song:hover .mv, .song:focus-within .mv { opacity: 1; }
  .only-phone { display: none; }
  @media (max-width: 900px) {
    .split { grid-template-columns: minmax(0, 1fr); }
    .split.detail .plist { display: none; }
    .split:not(.detail) .pd { display: none; }
    .plist { position: static; max-height: none; }
    .only-phone { display: block; }
    .pcov { width: 120px; height: 120px; }
    .pinfo h2 { font-size: 28px; }
    .mv { opacity: 1; }
    .handle, .len { display: none; }
    .addf input { width: 120px; }
  }
</style>
