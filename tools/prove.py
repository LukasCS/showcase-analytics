"""Re-measures every number the README states, from the committed files. Exit 0 = all match.

    python3 tools/prove.py                       # from the committed CSV, record and action log
    python3 tools/prove.py --rerun               # also runs the 120 scripted visitors again and compares
    python3 tools/prove.py --showcase PATH       # also runs the showcase's tests with the patches applied
"""
import argparse
import csv
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

# Windows: npm and npx are .cmd files that subprocess finds only by full path, and program
# output is UTF-8 while Python reads it as the Windows code page by default.
if sys.platform == "win32":
    import shutil as _shutil
    _subprocess_run = subprocess.run
    _subprocess_popen = subprocess.Popen

    def _win_args(cmd, kw):
        if isinstance(cmd, (list, tuple)) and cmd and not kw.get("shell"):
            found = _shutil.which(str(cmd[0]))
            if found:
                cmd = [found, *cmd[1:]]
        if kw.get("text") or kw.get("universal_newlines"):
            kw.setdefault("encoding", "utf-8")
            kw.setdefault("errors", "replace")
        return cmd, kw

    def _run(cmd, *args, **kw):
        cmd, kw = _win_args(cmd, kw)
        return _subprocess_run(cmd, *args, **kw)

    class _Popen(_subprocess_popen):
        def __init__(self, cmd, *args, **kw):
            cmd, kw = _win_args(cmd, kw)
            super().__init__(cmd, *args, **kw)

    subprocess.run = _run
    subprocess.Popen = _Popen


sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness_lib import ROOT  # noqa: E402

README_CLAIMS = {
    "visitors": 120,
    "events": 454,
    "opened_project_share": "84.2%",
    "demo_share": "59.2%",
    "next_week": (42, 108, "38.9%"),
    "showcase_build": ("263 pages", "18 of 18"),
}
ok_all = True


def claim(name, expected, measured):
    global ok_all
    ok = expected == measured
    ok_all &= ok
    print(f"{'PASS' if ok else 'FAIL'}  {name}: README says {expected}, measured {measured}")


def measure(csv_path: Path):
    sys.path.insert(0, str(ROOT / "tools"))
    from report import build, parse_time
    rows = []
    with csv_path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            r["_t"] = parse_time(r["timestamp"])
            rows.append(r)
    return build(rows, "simulated", csv_path.name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rerun", action="store_true")
    ap.add_argument("--showcase")
    args = ap.parse_args()
    rep = measure(ROOT / "exports" / "simulated-2026-12-16.csv")
    pct = lambda x: f"{x * 100:.1f}%"
    claim("visitors (anonymous ids)", README_CLAIMS["visitors"], rep["visitors"])
    claim("events in the export", README_CLAIMS["events"], rep["events"])
    claim("opened a project page", README_CLAIMS["opened_project_share"], pct(rep["funnel"][1]["share_of_first"]))
    claim('pressed "Try it here"', README_CLAIMS["demo_share"], pct(rep["funnel"][2]["share_of_first"]))
    w = rep["week_one_return"]
    claim("came back the next week", README_CLAIMS["next_week"], (w["returned"], w["eligible"], pct(w["share"])))

    actions = Counter(json.loads(l)["action"] for l in (ROOT / "runs" / "sim-actions.jsonl").open(encoding="utf-8"))
    arrived = Counter(json.loads(l)["event"].get("event") for l in (ROOT / "runs" / "events.jsonl").open(encoding="utf-8"))
    sent = sum(actions.values())
    got = arrived["$pageview"] + arrived["demo_started"] + arrived["filter_used"]
    claim("scripted actions that arrived as events", f"{sent} of {sent}", f"{got} of {sent}")
    claim("arrived events match the actions by type", True,
          actions["pageview"] == arrived["$pageview"] and actions["demo_started"] == arrived["demo_started"] and actions["filter_used"] == arrived["filter_used"])

    build_log = (ROOT / "runs" / "showcase-build-2026-12-16.log").read_text(encoding="utf-8")
    pages = re.search(r"build with a test key pointing at the local stand-in\s+\((\d+) HTML pages\)", build_log)
    checks = re.search(r"(\d+) of (\d+) checks passed", build_log)
    claim("showcase's own build with the patches (pages, checks)", README_CLAIMS["showcase_build"],
          (f"{pages.group(1)} pages" if pages else None, f"{checks.group(1)} of {checks.group(2)}" if checks else None))

    if args.showcase:
        with tempfile.TemporaryDirectory() as tmp:
            clone = Path(tmp) / "showcase"
            subprocess.run(["git", "clone", "-q", "-c", "core.autocrlf=false", "--no-checkout", args.showcase, str(clone)], check=True)  # files byte for byte, also where Git turns LF into CRLF (Windows)
            subprocess.run(["git", "-C", str(clone), "checkout", "-q", "d8091ceba463c9366dc8334eadf2c0ff40befb5f"], check=True)
            subprocess.run(["git", "-C", str(clone), "-c", "user.name=LukasCS", "-c", "user.email=212008074+LukasCS@users.noreply.github.com", "am", "-q",
                            *sorted(str(p) for p in (ROOT / "showcase-patch").glob("*.patch"))], check=True)
            t = subprocess.run(["node", "--test", *sorted(str(p.relative_to(clone)) for p in (clone / "test").glob("*.test.ts"))],
                               cwd=clone, capture_output=True, text=True)
            passed = re.search(r"(?:#|\u2139) pass (\d+)", t.stdout)
            failed = re.search(r"(?:#|\u2139) fail (\d+)", t.stdout)
            claim("showcase tests with the patches", "16 of 16", f"{passed.group(1)} of {int(passed.group(1)) + int(failed.group(1))}")
    else:
        print("not run  showcase tests (give --showcase PATH)")

    if args.rerun:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(ROOT / "tools" / "run_simulation.py"), "--out", tmp], check=True, capture_output=True)
            again = json.loads((Path(tmp) / "site" / "data" / "report.json").read_text(encoding="utf-8"))
            committed = json.loads((ROOT / "site" / "data" / "report.json").read_text(encoding="utf-8"))
            same = all(again[k] == committed[k] for k in committed if k != "csv")
            claim("a fresh run of the 120 scripted visitors gives the same report", True, same)
    else:
        print("not run  fresh simulation (give --rerun)")
    print("\nall numbers match" if ok_all else "\nSOME NUMBERS DO NOT MATCH")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
