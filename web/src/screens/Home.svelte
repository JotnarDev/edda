<script>
  import { api } from '../lib/api.js';
  import { fmtNum, t, tn, tServer } from '../lib/i18n.js';
  import ReviewItem from '../lib/ReviewItem.svelte';
  import { health, queue, skipped } from '../lib/review.js';
  import { href } from '../lib/router.svelte.js';
  import { app, fail, undo } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Cover from '../lib/ui/Cover.svelte';
  import InOrder from '../lib/ui/InOrder.svelte';
  import Icon from '../lib/ui/Icon.svelte';
  import Ring from '../lib/ui/Ring.svelte';
  import { coverUrl, timeAgo } from '../lib/util.js';
  import { historyIcon, historyText } from '../lib/history.js';

  let hist = $state([]);
  let skipTick = $state(0);
  const h = $derived(health(app.dash, app.cfg));
  const items = $derived.by(() => { skipTick; const s = skipped(); return queue(app.dash, app.cfg).filter((x) => !s.has(x.id)); });
  const recent = $derived([...app.albums].sort((a, b) => (b.dm || 0) - (a.dm || 0)).slice(0, 8));
  const quick = $derived(items.filter((x) => ['lyrics', 'facts'].includes(x.kind)).length);

  async function loadHist() { try { hist = (await api('/api/history')).slice(0, 6); } catch { /* not important */ } }
  $effect(() => { app.when; loadHist(); });

  const greeting = $derived(h ? (h.score >= 85 ? t('Your library is in good shape') : h.score >= 60 ? t('A few things need attention') : t('Plenty to tidy up')) : '');
  async function doUndo(id) {
    if (!window.confirm(t('Restore the previous state of these files?'))) return;
    try { await undo(id); loadHist(); } catch (err) { fail(err); }
  }
  const pct = (a, b) => (b ? Math.round((100 * a) / b) : 0);
</script>

<div class="page">
  {#if !app.dash}
    <div class="hero card skeleton" style="height:260px"></div>
    <div class="stats">{#each [1, 2, 3, 4] as i (i)}<div class="skeleton" style="height:132px"></div>{/each}</div>
  {:else}
    <section class="top">
      <div class="hero card">
        <Ring value={h.score} size={168} stroke={16}>
          <b class="score round">{h.score}<span>%</span></b><span class="tiny muted">{t('healthy')}</span>
        </Ring>
        <div class="hero-t">
          <h1>{greeting}</h1>
          <p class="muted">{items.length ? tn(items.length, '{n} thing to review', '{n} things to review') : t('Nothing left to review.')}
            {#if quick} · {tn(quick, '{n} can be filled in automatically', '{n} can be filled in automatically')}{/if}</p>
          <div class="row">
            <Button size="l" icon="task_alt" href={href('review')}>{t('Review now')}</Button>
            <Button size="l" variant="tonal" icon="wand_stars" onclick={() => (app.autofillOpen = true)}>{t('Fill in automatically')}</Button>
          </div>
        </div>
      </div>
      <div class="stats">
        <a class="stat card" href={href('library')}>
          <span class="si coral"><Icon name="album" /></span>
          <b class="round">{fmtNum(h.albums)}</b><span>{t('Albums')}</span>
          <div class="bar" title={t('{n}% have a cover', { n: pct(h.covers, h.albums) })}><i style:width="{pct(h.covers, h.albums)}%"></i></div>
          <span class="tiny muted">{t('{n}% with cover', { n: pct(h.covers, h.albums) })}</span>
        </a>
        <a class="stat card" href={href('artists')}>
          <span class="si teal"><Icon name="artist" /></span>
          <b class="round">{fmtNum(h.artists)}</b><span>{t('Artists')}</span>
          <div class="bar"><i style:width="{pct(h.photos, h.artists)}%"></i></div>
          <span class="tiny muted">{t('{n}% with photo', { n: pct(h.photos, h.artists) })}</span>
        </a>
        <a class="stat card" href={href('lyrics')}>
          <span class="si amber"><Icon name="lyrics" /></span>
          <b class="round">{pct(h.withLyrics, h.tracks)}<small>%</small></b><span>{t('Songs with lyrics')}</span>
          <div class="bar"><i style:width="{pct(h.withLyrics, h.tracks)}%"></i></div>
          <span class="tiny muted">{fmtNum(h.withLyrics)} / {fmtNum(h.tracks)}</span>
        </a>
        <a class="stat card" href={href('review', { kind: 'mb' })}>
          <span class="si indigo"><Icon name="travel_explore" /></span>
          <b class="round">{pct(h.matched, h.albums)}<small>%</small></b><span>{t('Matched on MusicBrainz')}</span>
          <div class="bar"><i style:width="{pct(h.matched, h.albums)}%"></i></div>
          <span class="tiny muted">{fmtNum(h.matched)} / {fmtNum(h.albums)}</span>
        </a>
      </div>
    </section>

    <section class="cols">
      <div class="card queue">
        <div class="card-head"><h2>{t('To review')}</h2><Button variant="text" href={href('review')}>{t('See all')}</Button></div>
        {#each items.slice(0, 6) as it (it.id)}
          <ReviewItem item={it} onskip={() => skipTick++} />
        {:else}
          {#if queue(app.dash, app.cfg).length}<p class="muted">{t('Nothing left to review.')}</p>{:else}<InOrder compact />{/if}
        {/each}
      </div>
      <div class="side">
        <div class="card">
          <div class="card-head"><h2>{t('Recently added')}</h2><Button variant="text" href={href('library', { sort: 'recent' })}>{t('Library')}</Button></div>
          <div class="recent">
            {#each recent as a (a.path)}
              <a href={href('album', { path: a.path })} class="rc" title="{a.album} · {a.albumartist || a.artist}">
                <Cover src={coverUrl(a.first, 240, a.cv)} name={a.album} radius="16px" />
                <span class="ellipsis n">{a.album}</span><span class="ellipsis tiny muted">{a.albumartist || a.artist}</span>
              </a>
            {/each}
          </div>
        </div>
        <div class="card">
          <div class="card-head"><h2>{t('Activity')}</h2><Button variant="text" href={href('history')}>{t('History')}</Button></div>
          {#each hist as e (e.id)}
            <div class="act">
              <span class="ai"><Icon name={historyIcon(e)} size={20} /></span>
              <div class="t grow"><div class="ellipsis">{historyText(e)}</div><div class="tiny muted ellipsis">{tServer(e.album)} · {timeAgo(e.ts)}{e.undone ? ' · ' + t('undone') : ''}</div></div>
              {#if !e.undone && !app.cfg.readOnly}<Button variant="text" size="s" onclick={() => doUndo(e.id)}>{t('Undo')}</Button>{/if}
            </div>
          {:else}
            <p class="muted">{t('No changes saved yet.')}</p>
          {/each}
        </div>
      </div>
    </section>
  {/if}
</div>

<style>
  .top { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); gap: 24px; }
  .hero { display: flex; align-items: center; gap: 32px; padding: 32px; background: linear-gradient(135deg, var(--primary-c), var(--s-low) 70%); }
  .hero-t { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  .hero h1 { font-size: clamp(28px, 3vw, 40px); }
  .score { font-size: 44px; line-height: 1; }
  .score span { font-size: 22px; margin-left: 2px; }
  .stats { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
  .stat { display: flex; flex-direction: column; gap: 6px; padding: 20px; color: var(--on); text-decoration: none; transition: background .2s; }
  .stat:hover { background: var(--s); text-decoration: none; }
  .stat b { font-size: 34px; line-height: 1.05; margin-top: 6px; }
  .stat b small { font-size: 18px; }
  .stat > span:not(.si):not(.tiny) { font-size: 14px; color: var(--on-var); margin-bottom: 4px; }
  .si { width: 40px; height: 40px; border-radius: 14px; display: flex; align-items: center; justify-content: center; }
  .si.coral { background: var(--primary-c); color: var(--on-primary-c); }
  .si.teal { background: var(--teal-c); color: var(--on-teal-c); }
  .si.amber { background: var(--warn-c); color: var(--on-warn-c); }
  .si.indigo { background: var(--skald-c); color: var(--on-skald-c); }
  .cols { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); gap: 24px; align-items: start; }
  .queue { padding: 20px 16px; }
  .queue .card-head { padding: 0 8px; }
  .side { display: flex; flex-direction: column; gap: 24px; min-width: 0; }
  .recent { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
  .rc { display: flex; flex-direction: column; gap: 4px; color: var(--on); text-decoration: none; min-width: 0; }
  .rc:hover { text-decoration: none; }
  .rc:hover :global(.cov) { transform: translateY(-2px); }
  .rc :global(.cov) { width: 100%; transition: transform .2s var(--ease); margin-bottom: 4px; }
  .rc .n { font-size: 13px; font-weight: 600; }
  .act { display: flex; align-items: center; gap: 12px; padding: 8px 0; min-width: 0; }
  .ai { width: 36px; height: 36px; border-radius: 12px; background: var(--s-high); color: var(--on-var); display: flex; align-items: center; justify-content: center; flex: none; }
  .act .t { font-size: 14px; }
  @media (max-width: 1280px) { .top, .cols { grid-template-columns: minmax(0, 1fr); } .stats { grid-template-columns: repeat(4, minmax(0, 1fr)); } }
  @media (max-width: 840px) {
    .hero { flex-direction: column; align-items: flex-start; gap: 20px; padding: 24px; }
    .hero :global(.ring) { width: 128px !important; height: 128px !important; }
    .hero :global(.ring svg) { width: 128px; height: 128px; }
    .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
    .stat { padding: 16px; }
    .stat b { font-size: 28px; }
    .recent { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
  }
  @media (max-width: 480px) { .recent { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
