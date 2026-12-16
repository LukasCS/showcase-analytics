// The analytics code of the showcase site (lib/analytics.ts, copied unchanged from the patch) with posthog-js,
// bundled for the test pages. The test pages call start() with the key the stand-in server gives them.
import posthog from 'posthog-js';
import { analyticsEnabled, EVENTS, POSTHOG_OPTIONS } from './showcase-lib/analytics';

declare global {
  interface Window { showcaseAnalytics: unknown }
}

window.showcaseAnalytics = {
  EVENTS,
  start(key: string, host: string) {
    if (!analyticsEnabled(key)) return false;
    posthog.init(key, { ...POSTHOG_OPTIONS, api_host: host });
    return true;
  },
  track(event: string, properties: Record<string, string | boolean | null>) {
    if (posthog.__loaded) posthog.capture(event, properties);
  },
};
