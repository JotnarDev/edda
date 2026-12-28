<script>
  import { t, tn } from '../i18n.js';
  import Button from '../ui/Button.svelte';
  import Dialog from '../ui/Dialog.svelte';

  /** One value for one tag of every selected song. It only joins the pending changes: the review comes after. */
  let { open = $bindable(false), count, fields, onadd } = $props();
  let tag = $state('genre');
  let value = $state('');
  $effect(() => { if (open) value = ''; });
  function add(e) {
    e.preventDefault();
    onadd(tag, value.trim());
    open = false;
  }
</script>

<Dialog bind:open title={tn(count, 'Edit {n} song', 'Edit {n} songs')}>
  <form id="edit-selected" onsubmit={add}>
    <label class="field"><span>{t('Field')}</span>
      <select class="input" bind:value={tag}>{#each fields as f (f.edit)}<option value={f.edit}>{f.label}</option>{/each}</select>
    </label>
    <label class="field"><span>{t('New value')}</span><input class="input" bind:value placeholder={t('Empty removes the field')} /></label>
  </form>
  <p class="small muted">{t('Nothing is written yet: you review the changes before saving them.')}</p>
  {#snippet actions()}
    <Button variant="text" onclick={() => (open = false)}>{t('Cancel')}</Button>
    <Button type="submit" form="edit-selected">{t('Add to the changes')}</Button>
  {/snippet}
</Dialog>

<style>
  form { display: flex; flex-direction: column; gap: 12px; }
</style>
