// A team or branch alias may be protected even when the production domain is public.
import assert from 'node:assert/strict';
import { setTimeout as wait } from 'node:timers/promises';

const domain = process.env.VERCEL_PROJECT_PRODUCTION_URL;
assert.match(domain ?? '', /^[a-z0-9.-]+$/i, 'Specify the production hostname without the protocol');
const revision = process.env.EXPECTED_REVISION;
assert.match(revision ?? '', /^[0-9a-f]{40}$/);
const origin = 'https://' + domain;

async function get(path) {
  const response = await fetch(origin + path, { redirect: 'manual', signal: AbortSignal.timeout(8000) });
  assert.equal(response.status, 200, path + ' returned HTTP ' + response.status);
  return response.text();
}

for (let attempt = 0; ; attempt++) {
  try {
    const home = await get('/');
    assert.ok(home.includes('<title>Curai</title>') && home.includes('class="hero-heading">Healthcare that is'));
    assert.ok(home.includes('content="' + revision + '"'), 'Expected the latest release');
    assert.ok((await get('/css/index.css')).includes('.hero-heading'));
    assert.ok((await get('/login.html')).includes('read-only'));
    console.log('Verified public Curai frontend at ' + origin + '/');
    break;
  } catch (error) {
    if (attempt >= Number(process.env.RELEASE_RETRIES || 0)) throw error;
    await wait(8000);
  }
}
