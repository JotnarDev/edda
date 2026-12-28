<script>
  import { onMount, untrack } from 'svelte';
  import { api } from '../lib/api.js';
  import { t, tn } from '../lib/i18n.js';
  import { MEDIA, mediaKinds } from '../lib/media.js';
  import { app } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Chip from '../lib/ui/Chip.svelte';
  import Empty from '../lib/ui/Empty.svelte';
  import Flag from '../lib/ui/Flag.svelte';
  import FilterChip from '../lib/ui/FilterChip.svelte';
  import { coverUrl, enc, fmtLen, LABELS } from '../lib/util.js';

  /** MusicBrainz: search the release, pick the edition, match tracks, copy the chosen values into the editor. */
  let { ed, onapplied } = $props();
  const L = LABELS();
  // the search starts from what the editor has now; typing here does not change the editor
  let artist = $state(untrack(() => ed.albumVal('albumartist') || ed.albumVal('artist') || ed.data.path.split('/')[0]));
  let albumName = $state(untrack(() => ed.albumVal('album') || ed.data.folder));
  let results = $state(null);
  let rel = $state(null);
  let mapping = $state([]);
  let store = $state(null); // the same edition's digital cover (iTunes or Deezer), if there is one
  let useStore = $state(true);
  let picked = $state({}); // "a:field" | "t:i:field" | "cover" -> true
  let busy = $state(false);
  let bySound = $state(false); // the list came from AcoustID
  let err = $state('');
  let media = $state(localStorage.getItem('mbMedia') || ''); // '' is every edition; remembered between albums
  const MEDIA_NAMES = $derived({ vinyl: t('Vinyl'), cd: 'CD', digital: t('Digital'), other: t('Other') });
  const counts = $derived(Object.fromEntries(MEDIA.map((m) => [m, (results || []).filter((r) => mediaKinds(r.format).includes(m)).length])));
  const kind = $derived(counts[media] ? media : ''); // none of that kind in this search: show them all
  const shown = $derived((results || []).filter((r) => !kind || mediaKinds(r.format).includes(kind)));
  function choose(m) {
    media = m;
    localStorage.setItem('mbMedia', m);
  }

  async function search(e) {
    e?.preventDefault();
    busy = true; err = ''; rel = null; bySound = false;
    try {
      results = await api(`/api/mb/search?artist=${enc(artist)}&album=${enc(albumName)}&tracks=${ed.data.tracks.length}&year=${enc((ed.albumVal('date') || '').slice(0, 4))}`);
    } catch (e2) { err = e2.message; results = []; } finally { busy = false; }
  }
  async function identify() {
    busy = true; err = ''; rel = null; results = null; bySound = true;
    try { results = await api('/api/acoustid?album=' + enc(ed.data.path)); } catch (e) { err = e.message; results = []; } finally { busy = false; }
  }
  async function load(id) {
    busy = true; err = '';
    try { rel = await api('/api/mb/release/' + id); } catch (e) { err = e.message; busy = false; return; }
    busy = false;
    storeCover(rel);
    const num = (s) => parseInt(String(s || '').split('/')[0], 10);
    const all = ed.data.tracks.every((_, i) => num(ed.trackVal(i, 'tracknumber')));
    mapping = ed.data.tracks.map((_, i) => {
      if (all) {
        const d = num(ed.trackVal(i, 'discnumber')) || 1, n = num(ed.trackVal(i, 'tracknumber'));
        const j = rel.tracks.findIndex((x) => x.disc === d && x.number === n);
        if (j >= 0) return j;
      }
      return i < rel.tracks.length ? i : -1;
    });
    selectDiffs(true);
  }
  async function storeCover(r) {
    store = null; useStore = true;
    const q = `artist=${enc(r.album.albumartist)}&album=${enc(r.album.album)}&tracks=${r.tracks.length}`;
    const found = await api('/api/covers/digital?' + q).catch(() => []);
    if (rel?.id === r.id) store = found.find((c) => c.same_tracks) || null;
  }
  const fileCover = $derived((app.albums.find((a) => a.path === ed.data.path)?.cv || 0) + '-' + app.stamp);
  const newCover = $derived(store && (useStore || !rel?.cover) ? store : rel?.cover);
  function rows() {
    const out = [];
    for (const [f, v] of Object.entries(rel.album)) out.push(['a:' + f, ed.albumVal(f), v]);
    ed.data.tracks.forEach((_, i) => {
      const m = rel.tracks[mapping[i]];
      if (m) for (const [f, v] of Object.entries(m.tags)) out.push([`t:${i}:${f}`, ed.trackVal(i, f), v]);
    });
    return out;
  }
  function selectDiffs(on) {
    const p = {};
    if (on) for (const [k, cur, mb] of rows()) if (mb && (cur ?? '') !== mb) p[k] = true;
    if (on) p.cover = false;
    picked = p;
  }
  function apply() {
    let n = 0;
    for (const [k, on] of Object.entries(picked)) {
      if (!on) continue;
      if (k === 'cover') { ed.cover = { url: newCover.full, preview: newCover === store ? newCover.full : undefined }; n++; continue; }
      const p = k.split(':');
      if (p[0] === 'a') ed.setAlbum(p[1], rel.album[p[1]]);
      else ed.setTrack(+p[1], p[2], rel.tracks[mapping[+p[1]]].tags[p[2]]);
      n++;
    }
    onapplied(n);
  }
  const count = $derived(Object.values(picked).filter(Boolean).length);
  onMount(() => { const id = ed.albumVal('musicbrainz_albumid'); if (id) load(id); else search(); });
</script>

{#if !rel}
  <section class="card">
    <form class="sform" onsubmit={search}>
      <label class="field"><span>{t('Artist')}</span><input bind:value={artist} /></label>
      <label class="field"><span>{t('Album')}</span><input bind:value={albumName} /></label>
      <Button type="submit" size="l" icon="search" {busy}>{t('Search')}</Button>
    </form>
    {#if app.cfg.acoustid}
      <div class="row sound"><Button variant="neutral" icon="graphic_eq" {busy} onclick={identify}>{t('Identify by sound')}</Button>
        <span class="small muted">{t('For files with poor tags. Sends a fingerprint of each song to AcoustID.')}</span></div>
    {/if}
    {#if err}<p class="err">{err}</p>{/if}
    {#if results === null}
      <div class="list">{#each [1, 2, 3] as i (i)}<div class="skeleton" style="height:64px"></div>{/each}</div>
    {:else if !results.length}
      <Empty icon="search_off" title={t('No releases found')} text={bySound ? t('AcoustID does not know these songs.') : t('Try a shorter album name.')} />
    {:else}
      <p class="muted small hint">{t('Pick the edition that matches your files (same number of tracks is a good sign).')}</p>
      <div class="media" role="group" aria-label={t('Format')}>
        <FilterChip selected={!kind} count={results.length} onclick={() => choose('')}>{t('All')}</FilterChip>
        {#each MEDIA as m (m)}
          <FilterChip selected={kind === m} count={counts[m]} disabled={!counts[m]} onclick={() => choose(m)}>{MEDIA_NAMES[m]}</FilterChip>
        {/each}
      </div>
      <div class="list">
        {#each shown as r (r.id)}
          <button type="button" class="li res" onclick={() => load(r.id)}>
            <span class={['score', 'round', {hi: r.score >= 90}]}>{r.score}</span>
            <span class="t"><span class="n">{r.title} <span class="muted">— {r.artist}</span></span>
              <span class="s">{r.date || t('no date')} · {#if r.country}<Flag code={r.country} />{:else}—{/if} · {tn(r.tracks, '{n} track', '{n} tracks')} · {r.format}{r.label ? ' · ' + r.label : ''}{r.status && r.status !== 'Official' ? ' · ' + r.status : ''}</span></span>
            {#if bySound}<Chip tone="primary">{t('{n} of {m} songs recognized', { n: r.recognized, m: ed.data.tracks.length })}</Chip>{/if}
            {#if r.same_count}<Chip tone="ok" icon="check">{t('same track count')}</Chip>{/if}
            {#if r.type}<Chip>{r.type}</Chip>{/if}
          </button>
        {/each}
      </div>
    {/if}
  </section>
{:else}
  <section class="card">
    <div class="card-head">
      <Button variant="text" icon="arrow_back" onclick={() => { rel = null; if (!results) search(); }}>{t('Other results')}</Button>
      <span class="grow"></span>
      <a href={rel.url} target="_blank" rel="noopener" class="small">{t('Open on musicbrainz.org ↗')}</a>
    </div>
    <div class="relhead">
      {#if newCover}
        <div class="covers">
          <figure><img src={coverUrl(ed.data.tracks[0].file, 300, fileCover)} alt="" onerror={(e) => (e.currentTarget.style.visibility = 'hidden')} /><figcaption>{t('Current')}</figcaption></figure>
          {#if store}
            <figure><button type="button" class={['pick', {on: newCover === store}]} aria-pressed={newCover === store} onclick={() => (useStore = true)}><img src={store.thumb} alt={store.source} /></button><figcaption>{store.source}</figcaption></figure>
          {/if}
          {#if rel.cover}
            <figure><button type="button" class={['pick', {on: newCover === rel.cover}]} aria-pressed={newCover === rel.cover} onclick={() => (useStore = false)}><img src={rel.cover.thumb} alt="Cover Art Archive" /></button><figcaption>Cover Art Archive</figcaption></figure>
          {/if}
        </div>
      {/if}
      <div class="grow">
        <h2>{rel.album.album}</h2>
        <p class="muted">{rel.album.albumartist} · {rel.album.date || '—'}</p>
        {#if newCover}<label class="check cv"><input type="checkbox" bind:checked={picked.cover} /> {t('Replace the cover in every file')}</label>
        {:else}<p class="muted small">{t('MusicBrainz has no front cover for this release.')}</p>{/if}
      </div>
    </div>
    <h3 class="sec">{t('Album')}</h3>
    <div class="cmp">
      <div class="ch"><span></span><span>{t('Field')}</span><span>{t('Your files')}</span><span>MusicBrainz</span></div>
      {#each Object.entries(rel.album) as [f, v] (f)}
        {const cur = $derived(ed.albumVal(f))}
        {const same = $derived((cur ?? '') === (v ?? ''))}
        <label class={['cr', {same}]}>
          <input type="checkbox" bind:checked={picked['a:' + f]} disabled={same || !v} />
          <span class="k">{L[f] || f}</span><span class="cur">{cur === null ? t('differs') : cur || '—'}</span><span class="mb">{v || '—'}</span>
        </label>
      {/each}
    </div>
    <h3 class="sec">{t('Tracks')}</h3>
    {#each ed.data.tracks as tr, i (tr.file)}
      {const m = $derived(rel.tracks[mapping[i]])}
      {const lenWarn = $derived(m && m.length && tr.length && Math.abs(m.length - tr.length) > 5)}
      <div class="trk">
        <div class="trk-h"><b class="ellipsis grow">{tr.name}</b>
          <span class={['small', 'muted', {warnc: lenWarn}]}>{fmtLen(tr.length)}{lenWarn ? ' ≠ ' + fmtLen(m.length) : ''}</span>
          <select class="input" value={mapping[i]} onchange={(e) => { mapping[i] = +e.currentTarget.value; }} aria-label={t('Matching MusicBrainz track')}>
            <option value={-1}>{t("— don't match —")}</option>
            {#each rel.tracks as x, j (j)}<option value={j}>{rel.tracks.some((y) => y.disc > 1) ? x.disc + '-' : ''}{x.number}. {x.tags.title} ({fmtLen(x.length)})</option>{/each}
          </select>
        </div>
        {#if m}
          <div class="cmp">
            {#each Object.entries(m.tags) as [f, v] (f)}
              {const cur = $derived(ed.trackVal(i, f))}
              {const same = $derived((cur ?? '') === (v ?? ''))}
              <label class={['cr', {same}]}>
                <input type="checkbox" bind:checked={picked[`t:${i}:${f}`]} disabled={same || !v} />
                <span class="k">{L[f] || f}</span><span class="cur">{cur || '—'}</span><span class="mb">{v || '—'}</span>
              </label>
            {/each}
          </div>
        {:else}<p class="muted small">{t('Not matched: nothing will change in this file.')}</p>{/if}
      </div>
    {/each}
  </section>
  <div class="applybar">
    <Button variant="text" onclick={() => selectDiffs(false)}>{t('Select none')}</Button>
    <Button variant="text" onclick={() => selectDiffs(true)}>{t('Select all differences')}</Button>
    <span class="grow"></span>
    <Button icon="arrow_downward" onclick={apply} disabled={!count || app.cfg.readOnly}>{tn(count, 'Copy {n} value to the editor', 'Copy {n} values to the editor')}</Button>
  </div>
{/if}

<style>
  .sform { display: grid; grid-template-columns: 1fr 1fr auto; gap: 12px; align-items: end; margin-bottom: 16px; }
  .hint { margin-bottom: 8px; }
  .media { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
  .sound { margin: -4px 0 16px; }
  .res { align-items: center; }
  .res .t .s { display: block; white-space: normal; } /* format and label must be readable to pick an edition */
  .score { width: 44px; height: 44px; border-radius: 14px; background: var(--s-high); display: flex; align-items: center; justify-content: center; font-weight: 700; flex: none; }
  .score.hi { background: var(--ok-c); color: var(--ok); }
  .relhead { display: flex; gap: 24px; align-items: center; flex-wrap: wrap; margin-bottom: 8px; }
  .covers { display: flex; gap: 12px; }
  figure { margin: 0; display: flex; flex-direction: column; gap: 6px; font-size: 12px; color: var(--on-var); }
  figure img { width: 120px; height: 120px; object-fit: cover; border-radius: 16px; background: var(--s-high); }
  .pick { padding: 0; border: 3px solid transparent; border-radius: 19px; background: transparent; line-height: 0; }
  .pick.on { border-color: var(--primary); }
  .cv { margin-top: 10px; }
  .sec { margin: 24px 0 8px; font-size: 16px; }
  .cmp { display: flex; flex-direction: column; border-radius: 16px; overflow: hidden; background: var(--s); }
  .ch, .cr { display: grid; grid-template-columns: 36px minmax(110px, .8fr) minmax(0, 1.2fr) minmax(0, 1.2fr); gap: 12px; align-items: center; padding: 10px 14px; }
  .ch { font-size: 12px; font-weight: 600; color: var(--outline); text-transform: uppercase; letter-spacing: .06em; }
  .cr { border-top: 1px solid var(--s-high); cursor: pointer; font-size: 14px; }
  .cr input { width: 18px; height: 18px; accent-color: var(--primary); }
  .cr.same { color: var(--outline); cursor: default; }
  .cr:not(.same) .mb { color: var(--primary-text); font-weight: 550; }
  .k { color: var(--on-var); font-size: 13px; }
  .cur, .mb { overflow-wrap: anywhere; }
  .trk { margin-bottom: 16px; }
  .trk-h { display: flex; align-items: center; gap: 12px; margin-bottom: 8px; flex-wrap: wrap; }
  .trk-h select { width: auto; max-width: 100%; height: 40px; flex: 0 1 320px; }
  .applybar { position: sticky; bottom: 16px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; padding: 10px; border-radius: var(--r-full);
    background: var(--s-highest); box-shadow: var(--shadow); z-index: 5; }
  :global(body:has(.savebar)) .applybar { bottom: 100px; }
  @media (max-width: 840px) {
    :global(body:has(.savebar)) .applybar { bottom: calc(172px + env(safe-area-inset-bottom)); }
    .sform { grid-template-columns: 1fr; }
    .res { flex-wrap: wrap; }
    .res .t { flex-basis: calc(100% - 58px); }
    .res .t .n { white-space: normal; }
    .ch { display: none; }
    .cr { grid-template-columns: 28px minmax(0, 1fr); }
    .cr .cur { grid-column: 2; text-decoration: line-through; color: var(--outline); }
    .cr .mb { grid-column: 2; }
    .cr.same .cur { text-decoration: none; }
    .applybar { bottom: calc(92px + env(safe-area-inset-bottom)); border-radius: 24px; }
  }
</style>
