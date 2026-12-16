Showcase analytics - PostHog behind one setting with no personal data, and a funnel and retention report from exported events | TypeScript, posthog-js, Next.js, Playwright, Python, GitHub Actions

- Added PostHog to a Next.js static site behind one build setting, with anonymous events only, no cookies and no session recording; 26 of 26 browser checks confirm what is sent, including nothing at all with Do Not Track or the key empty.
- Found with a test visit that posthog-js sent query strings in session properties, fixed the event filter to clean every address and drop campaign parameters, and added a test (16 of 16 site tests pass).
- Built a funnel and weekly retention report from a CSV export; 454 of 454 events from 120 scripted visitors arrived, and a fresh run reproduces the same report.

Skills it proves: product analytics (event design, funnels, retention cohorts), privacy by default, posthog-js, TypeScript, Next.js, esbuild, Playwright, Python, static report pages, GitHub Actions and Pages.
