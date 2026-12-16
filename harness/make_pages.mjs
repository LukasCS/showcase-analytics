// Writes the test pages: a copy of the showcase's flow (first page with the filter, one page per project with
// "Try it here", the same in fr, de and pt) built from the showcase's own content/projects.ts.
// They are not the showcase's design; they exist to drive posthog-js the way the showcase does.
// Usage: node harness/make_pages.mjs /path/to/showcase
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const showcase = path.resolve(process.argv[2] ?? '../showcase');
const { projects, kinds } = await import(pathToFileURL(path.join(showcase, 'content', 'projects.ts')).href);
const out = path.resolve(path.dirname(fileURLToPath(import.meta.url)), 'pages');
fs.rmSync(out, { recursive: true, force: true });
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const LANGS = ['en', 'fr', 'de', 'pt'];
const prefix = (lang) => (lang === 'en' ? '' : `/${lang}`);

function page(lang, title, body) {
  return `<!doctype html><html lang="${lang}"><head><meta charset="utf-8"><title>${esc(title)}</title>
<link rel="stylesheet" href="/harness.css"></head><body>
<header><a href="${prefix(lang)}/">Found Skills (test copy)</a> <span class="langs">${LANGS.map((l) => `<a href="${prefix(l)}/" hreflang="${l}">${l.toUpperCase()}</a>`).join(' ')}</span></header>
<main>${body}</main>
<script src="/config.js"></script><script src="/analytics.js"></script>
<script>const a = window.showcaseAnalytics; a.start(window.HARNESS.key, window.HARNESS.host);
document.querySelectorAll('[data-filter]').forEach((b) => b.addEventListener('click', () => {
  const f = JSON.parse(b.dataset.filter); a.track(a.EVENTS.filterUsed, f); history.replaceState(null, '', location.pathname + (f.kind ? '?kind=' + f.kind : ''));
}));
const demo = document.querySelector('[data-demo]');
if (demo) demo.addEventListener('click', () => { a.track(a.EVENTS.demoStarted, { slug: demo.dataset.demo }); demo.textContent = 'Running'; });
</script></body></html>
`;
}

for (const lang of LANGS) {
  const dir = path.join(out, prefix(lang));
  fs.mkdirSync(dir, { recursive: true });
  const filters = [`<button data-filter='{"kind":null,"live":false}'>All</button>`,
    ...kinds.map((k) => `<button data-filter='{"kind":"${k}","live":false}'>${k}</button>`),
    `<button data-filter='{"kind":null,"live":true}'>Runs in the browser</button>`].join(' ');
  const cards = projects.map((p) => `<li><a href="${prefix(lang)}/projects/${p.slug}/">${esc(p.name)}</a></li>`).join('\n');
  fs.writeFileSync(path.join(dir, 'index.html'), page(lang, 'Found Skills', `<div class="filters">${filters}</div><ul class="cards">${cards}</ul>`));
  for (const p of projects) {
    const pd = path.join(dir, 'projects', p.slug);
    fs.mkdirSync(pd, { recursive: true });
    const demo = p.live?.embed ? `<button data-demo="${p.slug}">Try it here</button>` : '<p>No demo in the page.</p>';
    fs.writeFileSync(path.join(pd, 'index.html'), page(lang, p.name, `<h1>${esc(p.name)}</h1><p>${esc(p.tagline)}</p>${demo}`));
  }
}
fs.writeFileSync(path.join(out, 'harness.css'), 'body{font:15px system-ui;margin:20px}header{margin-bottom:12px}.cards{columns:3}button{margin:2px}\n');
fs.writeFileSync(path.join(out, 'projects.json'), JSON.stringify(projects.map((p) => ({ slug: p.slug, demo: Boolean(p.live?.embed) }))));
console.log(`test pages for ${projects.length} projects in ${LANGS.length} languages in harness/pages/`);
