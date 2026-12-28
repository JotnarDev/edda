<script>
  import { t } from '../lib/i18n.js';
  import { shortcut } from '../lib/keys.js';
  import Dialog from '../lib/ui/Dialog.svelte';

  let { open = $bindable(false) } = $props();
  const GROUPS = $derived([
    [t('Everywhere'), [[['?'], t('This list')], [['Ctrl', 'K'], t('Search')], [['/'], t('Search')], [['z'], t('Undo the last change')], [['s'], t('Save or review the changes')], [['p'], t('Play or pause')]]],
    [t('Album'), [[['j'], t('Next album')], [['k'], t('Previous album')]]],
    [t('Table'), [[['←', '↑', '→', '↓'], t('Move between cells')], [['Enter'], t('Edit the cell')], [['Tab'], t('Keep the value and go to the next cell')], [['Esc'], t('Cancel, or clear the selection')],
      [[t('Space')], t('Select the song')], [[t('Shift'), '↓'], t('Select a range')], [['Ctrl', 'A'], t('Select all')], [['Ctrl', t('click')], t('Add or remove one')], [[t('Shift'), t('click')], t('Select up to here')]]],
  ]);
  function key(e) {
    if (shortcut(e) !== '?') return;
    e.preventDefault();
    open = true;
  }
</script>

<svelte:window onkeydown={key} />

<Dialog bind:open title={t('Keyboard shortcuts')}>
  {#each GROUPS as [name, list] (name)}
    <h3>{name}</h3>
    <dl>
      {#each list as [keys, what], i (i)}
        <dt>{#each keys as k (k)}<kbd>{k}</kbd>{/each}</dt>
        <dd>{what}</dd>
      {/each}
    </dl>
  {/each}
</Dialog>

<style>
  h3 { font-size: 14px; margin: 16px 0 8px; color: var(--primary-text); }
  h3:first-child { margin-top: 0; }
  dl { display: grid; grid-template-columns: 150px 1fr; gap: 8px 12px; margin: 0; align-items: center; }
  dt { display: flex; gap: 4px; flex-wrap: wrap; }
  dd { margin: 0; font-size: 14px; }
  kbd { font: 600 12px ui-monospace, monospace; background: var(--s-highest); border-radius: 6px; padding: 3px 8px; min-width: 24px; text-align: center; }
</style>
