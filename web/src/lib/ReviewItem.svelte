<script>
  import { post } from './api.js';
  import { t } from './i18n.js';
  import { KINDS, skip } from './review.js';
  import { go } from './router.svelte.js';
  import { app, fail, loadDash, toast } from './state.svelte.js';
  import Button from './ui/Button.svelte';
  import Chip from './ui/Chip.svelte';
  import Cover from './ui/Cover.svelte';
  import IconButton from './ui/IconButton.svelte';
  import { artistImg, coverUrl } from './util.js';

  /** One open problem with its quick fix. big: the one-at-a-time card. */
  let { item, big = false, onskip = undefined, ondone = undefined } = $props();
  let busy = $state(false);
  const k = $derived(KINDS[item.kind]);

  const ACTIONS = {
    tags: () => [t('Open album'), () => go('album', { path: item.album })],
    cover: () => [t('Find a cover'), () => go('album', { path: item.album, pick: 'cover' })],
    coverq: () => [t('Find a better cover'), () => go('album', { path: item.album, pick: 'cover' })],
    mb: () => [t('Compare'), () => go('album', { path: item.album, tab: 'mb' })],
    lyrics: () => [t('Fetch lyrics'), fetchLyrics],
    genre: () => [t('Add genre'), () => go('album', { path: item.album, focus: 'genre' })],
    photo: () => [t('Find a photo'), () => go('artist', { name: item.artist, pick: 'photo' })],
    facts: () => [t('Fill from MusicBrainz'), fillFacts],
    summary: () => [t('Write summary'), () => go('artist', { name: item.artist, focus: 'summary' })],
    logo: () => [t('Find logo'), () => go('artist', { name: item.artist, pick: 'logo' })],
    disco: () => [t('See discography'), () => go('artist', { name: item.artist, tab: 'disco' })],
  };
  const action = $derived(ACTIONS[item.kind]());

  async function fetchLyrics() {
    busy = true;
    try {
      const r = await post('/api/lyrics/fetch-album', { album: item.album });
      const n = r.synced + r.plain + r.instrumental;
      toast(n ? t('{n} songs got lyrics.', { n }) : t('LRCLIB has nothing new for this album.'));
      await loadDash();
      ondone?.();
    } catch (err) { fail(err); } finally { busy = false; }
  }
  async function fillFacts() {
    busy = true;
    try {
      await post('/api/artists/autofill', { facts: true, summary: false, logo: false, names: [item.artist] });
      toast(t('Asking MusicBrainz about {name}…', { name: item.artist }));
      setTimeout(async () => { await loadDash(); busy = false; ondone?.(); }, 4000);
    } catch (err) { fail(err); busy = false; }
  }
  function doSkip() {
    skip(item.id);
    onskip?.();
    toast(t('Skipped. It stays out of the queue until you bring it back.'), { label: t('Undo'), run: () => { skip(item.id, false); onskip?.(); } });
  }
  const img = $derived(item.isArtist ? (item.photo ? artistImg(item.artist, 160, app.stamp) : '') : coverUrl(item.first, big ? 600 : 120, item.cv));
</script>

{#if big}
  <article class="big">
    <Cover src={img} name={item.title} round={item.isArtist} radius="24px" class="bigcov" eager />
    <div class="info">
      <Chip tone={k.tone} icon={k.icon}>{k.label()}</Chip>
      <h2>{item.title}</h2>
      <p class="muted">{item.sub}</p>
      {#if item.detail}<p class="detail">{item.detail}</p>{/if}
    </div>
    <div class="acts">
      <Button size="l" onclick={action[1]} {busy} disabled={app.cfg.readOnly && ['lyrics', 'facts'].includes(item.kind)}>{action[0]}</Button>
      <Button size="l" variant="neutral" onclick={doSkip}>{t('Skip')}</Button>
    </div>
  </article>
{:else}
  <div class="item">
    <Cover src={img} name={item.title} size={48} round={item.isArtist} radius="12px" />
    <div class="t">
      <div class="n ellipsis">{item.title}</div>
      <div class="s ellipsis"><span class="kind {k.tone}">{k.label()}</span> · {item.detail || item.sub}</div>
    </div>
    <Button variant="tonal" size="s" onclick={action[1]} {busy} disabled={app.cfg.readOnly && ['lyrics', 'facts'].includes(item.kind)}>{action[0]}</Button>
    <IconButton icon="close" size={36} label={t('Skip')} onclick={doSkip} />
  </div>
{/if}

<style>
  .item { display: flex; align-items: center; gap: 14px; padding: 8px 8px 8px 10px; border-radius: 20px; min-width: 0; }
  .item:hover { background: color-mix(in srgb, var(--on) 4%, transparent); }
  .t { flex: 1; min-width: 0; }
  .n { font-weight: 600; }
  .s { font-size: 13px; color: var(--on-var); }
  .kind { font-weight: 600; }
  .kind.bad { color: var(--bad); }
  .kind.warn { color: var(--warn); }
  .big { display: flex; flex-direction: column; gap: 20px; background: var(--s-low); border-radius: 32px; padding: 20px; }
  .big :global(.bigcov) { width: 100%; max-width: 420px; align-self: center; }
  .info { display: flex; flex-direction: column; gap: 8px; align-items: flex-start; }
  .info h2 { font-size: 28px; }
  .detail { background: var(--s); border-radius: 16px; padding: 12px 14px; font-size: 14px; color: var(--on-var); align-self: stretch; }
  .acts { display: grid; grid-template-columns: 2fr 1fr; gap: 8px; }
</style>
