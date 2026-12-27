<script>
  import { api } from '../lib/api.js';
  import { t, tServer } from '../lib/i18n.js';
  import { app } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Chip from '../lib/ui/Chip.svelte';
  import Dialog from '../lib/ui/Dialog.svelte';
  import { enc } from '../lib/util.js';

  let { open = $bindable(false), name, mbid = '', onpick } = $props();
  let cands = $state(null);
  let err = $state('');
  $effect(() => {
    if (!open) return;
    cands = null; err = '';
    api(`/api/artist/logo-candidates?name=${enc(name)}&mbid=${enc(mbid)}`).then((r) => (cands = r.candidates)).catch((e) => { err = e.message; cands = []; });
  });
  const src = (c) => `/api/logo-candidate/${c.id}.png?white=${c.white ? 1 : 0}`;
</script>

<Dialog bind:open title={t('Find logo')} wide>
  {#if cands === null}
    <p class="muted">{app.cfg.fanart ? t('Looking on TheAudioDB, fanart.tv and Wikimedia Commons…') : t('Looking on TheAudioDB and Wikimedia Commons…')}</p>
    {#each [1, 2] as i (i)}<div class="skeleton" style="height:110px;margin-top:12px"></div>{/each}
  {:else if err}<p class="err">{err}</p>
  {:else if !cands.length}<p class="muted">{t('No logo found. You can still upload one (transparent PNG or SVG).')}</p>
  {:else}
    {#each cands as c (c.id)}
      <div class="lc">
        <div class="prev"><img src={src(c)} alt="" /></div>
        <div class="grow">
          <b>{c.source}</b> <span class="small muted">{c.w} × {c.h} px · {c.ratio}:1 · {tServer(c.tone)}</span>
          <div class="row chips">{#if c.ok}<Chip tone="ok" icon="check">{t('Good fit')}</Chip>{/if}{#each c.notes as n (n)}<Chip>{tServer(n)}</Chip>{/each}</div>
          <label class="check"><input type="checkbox" bind:checked={c.white} /> {t('Make it white')}</label>
        </div>
        <Button variant="tonal" onclick={() => { open = false; onpick({ candidate: c.id, white: c.white, preview: src(c), size: [c.w, c.h] }); }}>{t('Use')}</Button>
      </div>
    {/each}
  {/if}
</Dialog>

<style>
  .lc { display: flex; align-items: center; gap: 16px; padding: 14px; border-radius: 20px; background: var(--s-low); margin-bottom: 10px; flex-wrap: wrap; }
  .prev { width: 240px; height: 80px; border-radius: 14px; background: #0D0E13; display: flex; align-items: center; justify-content: center; padding: 10px 16px; flex: none; }
  .prev img { max-width: 100%; max-height: 100%; object-fit: contain; }
  .chips { margin: 6px 0; }
</style>
