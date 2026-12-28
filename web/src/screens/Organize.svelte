<script>
  import { onMount, tick } from 'svelte';
  import { api, post } from '../lib/api.js';
  import { fmtNum, t, tn, tServer } from '../lib/i18n.js';
  import { href, route } from '../lib/router.svelte.js';
  import { app, fail, refresh, toast } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Cover from '../lib/ui/Cover.svelte';
  import Empty from '../lib/ui/Empty.svelte';
  import FilterChip from '../lib/ui/FilterChip.svelte';
  import Icon from '../lib/ui/Icon.svelte';
  import { coverUrl } from '../lib/util.js';

  const CHUNK = 40;
  let info = $state(null);
  let tpl = $state('');
  let tplErr = $state('');
  let sample = $state(null); // one album's plan, for the live example
  let plans = $state(null); // null = not checked yet
  let checking = $state(null); // { done, total } while checking
  let applying = $state(null);
  let picked = $state(new Set());
  let open = $state(new Set());
  let filter = $state('change');
  let savingTpl = $state(false);

  // one album from the album screen ("Rename files…"), or the whole library
  const only = $derived(route.params.album || '');
  const scope = $derived(only ? [only] : app.albums.map((a) => a.path));
  const byPath = $derived(new Map(app.albums.map((a) => [a.path, a])));
  const changing = $derived((plans || []).filter((p) => p.changed && !p.conflict));
  const conflicts = $derived((plans || []).filter((p) => p.conflict));
  const list = $derived(filter === 'change' ? changing : conflicts);
  const ex = $derived(changing[0] || sample);
  const dirty = $derived(info && tpl.trim() !== info.template);

  onMount(async () => {
    try {
      info = await api('/api/organize');
      tpl = info.template;
      if (only) check();
    } catch (err) { fail(err); }
  });

  // live example with the first album in scope, a moment after typing stops
  let timer;
  $effect(() => {
    const v = tpl, a = scope[0];
    clearTimeout(timer);
    if (!v || !a) return;
    timer = setTimeout(async () => {
      try {
        const r = await post('/api/organize/preview', { albums: [a], template: v });
        sample = r.plans[0]; tplErr = '';
      } catch (err) { tplErr = err.message; sample = null; }
    }, 350);
  });

  let box = $state();
  /** A chip goes where the cursor is, replacing the selection; the cursor ends up after it. */
  async function insert(text) {
    const from = box.selectionStart ?? tpl.length, to = box.selectionEnd ?? from;
    // added at the very end, a field right after another one gets a space between them
    const gap = text.startsWith('{') && from === tpl.length && tpl.endsWith('}') ? ' ' : '';
    tpl = tpl.slice(0, from) + gap + text + tpl.slice(to);
    await tick();
    box.focus();
    box.setSelectionRange(from + gap.length + text.length, from + gap.length + text.length);
  }

  async function check() {
    plans = null; picked = new Set(); open = new Set();
    const all = scope, out = [];
    checking = { done: 0, total: all.length };
    try {
      for (let i = 0; i < all.length; i += CHUNK) {
        const r = await post('/api/organize/preview', { albums: all.slice(i, i + CHUNK), template: tpl });
        out.push(...r.plans);
        checking.done = Math.min(i + CHUNK, all.length);
      }
      plans = out;
      picked = new Set(out.filter((p) => p.changed && !p.conflict).map((p) => p.album));
      filter = picked.size || !out.some((p) => p.conflict) ? 'change' : 'conflict';
    } catch (err) { fail(err); } finally { checking = null; }
  }

  async function apply() {
    const albums = changing.filter((p) => picked.has(p.album)).map((p) => p.album);
    if (!albums.length || !window.confirm(tn(albums.length, 'Rename and move {n} album? You can undo it from History.', 'Rename and move {n} albums? You can undo it from History.'))) return;
    applying = { done: 0, total: albums.length };
    let moved = 0; const problems = [];
    try {
      for (let i = 0; i < albums.length; i += 25) {
        const r = await post('/api/organize/apply', { albums: albums.slice(i, i + 25), template: tpl });
        moved += r.done.length;
        problems.push(...r.errors, ...r.skipped.map((s) => `${s.album}: ${tServer(s.conflict)}`));
        applying.done = Math.min(i + 25, albums.length);
      }
      toast(tn(moved, '{n} album organized.', '{n} albums organized.') + (problems.length ? ' ' + tn(problems.length, '{n} could not be moved.', '{n} could not be moved.') : ''),
        { label: t('History'), run: () => (location.hash = href('history', { kind: 'rename' })) });
      if (problems.length) console.warn('Organize:', problems);
      await refresh();
      if (only && moved) location.hash = href('organize'); // the album has a new path now
      else await check();
    } catch (err) { fail(err); } finally { applying = null; }
  }

  async function saveTpl() {
    savingTpl = true;
    try {
      await post('/api/settings', { values: { rename_template: tpl.trim() === info.default ? '' : tpl.trim() } });
      info = await api('/api/organize');
      toast(t('Template saved.'));
    } catch (err) { fail(err); } finally { savingTpl = false; }
  }

  const toggle = (set, k) => { const s = new Set(set); s.has(k) ? s.delete(k) : s.add(k); return s; };
  const allPicked = $derived(changing.length > 0 && changing.every((p) => picked.has(p.album)));
  const nPicked = $derived(changing.filter((p) => picked.has(p.album)).length);
</script>

<!-- icons: keyboard_arrow_up keyboard_arrow_down check_circle thumb_up -->
<div class="page">
  <header class="page-head">
    <div class="grow"><h1>{t('Organize')}</h1><p>{t('Rename folders and files from their tags. Nothing moves until you apply, and every move can be undone.')}</p></div>
  </header>

  <section class="card">
    <div class="card-head"><h2>{t('Template')}</h2>
      {#if info && tpl !== info.default}<Button variant="text" size="s" icon="restart_alt" onclick={() => (tpl = info.default)}>{t('Default')}</Button>{/if}
      {#if info && !info.locked}<Button variant="tonal" size="s" icon="save" busy={savingTpl} disabled={!dirty || !!tplErr || app.cfg.readOnly} onclick={saveTpl}>{t('Save as default')}</Button>{/if}
    </div>
    <label class="field"><span class="sr">{t('Template')}</span>
      <input class={['mono', { bad: tplErr }]} bind:value={tpl} bind:this={box} spellcheck="false" autocomplete="off" disabled={!info} aria-invalid={!!tplErr} />
    </label>
    {#if info}
      <div class="fields">
        {#each info.fields as f (f)}<button type="button" class="fchip" onclick={() => insert(`{${f}}`)}>{'{' + f + '}'}</button>{/each}
        <button type="button" class="fchip" onclick={() => insert('/')}>/</button>
      </div>
      <p class="tiny muted help">{t('Up to the last “/” is the album folder, the rest is the file name. A part in [brackets] disappears when a field inside it is empty, e.g. [{disc}-] only shows on albums with several discs.')}</p>
      {#if info.locked}<p class="tiny muted"><Icon name="lock" size={14} /> {t('Set by {env}.', { env: 'EDDA_RENAME_TEMPLATE' })}</p>{/if}
    {/if}
    {#if tplErr}
      <p class="small err"><Icon name="error" size={16} /> {tplErr}</p>
    {:else if ex}
      <div class="example">
        <span class="label">{t('Example')}</span>
        <code class="ellipsis">{ex.to}/{ex.files[0]?.to || byPath.get(ex.album)?.first?.split('/').pop() || ''}</code>
        {#if ex.album !== ex.to || ex.files.length}<code class="ellipsis was">{t('now')}: {ex.album}/{ex.files[0]?.from || byPath.get(ex.album)?.first?.split('/').pop() || ''}</code>{/if}
      </div>
    {/if}
  </section>

  <div class="row">
    {#if only}
      <span class="small muted grow ellipsis">{t('Only this album:')} <a href={href('album', { path: only })}>{only}</a> · <a href={href('organize')}>{t('Whole library')}</a></span>
    {:else}
      <span class="small muted grow">{tn(scope.length, '{n} album in the library', '{n} albums in the library')}</span>
    {/if}
    <Button variant={plans ? 'neutral' : 'filled'} icon="manage_search" busy={!!checking} disabled={!scope.length || !!tplErr || !!applying} onclick={check}>
      {checking ? `${t('Checking…')} ${checking.done}/${checking.total}` : plans ? t('Check again') : only ? t('Check this album') : t('Check the library')}
    </Button>
  </div>

  {#if checking}<progress max={checking.total} value={checking.done}></progress>{/if}

  {#if plans}
    <div class="row">
      <FilterChip selected={filter === 'change'} count={changing.length} onclick={() => (filter = 'change')}>{t('Will change')}</FilterChip>
      <FilterChip selected={filter === 'conflict'} count={conflicts.length} onclick={() => (filter = 'conflict')}>{t('Conflicts')}</FilterChip>
      <span class="small muted">{tn(plans.length - changing.length - conflicts.length, '{n} already tidy', '{n} already tidy')}</span>
      <span class="grow"></span>
      {#if filter === 'change' && changing.length}
        <label class="check small"><input type="checkbox" checked={allPicked} onchange={() => (picked = allPicked ? new Set() : new Set(changing.map((p) => p.album)))} />{t('All')}</label>
        <Button icon="drive_file_move" busy={!!applying} disabled={!nPicked || app.cfg.readOnly || !!checking} onclick={apply}>
          {applying ? `${applying.done}/${applying.total}` : tn(nPicked, 'Apply to {n} album', 'Apply to {n} albums')}
        </Button>
      {/if}
    </div>

    {#if !list.length}
      <Empty icon={filter === 'change' ? 'check_circle' : 'thumb_up'} title={filter === 'change' ? t('Everything already follows this template') : t('No conflicts')} />
    {:else}
      <div class="card tight">
        {#each list.slice(0, 300) as p (p.album)}
          {const a = $derived(byPath.get(p.album))}
          {const moves = $derived(p.to !== p.album)}
          <div class="pl">
            <div class="li">
              {#if filter === 'change'}<input class="pick" type="checkbox" checked={picked.has(p.album)} onchange={() => (picked = toggle(picked, p.album))} aria-label={p.album} />{/if}
              <Cover src={a ? coverUrl(a.first, 96, a.cv) : ''} name={a?.album || p.album} size={44} radius="12px" />
              <span class="t">
                <span class="n ellipsis">{moves ? p.to : p.album}</span>
                <span class="s">
                  {#if p.conflict}<span class="err">{tServer(p.conflict)}</span>
                  {:else}{[moves ? `${t('from')} ${p.album}` : t('same folder'), p.files.length ? tn(p.files.length, '{n} file renamed', '{n} files renamed') : '', p.extras?.length ? tn(p.extras.length, '{n} other file moved', '{n} other files moved') : ''].filter(Boolean).join(' · ')}{/if}
                </span>
              </span>
              {#if p.files.length || p.extras?.length}
                <button type="button" class="more" aria-expanded={open.has(p.album)} aria-label={t('Show files')} onclick={() => (open = toggle(open, p.album))}>
                  <Icon name={open.has(p.album) ? 'keyboard_arrow_up' : 'keyboard_arrow_down'} />
                </button>
              {/if}
            </div>
            {#if open.has(p.album)}
              <ul class="files">
                {#each p.files as f (f.from)}
                  <li><span class="was ellipsis">{f.from}</span><Icon name="arrow_forward" size={14} /><span class="new ellipsis">{f.to}</span>
                    <span class="tiny muted" title={f.sidecars.map((x) => x[1]).join('\n')}>{f.sidecars.length ? '+' + f.sidecars.length : ''}</span></li>
                {/each}
                {#each p.extras || [] as [from, to] (from)}
                  <li><span class="was ellipsis">{from}</span><Icon name="arrow_forward" size={14} /><span class="new ellipsis">{to}</span><span></span></li>
                {/each}
              </ul>
            {/if}
          </div>
        {/each}
        {#if list.length > 300}<p class="small muted more-n">{t('…and {n} more', { n: fmtNum(list.length - 300) })}</p>{/if}
      </div>
    {/if}
  {:else if !checking}
    <Empty icon="folder_managed" title={t('See what would change first')} text={t('Check the library to list the albums whose folders or file names do not follow the template.')} />
  {/if}
</div>

<style>
  .mono { font-family: ui-monospace, 'SF Mono', Menlo, Consolas, monospace; font-size: 14px; }
  .mono.bad { border-color: var(--bad) !important; }
  .fields { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
  .fchip { border: 0; border-radius: var(--r-full); padding: 6px 12px; background: var(--s-high); color: var(--on-var); font: 13px ui-monospace, Menlo, monospace; cursor: pointer; }
  .fchip:hover { background: var(--s-highest); color: var(--on); }
  .help { margin-top: 10px; max-width: 760px; }
  .example { display: flex; flex-direction: column; gap: 4px; margin-top: 16px; padding: 14px 16px; border-radius: var(--r-l); background: var(--s-high); min-width: 0; }
  .example code { font-size: 13px; color: var(--on); }
  .example code.was, .was { color: var(--on-var); }
  .example code.was { text-decoration: line-through; text-decoration-color: color-mix(in srgb, var(--on-var) 50%, transparent); }
  progress { width: 100%; }
  .pl .t { display: flex; flex-direction: column; }
  .pl .t .s { display: block; }
  .pick { width: 18px; height: 18px; accent-color: var(--primary); flex: none; margin: 0; }
  .more { border: 0; background: transparent; color: var(--on-var); width: 40px; height: 40px; border-radius: var(--r-full); display: grid; place-items: center; cursor: pointer; flex: none; }
  .more:hover { background: color-mix(in srgb, var(--on) 8%, transparent); }
  .files { list-style: none; margin: 0 0 8px; padding: 0 12px 0 92px; display: flex; flex-direction: column; gap: 4px; font-size: 13px; }
  .files li { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1.4fr) 28px; align-items: center; gap: 10px; color: var(--on-var); }
  .files .new { color: var(--on); }
  .more-n { padding: 8px 12px 0; }
  @media (max-width: 840px) { .files { padding-left: 12px; } }
</style>
