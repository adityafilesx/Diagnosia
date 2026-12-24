// Studio adds presentation to the existing router. Keep the original nodes
// (and their submit handlers, consent checks, polling and print behaviour).
import { h } from '../js/care/ui.js';
import { STAGES } from '../js/care/catalogue.js';
import { paint } from './art.js';
import { steps } from './steps.js';

const chart = document.querySelector('#main');
const band = document.querySelector('#wristband');

// The shared router reads location.hash after fetching the profile. A fragment
// change while booting must not start an extra render with an empty profile.
window.addEventListener('hashchange', (event) => {
  if (!document.querySelector('#rail a')) event.stopImmediatePropagation();
});

function jump(name, target) {
  return h(
    'button',
    {
      type: 'button',
      class: 'quiet',
      onclick: () => {
        if (target.tabIndex < 0) target.tabIndex = -1;
        target.focus({ preventScroll: true });
        target.scrollIntoView({ block: 'start' });
      },
    },
    name,
  );
}

function decorate() {
  const title = chart.querySelector(':scope > h1');
  if (!title || title.dataset.styled) return;
  title.dataset.styled = 'true';
  const route = chart.dataset.tool;
  const stage = STAGES.find((s) => s.tools.some((tool) => tool.id === route));
  if (!stage) return;
  const tool = stage.tools.find((t) => t.id === route);
  // Reports have a fixed print layout. Leave that document alone.
  if (chart.querySelector('.requisition')) return;
  const art = h('canvas', { 'aria-hidden': 'true', 'data-shape': route });
  const bar = h('div', { class: 'studio-stage no-print' }, stage.title, art);
  title.before(bar);
  const actions = h('div', { class: 'studio-actions no-print' });
  const guide = h(
    'details',
    { class: 'studio-help no-print' },
    h('summary', {}, 'How ' + tool.label + ' works'),
    h(
      'ol',
      {},
      steps[route].map((line) => h('li', {}, line)),
    ),
  );
  const picker = band.querySelector('select');
  if (picker && title.nextElementSibling?.matches('.empty') && !picker.value) {
    actions.append(jump('Choose a patient', picker));
  }
  const intro = chart.querySelector(':scope > .lede') || title;
  const strip = h('div', { class: 'studio-controls no-print' }, actions, guide);
  intro.after(strip);
  // Draw only a still in the active workspace. This cannot be confused with
  // live recording, processing, acknowledgement or a saved report.
  paint(art);
  const queue = chart.querySelector('.queue-layout');
  if (queue) {
    actions.append(
      jump('New interview', queue.lastElementChild),
      jump('View queue', queue.firstElementChild),
    );
    const field = queue.querySelector('input[name=abha_id]');
    if (field) field.placeholder = 'Simulated only';
  }
  const compose = chart.querySelector('#new-referral');
  if (compose) {
    compose.open = false;
  }
  const destination = chart.querySelector('input[name=destination]');
  if (destination) destination.placeholder = 'For example, home';
  const report = chart.querySelector('.upload-panel');
  const files = chart.querySelector('input[type=file]');
  if (files && (route === 'lablens' || route === 'prescription')) {
    if (report) files.accept = 'application/pdf,image/jpeg,image/png';
    const clear = h(
      'button',
      {
        type: 'button',
        class: 'quiet clear-files',
        hidden: true,
        onclick: () => {
          files.value = '';
          files.dispatchEvent(new Event('change', { bubbles: true }));
          files.focus();
        },
      },
      route === 'prescription' ? 'Clear photos' : 'Clear file',
    );
    files.closest('label').after(clear);
    files.addEventListener('change', () => {
      clear.hidden = !files.files.length;
    });
  }
  if (report) {
    const sections = chart.querySelectorAll(':scope > .section-head, :scope > h2');
    sections.forEach((section) =>
      actions.append(jump(section.querySelector('h2')?.textContent || section.textContent, section)),
    );
  }
  const session = chart.querySelector('.stage-area');
  if (route === 'clinscribe' && session) actions.append(jump('Consultation', session));
  const history = chart.querySelector('.history-columns');
  if (history) actions.append(jump('Session history', history));
  const photographs = chart.querySelector('input[type=file][multiple]');
  if (photographs) {
    actions.append(jump('Add photos', photographs));
    const notice = chart.querySelector('#no-medicine-list');
    if (notice) photographs.setAttribute('aria-describedby', notice.id);
    const consent = chart.querySelector('.consent-row input');
    // A new selection must not inherit agreement to send the previous photos.
    photographs.addEventListener('change', () => {
      if (consent) consent.checked = false;
    });
  }
  const board = chart.querySelector('.start-panel ~ .section-head');
  if (board) actions.append(jump('View board', board));
  // Two shared renderers link to the root site's legacy guides.
  for (const link of chart.querySelectorAll('a[href$="_hiw.html"]')) {
    link.href = 'guide.html#' + route;
  }
}

// The dashboard populates its queue and patients asynchronously. Reuse the
// existing search field, keeping urgent statuses intact above the list.
function enhanceHome() {
  const search = chart.querySelector('.patient-list')?.parentElement.querySelector('input[type=search]');
  if (search && !chart.querySelector('.studio-find')) {
    const button = jump('Find a patient', search);
    button.classList.add('studio-find');
    chart.querySelector('h1')?.after(button);
  }
  for (const link of chart.querySelectorAll('.tool-link:not(:has(canvas))')) {
    const shape = link.hash.slice(2);
    if (!Object.hasOwn(steps, shape)) continue;
    const image = h('canvas', { 'aria-hidden': 'true', 'data-shape': shape });
    link.prepend(image);
    paint(image);
  }
}

new MutationObserver(() => {
  if (chart.dataset.tool === 'home') enhanceHome();
}).observe(chart, { childList: true, subtree: true });
new MutationObserver(decorate).observe(chart, { childList: true });
decorate();

function identify() {
  for (const option of band.querySelectorAll('select option[value]:not([value=""])')) {
    option.textContent += ' · ' + option.value.slice(0, 8);
  }
}
new MutationObserver(identify).observe(band, { childList: true });
identify();
