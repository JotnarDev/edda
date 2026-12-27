<script>
  // Jellyfin, Plex and Lidarr: an address and a key each.
  import { api, post } from '../lib/api.js';
  import { t } from '../lib/i18n.js';
  import { app, fail, toast } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Icon from '../lib/ui/Icon.svelte';

  let { s = $bindable(), env } = $props();
  const SERVERS = $derived([
    { id: 'jellyfin', name: 'Jellyfin', icon: 'queue_music', key: 'jellyfin_key', keyLabel: t('API key'), example: 'http://jellyfin:8096',
      text: t('Rescans after Edda changes your music.') },
    { id: 'plex', name: 'Plex', icon: 'queue_music', key: 'plex_token', keyLabel: t('Token'), example: 'http://plex:32400',
      text: t('Rescans its music libraries after Edda changes your music.') },
    { id: 'lidarr', name: 'Lidarr', icon: 'download', key: 'lidarr_key', keyLabel: t('API key'), example: 'http://lidarr:8686',
      text: t('Ask for a missing album from an artist’s discography. Lidarr monitors that album only and searches for it.') },
  ]);
  let form = $state({});
  let status = $state({});
  let busy = $state('');

  async function save(v, forget = false) {
    busy = v.id; status[v.id] = null;
    const url = `${v.id}_url`, f = form[v.id] || {};
    try {
      const values = {};
      if (forget) Object.assign(values, { [url]: null, [v.key]: null });
      else {
        if (!s[url].locked) values[url] = f.url ?? s[url].value;
        if (!s[v.key].locked && f.key) values[v.key] = f.key;
      }
      s = await post('/api/settings', { values });
      form[v.id] = {};
      app.cfg = await api('/api/config');
      if (forget) toast(t('Disconnected.'));
      else if (s[url].value && s[v.key].value) await test(v);
      else toast(t('Saved.'));
    } catch (e) { fail(e); } finally { busy = ''; }
  }
  async function test(v) {
    busy = v.id;
    try {
      const r = await api(`/api/servers/${v.id}/test`);
      status[v.id] = { ok: v.id === 'plex' ? t('Connected · {n} music libraries', { n: r.detail }) : t('Connected · version {v}', { v: r.detail }) };
    } catch (e) { status[v.id] = { error: e.message }; } finally { busy = ''; }
  }
  const set = (id, k, value) => (form[id] = { ...form[id], [k]: value });
  const changed = (v) => (form[v.id]?.url !== undefined && form[v.id].url !== s[`${v.id}_url`].value) || !!form[v.id]?.key;
</script>

<!-- icons: queue_music download -->
{#each SERVERS as v (v.id)}
  {const url = $derived(s?.[`${v.id}_url`])}
  {const key = $derived(s?.[v.key])}
  <div class="card">
    <div class="apphead">
      <span class="tile"><Icon name={v.icon} /></span>
      <div class="grow"><h3>{v.name}</h3>
        <span class={['small', {okc: status[v.id]?.ok, err: status[v.id]?.error}]}>{status[v.id]?.ok || status[v.id]?.error || (url?.value && key?.value ? t('Set up') : t('Not connected'))}</span></div>
      <Button variant="neutral" busy={busy === v.id} disabled={!(url?.value && key?.value)} onclick={() => test(v)}>{t('Test connection')}</Button>
    </div>
    <p class="small muted intro">{v.text}</p>
    {#if s}
      <div class="setting"><label class="d" for="{v.id}-url"><b>{t('Address')}</b><span>{t('As Edda reaches it, e.g. {url}', { url: v.example })}</span></label>
        {#if url.locked}{@render env(url.env)}{/if}
        <input id="{v.id}-url" class="input w" value={form[v.id]?.url ?? url.value} oninput={(e) => set(v.id, 'url', e.currentTarget.value)} disabled={url.locked || app.cfg.readOnly} placeholder={v.example} /></div>
      <div class="setting"><label class="d" for="{v.id}-key"><b>{v.keyLabel}</b><span>{key.value ? t('Saved. Leave empty to keep it.') : t('Saved in Edda’s data folder, readable only by Edda.')}</span></label>
        {#if key.locked}{@render env(key.env)}{/if}
        <input id="{v.id}-key" class="input w" type="password" value={form[v.id]?.key ?? ''} oninput={(e) => set(v.id, 'key', e.currentTarget.value)} disabled={key.locked || app.cfg.readOnly} autocomplete="new-password" placeholder={key.value ? '••••••••' : ''} /></div>
      <div class="row end">
        {#if (url.value && !url.locked) || (key.value && !key.locked)}<Button variant="text" disabled={app.cfg.readOnly} onclick={() => save(v, true)}>{t('Disconnect')}</Button>{/if}
        <Button busy={busy === v.id} disabled={!changed(v) || app.cfg.readOnly} onclick={() => save(v)}>{t('Save')}</Button>
      </div>
    {/if}
  </div>
{/each}

<style>
  .apphead { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
  .tile { width: 48px; height: 48px; border-radius: 16px; background: var(--s-high); color: var(--on); display: flex; align-items: center; justify-content: center; flex: none; }
  .intro { margin: 12px 0 4px; }
  .w { flex: 1 1 260px; max-width: 360px; }
  .end { justify-content: flex-end; padding-top: 8px; }
</style>
