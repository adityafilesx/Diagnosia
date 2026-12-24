import { animate } from './art.js';

const filters = document.querySelector('.filters');
const tiles = document.querySelectorAll('.tile');
filters.hidden = false;
for (const button of filters.children) {
  button.addEventListener('click', () => {
    const stage = button.dataset.filter;
    let count = 0;
    for (const choice of filters.children) choice.setAttribute('aria-pressed', String(choice === button));
    for (const tile of tiles) {
      tile.hidden = stage !== 'all' && tile.dataset.stage !== stage;
      if (!tile.hidden) count++;
    }
    document.querySelector('#count').textContent = count === 1 ? '1 tool shown' : count + ' tools shown';
  });
}

const story = document.querySelector('#storyart');
const phase = document.querySelector('#phase');
const scenes = [...document.querySelectorAll('#scenes article')];
const hero = document.querySelector('.graphic canvas');
let previous = -1;
animate((enabled) => {
  const progress = enabled ? Math.min(1, Math.max(0, scrollY / innerHeight)) : 0;
  hero.style.transform = 'rotate(' + progress * 28 + 'deg) scale(' + (1 - progress * 0.16) + ')';
  let index = 0;
  scenes.forEach((scene, i) => {
    const top = scene.getBoundingClientRect().top;
    if (top < innerHeight * 0.64) index = i;
    const entry = enabled ? Math.min(1, Math.max(0, (top - innerHeight * 0.32) / (innerHeight * 0.65))) : 0;
    scene.style.transform = 'translateY(' + entry * 28 + 'px)';
  });
  if (index !== previous) {
    previous = index;
    phase.textContent = '0' + (index + 1) + ' / 03';
    story.dataset.shape = ['diagnofast', 'clinscribe', 'referrals'][index];
  }
});
