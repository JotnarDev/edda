<script>
  import { t } from '../i18n.js';
  import Button from '../ui/Button.svelte';
  import Dialog from '../ui/Dialog.svelte';
  import IconButton from '../ui/IconButton.svelte';

  let { open = $bindable(false), all, list, onchange, onreset } = $props();
  const label = (id) => all.find((c) => c.id === id)?.label;
  function move(i, by) {
    const out = [...list];
    [out[i], out[i + by]] = [out[i + by], out[i]];
    onchange(out);
  }
  const show = (i, on) => onchange(list.map((c, j) => (j === i ? { ...c, on } : c)));
</script>

<!-- icons: keyboard_arrow_up keyboard_arrow_down -->
<Dialog bind:open title={t('Columns')}>
  <ul>
    {#each list as c, i (c.id)}
      <li>
        <label class="check grow"><input type="checkbox" checked={c.on} onchange={(e) => show(i, e.currentTarget.checked)} />{label(c.id)}</label>
        <IconButton icon="keyboard_arrow_up" label={t('Move up')} disabled={i === 0} onclick={() => move(i, -1)} />
        <IconButton icon="keyboard_arrow_down" label={t('Move down')} disabled={i === list.length - 1} onclick={() => move(i, 1)} />
      </li>
    {/each}
  </ul>
  {#snippet actions()}
    <Button variant="text" icon="restart_alt" onclick={onreset}>{t('Default')}</Button>
    <Button onclick={() => (open = false)}>{t('Done')}</Button>
  {/snippet}
</Dialog>

<style>
  ul { list-style: none; margin: 0; padding: 0; }
  li { display: flex; align-items: center; gap: 4px; }
</style>
