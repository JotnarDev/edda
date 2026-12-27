<script>
  import { onDestroy } from 'svelte';
  import Discography from '../artist/Discography.svelte';
  import LogoDialog from '../artist/LogoDialog.svelte';
  import { api, post } from '../lib/api.js';
  import HistoryList from '../lib/HistoryList.svelte';
  import { t, tn } from '../lib/i18n.js';
  import ImagePicker from '../lib/ImagePicker.svelte';
  import { go, addGuard, href, route } from '../lib/router.svelte.js';
  import { app, fail, loadAlbums, loadDash, toast } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Chip from '../lib/ui/Chip.svelte';
  import Cover from '../lib/ui/Cover.svelte';
  import Empty from '../lib/ui/Empty.svelte';
  import Icon from '../lib/ui/Icon.svelte';
  import SaveBar from '../lib/ui/SaveBar.svelte';
  import Tabs from '../lib/ui/Tabs.svelte';
  import { artistImg, coverUrl, enc, imageFromClipboard, readImage, tone } from '../lib/util.js';

  const KEYS = ['summary', 'started', 'ended', 'active', 'country', 'type', 'genre'];
  let a = $state(null); // /api/artist
  let info = $state(null); // saved /api/artist/info
  let draft = $state(null); // the form
  let photo = $state(null); // new photo, not saved
  let logo = $state(null); // { data, preview } | { candidate, white, preview, size } | { remove: true }
  let err = $state('');
  let tab = $state('overview');
  let picker = $state(false);
  let logoDlg = $state(false);
  let saving = $state(false);
  let mbBusy = $state(false), aiBusy = $state(false);
  let note = $state('');
  let stamp = $state(Date.now());
  let loaded = '';

  const infoDirty = $derived(!!info && !!draft && KEYS.some((k) => (draft[k] ?? '') !== (info[k] ?? '')));
  const dirty = $derived(!!(photo || logo || infoDirty));
  const removeGuard = addGuard(() => dirty);
  onDestroy(removeGuard);

  async function load(name) {
    err = '';
    try {
      [a, info] = await Promise.all([api('/api/artist?name=' + enc(name)), api('/api/artist/info?name=' + enc(name))]);
      draft = { ...info }; photo = null; logo = null; note = ''; loaded = name;
      if (route.params.pick === 'photo') picker = true;
      if (route.params.pick === 'logo') logoDlg = true;
      if (route.params.pick) go('artist', { name, tab: route.params.tab, focus: route.params.focus }, true); // once
      if (route.params.focus === 'summary') setTimeout(() => document.getElementById('in-summary')?.focus(), 100);
      if (route.params.tab === 'disco') setTimeout(() => document.getElementById('disco')?.scrollIntoView({ behavior: 'smooth' }), 300);
    } catch (e) { err = e.message; a = null; }
  }
  $effect(() => { const n = route.params.name; if (n && n !== loaded) { a = null; tab = 'overview'; load(n); } });

  const photoSrc = $derived(photo ? (photo.preview || '/api/preview?url=' + enc(photo.url)) : a?.image ? artistImg(a.name, 0, stamp + app.stamp) : '');
  const logoSrc = $derived(logo?.remove ? '' : logo ? logo.preview : info?.logo ? `/api/artist/logo?name=${enc(a.name)}&v=${info.logoVersion}` : '');
  const [bg] = $derived(tone(a?.name || ''));
  const genres = $derived([...new Set((a?.albums || []).flatMap((al) => String(al.genre || '').split(/[;,]/).map((g) => g.trim()).filter(Boolean)))]);
  const years = $derived(info ? [info.started, info.active ? t('today') : info.ended].filter(Boolean).join(' – ') : '');
  const facts = $derived(info ? [info.type, info.country, years, info.genre].filter(Boolean) : []);
  const saveText = $derived([photo && t('New artist photo'), logo && (logo.remove ? t('Logo removed') : t('New logo')), infoDirty && t('Artist info changed')].filter(Boolean).join(' · '));

  const logoNotes = $derived.by(() => {
    const size = logo?.size || (!logo && info?.logoSize);
    if (logo?.remove) return [t('The logo will be removed.'), []];
    if (!logo && !info?.logo) return [t('No logo: players show the name instead.'), []];
    if (!logo && info?.logoSvg) return [t('Current logo: SVG, scales to any size'), []];
    if (!size) return [logo ? t('New logo') : '', []];
    const [w, h] = size, r = w / h, n = [];
    if (w < 600) n.push(t('small: it can look blurry on big screens (aim for 1000 px wide or more)'));
    if (r < 2.5) n.push(t('almost square: in a wide logo box it ends up small'));
    if (r > 8) n.push(t('very wide: it ends up thin'));
    return [`${logo ? t('New logo') : t('Current logo')}: ${w} × ${h} px · ${r.toFixed(1)}:1`, n];
  });

  async function fillMB() {
    mbBusy = true; note = t('Asking MusicBrainz… (it can take up to 20 s when it is busy)');
    try {
      const r = await api(`/api/mb/artist?name=${enc(a.name)}&mbid=${enc(a.mbid || '')}`);
      for (const k of ['started', 'ended', 'country', 'type', 'genre']) if (r[k]) draft[k] = r[k];
      draft.active = r.active;
      if (r.active) draft.ended = '';
      note = t('Filled from MusicBrainz ({name}). Check it and save.', { name: r.name });
    } catch (e) { note = 'MusicBrainz: ' + e.message; } finally { mbBusy = false; }
  }
  async function aiSummary() {
    if (draft.summary && !window.confirm(t('Replace the current summary with one written by AI?'))) return;
    aiBusy = true;
    try {
      const r = await post('/api/artist/ai-summary', { name: a.name, mbid: a.mbid || '' });
      draft.summary = r.summary;
      note = (r.grounded ? t('Written by {model} from Wikipedia and MusicBrainz.', { model: r.model }) : t('Written by {model} (no Wikipedia page found: check the facts).', { model: r.model }))
        + ' ' + t('Read it before saving: AI can get details wrong.');
    } catch (e) { note = t('AI: {msg}', { msg: e.message }); } finally { aiBusy = false; }
  }
  async function save() {
    saving = true;
    try {
      if (photo) await post('/api/artist/image', { name: a.name, url: photo.url || null, data: photo.data || null });
      if (logo) info = await post('/api/artist/logo', { name: a.name, data: logo.data || null, remove: !!logo.remove, candidate: logo.candidate || null, white: !!logo.white });
      if (infoDirty) info = await post('/api/artist/info', { name: a.name, ...draft });
      const hadPhoto = !!photo;
      a = await api('/api/artist?name=' + enc(a.name));
      draft = { ...info }; photo = null; logo = null;
      app.stamp = stamp = Date.now();
      toast(hadPhoto ? t('Saved. Your music server shows the photo after its next scan.') : t('Saved.'));
      loadDash(); loadAlbums();
    } catch (e) { fail(e); } finally { saving = false; }
  }
  function discard() { photo = null; logo = null; draft = { ...info }; }
  async function logoFile(f) {
    try { logo = await readImage(f, 10e6); } catch (e) { toast(e.message); }
  }
  function paste(e) {
    if (!a || picker || logoDlg || tab !== 'overview') return;
    if (['INPUT', 'TEXTAREA'].includes(document.activeElement?.tagName)) return;
    const f = imageFromClipboard(e);
    if (f) { e.preventDefault(); logoFile(f); }
  }
  const suggest = () => api(`/api/artist/suggest?name=${enc(a.name)}&mbid=${enc(a.mbid || '')}`)
    .then((r) => ({ images: r.images, note: r.mbid ? t('No free photo found. Upload one or paste a link.') : t('No free photo found (artist not found on MusicBrainz). Upload one or paste a link.') }));
  const TABS = $derived([{ id: 'overview', label: t('Overview'), icon: 'person' }, { id: 'history', label: t('History'), icon: 'history' }]);
</script>

<svelte:window onpaste={paste} />

<div class="page">
  {#if err}
    <Empty icon="error" title={t('Could not open this artist')} text={err}><Button href={href('artists')}>{t('Back to artists')}</Button></Empty>
  {:else if !a || !draft}
    <div class="skeleton" style="height:300px;border-radius:32px"></div>
  {:else}
    <header class="hero" style:--tone={bg}>
      {#if photoSrc}<div class="blur" style:background-image="url('{photoSrc}')"></div>{/if}
      <span class="deco d1"></span><span class="deco d2"></span>
      <button type="button" class="ph" onclick={() => (picker = true)} disabled={app.cfg.readOnly} aria-label={t('Change photo')}>
        <Cover src={photoSrc} name={a.name} round eager />
        <span class="phint"><Icon name="photo_camera" /></span>
      </button>
      <div class="hinfo">
        <span class="label">{t('Artist')}</span>
        {#if logoSrc}<img class="hlogo" src={logoSrc} alt={a.name} />{/if}
        <h1 class={{sr: !!logoSrc}}>{a.name}</h1>
        <p class="facts">{facts.join(' · ') || t('No details yet')}</p>
        <div class="row chips">
          <Chip tone="neutral">{tn(a.albums.length, '{n} album', '{n} albums')}</Chip>
          {#if photo}<Chip tone="primary" icon="image">{t('new photo, not saved yet')}</Chip>{:else if !a.image}<Chip tone="warn" icon="person">{t('no artist photo')}</Chip>{/if}
          {#if a.mbid}<Chip tone="neutral" icon="travel_explore">{t('MusicBrainz ID from your tags')}</Chip>{/if}
        </div>
        <div class="row">
          <Button icon="photo_camera" onclick={() => (picker = true)} disabled={app.cfg.readOnly}>{t('Change photo')}</Button>
          <Button variant="neutral" icon="travel_explore" onclick={fillMB} busy={mbBusy}>{t('Fill from MusicBrainz')}</Button>
        </div>
      </div>
    </header>

    <Tabs items={TABS} bind:value={tab} label={t('Artist sections')} />

    {#if tab === 'history'}
      <section class="card"><HistoryList album={a.name} showAlbum={false} onundone={() => load(a.name)} /></section>
    {:else}
      <div class="cols">
        <div class="stack main">
          <Discography name={a.name} mbid={a.mbid} />
          <section class="card">
            <div class="card-head"><h3>{t('In your library')}</h3></div>
            <div class="albums">
              {#each a.albums as al (al.path)}
                <a class="alb" href={href('album', { path: al.path })}>
                  <Cover src={coverUrl(al.first, 240, al.cv)} name={al.album} radius="18px" />
                  <span class="n ellipsis">{al.album}</span><span class="s">{al.date || '—'}</span>
                </a>
              {/each}
            </div>
          </section>
        </div>

        <div class="stack side">
          <section class="card">
            <div class="card-head"><h3>{t('About')}</h3></div>
            <label class="field"><span class="lab">{t('Summary')}
              {#if app.cfg.ai}<Button variant="text" size="s" icon="wand_stars" onclick={aiSummary} busy={aiBusy} disabled={app.cfg.readOnly}>{t('Write with AI')}</Button>{/if}</span>
              <textarea id="in-summary" rows="6" bind:value={draft.summary} placeholder={t('A few lines about the artist: who they are, where they come from, what they play.')} class={{changed: (draft.summary ?? '') !== (info.summary ?? '')}}></textarea>
            </label>
            <div class="facts-grid">
              <label class="field"><span>{t('Started')}</span><input inputmode="numeric" maxlength="4" placeholder="2019" value={draft.started || ''} oninput={(e) => (draft.started = e.currentTarget.value.replace(/\D/g, ''))} class={{changed: (draft.started ?? '') !== (info.started ?? '')}} /></label>
              <label class="field"><span>{t('Ended')}</span><input inputmode="numeric" maxlength="4" placeholder="—" value={draft.ended || ''} disabled={draft.active} oninput={(e) => (draft.ended = e.currentTarget.value.replace(/\D/g, ''))} class={{changed: (draft.ended ?? '') !== (info.ended ?? '')}} /></label>
              <label class="field"><span>{t('Country / city')}</span><input bind:value={draft.country} placeholder="Québec, Canada" class={{changed: (draft.country ?? '') !== (info.country ?? '')}} /></label>
              <label class="field"><span>{t('Type')}</span><input bind:value={draft.type} placeholder={t('Band')} class={{changed: (draft.type ?? '') !== (info.type ?? '')}} /></label>
            </div>
            <label class="field" style="margin-top:14px"><span>{t('Genre')}</span>
              <input bind:value={draft.genre} list="artist-genres" placeholder={t('Alternative rock, Indie pop')} class={{changed: (draft.genre ?? '') !== (info.genre ?? '')}} />
              <datalist id="artist-genres">{#each genres as g (g)}<option value={g}></option>{/each}</datalist>
            </label>
            <label class="check" style="margin-top:14px"><input type="checkbox" bind:checked={draft.active} onchange={() => { if (draft.active) draft.ended = ''; }} /> {t('Still active')}</label>
            {#if note}<p class="small muted note">{note}</p>{/if}
            <p class="tiny muted foot">{t('Saved as {file} in the artist folder.', { file: a.name + '/artist.json' })}</p>
          </section>

          <section class="card">
            <div class="card-head"><h3>{t('Logo')}</h3></div>
            <div class="logo-prev"><div class="lbox">{#if logoSrc}<img src={logoSrc} alt="" />{:else}<span class="lname">{a.name}</span>{/if}</div></div>
            <p class={['small', {muted: !logoNotes[1].length}]}>{logoNotes[0]}{#if !logoNotes[1].length && (logo?.size || info?.logoSize)} <span class="okc">✓ {t('good size')}</span>{/if}</p>
            {#if logoNotes[1].length}<p class="small warnc">{logoNotes[1].join('; ')}.</p>{/if}
            <div class="row lacts">
              <Button variant="tonal" icon="search" onclick={() => (logoDlg = true)} disabled={app.cfg.readOnly}>{t('Find logo')}</Button>
              <label class="upl">{t('Upload')}<input type="file" accept="image/png,image/svg+xml,image/webp,image/*" hidden onchange={(e) => logoFile(e.target.files[0])} /></label>
              {#if logoSrc}<Button variant="danger" onclick={() => (logo = info.logo ? { remove: true } : null)}>{t('Remove')}</Button>{/if}
            </div>
            <p class="tiny muted">{t('Best: SVG, or a transparent PNG about 1200 × 280 px, white or light. You can also paste an image here (Ctrl+V).')}</p>
          </section>

          {#if app.cfg.skald}
            <section class="card skald">
              <div class="card-head"><span class="sk"><Icon name="play_arrow" fill size={20} /></span><h3>{t('In Skald')}</h3></div>
              <div class="sk-hero" style:background-image={photoSrc ? `url('${photoSrc}')` : null}>
                <div class="sk-box hero">{#if logoSrc}<img src={logoSrc} alt="" />{:else}<span class="lname">{a.name}</span>{/if}</div>
              </div>
              <p class="tiny muted">{t('Skald fits the logo in a 280 × 64 box over the photo on the artist page, and shows the summary under “More info”.')}</p>
            </section>
          {/if}
        </div>
      </div>
    {/if}

    <SaveBar show={dirty} text={saveText} onsave={save} ondiscard={discard} busy={saving} saveLabel={t('Save')} />
    <ImagePicker bind:open={picker} title={t('Artist photo')} suggestTitle={t('Suggestions (MusicBrainz → Wikidata → Wikimedia Commons)')} load={suggest} round
      note={t('The photo is saved as {file}. Navidrome, Jellyfin and Plex show it on the artist page.', { file: a.name + '/artist.jpg' })}
      onpick={(c) => { photo = c; toast(t('New photo ready. Press “Save” to write it.')); }} />
    <LogoDialog bind:open={logoDlg} name={a.name} mbid={a.mbid} onpick={(c) => (logo = c)} />
  {/if}
</div>

<style>
  .hero { position: relative; overflow: hidden; display: flex; align-items: center; gap: 32px; padding: 32px; border-radius: 32px; background: var(--tone); color: #fff; min-height: 280px; }
  .blur { position: absolute; inset: -40px; background-size: cover; background-position: center; filter: blur(40px) saturate(1.3) brightness(.5); opacity: .9; }
  .deco { position: absolute; border-radius: 50%; background: rgb(255 255 255 / .06); }
  .d1 { width: 420px; height: 420px; right: -120px; top: -160px; }
  .d2 { width: 220px; height: 220px; right: 180px; bottom: -120px; }
  .ph { position: relative; width: 200px; flex: none; border: 0; padding: 0; background: transparent; border-radius: 50%; z-index: 1; }
  .ph :global(.cov) { width: 100%; box-shadow: 0 12px 32px rgb(0 0 0 / .35); }
  .phint { position: absolute; right: 8px; bottom: 8px; width: 48px; height: 48px; border-radius: 50%; background: var(--primary); color: var(--on-primary);
    display: flex; align-items: center; justify-content: center; box-shadow: var(--shadow); transition: transform .2s var(--ease-spring); }
  .ph:hover .phint { transform: scale(1.1); }
  .ph:disabled .phint { display: none; }
  .hinfo { position: relative; z-index: 1; display: flex; flex-direction: column; gap: 10px; min-width: 0; }
  .hinfo .label { color: rgb(255 255 255 / .7); }
  .hlogo { max-width: min(420px, 100%); max-height: 96px; object-fit: contain; object-position: left; }
  .facts { color: rgb(255 255 255 / .85); font-size: 16px; }
  .hero :global(.chip.neutral) { background: rgb(255 255 255 / .16); color: #fff; }
  .hero :global(.btn.neutral) { background: rgb(255 255 255 / .16); color: #fff; }
  .hero :global(.btn.neutral:hover) { background: rgb(255 255 255 / .24); }
  .cols { display: grid; grid-template-columns: minmax(0, 1.5fr) minmax(320px, 1fr); gap: 24px; align-items: start; }
  .albums { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 16px; }
  .alb { display: flex; flex-direction: column; gap: 2px; color: var(--on); text-decoration: none; min-width: 0; }
  .alb:hover { text-decoration: none; }
  .alb :global(.cov) { width: 100%; margin-bottom: 6px; }
  .n { font-size: 14px; font-weight: 600; }
  .s { font-size: 12px; color: var(--on-var); }
  .facts-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; margin-top: 14px; }
  .note { margin-top: 12px; padding: 10px 14px; border-radius: 14px; background: var(--s); }
  .foot { margin-top: 12px; }
  .logo-prev { border-radius: 20px; background: #0D0E13; padding: 20px; margin-bottom: 10px; }
  .lbox { height: 72px; display: flex; align-items: center; justify-content: center; }
  .lbox img { max-width: 100%; max-height: 100%; object-fit: contain; }
  .lname { color: #fff; font-weight: 700; font-size: 26px; font-variation-settings: 'ROND' 100; text-align: center; }
  .lacts { margin: 12px 0 8px; }
  .upl { display: inline-flex; align-items: center; height: 40px; padding: 0 20px; border-radius: var(--r-full); background: var(--s-high); font-weight: 600; font-size: 14px; cursor: pointer; }
  .upl:hover { background: var(--s-highest); }
  .sk { width: 36px; height: 36px; border-radius: 12px; background: var(--skald-c); color: var(--on-skald-c); display: flex; align-items: center; justify-content: center; }
  .skald .card-head h3 { flex: 1; }
  .sk-hero { height: 180px; border-radius: 20px; background: #1E1F25 center / cover; position: relative; overflow: hidden; display: flex; align-items: flex-end; padding: 16px; margin-bottom: 10px; }
  .sk-hero::before { content: ''; position: absolute; inset: 0; background: linear-gradient(transparent 30%, rgb(0 0 0 / .75)); }
  .sk-box.hero { position: relative; width: 280px; max-width: 100%; height: 64px; display: flex; align-items: center; }
  .sk-box img { max-width: 100%; max-height: 100%; object-fit: contain; object-position: left; }
  @media (max-width: 1100px) { .cols { grid-template-columns: minmax(0, 1fr); } }
  @media (max-width: 840px) {
    .hero { flex-direction: column; align-items: flex-start; padding: 24px; gap: 20px; }
    .ph { width: 140px; }
  }
</style>
