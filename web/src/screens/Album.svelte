<script>
  import { onDestroy, untrack } from 'svelte';
  import AlbumAbout from '../album/AlbumAbout.svelte';
  import AlbumLyrics from '../album/AlbumLyrics.svelte';
  import AlbumTags from '../album/AlbumTags.svelte';
  import Compare from '../album/Compare.svelte';
  import { AlbumEditor } from '../album/editor.svelte.js';
  import LyricsDialog from '../album/LyricsDialog.svelte';
  import { api, post } from '../lib/api.js';
  import HistoryList from '../lib/HistoryList.svelte';
  import { t, tn, tServer } from '../lib/i18n.js';
  import { shortcut } from '../lib/keys.js';
  import { gainJob, replayGain, writeNfo } from '../lib/jobs.svelte.js';
  import ImagePicker from '../lib/ImagePicker.svelte';
  import { addGuard, go, href, route } from '../lib/router.svelte.js';
  import { app, fail, loadAlbums, loadDash, toast, undo } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Chip from '../lib/ui/Chip.svelte';
  import Cover from '../lib/ui/Cover.svelte';
  import Empty from '../lib/ui/Empty.svelte';
  import Icon from '../lib/ui/Icon.svelte';
  import IconButton from '../lib/ui/IconButton.svelte';
  import SaveBar from '../lib/ui/SaveBar.svelte';
  import Tabs from '../lib/ui/Tabs.svelte';
  import { coverUrl, enc, fmtDur } from '../lib/util.js';

  let ed = $state(null);
  let err = $state('');
  let tab = $state('tags');
  let picker = $state(false);
  let lyricsOpen = $state(false);
  let lyricsIdx = $state(0);
  let saving = $state(false);
  let stamp = $state(0);
  let loadedPath = '';
  let request = 0; // only the latest load counts: a slow answer must not replace the album shown now

  const removeGuard = addGuard(() => !!ed?.dirty);
  onDestroy(removeGuard);

  async function load(path, keepTab = false) {
    err = '';
    loadedPath = path;
    const mine = ++request;
    try {
      const data = await api('/api/album?path=' + enc(path));
      if (mine !== request) return;
      ed = new AlbumEditor(data);
      if (!keepTab) tab = route.params.tab || 'tags';
      if (route.params.pick === 'cover') {
        picker = true;
        go('album', { path, tab: route.params.tab }, true); // once: saving or undoing must not open it again
      }
    } catch (e) { if (mine === request) { err = e.message; ed = null; } }
  }
  $effect(() => { const p = route.params.path; if (p && p !== loadedPath) { ed = null; load(p); } });
  // after an undo (toast, history tab or the z key) the files changed under the editor
  let seenUndo = app.undone;
  $effect(() => {
    if (app.undone === seenUndo) return;
    seenUndo = app.undone;
    untrack(() => { if (ed && !ed.dirty) load(ed.data.path, true); });
  });
  /** The albums around this one, in the order the Library last showed them: the arrows and j / k. */
  const list = $derived(app.order.includes(route.params.path) ? app.order : app.albums.map((a) => a.path));
  const at = $derived(list.indexOf(route.params.path));
  const step = (by) => { const next = at >= 0 && list[at + by]; if (next) go('album', { path: next }); return !!next; };
  function key(e) {
    const by = { j: 1, k: -1 }[shortcut(e)];
    if (by && step(by)) e.preventDefault();
  }

  const entry = $derived(app.albums.find((a) => a.path === ed?.data.path));
  const artistFolder = $derived(ed?.data.path.includes('/') ? ed.data.path.split('/')[0] : '');
  const title = $derived(ed ? ed.albumVal('album') || ed.data.folder : '');
  const total = $derived(ed ? ed.data.tracks.reduce((s, x) => s + (x.length || 0), 0) : 0);
  const coverSrc = $derived(ed ? (ed.cover ? (ed.cover.preview || (ed.cover.url.includes('coverartarchive.org') ? ed.cover.url.replace('front-1200', 'front-500') : '/api/preview?url=' + enc(ed.cover.url))) : coverUrl(ed.data.tracks[0].file, 600, (entry?.cv || 0) + '-' + stamp)) : '');
  const changes = $derived(ed ? ed.changes() : []);
  const nVals = $derived(changes.reduce((s, c) => s + Object.keys(c.tags).length, 0));
  const saveText = $derived(nVals ? `${tn(nVals, '{n} change', '{n} changes')} · ${tn(changes.length, '{n} file', '{n} files')}${ed?.cover ? ' + ' + t('new cover') : ''}` : t('New cover for every track'));
  const lyr = $derived(ed ? ed.data.tracks.filter((x) => x.lyrics === 'synced' || x.lyrics === 'instrumental').length : 0);

  async function save() {
    saving = true;
    const saved = ed; // writing a cover takes seconds: the user may be on another album by the time it ends
    try {
      const r = await post('/api/save', { album: saved.data.path, changes, cover_url: saved.cover?.url || null, cover_data: saved.cover?.data || null });
      const msg = r.errors.length ? t('Saved {n}, {f} failed: {err}', { n: r.written, f: r.errors.length, err: tServer(r.errors[0]) })
        : app.cfg.navidrome ? t('Saved {n} files. Navidrome is rescanning.', { n: r.written }) : t('Saved {n} files. Your music server picks the changes up on its next scan.', { n: r.written });
      toast(msg, { label: t('Undo'), run: () => undo(r.history_id).catch(fail) });
      app.stamp = stamp = Date.now();
      saved.reset();
      await Promise.all([ed === saved ? load(saved.data.path, true) : null, loadAlbums()]);
      loadDash();
    } catch (e) { fail(e); } finally { saving = false; }
  }
  async function reload() { const keep = { album: ed.album, tracks: ed.tracks, cover: ed.cover }; await load(ed.data.path, true); Object.assign(ed, keep); loadDash(); }
  function applied(n) { tab = 'tags'; toast(t('{n} values copied into the editor. Review them and press “Save to files”.', { n })); }
  // store (digital) covers first: the Cover Art Archive often has a photo or a scan of the sleeve
  async function covers() {
    const id = ed.albumVal('musicbrainz_albumid'), rg = ed.albumVal('musicbrainz_releasegroupid');
    const artist = ed.albumVal('albumartist') || ed.albumVal('artist') || ed.data.path.split('/')[0];
    const album = ed.albumVal('album') || ed.data.folder;
    const [digital, caa] = await Promise.all([
      api(`/api/covers/digital?artist=${enc(artist)}&album=${enc(album)}&tracks=${ed.data.tracks.length}`).catch(() => []),
      id || rg ? api(`/api/caa?release=${enc(id || '')}&group=${enc(rg || '')}`).catch(() => []) : [],
    ]);
    const stores = digital.map((c) => ({ ...c, measure: true, types: `${c.source} · ${tn(c.tracks, '{n} track', '{n} tracks')}` }));
    return { images: [...stores, ...caa.map((c) => ({ ...c, types: `Cover Art Archive · ${c.types}` }))],
      note: t('No suggestions found. Upload an image or paste a link.') };
  }
  const TABS = $derived([
    { id: 'tags', label: t('Tags'), icon: 'sell' },
    { id: 'mb', label: 'MusicBrainz', icon: 'travel_explore' },
    { id: 'lyrics', label: t('Lyrics'), icon: 'lyrics' },
    ...(app.cfg.skald ? [{ id: 'about', label: t('About'), icon: 'lightbulb' }] : []),
    { id: 'history', label: t('History'), icon: 'history' },
  ]);
</script>

<!-- icons: description -->

<svelte:window onkeydown={key} />

<div class="page album">
  {#if err}
    <Empty icon="error" title={t('Could not open this album')} text={err}><Button href={href('library')}>{t('Back to the library')}</Button></Empty>
  {:else if !ed}
    <div class="head"><div class="skeleton" style="width:104px;aspect-ratio:1;border-radius:16px"></div><div class="grow"><div class="skeleton" style="height:48px;width:60%"></div></div></div>
  {:else}
    <header class="head">
      <button type="button" class="covbtn" onclick={() => (picker = true)} disabled={app.cfg.readOnly} aria-label={t('Change cover')}>
        <Cover src={coverSrc} name={title} radius="var(--cov-r)" eager />
        <span class="covhint"><Icon name="photo_camera" /><span>{t('Change cover')}</span></span>
      </button>
      <div class="info">
        <div class="nav">
        <nav class="crumbs small" aria-label={t('Breadcrumb')}>
          <a href={href('library')}>{t('Library')}</a>
          {#if artistFolder}<Icon name="chevron_right" size={16} /><a href={href('artist', { name: artistFolder })}>{artistFolder}</a>{/if}
        </nav>
          {#if at >= 0 && list.length > 1}
            <div class="steps">
              <IconButton icon="chevron_left" label={t('Previous album')} disabled={at === 0} onclick={() => step(-1)} />
              <span class="small muted">{at + 1} / {list.length}</span>
              <IconButton icon="chevron_right" label={t('Next album')} disabled={at === list.length - 1} onclick={() => step(1)} />
            </div>
          {/if}
        </div>
        <div class="row titles">
        <h1>{title}</h1>
        <p class="meta">
          {#if artistFolder}<a href={href('artist', { name: artistFolder })} class="art">{ed.albumVal('albumartist') || artistFolder}</a>{:else}{ed.albumVal('albumartist') || ''}{/if}
          {#if ed.albumVal('date')} · {ed.albumVal('date').slice(0, 4)}{/if} · {tn(ed.data.tracks.length, '{n} track', '{n} tracks')} · {fmtDur(total)}
        </p>
        <div class="row chips">
          {#each ed.data.problems as p (p)}<Chip tone={p === 'no cover' ? 'warn' : 'bad'} icon="error">{tServer(p)}</Chip>{:else}<Chip tone="ok" icon="check">{t('tags look consistent')}</Chip>{/each}
          {#if !ed.albumVal('musicbrainz_albumid')}<Chip tone="warn" icon="travel_explore">{t('not matched on MusicBrainz')}</Chip>{/if}
          <Chip tone={lyr === ed.data.tracks.length ? 'ok' : 'neutral'} icon="lyrics">{t('lyrics {s}/{n}', { s: lyr, n: ed.data.tracks.length })}</Chip>
          {#if ed.cover}<Chip tone="primary" icon="image">{t('new cover, not saved yet')}</Chip>{/if}
        </div>
        </div>
        <div class="row acts">
          <Button icon="travel_explore" onclick={() => (tab = 'mb')}>{t('Compare with MusicBrainz')}</Button>
          <Button variant="neutral" icon="image" onclick={() => (picker = true)} disabled={app.cfg.readOnly}>{t('Change cover')}</Button>
          <Button variant="neutral" icon="drive_file_move" href={href('organize', { album: ed.data.path })}>{t('Rename files')}</Button>
          {#if app.cfg.replaygain}
            <Button variant="neutral" icon="graphic_eq" busy={gainJob.running} disabled={app.cfg.readOnly || ed.dirty} onclick={() => replayGain([ed.data.path])}>ReplayGain</Button>
          {/if}
          <Button variant="neutral" icon="description" disabled={app.cfg.readOnly || ed.dirty} onclick={() => writeNfo([ed.data.path])}>{t('Write NFO')}</Button>
        </div>
      </div>
    </header>

    <Tabs items={TABS} bind:value={tab} label={t('Album sections')} />

    {#if tab === 'tags'}
      <AlbumTags {ed} focus={route.params.focus} onlyrics={(i) => { lyricsIdx = i; lyricsOpen = true; }} />
    {:else if tab === 'mb'}
      <Compare {ed} onapplied={applied} />
    {:else if tab === 'about'}
      <AlbumAbout {ed} />
    {:else if tab === 'lyrics'}
      <AlbumLyrics {ed} {reload} onlyrics={(i) => { lyricsIdx = i; lyricsOpen = true; }} />
    {:else}
      <section class="card"><HistoryList album={ed.data.path} showAlbum={false} /></section>
    {/if}

    <SaveBar show={ed.dirty} text={saveText} onsave={save} ondiscard={() => ed.reset()} busy={saving} />
    <ImagePicker bind:open={picker} title={t('Change cover')} suggestTitle={(app.cfg.digitalCovers ? 'iTunes · Deezer · ' : '') + 'Cover Art Archive'} load={covers}
      note={t('The cover is written into every track and as cover.jpg in the folder, when you save.')}
      onpick={(c) => (ed.cover = c)} />
    <LyricsDialog bind:open={lyricsOpen} track={ed.data.tracks[lyricsIdx]} title={ed.trackVal(lyricsIdx, 'title') || ed.data.tracks[lyricsIdx]?.name}
      albumName={ed.albumVal('album') || ''} onsaved={reload} />
  {/if}
</div>

<style>
  .nav { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; align-self: stretch; }
  .steps { display: flex; align-items: center; gap: 4px; }
  .head { display: flex; gap: 32px; align-items: flex-end; padding-top: 8px; }
  .covbtn { position: relative; width: 240px; flex: none; border: 0; padding: 0; background: transparent; border-radius: 28px; }
  .covbtn :global(.cov) { width: 100%; box-shadow: var(--shadow); }
  .covhint { position: absolute; inset: auto 12px 12px 12px; height: 40px; border-radius: 20px; background: rgb(0 0 0 / .6); color: #fff; display: flex; align-items: center;
    justify-content: center; gap: 8px; font-size: 13px; font-weight: 600; opacity: 0; transition: opacity .2s; backdrop-filter: blur(6px); }
  .covbtn:hover .covhint, .covbtn:focus-visible .covhint { opacity: 1; }
  .covbtn:disabled .covhint { display: none; }
  .info { display: flex; flex-direction: column; gap: 10px; min-width: 0; flex: 1; }
  .crumbs { display: flex; align-items: center; gap: 4px; color: var(--on-var); }
  .crumbs a { color: var(--on-var); }
  h1 { overflow-wrap: anywhere; }
  .meta { color: var(--on-var); }
  .art { color: var(--on); font-weight: 600; }
  .acts { margin-top: 4px; }
  .titles { gap: 6px 14px; }
  .covbtn { --cov-r: 28px; }
  /* A desktop screen: a low header, so that the tracks show without scrolling. */
  @media (min-width: 841px) {
    .page.album { gap: 12px; }
    .head { gap: 16px; align-items: center; padding-top: 0; }
    .covbtn { width: 104px; --cov-r: 16px; border-radius: 16px; }
    .covhint { inset: 6px; height: auto; border-radius: 10px; }
    .covhint span { display: none; }
    .info { gap: 4px; }
    h1 { font-size: 28px; }
    .acts { margin-top: 2px; }
  }
  @media (max-width: 840px) {
    .titles { flex-direction: column; align-items: stretch; gap: 10px; }
    .head { flex-direction: column; align-items: stretch; gap: 20px; }
    .covbtn { width: min(280px, 70vw); align-self: center; }
    .covhint { opacity: 1; }
    .chips { gap: 6px; }
  }
</style>
