<script>
  import Cover from '../lib/ui/Cover.svelte';
  import Icon from '../lib/ui/Icon.svelte';
  import { t, tn } from '../lib/i18n.js';
  import { shortcut } from '../lib/keys.js';
  import { go } from '../lib/router.svelte.js';
  import { app } from '../lib/state.svelte.js';
  import { artistImg, coverUrl } from '../lib/util.js';

  let { autofocus = false, onpick = undefined } = $props();
  let q = $state('');
  let open = $state(false);
  let active = $state(0);
  let input = $state();

  const norm = (s) => String(s || '').normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
  const results = $derived.by(() => {
    const s = norm(q.trim());
    if (!s) return [];
    const artists = [...new Set(app.albums.map((a) => a.artist).filter(Boolean))].filter((n) => norm(n).includes(s)).slice(0, 4)
      .map((n) => ({ kind: 'artist', name: n, sub: tn(app.albums.filter((a) => a.artist === n).length, '{n} album', '{n} albums') }));
    const albums = app.albums.filter((a) => norm(`${a.album} ${a.albumartist} ${a.artist} ${a.folder}`).includes(s)).slice(0, 7)
      .map((a) => ({ kind: 'album', name: a.album, sub: `${a.albumartist || a.artist}${a.date ? ' · ' + a.date : ''}`, a }));
    return [...artists, ...albums];
  });
  $effect(() => { q; active = 0; });

  function pick(r) {
    if (!r) { go('library', { q }); } else if (r.kind === 'artist') go('artist', { name: r.name }); else go('album', { path: r.a.path });
    q = ''; open = false; input?.blur(); onpick?.();
  }
  function key(e) {
    if (e.key === 'ArrowDown') { e.preventDefault(); active = Math.min(active + 1, results.length - 1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); active = Math.max(active - 1, 0); }
    else if (e.key === 'Enter') { e.preventDefault(); pick(results[active]); }
    else if (e.key === 'Escape') { q = ''; input.blur(); }
  }
  function global(e) {
    const combo = (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k';
    if (!combo && shortcut(e) !== '/') return;
    if (!combo && !input?.offsetParent) return; // on a phone the field is hidden until the search button
    e.preventDefault(); input?.focus(); input?.select();
  }
  $effect(() => { if (autofocus) input?.focus(); });
</script>

<svelte:window onkeydown={global} />

<div class={['search', {open: open && q}]}>
  <label class="box">
    <Icon name="search" size={22} />
    <input bind:this={input} bind:value={q} type="search" placeholder={t('Search albums and artists')} aria-label={t('Search albums and artists')}
      role="combobox" aria-expanded={open && results.length > 0} aria-controls="search-results" aria-autocomplete="list"
      onfocus={() => (open = true)} onblur={() => setTimeout(() => (open = false), 150)} onkeydown={key} />
    <kbd>Ctrl K</kbd>
  </label>
  {#if open && q.trim()}
    <div class="pop" id="search-results" role="listbox">
      {#each results as r, i (r.kind + (r.a?.path || r.name))}
        <button type="button" role="option" aria-selected={i === active} class={['li', {sel: i === active}]} onmousedown={(e) => e.preventDefault()} onclick={() => pick(r)}>
          {#if r.kind === 'artist'}<Cover src={artistImg(r.name, 96, app.stamp)} name={r.name} size={40} round />
          {:else}<Cover src={coverUrl(r.a.first, 96, r.a.cv)} name={r.name} size={40} radius="10px" />{/if}
          <span class="t"><span class="n">{r.name}</span><span class="s">{r.kind === 'artist' ? t('Artist') + ' · ' : ''}{r.sub}</span></span>
        </button>
      {:else}
        <p class="muted none">{t('Nothing matches.')}</p>
      {/each}
      {#if results.length}<button type="button" class="all" onmousedown={(e) => e.preventDefault()} onclick={() => pick(null)}>{t('See every result in the library')}</button>{/if}
    </div>
  {/if}
</div>

<style>
  .search { position: relative; flex: 1 1 auto; max-width: 560px; min-width: 0; }
  .box { display: flex; align-items: center; gap: 12px; height: 52px; padding: 0 12px 0 18px; border-radius: var(--r-full); background: var(--s);
    color: var(--on-var); transition: background .2s, border-radius .2s; }
  .box:focus-within { background: var(--s-high); }
  .open .box { border-radius: 26px 26px 0 0; background: var(--s-high); }
  input { flex: 1; min-width: 0; height: 100%; background: transparent; border: 0; outline: 0; color: var(--on); font-size: 15px; }
  input::placeholder { color: var(--on-var); }
  input::-webkit-search-cancel-button { display: none; }
  kbd { font: 600 11px var(--font); padding: 4px 8px; border-radius: 8px; background: var(--s-highest); color: var(--on-var); }
  .pop { position: absolute; left: 0; right: 0; top: 52px; z-index: 40; background: var(--s-high); border-radius: 0 0 26px 26px; padding: 6px 8px 10px;
    box-shadow: var(--shadow); max-height: 70vh; overflow: auto; }
  .none { padding: 12px 14px; }
  .all { display: block; width: 100%; text-align: left; border: 0; background: transparent; color: var(--primary-text); padding: 10px 14px; border-radius: 14px; font-weight: 600; }
  .all:hover { background: color-mix(in srgb, var(--on) 6%, transparent); }
  @media (pointer: coarse) { kbd { display: none; } }
  @media (max-width: 840px) { kbd { display: none; } .box { height: 48px; } .pop { top: 48px; } }
</style>
