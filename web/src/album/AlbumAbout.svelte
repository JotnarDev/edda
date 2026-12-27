<script>
  // What Skald shows under the album ("Did you know?" and the Wikipedia intro): see it, edit it, look it up again.
  import { onDestroy } from 'svelte';
  import { api, post } from '../lib/api.js';
  import { t } from '../lib/i18n.js';
  import { app, fail, toast } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Chip from '../lib/ui/Chip.svelte';

  let { ed } = $props();
  let facts = $state(null);
  let draft = $state({ fact: '', about: '', url: '' });
  let saving = $state(false);
  let err = $state('');
  let timer;
  onDestroy(() => clearTimeout(timer));

  const dirty = $derived(!!facts && (draft.fact !== facts.fact || draft.about !== facts.about || draft.url !== facts.url));

  function take(f) {
    const wasDirty = dirty;
    facts = f;
    if (!wasDirty) draft = { fact: f.fact, about: f.about, url: f.url };
    clearTimeout(timer);
    if (f.searching) timer = setTimeout(load, 4000); // MusicBrainz is slow (1 request a second): ask again shortly
  }
  async function load() {
    err = '';
    try { take(await api('/api/album/facts?path=' + encodeURIComponent(ed.data.path))); } catch (e) { err = e.message; }
  }
  $effect(() => { if (ed.data.path) { facts = null; load(); } });

  async function save() {
    saving = true;
    try {
      facts = null;
      take(await post('/api/album/facts', { path: ed.data.path, ...draft }));
      toast(t('Saved. Skald shows your text from now on.'));
    } catch (e) { fail(e); } finally { saving = false; }
  }
  async function again() {
    if (facts?.manual && !window.confirm(t('Replace your text with a new lookup on Wikipedia?'))) return;
    try { facts = null; take(await post('/api/album/facts/refresh', { path: ed.data.path })); } catch (e) { fail(e); }
  }
</script>

<section class="card">
  <div class="card-head">
    <h3>{t('About this album')}</h3>
    {#if facts?.searching}<Chip icon="travel_explore">{t('Looking it up…')}</Chip>
    {:else if facts?.manual}<Chip tone="primary" icon="edit">{t('Your text')}</Chip>
    {:else if facts?.about}<Chip tone="ok" icon="check">{t('From Wikipedia')}</Chip>
    {:else if facts?.failed}<Chip tone="warn" icon="error">{t('MusicBrainz or Wikipedia did not answer, trying again soon')}</Chip>
    {:else if facts}<Chip icon="info">{t('Nothing found on Wikipedia')}</Chip>{/if}
    <Button variant="text" size="s" icon="refresh" onclick={again} disabled={app.cfg.readOnly || facts?.searching}>{t('Look up again')}</Button>
  </div>

  {#if err}
    <p class="small muted">{err}</p>
  {:else if !facts}
    <div class="skeleton" style="height:120px"></div>
  {:else}
    <div class="stack">
      <label class="field"><span class="lab">{t('Did you know?')}</span>
        <textarea rows="2" maxlength="400" bind:value={draft.fact} class={{changed: draft.fact !== facts.fact}}
          placeholder={facts.ai ? t('One curious fact about the album, in a sentence.') : t('One curious fact about the album, in a sentence. (Set up an AI in Settings to have it written for you.)')}></textarea>
      </label>
      <label class="field"><span class="lab">{t('About')}</span>
        <textarea rows="7" maxlength="4000" bind:value={draft.about} class={{changed: draft.about !== facts.about}}
          placeholder={t('A few lines about the album: when and how it was made, what it is known for.')}></textarea>
      </label>
      <label class="field"><span class="lab">{t('Read more link')}</span>
        <input bind:value={draft.url} placeholder="https://en.wikipedia.org/wiki/…" class={{changed: draft.url !== facts.url}} />
      </label>
      {#if facts.aiFailed}<p class="small muted">{t('The AI was busy, so there is no fact yet. Edda asks again in a few minutes.')}</p>{/if}
      <div class="row">
        <Button icon="save" onclick={save} busy={saving} disabled={!dirty || app.cfg.readOnly}>{t('Save')}</Button>
        {#if dirty}<Button variant="text" onclick={() => (draft = { fact: facts.fact, about: facts.about, url: facts.url })}>{t('Discard')}</Button>{/if}
        {#if facts.url}<Button variant="text" icon="open_in_new" href={facts.url} target="_blank" rel="noopener">{t('Open the page')}</Button>{/if}
      </div>
      <p class="tiny muted">{t('Skald shows this under the album’s buttons: the fact first, the text when it is tapped. Your own text is never replaced by a lookup.')}</p>
    </div>
  {/if}
</section>
