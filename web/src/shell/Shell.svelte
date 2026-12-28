<script>
  import { onMount } from 'svelte';
  import { api, post } from '../lib/api.js';
  import { historyText } from '../lib/history.js';
  import { t, tServer } from '../lib/i18n.js';
  import { shortcut } from '../lib/keys.js';
  import { KOFI } from '../lib/links.js';
  import { queue, skipped } from '../lib/review.js';
  import { href, isDirty, route } from '../lib/router.svelte.js';
  import { app, fail, loadAlbums, loadDash, toast, undo } from '../lib/state.svelte.js';
  import Icon from '../lib/ui/Icon.svelte';
  import Button from '../lib/ui/Button.svelte';
  import IconButton from '../lib/ui/IconButton.svelte';
  import Logo from '../lib/ui/Logo.svelte';
  import Player from './Player.svelte';
  import Search from './Search.svelte';
  import Shortcuts from './Shortcuts.svelte';
  import { player } from '../lib/player.svelte.js';
  import Toasts from './Toasts.svelte';

  let { children } = $props();
  let helping = $state(false); // the list of keyboard shortcuts
  let searching = $state(false); // phone: the search field replaces the top bar

  const reviewCount = $derived.by(() => {
    const s = skipped();
    return queue(app.dash, app.cfg).filter((x) => !s.has(x.id)).length;
  });
  // Home is not in the menu: the logo goes there.
  const GROUPS = $derived([
    { label: t('Explore'), items: [
      { id: 'library', icon: 'library_music', label: t('Library'), match: ['album'] },
      { id: 'artists', icon: 'artist', label: t('Artists'), match: ['artist'] },
      { id: 'genres', icon: 'category', label: t('Genres') },
      { id: 'playlists', icon: 'queue_music', label: t('Playlists') },
    ] },
    { label: t('Tidy up'), items: [
      { id: 'review', icon: 'task_alt', label: t('To review'), badge: reviewCount, match: ['arrivals'] },
      { id: 'batch', icon: 'edit_note', label: t('Batch edit') },
      { id: 'organize', icon: 'drive_file_move', label: t('Organize') },
      { id: 'duplicates', icon: 'file_copy', label: t('Duplicates') },
      { id: 'lyrics', icon: 'lyrics', label: t('Lyrics') },
      { id: 'check', icon: 'health_and_safety', label: t('File check') },
    ] },
    { label: t('Control'), items: [
      { id: 'history', icon: 'history', label: t('History') },
      { id: 'settings', icon: 'settings', label: t('Settings') },
    ] },
  ]);
  const version = $derived(app.cfg.version + (app.cfg.build ? ' · ' + app.cfg.build : ''));
  const BOTTOM = ['library', 'artists', 'review'];
  const isOn = (n) => route.name === n.id || n.match?.includes(route.name);

  onMount(() => {
    loadAlbums().catch(() => {});
    loadDash().catch(() => {});
    // Albums copied into the music folder show up without reloading.
    const check = async () => {
      if (document.hidden) return;
      try {
        const before = app.when;
        const d = await api('/api/albums');
        if (d.ready && (d.when || 0) !== before) { app.albums = d.albums; app.when = d.when || 0; loadDash(); }
      } catch { /* offline for a moment */ }
    };
    const timer = setInterval(check, 60000);
    document.addEventListener('visibilitychange', check);
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange', check); };
  });

  async function rescan() {
    await post('/api/rescan');
    toast(t('Rescanning the library…'));
    setTimeout(() => { loadAlbums(); loadDash(); }, 2500);
  }
  async function logout() {
    await post('/api/logout');
    location.href = '/login.html';
  }
  $effect(() => { route.name; app.navOpen = false; searching = false; });

  let undoing = false;
  /** z: undo the most recent change, after saying which one it is. */
  async function key(e) {
    if (shortcut(e) !== 'z' || app.cfg.readOnly || undoing) return;
    e.preventDefault();
    if (isDirty()) { toast(t('Save or discard your changes first.')); return; }
    undoing = true;
    try {
      const last = (await api('/api/history')).find((h) => !h.undone);
      if (!last) toast(t('There is nothing to undo.'));
      else if (window.confirm(`${t('Restore the previous state of these files?')}\n\n${tServer(last.album)} · ${historyText(last)}`)) await undo(last.id);
    } catch (err) { fail(err); } finally { undoing = false; }
  }
</script>

<svelte:window onkeydown={key} />

<div class={['shell', {playing: player.file}]}>
  <!-- Navigation drawer: fixed on wide screens, modal on phones -->
  {#if app.navOpen}<button class="scrim" aria-label={t('Close menu')} onclick={() => (app.navOpen = false)}></button>{/if}
  <nav class={['drawer', {open: app.navOpen}]} aria-label={t('Main')}>
    <div class="brand">
      <a href="#/" class="home" title={t('Home')} aria-label={t('Home')} aria-current={route.name === 'home' ? 'page' : undefined}><Logo height={30} /></a>
      {#if app.cfg.version}<a class="ver" href={href('settings', { s: 'about' })} title={t('Version {v}', { v: version })}>{version}</a>{/if}
    </div>
    <div class="items">
      {#each GROUPS as g (g.label)}
        <div class="group" role="group" aria-label={g.label}>
          <div class="glabel" aria-hidden="true">{g.label}</div>
          {#each g.items as n (n.id)}
            <a class={['nav', {on: isOn(n)}]} href={href(n.id)} aria-current={isOn(n) ? 'page' : undefined}>
              <Icon name={n.icon} fill={isOn(n)} />
              <span class="grow">{n.label}</span>
              {#if n.badge}<span class="count">{n.badge > 999 ? '999+' : n.badge}</span>{/if}
            </a>
          {/each}
        </div>
      {/each}
    </div>
    <div class="foot">
      <a class="nav" href={KOFI} target="_blank" rel="noopener noreferrer"><Icon name="favorite" /><span class="grow ellipsis">{t('Support Edda on Ko-fi')}</span></a>
    </div>
  </nav>

  <div class="main-col">
    <header class={['top', {searching}]}>
      <IconButton icon="menu" label={t('Menu')} class="only-phone" onclick={() => (app.navOpen = true)} />
      <a href="#/" class="only-phone phone-logo" aria-label={t('Home')}><Logo height={24} /></a>
      <div class={['search-wrap', {show: searching}]}>
        {#if searching}<IconButton icon="arrow_back" label={t('Close search')} class="only-phone" onclick={() => (searching = false)} />{/if}
        <Search autofocus={searching} onpick={() => (searching = false)} />
      </div>
      <span class="grow"></span>
      <IconButton icon="search" label={t('Search')} class="only-phone" onclick={() => (searching = true)} />
      {#if app.cfg.readOnly}<span class="ro" title={t('Edda is in read-only mode')}><Icon name="lock" size={16} />{t('Read-only')}</span>{/if}
      <IconButton icon="refresh" class="only-phone" label={t('Rescan the library')} onclick={rescan} />
      <IconButton icon="wand_stars" class="only-phone" label={t("Fill in automatically")} onclick={() => (app.autofillOpen = true)} />
      <span class="wide">
        <Button variant="neutral" icon="refresh" title={t('Rescan the library')} onclick={rescan}><span class="lbl">{t('Rescan')}</span></Button>
        <Button variant="tonal" icon="wand_stars" onclick={() => (app.autofillOpen = true)}>{t('Fill in automatically')}</Button>
        <Button variant="neutral" title={t('Keyboard shortcuts')} onclick={() => (helping = true)}>?<span class="lbl">{t('Shortcuts')}</span></Button>
      </span>
      {#if app.me.auth === 'password'}<IconButton icon="logout" label={t('Log out')} onclick={logout} />{/if}
    </header>
    <main>{@render children?.()}</main>
  </div>

  <!-- Phone: bottom navigation bar -->
  <nav class="bottom" aria-label={t('Main')}>
    {#each BOTTOM.map((id) => GROUPS.flatMap((g) => g.items).find((n) => n.id === id)) as n (n.id)}
      <a href={href(n.id)} class={{on: isOn(n)}} aria-current={isOn(n) ? 'page' : undefined}>
        <span class="pill"><Icon name={n.icon} fill={isOn(n)} />{#if n.badge}<span class="dot">{n.badge > 99 ? '99+' : n.badge}</span>{/if}</span>
        <span>{n.label}</span>
      </a>
    {/each}
    <button type="button" onclick={() => (app.navOpen = true)} class={{on: !['home', 'library', 'album', 'review', 'arrivals', 'artists', 'artist'].includes(route.name)}}>
      <span class="pill"><Icon name="menu" /></span><span>{t('More')}</span>
    </button>
  </nav>
  <Player />
  <Shortcuts bind:open={helping} />
  <Toasts />
</div>

<style>
  .shell { min-height: 100vh; display: flex; --nav-offset: var(--nav-w); }
  .shell.playing { --player-h: 64px; }
  .shell.playing main { padding-bottom: var(--player-h); }
  .shell.playing .drawer { padding-bottom: 16px; }
  .drawer { position: fixed; inset: 0 auto 0 0; width: var(--nav-w); display: flex; flex-direction: column; gap: 8px; padding: 20px 12px 16px;
    background: var(--bg); z-index: 50; }
  .brand { display: flex; align-items: center; gap: 10px; min-height: 52px; padding: 0 16px; margin-bottom: 12px; }
  .brand a { color: var(--on); display: flex; }
  .brand .ver { font: 600 11px ui-monospace, monospace; color: var(--on-var); background: var(--s-high); padding: 3px 8px; border-radius: 8px; white-space: nowrap; }
  /* The logo and the foot stay put; only the options scroll. */
  .items { display: flex; flex-direction: column; gap: 2px; flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain; }
  .brand, .group, .foot { flex: none; }
  .brand .home { padding: 6px 8px; margin: -6px -8px; border-radius: var(--r-s); }
  .brand .home:hover { background: color-mix(in srgb, var(--on) 6%, transparent); }
  .group { display: flex; flex-direction: column; gap: 2px; }
  .glabel { font-size: 11px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--outline); padding: 12px 16px 4px; }
  .group:first-child .glabel { padding-top: 0; }
  .nav { display: flex; align-items: center; gap: 14px; height: 52px; padding: 0 16px; border-radius: var(--r-full); color: var(--on-var);
    font-weight: 600; font-size: 15px; text-decoration: none; transition: background .2s var(--ease); }
  .nav:hover { background: color-mix(in srgb, var(--on) 6%, transparent); text-decoration: none; }
  .nav.on { background: var(--primary-c); color: var(--on-primary-c); }
  .count { min-width: 26px; height: 24px; padding: 0 8px; border-radius: 12px; background: var(--primary); color: var(--on-primary); font-size: 12px; font-weight: 700;
    display: flex; align-items: center; justify-content: center; }
  .nav.on .count { background: var(--on-primary-c); color: var(--primary-c); }
  .foot { display: flex; flex-direction: column; gap: 8px; padding-top: 16px; }

  .main-col { flex: 1; min-width: 0; margin-left: var(--nav-w); display: flex; flex-direction: column; }
  .top { position: sticky; top: 0; z-index: 20; display: flex; align-items: center; gap: 8px; height: var(--top-h); padding: 0 24px 0 32px;
    background: color-mix(in srgb, var(--bg) 88%, transparent); backdrop-filter: blur(12px); }
  .search-wrap { flex: 1 1 560px; max-width: 560px; display: flex; align-items: center; gap: 4px; min-width: 0; }
  .ro { display: inline-flex; align-items: center; gap: 6px; height: 32px; padding: 0 12px; border-radius: 16px; background: var(--warn-c); color: var(--warn); font-size: 13px; font-weight: 600; }
  .wide { display: flex; gap: 8px; }
  @media (max-width: 1100px) { .lbl { display: none; } }
  main { flex: 1; min-width: 0; }
  .top :global(.only-phone), .phone-logo { display: none; }
  .bottom, .scrim { display: none; }

  @media (max-width: 1100px) { .shell { --nav-w: 248px; } }
  /* A laptop screen: lower rows, so that every option shows without scrolling. */
  @media (min-width: 841px) and (max-height: 1000px) {
    .nav { height: 40px; }
  }
  @media (min-width: 841px) and (max-height: 800px) {
    .drawer { padding-block: 10px; }
    .brand { min-height: 44px; margin-bottom: 0; }
    .nav { height: 36px; }
    .glabel { padding: 8px 16px 2px; }
    .foot { padding-top: 4px; }
  }
  /* Too short for fixed parts (a phone on its side): the whole menu scrolls. */
  @media (max-height: 560px) {
    .drawer { overflow-y: auto; }
    .items { flex: none; overflow: visible; }
  }
  @media (max-width: 840px) {
    .shell { --nav-offset: 0px; }
    .drawer { transform: translateX(-105%); transition: transform .3s var(--ease); width: min(320px, 86vw); background: var(--s-low);
      border-radius: 0 28px 28px 0; box-shadow: var(--shadow); padding-top: max(20px, env(safe-area-inset-top)); }
    .drawer.open { transform: none; }
    /* lower rows, so that the whole menu, Settings included, shows on a phone */
    .drawer .nav { height: 44px; }
    .drawer .brand { margin-bottom: 0; }
    .drawer .glabel { padding-top: 8px; }
    .drawer .foot { padding-top: 0; }
    .scrim { display: block; position: fixed; inset: 0; z-index: 45; background: var(--scrim); border: 0; animation: fade .2s; }
    @keyframes fade { from { opacity: 0; } }
    .main-col { margin-left: 0; }
    .top { height: 64px; padding: env(safe-area-inset-top) 8px 0; gap: 4px; }
    .top :global(.only-phone) { display: inline-flex; }
    .phone-logo { display: flex; align-items: center; color: var(--on); padding: 0 4px; }
    .wide { display: none; }
    .search-wrap { display: none; }
    .search-wrap.show { display: flex; position: absolute; inset: env(safe-area-inset-top) 8px 0 4px; max-width: none; background: var(--bg); z-index: 2; }
    .ro { display: none; }
    .bottom { display: flex; position: fixed; inset: auto 0 0 0; z-index: 40; height: calc(80px + env(safe-area-inset-bottom)); padding-bottom: env(safe-area-inset-bottom);
      background: var(--s); justify-content: space-around; }
    .bottom a, .bottom button { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; color: var(--on-var);
      font-size: 12px; font-weight: 600; text-decoration: none; border: 0; background: transparent; min-width: 0; }
    .pill { position: relative; width: 64px; height: 32px; border-radius: 16px; display: flex; align-items: center; justify-content: center; transition: background .2s var(--ease); }
    .bottom .on { color: var(--on); }
    .bottom .on .pill { background: var(--primary-c); color: var(--on-primary-c); }
    .dot { position: absolute; top: -2px; left: 38px; min-width: 18px; height: 18px; padding: 0 4px; border-radius: 9px; background: var(--primary); color: var(--on-primary);
      font-size: 10px; font-weight: 700; display: flex; align-items: center; justify-content: center; }
  }
</style>
