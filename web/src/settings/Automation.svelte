<script>
  import { api, post } from '../lib/api.js';
  import { t } from '../lib/i18n.js';
  import { app, fail, refresh, toast } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import Segmented from '../lib/ui/Segmented.svelte';
  import Switch from '../lib/ui/Switch.svelte';

  let { s = $bindable(), env, reload } = $props();
  let hook = $state('');
  let busy = $state('');
  let file;

  async function set(values, done) {
    try { s = await post('/api/settings', { values }); if (done) toast(done); return true; } catch (e) { fail(e); return false; }
  }
  async function saveHook() {
    if (await set({ webhook_url: hook }, t('Saved.'))) hook = '';
  }
  async function testHook() {
    busy = 'test';
    try { await post('/api/notify/test'); toast(t('Notification sent.')); } catch (e) { fail(e); } finally { busy = ''; }
  }
  async function restore() {
    const chosen = file.files[0];
    file.value = '';
    if (!chosen || !window.confirm(`${t('Restore this backup?')}\n\n${t('History, settings, genres and playlist options are replaced by the ones in the file. What is there now is saved first in the data folder. Passwords stay as they are.')}`)) return;
    busy = 'restore';
    try {
      await api('/api/backup/restore', { method: 'POST', body: chosen, headers: { 'Content-Type': 'application/zip' } });
      toast(t('Backup restored.'));
      await Promise.all([reload(), refresh()]);
    } catch (e) { fail(e); } finally { busy = ''; }
  }
</script>

<!-- icons: download upload schedule -->
<section id="auto" class="card">
  <h2>{t('Automation')}</h2>
  {#if s}
    <div class="setting"><label class="d" for="process-at"><b>{t('Process new arrivals every day')}</b>
      <span>{t('At the time of the server. Only albums that arrive from now on; anything unclear is left for you to check. Every change can be undone.')}</span></label>
      {#if s.process_at.locked}{@render env(s.process_at.env)}{/if}
      <input id="process-at" class="input time" type="time" value={s.process_at.value} disabled={s.process_at.locked || app.cfg.readOnly} onchange={(e) => set({ process_at: e.currentTarget.value }, t('Saved.'))} />
      {#if s.process_at.value && !s.process_at.locked}<Button variant="text" onclick={() => set({ process_at: '' }, t('Saved.'))}>{t('Off')}</Button>{/if}</div>
    <div class="setting"><div class="d"><b>{t('Also organize folders and file names')}</b><span>{t('With the template from Organize, after the tags are fixed.')}</span></div>
      {#if s.process_organize.locked}{@render env(s.process_organize.env)}{/if}
      <Switch checked={s.process_organize.value} label={t('Also organize folders and file names')} disabled={s.process_organize.locked || app.cfg.readOnly} onchange={(v) => set({ process_organize: v })} /></div>

    <div class="setting"><label class="d" for="hook"><b>{t('Notifications')}</b>
      <span>{t('A webhook told when music arrives and when the daily processing ends: ntfy, Discord, a Telegram bot (…/sendMessage?chat_id=…) or any server that takes JSON.')}</span></label>
      {#if s.webhook_url.locked}{@render env(s.webhook_url.env)}{/if}
      <input id="hook" class="input w" type="password" autocomplete="new-password" bind:value={hook} disabled={s.webhook_url.locked || app.cfg.readOnly} placeholder={s.webhook_url.value ? '••••••••' : 'https://ntfy.sh/…'} /></div>
    <div class="row end">
      {#if s.webhook_url.value && !s.webhook_url.locked}<Button variant="text" disabled={app.cfg.readOnly} onclick={() => set({ webhook_url: null }, t('Saved.'))}>{t('Disconnect')}</Button>{/if}
      <Button variant="neutral" busy={busy === 'test'} disabled={!s.webhook_url.value || app.cfg.readOnly} onclick={testHook}>{t('Send a test')}</Button>
      <Button disabled={!hook || app.cfg.readOnly} onclick={saveHook}>{t('Save')}</Button>
    </div>
    <div class="setting"><div class="d"><b>{t('Notification language')}</b></div>
      <Segmented label={t('Notification language')} value={s.webhook_lang.value} options={[{ value: 'en', label: 'English' }, { value: 'es', label: 'Español' }]} onchange={(v) => set({ webhook_lang: v })} /></div>
  {/if}

  <div class="setting"><div class="d"><b>{t('Backup')}</b>
    <span>{t('History with what undo needs, settings, genres and playlist options, in one zip. No passwords, and no music.')}</span></div>
    <Button variant="neutral" icon="download" href="/api/backup" download>{t('Download')}</Button>
    <Button variant="neutral" icon="upload" busy={busy === 'restore'} disabled={app.cfg.readOnly} onclick={() => file.click()}>{t('Restore')}</Button>
    <input bind:this={file} type="file" accept=".zip,application/zip" hidden onchange={restore} /></div>
</section>

<style>
  .time { width: 130px; flex: none; }
  .w { flex: 1 1 260px; max-width: 360px; }
  .end { justify-content: flex-end; padding-top: 8px; }
</style>
