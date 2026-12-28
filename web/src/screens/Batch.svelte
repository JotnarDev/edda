<script>
  import { gainJob, replayGain, writeNfo } from '../lib/jobs.svelte.js';
  import { post } from '../lib/api.js';
  import { fmtNum, t, tn, tServer } from '../lib/i18n.js';
  import { href, route } from '../lib/router.svelte.js';
  import { app, fail, refresh, toast } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Cover from '../lib/ui/Cover.svelte';
  import Empty from '../lib/ui/Empty.svelte';
  import FilterChip from '../lib/ui/FilterChip.svelte';
  import Icon from '../lib/ui/Icon.svelte';
  import IconButton from '../lib/ui/IconButton.svelte';
  import Switch from '../lib/ui/Switch.svelte';
  import { coverUrl, LABELS } from '../lib/util.js';

  // fields worth changing on many albums at once
  const SETTABLE = ['genre', 'albumartist', 'artist', 'album', 'date', 'originaldate', 'compilation', 'organization', 'media',
    'releasecountry', 'albumartistsort', 'artistsort', 'title', 'discnumber', 'composer', 'conductor', 'performer', 'comment', 'bpm', 'rating'];
  const L = $derived(LABELS());

  // ?filter=problems&fix=1 comes from the review queue
  let filter = $state(route.params.filter || 'problems');
  let q = $state('');
  let picked = $state(new Set());
  let unify = $state(!!route.params.fix);
  let number = $state(!!route.params.fix);
  let sets = $state([]); // [{ field, value }]
  let reps = $state([]); // [{ field, find, to, whole, regex }]
  let copies = $state([]); // [{ source, target, only_empty }]
  let cases = $state([]); // [{ field, mode }]
  let feat = $state('');
  let naming = $state(false);
  let template = $state('{albumartist}/{album}/[{disc}-]{track} - {title}');
  let onlyEmpty = $state(true);
  let plans = $state(null);
  let busy = $state('');
  let open = $state(new Set());

  const pool = $derived(app.albums.filter((a) => filter === 'all' || (filter === 'problems' ? a.problems.some((p) => p !== 'no cover') : !a.genre)));
  const shown = $derived(q ? pool.filter((a) => `${a.album} ${a.albumartist} ${a.path} ${a.genre}`.toLowerCase().includes(q.toLowerCase())) : pool);
  let limit = $state(400); // rows drawn: the rest are one click away, and "All" picks them too
  const chosen = $derived(app.albums.filter((a) => picked.has(a.path)));
  const ops = $derived({
    from_name: naming && template.trim() ? { template, only_empty: onlyEmpty } : null,
    unify, number,
    set: Object.fromEntries(sets.filter((s) => s.field).map((s) => [s.field, s.value])),
    replace: reps.filter((r) => r.field && r.find).map((r) => ({ field: r.field, find: r.find, to: r.to, whole: r.whole, regex: r.regex })),
    copy: copies.filter((c) => c.source !== c.target).map((c) => ({ source: c.source, target: c.target, only_empty: c.only_empty })),
    case: cases.map((c) => ({ field: c.field, mode: c.mode })),
    feat,
  });
  const anyOp = $derived(!!ops.from_name || unify || number || !!feat || Object.keys(ops.set).length > 0 || ops.replace.length + ops.copy.length + ops.case.length > 0);
  // albums with something to say: left out, or changed only in part
  const notes = $derived((plans || []).filter((p) => p.warning || p.error));
  const changing = $derived((plans || []).filter((p) => p.files.length));
  const nFiles = $derived(changing.reduce((s, p) => s + p.files.length, 0));
  const byPath = $derived(new Map(app.albums.map((a) => [a.path, a])));

  // a new choice makes the old preview stale
  $effect(() => { JSON.stringify(ops); picked; plans = null; });

  const toggle = (set, k) => { const s = new Set(set); s.has(k) ? s.delete(k) : s.add(k); return s; };
  const allShown = $derived(shown.length > 0 && shown.every((a) => picked.has(a.path)));
  function pickShown() {
    const s = new Set(picked);
    for (const a of shown) allShown ? s.delete(a.path) : s.add(a.path);
    picked = s;
  }

  async function run(kind) {
    const albums = [...picked];
    busy = kind;
    try {
      if (kind === 'preview') {
        const out = [];
        for (let i = 0; i < albums.length; i += 40) out.push(...(await post('/api/batch/preview', { albums: albums.slice(i, i + 40), ops })).plans);
        plans = out;
        open = new Set(out.filter((p) => p.files.length).slice(0, 3).map((p) => p.album));
      } else {
        const todo = changing.map((p) => p.album);
        if (!window.confirm(tn(todo.length, 'Write these changes to {n} album? Each one can be undone from History.', 'Write these changes to {n} albums? Each one can be undone from History.'))) return;
        let done = 0; const errors = [];
        for (let i = 0; i < todo.length; i += 25) {
          const r = await post('/api/batch/apply', { albums: todo.slice(i, i + 25), ops });
          done += r.done.length; errors.push(...r.errors);
        }
        toast(tn(done, '{n} album updated.', '{n} albums updated.') + (errors.length ? ' ' + tn(errors.length, '{n} file failed.', '{n} files failed.') : ''),
          { label: t('History'), run: () => (location.hash = href('history', { kind: 'tags' })) });
        if (errors.length) console.warn('Batch edit:', errors);
        await refresh();
        picked = new Set([...picked].filter((p) => app.albums.some((a) => a.path === p)));
        plans = null;
      }
    } catch (err) { fail(err); } finally { busy = ''; }
  }
</script>

<!-- icons: keyboard_arrow_up keyboard_arrow_down close add check_circle -->
<div class="page">
  <header class="page-head">
    <div class="grow"><h1>{t('Batch edit')}</h1><p>{t('The same change on many albums. You see every field that changes before anything is written, and each album can be undone.')}</p></div>
  </header>

  <div class="cols">
    <section class="card pick-card">
      <div class="card-head"><h2>{t('Albums')}</h2><span class="small muted">{tn(picked.size, '{n} chosen', '{n} chosen')}</span></div>
      <div class="row">
        <FilterChip selected={filter === 'problems'} onclick={() => (filter = 'problems')} count={app.albums.filter((a) => a.problems.some((p) => p !== 'no cover')).length}>{t('Tag problems')}</FilterChip>
        <FilterChip selected={filter === 'nogenre'} onclick={() => (filter = 'nogenre')} count={app.albums.filter((a) => !a.genre).length}>{t('No genre')}</FilterChip>
        <FilterChip selected={filter === 'all'} onclick={() => (filter = 'all')}>{t('All')}</FilterChip>
      </div>
      <div class="row search">
        <label class="filter grow"><Icon name="filter_list" size={20} /><input bind:value={q} type="search" placeholder={t('Filter by album, artist or genre…')} aria-label={t('Filter by album, artist or genre…')} /></label>
        <label class="check small"><input type="checkbox" checked={allShown} onchange={pickShown} disabled={!shown.length} />{t('All')} ({shown.length})</label>
      </div>
      <div class="albums">
        {#each shown.slice(0, limit) as a (a.path)}
          <label class="li al">
            <input class="pick" type="checkbox" checked={picked.has(a.path)} onchange={() => (picked = toggle(picked, a.path))} />
            <Cover src={coverUrl(a.first, 96, a.cv)} name={a.album} size={40} radius="10px" />
            <span class="t"><span class="n">{a.album}</span><span class="s">{[a.albumartist || a.artist, a.date, a.genre].filter(Boolean).join(' · ')}</span>
              {#if a.problems.some((p) => p !== 'no cover')}<span class="s err">{a.problems.filter((p) => p !== 'no cover').map(tServer).join(', ')}</span>{/if}</span>
          </label>
        {:else}
          <p class="small muted empty">{t('No albums here.')}</p>
        {/each}
        {#if shown.length > limit}
          <div class="row rest">
            <span class="small muted grow">{t('Showing {a} of {b} albums', { a: fmtNum(limit), b: fmtNum(shown.length) })}</span>
            <Button variant="text" size="s" onclick={() => (limit = Infinity)}>{t('Show all')}</Button>
          </div>
        {/if}
      </div>
    </section>

    <section class="card">
      <div class="card-head"><h2>{t('Changes')}</h2></div>
      <div class="setting col">
        <div class="head">
          <div class="d"><b>{t('Tag from file names')}</b><span class="small muted">{t('Reads the folders and file names with a template. Parts in [brackets] may be missing.')}</span></div>
          <Switch bind:checked={naming} label={t('Tag from file names')} />
        </div>
        {#if naming}
          <input class="input" bind:value={template} aria-label={t('Template')} spellcheck="false" />
          <span class="small muted">{'{albumartist} {artist} {album} {title} {track} {disc} {year} {originalyear} {genre} {composer} {discsubtitle} {releasetype} {catalognumber}'}</span>
          <label class="check small"><input type="checkbox" bind:checked={onlyEmpty} />{t('Only where it is empty')}</label>
        {/if}
      </div>
      <div class="setting"><div class="d"><b>{t('Make album tags the same on every track')}</b><span class="small muted">{t('Album, album artist, year… take the value most tracks have.')}</span></div><Switch bind:checked={unify} label={t('Make album tags the same on every track')} /></div>
      <div class="setting"><div class="d"><b>{t('Number tracks without a number')}</b><span class="small muted">{t('In disc and file order, after the numbers already there.')}</span></div><Switch bind:checked={number} label={t('Number tracks without a number')} /></div>

      <div class="setting col">
        <div class="d"><b>{t('Set a field')}</b><span class="small muted">{t('The same value on every track. Empty removes the field.')}</span></div>
        {#each sets as s, i (i)}
          <div class="op">
            <select class="input" bind:value={s.field} aria-label={t('Field')}>{#each SETTABLE as f (f)}<option value={f}>{L[f]}</option>{/each}</select>
            <input class="input grow" bind:value={s.value} placeholder={s.field === 'genre' ? 'Rock; Metal' : ''} aria-label={t('Value')} />
            <IconButton icon="close" label={t('Remove')} onclick={() => sets.splice(i, 1)} />
          </div>
        {/each}
        <Button variant="text" size="s" icon="add" onclick={() => sets.push({ field: 'genre', value: '' })}>{t('Add a field')}</Button>
      </div>

      <div class="setting col">
        <div class="d"><b>{t('Replace text')}</b><span class="small muted">{t('Inside a field, ignoring case. “Whole value” only touches values that match completely, e.g. one spelling of a genre.')}</span></div>
        {#each reps as r, i (i)}
          <div class="op wrap">
            <select class="input" bind:value={r.field} aria-label={t('Field')}>{#each SETTABLE as f (f)}<option value={f}>{L[f]}</option>{/each}</select>
            <input class="input grow" bind:value={r.find} placeholder={t('Find')} aria-label={t('Find')} />
            <Icon name="arrow_forward" size={18} />
            <input class="input grow" bind:value={r.to} placeholder={t('Replace with')} aria-label={t('Replace with')} />
            <label class="check small"><input type="checkbox" bind:checked={r.whole} />{t('Whole value')}</label>
            <label class="check small"><input type="checkbox" bind:checked={r.regex} />{t('Regular expression')}</label>
            <IconButton icon="close" label={t('Remove')} onclick={() => reps.splice(i, 1)} />
          </div>
        {/each}
        <Button variant="text" size="s" icon="add" onclick={() => reps.push({ field: 'genre', find: '', to: '', whole: true, regex: false })}>{t('Add a replacement')}</Button>
      </div>

      <div class="setting col">
        <div class="d"><b>{t('Copy a field')}</b><span class="small muted">{t('Into another field, on every track. An empty one erases nothing.')}</span></div>
        {#each copies as c, i (i)}
          <div class="op wrap">
            <select class="input" bind:value={c.source} aria-label={t('From')}>{#each SETTABLE as f (f)}<option value={f}>{L[f]}</option>{/each}</select>
            <Icon name="arrow_forward" size={18} />
            <select class="input" bind:value={c.target} aria-label={t('To')}>{#each SETTABLE as f (f)}<option value={f}>{L[f]}</option>{/each}</select>
            <label class="check small grow"><input type="checkbox" bind:checked={c.only_empty} />{t('Only where it is empty')}</label>
            <IconButton icon="close" label={t('Remove')} onclick={() => copies.splice(i, 1)} />
          </div>
        {/each}
        <Button variant="text" size="s" icon="add" onclick={() => copies.push({ source: 'artist', target: 'composer', only_empty: true })}>{t('Add a copy')}</Button>
      </div>

      <div class="setting col">
        <div class="d"><b>{t('Letter case')}</b><span class="small muted">{t('Words like USA or McCartney keep their capitals, unless the whole value is in capitals.')}</span></div>
        {#each cases as c, i (i)}
          <div class="op">
            <select class="input" bind:value={c.field} aria-label={t('Field')}>{#each SETTABLE as f (f)}<option value={f}>{L[f]}</option>{/each}</select>
            <select class="input grow" bind:value={c.mode} aria-label={t('Letter case')}>
              <option value="title">{t('Title Case')}</option><option value="sentence">{t('Sentence case')}</option>
              <option value="upper">{t('UPPER CASE')}</option><option value="lower">{t('lower case')}</option>
            </select>
            <IconButton icon="close" label={t('Remove')} onclick={() => cases.splice(i, 1)} />
          </div>
        {/each}
        <Button variant="text" size="s" icon="add" onclick={() => cases.push({ field: 'title', mode: 'title' })}>{t('Change letter case')}</Button>
      </div>

      <div class="setting">
        <div class="d"><b>{t('Write “feat.” one way')}</b><span class="small muted">{t('Only track artists and titles. Albums without one album artist on every track are left alone.')}</span></div>
        <select class="input" bind:value={feat} aria-label={t('Write “feat.” one way')}>
          <option value="">{t('Leave as is')}</option><option value="artist">{t('In the artist')}</option><option value="title">{t('In the title')}</option>
        </select>
      </div>
    </section>
  </div>

  <div class="row bar-row">
    <Button variant="neutral" icon="description" disabled={!picked.size || app.cfg.readOnly} onclick={() => writeNfo([...picked])}>{t('Write NFO')}</Button>
    {#if app.cfg.replaygain}
      <Button variant="neutral" icon="graphic_eq" busy={gainJob.running} disabled={!picked.size || app.cfg.readOnly} onclick={() => replayGain([...picked])}>
        {gainJob.running ? `ReplayGain ${gainJob.done}/${gainJob.total}` : t('Calculate ReplayGain')}</Button>
    {/if}
    <span class="small muted grow">{#if plans}{tn(nFiles, '{n} file will change', '{n} files will change')} · {tn(changing.length, 'in {n} album', 'in {n} albums')}{:else if !picked.size}{t('Choose albums first.')}{:else if !anyOp}{t('Choose at least one change.')}{/if}</span>
    <Button variant={plans ? 'neutral' : 'filled'} icon="difference" busy={busy === 'preview'} disabled={!picked.size || !anyOp || !!busy} onclick={() => run('preview')}>{t('Preview')}</Button>
    {#if plans}<Button icon="save" busy={busy === 'apply'} disabled={!changing.length || app.cfg.readOnly || !!busy} onclick={() => run('apply')}>{tn(changing.length, 'Apply to {n} album', 'Apply to {n} albums')}</Button>{/if}
  </div>

  {#if notes.length}
    <section class="card tight notes">
      {#each notes as p (p.album)}
        <p class="small"><b>{byPath.get(p.album)?.album || p.album}</b> <span class="muted">{(p.error || p.warning).split(' · ').map(tServer).join(' · ')}</span></p>
      {/each}
    </section>
  {/if}

  {#if plans}
    {#if !changing.length}
      <Empty icon="check_circle" title={t('Nothing would change')} text={t('These albums already have those values.')} />
    {:else}
      <section class="card tight">
        {#each changing as p (p.album)}
          {const a = $derived(byPath.get(p.album))}
          <div class="pl">
            <button type="button" class="li" aria-expanded={open.has(p.album)} onclick={() => (open = toggle(open, p.album))}>
              <Cover src={a ? coverUrl(a.first, 96, a.cv) : ''} name={a?.album || p.album} size={40} radius="10px" />
              <span class="t"><span class="n">{a?.album || p.album}</span>
                <span class="s">{[tn(p.tracks, '{f} of {n} track', '{f} of {n} tracks', { f: p.files.length }), p.album_fields.map((f) => L[f] || f).join(', ')].filter(Boolean).join(' · ')}</span></span>
              <Icon name={open.has(p.album) ? 'keyboard_arrow_up' : 'keyboard_arrow_down'} />
            </button>
            {#if open.has(p.album)}
              <div class="diff">
                {#each p.files as f (f.file)}
                  <div class="fname small ellipsis">{f.name}</div>
                  {#each Object.entries(f.changes) as [k, [was, now]] (k)}
                    <div class="dl"><span class="k small muted">{L[k] || k}</span><span class="was ellipsis">{was || '—'}</span><Icon name="arrow_forward" size={14} /><span class="now ellipsis">{now || t('(removed)')}</span></div>
                  {/each}
                {/each}
              </div>
            {/if}
          </div>
        {/each}
      </section>
    {/if}
  {/if}
</div>

<style>
  .cols { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr); gap: 16px; align-items: start; }
  @media (max-width: 1000px) { .cols { grid-template-columns: 1fr; } }
  .search { margin-top: 12px; }
  .filter { display: flex; align-items: center; gap: 8px; height: 44px; padding: 0 16px; border-radius: var(--r-full); background: var(--s-high); color: var(--on-var); min-width: 0; }
  .filter input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; color: var(--on); }
  .albums > :global(label) { content-visibility: auto; contain-intrinsic-size: auto 52px; flex: none; }
  .rest { padding: 8px; flex: none; }
  .albums { margin-top: 8px; max-height: 520px; overflow: auto; display: flex; flex-direction: column; gap: 2px; }
  .al { cursor: pointer; padding: 8px; }
  .al:hover { background: color-mix(in srgb, var(--on) 5%, transparent); }
  .al .t, .pl .t { display: flex; flex-direction: column; }
  .al .s, .pl .s { display: block; }
  .pick { width: 18px; height: 18px; accent-color: var(--primary); flex: none; margin: 0; }
  .empty { padding: 16px 8px; }
  .setting .d .small { display: block; margin-top: 2px; }
  .setting.col { flex-direction: column; align-items: stretch; }
  .setting.col .d { flex: none; }
  .setting.col > :global(.btn) { align-self: flex-start; }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
  .setting.col .head .d { flex: 1 1 0; min-width: 0; }
  .op { display: flex; align-items: center; gap: 8px; }
  .op.wrap { flex-wrap: wrap; }
  .op select { flex: 0 0 170px; width: 170px; }
  .op .grow { flex: 1 1 140px; }
  .bar-row { position: sticky; bottom: 0; padding: 12px 0; background: var(--bg); z-index: 2; }
  .pl .li { cursor: pointer; }
  .notes p { margin: 0; padding: 6px 12px; }
  .diff { max-width: 980px; padding: 0 12px 12px 66px; display: flex; flex-direction: column; gap: 4px; }
  .fname { margin-top: 8px; color: var(--on); font-weight: 550; }
  .dl { display: grid; grid-template-columns: 130px minmax(0, 1fr) auto minmax(0, 1fr); gap: 10px; align-items: center; font-size: 13px; }
  .was { color: var(--on-var); text-decoration: line-through; text-decoration-color: color-mix(in srgb, var(--on-var) 50%, transparent); }
  .now { color: var(--on); }
  @media (max-width: 640px) { .diff { padding-left: 12px; } .dl { grid-template-columns: 90px minmax(0, 1fr) auto minmax(0, 1fr); } .op select { flex-basis: 100%; width: 100%; } }
</style>
