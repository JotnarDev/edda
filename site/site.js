// The comparison slider, the copy button and a small entrance as sections arrive. The page works without it.
document.documentElement.classList.add('js');
for (const box of document.querySelectorAll('.compare'))
  box.querySelector('input').addEventListener('input', (e) => box.style.setProperty('--cut', e.target.value + '%'));
for (const button of document.querySelectorAll('[data-copy]'))
  button.addEventListener('click', async () => {
    await navigator.clipboard.writeText(document.getElementById(button.dataset.copy).textContent);
    button.textContent = button.dataset.done;
  });
const seen = new IntersectionObserver((entries) => {
  for (const e of entries) if (e.isIntersecting) { e.target.classList.add('in'); seen.unobserve(e.target); }
}, { rootMargin: '0px 0px -8% 0px' });
document.querySelectorAll('.rise').forEach((el) => seen.observe(el));
