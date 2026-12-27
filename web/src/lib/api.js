import { t, tServer } from './i18n.js';

/** JSON request to the Edda API. Errors carry the server's message, in the interface language. */
export async function api(url, opts = {}) {
  const r = await fetch(url, { headers: { 'Content-Type': 'application/json' }, ...opts });
  if (r.status === 401 && !url.startsWith('/api/login')) {
    location.href = '/login.html';
    throw new Error(t('log in first'));
  }
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch { /* not JSON */ }
    throw new Error(tServer(typeof msg === 'string' ? msg : JSON.stringify(msg)));
  }
  return r.json();
}
export const post = (url, body = {}) => api(url, { method: 'POST', body: JSON.stringify(body) });
export const del = (url) => api(url, { method: 'DELETE' });
