#!/usr/bin/env python3
"""Does the app start? The way a person starts it, with no browser needed.

    python tools/smoke.py                 this folder
    python tools/smoke.py --python-flag=-S   as if no packages were installed

Runs run.py on a free port, asks it for the page, the app's own script and
/api/health, then stops it and waits for it to be gone. It writes no records.
Stdlib only, so it runs on a machine that has nothing but Python.
"""
from __future__ import annotations

import argparse
import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class App:
    """run.py, running. Use as a context manager: it is always stopped."""

    def __init__(self, root: Path = ROOT, flags=(), env: dict | None = None,
                 wait: float = 60):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self._log = tempfile.TemporaryFile()
        self.proc = subprocess.Popen(
            [sys.executable, *flags, "run.py", "--no-browser", "--port", str(self.port)],
            cwd=str(root), env=env, stdout=self._log, stderr=subprocess.STDOUT)
        end = time.time() + wait
        while time.time() < end and self.proc.poll() is None:
            try:
                if self.ask("GET", "/api/health")[0] == 200:
                    return
            except OSError:
                time.sleep(0.2)
        self.close()
        raise RuntimeError(f"the app did not start\n{self.output()}")

    def ask(self, method: str, path: str, body: bytes | None = None,
            headers: dict | None = None) -> tuple[int, bytes]:
        req = urllib.request.Request(self.base + path, data=body, method=method,
                                     headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, exc.read()

    def stop(self) -> int:
        """Ask it to stop, as closing the app does. Returns its exit code."""
        self.ask("POST", "/api/quit", b"")
        return self.proc.wait(timeout=20)

    def output(self) -> str:
        self._log.seek(0)
        return self._log.read().decode("utf-8", "replace")

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        self._log.close()
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--python-flag", action="append", default=[])
    args = ap.parse_args()
    bad = []
    with App(flags=args.python_flag) as app:
        for path, want in (("/", b"<title>Toon Anvil"), ("/app.js", b"import "),
                           ("/api/health", b'"app": "toon-anvil"')):
            status, body = app.ask("GET", path)
            ok = status == 200 and want in body
            print(f"  {'ok  ' if ok else 'FAIL'} GET {path}  {status}, {len(body):,} bytes")
            if not ok:
                bad.append(path)
        print(f"       version {json.loads(body).get('version')}")
        code = app.stop()
        print(f"  {'ok  ' if code == 0 else 'FAIL'} stopped, exit code {code}")
        if code or bad:
            print(app.output())
    return 1 if bad or code else 0


if __name__ == "__main__":
    raise SystemExit(main())
