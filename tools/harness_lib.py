"""Shared helpers for see_it_run.py and prove.py: start the stand-in server and run Node scripts."""
import contextlib
import os
import socket
import subprocess
import sys
import time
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


ROOT = Path(__file__).resolve().parent.parent
NODE_ENV = {**os.environ, "PLAYWRIGHT_BROWSERS_PATH": os.environ.get("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache" / "ms-playwright"))}
if not Path(NODE_ENV["PLAYWRIGHT_BROWSERS_PATH"]).exists():
    NODE_ENV.pop("PLAYWRIGHT_BROWSERS_PATH")  # CI: Playwright's own default place


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def stand_in(record: Path, key: str, pages: Path | None = None, port: int | None = None):
    port = port or free_port()
    for f in (record, record.with_suffix(".paths.jsonl")):
        f.unlink(missing_ok=True)
    proc = subprocess.Popen([sys.executable, str(ROOT / "standin" / "capture_server.py"), "--port", str(port), "--record", str(record), "--key", key, *(["--pages", str(pages)] if pages else [])],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), timeout=0.2):
            break
        time.sleep(0.1)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        proc.terminate()
        proc.wait()


def node(script, *args, timeout=600):
    return subprocess.run(["node", str(ROOT / script), *args], cwd=ROOT, env=NODE_ENV, capture_output=True, text=True, timeout=timeout)
