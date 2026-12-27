<script>
  /** Edda's marks, drawn in currentColor. wordmark: E + ♫ + a · symbol: the quavers · tile: ink quavers on a coral tile (app icon). */
  let { variant = 'wordmark', height = 28 } = $props();
</script>

{#if variant === 'wordmark'}
  <svg viewBox="0 0 502 256" height={height} width={(height * 502) / 256} fill="currentColor" role="img" aria-label="Edda">
    <path fill-rule="evenodd" d="M33 48H111a13 13 0 0 1 0 26H46V113H99a13 13 0 0 1 0 26H46V178H111a13 13 0 0 1 0 26H33a13 13 0 0 1 -13 -13V61a13 13 0 0 1 13 -13Z"/>
    <path fill-rule="evenodd" d="M196 108a48 48 0 1 0 0 96a48 48 0 1 0 0 -96ZM196 134a22 22 0 1 1 0 44a22 22 0 1 1 0 -44Z"/>
    <path fill-rule="evenodd" d="M314 108a48 48 0 1 0 0 96a48 48 0 1 0 0 -96ZM314 134a22 22 0 1 1 0 44a22 22 0 1 1 0 -44Z"/>
    <path fill-rule="evenodd" d="M218 61a13 13 0 0 1 13 -13H349a13 13 0 0 1 13 13V191a13 13 0 0 1 -26 0V74H244V191a13 13 0 0 1 -26 0Z"/>
    <path fill-rule="evenodd" d="M434 108a48 48 0 1 0 0 96a48 48 0 1 0 0 -96ZM434 134a22 22 0 1 1 0 44a22 22 0 1 1 0 -44Z"/>
    <path fill-rule="evenodd" d="M456 121a13 13 0 0 1 26 0V191a13 13 0 0 1 -26 0Z"/>
  </svg>
{:else}
  <svg viewBox="0 0 256 256" width={height} height={height} role="img" aria-label="Edda">
    {#if variant === 'tile'}<rect width="256" height="256" rx="64" fill="#FF5A4F" />{/if}
    <g fill={variant === 'tile' ? '#16161D' : 'currentColor'} transform={variant === 'tile' ? 'translate(25.6 25.6) scale(.8)' : 'translate(-16.26 -16.56) scale(1.127)'}>
      <path fill-rule="evenodd" d="M69 104a50 50 0 1 0 0 100a50 50 0 1 0 0 -100ZM69 138a16 16 0 1 1 0 32a16 16 0 1 1 0 -32Z"/>
      <path fill-rule="evenodd" d="M187 104a50 50 0 1 0 0 100a50 50 0 1 0 0 -100ZM187 138a16 16 0 1 1 0 32a16 16 0 1 1 0 -32Z"/>
      <path fill-rule="evenodd" d="M85 65a17 17 0 0 1 17 -17H220a17 17 0 0 1 17 17V187a17 17 0 0 1 -34 0V82H119V187a17 17 0 0 1 -34 0Z"/>
    </g>
  </svg>
{/if}
