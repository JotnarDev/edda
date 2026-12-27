<script>
  import { api, del, post } from '../lib/api.js';
  import { t, tn } from '../lib/i18n.js';
  import GenreCard from '../lib/GenreCard.svelte';
  import ImagePicker from '../lib/ImagePicker.svelte';
  import { href } from '../lib/router.svelte.js';
  import { app, fail, loadAlbums, loadDash, toast, undo } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Chip from '../lib/ui/Chip.svelte';
  import Dialog from '../lib/ui/Dialog.svelte';
  import Empty from '../lib/ui/Empty.svelte';
  import Icon from '../lib/ui/Icon.svelte';
  import { coverUrl, enc } from '../lib/util.js';

  let data = $state(null);
  let sel = $state(null); // genre key
  let q = $state('');
  let picker = $state(false);
  let renameOpen = $state(false), mergeOpen = $state(false), panelOpen = $state(false);
  let newName = $state('');
  let mergeWith = $state({});
  let busy = $state('');
  let covers = $state(null); // albums with a cover, for the selected genre
  let allCovers = $state(false);
  let dismissed = $state(new Set(JSON.parse(localStorage.getItem('genreNotDupes') || '[]')));

  async function load() {
    try { data = await api('/api/genres'); } catch (e) { fail(e); data = { genres: [], duplicates: [], withImage: 0 }; }
    if (!sel && data.genres.length && !matchMedia('(max-width: 1000px)').matches) sel = data.genres[0].key;
  }
  $effect(() => { app.when; load(); });

  const norm = (s) => String(s || '').normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
  const shown = $derived((data?.genres || []).filter((g) => !q.trim() || g.spellings.some((s) => norm(s).includes(norm(q.trim())))));
  const g = $derived(data?.genres.find((x) => x.key === sel));
  const dupe = $derived((data?.duplicates || []).find((d) => !dismissed.has(d.key)));
  const dupeMain = $derived(dupe && data.genres.find((x) => x.key === dupe.key));
  $effect(() => {
    const k = sel; covers = null; allCovers = false;
    if (k) api('/api/genres/albums?key=' + enc(k)).then((r) => { if (sel === k) covers = r.albums; }).catch(() => (covers = []));
  });

  function choose(key) { sel = key; if (matchMedia('(max-width: 1000px)').matches) panelOpen = true; }
  async function setImage(body, msg) {
    busy = body.colour !== undefined ? 'colour' : 'image';
    try { await post('/api/genres/image', { key: g.key, name: g.name, ...body }); await load(); if (msg) toast(msg); } catch (e) { fail(e); } finally { busy = ''; }
  }
  async function setCover(album) {
    busy = 'cover';
    try { await post('/api/genres/cover', { key: g.key, album }); await load(); } catch (e) { fail(e); } finally { busy = ''; }
  }
  async function toCards() {
    busy = 'cards';
    try {
      const r = await post('/api/genres/cards');
      await load();
      toast(tn(r.removed, '{n} genre now shows its card.', '{n} genres now show their card.'));
    } catch (e) { fail(e); } finally { busy = ''; }
  }
  async function removeImage() {
    try { await del('/api/genres/image?key=' + enc(g.key)); await load(); } catch (e) { fail(e); }
  }
  async function rename(names, to) {
    busy = 'rename';
    try {
      const r = await post('/api/genres/rename', { names, to });
      const ids = r.history_ids;
      toast(t('Genre changed in {n} files ({a} albums).', { n: r.written, a: r.albums }), ids.length ? {
        label: t('Undo'), run: async () => { for (const id of ids) await undo(id); await load(); } } : null);
      renameOpen = mergeOpen = false;
      app.stamp = Date.now();
      await Promise.all([loadAlbums(), load()]);
      loadDash();
      sel = data.genres.find((x) => x.spellings.includes(to))?.key || sel;
    } catch (e) { fail(e); } finally { busy = ''; }
  }
  function notDupe() {
    const s = new Set(dismissed); s.add(dupe.key); dismissed = s;
    localStorage.setItem('genreNotDupes', JSON.stringify([...s]));
  }
  const filesIn = (x) => x.tracks;
</script>

{#snippet panel(x)}
  <div class="pcard"><GenreCard genre={x} large /></div>
  <div><h2>{x.name}</h2><p class="small muted">{tn(x.albums, '{n} album', '{n} albums')} · {tn(x.artists, '{n} artist', '{n} artists')} · {tn(x.tracks, '{n} song', '{n} songs')}</p></div>

  <div class="label">{t('Colour')}</div>
  <div class="sw" role="group" aria-label={t('Colour')}>
    <button type="button" class={['auto', { on: !x.colourChosen }]} onclick={() => setImage({ colour: '' })} disabled={app.cfg.readOnly} title={t('Automatic: always the same colour for this genre')}>{t('Auto')}</button>
    {#each data.palette as c (c)}<button type="button" class={{ on: x.colourChosen && x.colour === c }} style:background={c} aria-label={c} onclick={() => setImage({ colour: c })} disabled={app.cfg.readOnly}></button>{/each}
  </div>

  {#if !x.image}
    <div class="label">{t('Cover on the card')}</div>
    {#if covers === null}<div class="skeleton" style="height:64px"></div>
    {:else if !covers.length}<p class="small muted">{t('None of its albums has a cover yet.')}</p>
    {:else}
      <button type="button" class={['daily', { on: !x.coverChosen }]} onclick={() => setCover('')} disabled={app.cfg.readOnly}>
        <Icon name="autorenew" size={20} /><span class="grow">{t('A different album each day')}</span>{#if !x.coverChosen}<Icon name="check" size={20} />{/if}
      </button>
      <div class="covs">
        {#each allCovers ? covers : covers.slice(0, 11) as a (a.path)}
          <button type="button" class={{ on: x.coverChosen && x.cover?.path === a.path }} title="{a.album} · {a.artist}" onclick={() => setCover(a.path)} disabled={app.cfg.readOnly}>
            <img src={coverUrl(a.first, 120, a.cv)} alt={a.album} loading="lazy" />
          </button>
        {/each}
        {#if !allCovers && covers.length > 11}<button type="button" class="more" onclick={() => (allCovers = true)}>+{covers.length - 11}</button>{/if}
      </div>
    {/if}
  {/if}

  <div class="label">{t('Own image')}</div>
  {#if x.image}
    <p class="small muted">{t('This image replaces the card in Edda and Skald.')}</p>
    <div class="ibtns">
      <Button variant="tonal" icon="upload" onclick={() => (picker = true)} disabled={app.cfg.readOnly}>{t('Change')}</Button>
      <Button variant="danger" icon="delete" onclick={removeImage} disabled={app.cfg.readOnly}>{t('Back to the card')}</Button>
    </div>
  {:else}
    <Button variant="neutral" icon="upload" onclick={() => (picker = true)} disabled={app.cfg.readOnly}>{t('Use an image instead')}</Button>
  {/if}
  {#if x.spellings.length > 1}
    <div class="label">{t('Spelled in your tags as')}</div>
    <div class="row">{#each x.spellings as s (s)}<Chip>{s}</Chip>{/each}</div>
  {/if}
  {#if app.cfg.skald}
    <div class="skn"><span class="sk"><Icon name="play_arrow" fill size={18} /></span><span class="small">{t('Skald draws this same card for {name} when you browse by genre.', { name: x.name })}</span></div>
  {/if}
  <div class="pacts">
    <Button variant="neutral" icon="edit" onclick={() => { newName = x.name; renameOpen = true; }} disabled={app.cfg.readOnly}>{t('Rename')}</Button>
    <Button variant="neutral" icon="merge" onclick={() => { mergeWith = {}; mergeOpen = true; }} disabled={app.cfg.readOnly}>{t('Merge…')}</Button>
    <Button variant="text" icon="library_music" href={href('library', { q: x.name })}>{t('Albums')}</Button>
  </div>
{/snippet}

<div class="page">
  <header class="page-head">
    <div class="grow"><h1>{t('Genres')}</h1>
      {#if data}<p>{[tn(data.genres.length, '{n} genre in your tags', '{n} genres in your tags'), data.duplicates.length && tn(data.duplicates.length, '{n} looks duplicated', '{n} look duplicated')].filter(Boolean).join(' · ')}</p>{/if}</div>
    <label class="filter"><Icon name="filter_list" size={20} /><input bind:value={q} type="search" placeholder={t('Filter genres…')} aria-label={t('Filter genres…')} /></label>
  </header>

  {#if data?.mosaics}
    <div class="mos card">
      <span class="mi"><Icon name="style" /></span>
      <div class="grow"><b>{tn(data.mosaics, '{n} genre still uses a cover mosaic', '{n} genres still use a cover mosaic')}</b>
        <div class="small">{t('Genres now get a card with their colour and a tilted cover, also in Skald. Images you uploaded yourself stay.')}</div></div>
      <Button onclick={toCards} busy={busy === 'cards'} disabled={app.cfg.readOnly}>{tn(data.mosaics, 'Use the card for {n} genre', 'Use cards for {n} genres')}</Button>
    </div>
  {/if}

  {#if dupe && dupeMain}
    <div class="dupe card">
      <span class="di"><Icon name="merge" /></span>
      <div class="grow"><b>{t('{list} look like the same genre', { list: dupe.spellings.join(', ') })}</b>
        <div class="small">{t('Merging rewrites the genre tag in {n} files to one name. It can be undone from History.', { n: filesIn(dupeMain) })}</div></div>
      <Button onclick={() => rename(dupe.spellings, dupeMain.name)} busy={busy === 'rename'} disabled={app.cfg.readOnly} class="merge-btn">{t('Merge into “{name}”', { name: dupeMain.name })}</Button>
      <Button variant="text" onclick={notDupe}>{t('Not the same')}</Button>
    </div>
  {/if}

  {#if !data}
    <div class="grid">{#each Array(9) as _, i (i)}<div class="skeleton" style="aspect-ratio:16/12"></div>{/each}</div>
  {:else if !data.genres.length}
    <Empty icon="category" title={t('No genres in your tags yet')} text={t('Add a genre to your albums (or compare them with MusicBrainz) and they show up here.')} />
  {:else}
    <section class="split">
      <div class="grid">
        {#each shown as x (x.key)}
          <button type="button" class={['gc', {on: sel === x.key}]} onclick={() => choose(x.key)} aria-pressed={sel === x.key}>
            <GenreCard genre={x} />
            <div class="gm"><span>{tn(x.albums, '{n} album', '{n} albums')}</span>{#if x.image}<span>{t('Own image')}</span>{/if}</div>
          </button>
        {/each}
      </div>
      {#if g}<aside class="card panel">{@render panel(g)}</aside>{/if}
    </section>
  {/if}
</div>

{#if g}
  <Dialog bind:open={panelOpen} title={g.name}>{@render panel(g)}</Dialog>
  <ImagePicker bind:open={picker} title={t('Image for {name}', { name: g.name })}
    note={t('Saved in Edda’s data folder, not in your music. Skald and the genre pages use it.')}
    onpick={(c) => setImage(c.data ? { data: c.data } : { url: c.url }, t('Image saved.'))} />
  <Dialog bind:open={renameOpen} title={t('Rename genre')}>
    <label class="field"><span>{t('New name')}</span><input bind:value={newName} /></label>
    <p class="small muted" style="margin-top:12px">{t('Rewrites the genre tag in {n} files ({a} albums). It can be undone from History.', { n: g.tracks, a: g.albums })}</p>
    {#snippet actions()}
      <Button variant="text" onclick={() => (renameOpen = false)}>{t('Cancel')}</Button>
      <Button onclick={() => rename(g.spellings, newName.trim())} busy={busy === 'rename'} disabled={!newName.trim() || newName.trim() === g.name}>{t('Rename')}</Button>
    {/snippet}
  </Dialog>
  <Dialog bind:open={mergeOpen} title={t('Merge into “{name}”', { name: g.name })}>
    <p class="small muted">{t('Pick the genres that are really “{name}”. Their files get this genre instead.', { name: g.name })}</p>
    <div class="mlist">
      {#each data.genres.filter((x) => x.key !== g.key) as x (x.key)}
        <label class="check mrow"><input type="checkbox" bind:checked={mergeWith[x.key]} /> <span class="grow">{x.name}</span><span class="small muted">{tn(x.albums, '{n} album', '{n} albums')}</span></label>
      {/each}
    </div>
    {#snippet actions()}
      <Button variant="text" onclick={() => (mergeOpen = false)}>{t('Cancel')}</Button>
      <Button icon="merge" busy={busy === 'rename'} disabled={!Object.values(mergeWith).some(Boolean)}
        onclick={() => rename([...g.spellings, ...data.genres.filter((x) => mergeWith[x.key]).flatMap((x) => x.spellings)], g.name)}>{t('Merge')}</Button>
    {/snippet}
  </Dialog>
{/if}

<style>
  .filter { display: flex; align-items: center; gap: 8px; height: 48px; padding: 0 16px; border-radius: var(--r-full); background: var(--s-low); color: var(--on-var); flex: 0 1 280px; min-width: 160px; }
  .filter input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; color: var(--on); }
  .dupe { display: flex; flex-wrap: wrap; align-items: center; gap: 16px; background: var(--warn-c); color: var(--on-warn-c); padding: 20px 24px; }
  .dupe .small { opacity: .85; }
  .di { color: var(--warn); }
  .mos { display: flex; flex-wrap: wrap; align-items: center; gap: 16px; background: var(--primary-c); color: var(--on-primary-c); padding: 20px 24px; }
  .mos .small { opacity: .85; }
  .dupe :global(.merge-btn) { background: var(--warn); color: var(--on-warn); }
  .dupe :global(.btn.text) { color: var(--on-warn-c); }
  .split { display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 24px; align-items: start; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 16px; }
  .gc { border: 0; padding: 0; border-radius: 24px; background: var(--s-low); color: var(--on); overflow: hidden; text-align: left; transition: transform .2s var(--ease), box-shadow .2s; }
  .gc:hover { transform: translateY(-2px); }
  .gc.on { box-shadow: 0 0 0 3px var(--primary); }
  .gm { display: flex; justify-content: space-between; gap: 8px; padding: 12px 14px; font-size: 13px; color: var(--on-var); }
  .panel { position: sticky; top: calc(var(--top-h) + 8px); display: flex; flex-direction: column; gap: 14px; }
  .pcard { border-radius: 20px; overflow: hidden; }
  .sw .auto { width: auto; padding: 0 12px; background: var(--s-high); color: var(--on); font-size: 13px; font-weight: 600; }
  .daily { display: flex; align-items: center; gap: 10px; width: 100%; height: 44px; padding: 0 14px; border: 0; border-radius: 14px; background: var(--s); color: var(--on); font-size: 14px; text-align: left; }
  .daily.on { background: var(--primary-c); color: var(--on-primary-c); }
  .covs { display: grid; grid-template-columns: repeat(6, 1fr); gap: 6px; }
  .covs button { padding: 0; border: 0; aspect-ratio: 1; border-radius: 10px; overflow: hidden; background: var(--s-high); color: var(--on-var); font-weight: 600; }
  .covs img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .covs button.on { box-shadow: 0 0 0 3px var(--bg), 0 0 0 5px var(--primary); }
  .ibtns { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .sw { display: flex; flex-wrap: wrap; gap: 8px; }
  .sw button { width: 32px; height: 32px; border-radius: 10px; border: 0; transition: transform .15s var(--ease-spring), border-radius .2s; }
  .sw button:hover { transform: scale(1.1); }
  .sw button.on { border-radius: 50%; box-shadow: 0 0 0 3px var(--bg), 0 0 0 5px var(--on); }
  .skn { display: flex; gap: 12px; align-items: center; padding: 12px; border-radius: 18px; background: var(--s); color: var(--on-var); }
  .sk { width: 32px; height: 32px; border-radius: 10px; background: var(--skald-c); color: var(--on-skald-c); display: flex; align-items: center; justify-content: center; flex: none; }
  .pacts { display: flex; flex-wrap: wrap; gap: 8px; }
  .mlist { display: flex; flex-direction: column; gap: 2px; margin-top: 12px; max-height: 50vh; overflow: auto; }
  .mrow { padding: 10px 8px; border-radius: 12px; width: 100%; }
  .mrow:hover { background: color-mix(in srgb, var(--on) 5%, transparent); }
  @media (max-width: 1000px) { .split { grid-template-columns: minmax(0, 1fr); } .panel { display: none; } }
  @media (max-width: 840px) { .filter { flex: 1 1 100%; order: 3; } .grid { grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px; } }
</style>
