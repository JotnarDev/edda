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
// The feature cards move sideways as the page scrolls: the section holds still while they go by.
// On small or short screens, or with reduced motion, the rail is just swiped.
const rail = document.querySelector('.rail');
if (rail) {
  const section = rail.closest('section');
  const cards = [...rail.children];
  const tabs = [...document.querySelectorAll('[data-card]')];
  const pin = matchMedia('(min-width: 921px) and (min-height: 700px) and (prefers-reduced-motion: no-preference)');
  const SLOW = 1.6; // pixels of page scroll per pixel the cards move
  const at = (card) => card.offsetLeft - cards[0].offsetLeft;
  const far = () => rail.scrollWidth - rail.clientWidth;
  const top = () => section.getBoundingClientRect().top + scrollY;
  const follow = () => { if (pin.matches) rail.scrollLeft = Math.min(far(), Math.max(0, (scrollY - top()) / SLOW)); };
  const fit = () => {
    section.classList.toggle('pinned', pin.matches);
    section.style.height = pin.matches ? `${innerHeight + far() * SLOW}px` : '';
    follow();
  };
  addEventListener('scroll', follow, { passive: true });
  addEventListener('resize', fit);
  fit();
  tabs.forEach((tab, i) => tab.addEventListener('click', () => {
    const x = Math.min(far(), at(cards[i]));
    if (pin.matches) scrollTo({ top: top() + x * SLOW, behavior: 'smooth' });
    else rail.scrollTo({ left: x, behavior: 'smooth' });
  }));
  rail.addEventListener('scroll', () => {
    const end = rail.scrollLeft >= far() - 2;
    const now = end ? cards.length - 1 : cards.findIndex((c) => at(c) + c.offsetWidth / 2 > rail.scrollLeft);
    tabs.forEach((tab, i) => (i === now ? tab.setAttribute('aria-current', 'true') : tab.removeAttribute('aria-current')));
  }, { passive: true });
}
