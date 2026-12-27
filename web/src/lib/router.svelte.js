// Hash router: #/album?path=Artist/Album. Screens with unsaved changes register a guard, so leaving asks first.
import { t } from './i18n.js';

function parse() {
  const h = location.hash.slice(1) || '/';
  const i = h.indexOf('?');
  const path = (i < 0 ? h : h.slice(0, i)).replace(/^\/+|\/+$/g, '');
  return { name: path || 'home', params: Object.fromEntries(new URLSearchParams(i < 0 ? '' : h.slice(i + 1))) };
}

export const route = $state(parse());
const guards = new Set();
let current = location.hash;

/** fn() returns true while there are unsaved changes. Returns the function that removes the guard. */
export function addGuard(fn) {
  guards.add(fn);
  return () => guards.delete(fn);
}
export const isDirty = () => [...guards].some((g) => g());
export const confirmLeave = () => !isDirty() || window.confirm(t('You have unsaved changes. Discard them?'));

export function href(name, params = {}) {
  const clean = Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ''));
  const q = new URLSearchParams(clean).toString();
  return '#/' + (name === 'home' ? '' : name) + (q ? '?' + q : '');
}
export function go(name, params = {}, replace = false) {
  const h = href(name, params);
  if (replace) { history.replaceState(null, '', h); current = h; Object.assign(route, parse()); return; }
  location.hash = h;
}

window.addEventListener('hashchange', () => {
  if (location.hash === current) return;
  if (!confirmLeave()) { history.replaceState(null, '', current || '#/'); return; }
  current = location.hash;
  const next = parse();
  route.name = next.name;
  route.params = next.params;
  document.querySelector('main')?.scrollTo?.(0, 0);
  window.scrollTo(0, 0);
});
window.addEventListener('beforeunload', (e) => { if (isDirty()) e.preventDefault(); });
