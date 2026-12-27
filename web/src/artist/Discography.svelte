<script>
  import { api, post } from '../lib/api.js';
  import { t, tn } from '../lib/i18n.js';
  import { href } from '../lib/router.svelte.js';
  import { app, fail, toast } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Chip from '../lib/ui/Chip.svelte';
  import Cover from '../lib/ui/Cover.svelte';
  import FilterChip from '../lib/ui/FilterChip.svelte';
  import Icon from '../lib/ui/Icon.svelte';
  import { coverUrl, enc } from '../lib/util.js';

  let { name, mbid = '' } = $props();
  let d = $state(null);
  let err = $state('');
  const KINDS = [
    ['studio', () => t('Studio albums'), (g) => g.type === 'Album' && !g.secondary.length],
    ['ep', () => t('EPs'), (g) => g.type === 'EP' && !g.secondary.length],
    ['single', () => t('Singles'), (g) => g.type === 'Single' && !g.secondary.length],
    ['live', () => t('Live'), (g) => g.secondary.includes('Live')],
    ['comp', () => t('Compilations'), (g) => g.secondary.includes('Compilation')],
    ['other', () => t('Other'), () => true],
  ];
  let on = $state(new Set(JSON.parse(localStorage.getItem('discoKinds') || '["studio","ep"]')));
  async function load() {
    d = null; err = '';
    try { d = await api(`/api/mb/discography?name=${enc(name)}&mbid=${enc(mbid)}`); } catch (e) { err = e.message; }
  }
  $effect(() => { name; load(); });
  const groups = $derived((d?.groups || []).map((g) => ({ ...g, kind: KINDS.find(([, , f]) => f(g))[0] })));
  const count = (k) => { const gs = groups.filter((g) => g.kind === k); return [gs.filter((g) => g.have).length, gs.length]; };
  const shown = $derived(groups.filter((g) => on.has(g.kind)));
  const studio = $derived(count('studio'));
  function toggle(k) {
    const s = new Set(on);
    if (s.has(k)) s.delete(k); else s.add(k);
    on = s;
    localStorage.setItem('discoKinds', JSON.stringify([...s]));
  }
  const local = (path) => app.albums.find((a) => a.path === path);
  let asked = $state({}); // release group -> 'busy' | 'done'
  async function want(g) {
    asked[g.id] = 'busy';
    try {
      const r = await post('/api/lidarr/album', { release_group: g.id, artist: d.mbid });
      asked[g.id] = 'done';
      toast(r.added ? t('{album} added to Lidarr.', { album: g.title }) : t('Lidarr is searching for {album}.', { album: g.title }));
    } catch (e) { delete asked[g.id]; fail(e); }
  }
</script>

<!-- icons: check download -->

<section class="card" id="disco">
  <div class="card-head">
    <h3>{t('Discography')}</h3>
    {#if d}
      {#if !studio[1]}<Chip>{t('MusicBrainz lists no studio albums')}</Chip>
      {:else if studio[0] === studio[1]}<Chip tone="ok" icon="check">{t('Complete studio discography')} · {studio[0]}/{studio[1]}</Chip>
      {:else}<Chip tone="warn">{tn(studio[1], 'Missing {m} of {n} studio album', 'Missing {m} of {n} studio albums', { m: studio[1] - studio[0] })}</Chip>{/if}
      <a href={d.url} target="_blank" rel="noopener" class="small">MusicBrainz ↗</a>
    {/if}
  </div>
  {#if err}
    <p class="err">{err}</p><Button variant="neutral" onclick={load}>{t('Try again')}</Button>
  {:else if !d}
    <p class="muted small">{t('Asking MusicBrainz…')}</p>
    <div class="dgrid">{#each [1, 2, 3, 4, 5, 6] as i (i)}<div class="skeleton" style="aspect-ratio:1"></div>{/each}</div>
  {:else}
    <div class="chips">
      {#each KINDS as [k, label] (k)}
        {const [h, n] = $derived(count(k))}
        {#if n}<FilterChip selected={on.has(k)} onclick={() => toggle(k)} count="{h}/{n}">{label()}</FilterChip>{/if}
      {/each}
    </div>
    <div class="dgrid">
      {#each shown as g (g.id)}
        {const al = $derived(g.have && local(g.have))}
        {#if al}
          <a class="dg" href={href('album', { path: g.have })} title={t('Open album')}>
            <Cover src={coverUrl(al.first, 240, al.cv)} name={g.title} radius="18px" />
            <span class="n ellipsis">{g.title}</span><span class="s">{g.year || '—'} · <span class="okc">{g.how === 'title' ? t('In library (by title)') : t('In library')}</span></span>
          </a>
        {:else}
          <div class="dg miss">
            <div class="mcov"><img src="https://coverartarchive.org/release-group/{g.id}/front-250" alt="" loading="lazy" onerror={(e) => e.currentTarget.remove()} /><Icon name="add" size={28} /></div>
            <span class="n ellipsis">{g.title}</span><span class="s">{g.year || '—'} · {t('Missing')}</span>
            {#if app.cfg.lidarr}
              <Button variant="neutral" size="s" icon={asked[g.id] === 'done' ? 'check' : 'download'} busy={asked[g.id] === 'busy'} disabled={asked[g.id] === 'done' || app.cfg.readOnly} onclick={() => want(g)}>
                {asked[g.id] === 'done' ? t('Asked') : t('Get with Lidarr')}</Button>
            {/if}
          </div>
        {/if}
      {:else}<p class="muted small">{t('Pick a type above.')}</p>{/each}
    </div>
    {#if d.unmatched.length}
      <p class="small muted foot">{t('In your library but not matched with MusicBrainz:')}
        {#each d.unmatched as a, i (a.path)}{i ? ', ' : ''}<a href={href('album', { path: a.path, tab: 'mb' })}>{a.album}</a>{/each}.
        {t('“Compare with MusicBrainz” on the album writes its IDs so it matches.')}</p>
    {/if}
  {/if}
</section>

<style>
  .chips { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }
  .dgrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 16px; }
  .dg { display: flex; flex-direction: column; gap: 2px; color: var(--on); text-decoration: none; min-width: 0; }
  .dg:hover { text-decoration: none; }
  .dg :global(.cov) { width: 100%; margin-bottom: 6px; }
  .n { font-size: 14px; font-weight: 600; }
  .s { font-size: 12px; color: var(--on-var); }
  .mcov { position: relative; aspect-ratio: 1; border-radius: 18px; border: 2px dashed var(--outline-var); display: flex; align-items: center; justify-content: center;
    color: var(--outline); overflow: hidden; margin-bottom: 6px; }
  .mcov img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; opacity: .35; filter: grayscale(1); }
  .miss .n { color: var(--on-var); }
  .foot { margin-top: 16px; }
</style>
