<script>
  import { checksOf } from '../lib/review.js';
  import { api, post } from '../lib/api.js';
  import { lang, LANGS, lname, setLang, t } from '../lib/i18n.js';
  import { route } from '../lib/router.svelte.js';
  import { app, fail, toast, loadDash } from '../lib/state.svelte.js';
  import Button from '../lib/ui/Button.svelte';
  import { KOFI } from '../lib/links.js';
  import Chip from '../lib/ui/Chip.svelte';
  import Icon from '../lib/ui/Icon.svelte';
  import Segmented from '../lib/ui/Segmented.svelte';
  import FilterChip from '../lib/ui/FilterChip.svelte';
  import Switch from '../lib/ui/Switch.svelte';
  import Automation from '../settings/Automation.svelte';
  import Servers from '../settings/Servers.svelte';

  let s = $state(null); // /api/settings
  let form = $state({ navidrome_url: '', navidrome_user: '', navidrome_password: '' });
  let status = $state(null);
  let testing = $state(false), saving = $state(false);
  let theme = $state(localStorage.getItem('theme') || 'system');
  let uiLang = $state(lang);

  async function load() {
    s = await api('/api/settings');
    form = { navidrome_url: s.navidrome_url.value, navidrome_user: s.navidrome_user.value, navidrome_password: '' };
    if (app.cfg.navidrome) test();
  }
  $effect(() => { load().catch(fail); });
  $effect(() => {
    if (route.params.s) setTimeout(() => document.getElementById(route.params.s)?.scrollIntoView({ behavior: 'smooth' }), 100);
  });
  async function test() {
    testing = true;
    try { status = await api('/api/navidrome/status'); } catch (e) { status = { error: e.message }; } finally { testing = false; }
  }
  async function saveNavidrome() {
    saving = true;
    try {
      const values = {};
      for (const k of ['navidrome_url', 'navidrome_user', 'navidrome_password']) if (!s[k].locked && (k !== 'navidrome_password' || form[k])) values[k] = form[k];
      s = await post('/api/settings', { values });
      form.navidrome_password = '';
      app.cfg = await api('/api/config');
      await test();
      toast(status?.connected ? t('Connected to Navidrome {v}.', { v: status.version }) : t('Saved.'));
    } catch (e) { fail(e); } finally { saving = false; }
  }
  async function toggle(key, v) {
    try { s = await post('/api/settings', { values: { [key]: v } }); } catch (e) { fail(e); }
  }
  const checks = $derived(checksOf(app.dash));
  const HEALTH = $derived([['cover', t('Cover')], ['mb', t('MusicBrainz match')], ['genre', t('Genre')], ['tags', t('Tags without problems')], ['lyrics', t('Lyrics')],
    ['synced', t('Lyrics must be synchronized')], ['photo', t('Artist photo')], ['summary', t('Artist biography')], ['facts', t('Artist facts')],
    ...(app.cfg.skald ? [['logo', t('Artist logo')]] : [])]);
  async function toggleCheck(k) {
    const next = checks.includes(k) ? checks.filter((x) => x !== k) : [...checks, k];
    await toggle('health_checks', next.join(',') || 'none');
    await loadDash();
  }
  function setTheme(v) {
    localStorage.setItem('theme', v);
    document.documentElement.dataset.theme = v;
  }
  const ndChanged = $derived(s && (form.navidrome_url !== s.navidrome_url.value || form.navidrome_user !== s.navidrome_user.value || !!form.navidrome_password));
  // the server asks for the password again before the saved one goes to another address or user
  const trim = (u) => (u || '').trim().replace(/\/+$/, '');
  const needPassword = $derived(!!(s && s.navidrome_password.value && trim(form.navidrome_url) && !form.navidrome_password
    && (trim(form.navidrome_url) !== trim(s.navidrome_url.value) || form.navidrome_user.trim() !== s.navidrome_user.value)));
  async function endSessions() {
    try { await post('/api/sessions/end-all'); location.href = '/login.html'; } catch (e) { fail(e); }
  }
  // How Edda is protected. HTTPS is what this browser sees; this same computer needs none.
  const secure = location.protocol === 'https:' || ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname);
  const skaldState = $derived(!app.cfg.skald ? ['neutral', t('Off')]
    : app.cfg.apiToken || app.me.auth === 'none' ? ['ok', t('Can connect')] : ['warn', t('Needs the API token')]);
  // icons: hub wand_stars translate palette shield_person info
  const SECTIONS = $derived([['apps', 'hub', t('Connected apps')], ['auto', 'schedule', t('Automation')], ['ai', 'wand_stars', t('AI')], ['lyrics', 'translate', t('Lyrics')], ['ui', 'palette', t('Interface')], ['access', 'shield_person', t('Access')], ['about', 'info', t('About')]]);
</script>

{#snippet env(name)}<span class="env" title={t('Set in the environment (compose file): change it there and restart Edda.')}><Icon name="lock" size={14} />{name}</span>{/snippet}

<div class="page">
  <header class="page-head"><div class="grow"><h1>{t('Settings')}</h1></div></header>
  <div class="layout">
    <nav class="side" aria-label={t('Settings sections')}>
      {#each SECTIONS as [id, icon, label] (id)}<a href="#/settings?s={id}" class="sn" onclick={(e) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' }); }}><Icon name={icon} />{label}</a>{/each}
    </nav>
    <div class="content">
      <section id="apps" class="stack">
        <h2>{t('Connected apps')}</h2>
        <div class="card">
          <div class="apphead">
            <span class="tile"><Icon name="dns" /></span>
            <div class="grow"><h3>Navidrome</h3>
              <span class={['small', {okc: status?.connected, err: status?.error}]}>
                {status?.connected ? t('Connected · version {v}', { v: status.version }) : status?.error ? status.error : app.cfg.navidrome ? t('Checking…') : t('Not connected')}</span></div>
            <Button variant="neutral" onclick={test} busy={testing} disabled={!app.cfg.navidrome}>{t('Test connection')}</Button>
          </div>
          <p class="small muted intro">{t('With Navidrome connected, Edda asks it to rescan right after each save and can manage its playlists. Use a Navidrome user with admin rights so the rescan is allowed.')}</p>
          {#if s}
            <div class="setting"><label class="d" for="nd-url"><b>{t('Address')}</b><span>{t('As Edda reaches it, e.g. http://navidrome:4533')}</span></label>
              {#if s.navidrome_url.locked}{@render env(s.navidrome_url.env)}{/if}
              <input id="nd-url" class="input w" bind:value={form.navidrome_url} disabled={s.navidrome_url.locked || app.cfg.readOnly} placeholder="http://navidrome:4533" /></div>
            <div class="setting"><label class="d" for="nd-user"><b>{t('User')}</b></label>
              {#if s.navidrome_user.locked}{@render env(s.navidrome_user.env)}{/if}
              <input id="nd-user" class="input w" bind:value={form.navidrome_user} disabled={s.navidrome_user.locked || app.cfg.readOnly} autocomplete="off" /></div>
            <div class="setting"><label class="d" for="nd-pass"><b>{t('Password')}</b><span>{s.navidrome_password.value ? t('Saved. Leave empty to keep it.') : t('Saved in Edda’s data folder, readable only by Edda.')}</span></label>
              {#if s.navidrome_password.locked}{@render env(s.navidrome_password.env)}{/if}
              <input id="nd-pass" class="input w" type="password" bind:value={form.navidrome_password} disabled={s.navidrome_password.locked || app.cfg.readOnly} autocomplete="new-password" placeholder={s.navidrome_password.value ? '••••••••' : ''} /></div>
            {#if needPassword}
              <p class="small err" role="alert">{s.navidrome_password.locked ? t('The password comes from NAVIDROME_PASSWORD: set the address and user there too.') : t('Enter the password again: the saved one is not sent to a new address or user.')}</p>
            {/if}
            {#if ndChanged}<div class="row end"><Button icon="save" onclick={saveNavidrome} busy={saving} disabled={needPassword}>{t('Save and connect')}</Button></div>{/if}
            <div class="setting"><div class="d"><b>{t('Rescan after saving')}</b><span>{t('Changes show up in Navidrome within seconds instead of at its next scheduled scan.')}</span></div>
              {#if s.navidrome_rescan.locked}{@render env(s.navidrome_rescan.env)}{/if}
              <Switch checked={s.navidrome_rescan.value} label={t('Rescan after saving')} disabled={s.navidrome_rescan.locked || app.cfg.readOnly} onchange={(v) => toggle('navidrome_rescan', v)} /></div>
            <div class="setting"><div class="d"><b>{t('Edit playlists')}</b><span>{t('Lets the Playlists section create, rename, reorder and delete Navidrome playlists.')}</span></div>
              {#if s.navidrome_playlists.locked}{@render env(s.navidrome_playlists.env)}{/if}
              <Switch checked={s.navidrome_playlists.value} label={t('Edit playlists')} disabled={s.navidrome_playlists.locked || app.cfg.readOnly} onchange={(v) => toggle('navidrome_playlists', v)} /></div>
          {/if}
        </div>
        <div class="card">
          <div class="apphead">
            <span class="tile skald"><Icon name="play_arrow" fill /></span>
            <div class="grow"><h3>Skald</h3><span class={['small', {okc: app.cfg.skald}]}>{app.cfg.skald ? t('On: Skald can read what Edda shares') : t('Off')}</span></div>
            {@render env('EDDA_SKALD')}
          </div>
          <p class="small muted intro">{t('Skald is an Android player for Navidrome. With this on, it reads from Edda the artist info and logos, genre images, the playlists for its home screen and lyrics translations.')}</p>
          {#if app.cfg.skald}
            <div class="row">
              <Chip tone="primary" icon="check">{t('Artist info & logos')}</Chip><Chip tone="primary" icon="check">{t('Genre images')}</Chip>
              <Chip tone="primary" icon="check">{t('Playlist options')}</Chip>{#if app.cfg.translateTo}<Chip tone="primary" icon="check">{t('Lyrics translations')}</Chip>{/if}
              <Chip tone="primary" icon="check">{t('Discography gaps')}</Chip>
            </div>
            <p class="small muted intro">{t('In Skald, add this Edda’s address and the read-only API token (EDDA_API_TOKEN).')}</p>
          {/if}
        </div>
        <Servers bind:s {env} />
      </section>

      <Automation bind:s {env} reload={load} />

      <section id="ai" class="card">
        <h2>{t('AI')}</h2>
        <p class="small muted intro">{t('Writes artist summaries and translates lyrics. Everything else works without it.')}</p>
        <div class="setting"><div class="d"><b>{t('Provider')}</b><span>{app.cfg.ai ? t('{p} · model {m}', { p: app.cfg.aiProvider === 'openai' ? t('OpenAI-compatible') : 'Gemini', m: app.cfg.aiModel }) : t('None: the AI buttons are hidden.')}</span></div>
          {@render env('EDDA_AI_PROVIDER')}</div>
        <p class="tiny muted">{t('Gemini: set GEMINI_API_KEY. OpenAI, OpenRouter, Ollama or LM Studio: set EDDA_AI_BASE_URL (and EDDA_AI_API_KEY if it needs one). See .env.example.')}</p>
      </section>

      <section id="lyrics" class="card">
        <h2>{t('Lyrics')}</h2>
        <div class="setting"><div class="d"><b>{t('Translate lyrics into')}</b>
          <span>{app.cfg.translateTo ? t('{lang}: saved as Song.{code}.lrc next to each song, with the same timestamps.', { lang: lname(app.cfg.translateTo), code: app.cfg.translateFile }) : t('Off.')}</span></div>
          {@render env('EDDA_TRANSLATE_TO')}</div>
        <div class="setting"><div class="d"><b>{t('Where lyrics come from')}</b><span>{t('LRCLIB, a free and open lyrics database. Synced lyrics are saved as .lrc, plain ones as .txt.')}</span></div></div>
      </section>

      <section id="ui" class="card">
        <h2>{t('Interface')}</h2>
        <div class="setting"><div class="d"><b>{t('Language')}</b></div>
          <Segmented label={t('Language')} bind:value={uiLang} options={Object.entries(LANGS).map(([k, v]) => ({ value: k, label: v }))} onchange={setLang} /></div>
        <div class="setting"><div class="d"><b>{t('Theme')}</b></div>
          <Segmented label={t('Theme')} bind:value={theme} options={[{ value: 'light', label: t('Light') }, { value: 'dark', label: t('Dark') }, { value: 'system', label: t('System') }]} onchange={setTheme} /></div>
        {#if s}
          <div class="setting"><div class="d"><b>{t('Split genres on "/" too')}</b><span>{t('Off: “Pop/Rock” is one genre. Turn it on if your files use “/” between genres. No file is changed by this.')}</span></div>
            {#if s.genre_split_slash.locked}{@render env(s.genre_split_slash.env)}{/if}
            <Switch checked={s.genre_split_slash.value} label={t('Split genres on "/" too')} disabled={s.genre_split_slash.locked || app.cfg.readOnly} onchange={(v) => toggle('genre_split_slash', v)} /></div>
        {/if}
        {#if s}
          <div class="setting health"><div class="d"><b>{t('What the health score counts')}</b><span>{t('Also used by “To review” and by complete artists.')}</span></div>
            {#if s.health_checks.locked}{@render env(s.health_checks.env)}{/if}
            <div class="row">
              {#each HEALTH as [k, label] (k)}
                <FilterChip selected={checks.includes(k)} onclick={() => !s.health_checks.locked && !app.cfg.readOnly && toggleCheck(k)}>{label}</FilterChip>
              {/each}
            </div>
          </div>
        {/if}
        <div class="setting"><div class="d"><b>{t('Keyboard shortcuts')}</b>
          <span><kbd>/</kbd> {t('search')} · <kbd>s</kbd> {t('save')} · <kbd>z</kbd> {t('undo the last change')} · <kbd>j</kbd> <kbd>k</kbd> {t('next and previous album')}</span></div></div>
      </section>

      <section id="access" class="card">
        <h2>{t('Access')}</h2>
        <p class="small muted intro">{t('How this Edda is protected.')}</p>
        <div class="setting"><div class="d"><b>{t('Login')}</b>
          <span>{app.me.auth === 'password' ? t('Password · user {u}', { u: app.me.user }) : app.me.auth === 'proxy' ? t('Your reverse proxy logs people in') : t('No login: anyone who reaches Edda can use it')}</span></div>
          {@render env('EDDA_AUTH')}<Chip tone={app.me.auth === 'none' ? 'warn' : 'ok'} icon={app.me.auth === 'none' ? 'error' : 'check'}>{app.me.auth === 'none' ? t('Open') : t('Protected')}</Chip></div>
        {#if app.me.auth === 'password'}
          <div class="setting"><div class="d"><b>{t('Change password')}</b><span>{t('Run this on the server, then restart Edda. It logs out every browser:')} <code>docker exec -it edda python -m edda.auth passwd</code></span></div></div>
        {/if}
        <div class="setting"><div class="d"><b>{t('Connection')}</b>
          <span>{secure ? t('What you send travels encrypted, or never leaves this computer.') : t('This page is not encrypted by HTTPS. Fine on a network you trust or over a VPN such as Tailscale; anywhere else, put a reverse proxy with HTTPS in front.')}</span></div>
          <Chip tone={secure ? 'ok' : 'warn'} icon={secure ? 'check' : 'error'}>{location.protocol === 'https:' ? 'HTTPS' : secure ? t('Local') : 'HTTP'}</Chip></div>
        <div class="setting"><div class="d"><b>{t('API token')}</b><span>{t('Read-only access for players and scripts (Skald uses it).')}</span></div>
          {@render env('EDDA_API_TOKEN')}<Chip tone={app.cfg.apiToken ? 'ok' : 'neutral'}>{app.cfg.apiToken ? t('On') : t('Off')}</Chip></div>
        <div class="setting"><div class="d"><b>Skald</b><span>{t('Needs EDDA_SKALD and, when Edda asks for a login, the API token.')}</span></div>
          <Chip tone={skaldState[0]}>{skaldState[1]}</Chip></div>
        <div class="setting"><div class="d"><b>{t('Read-only mode')}</b><span>{t('Browse and compare without writing to the music folder.')}</span></div>
          {@render env('EDDA_READ_ONLY')}<Chip tone={app.cfg.readOnly ? 'warn' : 'neutral'}>{app.cfg.readOnly ? t('On') : t('Off')}</Chip></div>
        {#if app.me.auth === 'password'}
          <div class="row end">
            <Button variant="neutral" icon="devices" onclick={endSessions}>{t('Close all sessions')}</Button>
            <Button variant="neutral" icon="logout" onclick={async () => { await post('/api/logout'); location.href = '/login.html'; }}>{t('Log out')}</Button>
          </div>
        {/if}
      </section>

      <section id="about" class="card">
        <h2>{t('About')}</h2>
        <div class="setting"><div class="d"><b>Edda {app.cfg.version}{app.cfg.build ? ' · ' + app.cfg.build : ''}</b><span>{t('Self-hosted editor for music libraries. Free software under the AGPL-3.0.')}</span></div></div>
        <div class="setting"><div class="d"><b>{t('Support Edda')}</b><span>{t('Edda is free. If it helps you, you can invite its developer to a coffee.')}</span></div>
          <Button variant="tonal" icon="favorite" href={KOFI} target="_blank" rel="noopener noreferrer">{t('Support on Ko-fi')}</Button></div>
        <p class="tiny muted">{t('Settings marked with a lock come from environment variables in your compose file and can only be changed there.')}</p>
      </section>
    </div>
  </div>
</div>

<style>
  .layout { display: grid; grid-template-columns: 220px minmax(0, 860px); gap: 32px; align-items: start; }
  .side { position: sticky; top: calc(var(--top-h) + 8px); display: flex; flex-direction: column; gap: 2px; }
  .sn { display: flex; align-items: center; gap: 12px; height: 48px; padding: 0 16px; border-radius: var(--r-full); color: var(--on-var); font-weight: 600; font-size: 14px; text-decoration: none; }
  .sn:hover { background: color-mix(in srgb, var(--on) 6%, transparent); text-decoration: none; }
  .content { display: flex; flex-direction: column; gap: 24px; min-width: 0; }
  section { scroll-margin-top: calc(var(--top-h) + 16px); }
  .card h2 { margin-bottom: 6px; }
  .apphead { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
  .tile { width: 48px; height: 48px; border-radius: 16px; background: var(--s-high); color: var(--on); display: flex; align-items: center; justify-content: center; flex: none; }
  .tile.skald { background: var(--skald-c); color: var(--on-skald-c); }
  .intro { margin: 12px 0 4px; }
  kbd { font: 600 12px ui-monospace, monospace; padding: 2px 7px; border-radius: 6px; background: var(--s-highest); color: var(--on); }
  .w { flex: 1 1 260px; max-width: 360px; }
  .end { justify-content: flex-end; padding-top: 8px; }
  .env { display: inline-flex; align-items: center; gap: 6px; height: 26px; padding: 0 10px; border-radius: 13px; background: var(--s-high); color: var(--on-var); font: 600 12px ui-monospace, monospace; }
  @media (max-width: 1000px) { .layout { grid-template-columns: minmax(0, 1fr); } .side { display: none; } }
  .setting.health { flex-wrap: wrap; }
  .health .row { flex-basis: 100%; flex-wrap: wrap; }
</style>
