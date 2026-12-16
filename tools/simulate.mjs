// Scripted visitors for the test pages. Each visitor is one Chromium browser context, so the anonymous id
// that posthog-js keeps in localStorage stays the same across that visitor's visits, as it would for a
// returning person. The browser clock is set to dates spread over eight weeks, so the report has weeks to
// compare. Everything here is invented: the visitors, their choices and their dates. Seeded, so a rerun
// makes the same visits.
//
// posthog-js drops events from browsers that look automated: a user agent or browser brand that says
// HeadlessChrome, or navigator.webdriver set to true. So the visitors run the full Chromium build in its new
// headless mode (brand Chromium), with an ordinary desktop Chrome user agent and the automation flag off.
// tools/see_it_run.py checks separately that an automated-looking browser sends nothing.
//
// Usage: node tools/simulate.mjs --base http://127.0.0.1:8082 --visitors 120 --out runs/sim-actions.jsonl
import fs from 'node:fs';
import { chromium } from 'playwright';

const arg = (name, fallback) => { const i = process.argv.indexOf(`--${name}`); return i > 0 ? process.argv[i + 1] : fallback; };
const BASE = arg('base', 'http://127.0.0.1:8082');
const VISITORS = Number(arg('visitors', 120));
const OUT = arg('out', 'runs/sim-actions.jsonl');
const PARALLEL = Number(arg('parallel', 6));
export const FIRST_DAY = Date.UTC(2026, 9, 19, 12); // Monday 19 October 2026
export const WEEKS = 8;
const UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/160.0.0.0 Safari/537.36';

function mulberry32(seed) {
  return () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const rand = mulberry32(82);
const pick = (list) => list[Math.floor(rand() * list.length)];
const projects = JSON.parse(fs.readFileSync(new URL('../harness/pages/projects.json', import.meta.url)));
// Popularity: a fixed shuffled order with weight 1/(rank+1), so a few projects get most visits.
const ranked = [...projects].sort(() => rand() - 0.5);
const weights = ranked.map((_, i) => 1 / (i + 1));
const total = weights.reduce((a, b) => a + b, 0);
function pickProject() { let r = rand() * total; for (let i = 0; i < ranked.length; i++) { r -= weights[i]; if (r <= 0) return ranked[i]; } return ranked[0]; }
const KINDS = ['game', 'tool', 'library', 'backend', 'learning'];

// Plan every visit first (so the random choices do not depend on browser timing), then run them.
const plans = [];
for (let v = 0; v < VISITORS; v++) {
  const firstWeek = Math.min(WEEKS - 1, Math.floor(rand() * rand() * 1.6 * WEEKS) ); // more visitors early on
  const lang = rand() < 0.7 ? 'en' : pick(['fr', 'de', 'pt']);
  const visits = [];
  let keep = 0.38;
  for (let w = firstWeek; w < WEEKS; w++) {
    if (w > firstWeek && rand() > keep) { if (rand() < 0.5) break; else continue; }
    if (w > firstWeek) keep *= 0.8;
    const day = FIRST_DAY + (w * 7 + Math.floor(rand() * 7)) * 86400e3 + Math.floor(rand() * 10 * 3600e3);
    const steps = [];
    const gap = () => 15e3 + Math.floor(rand() * 60e3); // seconds between steps, planned so a rerun is the same
    const direct = rand() < 0.3;
    if (!direct) {
      steps.push({ go: 'home' });
      if (rand() < 0.35) steps.push({ gap: gap(), filter: rand() < 0.2 ? { kind: null, live: true } : { kind: pick(KINDS), live: false } });
    }
    const projectVisits = direct ? 1 : (rand() < 0.62 ? (rand() < 0.25 ? 2 : 1) : 0);
    for (let k = 0; k < projectVisits; k++) {
      const p = pickProject();
      steps.push({ gap: gap(), go: 'project', slug: p.slug });
      if (p.demo && rand() < 0.55) steps.push({ gap: gap(), demo: p.slug });
    }
    visits.push({ week: w, start: day, steps });
  }
  plans.push({ visitor: v, lang, visits });
}

const browser = await chromium.launch({ channel: 'chromium', args: ['--disable-blink-features=AutomationControlled'] });
const out = fs.createWriteStream(OUT);
const log = (row) => out.write(JSON.stringify(row) + '\n');
const prefix = (lang) => (lang === 'en' ? '' : `/${lang}`);

async function runVisitor(plan) {
  const context = await browser.newContext({ userAgent: UA, viewport: { width: 1280, height: 800 } });
  const page = await context.newPage();
  for (const visit of plan.visits) {
    let now = visit.start;
    const tick = async () => { now += step.gap; await page.clock.setFixedTime(now); };
    let step;
    await page.clock.setFixedTime(now);
    for (step of visit.steps) {
      if (step.go === 'home') {
        await page.goto(`${BASE}${prefix(plan.lang)}/`);
        log({ visitor: plan.visitor, week: visit.week, action: 'pageview', path: `${prefix(plan.lang)}/`, at: now });
      } else if (step.go === 'project') {
        await tick();
        const path = `${prefix(plan.lang)}/projects/${step.slug}/`;
        await page.goto(`${BASE}${path}`);
        log({ visitor: plan.visitor, week: visit.week, action: 'pageview', path, at: now });
      } else if (step.filter) {
        await tick();
        const label = step.filter.live ? 'Runs in the browser' : step.filter.kind;
        await page.click(`button:text-is("${label}")`);
        log({ visitor: plan.visitor, week: visit.week, action: 'filter_used', kind: step.filter.kind, live: step.filter.live, at: now });
      } else if (step.demo) {
        await tick();
        await page.click('[data-demo]');
        log({ visitor: plan.visitor, week: visit.week, action: 'demo_started', slug: step.demo, at: now });
      }
      await page.waitForTimeout(120);
    }
    await page.goto('about:blank'); // leaving the page makes posthog-js send what it holds
    await page.waitForTimeout(250);
  }
  await context.close();
}

const queue = [...plans];
await Promise.all(Array.from({ length: PARALLEL }, async () => { while (queue.length) await runVisitor(queue.shift()); }));
await browser.close();
out.end();
const visits = plans.reduce((n, p) => n + p.visits.length, 0);
console.log(`visitors ${plans.length}, visits ${visits}, actions logged to ${OUT}`);
