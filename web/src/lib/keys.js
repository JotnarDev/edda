// Keyboard shortcuts: / search · s save · z undo the last change · j / k next and previous album.

/** The key pressed, when it can be a shortcut: '' while typing, with a modifier or with a dialog open. */
export function shortcut(e) {
  if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || e.defaultPrevented) return '';
  if (e.target?.isContentEditable || e.target?.closest?.('input:not([type=checkbox], [type=radio]), textarea, select')) return '';
  if (document.querySelector('dialog[open]')) return '';
  return e.key.toLowerCase();
}
