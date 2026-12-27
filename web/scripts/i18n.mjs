// Interface texts vs public/i18n/es.json: lists the texts with no Spanish translation.
//   node scripts/i18n.mjs            list missing and unused keys
//   node scripts/i18n.mjs --check    exit 1 if a text has no translation (CI)
//   node scripts/i18n.mjs --prune    remove the keys no text uses any more (keeps _server and _patterns)
import { readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const SRC = new URL('../src/', import.meta.url).pathname;
const DICT = new URL('../public/i18n/es.json', import.meta.url).pathname;
const files = (d) => readdirSync(d).flatMap((f) => (statSync(join(d, f)).isDirectory() ? files(join(d, f)) : [join(d, f)]));
const str = String.raw`(['"])((?:\\.|(?!\1).)*)\1`;
const unq = (s) => s.replace(/\\(['"\\])/g, '$1');
const used = new Set();
for (const f of files(SRC).filter((x) => /\.(svelte|js)$/.test(x) && !x.endsWith('icons.js'))) {
  const s = readFileSync(f, 'utf8');
  for (const m of s.matchAll(new RegExp(String.raw`\bt\(\s*` + str, 'g'))) used.add(unq(m[2]));
  for (const m of s.matchAll(new RegExp(String.raw`\btn\([^,]+,\s*` + str + String.raw`\s*,\s*` + str.replace('\\1', '\\3').replace('\\1', '\\3'), 'g'))) { used.add(unq(m[2])); used.add(unq(m[4])); }
}
const dict = JSON.parse(readFileSync(DICT, 'utf8'));
const keys = Object.keys(dict).filter((k) => !k.startsWith('_'));
const missing = [...used].filter((k) => !(k in dict)).sort();
const unused = keys.filter((k) => !used.has(k));
const arg = process.argv[2];
if (arg === '--prune') {
  for (const k of unused) delete dict[k];
  writeFileSync(DICT, JSON.stringify(dict, null, 2) + '\n');
  console.log(`removed ${unused.length} unused keys`);
} else {
  if (missing.length) console.log(`Missing in es.json (${missing.length}):\n` + missing.map((k) => '  ' + JSON.stringify(k)).join('\n'));
  if (!arg && unused.length) console.log(`Unused (${unused.length}): run with --prune to remove them.`);
  if (!missing.length) console.log(`es.json: all ${used.size} texts translated.`);
  if (arg === '--check' && missing.length) process.exit(1);
}
