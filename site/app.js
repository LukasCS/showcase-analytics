// Draws the report from window.REPORT_DATA (site/data/data.js, made by tools/build_site.py).
(function () {
  const { report: r, privacy: p } = window.REPORT_DATA;
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const pct = (x) => `${(x * 100).toFixed(1)}%`;
  const day = (iso) => new Date(iso + (iso.length === 10 ? 'T00:00:00Z' : '')).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
  const tip = $('tip');
  const hover = (node, text) => {
    node.addEventListener('mousemove', (ev) => { tip.hidden = false; tip.textContent = text; tip.style.left = `${ev.clientX + 14}px`; tip.style.top = `${ev.clientY + 12}px`; });
    node.addEventListener('mouseleave', () => { tip.hidden = true; });
  };

  const simulated = r.source === 'simulated';
  $('banner').textContent = simulated
    ? 'Simulated data: scripted visitors on test pages, not real people'
    : 'Exported from the PostHog project';
  $('lead').textContent = `${r.visitors} visitors, ${r.events} events, ${day(r.first_event)} to ${day(r.last_event)} 2026. `
    + (simulated ? 'Every visitor and every click here was invented by tools/simulate.mjs and sent through the real posthog-js code of the site.' : '');

  const tiles = [
    [r.visitors, 'visitors (anonymous ids)'],
    [pct(r.funnel[1].share_of_first), 'opened a project page'],
    [pct(r.funnel[2].share_of_first), 'pressed "Try it here"'],
    [pct(r.week_one_return.share), `came back the next week (${r.week_one_return.returned} of ${r.week_one_return.eligible})`],
  ];
  for (const [v, k] of tiles) { const t = el('div', 'tile'); t.append(el('div', 'v', v), el('div', 'k', k)); $('tiles').append(t); }

  function hbars(target, rows, valueText, tipText) {
    const max = Math.max(...rows.map((x) => x.value), 1);
    for (const row of rows) {
      const line = el('div', 'row');
      const track = el('div', 'track');
      const bar = el('div', 'bar');
      bar.style.width = `${(row.value / max) * 100}%`;
      track.append(bar);
      line.append(el('div', 'label', row.label), track, el('div', 'val', valueText(row)));
      hover(line, tipText(row));
      $(target).append(line);
    }
  }
  hbars('funnel', r.funnel.map((s) => ({ label: s.step, value: s.visitors, share: s.share_of_first })),
    (x) => `${x.value} · ${pct(x.share)}`, (x) => `${x.label}: ${x.value} visitors, ${pct(x.share)} of all`);
  hbars('demos', r.top_demos.map((d) => ({ label: d.slug, value: d.starts })), (x) => x.value, (x) => `${x.label}: ${x.value} demo starts`);
  hbars('filters', r.filters.map((f) => ({ label: f.filter, value: f.uses })), (x) => x.value, (x) => `${x.label}: used ${x.value} times`);
  const langName = { en: 'English', fr: 'French', de: 'German', pt: 'Portuguese' };
  const langTotal = r.languages.reduce((a, b) => a + b.pageviews, 0);
  hbars('langs', r.languages.map((l) => ({ label: langName[l.lang], value: l.pageviews })), (x) => x.value,
    (x) => `${x.label}: ${x.value} page views, ${pct(x.value / langTotal)}`);

  // Retention: share of the cohort decides the shade (one blue, light to dark); the count is written in the cell.
  const table = $('retention');
  const head = el('tr');
  head.append(el('th', null, 'First week'), el('th', null, 'Visitors'));
  const most = Math.max(...r.cohorts.map((c) => c.returned.length));
  for (let k = 1; k <= most; k++) head.append(el('th', null, `+${k}`));
  table.append(head);
  for (const c of r.cohorts) {
    const tr = el('tr');
    tr.append(el('th', null, day(c.week)), el('td', 'size', c.size));
    for (let k = 1; k <= most; k++) {
      const n = c.returned[k - 1];
      if (n == null || !c.size) { tr.append(el('td', 'empty', '')); continue; }
      const share = n / c.size;
      const step = Math.min(7, 1 + Math.floor(share * 12));
      const td = el('td', null, n ? `${n}` : '0');
      td.style.background = `var(--seq-${step})`;
      const dark = matchMedia('(prefers-color-scheme: dark)').matches;
      td.style.color = (dark ? step <= 5 : step >= 4) ? '#ffffff' : '#191919';
      hover(td, `${n} of ${c.size} visitors first seen the week of ${day(c.week)} came back ${k} week${k > 1 ? 's' : ''} later (${pct(share)})`);
      tr.append(td);
    }
    table.append(tr);
  }

  const max = Math.max(...r.pageviews_by_week.map((w) => w.pageviews), 1);
  const labels = el('div', 'vlabels');
  const wt = $('weekly-table');
  wt.append(Object.assign(el('tr'), { innerHTML: '<th>Week starting</th><th>Page views</th>' }));
  for (const w of r.pageviews_by_week) {
    const col = el('div', 'col');
    const bar = el('div', 'bar');
    bar.style.height = `${(w.pageviews / max) * 85}%`;
    col.append(el('div', 'num', w.pageviews), bar);
    hover(col, `Week of ${day(w.week)}: ${w.pageviews} page views`);
    $('weekly').append(col);
    labels.append(el('span', null, day(w.week)));
    const tr = el('tr'); tr.append(el('td', null, day(w.week)), el('td', null, w.pageviews)); wt.append(tr);
  }
  $('weekly').setAttribute('aria-label', 'Page views per week: ' + r.pageviews_by_week.map((w) => `${day(w.week)} ${w.pageviews}`).join(', '));
  $('weekly').after(labels);

  $('privacy-text').textContent = `In this run ${p.events} events reached the stand-in server, all at ${Object.keys(p.endpoints).join(', ')} (the event endpoint). `
    + `No request carried a cookie (${p.requests_with_cookie} of ${p.requests}). ${p.addresses} property values were web addresses and ${p.addresses_with_query} of them had a query string or fragment (the scripted visits open plain addresses; tools/see_it_run.py checks a visit whose address has a query string, an e-mail address in it and a referrer). `
    + 'The events carry a random id per browser (distinct_id), the page path, the browser and screen size, and the event\'s own names: slug for demo_started, kind and live for filter_used. '
    + 'There is no name, e-mail address, typed text, session recording or person profile. The IP address is not a property: PostHog sees it on arrival, and "Discard client IP data" in the PostHog project turns it off.';
  $('keys').textContent = p.property_keys.join('  ');
  $('sample').textContent = JSON.stringify(p.sample_event, null, 2);

  $('source-text').textContent = simulated
    ? `The site's own analytics code (lib/analytics.ts from the patch) and posthog-js ${p.sample_event.properties.$lib_version} ran in Chromium on test pages that copy the showcase's flow for its 64 projects in four languages. `
      + `Events went to a local stand-in for PostHog (standin/capture_server.py), were written out as ${r.csv} in the columns of the PostHog query in tools/export_events.py, and tools/report.py made these numbers. `
      + 'To show real numbers: run that query in the PostHog project, export it as CSV and run tools/report.py on it with --source posthog-export.'
    : `Exported from PostHog as ${r.csv} and summed by tools/report.py.`;
})();
