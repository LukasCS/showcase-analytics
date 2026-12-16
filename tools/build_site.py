"""Builds site/data/data.js (the report page's data) from site/data/report.json and the stand-in record.

The page reads a script file rather than fetching JSON, so it also opens straight from the disk.
Usage: python3 tools/build_site.py [--record runs/events.jsonl]
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def privacy_summary(record: Path):
    events = [json.loads(line) for line in record.open(encoding="utf-8")]
    keys = Counter()
    addresses_with_query = 0
    addresses = 0
    endpoints = Counter(e["endpoint"] for e in events)
    for row in events:
        for key, value in row["event"].get("properties", {}).items():
            keys[key] += 1
            if isinstance(value, str) and re.match(r"https?://", value):
                addresses += 1
                if "?" in value or "#" in value:
                    addresses_with_query += 1
    sample = next(r["event"] for r in events if r["event"].get("event") == "demo_started")
    paths = [json.loads(line) for line in record.with_suffix(".paths.jsonl").open(encoding="utf-8")]
    return {
        "events": len(events),
        "endpoints": dict(endpoints),
        "property_keys": sorted(keys),
        "addresses": addresses,
        "addresses_with_query": addresses_with_query,
        "requests_with_cookie": sum(1 for p in paths if p.get("cookie")),
        "requests": len(paths),
        "sample_event": sample,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", default=str(ROOT / "runs" / "events.jsonl"))
    args = ap.parse_args()
    report = json.loads((ROOT / "site" / "data" / "report.json").read_text(encoding="utf-8"))
    data = {"report": report, "privacy": privacy_summary(Path(args.record))}
    out = ROOT / "site" / "data" / "data.js"
    out.write_text("window.REPORT_DATA = " + json.dumps(data, indent=1) + ";\n", encoding="utf-8", newline="\n")
    print(f"wrote {out.relative_to(ROOT)}: {report['events']} events, {len(data['privacy']['property_keys'])} property names")


if __name__ == "__main__":
    main()
