"""Funnel, weekly retention and project ranking from an exported events CSV (see tools/export_events.py
for the PostHog query that makes the same columns). Writes site/data/report.json for the report page.

Usage: python3 tools/report.py exports/simulated-2026-12-16.csv --source simulated --out site/data/report.json
"""
import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

LANGS = ("fr", "de", "pt")


def parse_time(value):
    value = value.strip().replace(" ", "T")
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    t = datetime.fromisoformat(value)
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def week_start(t):
    day = t.astimezone(timezone.utc).date()
    return day - timedelta(days=day.weekday())


def language(path):
    first = path.strip("/").split("/")[0]
    return first if first in LANGS else "en"


def is_project_page(path):
    parts = path.strip("/").split("/")
    if parts and parts[0] in LANGS:
        parts = parts[1:]
    return len(parts) == 2 and parts[0] == "projects"


def build(rows, source, csv_name):
    rows = sorted(rows, key=lambda r: r["_t"])
    weeks = sorted({week_start(r["_t"]) for r in rows})
    first_week = weeks[0]
    week_list = [first_week + timedelta(weeks=i) for i in range((weeks[-1] - first_week).days // 7 + 1)]

    visitors = defaultdict(lambda: {"weeks": set(), "project": False, "demo": False, "langs": set()})
    pageviews_by_week = Counter()
    demos = Counter()
    project_views = Counter()
    filters = Counter()
    lang_views = Counter()
    for r in rows:
        v = visitors[r["distinct_id"]]
        w = week_start(r["_t"])
        v["weeks"].add(w)
        if r["event"] == "$pageview":
            pageviews_by_week[w] += 1
            lang_views[language(r["pathname"])] += 1
            if is_project_page(r["pathname"]):
                v["project"] = True
                project_views[r["pathname"].strip("/").split("/")[-1]] += 1
        elif r["event"] == "demo_started":
            v["demo"] = True
            demos[r["slug"]] += 1
        elif r["event"] == "filter_used":
            filters["runs in the browser" if r["live"] == "true" else (r["kind"] or "all")] += 1

    n = len(visitors)
    with_project = sum(1 for v in visitors.values() if v["project"])
    with_demo = sum(1 for v in visitors.values() if v["demo"])
    funnel = [
        {"step": "Visited any page", "visitors": n},
        {"step": "Opened a project page", "visitors": with_project},
        {"step": "Pressed Try it here", "visitors": with_demo},
    ]
    for step in funnel:
        step["share_of_first"] = round(step["visitors"] / n, 4) if n else 0

    cohorts = []
    for i, w in enumerate(week_list):
        members = [v for v in visitors.values() if min(v["weeks"]) == w]
        if not members:
            cohorts.append({"week": w.isoformat(), "size": 0, "returned": []})
            continue
        returned = []
        for k in range(1, len(week_list) - i):
            target = week_list[i + k]
            returned.append(sum(1 for v in members if target in v["weeks"]))
        cohorts.append({"week": w.isoformat(), "size": len(members), "returned": returned})

    eligible = sum(c["size"] for c in cohorts if len(c["returned"]) >= 1)
    back_next = sum(c["returned"][0] for c in cohorts if len(c["returned"]) >= 1)
    returning = sum(1 for v in visitors.values() if len(v["weeks"]) > 1)
    return {
        "source": source,
        "csv": csv_name,
        "events": len(rows),
        "event_counts": dict(Counter(r["event"] for r in rows)),
        "first_event": rows[0]["_t"].isoformat(),
        "last_event": rows[-1]["_t"].isoformat(),
        "visitors": n,
        "funnel": funnel,
        "week_one_return": {"eligible": eligible, "returned": back_next,
                            "share": round(back_next / eligible, 4) if eligible else 0},
        "returning_visitors": returning,
        "cohorts": cohorts,
        "pageviews_by_week": [{"week": w.isoformat(), "pageviews": pageviews_by_week[w]} for w in week_list],
        "top_demos": [{"slug": s, "starts": c} for s, c in demos.most_common(8)],
        "top_project_pages": [{"slug": s, "views": c} for s, c in project_views.most_common(8)],
        "filters": [{"filter": f, "uses": c} for f, c in filters.most_common()],
        "languages": [{"lang": l, "pageviews": lang_views[l]} for l in ("en",) + LANGS],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--source", required=True, choices=["simulated", "posthog-export"])
    ap.add_argument("--out", default="site/data/report.json")
    args = ap.parse_args()
    rows = []
    with open(args.csv, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            r["_t"] = parse_time(r["timestamp"])
            rows.append(r)
    report = build(rows, args.source, Path(args.csv).name)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, indent=1)
        f.write("\n")
    print(f"{report['events']} events, {report['visitors']} visitors -> {args.out}")
    for step in report["funnel"]:
        print(f"  {step['step']}: {step['visitors']} ({step['share_of_first']:.1%})")
    w = report["week_one_return"]
    print(f"  came back the next week: {w['returned']} of {w['eligible']} ({w['share']:.1%})")


if __name__ == "__main__":
    main()
