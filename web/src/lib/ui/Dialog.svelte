<script>
  import { t } from '../i18n.js';
  import IconButton from './IconButton.svelte';
  /** A modal dialog (native <dialog>). On phones it fills the screen. */
  let { open = $bindable(false), title, wide = false, onclose = undefined, beforeclose = undefined, children, actions = undefined, head = undefined } = $props();
  let el = $state();

  $effect(() => {
    if (!el) return;
    if (open && !el.open) el.showModal();
    if (!open && el.open) el.close();
  });
  function close() {
    if (beforeclose && beforeclose() === false) return;
    open = false;
  }
</script>

<dialog bind:this={el} class={{wide}} onclose={() => { open = false; onclose?.(); }} oncancel={(e) => { e.preventDefault(); close(); }} onclick={(e) => { if (e.target === el) close(); }}>
  {#if open}
    <div class="box">
      <header>
        <h2>{title}</h2>
        {@render head?.()}
        <IconButton icon="close" label={t('Close')} onclick={close} />
      </header>
      <div class="body">{@render children?.()}</div>
      {#if actions}<footer>{@render actions()}</footer>{/if}
    </div>
  {/if}
</dialog>

<style>
  dialog { border: 0; padding: 0; background: var(--s); color: var(--on); border-radius: var(--r-xl); width: min(560px, calc(100vw - 32px));
    max-height: min(90vh, 900px); box-shadow: var(--shadow); overflow: hidden; }
  dialog.wide { width: min(1080px, calc(100vw - 32px)); }
  dialog[open] { animation: pop .3s var(--ease-spring); }
  dialog::backdrop { background: var(--scrim); animation: fade .2s; }
  @keyframes pop { from { transform: scale(.94); opacity: 0; } }
  @keyframes fade { from { opacity: 0; } }
  .box { display: flex; flex-direction: column; max-height: min(90vh, 900px); }
  header { display: flex; align-items: center; gap: 12px; padding: 20px 16px 8px 24px; }
  header h2 { flex: 1; font-size: 22px; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .body { padding: 8px 24px 24px; overflow: auto; flex: 1; min-height: 0; }
  footer { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; padding: 16px 24px; border-top: 1px solid var(--s-high); background: var(--s); }
  @media (max-width: 640px) {
    dialog, dialog.wide { width: 100vw; max-width: 100vw; height: 100dvh; max-height: 100dvh; border-radius: 0; margin: 0; }
    .box { max-height: 100dvh; height: 100%; }
    header { padding: max(12px, env(safe-area-inset-top)) 8px 4px 20px; }
    .body { padding: 8px 16px 24px; }
    footer { padding-bottom: max(16px, env(safe-area-inset-bottom)); }
  }
</style>
