import { signedIn } from './session.js';

const next = new URLSearchParams(location.search).get('next') || '';
const destination = /^care\.html(#\/[a-z0-9/-]*)?$/.test(next) ? next : 'care.html';
const signup = document.querySelector('#signUpButton');
const signin = document.querySelector('#signInButton');
signup.addEventListener('click', () => document.querySelector('#role').focus());
signedIn()
  .then((active) => {
    if (active) location.replace(destination);
  })
  .catch(() => {
    // The sign-in form remains usable if the initial session check is offline.
  });

for (const form of document.forms) {
  const submit = form.querySelector('[type=submit]');
  const label = submit.textContent;
  const error = form.querySelector('[role=alert]');
  const registering = form.id === 'signUpForm';
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (submit.disabled) return;
    error.hidden = true;
    submit.disabled = signup.disabled = signin.disabled = true;
    submit.textContent = registering ? 'Creating account…' : 'Signing in…';
    form.setAttribute('aria-busy', 'true');
    const fields = new FormData(form);
    const body = { email: fields.get('email'), password: fields.get('password') };
    if (registering)
      Object.assign(body, {
        role: fields.get('role'),
        first_name: fields.get('fName'),
        last_name: fields.get('lName'),
      });
    try {
      const response = await fetch(registering ? '/api/auth/register' : '/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (response.ok) {
        location.replace(destination);
        return;
      }
      const data = await response.json().catch(() => ({}));
      error.textContent = typeof data.detail === 'string' ? data.detail : 'Check your details and try again.';
    } catch {
      error.textContent = 'Could not reach the server. Check your connection and try again.';
    }
    submit.disabled = signup.disabled = signin.disabled = false;
    submit.textContent = label;
    form.removeAttribute('aria-busy');
    error.tabIndex = -1;
    error.hidden = false;
    error.focus();
  });
}
