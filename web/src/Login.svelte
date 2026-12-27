<script>
  import { api } from './lib/api.js';
  import { lang, LANGS, setLang, t } from './lib/i18n.js';
  import Button from './lib/ui/Button.svelte';
  import Logo from './lib/ui/Logo.svelte';

  let username = $state('');
  let password = $state('');
  let err = $state('');
  let busy = $state(false);
  let proxy = $state(false); // the reverse proxy logs people in, but no name arrived

  $effect(() => {
    api('/api/me').then((me) => { if (me.user) location.href = '/'; else proxy = me.auth === 'proxy'; }).catch(() => {});
  });
  async function submit(e) {
    e.preventDefault();
    busy = true; err = '';
    try {
      await api('/api/login', { method: 'POST', body: JSON.stringify({ username, password }) });
      location.href = '/';
    } catch (e2) { err = e2.message; busy = false; }
  }
</script>

<main class="wrap">
  <form class="card box" onsubmit={submit}>
    <div class="brand"><Logo variant="tile" height={56} /><Logo height={34} /></div>
    <h1>{t('Log in')}</h1>
    <p class="muted">{t('Your music library, tidy and complete.')}</p>
    {#if proxy}
      <p class="err small" role="alert">{t('Your reverse proxy logs people in, but no user name arrived. Open Edda through the proxy, and check EDDA_TRUSTED_PROXIES and EDDA_PROXY_HEADER.')}</p>
    {:else}
      <label class="field"><span>{t('User')}</span><input bind:value={username} autocomplete="username" required /></label>
      <label class="field"><span>{t('Password')}</span><input type="password" bind:value={password} autocomplete="current-password" required /></label>
      {#if err}<p class="err small" role="alert">{err}</p>{/if}
      <Button type="submit" size="l" {busy}>{t('Log in')}</Button>
      <p class="tiny muted hint">{t('The first password is in the server log (docker logs edda). Change it with: docker exec -it edda python -m edda.auth passwd')}</p>
    {/if}
    <div class="langs">
      {#each Object.entries(LANGS) as [k, v] (k)}<button type="button" class={{on: k === lang}} onclick={() => setLang(k)}>{v}</button>{/each}
    </div>
  </form>
</main>

<style>
  .wrap { min-height: 100dvh; display: flex; align-items: center; justify-content: center; padding: 24px;
    background: radial-gradient(1200px 600px at 10% -10%, var(--primary-c), transparent 60%), var(--bg); }
  .box { width: min(420px, 100%); display: flex; flex-direction: column; gap: 16px; padding: 32px; }
  .brand { display: flex; align-items: center; gap: 16px; color: var(--on); margin-bottom: 8px; }
  h1 { font-size: 32px; }
  .hint { margin-top: 4px; }
  .langs { display: flex; gap: 4px; justify-content: center; }
  .langs button { border: 0; background: transparent; color: var(--on-var); padding: 6px 12px; border-radius: 14px; font-size: 13px; }
  .langs button.on { background: var(--s-high); color: var(--on); }
</style>
