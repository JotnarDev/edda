<script>
  import { api, post } from '../lib/api.js';
  import { t } from '../lib/i18n.js';
  import { app, fail, toast, trName } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Chip from '../lib/ui/Chip.svelte';
  import Dialog from '../lib/ui/Dialog.svelte';
  import Tabs from '../lib/ui/Tabs.svelte';
  import { enc, fmtLen } from '../lib/util.js';
  import LyricsSync from './LyricsSync.svelte';
  import { plainLines } from './lrc.js';

  /** See, search (LRCLIB), edit, mark instrumental or translate the lyrics of one song. */
  let { open = $bindable(false), track = null, title = '', albumName = '', onsaved } = $props();
  let tab = $state('lrclib');
  let d = $state(null);
  let text = $state('');
  let saved = $state('');
  let instr = $state(false);
  let sample = $state('');
  let sArtist = $state(''), sTitle = $state('');
  let results = $state(null);
  let searchErr = $state('');
  let busy = $state(false);
  let syncing = $state(false);
  // browsers cannot play AIFF, DSF, WavPack, Monkey's Audio or WMA: no syncing by ear for those
  const playable = $derived(/\.(mp3|flac|m4a|ogg|opus|wav)$/i.test(track?.file || ''));
  let marked = $state(false); // there are marks that would be lost
  // translation
  let tr = $state(null);
  let trText = $state('');
  let trBusy = $state(false);

  const base = $derived(track ? track.name.replace(/\.[^.]+$/, '') : '');
  const hasStamps = (x) => /^\s*\[\d{1,3}:\d{2}([.:]\d{1,3})?\]/m.test(x);
  const stripMark = (s) => (s || '').replace(/^\[re:Music Tags translation [\w-]+\]\n?/, '');

  $effect(() => { if (open && track) load(); });
  async function load() {
    d = null; results = null; tr = null; syncing = false; marked = false; tab = 'lrclib'; text = ''; searchErr = '';
    d = await api('/api/lyrics?file=' + enc(track.file));
    instr = d.state === 'instrumental';
    sample = instr ? ((d.synced || '').match(/^\[00:00[.:]00\](.+)$/m)?.[1] || '') : '';
    saved = instr ? '' : (d.synced ?? d.plain ?? '');
    text = saved;
    sArtist = d.meta.artist; sTitle = d.meta.title;
    search();
    if (app.cfg.translateTo) loadTr();
  }
  async function search(e) {
    e?.preventDefault();
    results = null; searchErr = '';
    try {
      const r = await api(`/api/lyrics/search?file=${enc(track.file)}&artist=${enc(sArtist)}&title=${enc(sTitle)}&album=${enc(albumName)}`);
      results = r.results.map((x) => ({ ...x, diff: (x.duration || 0) - r.duration }));
    } catch (err) { searchErr = err.message; results = []; }
  }
  const hadFile = $derived(d && (d.synced != null || d.plain != null));
  const info = $derived.by(() => {
    if (!d) return t('Loading…');
    if (d.state === 'instrumental' && d.synced != null) return t('Saved: {file} marks it as instrumental (no lyrics to show).', { file: base + '.lrc' });
    if (d.synced != null) return t('Saved: {file} (synced)', { file: base + '.lrc' });
    if (d.plain != null) return t('Saved: {file} (plain, no timestamps)', { file: base + '.txt' });
    if (d.embedded) return t('No lyrics file. The song has lyrics inside its tags (players use them if there is no file).');
    return t('No lyrics yet.') + (d.job === 'instrumental' ? ' ' + t('LRCLIB marks this song as instrumental.') : d.job === 'none' ? ' ' + t('The lyrics job found nothing on LRCLIB.') : '');
  });
  const kind = $derived.by(() => {
    if (instr) {
      if (!sample && d?.instrumentalLines?.length) sample = d.instrumentalLines[Math.floor(Math.random() * d.instrumentalLines.length)];
      return t('Instrumental: players show one friendly line instead of lyrics, for example “{line}”.', { line: sample });
    }
    const v = text.trim();
    if (!v) return t('Empty. Use Remove to delete the lyrics file.');
    return hasStamps(v) ? t('Has timestamps: saved as {file} (synced, scrolls with the song).', { file: base + '.lrc' })
      : t('No timestamps: saved as {file} (plain).', { file: base + '.txt' });
  });
  const canSave = $derived(d && !app.cfg.readOnly && (instr ? d.state !== 'instrumental' : !!text.trim() && (text.trim() !== saved.trim() || d.state === 'instrumental')));

  async function save(remove) {
    if (remove && !window.confirm(t('Remove the lyrics of this song? (Undo is in History)'))) return;
    busy = true;
    try {
      const r = await post('/api/lyrics', { file: track.file, text, remove, instrumental: !remove && instr });
      toast(remove ? t('Lyrics removed.') : r.state === 'instrumental' ? t('Marked as instrumental.') : r.kind === 'synced' ? t('Synced lyrics saved (.lrc).') : t('Plain lyrics saved (.txt).'));
      saved = text;
      open = false;
      onsaved?.();
    } catch (err) { fail(err); } finally { busy = false; }
  }
  // translation
  async function loadTr() {
    try { tr = await api('/api/translation?file=' + enc(track.file)); trText = tr.same ? '' : stripMark(tr.text); } catch { tr = null; }
  }
  async function trCall(body, ok) {
    trBusy = true;
    try {
      tr = await post('/api/translation', { file: track.file, ...body });
      trText = tr.same ? '' : stripMark(tr.text);
      toast(tr.same ? t('Already in {lang}.', { lang: trName() }) : ok);
      onsaved?.(true);
    } catch (err) { fail(err); } finally { trBusy = false; }
  }
  const trInfo = $derived.by(() => {
    if (!tr) return '';
    if (!tr.source) return t('Nothing to translate: the song has no lyrics or is instrumental.');
    if (tr.same) return t('The AI found these lyrics are already in {lang} (nothing to translate).', { lang: trName() });
    if (tr.text) return t('Saved as {file}.', { file: `${base}.${app.cfg.translateFile}.lrc` }) + (tr.source === 'synced' ? ' ' + t('Same timestamps as the lyrics, so players that support it can show each line under the original.') : '');
    return t('No translation yet. It keeps the timestamps of the lyrics.');
  });
  const tabs = $derived([{ id: 'lrclib', label: t('Lyrics'), icon: 'lyrics' }, ...(app.cfg.translateTo ? [{ id: 'tr', label: t('Translation ({lang})', { lang: trName() }), icon: 'translate' }] : [])]);
  const dirty = () => marked || (d && !instr && text.trim() !== saved.trim());

  function synced(lrc) {
    text = lrc;
    syncing = marked = false;
    save(false);
  }
  function leaveSync() {
    if (marked && !window.confirm(t('You have unsaved changes. Discard them?'))) return;
    syncing = marked = false;
  }
</script>

<Dialog bind:open title={t('Lyrics') + ' · ' + title} wide beforeclose={() => !dirty() || window.confirm(t('You have unsaved changes. Discard them?'))}>
  {#snippet head()}{#if tabs.length > 1 && !syncing}<Tabs items={tabs} bind:value={tab} />{/if}{/snippet}
  {#if syncing}
    <LyricsSync file={track.file} lines={plainLines(text)} bind:marked {busy} onsave={synced} onback={leaveSync} />
  {:else if tab === 'lrclib'}
    <div class="two">
      <div class="col">
        <p class="small muted">{info}</p>
        <textarea class={['input', 'lyr', {instr}]} bind:value={text} disabled={instr} spellcheck="false" placeholder={t('Paste or type the lyrics. Lines like [01:23.45] make them synced.')}></textarea>
        <p class="small muted">{kind}</p>
        <div class="row">
          <label class="check"><input type="checkbox" bind:checked={instr} /> {t('Instrumental')}</label>
          {#if d?.embedded && !hadFile}<Button variant="text" size="s" onclick={() => (text = d.embedded)}>{t('Use the lyrics inside the tags')}</Button>{/if}
          <span class="grow"></span>
          {#if !instr && !app.cfg.readOnly && playable && plainLines(text).length}<Button variant="tonal" icon="timer" onclick={() => (syncing = true)}>{t('Sync with the song')}</Button>{/if}
          <Button variant="danger" onclick={() => save(true)} disabled={!hadFile || busy || app.cfg.readOnly}>{t('Remove')}</Button>
          <Button icon="save" onclick={() => save(false)} disabled={!canSave} {busy}>{t('Save')}</Button>
        </div>
      </div>
      <div class="col">
        <form class="sf" onsubmit={search}>
          <input class="input" bind:value={sArtist} aria-label={t('Artist')} placeholder={t('Artist')} />
          <input class="input" bind:value={sTitle} aria-label={t('Title')} placeholder={t('Title')} />
          <Button type="submit" variant="neutral" icon="search">{t('Search LRCLIB')}</Button>
        </form>
        {#if searchErr}<p class="err small">{searchErr}</p>{/if}
        <div class="results">
          {#if results === null}
            {#each [1, 2, 3] as i (i)}<div class="skeleton" style="height:76px"></div>{/each}
          {:else}
            {#each results as r, j (j)}
              <div class="res">
                <div class="grow">
                  <b>{r.trackName}</b> <span class="muted">· {r.artistName}</span>
                  <div class="tiny muted">{r.albumName || ''} · {fmtLen(Math.round(r.duration || 0))} <span class={{warnc: Math.abs(r.diff) > 4}}>({r.diff >= 0 ? '+' : ''}{Math.round(r.diff)} s)</span></div>
                  <div class="row chips">
                    {#if r.instrumental}<Chip>{t('Instrumental')}</Chip>{/if}
                    {#if r.syncedLyrics}<Chip tone="ok">{t('Synced')}</Chip>{:else if r.plainLyrics}<Chip>{t('Plain only')}</Chip>{/if}
                  </div>
                </div>
                <div class="use">
                  {#if r.syncedLyrics}<Button variant="tonal" size="s" onclick={() => { instr = false; text = r.syncedLyrics; }}>{t('Use synced')}</Button>{/if}
                  {#if r.plainLyrics}<Button variant="text" size="s" onclick={() => { instr = false; text = r.plainLyrics; }}>{t('Use plain')}</Button>{/if}
                </div>
              </div>
            {:else}
              <p class="muted small">{t('Nothing on LRCLIB with that artist and title. Try a shorter title (without “Remastered”, “Live”…) or paste the lyrics on the left.')}</p>
            {/each}
          {/if}
        </div>
      </div>
    </div>
  {:else}
    <p class="small muted">{trInfo}</p>
    <textarea class="input lyr" bind:value={trText} spellcheck="false"></textarea>
    <div class="row" style="margin-top:12px">
      {#if app.cfg.ai}<Button variant="tonal" icon="wand_stars" busy={trBusy} disabled={!tr?.source || app.cfg.readOnly}
        onclick={() => (!tr?.text || window.confirm(t('Replace the current translation?'))) && trCall({ ai: true }, t('Translated and saved. Correct it here if something sounds off.'))}>{t('Translate with AI')}</Button>{/if}
      <span class="grow"></span>
      <Button variant="danger" disabled={(!tr?.text && !tr?.same) || app.cfg.readOnly} onclick={() => window.confirm(t('Remove the translation of this song?')) && trCall({ remove: true }, t('Translation removed.'))}>{t('Remove')}</Button>
      <Button icon="save" disabled={!trText.trim() || trText.trim() === stripMark(tr?.text).trim() || app.cfg.readOnly} onclick={() => trCall({ text: trText }, t('Translation saved.'))}>{t('Save')}</Button>
    </div>
  {/if}
</Dialog>

<style>
  .two { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); gap: 24px; }
  .col { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
  .lyr { height: clamp(220px, calc(90vh - 340px), 420px); padding: 14px 16px; resize: vertical; font: 13px/1.6 ui-monospace, 'SF Mono', Menlo, monospace; }
  .lyr.instr { opacity: .4; }
  .sf { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .sf :global(.btn) { grid-column: 1 / -1; }
  .results { display: flex; flex-direction: column; gap: 8px; overflow: auto; max-height: 420px; }
  .res { display: flex; gap: 12px; align-items: center; padding: 12px 14px; border-radius: 16px; background: var(--s-low); }
  .chips { margin-top: 6px; }
  .use { display: flex; flex-direction: column; gap: 4px; align-items: stretch; }
  @media (max-width: 840px) { .two { grid-template-columns: 1fr; } .lyr { height: 300px; } }
</style>
