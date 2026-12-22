# Showcase analytics

PostHog product analytics for the showcase site ([github.com/LukasCS/showcase](https://github.com/LukasCS/showcase)),
behind one setting, with no personal data and no session recording, and a report page that shows a funnel and weekly
retention from **exported** numbers, not a live dashboard.

**The numbers on the report page are simulated.** 120 scripted visitors (invented by `tools/simulate.mjs`) clicked
through test pages in Chromium, and their events went through the site's real analytics code and posthog-js to a
local stand-in for PostHog. No PostHog account was used and no real visitor is counted. The page says so at the top.

Report page: https://lukascs.github.io/showcase-analytics/ (after this repository is pushed and Pages is turned on;
the same page opens from `site/index.html` on disk).

## What is in it

- `showcase-patch/`: three commits for the showcase repository, made with `git format-patch` against its commit
  `d8091ce`. They add `lib/analytics.ts` and `components/analytics.tsx`, two events (`demo_started` when "Try it
  here" is pressed, with the project's slug, and `filter_used`, with the filter's kind and whether "runs in the
  browser" is on), page views, a README section and the build setting in the Pages workflow.
- `harness/`: the patched `lib/analytics.ts` (copied unchanged), a bundle entry for it and posthog-js, and a script
  that writes test pages copying the showcase's flow (first page with filters, a page per project with "Try it
  here", in English, French, German and Portuguese) from the showcase's own project list.
- `standin/capture_server.py`: a local stand-in for PostHog's capture endpoint that decodes and records what
  posthog-js sends, and logs every request path and cookie header.
- `tools/simulate.mjs`: 120 scripted visitors over eight weeks (19 October to 13 December 2026), seeded so a rerun
  makes the same visits.
- `tools/export_events.py`: the PostHog SQL query for the export, and the same CSV made from the stand-in's record.
- `tools/report.py`: funnel, weekly retention cohorts, most started demos, filter use and languages from the CSV.
- `site/`: the report page (plain HTML, CSS and JavaScript; the data is in `site/data/data.js`).

## The one setting

The analytics code runs only when the build gets `NEXT_PUBLIC_POSTHOG_KEY` (a PostHog project key, which can only
send events). In the showcase's Pages workflow it comes from the repository variable `POSTHOG_KEY`. With it empty the
pages hold no PostHog call and do not load posthog-js.

When on it sends page views and the two events, with these options (all checked by the showcase's
`test/analytics.test.ts`): `person_profiles: 'never'`, `persistence: 'localStorage'` (no cookies), `respect_dnt`,
`autocapture: false`, session recording, surveys, heatmaps, exception and performance capture, feature flags and
extra PostHog scripts all off, and a `before_send` that strips the query string and fragment from every property
holding a web address and drops campaign parameters.

A test visit found that the first version of the patch was not enough: posthog-js also sends the first address of a
visit as `$session_entry_url` and the referrer as `$session_entry_referrer`, with their query strings, and copies
`utm_source` into `$session_entry_utm_source`. The third commit cleans every address property and drops campaign
keys; the check in `tools/see_it_run.py` uses an address with an e-mail address in its query string.

## Run it

```
npm ci && npx playwright install chromium
git clone https://github.com/LukasCS/showcase .upstream/showcase
python3 tools/see_it_run.py --showcase .upstream/showcase    # every check, exit 0 = all pass
python3 tools/showcase_build_check.py --showcase .upstream/showcase   # builds the real site with the patches and checks it
python3 tools/run_simulation.py                               # the 120 visitors again: runs/, exports/, site/data/
```

## Measured numbers

All from runs on 16 December 2026, re-measured by `python3 tools/prove.py --rerun --showcase .upstream/showcase`
(log in `runs/prove-2026-12-16.log`).

| What | Number | Command |
|---|---|---|
| Checks passed | 30 of 30 | `python3 tools/see_it_run.py --showcase .upstream/showcase` (`runs/see-it-run-2026-12-16.log`) |
| The showcase's own site built with the three patches (Next.js static export, checked in Chromium) | 263 pages, 18 of 18 checks passed | `python3 tools/showcase_build_check.py --showcase .upstream/showcase` (`runs/showcase-build-2026-12-16.log`) |
| Showcase tests with the three patches | 16 of 16 (5 of them for analytics) | same, and `node --test "test/*.test.ts"` in the patched showcase |
| Scripted actions that arrived as events | 454 of 454 | `python3 tools/prove.py` |
| Visitors in the simulated export | 120 | `python3 tools/report.py exports/simulated-2026-12-16.csv --source simulated` |
| Opened a project page (simulated) | 84.2% | same |
| Pressed "Try it here" (simulated) | 59.2% | same |
| Came back the next week (simulated) | 42 of 108, 38.9% | same |
| Same report from a fresh run of the 120 visitors | yes | `python3 tools/prove.py --rerun` |

The visitor numbers describe invented visitors. They show that the pipeline counts correctly, not how real people use
the site.

The checks also show: every request to PostHog went to the event endpoint only (no recording, flag or configuration
calls); no cookies; the anonymous id stayed the same on a second visit; no property held an address with a query
string; only known property names; no `$set`, `$set_once` or identify; and nothing was sent by an automated-looking
browser, by a browser that says Do Not Track, or with the key empty.

## Tested versions

posthog-js 1.464.1, esbuild 0.28.2, Playwright 1.66.0 with Chromium 160.0.8195.19 (build 1259), Node.js 22.23.5,
Python 3.13.18. The showcase at commit `d8091ce` (Next.js 16.5.1, React 19.3.1).

## Not run yet

- **A real PostHog project.** Laptop session, with account PostHog (free plan, US cloud): create a project, turn on
  "Discard client IP data", set the showcase repository variable `POSTHOG_KEY` to the project key, then after some
  weeks run the query in `tools/export_events.py` in PostHog's SQL editor, export CSV and run
  `python3 tools/report.py <file>.csv --source posthog-export`.
- **Firefox and WebKit.** Only Chromium was used.

## The real site, built

`tools/showcase_build_check.py` installs the showcase's own packages (`npm ci`), builds the site twice with
`npm run build`, and opens the built pages in Chromium against the local stand-in. With no key, the built pages hold no
project key, send nothing and store no id. With a test key, a visit (home page with an e-mail address in its query
string, the Games filter, a project page and its "Try it here" button, a German page) sends page views, `filter_used`
and `demo_started` to the event endpoint only, with the same checks as above: no cookies, no query strings, no campaign
parameters, only known property names, nothing from an automated-looking browser or with Do Not Track. The "Try it
here" frames load the live demos from lukascs.github.io, which the network where this ran does not allow; that does
not touch PostHog.

## How the test pages differ from the real site

They are plain pages with the showcase's project names, filters and "Try it here" buttons, not its design. The
real site loads posthog-js with a dynamic `import()` in `components/analytics.tsx`; the test pages load one bundle
with posthog-js and the patched `lib/analytics.ts`. The scripted visitors run Chromium in its new headless mode with
an ordinary Chrome user agent and the automation flag off, because posthog-js drops events from browsers that look
automated (one check confirms that drop).

## Data

Invented: the visitors, their clicks and their dates. The project names and slugs are the showcase's own. No
personal data was collected or used.

## Screenshots

![Showcase analytics 1](shots/showcase-analytics-1.png)

![Showcase analytics 2](shots/showcase-analytics-2.png)

![Showcase analytics 3](shots/showcase-analytics-3.png)
