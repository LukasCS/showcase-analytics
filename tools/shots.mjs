// Screenshots of the report page (1280x800), light and dark, opened from the disk. Usage: node tools/shots.mjs
import path from 'node:path';
import { chromium } from 'playwright';
const base = 'file://' + path.resolve(path.dirname(new URL(import.meta.url).pathname), '..', 'site', 'index.html');
const browser = await chromium.launch();
const shots = [
  ['shots/showcase-analytics-1.png', 'light', 0],
  ['shots/showcase-analytics-2.png', 'light', 760],
  ['shots/showcase-analytics-3.png', 'dark', 1450],
];
for (const [file, scheme, y] of shots) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, colorScheme: scheme });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(base);
  await page.evaluate((top) => window.scrollTo(0, top), y);
  await page.waitForTimeout(200);
  await page.screenshot({ path: file });
  console.log(file, scheme, errors.length ? `errors: ${errors.join('; ')}` : 'no page errors');
  await page.close();
}
await browser.close();
