// Before the first paint, so the page never flashes in the wrong theme.
document.documentElement.dataset.theme = localStorage.getItem('theme') || 'system';
