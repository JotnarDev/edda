// Interface language. English is written in the code; other languages live in public/i18n/<lang>.json as
// { "English text": "translation" }, plus "_server" (exact messages from the server) and "_patterns" (server messages
// with numbers or names in them, as [regex, replacement]).
// The language is the one picked in Settings, else the browser's, else English.
export const LANGS = { en: 'English', es: 'Español' };
const saved = localStorage.getItem('lang');
const browser = (navigator.languages || [navigator.language || 'en']).map((l) => l.slice(0, 2).toLowerCase()).find((l) => l in LANGS);
export const lang = saved in LANGS ? saved : browser || 'en';

let dict = {}, server = {}, patterns = [];
if (lang !== 'en') {
  try {
    const d = await (await fetch(`/i18n/${lang}.json`)).json();
    patterns = (d._patterns || []).map(([re, to]) => [new RegExp(re), to]);
    server = d._server || {};
    delete d._patterns; delete d._server;
    dict = d;
  } catch { /* stay in English */ }
}
document.documentElement.lang = lang;

const fill = (s, vars) => (vars ? s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m)) : s);
// t('Saved {n} files', { n: 3 }): the English text is the key, so a missing translation still reads fine.
export const t = (s, vars) => fill(dict[s] ?? s, vars);
// tn(n, '{n} album', '{n} albums'): singular and plural are separate keys.
export const tn = (n, one, many, vars = {}) => t(n === 1 ? one : many, { n, ...vars });
// Text that comes from the server (album problems, logs, error details): exact messages first, then patterns.
// Never the interface dictionary: a song called "Live" must stay "Live".
export function tServer(s) {
  s = String(s ?? '');
  if (s in server) return server[s];
  for (const [re, to] of patterns) if (re.test(s)) return s.replace(re, to);
  return s;
}
// Language names in the interface language: lname('de') -> "German" / "alemán".
export const lname = (code) => { try { return new Intl.DisplayNames([lang], { type: 'language' }).of(code) || code; } catch { return code; } };
export function setLang(l) { localStorage.setItem('lang', l); location.reload(); }
export const fmtNum = (n) => new Intl.NumberFormat(lang).format(n);
