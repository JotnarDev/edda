<script>
  let { checked = $bindable(false), label, disabled = false, onchange = undefined } = $props();
  function toggle() {
    if (disabled) return;
    checked = !checked;
    onchange?.(checked);
  }
</script>

<button type="button" role="switch" class={['sw', {on: checked}]} aria-checked={checked} aria-label={label} {disabled} onclick={toggle}>
  <span class="knob"></span>
</button>

<style>
  .sw { width: 52px; height: 32px; border-radius: 16px; border: 2px solid var(--outline); background: var(--s-highest); position: relative; flex: none; padding: 0;
    transition: background .2s var(--ease), border-color .2s; }
  .knob { position: absolute; top: 50%; left: 6px; width: 16px; height: 16px; border-radius: 50%; background: var(--outline); transform: translateY(-50%);
    transition: all .25s var(--ease-spring); }
  .on { background: var(--primary); border-color: var(--primary); }
  .on .knob { left: 22px; width: 24px; height: 24px; background: var(--on-primary); }
  .sw:active:not(:disabled) .knob { width: 28px; }
  .on:active:not(:disabled) .knob { left: 18px; }
  .sw:disabled { opacity: .45; }
</style>
