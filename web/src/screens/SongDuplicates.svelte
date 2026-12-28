<script>
  import { api, post } from '../lib/api.js';
  import { fmtNum, t, tn, tServer } from '../lib/i18n.js';
  import { href } from '../lib/router.svelte.js';
  import { app, fail, refresh, toast } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Chip from '../lib/ui/Chip.svelte';
  import Empty from '../lib/ui/Empty.svelte';

  let data = $state(null);
  let keep = $state({}); // group key -> the path chosen to stay
  let ticked = $state({}); // path -> set aside
  let busy = $state('');
  let shown = $state(50);
  let timer;

  async function load() {
    clearTimeout(timer);
    try { data = await api('/api/duplicates/songs'); } catch (e) { fail(e); return; }
    if (data.running) timer = setTimeout(load, 1500);
  }
  $effect(() => { app.undone; load(); return () => clearTimeout(timer); });

  const key = (g) => g.kind + g.copies[0].path;
  const stays = (g) => keep[key(g)] || g.copies[0].path;
  const marked = (g) => g.copies.map((c) => c.path).filter((p) => p !== stays(g) && ticked[p]);
  const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  const quality = (c) => [c.format, c.lossless && c.bits ? `${c.bits} bit` : '', c.lossless && c.rate ? `${fmtNum(c.rate / 1000)} kHz` : '',
    !c.lossless && c.bitrate ? `${c.bitrate} kbps` : '', clock(c.duration), `${fmtNum(Math.round(c.size / 1e5) / 10)} MB`].filter(Boolean).join(' · ');

  async function start() {
    try { await post('/api/duplicates/songs', {}); await load(); } catch (e) { fail(e); }
  }
  async function stop() {
    try { await post('/api/duplicates/songs/stop', {}); } catch (e) { fail(e); }
  }
  async function setAside(g) {
    const remove = marked(g);
    const ask = `${tn(remove.length, 'Set {n} copy aside?', 'Set {n} copies aside?')}\n\n${t('Keeping: {path}', { path: stays(g) })}\n\n${remove.join('\n')}\n\n${t('The files move to .edda-trash in your music folder, and History can undo it. Your music server may drop play counts and playlist entries of the copy it loses.')}`;
    if (!window.confirm(ask)) return;
    busy = key(g);
    try {
      const r = await post('/api/duplicates/songs/remove', { keep: stays(g), remove });
      toast([tn(remove.length, '{n} copy set aside.', '{n} copies set aside.'), ...(r.errors || []).map(tServer)].join(' '));
      ticked = {};
      await Promise.all([load(), refresh()]);
    } catch (e) { fail(e); load(); } finally { busy = ''; }
  }
</script>

{#if !data}
  <div class="skeleton" style="height:180px"></div>
{:else if !data.available}
  <Empty icon="error" title={t('fpcalc is not installed')} text={t('The Docker image includes it. Without Docker, install Chromaprint.')} />
{:else}
  <div class="row">
    {#if data.running}
      <Button variant="neutral" icon="stop" onclick={stop}>{t('Stop')}</Button>
      <span class="small muted grow ellipsis">{data.done}/{data.total} · {data.current}</span>
    {:else}
      <Button icon="search" onclick={start}>{t('Look for repeated songs')}</Button>
      <span class="small muted grow">{t('Compares how the songs sound, on this server. The first time takes a while.')}</span>
    {/if}
  </div>

  {#each data.groups.slice(0, shown) as g (key(g))}
    <section class="card">
      {const named = $derived(g.copies.find((c) => c.artist) || g.copies[0])}
      <div class="card-head"><h2>{named.title}{#if named.artist}&nbsp;<span class="muted">— {named.artist}</span>{/if}</h2>
        <Chip tone={g.kind === 'audio' ? 'ok' : 'warn'}>{g.kind === 'audio' ? t('Same recording') : t('Same name, sounds different')}</Chip></div>
      <div class="list">
        {#each g.copies as c (c.path)}
          <div class="li copy">
            <label class="check small"><input type="radio" name={key(g)} checked={stays(g) === c.path} onchange={() => (keep[key(g)] = c.path)} />{t('Keep')}</label>
            <label class="check small"><input type="checkbox" disabled={stays(g) === c.path} checked={stays(g) !== c.path && !!ticked[c.path]} onchange={(e) => (ticked[c.path] = e.currentTarget.checked)} />{t('Set aside')}</label>
            <span class="t"><span class="n"><a href={href('album', { path: c.path.slice(0, c.path.lastIndexOf('/')) })}>{c.path}</a></span>
              <span class="s">{[c.album, quality(c)].filter(Boolean).join(' · ')}</span></span>
            {#if c.suspect}<Chip tone="warn">{t('Suspect: may be lossy')}</Chip>{:else if c.lossless}<Chip>{t('lossless')}</Chip>{/if}
          </div>
        {/each}
      </div>
      <div class="row end"><Button icon="drive_file_move" busy={busy === key(g)} disabled={app.cfg.readOnly || !!busy || !marked(g).length} onclick={() => setAside(g)}>{t('Set aside the ticked ones')}</Button></div>
    </section>
  {:else}
    {#if data.scanned && !data.running}<Empty icon="check_circle" title={t('No repeated songs')} />{/if}
  {/each}
  {#if data.groups.length > shown}<div class="row"><Button variant="text" onclick={() => (shown += 50)}>{t('Show more')}</Button></div>{/if}
{/if}

<style>
  .copy { flex-wrap: wrap; }
  .copy .t { flex: 1 1 240px; }
  input[type='radio'] { accent-color: var(--primary); }
  .end { justify-content: flex-end; padding-top: 12px; }
</style>
