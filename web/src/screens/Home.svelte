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

  // icons: album artist lyrics travel_explore
  const figures = $derived(h ? [
    { icon: 'album', tone: 'coral', href: href('library'), value: fmtNum(h.albums), label: t('Albums'), note: t('{n}% with cover', { n: pct(h.covers, h.albums) }), fill: pct(h.covers, h.albums) },
    { icon: 'artist', tone: 'teal', href: href('artists'), value: fmtNum(h.artists), label: t('Artists'), note: t('{n}% with photo', { n: pct(h.photos, h.artists) }), fill: pct(h.photos, h.artists) },
    { icon: 'lyrics', tone: 'amber', href: href('lyrics'), value: pct(h.withLyrics, h.tracks) + '%', label: t('Songs with lyrics'), note: `${fmtNum(h.withLyrics)} / ${fmtNum(h.tracks)}`, fill: pct(h.withLyrics, h.tracks) },
    { icon: 'travel_explore', tone: 'indigo', href: href('review', { kind: 'mb' }), value: pct(h.matched, h.albums) + '%', label: t('Matched on MusicBrainz'), note: `${fmtNum(h.matched)} / ${fmtNum(h.albums)}`, fill: pct(h.matched, h.albums) },
  ] : []);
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
    <div class="skeleton" style="height:76px"></div>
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
      <nav class="stats card" aria-label={t('Library figures')}>
        {#each figures as f (f.label)}
          <a class="stat" href={f.href}>
            <span class={['si', f.tone]}><Icon name={f.icon} size={20} /></span>
            <span class="st">
              <span class="line"><b class="round">{f.value}</b><span class="ellipsis">{f.label}</span></span>
              <span class="tiny muted ellipsis">{f.note}</span>
              <span class="bar"><i style:width="{f.fill}%"></i></span>
            </span>
          </a>
        {/each}
      </nav>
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
  .top { display: flex; flex-direction: column; gap: 12px; }
  .hero { display: flex; align-items: center; gap: 32px; padding: 32px; background: linear-gradient(135deg, var(--primary-c), var(--s-low) 70%); }
  .hero-t { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  .hero h1 { font-size: clamp(28px, 3vw, 40px); }
  .score { font-size: 44px; line-height: 1; }
  .score span { font-size: 22px; margin-left: 2px; }
  .stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)) minmax(0, 1.4fr); gap: 4px; padding: 8px; }
  .stat { display: flex; align-items: center; gap: 12px; padding: 8px 12px; border-radius: 14px; min-width: 0; color: var(--on); text-decoration: none; transition: background .2s; }
  .stat:hover { background: var(--s); text-decoration: none; }
  .st { display: flex; flex-direction: column; flex: 1; min-width: 0; }
  .line { display: flex; align-items: baseline; gap: 8px; min-width: 0; font-size: 14px; color: var(--on-var); }
  .line b { font-size: 22px; color: var(--on); }
  .stats .bar { margin-top: 4px; }
  .si { width: 36px; height: 36px; border-radius: 12px; display: flex; align-items: center; justify-content: center; flex: none; }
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
  @media (max-width: 1280px) { .cols { grid-template-columns: minmax(0, 1fr); } }
  @media (max-width: 1100px) { .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 840px) {
    .hero { flex-direction: column; align-items: flex-start; gap: 20px; padding: 24px; }
    .hero :global(.ring) { width: 128px !important; height: 128px !important; }
    .hero :global(.ring svg) { width: 128px; height: 128px; }
    .stat { padding: 8px; gap: 8px; }
    .si { display: none; }
    .line { flex-direction: column; gap: 0; font-size: 13px; }
    .line .ellipsis { white-space: normal; max-width: 100%; }
    .recent { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
  }
  @media (max-width: 480px) { .recent { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
