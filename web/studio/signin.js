import { animate } from './art.js';

// Keep the shared authentication handlers and redirect allowlist intact.
for (const form of document.forms) {
  const submit = form.querySelector('[type=submit]');
  const error = form.querySelector('[role=alert]');
  form.addEventListener('submit', () => {
    submit.disabled = true;
    form.setAttribute('aria-busy', 'true');
  });
  new MutationObserver(() => {
    if (!error.hidden) {
      submit.disabled = false;
      form.removeAttribute('aria-busy');
      error.tabIndex = -1;
      error.focus();
    }
  }).observe(error, { attributes: true, attributeFilter: ['hidden'] });
}
animate();
