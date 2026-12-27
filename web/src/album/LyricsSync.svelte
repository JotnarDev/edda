<script>
  import { t } from '../lib/i18n.js';
  import Button from '../lib/ui/Button.svelte';
  import { enc, fmtLen } from '../lib/util.js';
  import { stamp, toLrc } from './lrc.js';

  /** Give each line of the lyrics its time by tapping while the song plays, then check it and save. */
  let { file, lines, marked = $bindable(false), busy = false, onsave, onback } = $props();
  let audio = $state();
  let now = $state(0);
  let length = $state(0);
  let paused = $state(true);
  let broken = $state(false);
  let times = $state([]);
  let picked = $state(null); // line being adjusted
  let list = $state();

  const next = $derived(times.length);
  const done = $derived(next === lines.length);
  // While marking, the line to mark next; once all are marked, the line being sung.
  const current = $derived(done ? times.findLastIndex((x) => x <= now + 0.05) : next);

  $effect(() => { marked = times.length > 0; });
  $effect(() => {
    list?.children[Math.max(0, current)]?.scrollIntoView({ block: 'center', behavior: 'smooth' });
  });

  const toggle = () => (audio.paused ? audio.play().catch(() => (broken = true)) : audio.pause());
  const seek = (s) => { audio.currentTime = Math.max(0, Math.min(s, length || s)); now = audio.currentTime; };

  function mark() {
    if (done || broken) return;
    if (audio.paused) { toggle(); return; } // the first tap starts the song
    times.push(Math.max(audio.currentTime, times.at(-1) ?? 0));
    picked = null;
  }
  function redo(from) {
    const back = times[from] ?? 0;
    times = times.slice(0, from);
    picked = null;
    seek(back - 3);
  }
  function tap(i) {
    if (i >= times.length) return;
    picked = i;
    seek(done ? times[i] : times[i] - 3);
  }
  function nudge(by) {
    const lo = times[picked - 1] ?? 0, hi = times[picked + 1] ?? (length || Infinity);
    times[picked] = Math.min(hi, Math.max(lo, times[picked] + by));
    seek(times[picked]);
  }
  function key(e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const act = { ' ': mark, Backspace: () => next && redo(next - 1), ArrowLeft: () => seek(audio.currentTime - 5) }[e.key];
    if (!act || e.target?.type === 'range') return;
    e.preventDefault(); // or Space would also press the focused button
    if (e.type === 'keydown' && !e.repeat) act();
  }
</script>

<svelte:window onkeydown={key} onkeyup={(e) => e.key === ' ' && e.preventDefault()} />

<div class="sync">
  <audio bind:this={audio} src={'/api/audio?file=' + enc(file)} preload="auto"
    ontimeupdate={() => (now = audio.currentTime)} onloadedmetadata={() => (length = audio.duration)}
    onplay={() => (paused = false)} onpause={() => (paused = true)} onerror={() => (broken = true)}></audio>

  {#if broken}<p class="err small">{t('This song cannot be played here.')}</p>{/if}
  <p class="small muted">{done ? t('Play it to check. Tap a line to adjust it.') : t('Press play, then tap Mark when each line starts.')}</p>

  <ol bind:this={list} class="lines">
    {#each lines as line, i (i)}
      <li>
        <button type="button" class={{ on: i === current, past: i < current, picked: i === picked }} disabled={i >= next} onclick={() => tap(i)}>
          <span class="time">{times[i] != null ? stamp(times[i]) : ''}</span><span>{line}</span>
        </button>
      </li>
    {/each}
  </ol>

  {#if picked != null && times[picked] != null}
    <div class="row adjust">
      <Button variant="neutral" onclick={() => nudge(-0.2)}>{t('Earlier')} −0.2 s</Button>
      <Button variant="neutral" onclick={() => nudge(0.2)}>{t('Later')} +0.2 s</Button>
      <Button variant="text" onclick={() => redo(picked)}>{t('Mark again from here')}</Button>
    </div>
  {/if}

  <div class="row player">
    <!-- icons: play_arrow pause -->
    <Button variant="tonal" size="l" icon={paused ? 'play_arrow' : 'pause'} onclick={toggle} disabled={broken}>{paused ? t('Play') : t('Pause')}</Button>
    <Button variant="neutral" size="l" onclick={() => seek(audio.currentTime - 5)} disabled={broken}>−5 s</Button>
    <input type="range" min="0" max={length || 0} step="0.1" value={now} oninput={(e) => seek(+e.currentTarget.value)} aria-label={t('Position in the song')} />
    <span class="small muted clock">{fmtLen(Math.floor(now)) || '0:00'} / {fmtLen(Math.round(length || 0))}</span>
  </div>

  {#if !done}<Button size="l" icon="timer" class="mark" onclick={mark} disabled={broken}>{t('Mark')} · {next} / {lines.length}</Button>{/if}

  <div class="row">
    <Button variant="text" onclick={onback}>{t('Back to the text')}</Button>
    <span class="grow"></span>
    <Button variant="neutral" onclick={() => redo(next - 1)} disabled={!next}>{t('Undo last mark')}</Button>
    <Button icon="save" onclick={() => onsave(toLrc(lines, times))} disabled={!done} {busy}>{t('Save')}</Button>
  </div>
</div>

<style>
  .sync { display: flex; flex-direction: column; gap: 12px; }
  .lines { list-style: none; margin: 0; padding: 12vh 0; box-sizing: border-box; height: clamp(150px, calc(90vh - 350px), 420px); flex: none; overflow: auto; border-radius: var(--r-l, 16px); background: var(--s-low); }
  .lines button { display: grid; grid-template-columns: 72px 1fr 72px; gap: 8px; width: 100%; padding: 10px 12px; border: 0; background: none;
    color: var(--on-var); font-size: 18px; text-align: center; }
  .lines button.past { color: var(--on); }
  .lines button.on { color: var(--primary-text); font-size: 24px; font-weight: 700; }
  .lines button.picked { background: var(--s-high); }
  .time { align-self: center; font-size: 12px; font-weight: 400; font-variant-numeric: tabular-nums; color: var(--on-var); text-align: left; }
  .adjust { justify-content: center; }
  .player input { flex: 1; min-width: 120px; accent-color: var(--primary); }
  .clock { font-variant-numeric: tabular-nums; }
  .sync :global(.mark) { height: 72px; font-size: 18px; }
  @media (max-height: 850px) { .sync :global(.mark) { height: 56px; } }
</style>
