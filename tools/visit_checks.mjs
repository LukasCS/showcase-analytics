// Single visits used by tools/see_it_run.py and tools/showcase_build_check.py. Prints one JSON object with what each visit saw.
// Usage: node tools/visit_checks.mjs <mode> <base>
//   normal : two visits from one browser, the first with a query string (an e-mail address in it) and a referrer
//   bot    : the default headless browser, which posthog-js treats as a bot
//   dnt    : a browser that says Do Not Track
//   off    : the server gives an empty key (analytics off)
import { chromium } from 'playwright';
const [mode, base] = process.argv.slice(2);
const UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/160.0.0.0 Safari/537.36';
const full = { channel: 'chromium', args: ['--disable-blink-features=AutomationControlled'] };
const browser = await chromium.launch(mode === 'bot' ? {} : full);
const context = await browser.newContext(mode === 'bot' ? {} : { userAgent: UA });
if (mode === 'dnt') await context.addInitScript(() => Object.defineProperty(Navigator.prototype, 'doNotTrack', { get: () => '1' }));
const page = await context.newPage();
const requests = [];
const errors = [];
page.on('request', (r) => requests.push(r.url().replace(base, '')));
page.on('pageerror', (e) => errors.push(e.message));
const storedId = () => page.evaluate(() => { const k = Object.keys(localStorage).find((x) => x.startsWith('ph_')); return k ? JSON.parse(localStorage[k]).distinct_id : null; });

await page.goto(`${base}/?utm_source=newsletter&email=someone%40example.com#top`, { referer: 'https://news.example.org/post?id=7' });
// "game" on the test pages, "Games" on the showcase's own English page.
await page.click('button:text-is("game"), button:text-is("Games")');
await page.goto(`${base}/projects/login-lab/?ref=abc`);
// data-demo on the test pages, the start button of the showcase's Demo section on its own pages.
const demo = await page.$('[data-demo], .demo-off button');
if (demo) await demo.click();
const firstId = await storedId();
await page.goto('about:blank');
await page.waitForTimeout(500);
await page.goto(`${base}/de/projects/terremoto/`); // a second visit, same browser
const secondId = await storedId();
await page.goto('about:blank');
await page.waitForTimeout(500);
const cookies = await context.cookies();
await browser.close();
console.log(JSON.stringify({ mode, demoButton: Boolean(demo), firstId, secondId, cookies: cookies.length, requests, errors }));
