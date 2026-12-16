// Product analytics with PostHog, off unless one build setting is given: NEXT_PUBLIC_POSTHOG_KEY.
// With the setting empty, the built pages hold no PostHog call and the browser never asks for the PostHog code.
// Nothing here reads a name, an e-mail address or any text a visitor types, and session recording is off.

/** The project API key of the PostHog project (public by design: it can only send events). Empty means off. */
export const POSTHOG_KEY = process.env.NEXT_PUBLIC_POSTHOG_KEY ?? '';
/** Where events go. The free PostHog cloud in the US unless the build says otherwise. */
export const POSTHOG_HOST = process.env.NEXT_PUBLIC_POSTHOG_HOST || 'https://us.i.posthog.com';

export const analyticsEnabled = (key: string = POSTHOG_KEY) => /^phc_[A-Za-z0-9]+$/.test(key);

/** The events the site sends besides page views. Each carries only the names below, never free text. */
export const EVENTS = {
  demoStarted: 'demo_started', // "Try it here" pressed on a project page: { slug }
  filterUsed: 'filter_used', // a filter button on the first page: { kind, live }
} as const;

/** Keeps the path of an address and drops the query string and the fragment, which could carry anything. */
export function cleanUrl(value: unknown): unknown {
  if (typeof value !== 'string') return value;
  try {
    const url = new URL(value);
    return `${url.origin}${url.pathname}`;
  } catch {
    return value.split(/[?#]/)[0];
  }
}

/** Keys of campaign and ad-click parameters. posthog-js copies these from the address into its own properties. */
const CAMPAIGN_KEY = /(^|_)(utm_[a-z]+|gclid|gad_source|gclsrc|dclid|gbraid|wbraid|fbclid|msclkid|twclid|li_fat_id|mc_cid|igshid|ttclid)$/;

function cleanProperties(properties: Record<string, unknown>) {
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(properties)) {
    if (CAMPAIGN_KEY.test(key)) continue;
    out[key] = typeof value === 'string' && /^https?:\/\//i.test(value) ? cleanUrl(value) : value;
  }
  return out;
}

/**
 * Runs on every event before it leaves the browser. Every property that holds a web address loses its query
 * string and fragment (posthog-js sends the page address under several names, such as $current_url and
 * $session_entry_url, and the referrer under others), and campaign parameters are dropped.
 */
export function beforeSend<T extends { properties?: Record<string, unknown>; $set?: Record<string, unknown>; $set_once?: Record<string, unknown> } | null>(event: T): T {
  if (!event) return event;
  if (event.properties) event.properties = cleanProperties(event.properties);
  if (event.$set) event.$set = cleanProperties(event.$set);
  if (event.$set_once) event.$set_once = cleanProperties(event.$set_once);
  return event;
}

/** The options for posthog.init(). Every one of them is checked in test/analytics.test.ts. */
export const POSTHOG_OPTIONS = {
  api_host: POSTHOG_HOST,
  person_profiles: 'never', // anonymous events only: no person records, no identify()
  persistence: 'localStorage', // no cookies; a random id in this browser so returning visits can be counted
  respect_dnt: true, // a browser that sends Do Not Track sends nothing
  capture_pageview: 'history_change', // one page view per page, also for client-side navigation
  capture_pageleave: false,
  autocapture: false, // no clicks or text read from the page; only the page views and the two events above
  disable_session_recording: true,
  disable_surveys: true,
  disable_product_tours: true,
  disable_conversations: true,
  disable_web_experiments: true,
  capture_heatmaps: false,
  capture_dead_clicks: false,
  capture_exceptions: false,
  capture_performance: false,
  advanced_disable_flags: true, // no feature flags or remote configuration
  disable_external_dependency_loading: true, // no further scripts from PostHog
  save_referrer: false,
  save_campaign_params: false,
  mask_all_text: true,
  mask_all_element_attributes: true,
  before_send: beforeSend,
} as const;
