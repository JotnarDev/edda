<script module>
  let cache = null; // the rows of the last visit: the table shows at once and refreshes behind
  let lastFilter = null;
</script>

<script>
  import { onDestroy, onMount, tick, untrack } from 'svelte';
  import { api, post } from '../api.js';
  import { fmtNum, t, tn, tServer } from '../i18n.js';
  import { play, player } from '../player.svelte.js';
  import { addGuard, href } from '../router.svelte.js';
  import { app, fail, loadAlbums, loadDash, toast, undoGroup } from '../state.svelte.js';
  import Button from '../ui/Button.svelte';
  import Empty from '../ui/Empty.svelte';
  import Icon from '../ui/Icon.svelte';
  import SaveBar from '../ui/SaveBar.svelte';
  import { columns, layout, resetLayout, saveLayout } from './columns.js';
  import ColumnsDialog from './ColumnsDialog.svelte';
  import { applyFilter, EMPTY_FILTER, problemsOf, saveBodies, select, sortRows, toRows } from './data.js';
  import Filters from './Filters.svelte';
  import EditSelectedDialog from './EditSelectedDialog.svelte';
  import PreviewDialog from './PreviewDialog.svelte';

  let { compact = false } = $props();

  const all = columns();
  let list = $state.raw(layout(all));
  const shown = $derived(list.filter((c) => c.on).map((c) => all.find((a) => a.id === c.id)));
  const template = $derived(['32px', '30px', ...shown.map((c) => c.width)].join(' '));
  let choosing = $state(false);

  let rows = $state.raw(cache);
  let pending = $state(0);
  let sort = $state.raw(JSON.parse(localStorage.getItem('tableSort') || '["folder",1]'));
  let filter = $state.raw(lastFilter || EMPTY_FILTER());
  $effect(() => { lastFilter = filter; });
  // sorted once; typing in a filter only filters, which is what has to be quick
  const sorted = $derived(rows ? sortRows(rows, sort[0], sort[1]) : []);
  const view = $derived(applyFilter(sorted, filter));
  const byFile = $derived(new Map((rows || []).map((r) => [r.file, r])));
  function sortBy(id) {
    sort = [id, sort[0] === id ? -sort[1] : 1];
    localStorage.setItem('tableSort', JSON.stringify(sort));
  }

  let asked = 0, again;
  async function load() {
    const mine = ++asked;
    clearTimeout(again);
    try {
      const data = await api('/api/tracks');
      if (mine !== asked) return;
      cache = rows = toRows(data);
      pending = data.pending;
      if (pending || !data.ready) again = setTimeout(load, 500);
    } catch (err) { fail(err); rows ??= []; }
  }
  onMount(load);
  // after a scan, a save or an undo
  let seen = `${app.when} ${app.undone}`;
  $effect(() => {
    const now = `${app.when} ${app.undone}`;
    if (now !== seen) { seen = now; untrack(load); }
  });

  // ---------------- edits: kept here until they are reviewed and confirmed
  let edits = $state.raw(new Map()); // file -> { tag: new value }
  const nValues = $derived([...edits.values()].reduce((n, tags) => n + Object.keys(tags).length, 0));
  const removeGuard = addGuard(() => edits.size > 0);
  onDestroy(() => { removeGuard(); clearTimeout(again); });
  const value = (r, col) => (col.edit ? edits.get(r.file)?.[col.edit] ?? r[col.edit] : col.text(r));
  const changed = (r, col) => !!col.edit && edits.get(r.file)?.[col.edit] !== undefined;
  function setCells(files, tag, text) {
    const out = new Map(edits);
    for (const file of files) {
      const tags = { ...out.get(file), [tag]: text };
      if (text === (byFile.get(file)?.[tag] ?? '')) delete tags[tag];
      if (Object.keys(tags).length) out.set(file, tags); else out.delete(file);
    }
    edits = out;
  }

  // ---------------- selection: Ctrl adds, Shift selects a range, Space with the keyboard
  let picked = $state.raw(new Set()); // files
  let anchor = null;
  const keys = $derived(view.map((r) => r.file));
  // what a filter hides does not count: nothing that is out of sight gets edited
  const chosen = $derived(picked.size ? keys.filter((k) => picked.has(k)) : []);
  const allPicked = $derived(view.length > 0 && chosen.length === view.length);
  function pick(n, mods) {
    picked = select(picked, keys, anchor, n, mods);
    if (!mods.shift) anchor = keys[n];
  }
  const pickAll = () => (picked = allPicked ? new Set() : new Set(keys));
  let bulk = $state(false);

  const sounding = (file) => player.file === file && player.playing;
  const playRow = (n) => view[n] && play(view, n);

  // ---------------- only the rows in sight exist in the page
  const rowH = $derived(compact ? 27 : 36);
  const HEAD = 34;
  let box = $state(), top = $state(0), height = $state(600);
  const first = $derived(Math.max(0, Math.floor(top / rowH) - 8));
  const slice = $derived(view.slice(first, first + Math.ceil(height / rowH) + 16));

  // ---------------- the active cell, moved with the keyboard or the mouse
  let at = $state.raw({ r: 0, c: 0 });
  const active = $derived({ r: Math.min(at.r, Math.max(0, view.length - 1)), c: Math.min(at.c, Math.max(0, shown.length - 1)) });
  function move(r, c) {
    at = { r: Math.max(0, Math.min(view.length - 1, r)), c: Math.max(0, Math.min(shown.length - 1, c)) };
    const y = at.r * rowH;
    if (y < box.scrollTop) box.scrollTop = y;
    else if (y + rowH > box.scrollTop + box.clientHeight - HEAD) box.scrollTop = y + rowH - box.clientHeight + HEAD;
    tick().then(() => document.getElementById(`tc-${at.r}-${at.c}`)?.scrollIntoView({ block: 'nearest', inline: 'nearest' }));
  }

  let editing = $state(null); // { r, c, file, tag, text }
  function edit(r = active.r, c = active.c, text = null) {
    const col = shown[c], row = view[r];
    if (!col?.edit || !row || app.cfg.readOnly || row.writable === false) return;
    at = { r, c };
    editing = { r, c, file: row.file, tag: col.edit, text: text ?? String(value(row, col)) };
  }
  function commit(dr = 0, dc = 0) {
    if (!editing) return;
    const { r, c, file, tag, text } = editing;
    editing = null;
    setCells([file], tag, text);
    if (dr || dc) { move(r + dr, c + dc); box.focus(); }
  }
  function editorKey(e) {
    e.stopPropagation();
    if (e.key === 'Enter') { e.preventDefault(); commit(1, 0); }
    else if (e.key === 'Tab') { e.preventDefault(); commit(0, e.shiftKey ? -1 : 1); }
    else if (e.key === 'Escape') { e.preventDefault(); editing = null; box.focus(); }
  }
  const focusAll = (node) => { node.focus(); node.select(); };

  function key(e) {
    if (editing || e.target !== box || !view.length) return;
    const page = Math.max(1, Math.floor((box.clientHeight - HEAD) / rowH) - 1);
    const to = {
      ArrowUp: [active.r - 1, active.c], ArrowDown: [active.r + 1, active.c], ArrowLeft: [active.r, active.c - 1], ArrowRight: [active.r, active.c + 1],
      PageUp: [active.r - page, active.c], PageDown: [active.r + page, active.c],
      Home: e.ctrlKey ? [0, active.c] : [active.r, 0], End: e.ctrlKey ? [view.length - 1, active.c] : [active.r, shown.length - 1],
    }[e.key];
    if (to) {
      e.preventDefault();
      if (e.shiftKey) anchor ??= keys[active.r];
      move(...to);
      if (e.shiftKey) pick(at.r, { shift: true }); else anchor = null;
    }
    else if (e.key === 'Enter' || e.key === 'F2') { e.preventDefault(); edit(); }
    else if (e.key.toLowerCase() === 'p' && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); playRow(active.r); }
    else if (e.key === ' ') { e.preventDefault(); pick(active.r, { ctrl: true }); }
    else if (e.key.toLowerCase() === 'a' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); picked = new Set(keys); }
    else if (e.key === 'Escape' && picked.size) { e.preventDefault(); picked = new Set(); }
  }

  // ---------------- writing, only from the review dialog
  let reviewing = $state(false);
  let writing = $state(null);
  async function write() {
    const bodies = saveBodies(edits, rows);
    writing = { done: 0, total: bodies.length };
    const ids = [], errors = [], left = new Map(edits);
    let written = 0;
    try {
      for (const body of bodies) {
        const r = await post('/api/save', body);
        written += r.written;
        errors.push(...r.errors);
        if (r.history_id) ids.push(r.history_id);
        const failed = new Set(r.errors.map((x) => x.split(':')[0]));
        for (const c of body.changes) if (!failed.has(c.file)) left.delete(c.file);
        writing = { done: writing.done + 1, total: bodies.length };
      }
    } catch (err) { fail(err); } finally {
      writing = null;
      reviewing = false;
      edits = left; // what could not be written stays pending
      if (ids.length) {
        toast(errors.length ? t('Saved {n}, {f} failed: {err}', { n: written, f: errors.length, err: tServer(errors[0]) })
          : tn(written, 'Saved {n} file.', 'Saved {n} files.'), { label: t('Undo'), run: () => undoGroup(ids).catch(fail) });
        app.stamp = Date.now();
        loadAlbums().catch(fail); loadDash(); load();
      }
    }
  }
</script>

<!-- icons: view_column error play_arrow pause -->
{#if rows}<Filters {rows} bind:filter />{/if}

<div class="tbar">
  <span class="small muted grow" role="status">{rows ? tn(view.length, '{n} song', '{n} songs') : ''}{pending ? ' · ' + t('reading {n} more albums…', { n: fmtNum(pending) }) : ''}</span>
  <span class="small muted hint">{t('Arrows to move, Enter to edit a cell')}</span>
  <Button variant="neutral" size="s" icon="view_column" onclick={() => (choosing = true)}>{t('Columns')}</Button>
</div>

{#if chosen.length}
  <div class="sel" role="region" aria-label={t('Selection')}>
    <b class="grow" role="status">{tn(chosen.length, '{n} song selected', '{n} songs selected')}</b>
    <Button variant="neutral" size="s" icon="edit_note" disabled={app.cfg.readOnly} onclick={() => (bulk = true)}>{t('Edit selected')}</Button>
    <Button variant="text" size="s" onclick={() => (picked = new Set())}>{t('Clear selection')}</Button>
  </div>
{/if}

{#if rows === null}
  <div class="skeleton" style="height:420px"></div>
{:else if !view.length}
  <Empty icon="search_off" title={t('Nothing matches.')} />
{:else}
  <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
  <div class={['tt', {compact}]} role="grid" tabindex="0" aria-label={t('Songs')} aria-rowcount={view.length + 1} aria-multiselectable="true"
    aria-activedescendant="tc-{active.r}-{active.c}" bind:this={box} bind:clientHeight={height} onscroll={() => (top = box.scrollTop)} onkeydown={key}>
    <div class="row-g head" role="row" style:grid-template-columns={template}>
      <span role="columnheader" class="pk"><input type="checkbox" checked={allPicked} indeterminate={chosen.length > 0 && !allPicked} onchange={pickAll} aria-label={t('Select all')} /></span>
      <span role="columnheader"><span class="sr">{t('Play')}</span></span>
      {#each shown as col (col.id)}
        <span role="columnheader" aria-sort={sort[0] === col.id ? (sort[1] > 0 ? 'ascending' : 'descending') : undefined} class={{right: col.right}}>
          <button type="button" onclick={() => sortBy(col.id)}>{col.label}{sort[0] === col.id ? (sort[1] > 0 ? ' ▲' : ' ▼') : ''}</button>
        </span>
      {/each}
    </div>
    <div class="space" style:height="{view.length * rowH}px">
      <div style:transform="translateY({first * rowH}px)">
        {#each slice as r, i (r.file)}
          {const n = $derived(first + i)}
          <div class={['row-g', 'line', {odd: n % 2, picked: picked.has(r.file)}]} role="row" aria-rowindex={n + 2} aria-selected={picked.has(r.file)}
            style:grid-template-columns={template} style:height="{rowH}px">
            <span role="gridcell" class="pk"><input type="checkbox" tabindex="-1" checked={picked.has(r.file)} aria-label={t('Select {name}', { name: r.title || r.file })}
              onclick={(e) => { pick(n, { ctrl: true, shift: e.shiftKey }); at = { r: n, c: active.c }; }} /></span>
            <span role="gridcell" class="pk"><button type="button" tabindex="-1" class={['pl', {on: player.file === r.file}]} aria-label={sounding(r.file) ? t('Pause') : t('Play')}
              onclick={() => playRow(n)}><Icon name={sounding(r.file) ? 'pause' : 'play_arrow'} size={18} /></button></span>
            {#each shown as col, c (col.id)}
              <!-- svelte-ignore a11y_click_events_have_key_events -->
              <span id="tc-{n}-{c}" role="gridcell" tabindex="-1" class={['cell', col.id, {right: col.right, on: active.r === n && active.c === c, changed: changed(r, col), ro: !col.edit}]}
                title={col.id === 'format' ? r.file : String(value(r, col))}
                onclick={(e) => { if (editing) return; at = { r: n, c }; box.focus(); if (e.ctrlKey || e.metaKey || e.shiftKey) pick(n, { ctrl: e.ctrlKey || e.metaKey, shift: e.shiftKey }); else anchor = r.file; }} ondblclick={() => edit(n, c)}>
                {#if editing && editing.r === n && editing.c === c}
                  <input class="in" bind:value={editing.text} {@attach focusAll} onkeydown={editorKey} onblur={() => commit()} aria-label={col.label} />
                {:else if col.id === 'status'}
                  {#if problemsOf(r).length}<span class="warnic" role="img" aria-label={String(value(r, col))}><Icon name="error" size={16} />{problemsOf(r).length}</span>
                  {:else}<span class="okic" role="img" aria-label={t('complete')}><Icon name="check" size={16} /></span>{/if}
                {:else if col.id === 'album'}
                  <span class="ellipsis grow">{value(r, col)}</span><a class="open" tabindex="-1" href={href('album', { path: r.folder })} title={t('Open the album')} aria-label={t('Open the album')}><Icon name="arrow_forward" size={14} /></a>
                {:else}
                  <span class="ellipsis">{value(r, col)}</span>
                {/if}
              </span>
            {/each}
          </div>
        {/each}
      </div>
    </div>
  </div>
{/if}

<ColumnsDialog bind:open={choosing} {all} {list} onchange={(l) => { list = l; saveLayout(l); }} onreset={() => { resetLayout(); list = layout(all); }} />
<EditSelectedDialog bind:open={bulk} count={chosen.length} fields={all.filter((c) => c.edit)} onadd={(tag, v) => setCells(chosen, tag, v)} />
<PreviewDialog bind:open={reviewing} {edits} {byFile} busy={writing} onconfirm={write} />
<SaveBar show={edits.size > 0 && !reviewing} saveLabel={t('Review before and after…')} onsave={() => (reviewing = true)} ondiscard={() => (edits = new Map())}
  text={`${tn(nValues, '{n} change', '{n} changes')} · ${tn(edits.size, '{n} file', '{n} files')} · ${t('nothing written yet')}`} />

<style>
  .tbar { display: flex; align-items: center; gap: 12px; margin-bottom: -8px; }
  .tt { overflow: auto; height: calc(100vh - var(--top-h) - var(--table-above, 280px) - var(--player-h, 0px)); min-height: 320px; background: var(--s-low); border-radius: var(--r-l);
    font-size: 14px; overscroll-behavior: contain; }
  .tt:focus-visible { outline: 2px solid var(--primary); outline-offset: 2px; }
  .tt.compact { font-size: 13px; }
  .row-g { display: grid; column-gap: 4px; padding: 0 8px; min-width: fit-content; }
  .head { position: sticky; top: 0; z-index: 2; height: 34px; align-items: center; background: var(--s-low); border-bottom: 1px solid var(--s-high); }
  .head button { border: 0; background: transparent; padding: 4px 6px; border-radius: 6px; color: var(--outline); font-size: 11px; font-weight: 700; letter-spacing: .06em;
    text-transform: uppercase; white-space: nowrap; max-width: 100%; overflow: hidden; text-overflow: ellipsis; }
  .head button:hover { color: var(--on); }
  .right { text-align: right; justify-content: flex-end; }
  .sel { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 6px 8px 6px 16px; border-radius: var(--r-m); background: var(--s-low); }
  .pk { display: flex; align-items: center; justify-content: center; }
  .pk input { width: 16px; height: 16px; margin: 0; accent-color: var(--primary); }
  .pl { border: 0; background: transparent; color: var(--outline); padding: 2px; border-radius: var(--r-full); display: inline-flex; }
  .pl:hover, .pl.on { color: var(--primary-text); }
  .line.picked { background: var(--primary-c); color: var(--on-primary-c); }
  .line.picked .cell.ro { color: var(--on-primary-c); }
  .space { position: relative; min-width: fit-content; }
  .line { align-items: stretch; }
  .line.odd { background: var(--s); }
  .line { user-select: none; }
  .cell { display: flex; align-items: center; gap: 4px; padding: 0 6px; min-width: 0; white-space: nowrap; border-radius: 6px; }
  .cell.ro { color: var(--on-var); font-variant-numeric: tabular-nums; }
  .cell.changed { box-shadow: inset 0 0 0 1px var(--primary); background: var(--select); }
  .tt:focus .cell.on, .tt:focus-within .cell.on { box-shadow: inset 0 0 0 2px var(--primary-text); }
  .in { width: 100%; height: calc(100% - 2px); border: 0; outline: 2px solid var(--primary-text); border-radius: 6px; padding: 0 5px; margin: 0 -5px; background: var(--bg); color: var(--on); font: inherit; }
  .open { color: var(--on-var); display: inline-flex; opacity: 0; }
  .line:hover .open, .cell.on .open { opacity: 1; }
  .warnic { display: inline-flex; align-items: center; gap: 4px; color: var(--warn); font-size: 12px; font-weight: 700; }
  .okic { color: var(--ok); display: inline-flex; }
  @media (max-width: 840px) { .hint { display: none; } .tt { height: calc(100dvh - 390px - var(--player-h, 0px)); } .open { opacity: 1; } }
</style>
