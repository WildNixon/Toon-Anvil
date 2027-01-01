#!/usr/bin/env python3
"""Run the application gym without a person and without a window.

    python tools/gym.py                 # logic + UI tiers, mutations, offline
    python tools/gym.py --logic         # the logic tier only: the fast gate
    python tools/gym.py --no-mutations  # skip the mutation check
    python tools/gym.py --no-offline    # skip the offline reload check
    python tools/gym.py --one-at-a-time # everything in one instance, in order
    python tools/gym.py --fuzz          # also run tools/fuzz.py at the instance
    python tools/gym.py --open          # start an isolated instance and open the
                                        # gym in your browser; ctrl-c stops it
    python tools/gym.py --json out.json # write the graded result as JSON
    python tools/gym.py --keep          # keep the instance directory afterwards

Exit status is 0 only when every bar is met, every mutation was caught, the
app reloads offline with every shell module served from cache, and the fuzz
sweep (if asked for) found nothing. Anything else is 1, with the reason
printed last.

SIDE BY SIDE
------------
The journeys and the mutation check are shared out between instances that run
at the same time, each with its own copy, server and browser context, and the
page joins the shares into one graded result. An instance that dies, hangs or
skips something is red, and what it did not run is listed as failed.

WHAT THIS RUNS AGAINST
----------------------
An isolated copy of the app and its server, in a temporary directory whose name contains
"gym" and "test", served by its own serve.py on a free port. The gym closes
tables and writes records, so it must never point at the data/ a DM is
using; the page itself refuses unless the server's reported data directory
looks disposable, and this is the tool that makes one. The copy is deleted
afterwards unless --keep is given.

The browser is Chromium through Playwright (pip install playwright, then
`playwright install chromium`). With PLAYWRIGHT_CHROMIUM set, or the Claude
Code container's /opt/pw-browsers/chromium present, that executable is used
instead of a downloaded one.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# What a copy holds. A list of what is needed, and not of what to leave out:
# that one took along the user's keys, their books and every other worktree.
NEEDED = ("app", "tools", "examples", "serve.py", "VERSION", "library/_vectors.json")

# Ten minutes for the logic tier alone; the UI tier boots the app forty
# times and the mutation check re-runs the logic tier once per mutation.
TIMEOUT_MS = {"logic": 10 * 60_000, "ui": 30 * 60_000}


# --------------------------------------------------------------------------
# the instance
# --------------------------------------------------------------------------

def build_instance() -> Path:
    """Copy what a server needs somewhere disposable, and nothing else."""
    inst = Path(tempfile.mkdtemp(prefix="toon-anvil-gym-test-"))
    for name in NEEDED:
        src, dest = ROOT / name, inst / name
        if src.is_dir():
            shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
    (inst / "data").mkdir()
    return inst


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def health(base: str) -> dict | None:
    try:
        with urllib.request.urlopen(f"{base}/api/health", timeout=3) as r:
            return json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None


class PortTaken(SystemExit):
    """Another server had the port first, and ours never got it."""


def serve(inst: Path, log_path: Path, tries: int = 5) -> tuple[subprocess.Popen, int]:
    """A server for this instance on a free port. Between asking for a free port and
    the server taking it, another one can: then ours stops by itself and this asks again.
    A server of ours that answers from another folder is still refused."""
    for left in range(tries, 0, -1):
        port = free_port()
        try:
            return start_server(inst, port, log_path), port
        except PortTaken:
            if left == 1:
                raise
    raise AssertionError("unreachable")


def start_server(inst: Path, port: int, log_path: Path) -> subprocess.Popen:
    log = log_path.open("a", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "serve.py", "--port", str(port)],
        cwd=str(inst), stdout=log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        time.sleep(0.25)
        h = health(base)
        if h:
            got = Path(h.get("dataDir", "")).resolve()
            want = (inst / "data").resolve()
            if got != want:
                # Ours could not take the port and has stopped, or is about to: who answers is another server.
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    pass
                if proc.poll() is not None:
                    raise PortTaken(f"port {port} was taken by the server of {got}")
                proc.terminate()
                raise SystemExit(
                    f"ISOLATION BROKEN - refusing to continue.\n"
                    f"  server reports dataDir = {got}\n"
                    f"  expected              = {want}")
            return proc
        if proc.poll() is not None:
            break
    proc.terminate()
    raise SystemExit(f"the server on :{port} never came up - see {log_path}")


class Instance:
    """A copy of the tree with its own server, data folder and logs."""

    def __init__(self) -> None:
        self.path = build_instance()
        self.server_log = self.path / "gym-server.log"
        self.console_log = self.path / "gym-console.log"
        self.proc, port = serve(self.path, self.server_log)
        self.base = f"http://127.0.0.1:{port}"
        print(f"instance {self.path}")
        print(f"serving  {self.base}  (dataDir is isolated)")

    def alive(self) -> bool:
        return self.proc.poll() is None

    def close(self, keep: bool) -> None:
        stop_server(self.proc)
        if keep:
            print(f"\ninstance kept at {self.path}\n  server log:  {self.server_log}\n"
                  f"  console log: {self.console_log}")
        else:
            shutil.rmtree(self.path, ignore_errors=True)


def stop_server(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


# --------------------------------------------------------------------------
# the browser
# --------------------------------------------------------------------------

def chromium_path() -> str | None:
    p = os.environ.get("PLAYWRIGHT_CHROMIUM")
    if p and Path(p).exists():
        return p
    fallback = Path("/opt/pw-browsers/chromium")
    return str(fallback) if fallback.exists() else None


def launch(pw):
    exe = chromium_path()
    kwargs = {"executable_path": exe} if exe else {}
    return pw.chromium.launch(**kwargs)


def tail(path: Path, n: int = 40) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-n:])


# True in the page once it has finished, one way or the other.
FINISHED = "() => Boolean(window.__GYM_DONE || window.__GYM_ERROR)"


def open_gym(browser, base: str, query: str, console_log: Path):
    """Open the gym page in a browser context of its own. It starts by itself."""
    page = browser.new_context(viewport={"width": 1280, "height": 1000}).new_page()
    log = console_log.open("a", encoding="utf-8")
    page.on("console", lambda m: log.write(f"[{m.type}] {m.text}\n"))
    page.on("pageerror", lambda e: log.write(f"[pageerror] {e}\n"))
    page.on("close", lambda _: log.close())
    url = f"{base}/sim/gym.html{query}"
    print(f"  opening {url if len(url) < 100 else url[:97] + '...'}")
    page.goto(url)
    return page


def why_stopped(page, alive) -> str | None:
    """Has this page finished? "" for yes, the reason if it never will, else None."""
    try:
        page.wait_for_function(FINISHED, timeout=500)
    except Exception as exc:                                     # noqa: BLE001
        if type(exc).__name__ != "TimeoutError":
            return f"the page stopped: {str(exc).splitlines()[0]}"
        return None if alive() else "its server stopped"
    error = page.evaluate("() => window.__GYM_ERROR || null")
    return f"harness error: {error}" if error else ""


def wait_for_all(pages: list, alive: list, timeout_ms: int) -> list[tuple]:
    """Wait for every page: [(what it handed over or None, why not, seconds)].

    They take turns being asked, so one that dies early is known at once and
    does not wait for the others, nor they for it.
    """
    t0 = time.monotonic()
    out: list = [None] * len(pages)
    while None in out:
        for i, page in enumerate(pages):
            if out[i] is not None:
                continue
            why = why_stopped(page, alive[i])
            took = time.monotonic() - t0
            if why is None and took * 1000 > timeout_ms:
                why = "it never finished"
            if why is not None:
                out[i] = (None if why else page.evaluate("() => window.__GYM_DONE"), why, took)
    return out


def run_gym(browser, base: str, *, ui: bool, mutate: bool, console_log: Path) -> dict:
    """Everything in one page, in order."""
    page = open_gym(browser, base,
                    f"?auto={'ui' if ui else 'logic'}&mutate={1 if mutate else 0}", console_log)
    # The mutation check re-runs the whole logic tier once per mutation,
    # so it gets the long budget whichever tier it rides on.
    [(result, why, _)] = wait_for_all([page], [lambda: True],
                                      TIMEOUT_MS["ui" if (ui or mutate) else "logic"])
    page.context.close()
    if why:
        raise SystemExit(f"the gym did not finish: {why}\n"
                         f"--- last console lines ---\n{tail(console_log)}")
    return result


def share_out(plan: dict, *, ui: bool, mutate: bool) -> list[dict]:
    """What each instance runs. The last group is the shortest: it takes the logic tier."""
    groups = plan["groups"] if ui else [[] for _ in plan["groups"]]
    n = len(groups)
    return [{"logic": i == n - 1, "journeys": groups[i],
             "mutations": plan["mutations"][i::n] if mutate else []} for i in range(n)]


def run_side_by_side(browser, start, *, ui: bool, mutate: bool) -> tuple[dict, list[str]]:
    """Share the run out between instances and join it: (result, reasons it is red).

    `start()` gives one more running Instance.
    """
    first = start()
    page = open_gym(browser, first.base, "", first.console_log)
    plan = page.evaluate("async () => { for (let i = 0; !window.__gymPlan && i < 200; i += 1)"
                         " await new Promise((r) => setTimeout(r, 100));"
                         " return window.__gymPlan(); }")
    shares = share_out(plan, ui=ui, mutate=mutate)
    runs = [first] + [start() for _ in shares[1:]]
    pages = [open_gym(browser, run.base, "?auto=part" + "".join(
        f"&{key}={'1' if value is True else ','.join(value)}"
        for key, value in share.items() if value), run.console_log)
        for run, share in zip(runs, shares)]
    ended = wait_for_all(pages, [run.alive for run in runs], TIMEOUT_MS["ui"])
    red = []
    print()
    for i, (run, share, (_, why, took)) in enumerate(zip(runs, shares, ended), 1):
        what = ", ".join(w for w in (
            "logic" if share["logic"] else "",
            f"{len(share['journeys'])} journeys" if share["journeys"] else "",
            f"{len(share['mutations'])} mutations" if share["mutations"] else "") if w)
        print(f"  instance {i}: {what}, {took:.0f} s{f' - {why}' if why else ''}")
        if why:
            red.append(f"instance {i} ({what}): {why}")
            print(f"--- last console lines ---\n{tail(run.console_log)}")
    result = page.evaluate("([parts, opts]) => window.__gymJoin(parts, opts)", [
        [part or {} for part, _, _ in ended], {"ui": ui, "mutate": mutate}])
    result["instances"] = [{**share, "seconds": round(took, 1), "stopped": why or None}
                           for share, (_, why, took) in zip(shares, ended)]
    return result, red


def print_grade(result: dict) -> list[str]:
    """Print the graded run the way the page does; return the reasons it is red."""
    g = result["grade"]
    red: list[str] = []
    print(f"\n  {'PASS' if g['pass'] else 'FAIL'} - {g['scenariosPassed']}/{g['scenarios']} "
          f"scenarios, {g['checksPassed']}/{g['checks']} checks, "
          f"{len(g['features'])} features")
    if g.get("ui"):
        u = g["ui"]
        print(f"  ui: {u['flowsPassed']}/{u['flows']} journeys, "
              f"{u['checksPassed']}/{u['checks']} checks")
    for b in g["bars"]:
        pct = b["id"] in ("featuresCovered", "noThinScenarios")
        val = f"{b['value']}/{b['bar']}" if pct else f"{b['value'] * 100:.0f}%"
        print(f"    {'ok ' if b['ok'] else 'BAD'} {b['id']:<20} {val}")
        if not b["ok"]:
            red.append(f"bar {b['id']}: {val}")
    for f in g["failures"]:
        print(f"    x {f}")
    for e in g["errors"]:
        print(f"    ! {e}")
    for t in g.get("thin", []):
        print(f"    thin: {t}")
    m = result.get("mutations")
    if m:
        caught = len(m["results"]) - m["escaped"]
        print(f"\n  mutations: {caught}/{len(m['results'])} caught")
        for r in m["results"]:
            if not r["caught"]:
                print(f"    ESCAPED {r['id']}: {r['what']}")
                red.append(f"mutation escaped: {r['id']}")
    return red


# --------------------------------------------------------------------------
# offline
# --------------------------------------------------------------------------

def shell_urls(base: str) -> list[str]:
    """The service worker's SHELL list, read from its source."""
    with urllib.request.urlopen(f"{base}/sw.js", timeout=5) as r:
        src = r.read().decode("utf-8")
    m = re.search(r"const SHELL = \[(.*?)^\];", src, re.S | re.M)
    if not m:
        raise SystemExit("could not find SHELL in sw.js")
    # One quoted entry per line. Not every quote in the block: the comments
    # between entries contain apostrophes, and pairing those up swallowed
    # most of the list.
    return re.findall(r"^\s*'(\./[^']*)',", m.group(1), re.M)


def check_offline(browser, base: str, console_log: Path) -> list[str]:
    """Load the app once online, then cut the network and reload.

    The service worker's promise is that an installed app opens on a train.
    Every previous check read sw.js as text; this one runs it. Returns the
    reasons it failed, empty when it held.
    """
    red: list[str] = []
    context = browser.new_context(viewport={"width": 1280, "height": 1000})
    page = context.new_page()
    log = console_log.open("a", encoding="utf-8")
    errors: list[str] = []
    page.on("console", lambda m: log.write(f"[offline {m.type}] {m.text}\n"))
    page.on("pageerror", lambda e: (errors.append(str(e)),
                                    log.write(f"[offline pageerror] {e}\n")))

    page.goto(f"{base}/")
    # Installed means the shell is in the cache, not merely that a worker
    # registered - install precaches, and precaching 1.7 MB takes a moment.
    page.wait_for_function(
        "() => navigator.serviceWorker.ready.then(() => caches.keys())"
        ".then((k) => k.length > 0).catch(() => false)", timeout=60_000)
    page.wait_for_function(
        "() => caches.match('./index.html').then((r) => !!r).catch(() => false)",
        timeout=60_000)
    page.wait_for_function(
        "() => caches.match('./modes/build/build.js').then((r) => !!r).catch(() => false)",
        timeout=60_000)

    context.set_offline(True)
    errors.clear()
    page.reload()
    # Booted means the app's OWN chrome is on screen: the mode bar, or the
    # welcome gate a fresh browser meets first. The static shell paints
    # "Loading…" into <main> before app.js runs at all, so text in <main> is
    # not evidence of anything.
    booted = True
    try:
        page.wait_for_function(
            "() => document.querySelectorAll('#modes button, .welcome').length > 0"
            " && !(document.querySelector('main')?.textContent || '').includes('Loading')",
            timeout=30_000)
    except Exception:                                            # noqa: BLE001
        booted = False
        red.append("the app did not boot offline: no mode bar or welcome gate "
                   "within 30 s (see the console log)")

    # Every module and data file in the shell must come back from cache.
    wanted = [u for u in shell_urls(base)
              if u.endswith((".js", ".json", ".css", ".html", ".webmanifest"))]
    missing = page.evaluate(
        """async (urls) => {
             const out = [];
             for (const u of urls) {
               try { const r = await fetch(u); if (!r.ok) out.push(`${u} (${r.status})`); }
               catch (e) { out.push(`${u} (${e.message})`); }
             }
             return out;
           }""", wanted)
    for m in missing:
        red.append(f"not served offline: {m}")
    for e in errors:
        if "Failed to fetch" in e or "import" in e.lower():
            red.append(f"offline page error: {e[:160]}")
    print(f"\n  offline: {len(wanted) - len(missing)}/{len(wanted)} shell files served "
          f"from cache, {'app rendered' if booted else 'app did NOT render'}")
    for r in red:
        print(f"    x {r}")
    log.close()
    context.close()
    return red


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--logic", action="store_true", help="logic tier only")
    ap.add_argument("--no-mutations", action="store_true")
    ap.add_argument("--no-offline", action="store_true")
    ap.add_argument("--one-at-a-time", action="store_true",
                    help="run everything in one instance, in order")
    ap.add_argument("--fuzz", action="store_true", help="also run tools/fuzz.py")
    ap.add_argument("--open", action="store_true",
                    help="start an isolated instance, open the gym, keep serving")
    ap.add_argument("--json", metavar="PATH", help="write the result as JSON")
    ap.add_argument("--keep", action="store_true", help="keep the instance directory")
    args = ap.parse_args(argv[1:])

    t0 = time.monotonic()
    instances: list[Instance] = []

    def start() -> Instance:
        instances.append(Instance())
        return instances[-1]

    red: list[str] = []
    result: dict = {}
    try:
        if args.open:
            url = f"{start().base}/sim/gym.html"
            print(f"\n  {url}\n  ctrl-c to stop\n")
            webbrowser.open(url)
            try:
                while instances[0].alive():
                    time.sleep(1)
            except KeyboardInterrupt:
                pass
            return 0

        try:
            from playwright.sync_api import sync_playwright   # noqa: PLC0415
        except ImportError:
            raise SystemExit("playwright is not installed: pip install playwright "
                             "&& playwright install chromium") from None

        ui, mutate = not args.logic, not args.no_mutations
        with sync_playwright() as pw:
            browser = launch(pw)
            try:
                print(f"running the {'logic and UI tiers' if ui else 'logic tier'}"
                      f"{' and the mutation check' if mutate else ''}...")
                # The logic tier alone is ten seconds: nothing to share out.
                if args.one_at_a_time or not (ui or mutate):
                    first = start()
                    result = run_gym(browser, first.base, ui=ui, mutate=mutate,
                                     console_log=first.console_log)
                else:
                    result, red = run_side_by_side(browser, start, ui=ui, mutate=mutate)
                red += print_grade(result)
                if not args.no_offline:
                    result["offline"] = check_offline(browser, instances[0].base,
                                                      instances[0].console_log)
                    red += result["offline"]
            finally:
                browser.close()

        if args.fuzz:
            print("\nfuzzing the instance...")
            code = subprocess.call([sys.executable, str(ROOT / "tools" / "fuzz.py"),
                                    instances[0].base])
            result["fuzz"] = code
            if code:
                red.append(f"fuzz.py exit {code}")

        result["seconds"] = round(time.monotonic() - t0, 1)
        print(f"\n  {result['seconds']:.0f} s in all")
        if args.json:
            Path(args.json).write_text(json.dumps(result, indent=1), encoding="utf-8")
            print(f"\nwrote {args.json}")
    finally:
        for inst in instances:
            inst.close(keep=args.keep or bool(red and not args.open))

    if red:
        print(f"\nRED - {len(red)} reason{'s' if len(red) != 1 else ''}:")
        for r in red:
            print(f"  {r}")
        return 1
    print("\nGREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
