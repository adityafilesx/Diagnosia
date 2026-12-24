import { signedIn } from './session.js';
// The shared router owns patient state, permissions, forms and report generation.
// Enhance only the current view and keep every clinical control attached.
import { h } from '../js/care/ui.js';
import { STAGES } from '../js/care/catalogue.js';
import { steps } from './steps.js';

const main = document.querySelector('#main');
const band = document.querySelector('#wristband');
const tools = STAGES.flatMap((stage) => stage.tools.map((tool) => ({ ...tool, stage: stage.title })));
// The router reads the latest hash on startup. Don't start a second render
// during its asynchronous profile fetch.
addEventListener('hashchange', (event) => {
  if (!document.querySelector('#rail a')) event.stopImmediatePropagation();
});
function artwork(id) {
  return h('span', { class: 'instrument', 'aria-hidden': 'true', 'data-shape': id });
}
function jump(label, target) {
  if (!target) return null;
  return h(
    'button',
    {
      class: 'quiet jump',
      'aria-label': label,
      type: 'button',
      onclick: () => {
        if (target.tabIndex < 0) target.tabIndex = -1;
        target.focus({ preventScroll: true });
        target.scrollIntoView({ block: 'start' });
      },
    },
    label,
  );
}
function uploads(route) {
  const input = main.querySelector('input[type=file]');
  if (!input) return;
  const prescription = route === 'prescription';
  if (!prescription) input.accept = 'application/pdf,image/jpeg,image/png';
  const consent = main.querySelector('.consent-row input');
  const notice = main.querySelector('#no-medicine-list');
  if (notice) input.setAttribute('aria-describedby', notice.id);
  const clear = h(
    'button',
    {
      class: 'quiet clear-files',
      type: 'button',
      hidden: true,
      onclick: () => {
        input.value = '';
        input.dispatchEvent(new Event('change', { bubbles: true }));
        input.focus();
      },
    },
    prescription ? 'Clear photos' : 'Clear file',
  );
  input.closest('label').after(clear);
  input.addEventListener('change', () => {
    clear.hidden = !input.files.length;
    if (consent) consent.checked = false;
  });
  input.closest('.sheet').classList.add('file-sheet');
}
function setLabel(field, text) {
  const label = field?.closest('label');
  if (label?.firstChild?.nodeType === Node.TEXT_NODE) label.firstChild.textContent = text;
}
function shortcuts(route) {
  const find = (selector) => main.querySelector(selector);
  switch (route) {
    case 'diagnofast': {
      const form = find('.queue-layout [name=form_id]');
      const abha = find('[name=abha_id]');
      setLabel(abha, 'ABHA ID (optional, simulated)');
      setLabel(form, 'Specialty form');
      return [jump('New interview', form), jump('View queue', find('.queue-toolbar input'))];
    }
    case 'clinscribe': {
      const title = find('.stage-panel:has([name=encounter]) h2');
      if (title) title.textContent = 'Set up a consultation';
      return [jump('Consultation', find('.stage-area')), jump('Session history', find('.history-columns'))];
    }
    case 'lablens': {
      uploads(route);
      return [jump('Reports', find(':scope > .section-head')), jump('Trends', find(':scope > h2'))];
    }
    case 'prescription':
      uploads(route);
      return [jump('Go to photos', find('input[type=file]'))];
    case 'referrals': {
      // Only collapse a fresh, empty composer. Do not close a draft when tabs update.
      const composer = find('#new-referral');
      if (composer && ![...composer.querySelectorAll('textarea')].some((field) => field.value))
        composer.open = false;
      return [jump('Track referrals', find('.referral-lists'))];
    }
    case 'discharge': {
      const destination = find('.start-panel [name=destination]');
      setLabel(destination, 'Discharge destination');
      if (destination) destination.placeholder = 'For example, home';
      return [jump('View board', find('.start-panel ~ .section-head'))];
    }
    default:
      return [];
  }
}
function toolHeader(title, tool) {
  const header = h(
    'div',
    { class: 'studio-stage no-print' },
    h('span', { class: 'eyebrow' }, tool.stage),
    artwork(tool.id),
  );
  title.before(header);
  const help = h(
    'details',
    { class: 'studio-help' },
    h('summary', {}, 'How ' + tool.label + ' works'),
    h(
      'ol',
      {},
      steps[tool.id].map((line) => h('li', {}, line)),
    ),
  );
  const picker = band.querySelector('select');
  const actions = shortcuts(tool.id);
  if (picker && !picker.value && title.nextElementSibling?.matches('.empty'))
    actions.unshift(jump('Choose a patient', picker));
  const intro = main.querySelector(':scope > .lede') || title;
  intro.after(h('div', { class: 'studio-controls no-print' }, ...actions, help));
  for (const link of main.querySelectorAll('a[href$="_hiw.html"]')) link.href = 'guide.html#' + tool.id;
}
// Only explicit empty states may be rendered as numeric zero. Unknown or
// future messages must not imply that no urgent work is outstanding.
const zeroMessages = new Set([
  'No urgent interviews waiting',
  'Nobody is in an interview',
  'Every report is reviewed',
  'No referral is overdue',
  'No discharge task is overdue',
]);
function dashboard() {
  const search = main.querySelector('.patient-list')?.parentElement.querySelector('input[type=search]');
  if (search && !main.querySelector('.studio-find')) {
    const shortcut = jump('Find a patient', search);
    shortcut.classList.add('studio-find');
    main.querySelector('h1').after(shortcut);
    search.placeholder = 'Search by name';
  }
  for (const link of main.querySelectorAll('.tool-link:not(:has(.instrument))')) {
    const id = link.hash.slice(2);
    if (Object.hasOwn(steps, id)) link.prepend(artwork(id));
  }
  for (const item of main.querySelectorAll('.work-item.quiet-item:not(:has(.work-count))')) {
    // Never present a failed or unavailable count as a zero.
    const unknown = !zeroMessages.has(item.querySelector('.muted')?.textContent);
    if (unknown) item.classList.add('unavailable');
    item.prepend(h('span', { class: 'work-count', 'aria-hidden': 'true' }, unknown ? '—' : '0'));
  }
}
function labelAccount() {
  const link = document.querySelector('#who');
  const name = link.querySelector('.account-name');
  const initials = link.querySelector('.initials');
  if (name && initials) {
    // Separate the two inline runs for speech input as well as visually.
    name.textContent = ' ' + name.textContent.trim();
    link.setAttribute('aria-label', initials.textContent + name.textContent + ' account');
  }
}
new MutationObserver(labelAccount).observe(document.querySelector('#who'), { childList: true });

function render() {
  const title = main.querySelector(':scope > h1');
  if (!title || main.querySelector('.requisition')) return;
  const route = main.dataset.tool;
  if (route === 'home') {
    dashboard();
    return;
  }
  if (title.dataset.styled) return;
  const tool = tools.find((t) => t.id === route);
  if (!tool) return;
  title.dataset.styled = 'true';
  toolHeader(title, tool);
}
function distinguishRecords() {
  for (const option of band.querySelectorAll('select option[value]:not([value=""]):not([data-identified])')) {
    option.dataset.identified = 'true';
    option.textContent += ' · ' + option.value.slice(0, 8);
  }
}
new MutationObserver(render).observe(main, { childList: true, subtree: true });
new MutationObserver(distinguishRecords).observe(band, { childList: true });
distinguishRecords();
render();

try {
  if (await signedIn()) {
    await import('../js/care/app.js');
  } else {
    location.replace('login.html?next=' + encodeURIComponent('care.html' + location.hash));
  }
} catch {
  main.replaceChildren(
    h('h1', {}, 'Workspace unavailable'),
    h('p', { role: 'alert' }, 'Check your connection and try again.'),
    h('button', { onclick: () => location.reload() }, 'Retry'),
  );
}
