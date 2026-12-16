"""Runs the whole simulated report from scratch: stand-in server with a test key, the scripted visitors,
the CSV export, report.json and the page data.

    python3 tools/run_simulation.py                 # writes runs/, exports/ and site/data/
    python3 tools/run_simulation.py --out /tmp/x    # writes the same files under /tmp/x instead (prove.py --rerun)
"""
import argparse
import subprocess
import sys
from pathlib import Path

from harness_lib import ROOT, node, stand_in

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



def run(out: Path, visitors: int):
    (out / "runs").mkdir(parents=True, exist_ok=True)
    (out / "exports").mkdir(parents=True, exist_ok=True)
    (out / "site" / "data").mkdir(parents=True, exist_ok=True)
    record = out / "runs" / "events.jsonl"
    with stand_in(record, "phc_showcasetest") as base:
        sim = node("tools/simulate.mjs", "--base", base, "--visitors", str(visitors), "--out", str(out / "runs" / "sim-actions.jsonl"), timeout=1800)
    print(sim.stdout.strip() or sim.stderr.strip())
    if sim.returncode != 0:
        sys.exit(sim.returncode)
    csv_path = out / "exports" / "simulated-2026-12-16.csv"
    subprocess.run([sys.executable, str(ROOT / "tools" / "export_events.py"), str(record), str(csv_path)], check=True)
    subprocess.run([sys.executable, str(ROOT / "tools" / "report.py"), str(csv_path), "--source", "simulated",
                    "--out", str(out / "site" / "data" / "report.json")], check=True)
    if out == ROOT:
        subprocess.run([sys.executable, str(ROOT / "tools" / "build_site.py")], check=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT))
    ap.add_argument("--visitors", type=int, default=120)
    a = ap.parse_args()
    run(Path(a.out).resolve(), a.visitors)
