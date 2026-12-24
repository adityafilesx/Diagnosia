const select = (selector) => document.querySelector(selector);
const entries = [...document.querySelectorAll('.entry')];
const filters = select('.filters');
const toggle = select('#motion');
const preference = matchMedia('(prefers-reduced-motion: reduce)');
const wave = select('.wave');
const photo = select('.crop img');
const sample = select('.sample');
const progress = select('.progress');
const track = select('.track div');
const slides = [...document.querySelectorAll('.slide')];
const scenes = [...document.querySelectorAll('#scenes article')];
const phase = select('#phase');
const menu = select('.menu');
const navigation = select('#navigation');
function setMenu(open) {
  navigation.classList.toggle('expanded', open);
  menu.setAttribute('aria-expanded', String(open));
}
menu.hidden = false;
menu.addEventListener('click', () => {
  const open = menu.getAttribute('aria-expanded') !== 'true';
  setMenu(open);
  if (open) navigation.querySelector('a').focus();
});
document.addEventListener('click', (event) => {
  if (!menu.contains(event.target)) setMenu(false);
});
document.addEventListener('focusin', (event) => {
  if (!navigation.contains(event.target) && !menu.contains(event.target)) setMenu(false);
});
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && navigation.classList.contains('expanded')) {
    setMenu(false);
    menu.focus();
  }
});
let active = -1;
let queued = false;
let enabled = !preference.matches;
const clamp = (x) => Math.max(0, Math.min(1, x));

// Decorative example only. No audio, microphone or patient data.
const bars = [];
let lastHero = -1;
for (let i = 0; i < 55; i++) {
  const bar = document.createElement('i');
  const height = 0.13 + 0.84 * Math.abs(Math.sin(i * 1.9) * Math.cos(i * 0.23));
  bar.style.transform = 'scaleY(' + height + ')';
  wave.append(bar);
  bars.push({ bar, height });
}

function render() {
  queued = false;
  // Read stable layout boxes before writing to their children.
  const height = window.innerHeight;
  const extent = document.documentElement.scrollHeight - height;
  const hero = enabled ? clamp(scrollY / height) : 0;
  const bounds = scenes.map((el) => el.getBoundingClientRect());
  const trigger = height * (innerWidth <= 840 ? 0.64 : 0.53);
  const index = Math.max(
    0,
    bounds.findLastIndex((rect) => rect.top <= trigger),
  );
  for (const [i, rect] of bounds.entries()) {
    const amount = enabled ? clamp((rect.top - height * 0.42) / (height * 0.6)) : 0;
    scenes[i].firstElementChild.style.transform = 'translateY(' + amount * 32 + 'px)';
  }
  if (lastHero !== hero) {
    lastHero = hero;
    photo.style.transform = 'translateY(' + hero * 3.5 + '%)';
    sample.style.transform = 'translateY(' + -hero * 38 + 'px)';
    // Changes in the decorative waveform follow scroll distance, never a timer.
    bars.forEach(({ bar, height }, i) => {
      const scale = 1 - 0.42 * hero * (1 + Math.sin(i * 0.25 + hero * 12));
      bar.style.transform = 'scaleY(' + height * scale + ')';
    });
  }
  progress.style.transform = 'scaleX(' + (enabled ? clamp(scrollY / Math.max(1, extent)) : 0) + ')';
  if (index !== active) {
    active = index;
    slides.forEach((el, i) => el.classList.toggle('active', i === active));
    phase.textContent = '0' + (index + 1) + ' / 03';
    track.style.transform = 'scaleX(' + (index + 1) / scenes.length + ')';
  }
}
function schedule() {
  if (!queued) {
    queued = true;
    requestAnimationFrame(render);
  }
}
const reveals = new IntersectionObserver(
  (changes) => {
    const shown = changes.filter((item) => item.isIntersecting);
    shown.forEach(({ target }, i) => {
      reveals.unobserve(target);
      target.firstElementChild.style.transitionDelay = (i % 3) * 75 + 'ms';
      target.classList.remove('waiting');
    });
  },
  { threshold: 0, rootMargin: '0px 0px -4% 0px' },
);
function syncMotion() {
  document.documentElement.classList.toggle('paused', !enabled);
  toggle.textContent = enabled ? 'Pause motion' : 'Play motion';
  toggle.title = toggle.textContent;
  reveals.disconnect();
  for (const entry of entries) {
    const pending = enabled && !entry.hidden && entry.getBoundingClientRect().top >= innerHeight;
    entry.firstElementChild.style.transitionDelay = '0ms';
    entry.classList.toggle('waiting', pending);
    if (pending) reveals.observe(entry);
  }
  schedule();
}
filters.hidden = false;
toggle.hidden = false;
toggle.addEventListener('click', () => {
  enabled = !enabled;
  syncMotion();
});
preference.addEventListener('change', (e) => {
  enabled = !e.matches;
  syncMotion();
});
for (const button of filters.children) {
  button.addEventListener('click', () => {
    const stage = button.dataset.filter;
    let count = 0;
    for (const option of filters.children) option.setAttribute('aria-pressed', String(button === option));
    for (const entry of entries) {
      entry.hidden = stage !== 'all' && entry.querySelector('.tile').dataset.stage !== stage;
      if (!entry.hidden) count++;
    }
    select('#count').textContent = count === 1 ? '1 tool shown' : count + ' tools shown';
    syncMotion();
  });
}
addEventListener('scroll', schedule, { passive: true });
addEventListener('resize', schedule);
addEventListener('pageshow', schedule);
new ResizeObserver(schedule).observe(document.body);
syncMotion();
