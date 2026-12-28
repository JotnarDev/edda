<script>
  import { fmtNum, t, tn } from '../i18n.js';
  import Button from '../ui/Button.svelte';
  import Dialog from '../ui/Dialog.svelte';
  import Icon from '../ui/Icon.svelte';
  import { LABELS } from '../util.js';

  /** The before and after of every pending edit. Nothing is written until the button here is pressed. */
  let { open = $bindable(false), edits, byFile, busy = null, onconfirm } = $props();
  const L = LABELS();
  const MAX = 500;
  const list = $derived(open ? [...edits].flatMap(([file, tags]) => Object.entries(tags).map(([tag, after]) => ({ file, tag, before: byFile.get(file)?.[tag] ?? '', after }))) : []);
  const value = (v) => (v === '' ? t('(empty)') : v);
</script>

<Dialog bind:open wide title={t('Review the changes')} beforeclose={() => !busy}>
  <p class="small muted">{t('Nothing has been written yet. Each album can be undone from History.')}</p>
  {#each list.slice(0, MAX) as c (c.file + c.tag)}
    <div class="c">
      <span class="ellipsis muted" title={c.file}>{c.file}</span>
      <span class="k">{L[c.tag] || c.tag}</span>
      <span class="v old">{value(c.before)}</span>
      <Icon name="arrow_forward" size={14} />
      <span class="v">{value(c.after)}</span>
    </div>
  {/each}
  {#if list.length > MAX}<p class="small muted">{t('…and {n} more', { n: fmtNum(list.length - MAX) })}</p>{/if}
  {#snippet actions()}
    <Button variant="text" disabled={!!busy} onclick={() => (open = false)}>{t('Keep editing')}</Button>
    <Button icon="save" busy={!!busy} onclick={onconfirm}>{busy ? `${busy.done}/${busy.total}` : tn(edits.size, 'Write to {n} file', 'Write to {n} files')}</Button>
  {/snippet}
</Dialog>

<style>
  .c { display: grid; grid-template-columns: minmax(0, 1.4fr) 110px minmax(0, 1fr) auto minmax(0, 1fr); gap: 10px; align-items: center; padding: 4px 0; font-size: 13px; }
  .k { font-weight: 600; }
  .v { overflow-wrap: anywhere; }
  .old { color: var(--on-var); }
  @media (max-width: 640px) {
    .c { grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); border-bottom: 1px solid var(--s-high); }
    .c > :nth-child(1), .c .k { grid-column: 1 / -1; }
  }
</style>
