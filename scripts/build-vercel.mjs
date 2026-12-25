// Vercel publishes a read-only copy. The FastAPI app still serves web/ unchanged.
import { cpSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';

const output = 'dist';
mkdirSync(output, { recursive: true });
for (const dir of ['css', 'icons', 'images']) {
  cpSync('web/' + dir, output + '/' + dir, { recursive: true });
}

const pages = [
  'index.html', 'privacy.html', 'terms_of_service.html',
  'diagnofast_hiw.html', 'prescription_analyzer_hiw.html', 'login.html',
];
for (const page of pages) {
  let html = readFileSync('web/' + page, 'utf8');
  // A static deployment has no sessions, demo accounts or patient database.
  html = html.replace(/<script src="(?:\.\/)?js\/(?:site|judge|auth|login)\.js"><\/script>/g, '');
  if (page === 'login.html') {
    html = html.replace('Sign in to continue your care.',
      'This preview is read-only. Sign-in and clinical tools require a connected Curai server.')
      .replaceAll(/<(input|button|select) /g, '<$1 disabled ');
  }
  if (page === 'index.html' && process.env.VERCEL_PROJECT_PRODUCTION_URL) {
    const origin = new URL('https://' + process.env.VERCEL_PROJECT_PRODUCTION_URL).origin;
    // Team aliases can require SSO. Give the project owner a way to open
    // and copy the public URL without hardcoding a domain in the repository.
    writeFileSync(output + '/live.html', `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Open Curai</title>
<meta name="robots" content="noindex">
<meta name="referrer" content="no-referrer">
<meta http-equiv="refresh" content="0;url=${origin}/"></head>
<body><a href="${origin}/">Open the public Curai homepage</a></body></html>`);
    html = html.replace('</head>', '<link rel="canonical" href="' + origin + '/">\n   </head>');
  }
  if (page === 'index.html' && /^[a-f0-9]{40}$/.test(process.env.VERCEL_GIT_COMMIT_SHA)) {
    html = html.replace('</head>', '<meta name="revision" content="' + process.env.VERCEL_GIT_COMMIT_SHA + '">\n   </head>');
  }
  for (const [, path] of html.matchAll(/<script src="(?:\.\/)?(js\/[\w.-]+\.js)"/g)) {
    cpSync('web/' + path, output + '/' + path);
  }
  writeFileSync(output + '/' + page, html);
}
