"""Builds the showcase itself (Next.js static export) with the three patches, and checks what its pages send.

    python3 tools/showcase_build_check.py --showcase /path/to/showcase-clone

see_it_run.py checks the patched analytics code on test pages built from the showcase's project list. This script
checks the real site instead: it installs the showcase's own packages (npm ci from its package-lock.json), runs
`npm run build` twice, once with no key and once with a test key that points at the local stand-in for PostHog,
and visits the built pages in Chromium. Exit 0 = every check passed.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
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
from harness_lib import NODE_ENV, free_port, node, stand_in  # noqa: E402
from see_it_run import ALLOWED_KEYS, CAMPAIGN, patched_clone, read_events  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""), flush=True)


def build(clone: Path, env_extra: dict):
    env = {k: v for k, v in NODE_ENV.items() if not k.startswith("NEXT_PUBLIC_POSTHOG")}
    env.update(env_extra)
    shutil.rmtree(clone / "out", ignore_errors=True)
    shutil.rmtree(clone / ".next", ignore_errors=True)
    run = subprocess.run(["npm", "run", "build"], cwd=clone, env=env, capture_output=True, text=True)
    pages = sorted((clone / "out").rglob("*.html")) if (clone / "out").exists() else []
    return run, pages


def text_of(folder: Path, suffix: str):
    return "".join(p.read_text(encoding="utf-8", errors="replace") for p in folder.rglob(f"*{suffix}"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--showcase", required=True)
    args = ap.parse_args()
    work = Path(tempfile.mkdtemp(prefix="showcase-build-"))
    try:
        clone = patched_clone(Path(args.showcase), work)
        ci = subprocess.run(["npm", "ci", "--no-audit", "--no-fund"], cwd=clone, env=NODE_ENV, capture_output=True, text=True)
        check("npm ci installs the showcase's own packages from its package-lock.json", ci.returncode == 0, ci.stdout.strip().splitlines()[-1] if ci.stdout.strip() else ci.stderr[-200:])
        version = json.loads((clone / "node_modules" / "next" / "package.json").read_text(encoding="utf-8"))["version"]
        ph = json.loads((clone / "node_modules" / "posthog-js" / "package.json").read_text(encoding="utf-8"))["version"]
        print(f"      next {version}, posthog-js {ph}")

        run, pages = build(clone, {})
        check("npm run build with no key (analytics off)", run.returncode == 0 and pages, f"{len(pages)} HTML pages" if pages else run.stderr[-300:] + run.stdout[-300:])
        off = work / "out-off"
        shutil.move(str(clone / "out"), off)
        keys = sorted(set(re.findall(r"phc_[A-Za-z0-9]+", text_of(off, ".js") + text_of(off, ".html"))))
        check("the build with no key holds no project key", not keys, ", ".join(keys))

        port = free_port()
        key = "phc_buildcheck"
        run, pages = build(clone, {"NEXT_PUBLIC_POSTHOG_KEY": key, "NEXT_PUBLIC_POSTHOG_HOST": f"http://127.0.0.1:{port}/ingest"})
        check("npm run build with a test key pointing at the local stand-in", run.returncode == 0 and pages, f"{len(pages)} HTML pages" if pages else run.stderr[-300:] + run.stdout[-300:])
        on = clone / "out"
        js = text_of(on, ".js")
        check("the build with the key holds the key, session recording off and person profiles never",
              key in js and "disable_session_recording" in js and '"never"' in js)

        rec = work / "normal.jsonl"
        with stand_in(rec, key, pages=on, port=port) as base:
            visit = node("tools/visit_checks.mjs", "normal", base)
        seen = json.loads(visit.stdout.strip().splitlines()[-1]) if visit.returncode == 0 and visit.stdout.strip() else {}
        check("the built pages open and the visit script runs (home, a filter, a project page, Try it here, a German page)",
              visit.returncode == 0 and seen.get("demoButton") and not seen.get("errors"), (visit.stderr[-300:] or "; ".join(seen.get("errors", [])[:2])))
        events = read_events(rec)
        names = [e["event"].get("event") for e in events]
        check("a visit sends page views, filter_used and demo_started", {"$pageview", "filter_used", "demo_started"} <= set(names),
              f"{len(events)} events: {', '.join(sorted(set(n for n in names if n)))}")
        posts = [p for p in map(json.loads, rec.with_suffix(".paths.jsonl").open(encoding="utf-8")) if p["path"].startswith("/ingest")] if rec.with_suffix(".paths.jsonl").exists() else []
        endpoints = {p["path"].split("?")[0] for p in posts}
        check("every request to PostHog goes to the event endpoint only", endpoints == {"/ingest/e/"}, ", ".join(sorted(endpoints)))
        check("no cookies in the browser and none sent", seen.get("cookies") == 0 and not any(p.get("cookie") for p in posts), f"{seen.get('cookies')} cookies")
        check("the anonymous id stays the same on a second visit", seen.get("firstId") and seen.get("firstId") == seen.get("secondId"))
        props = [e["event"].get("properties", {}) for e in events]
        with_query = [f"{k}={v}" for p in props for k, v in p.items() if isinstance(v, str) and re.match(r"https?://", v) and re.search(r"[?#]", v)]
        check("no property holds an address with a query string or fragment", not with_query, "; ".join(with_query[:3]))
        check("no e-mail address anywhere in the events", not any("example.com" in json.dumps(e) for e in events))
        check("no campaign parameters", not any(CAMPAIGN.search(k) for p in props for k in p))
        unknown = sorted({k for p in props for k in p} - ALLOWED_KEYS)
        check("only known property names", not unknown, ", ".join(unknown))
        check("no person data and session recording disabled",
              not any(k in e["event"] for e in events for k in ("$set", "$set_once")) and "$identify" not in names
              and all(p.get("$process_person_profile") is False and p.get("$recording_status") == "disabled" for p in props))

        for mode, folder, what in (("bot", on, "an automated-looking browser sends nothing"),
                                   ("dnt", on, "a browser that says Do Not Track sends nothing"),
                                   ("off", off, "the build with no key sends nothing and stores no id")):
            rec = work / f"{mode}.jsonl"
            with stand_in(rec, key if mode != "off" else "", pages=folder) as base:
                run = node("tools/visit_checks.mjs", mode, base)
            seen = json.loads(run.stdout.strip().splitlines()[-1]) if run.returncode == 0 and run.stdout.strip() else {}
            paths = rec.with_suffix(".paths.jsonl")
            posts = [p for p in map(json.loads, paths.open(encoding="utf-8")) if p["path"].startswith("/ingest")] if paths.exists() else []
            outside = [r for r in seen.get("requests", []) if "posthog" in r.lower()]
            ok = run.returncode == 0 and not posts and not read_events(rec) and not outside
            if mode == "off":
                ok = ok and seen.get("firstId") is None
            check(what, ok, f"{len(posts)} requests to the stand-in's PostHog address, {len(outside)} to a posthog.com address")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print(f"\n{sum(results)} of {len(results)} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
