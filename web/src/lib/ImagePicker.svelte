<script>
  import { t, tServer } from './i18n.js';
  import Button from './ui/Button.svelte';
  import Dialog from './ui/Dialog.svelte';
  import Icon from './ui/Icon.svelte';
  import { enc, imageFromClipboard, readImage } from './util.js';

  /** Pick an image: suggestions (Cover Art Archive, Wikimedia...), upload, drop, paste or a link.
   * load(): Promise<{ images: [{ thumb, full, types }], note? }> · onpick({ url } | { data, preview }) */
  let { open = $bindable(false), title, suggestTitle = '', load = null, note = '', onpick, round = false } = $props();
  let sug = $state(null); // null = loading
  let sugErr = $state('');
  let url = $state('');
  let err = $state('');
  let over = $state(false);
  let checking = $state(false);
  let sizes = $state({}); // full link -> "1400×1400", for suggestions that ask to be measured

  $effect(() => {
    if (!open) return;
    url = ''; err = ''; sugErr = ''; sug = null;
    if (load) load().then((r) => { sug = r; r.images.filter((im) => im.measure).forEach(measure); }).catch((e) => { sugErr = e.message; sug = { images: [] }; });
  });
  function measure(im) {
    const img = new Image();
    img.onload = () => (sizes[im.full] = `${img.naturalWidth}×${img.naturalHeight}`);
    img.src = im.full;
  }
  function choose(c) { open = false; onpick(c); }
  async function file(f) {
    try { choose(await readImage(f)); } catch (e) { err = e.message; }
  }
  async function link(e) {
    e.preventDefault();
    if (!url.trim()) return;
    checking = true; err = '';
    try {
      const r = await fetch('/api/preview?url=' + enc(url.trim()));
      if (!r.ok) throw new Error(tServer((await r.json()).detail || r.statusText));
      choose({ url: url.trim() });
    } catch (e2) { err = e2.message; } finally { checking = false; }
  }
  function paste(e) {
    if (!open) return;
    const f = imageFromClipboard(e);
    if (f) { e.preventDefault(); file(f); }
  }
</script>

<svelte:window onpaste={paste} />

<Dialog bind:open {title} wide={!!load}>
  {#if load}
    <h3 class="sub">{suggestTitle}</h3>
    {#if sug === null}
      <div class="sgrid">{#each [1, 2, 3, 4] as i (i)}<div class="skeleton sq"></div>{/each}</div>
    {:else if sugErr}
      <p class="err">{sugErr}</p>
    {:else if sug.images.length}
      <div class="sgrid">
        {#each sug.images as im (im.full)}
          <button type="button" class="sug" onclick={() => choose({ url: im.full, preview: im.measure ? im.full : undefined })}>
            <img src={im.thumb} alt="" loading="lazy" class={{round}} /><span class="tiny muted ellipsis">{im.types || ''}</span>
            {#if sizes[im.full]}<span class="tiny muted">{sizes[im.full]}</span>{/if}
          </button>
        {/each}
      </div>
    {:else}
      <p class="muted">{sug.note || t('No suggestions found. Upload an image or paste a link.')}</p>
    {/if}
  {/if}
  <div class={['drop', {over}]} role="region" aria-label={t('Drop an image here')} ondragover={(e) => { e.preventDefault(); over = true; }} ondragleave={() => (over = false)} ondrop={(e) => { e.preventDefault(); over = false; file(e.dataTransfer.files[0]); }}>
    <Icon name="upload" size={28} />
    <div><b>{t('Drop an image here, or paste it')}</b><div class="small muted">{t('JPG, PNG or WebP, up to 25 MB')}</div></div>
    <label class="btn-up">{t('Choose a file')}<input type="file" accept="image/*" hidden onchange={(e) => file(e.target.files[0])} /></label>
  </div>
  <form class="link" onsubmit={link}>
    <input class="input" bind:value={url} placeholder={t('…or paste a link to an image (https://…)')} aria-label={t('Image link')} />
    <Button type="submit" variant="neutral" busy={checking}>{t('Use link')}</Button>
  </form>
  {#if err}<p class="err small">{err}</p>{/if}
  {#if note}<p class="muted small">{note}</p>{/if}
</Dialog>

<style>
  .sub { font-size: 15px; margin-bottom: 12px; color: var(--on-var); font-weight: 600; }
  .sgrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px; margin-bottom: 20px; }
  .sq { aspect-ratio: 1; }
  .sug { display: flex; flex-direction: column; gap: 6px; border: 0; background: transparent; padding: 0; text-align: left; min-width: 0; }
  .sug img { width: 100%; aspect-ratio: 1; object-fit: cover; border-radius: 16px; background: var(--s-high); transition: transform .2s var(--ease), border-radius .2s; }
  .sug img.round { border-radius: 50%; }
  .sug:hover img { transform: scale(1.03); border-radius: 24px; }
  .sug:hover img.round { border-radius: 50%; }
  .drop { display: flex; align-items: center; gap: 16px; padding: 20px; border-radius: 20px; border: 2px dashed var(--outline-var); color: var(--on-var); flex-wrap: wrap; }
  .drop > div { flex: 1 1 200px; }
  .drop b { color: var(--on); }
  .drop.over { border-color: var(--primary); background: var(--select); }
  .btn-up { display: inline-flex; align-items: center; height: 40px; padding: 0 20px; border-radius: var(--r-full); background: var(--primary-c); color: var(--on-primary-c);
    font-weight: 600; font-size: 14px; cursor: pointer; }
  .link { display: flex; gap: 8px; margin-top: 12px; }
  .link .input { flex: 1; }
</style>
