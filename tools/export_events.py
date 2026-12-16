"""Turns the stand-in server's record into the same CSV that the PostHog query below exports.

The laptop session (account PostHog) runs this query in PostHog's SQL editor and saves the result as CSV;
tools/report.py reads either file the same way.

    SELECT event, distinct_id, timestamp, properties.$pathname AS pathname,
           properties.slug AS slug, properties.kind AS kind, properties.live AS live
    FROM events
    WHERE event IN ('$pageview', 'demo_started', 'filter_used')
      AND timestamp >= now() - INTERVAL 8 WEEK
    ORDER BY timestamp

Usage: python3 tools/export_events.py runs/events.jsonl exports/simulated-2026-12-16.csv
"""
import csv
import json
import sys

COLUMNS = ["event", "distinct_id", "timestamp", "pathname", "slug", "kind", "live"]
EVENTS = {"$pageview", "demo_started", "filter_used"}


def main(record, out):
    rows = []
    for line in open(record, encoding="utf-8"):
        event = json.loads(line)["event"]
        if event.get("event") not in EVENTS:
            continue
        props = event.get("properties", {})
        live = props.get("live")
        rows.append({
            "event": event["event"],
            "distinct_id": props.get("distinct_id", ""),
            "timestamp": event.get("timestamp", ""),
            "pathname": props.get("$pathname", ""),
            "slug": props.get("slug") or "",
            "kind": props.get("kind") or "",
            "live": "" if live is None else str(live).lower(),
        })
    rows.sort(key=lambda r: r["timestamp"])
    with open(out, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} events written to {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
