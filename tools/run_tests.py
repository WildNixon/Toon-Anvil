#!/usr/bin/env python3
"""The Python tests, several files at a time.

    python tools/run_tests.py                 every file in tests/
    python tools/run_tests.py table find      only test_table.py and test_find.py
    python tools/run_tests.py --jobs 2        two at a time (default: 4, or one per core)
    python tools/run_tests.py --part 1/2      the first half; 2/2 is the rest

The same tests as `python -m unittest discover -s tests -t .`, which goes on
working. Each file gets a process of its own, so nothing is shared between
two files that run at once. A file that is red is printed in full. So is one
that ran no test at all or that never ended: both are red.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT_S = 600          # the slowest file takes under two minutes


def test_files(root: Path = ROOT) -> list[Path]:
    """What `discover` finds, the biggest first: a long one started last would
    be waited for alone."""
    return sorted((root / "tests").rglob("test*.py"), key=lambda p: -p.stat().st_size)


def part_of(files: list, part: str) -> list:
    """`2/3` is every third file from the second on. The parts together are all
    of them, each once, and with the biggest first they take about as long."""
    try:
        k, n = (int(x) for x in part.split("/"))
    except ValueError:
        k, n = 0, 0
    if not 1 <= k <= n:
        raise ValueError(f"a part is 1/2 or 2/2, not {part}")
    return files[k - 1::n]


def run_file(path: Path, root: Path = ROOT, timeout: float = TIMEOUT_S) -> dict:
    module = ".".join(path.relative_to(root).with_suffix("").parts)
    t0, late = time.monotonic(), False
    # A file and not a pipe: a browser left behind would hold a pipe open.
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen([sys.executable, "-m", "unittest", "-v", module],
                                cwd=str(root), stdout=log, stderr=subprocess.STDOUT)
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            code, late = proc.wait(), True
        log.seek(0)
        said = log.read().decode("utf-8", "replace")
    ran = re.findall(r"^Ran (\d+) tests? in", said, re.M)
    skipped = re.findall(r"^(?:OK|FAILED) \(.*?skipped=(\d+)", said, re.M)
    tests = int(ran[-1]) if ran else 0
    why = "it never ended" if late else "red" if code else "" if tests else "it ran no test"
    return {"name": path.stem, "tests": tests, "skipped": int(skipped[-1]) if skipped else 0,
            "seconds": time.monotonic() - t0, "why": why, "said": said}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("only", nargs="*", help="files to run: `table` is tests/test_table.py")
    ap.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1))
    ap.add_argument("--part", default="1/1", help="one of several parts, like 1/2")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")      # Windows prints in an old code page, and a red file is printed whole
    files = test_files()
    if args.only:
        files = [p for p in files if p.stem in {f"test_{n}" for n in args.only}]
        if len(files) != len(set(args.only)):
            ap.error("there is no such test file")
    try:
        files = part_of(files, args.part)
    except ValueError as err:
        ap.error(str(err))
    t0, done = time.monotonic(), []
    with ThreadPoolExecutor(max(1, args.jobs)) as pool:
        for job in as_completed([pool.submit(run_file, p) for p in files]):
            got = job.result()
            done.append(got)
            if got["why"]:
                print(f"\n{got['said']}")
            print(f"  {'FAIL' if got['why'] else 'ok  '} {got['name']:<24} {got['tests']:>4} tests "
                  f"{got['seconds']:>6.1f} s  {got['why']}", flush=True)
    red = [got["name"] for got in done if got["why"]]
    print(f"\n{sum(g['tests'] for g in done)} tests in {len(done)} files, "
          f"{sum(g['skipped'] for g in done)} skipped, {time.monotonic() - t0:.0f} s")
    print(f"RED: {', '.join(red)}" if red else "GREEN")
    return 1 if red else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
