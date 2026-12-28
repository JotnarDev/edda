<script>
  import { api, post } from '../lib/api.js';
  import { t, tn, tServer } from '../lib/i18n.js';
  import { href } from '../lib/router.svelte.js';
  import { fail } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Chip from '../lib/ui/Chip.svelte';
  import Empty from '../lib/ui/Empty.svelte';

  let data = $state(null);
  let redo = $state(false);
  let timer;

  const KINDS = $derived({ broken: t('Broken'), truncated: t('Cut short'), glitches: t('Decoding errors'), suspect: t('Suspect: may be lossy') });

  async function load() {
    clearTimeout(timer);
    try { data = await api('/api/integrity'); } catch (e) { fail(e); return; }
    if (data.running) timer = setTimeout(load, 1500);
  }
  $effect(() => { load(); return () => clearTimeout(timer); });

  async function start() {
    try { await post('/api/integrity', { redo }); await load(); } catch (e) { fail(e); }
  }
  async function stop() {
    try { await post('/api/integrity/stop', {}); } catch (e) { fail(e); }
  }
</script>

<div class="page">
  <header class="page-head"><div class="grow"><h1>{t('File check')}</h1><p>{t('Plays every song through to find broken and cut-short files, and lossless files that look made from a lossy copy. Nothing is changed.')}</p></div></header>

  {#if !data}
    <div class="skeleton" style="height:180px"></div>
  {:else if !data.available}
    <Empty icon="error" title={t('ffmpeg is not installed')} text={t('The Docker image includes it. Without Docker, install ffmpeg and flac.')} />
  {:else}
    <div class="row">
      {#if data.running}
        <Button variant="neutral" icon="stop" onclick={stop}>{t('Stop')}</Button>
        <span class="small muted grow ellipsis">{data.done}/{data.total} · {data.current}</span>
      {:else}
        <Button icon="task_alt" onclick={start}>{t('Check the library')}</Button>
        <label class="check small"><input type="checkbox" bind:checked={redo} />{t('Also files already checked')}</label>
        <span class="small muted grow">{tn(data.checked, '{n} file checked', '{n} files checked')}</span>
      {/if}
    </div>

    {#if data.problems.length}
      <section class="card">
        <div class="card-head"><h2>{tn(data.problems.length, '{n} file to look at', '{n} files to look at')}</h2></div>
        <div class="list">
          {#each data.problems as p (p.file)}
            <a class="li" href={href('album', { path: p.album })}>
              <span class="t"><span class="n">{p.file}</span><span class="s">{tServer(p.detail)}</span></span>
              <Chip tone="warn">{KINDS[p.status]}</Chip>
            </a>
          {/each}
        </div>
        {#if data.problems.some((p) => p.status === 'suspect')}
          <p class="small muted">{t('“Suspect” is an estimate from the sound spectrum, not proof: old or quiet recordings can look the same. Listen before replacing anything.')}</p>
        {/if}
      </section>
    {:else if data.checked && !data.running}
      <Empty icon="check_circle" title={t('No problems found')} />
    {/if}
  {/if}
</div>
