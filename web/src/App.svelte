<script>
  import { t } from './lib/i18n.js';
  import { href, route } from './lib/router.svelte.js';
  import Button from './lib/ui/Button.svelte';
  import Empty from './lib/ui/Empty.svelte';
  import Album from './screens/Album.svelte';
  import Arrivals from './screens/Arrivals.svelte';
  import Batch from './screens/Batch.svelte';
  import Duplicates from './screens/Duplicates.svelte';
  import Artist from './screens/Artist.svelte';
  import Artists from './screens/Artists.svelte';
  import Genres from './screens/Genres.svelte';
  import History from './screens/History.svelte';
  import Home from './screens/Home.svelte';
  import Library from './screens/Library.svelte';
  import Lyrics from './screens/Lyrics.svelte';
  import Organize from './screens/Organize.svelte';
  import Playlists from './screens/Playlists.svelte';
  import Review from './screens/Review.svelte';
  import Settings from './screens/Settings.svelte';
  import Check from './screens/Check.svelte';
  import Autofill from './shell/Autofill.svelte';
  import Shell from './shell/Shell.svelte';

  const SCREENS = { home: Home, arrivals: Arrivals, library: Library, album: Album, artists: Artists, artist: Artist, review: Review, lyrics: Lyrics,
    genres: Genres, playlists: Playlists, batch: Batch, organize: Organize, duplicates: Duplicates, check: Check, history: History, settings: Settings };
  const TITLES = { home: 'Home', arrivals: 'New arrivals', library: 'Library', artists: 'Artists', review: 'To review', lyrics: 'Lyrics', genres: 'Genres', playlists: 'Playlists', batch: 'Batch edit', organize: 'Organize', duplicates: 'Duplicates', check: 'File check', history: 'History', settings: 'Settings' };
  const Screen = $derived(SCREENS[route.name]);
  $effect(() => {
    const name = route.name === 'album' ? route.params.path?.split('/').pop() : route.name === 'artist' ? route.params.name : TITLES[route.name] && t(TITLES[route.name]);
    document.title = name ? `${name} · Edda` : 'Edda';
  });
</script>

<Shell>
  {#if Screen}
    <Screen />
  {:else}
    <div class="page"><Empty icon="explore_off" title={t('This page does not exist')}><Button href={href('home')}>{t('Go home')}</Button></Empty></div>
  {/if}
</Shell>
<Autofill />
