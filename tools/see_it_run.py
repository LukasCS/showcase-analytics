"""Checks that the PostHog setup of the showcase works and sends only what it should. Exit 0 = every check passed.

    python3 tools/see_it_run.py --showcase /path/to/showcase-clone

1. The three patches apply to the showcase at its base commit and its analytics tests pass there.
2. The test pages and the bundle build from that patched clone, and the bundle holds the patched analytics code.
3. In Chromium, against the local stand-in server: a visit sends its events and nothing else (no cookies, no
   session recording, no feature flags, no query strings, no campaign parameters, only known property names),
   and the anonymous id stays the same on a second visit.
4. Nothing is sent by an automated-looking browser, by a browser that says Do Not Track, or with the key empty.
5. The committed CSV, report.json and page data rebuild exactly from the committed stand-in record.
6. The report page opens with no errors and shows the "Simulated data" label.
"""
import argparse
import filecmp
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from harness_lib import NODE_ENV, ROOT, node, stand_in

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


BASE_COMMIT = "d8091ceba463c9366dc8334eadf2c0ff40befb5f"
ALLOWED_KEYS = {
    "$browser", "$browser_language", "$browser_language_prefix", "$browser_version", "$config_defaults",
    "$configured_session_timeout_ms", "$current_url", "$device_id", "$device_type", "$host", "$initialization_time",
    "$insert_id", "$is_identified", "$lib", "$lib_custom_api_host", "$lib_rate_limit_remaining_tokens", "$lib_version",
    "$os", "$pageview_id", "$pathname", "$process_person_profile", "$raw_user_agent", "$recording_status",
    "$screen_height", "$screen_width", "$sdk_debug_extensions_init_method", "$sdk_debug_extensions_init_time_ms",
    "$sdk_dist_channel", "$session_entry_host", "$session_entry_pathname", "$session_entry_referrer",
    "$session_entry_referring_domain", "$session_entry_url", "$session_id", "$time", "$timezone", "$timezone_offset",
    "$viewport_height", "$viewport_width", "$window_id", "distinct_id", "kind", "live", "slug", "title", "token",
    "$prev_pageview_pathname", "$prev_pageview_id", "$prev_pageview_duration", "$referrer", "$referring_domain",
}
CAMPAIGN = re.compile(r"(^|_)(utm_[a-z]+|gclid|fbclid|msclkid)$")
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""), flush=True)
    return ok


def read_events(record: Path):
    return [json.loads(line) for line in record.open(encoding="utf-8")] if record.exists() else []


def patched_clone(showcase: Path, work: Path):
    target = work / "showcase"
    subprocess.run(["git", "clone", "-q", "-c", "core.autocrlf=false", "--no-checkout", str(showcase), str(target)], check=True)  # files byte for byte, also where Git turns LF into CRLF (Windows)
    subprocess.run(["git", "-C", str(target), "checkout", "-q", BASE_COMMIT], check=True)
    subprocess.run(["git", "-C", str(target), "-c", "user.name=LukasCS", "-c", "user.email=212008074+LukasCS@users.noreply.github.com", "am", "-q",
                    *sorted(str(p) for p in (ROOT / "showcase-patch").glob("*.patch"))], check=True)
    return target


AUTHOR = "LukasCS <212008074+LukasCS@users.noreply.github.com>"
SKIP_DIRS = {"node_modules", ".git", ".upstream", "__pycache__", "pages"}
ALLOWED_MAIL = re.compile(r"(212008074\+LukasCS@users\.noreply\.github\.com|[\w.%+-]+@example\.(com|org))$")


def repo_files():
    for path in ROOT.rglob("*"):
        if path.is_file() and not (set(path.relative_to(ROOT).parts) & SKIP_DIRS) and path.suffix != ".png":
            yield path


def repo_checks():
    words = ["Co-" + "Authored-By", "Generated " + "with", "Clau" + "de", "Anthro" + "pic"]
    hits = [f"{p.relative_to(ROOT)}: {w}" for p in repo_files() for w in words if w.lower() in p.read_text(encoding="utf-8", errors="replace").lower()]
    check("no attribution or co-author lines in any file", not hits, "; ".join(hits[:3]))
    mails = {m for p in repo_files() for m in re.findall(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+", p.read_text(encoding="utf-8", errors="replace"))}
    other = sorted(m for m in mails if not ALLOWED_MAIL.match(m) and not m.split("@")[1][0].isdigit())
    check("no e-mail address in the files but the commit author's (and example.com test addresses)", not other, ", ".join(other[:5]))
    if (ROOT / ".git").exists():
        log = subprocess.run(["git", "-C", str(ROOT), "log", "--format=%an <%ae>|%cn <%ce>|%B%x00"], capture_output=True, text=True).stdout
        commits = [c for c in log.split("\x00") if c.strip()]
        people = {part for c in commits for part in c.strip().split("|")[:2]}
        check("every commit authored and committed by " + AUTHOR, people == {AUTHOR}, f"{len(commits)} commits")
        check("no attribution lines in commit messages", not any(w.lower() in log.lower() for w in words))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--showcase", help="a clone of github.com/LukasCS/showcase that has the base commit")
    args = ap.parse_args()
    work = Path(tempfile.mkdtemp(prefix="see-it-run-"))
    try:
        showcase = Path(args.showcase) if args.showcase else None
        if not showcase:
            showcase = work / "upstream"
            subprocess.run(["git", "clone", "-q", "https://github.com/LukasCS/showcase", str(showcase)], check=True)
        repo_checks()
        clone = patched_clone(showcase, work)
        check("the three patches apply to the showcase at its base commit", (clone / "lib" / "analytics.ts").exists())
        test = subprocess.run(["node", "--test", "test/analytics.test.ts"], cwd=clone, capture_output=True, text=True)
        passed = re.search(r"(?:#|\u2139) pass (\d+)", test.stdout)
        failed = re.search(r"(?:#|\u2139) fail (\d+)", test.stdout)
        check("showcase analytics tests pass on the patched clone", test.returncode == 0 and failed and failed.group(1) == "0",
              f"{passed.group(1) if passed else '?'} passed")
        full = subprocess.run(["node", "--test", *sorted(str(p.relative_to(clone)) for p in (clone / "test").glob("*.test.ts"))],
                              cwd=clone, capture_output=True, text=True)
        fp = re.search(r"(?:#|\u2139) pass (\d+)", full.stdout)
        check("all showcase tests pass on the patched clone", full.returncode == 0, f"{fp.group(1) if fp else '?'} passed")
        check("harness/showcase-lib/analytics.ts is the patched file, unchanged",
              filecmp.cmp(clone / "lib" / "analytics.ts", ROOT / "harness" / "showcase-lib" / "analytics.ts", shallow=False))

        pages = node("harness/make_pages.mjs", str(clone))
        check("test pages built from the patched showcase's project list", pages.returncode == 0, pages.stdout.strip())
        bundle = subprocess.run(["npm", "run", "-s", "bundle"], cwd=ROOT, env=NODE_ENV, capture_output=True, text=True)
        js = (ROOT / "harness" / "pages" / "analytics.js")
        check("analytics bundle built with esbuild", bundle.returncode == 0 and js.exists(), f"{js.stat().st_size if js.exists() else 0} bytes")
        text = js.read_text(encoding="utf-8") if js.exists() else ""
        check("bundle holds the patched options (session recording off, person profiles never)",
              "disable_session_recording" in text and '"never"' in text)

        rec = work / "normal.jsonl"
        with stand_in(rec, "phc_seeitrun") as base:
            visit = node("tools/visit_checks.mjs", "normal", base)
        seen = json.loads(visit.stdout.strip().splitlines()[-1]) if visit.returncode == 0 else {}
        events = read_events(rec)
        names = [e["event"].get("event") for e in events]
        check("a visit sends page views, filter_used and demo_started", {"$pageview", "filter_used", "demo_started"} <= set(names),
              f"{len(events)} events: {', '.join(sorted(set(names)))}")
        posts = [p for p in map(json.loads, rec.with_suffix(".paths.jsonl").open(encoding="utf-8")) if p["path"].startswith("/ingest")]
        endpoints = {p["path"].split("?")[0] for p in posts}
        check("every request to PostHog goes to the event endpoint only (no recording, flags or config calls)",
              endpoints == {"/ingest/e/"}, ", ".join(sorted(endpoints)))
        check("no cookies in the browser and none sent", seen.get("cookies") == 0 and not any(p.get("cookie") for p in posts),
              f"{seen.get('cookies')} cookies")
        check("the anonymous id stays the same on a second visit", seen.get("firstId") and seen.get("firstId") == seen.get("secondId"))
        props = [e["event"].get("properties", {}) for e in events]
        with_query = [f"{k}={v}" for p in props for k, v in p.items() if isinstance(v, str) and re.match(r"https?://", v) and re.search(r"[?#]", v)]
        check("no property holds an address with a query string or fragment (the visit's address had an e-mail address in it)",
              not with_query, "; ".join(with_query[:3]))
        check("no e-mail address anywhere in the events", not any("example.com" in json.dumps(e) for e in events))
        check("no campaign parameters", not any(CAMPAIGN.search(k) for p in props for k in p))
        unknown = sorted({k for p in props for k in p} - ALLOWED_KEYS)
        check("only known property names", not unknown, ", ".join(unknown))
        check("no person data: no $set, $set_once or identify, person processing off",
              not any(k in e["event"] for e in events for k in ("$set", "$set_once")) and "$identify" not in names
              and all(p.get("$process_person_profile") is False for p in props))
        check("session recording reported as disabled", all(p.get("$recording_status") == "disabled" for p in props))

        for mode, key, what in (("bot", "phc_seeitrun", "an automated-looking browser (HeadlessChrome) sends nothing"),
                                ("dnt", "phc_seeitrun", "a browser that says Do Not Track sends nothing"),
                                ("off", "", "with the key empty nothing is sent and no id is stored")):
            rec = work / f"{mode}.jsonl"
            with stand_in(rec, key) as base:
                run = node("tools/visit_checks.mjs", mode, base)
            seen = json.loads(run.stdout.strip().splitlines()[-1]) if run.returncode == 0 else {}
            posts = [p for p in map(json.loads, rec.with_suffix(".paths.jsonl").open(encoding="utf-8")) if p["path"].startswith("/ingest")]
            ok = run.returncode == 0 and not posts and not read_events(rec)
            if mode == "off":
                ok = ok and seen.get("firstId") is None
            check(what, ok, f"{len(posts)} requests to the stand-in's PostHog address")

        csv_out = work / "export.csv"
        subprocess.run([sys.executable, str(ROOT / "tools" / "export_events.py"), str(ROOT / "runs" / "events.jsonl"), str(csv_out)], check=True, capture_output=True)
        committed_csv = ROOT / "exports" / "simulated-2026-12-16.csv"
        check("exports/simulated-2026-12-16.csv rebuilds exactly from runs/events.jsonl", filecmp.cmp(csv_out, committed_csv, shallow=False))
        rep = work / "report.json"
        subprocess.run([sys.executable, str(ROOT / "tools" / "report.py"), str(committed_csv), "--source", "simulated", "--out", str(rep)], check=True, capture_output=True)
        check("site/data/report.json rebuilds exactly from the CSV", filecmp.cmp(rep, ROOT / "site" / "data" / "report.json", shallow=False))
        before = (ROOT / "site" / "data" / "data.js").read_text(encoding="utf-8")
        subprocess.run([sys.executable, str(ROOT / "tools" / "build_site.py")], check=True, capture_output=True)
        check("site/data/data.js rebuilds exactly", (ROOT / "site" / "data" / "data.js").read_text(encoding="utf-8") == before)

        page = node("tools/page_check.mjs")
        lines = [l for l in page.stdout.splitlines() if l.strip()]
        info = json.loads(lines[-1]) if page.returncode == 0 and lines else {}
        check("report page opens with no errors", page.returncode == 0 and not info.get("errors"), "; ".join(info.get("errors", [])))
        check("report page shows the Simulated data label", "Simulated data" in info.get("banner", ""), info.get("banner", ""))
        check("report page draws 4 tiles, 3 funnel steps and 8 retention rows",
              info.get("tiles") == 4 and info.get("funnel") == 3 and info.get("retentionRows") == 8,
              f"{info.get('tiles')} tiles, {info.get('funnel')} steps, {info.get('retentionRows')} rows")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    total = len(results)
    print(f"\n{sum(results)} of {total} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
