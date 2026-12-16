// Opens site/index.html from the disk (no server), as a visitor would see it on GitHub Pages, and reports what it drew.
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { chromium } from 'playwright';
const file = pathToFileURL(path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', 'site', 'index.html')).href;
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
await page.goto(file);
const info = await page.evaluate(() => ({
  banner: document.getElementById('banner').textContent,
  tiles: document.querySelectorAll('#tiles .tile').length,
  funnel: document.querySelectorAll('#funnel .row').length,
  retentionRows: document.querySelectorAll('#retention tr').length - 1,
}));
await browser.close();
console.log(JSON.stringify({ ...info, errors }));
