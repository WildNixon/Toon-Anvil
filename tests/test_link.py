"""A phone's connection and its first minutes, in a real browser.

Lost requests, lost files, a server that is away, two players after one hero:
each is made to happen on purpose, against a real server on a throwaway data
folder. The browser tests need Playwright, as the gym does, and are skipped
where there is none. The preload hints are read as text and always checked.

Nearly all the time goes on a page opening, so a run of the whole file hands
the browser tests to three workers, each with its own server, folder, browser
and one device at a time. A test asked for by name runs right here instead.
"""
from __future__ import annotations

import json
import queue
import re
import subprocess
import sys
import threading
import time
import unittest
from fnmatch import fnmatch
from urllib.parse import urlsplit

from tests.doors import hero_page
from tests._harness import ROOT, LiveServer, serve, hp_box, hurt, play_as
import gym

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

APP = ROOT / "app"
PHONE = {"width": 390, "height": 844}
WORKERS = 3
_pw = _browser = None
_worker = False         # this process is one of the three
_handed_out = None      # test name -> its outcome, in the process that asks


class Handed:
    """The browser tests, done by workers that take the next one when free."""

    def __init__(self, names):
        self.todo = queue.Queue()
        self.done = {n: queue.Queue() for n in names}
        for n in names:
            self.todo.put(n)
        self.threads = [threading.Thread(target=self.work, daemon=True)
                        for _ in range(min(WORKERS, len(names)))]
        for t in self.threads:
            t.start()

    def work(self):
        proc = subprocess.Popen([sys.executable, "-m", "tests.test_link", "--worker"], cwd=str(ROOT),
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
        with proc:
            while True:
                try:
                    name = self.todo.get_nowait()
                except queue.Empty:
                    proc.stdin.close()
                    return
                try:
                    proc.stdin.write(name + "\n")
                    proc.stdin.flush()
                    out = json.loads(proc.stdout.readline())
                except (OSError, ValueError) as exc:
                    out = {"bad": f"the worker died: {exc!r}", "skipped": None}
                self.done[name].put(out)

    def replay(self, test, name):
        out = self.done[name].get(timeout=300)
        if out["skipped"]:
            test.skipTest(out["skipped"])
        if out["bad"]:
            test.fail("\n" + out["bad"])


def load_tests(loader, tests, _pattern):
    """The whole file was asked for: the browser tests become replays."""
    global _handed_out
    if _worker or sync_playwright is None:
        return tests

    def each(suite):
        for t in suite:
            yield from each(t) if isinstance(t, unittest.TestSuite) else (t,)
    mine = {t.id().split("test_link.", 1)[1]: t for t in each(tests) if isinstance(t, Browser)}

    def hand_over(name, test):
        setattr(test, test._testMethodName, lambda: _handed_out.replay(test, name))
        test.setUp = test.tearDown = lambda: None
    for name, test in mine.items():
        hand_over(name, test)
    _handed_out = list(mine)
    return tests


def work():
    """One worker: a test's name comes in, a line about it goes out."""
    global _worker
    _worker = True
    tell, sys.stdout = sys.stdout, sys.stderr
    try:
        for name in sys.stdin:
            result = unittest.TestResult()
            unittest.defaultTestLoader.loadTestsFromName(
                name.strip(), sys.modules[__name__]).run(result)
            bad = [f"{t}\n{text}" for t, text in result.failures + result.errors]
            if not result.testsRun:
                bad.append("no such test")
            print(json.dumps({"bad": "\n".join(bad), "skipped":
                              result.skipped[0][1] if result.skipped else None}), file=tell, flush=True)
    finally:
        close_browser()


def setUpModule():
    global _pw, _browser, _handed_out
    if sync_playwright is None or _pw:       # a worker keeps its browser
        return
    if isinstance(_handed_out, list) and not _worker:
        _handed_out = Handed(_handed_out)
        return
    _pw = sync_playwright().start()
    try:
        _browser = gym.launch(_pw)
    except Exception as exc:                                     # noqa: BLE001
        print(f"no browser, so the browser tests are skipped: {type(exc).__name__}")


def tearDownModule():
    if not _worker:
        close_browser()


def close_browser():
    if _browser:
        _browser.close()
    if _pw:
        _pw.stop()


def place(page, selector):
    """Where it stands. A page that draws it anew just then has no box to give for a moment."""
    end = time.monotonic() + 8
    while not (box := page.locator(selector).bounding_box()):
        if time.monotonic() > end:
            raise AssertionError(f"{selector} has no place on the page")
        page.wait_for_timeout(50)
    return box


def hero(hid, name, hp=30):
    return {"id": hid, "name": name, "ruleset": "2024", "species": "human",
            "classes": [{"class": "fighter", "subclass": None, "level": 3}],
            "abilities": {"str": 16, "dex": 12, "con": 14, "int": 10, "wis": 10, "cha": 10},
            "hp": {"max": 28, "current": hp if hp < 28 else 28, "temp": 0}}


class Browser(LiveServer):
    def setUp(self):
        if not _browser:
            self.skipTest("Playwright and its Chromium are not installed")
        super().setUp()
        # Pages here are closed mid-request on purpose. Any other fault is told.
        told = self.srv.handle_error
        self.srv.handle_error = lambda *a: (
            None if isinstance(sys.exc_info()[1], ConnectionError) else told(*a))
        self.base = f"http://127.0.0.1:{self.port}"
        self.sandbox.write_record("characters", "kim", hero("kim", "Kim Ironhand"))
        self.contexts = []

    def tearDown(self):
        for c in self.contexts:
            c.close()
        super().tearDown()

    BUILD_WAY = "page"
    SETTINGS = "all"
    UNFOLDED = ("today", "regions", "clocks", "factions", "quests", "calendar", "maps", "charts", "house", "books", "campaigns", "places")

    def page(self, *, token=None, role="player", workers="block", last=None, used=False):
        """A device of its own. `workers` off, as on a plain LAN address."""
        ctx = _browser.new_context(viewport=PHONE, service_workers=workers,
                                   reduced_motion="reduce")
        self.contexts.append(ctx)
        keep = {"toonanvil.role": role, "toonanvil.token": token,
                "toonanvil.lastCharacter": last, "toonanvil.usedServer": self.base if used else None,
                # Build as one page, where every part of it is on the screen. A class that is about its steps says so.
                "toonanvil.build.way": self.BUILD_WAY,
                # And Settings, which is one part at a time.
                "toonanvil.settings.part": self.SETTINGS,
                # The world on Campaign with every part unfolded, as a DM may leave it. A
                # class that is about what is folded says so (tests/test_campaign_heights.py).
                "toonanvil.heights": json.dumps({"open": self.UNFOLDED, "all": True}) if role == "dm" and self.UNFOLDED else None}
        ctx.add_init_script(
            "if (!localStorage.getItem('seeded') && location.protocol.startsWith('http')) {"
            f"const k = {json.dumps({a: b for a, b in keep.items() if b})};"
            "for (const [a, b] of Object.entries(k)) localStorage.setItem(a, b);"
            "localStorage.setItem('seeded', '1'); }")
        # The app's own pauses between tries, four times as quick: same tries,
        # same order, and a test is not a stopwatch.
        ctx.add_init_script("for (const k of ['setTimeout', 'setInterval']) { const own = window[k];"
                            "window[k] = (fn, ms, ...a) => own(fn, (ms || 0) / 4, ...a); }")
        page = ctx.new_page()
        page.set_default_timeout(15000)
        page.on("dialog", lambda d: d.accept())
        return page

    def side_by_side(self, cases, start, finish):
        """`start(case)` opens a device and does not wait for it; `finish(case,
        started)` waits and checks. Three devices at a time in all."""
        most = 1 if _worker else WORKERS
        for i in range(0, len(cases), most):
            running = [(case, start(case)) for case in cases[i:i + most]]
            for case, started in running:
                with self.subTest(case):
                    finish(case, started)
            while self.contexts:
                self.contexts.pop().close()

    def seat(self, name, claim=None):
        out = self.post("/api/table/join", {"code": self.code, "name": name}).body
        if claim:
            self.assertEqual(self.post("/api/table/claim", {"characterId": claim},
                                       token=out["token"]).status, 200)
        return out["token"]

    def host(self, started=True):
        out = self.post("/api/table/open", {"name": "DM"}).body
        self.dm, self.code = out["token"], out["code"]
        if started:
            self.post("/api/table/start", {}, token=self.dm)

    def shows(self, page, text, where="body", timeout=12000):
        try:
            page.wait_for_function(
                "([w, t]) => (document.querySelector(w)?.innerText || '').includes(t)",
                arg=[where, text], timeout=timeout)
        except Exception:                                        # noqa: BLE001
            self.fail(f"{where} never showed {text!r}. It showed: "
                      f"{page.evaluate('() => document.body.innerText')[:500]!r}")

    def press(self, page, words, within=""):
        page.click(f"{within} button:text-is({json.dumps(words)})")

    def drop(self, page, pattern, times=1, method=None):
        """Lose the first `times` requests that match. Returns what was lost."""
        lost = []
        rx = re.compile(pattern)

        def route(r):
            if len(lost) < times and method in (None, r.request.method):
                lost.append(r.request.url)
                r.abort()
            else:
                r.fallback()
        page.route(rx, route)
        return lost

    def hit(self, hid, to):
        rec = self.get(f"/api/characters/{hid}", token=self.dm).body
        rec["hp"]["current"] = to
        self.assertEqual(self.put(f"/api/characters/{hid}?changed=hp", rec,
                                  token=self.dm).status, 200)

    def until(self, page, js, arg=None, timeout=15):
        """wait_for_function takes the promise itself for a yes. This waits."""
        end = time.monotonic() + timeout
        while not page.evaluate(js, arg):
            if time.monotonic() > end:
                self.fail(f"never came true: {js}")
            page.wait_for_timeout(50)

    def heard_all(self, page):
        """The page has heard every change so far, and is done acting on it."""
        self.until(page, "async (n) => (await import('/core/live.js')).status().rev >= n", serve._rev)
        page.wait_for_timeout(150)

    mode = "async () => (await import('/core/db.js')).db.mode"


class Hosting(Browser):
    def test_the_join_box_never_covers_the_code(self):
        page = self.page(role="dm")
        # Every box that ever shows, however briefly, not one look per round.
        page.add_init_script("window.boxes = []; new MutationObserver((list) => { for (const m of list)"
                             " for (const n of m.addedNodes) if (n.matches?.('.welcome'))"
                             " window.boxes.push(n.innerText); })"
                             ".observe(document, { childList: true, subtree: true })")
        page.goto(f"{self.base}/#lobby")
        for _ in range(10):
            self.press(page, "Host a game")
            self.shows(page, "How they get in")
            self.press(page, "Close the table")
            self.shows(page, "Set the campaign")
        self.heard_all(page)
        self.assertEqual(page.evaluate("() => window.boxes"), [])

    def test_a_player_who_joined_hears_the_table_close(self):
        # The own join no longer comes back over the feed, and the word about
        # the closing table is owed only to somebody known to be seated.
        self.host()
        page = self.page()
        page.goto(self.base)
        page.fill(".welcome input[aria-label='Join code']", self.code)
        page.fill(".welcome input[aria-label='Your name']", "Kim")
        self.press(page, "Join", ".welcome")
        self.press(page, "Play as Kim Ironhand")
        page.wait_for_selector("#rb-hp", state="attached")
        # Noted as it comes: with these quick pauses it is gone after a second,
        # and a busy machine looked too late.
        page.evaluate("""() => { new MutationObserver(() => {
          if (document.body.innerText.includes('The table was closed')) window.wasSaid = true;
        }).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true }); }""")
        self.assertEqual(self.post("/api/table/close", token=self.dm).status, 200)
        self.until(page, "() => window.wasSaid === true")

    def test_the_table_closes_while_a_hero_is_being_picked(self):
        # The phone reads the table again after its own claim. That read used
        # to be the first to find it closed, and it kept the news to itself.
        self.host()
        page = self.page()

        def claim(route):
            answer = route.fetch()
            self.post("/api/table/close", token=self.dm)
            route.fulfill(response=answer)
        page.route("**/api/table/claim", claim)
        # And the feed is slow, so it cannot be the one to bring the news.
        page.route("**/api/stream*", lambda r: None)
        page.goto(self.base)
        page.fill(".welcome input[aria-label='Join code']", self.code)
        page.fill(".welcome input[aria-label='Your name']", "Kim")
        self.press(page, "Join", ".welcome")
        self.press(page, "Play as Kim Ironhand")
        self.shows(page, "The table was closed")


class Waiting(Browser):
    """`waiting: true` is the server's word for "no table, and not this computer"."""

    def test_a_phone_waits_and_then_is_asked_to_join(self):
        page = self.page(role=None)
        shut = {"on": True}

        def table(route):
            if shut["on"]:
                route.fulfill(json={"waiting": True})
            else:
                route.fallback()
        page.route("**/api/table", table)
        page.goto(self.base)
        self.shows(page, "Waiting for your DM.")
        self.shows(page, "This page changes by itself.")
        words = page.evaluate("() => document.body.innerText")
        for never in ("Dungeon Master", "Host a game", "Well met"):
            self.assertNotIn(never, words)
        self.assertEqual(page.get_attribute("#seat", "aria-disabled"), "true")
        shut["on"] = False
        self.host()
        self.shows(page, "A table is open.", ".welcome")

    def test_a_phone_once_chosen_as_dm_waits_too(self):
        page = self.page(role="dm")
        page.route("**/api/table", lambda r: r.fulfill(json={"waiting": True}))
        page.goto(self.base)
        self.shows(page, "Waiting for your DM.")
        self.assertEqual(page.locator("#modes button:has-text('Workshop')").count(), 0)


class ServerAway(Browser):
    def cut(self, page):
        page.route("**/api/**", lambda r: r.abort())

    def test_one_lost_request_at_the_start_changes_nothing(self):
        page = self.page()
        lost = self.drop(page, "/api/health")
        page.goto(self.base)
        self.shows(page, "Kim Ironhand")
        self.assertTrue(lost)
        self.assertEqual(page.evaluate(self.mode), "server")

    def test_it_asks_and_comes_back_by_itself(self):
        page = self.page()
        self.cut(page)
        page.goto(self.base)
        self.shows(page, "The server is not answering.")
        self.press(page, "Try again")
        self.shows(page, "Still no answer.")
        page.unroute("**/api/**")
        self.shows(page, "Kim Ironhand")
        self.assertEqual(page.evaluate(self.mode), "server")
        self.assertEqual(page.locator(".welcome").count(), 0)

    def test_heroes_made_meanwhile_are_copied_and_nothing_is_replaced(self):
        page = self.page()
        self.cut(page)
        page.goto(self.base)
        self.press(page, "Work on this device only")
        self.shows(page, "Working on this device only")
        page.evaluate("""async (rows) => { const { db } = await import('/core/db.js');
          for (const r of rows) await db.put('characters', r); }""",
                      [hero("new-one", "Made Away"), hero("kim", "Another Kim")])
        page.reload()   # chosen already in this tab: not asked twice
        self.shows(page, "Working on this device only")
        page.unroute("**/api/**")
        page.reload()
        self.shows(page, "Made on this device while the server was away: Made Away.")
        self.assertIsNone(self.get("/api/characters/new-one").body.get("name"))
        self.press(page, "Copy to the server")
        self.shows(page, "Made Away is on the server now")
        self.assertEqual(self.get("/api/characters/new-one").body["name"], "Made Away")
        # They are said to be there a moment before they are the hero in hand, and the page is read anew below.
        self.until(page, "() => localStorage.getItem('toonanvil.lastCharacter') === 'new-one'")
        self.assertEqual(self.get("/api/characters/kim").body["name"], "Kim Ironhand")
        page.reload()
        self.shows(page, "Made Away")
        self.assertTrue(page.evaluate("() => document.querySelector('#notice').hidden"))

    def test_a_copy_that_never_had_a_server_opens_without_a_word(self):
        page = self.page()
        page.route("**/api/**", lambda r: r.fulfill(status=404, body="Not found"))
        page.goto(self.base)
        self.shows(page, "No character selected")
        self.assertEqual(page.evaluate(self.mode), "local")
        self.assertTrue(page.evaluate("() => document.querySelector('#notice').hidden"))
        self.assertEqual(page.locator(".welcome").count(), 0)

    def test_an_installed_copy_opens_on_a_train(self):
        page = self.page(workers="allow")
        page.goto(self.base)
        # In charge means installed, and installed means the shell is kept.
        page.wait_for_function("() => !!navigator.serviceWorker?.controller", timeout=60000)
        page.context.set_offline(True)
        page.reload()
        self.shows(page, "No character selected")
        self.shows(page, "Working on this device only")
        self.assertEqual(page.locator(".welcome").count(), 0)

    def test_only_the_dms_computer_is_given_a_command(self):
        page = self.page()
        page.goto(self.base)
        self.shows(page, "Kim Ironhand")
        self.assertTrue(page.evaluate("async () => (await import('/core/db.js')).ownComputer()"))
        # The same page as a phone gets it, by a name that is not this computer.
        far = self.page()
        kinds = {".js": "text/javascript", ".css": "text/css", ".html": "text/html"}

        def from_disk(route):
            path = APP / (urlsplit(route.request.url).path.lstrip("/") or "index.html")
            if path.is_file():
                route.fulfill(body=path.read_bytes(),
                              content_type=kinds.get(path.suffix, "application/octet-stream"))
            else:
                route.abort()
        far.route("http://table.test/**", from_disk)
        far.goto("http://table.test/")
        self.shows(far, "ask the DM")
        self.assertNotIn("python", far.evaluate("() => document.body.innerText"))


class LostReads(Browser):
    def test_a_lost_read_is_asked_for_until_it_lands(self):
        self.host()
        for hid in ("ada", "bo"):
            self.sandbox.write_record("characters", hid, hero(hid, hid.title()))
        cases = [("the list", "kim", "/api/characters$", 1), ("the hero", "ada", "/api/characters/ada$", 1),
                 ("both, twice", "bo", "/api/characters", 3)]

        def start(case):
            page = self.page(token=self.seat(case[1], case[1]))
            page.goto(f"{self.base}/#sheet", wait_until="commit")
            return page

        def finish(case, page):
            _, hid, pattern, times = case
            page.wait_for_selector("#rb-hp", state="attached")
            self.until(page, "async () => (await import('/core/live.js')).status().mode === 'stream'")
            self.heard_all(page)
            lost = self.drop(page, pattern, times=times, method="GET")
            self.hit(hid, 9)
            self.until(page, "async () => (await import('/core/store.js'))"
                             ".getState().character.hp.current === 9")
            self.until(page, "async (id) => (await import('/core/store.js')).getState()"
                             ".characters.find((c) => c.id === id).hp.current === 9", hid)
            self.assertEqual(len(lost), times)
            page.wait_for_function("() => /\\b9\\b/.test(document.querySelector('.rb-num')?.innerText)")
        self.side_by_side(cases, start, finish)


    def test_a_hit_that_lands_while_the_page_opens_is_shown(self):
        self.lands_while_it_opens()

    def test_it_is_shown_also_when_the_count_was_lost(self):
        # The page notes how far the news is before it reads. That can be lost, and noted late it is too far on.
        self.lands_while_it_opens(lost=4)

    def lands_while_it_opens(self, lost=0):
        self.host()
        page = self.page(token=self.seat("Kim", "kim"))
        gone = self.drop(page, r"/api/changes\?since=0$", times=lost)

        # The heroes have been read; the feed has not started.
        hits = []

        def late(route):
            if hits:
                route.fallback()
                return
            answer = route.fetch()
            hits.append(self.hit("kim", 7))
            route.fulfill(response=answer)
        page.route("**/api/characters/kim", late)
        page.goto(f"{self.base}/#sheet")
        self.until(page, "async () => (await import('/core/store.js'))"
                         ".getState().character?.hp.current === 7", timeout=6)
        self.assertEqual(len(gone), lost)

    def test_a_damaged_hero_is_not_asked_for_without_end(self):
        self.host()
        page = self.page(token=self.seat("Kim", "kim"))
        page.goto(f"{self.base}/#sheet")
        page.wait_for_selector("#rb-hp", state="attached")
        self.until(page, "async () => (await import('/core/live.js')).status().mode === 'stream'")
        (self.sandbox.data / "characters" / "kim.json").write_bytes(bytes(50))
        asked = []
        page.on("request", lambda r: asked.append(r.url) if r.url.endswith("/characters/kim") else None)
        page.evaluate("async () => (await import('/core/live.js')).wake('characters')")
        page.wait_for_timeout(2500)                     # ten seconds, by the page's clock
        self.assertEqual(len(asked), 1)


class OldPhone(Browser):
    def test_it_opens_without_abortsignal_timeout(self):
        page = self.page()
        page.add_init_script("delete AbortSignal.timeout; delete AbortSignal.any;")
        page.goto(f"{self.base}/#sheet")
        page.wait_for_selector("#rb-hp", state="attached")
        self.assertEqual(page.evaluate(self.mode), "server")


class LostFiles(Browser):
    FILES = ("/app.js", "/core/dice.js", "/ui/design.css", "/ui/ribbon.js", "/modes/sheet/sheet.js",
             "/data/compendium/spells.json", "/data/srd-effects.json",
             "/data/feat-effects.json", "/api/characters$", "/api/homebrew$", "/api/table$", r"/api/changes\?since=0")

    def test_the_sheet_opens_whichever_file_is_lost(self):
        def start(path):
            page = self.page(last="kim")
            lost = self.drop(page, path if "$" in path or "?" in path else re.escape(path) + "$")
            page.goto(f"{self.base}/#sheet", wait_until="commit")
            return page, lost

        def finish(_path, started):
            page, lost = started
            page.wait_for_selector("#rb-hp", state="attached")
            self.assertTrue(lost, "nothing was lost, so nothing was tested")
            self.assertEqual(page.locator(".welcome").count(), 0)
            self.assertTrue(page.evaluate("() => getComputedStyle(document.documentElement)"
                                          ".getPropertyValue('--accent').trim()"), "no styles")
        self.side_by_side(self.FILES, start, finish)

    def test_there_is_a_button_when_it_stays_lost(self):
        def start(path):
            page = self.page(last="kim")
            page.route(re.compile(re.escape(path)), lambda r: r.abort())
            page.goto(f"{self.base}/#sheet", wait_until="commit")
            return page

        def finish(path, page):
            page.wait_for_selector("main button:text-is('Try again')")
            page.unroute(re.compile(re.escape(path)))
            try:
                page.reload()
            except Exception as exc:                             # noqa: BLE001
                # The page was loading itself again at that very moment.
                if not any(w in str(exc) for w in ("ERR_ABORTED", "Not attached to an active page")):
                    raise
            page.wait_for_selector("#rb-hp", state="attached")
        self.side_by_side(("/core/dice.js", "/data/compendium/spells.json", "/data/feat-effects.json"),
                          start, finish)

    def tough(self):
        """Forty hit points, four of them from a feat, and eleven gone."""
        kim = {**hero("kim", "Kim Ironhand"), "hp": {"max": 40, "current": 29, "temp": 0},
               "classes": [{"class": "fighter", "subclass": None, "level": 4}],
               "choices": {"feat:fighter:4": "ability-score-improvement", "feat:fighter:4:increase": "con+2"}}
        self.sandbox.write_record("characters", "kim", kim)
        return lambda: self.get("/api/characters/kim").body["hp"]

    def test_hit_points_outlive_lost_feat_rules(self):
        saved = self.tough()
        page = self.page(last="kim")
        page.route(re.compile("/data/feat-effects.json"), lambda r: r.abort())
        page.goto(f"{self.base}/#sheet", wait_until="commit")
        page.wait_for_selector(".hero-vitals, main button:text-is('Try again')")
        self.assertEqual(saved(), {"max": 40, "current": 29, "temp": 0})
        page.unroute(re.compile("/data/feat-effects.json"))
        page.reload()
        page.wait_for_selector("#rb-hp", state="attached")
        self.assertEqual(saved(), {"max": 40, "current": 29, "temp": 0})

    def test_hit_points_outlive_a_damaged_homebrew_file(self):
        saved = self.tough()
        # Three more than the rules give: what the damaged file may have held.
        kim = {**self.get("/api/characters/kim").body, "hp": {"max": 43, "current": 43, "temp": 0}}
        self.sandbox.write_record("characters", "kim", kim)
        self.sandbox.write_record("homebrew", "hb", {"id": "hb"}).write_text("{half", encoding="utf-8")
        page = self.page(last="kim")
        page.goto(f"{self.base}/#sheet")
        page.wait_for_selector("#rb-hp", state="attached")
        self.assertEqual(saved()["max"], 43)


class OpenForHours(Browser):
    def setUp(self):
        super().setUp()
        self.sandbox.write_record("characters", "ada", hero("ada", "Ada"))
        self.host()

    def sheet(self):
        page = self.page(token=self.seat("Kim", "kim"))
        page.goto(f"{self.base}/#sheet")
        page.wait_for_selector("#rb-hp", state="attached")
        self.until(page, "async () => (await import('/core/live.js')).status().mode === 'stream'")
        self.heard_all(page)
        return page

    def test_somebody_elses_hit_leaves_my_sheet_alone(self):
        page = self.sheet()
        # A finger is on a door the whole time: what is pressed is still there when it is lifted.
        door = page.locator("[data-door='checks']").bounding_box()
        page.evaluate("() => { document.querySelector('[data-door=checks]').mine = true; }")
        page.mouse.move(door["x"] + 20, door["y"] + 20)
        page.mouse.down()
        asked = []
        page.on("request", lambda r: asked.append(r.url) if "/api/" in r.url
                and "/stream" not in r.url and "/health" not in r.url else None)
        for hp in range(20, 10, -1):
            self.hit("ada", hp)
            self.until(page, "async (n) => (await import('/core/store.js')).getState()"
                             ".characters.find((c) => c.id === 'ada').hp.current === n", hp)
        self.heard_all(page)
        same = page.evaluate("() => document.querySelector('[data-door=checks]').mine === true")
        self.assertLessEqual(len(asked), 20, asked[:12])
        page.mouse.up()
        page.wait_for_timeout(300)
        self.assertEqual((same, page.locator(".is-hero-checks").count()), (True, 1),
                         "the whole sheet was drawn again, and the press was lost with it")
        # Now shows the others, and there Ada's number has moved along.
        page.click("#modes [data-place='now']")
        self.shows(page, "11", ".scene-party")
        # And mine still arrives, in the number on the screen.
        self.hit("kim", 13)
        page.wait_for_function("() => /\\b13\\b/.test(document.querySelector('.rb-num')?.innerText)")

    def test_the_sheet_stays_up_while_it_is_drawn_again(self):
        # Somebody else sitting down draws every sheet again, because a table
        # decides what may be edited. On a busy machine that read takes a while,
        # and the sheet stood empty for as long as it took.
        page = self.sheet()
        page.click("[data-keep='hero:who']")
        page.click("summary:has-text('Pronouns')")
        held = []
        page.route("**/api/encounters/current", lambda r: held.append(r))
        page.evaluate("""() => { window.gone = 0; const v = document.querySelector('#view');
          new MutationObserver(() => { if (!v.querySelector('.hero-vitals') || !document.querySelector('.hero-max input')) window.gone += 1; })
            .observe(document.body, { childList: true, subtree: true });
          document.querySelector('.hero-max input').was = true; v.querySelector('.hero-vitals').was = true; }""")
        self.seat("Ren")
        for _ in range(100):
            if held:
                break
            page.wait_for_timeout(50)
        self.assertTrue(held, "the sheet was never drawn again, so this proved nothing")
        page.wait_for_timeout(300)
        # What is typed while the old one still stands goes over to the new one.
        page.fill(".hero-max input", "7", timeout=2000)
        page.unroute("**/api/encounters/current")
        for r in held:
            r.fallback()
        page.wait_for_function("() => { const n = document.querySelector('.hero-max input'); return n && !n.was && !document.querySelector('.hero-vitals').was; }")
        page.wait_for_timeout(100)
        self.assertEqual(page.evaluate("""() => { const n = document.querySelector('.hero-max input');
          return [window.gone, n.value, document.activeElement === n, document.querySelector('#view').children.length]; }"""),
          [0, "7", True, 1])

    def test_a_mark_shows_while_the_fight_beside_it_is_still_read(self):
        # The phone marks one thing and the DM another. The hero with both was
        # in hand, and the sheet waited for the side panels before it said so.
        page = self.sheet()
        hero_page(page, "defences")
        marked = "() => [...document.querySelectorAll('main button.chip.bad')].map((b) => b.textContent).sort().join()"
        held = []
        page.route("**/api/encounters/current", lambda r: held.append(r))
        page.evaluate("() => [...document.querySelectorAll('main button.chip')]"
                      ".find((b) => b.textContent === 'Stunned').click()")
        self.until(page, f"() => ({marked})() === 'Stunned'")
        rec = self.get("/api/characters/kim", token=self.dm).body
        rec["conditions"].append("Frightened")
        self.assertEqual(self.put("/api/characters/kim?changed=conditions", rec, token=self.dm).status, 200)
        self.until(page, "async () => (await import('/core/store.js')).getState().character.conditions.length === 2")
        for _ in range(100):
            if held:
                break
            page.wait_for_timeout(50)
        self.assertTrue(held, "the fight was not read, so this proved nothing")
        page.wait_for_timeout(1000)
        shown = page.evaluate(marked)
        page.unroute("**/api/encounters/current")
        for r in held:
            r.fallback()
        self.until(page, f"() => ({marked})() === 'Frightened,Stunned'")     # it did heal
        self.assertEqual(shown, "Frightened,Stunned", "on the screen while the fight was still being read")

    def test_a_refusal_that_comes_late_does_not_bring_the_old_hero_back(self):
        # Both mark Stunned and the DM is first, so the phone's save is refused
        # with the hero as they then were. The DM marks Frightened before that
        # answer arrives, and the phone has read it.
        page = self.sheet()
        hero_page(page, "defences")

        def dm_marks(*what):
            rec = {**self.get("/api/characters/kim", token=self.dm).body, "conditions": list(what)}
            self.assertEqual(self.put("/api/characters/kim?changed=conditions", rec, token=self.dm).status, 200)
        refused = []

        def late(route):
            if route.request.method != "PUT" or refused:
                route.fallback()
                return
            dm_marks("Stunned")
            answer = route.fetch()
            refused.append(answer.status)
            dm_marks("Stunned", "Frightened")
            self.until(page, "async () => (await import('/core/store.js')).getState().character.conditions?.length === 2")
            page.wait_for_timeout(300)
            route.fulfill(response=answer)
        page.route("**/api/characters/kim?*", late)
        page.evaluate("() => { [...document.querySelectorAll('main button.chip')]"
                      ".find((b) => b.textContent === 'Stunned').click(); }")
        for _ in range(200):
            if refused:
                break
            page.wait_for_timeout(50)
        self.assertEqual(refused, [409])
        self.heard_all(page)
        page.wait_for_timeout(5000)                     # twenty seconds, by the page's clock
        self.assertEqual(page.evaluate("async () => (await import('/core/store.js')).getState().character.conditions"),
                         ["Stunned", "Frightened"])
        self.assertEqual(page.evaluate("() => [...document.querySelectorAll('main button.chip.bad')].map((b) => b.textContent).sort()"),
                         ["Frightened", "Stunned"])

    def test_another_heros_sheet_is_not_left_to_be_pressed(self):
        # A press goes to the hero in hand. Ada took the damage typed for Kim.
        self.sandbox.write_record("characters", "ada", hero("ada", "Ada Vance"))
        token = self.seat("Kim", "kim")                     # one player, two heroes
        self.assertEqual(self.post("/api/table/claim", {"characterId": "ada"}, token=token).status, 200)
        page = self.page(token=token, last="kim")
        page.goto(f"{self.base}/#sheet")
        page.wait_for_selector("#rb-hp", state="attached")
        self.heard_all(page)
        for mode, thing, field in (("sheet", "[data-keep='hero:who']", ".hero-max input"), ("shop", "main .p-purse", "[aria-label='How much coin']")):
            with self.subTest(mode=mode):
                page.evaluate("(m) => { location.hash = m; }", mode)
                page.click(thing)
                page.wait_for_selector(field, state="attached")
                page.eval_on_selector(field, "(n) => { n.value = '7'; }")
                page.click(".sheet-x")
                held = []
                page.route("**/api/**", lambda r: held.append(r) if r.request.method == "GET" and "/characters/" not in r.request.url else r.fallback())
                first = page.evaluate("() => document.querySelector(\"[aria-label='Active character']\").value")
                other = "ada" if first == "kim" else "kim"
                play_as(page, other)
                for _ in range(60):
                    if held:
                        break
                    page.wait_for_timeout(50)
                self.assertTrue(held, "nothing was read, so this proved nothing")
                # A read of something else may be held first, and until the hero's own record came the last one is in hand still.
                self.until(page, "async (id) => (await import('/core/store.js')).getState().characterId === id", arg=other)
                for _ in range(20):
                    left = page.locator(thing).count()
                    if not left:
                        break
                    page.wait_for_timeout(50)
                page.unroute("**/api/**")
                for r in held:
                    r.fallback()
                self.assertEqual(left, 0, "the last hero's screen is still there")
                page.click(thing)
                page.wait_for_selector(field, state="attached")
                self.assertNotEqual(page.input_value(field), "7", "typed for the other one")
                page.click(".sheet-x")

    def test_find_opens_the_other_hero_over_the_one_on_play(self):
        self.sandbox.write_record("characters", "ada", hero("ada", "Ada Vance"))
        token = self.seat("Kim", "kim")
        self.assertEqual(self.post("/api/table/claim", {"characterId": "ada"}, token=token).status, 200)
        page = self.page(token=token, last="kim")
        page.goto(f"{self.base}/#sheet")
        page.wait_for_selector("#rb-hp", state="attached")
        self.heard_all(page)
        page.evaluate("() => { document.querySelector('.hero-vitals').kims = true; }")
        page.keyboard.press("Control+k")
        page.fill(".find input", "ada vance")
        page.click(".find-row:has-text('Ada Vance')")
        page.click("button:text-is('Open this hero')")
        self.until(page, "() => document.querySelector(\"[aria-label='Active character']\")?.value === 'ada'")
        self.until(page, "() => { const n = document.querySelector('.hero-vitals'); return n && !n.kims; }", timeout=6)

    def test_a_hero_that_comes_late_is_the_one_on_the_screen(self):
        # Tapped in Build, still being read, and Play opened meanwhile.
        self.sandbox.write_record("characters", "ada", hero("ada", "Ada Vance"))
        token = self.seat("Kim", "kim")
        self.assertEqual(self.post("/api/table/claim", {"characterId": "ada"}, token=token).status, 200)
        page = self.page(token=token, last="kim")
        page.goto(f"{self.base}/#build")
        page.wait_for_selector(".roster-card:has-text('Ada Vance')")
        self.heard_all(page)
        held = []
        page.route("**/api/characters/ada", lambda r: held.append(r) if r.request.method == "GET" else r.fallback())
        page.click(".roster-card:has-text('Ada Vance')")
        page.evaluate("() => { location.hash = 'sheet'; }")
        page.wait_for_selector("#rb-hp", state="attached")
        self.assertTrue(held)
        page.wait_for_selector(".hero-vitals")
        page.evaluate("() => { document.querySelector('.hero-vitals').kims = true; }")
        page.unroute("**/api/characters/ada")
        for r in held:
            r.fallback()
        self.until(page, "() => document.querySelector(\"[aria-label='Active character']\")?.value === 'ada'")
        self.until(page, "() => { const n = document.querySelector('.hero-vitals'); return n && !n.kims; }", timeout=6)
        hurt(page, 3)
        full = hero("ada", "Ada")["hp"]["current"]
        for _ in range(60):
            if self.get("/api/characters/ada", token=self.dm).body["hp"]["current"] < full:
                break
            page.wait_for_timeout(50)
        else:
            self.fail("the hit reached nobody")

    def test_a_name_typed_at_once_is_not_drawn_over(self):
        page = self.page(token=self.seat("Kim", "kim"), last="kim")
        page.goto(f"{self.base}/#build")
        page.wait_for_selector(".roster-card")
        self.heard_all(page)
        held = []
        page.route("**/api/events*", lambda r: held.append(r) if r.request.method == "POST" else r.fallback())
        page.click("button:text-is('New character')")
        name = "main [aria-label='Character name'], main input[type=text]"
        self.until(page, "() => !['', 'kim'].includes(document.querySelector(\"[aria-label='Active character']\")?.value || '')")
        for _ in range(60):
            if held:
                break
            page.wait_for_timeout(50)
        self.assertTrue(held, "the Story line was never written, so this proved nothing")
        page.wait_for_selector(name)
        page.locator(name).first.fill("Newcomer")
        page.unroute("**/api/events*")
        for r in held:
            r.fallback()
        page.wait_for_timeout(500)
        self.assertEqual(page.locator(name).first.input_value(), "Newcomer")

    def test_a_change_while_a_screens_file_is_on_its_way(self):
        # Ada in hand, the Market opened for the first time, and Kim chosen before
        # it stands. Ada's Market stayed up, and Gain paid Kim.
        self.sandbox.write_record("characters", "ada", hero("ada", "Ada Vance"))
        token = self.seat("Kim", "kim")
        self.assertEqual(self.post("/api/table/claim", {"characterId": "ada"}, token=token).status, 200)
        page = self.page(token=token, last="kim")
        page.goto(f"{self.base}/#build")
        page.wait_for_selector(".roster-card:has-text('Ada Vance')")
        self.heard_all(page)
        in_hand = lambda who: self.until(page, "(w) => document.querySelector(\"[aria-label='Active character']\")?.value === w", who)  # noqa: E731
        coin, purse = "[aria-label='How much coin']", "main .p-purse"
        held = []

        def hold(what):
            page.route(what, lambda r: held.append(r) if r.request.method == "GET" else r.fallback())

        def let_go(what):
            for _ in range(80):
                if any(fnmatch(r.request.url, what) for r in held):
                    break
                page.wait_for_timeout(50)
            mine = [r for r in held if fnmatch(r.request.url, what)]
            self.assertTrue(mine, what)
            page.unroute(what)
            for r in mine:
                held.remove(r)
                r.fallback()
        hold("**/modes/shop/shop.js")
        hold("**/api/characters/ada")
        page.click(".roster-card:has-text('Ada Vance')")
        page.evaluate("() => { location.hash = 'shop'; }")
        page.wait_for_timeout(200)
        let_go("**/api/characters/ada")
        in_hand("ada")
        let_go("**/modes/shop/shop.js")
        page.click(purse)                                   # Ada's Market
        page.wait_for_selector(coin)
        page.click(".sheet-x")
        hold("**/api/shops*")
        play_as(page, "kim")
        in_hand("kim")
        for _ in range(60):
            if held:
                break
            page.wait_for_timeout(50)
        self.assertTrue(held, "the Market was never drawn again, so this proved nothing")
        self.assertEqual(page.locator(f"{coin}, {purse}").count(), 0, "Ada's Market is still there to press")
        let_go("**/api/shops*")
        page.click(purse)
        page.wait_for_selector(coin)

    def test_memory_stays_level(self):
        page = self.sheet()
        cdp = page.context.new_cdp_session(page)

        def nodes():
            cdp.send("HeapProfiler.collectGarbage")
            return cdp.send("Memory.getDOMCounters")["nodes"]

        def redraw(n):
            page.evaluate("""async (n) => { const s = await import('/modes/sheet/sheet.js');
              for (let i = 0; i < n; i += 1) await s.render(document.querySelector('#view > div')); }""", n)
        redraw(2)
        before = nodes()
        redraw(10)
        self.assertLess(nodes(), before * 2)


class OneHeroTwoPlayers(Browser):
    def test_the_second_is_told_and_picks_again(self):
        self.sandbox.write_record("characters", "ada", hero("ada", "Ada"))
        self.host()
        page = self.page()
        page.goto(self.base)
        page.fill(".welcome input[aria-label='Join code']", self.code)
        page.fill(".welcome input[aria-label='Your name']", "Bo")
        self.press(page, "Join", ".welcome")
        self.shows(page, "Play as Kim Ironhand", ".welcome")
        self.seat("Quick Quinn", "kim")
        self.press(page, "Play as Kim Ironhand")
        self.shows(page, "Quick Quinn has just taken Kim Ironhand. Pick another.", ".welcome")
        self.assertEqual(page.locator("button:text-is('Play as Kim Ironhand')").count(), 0)
        self.press(page, "Play as Ada")
        page.wait_for_selector("#rb-hp", state="attached")
        self.shows(page, "Ada", "#who")

    def test_a_new_hero_is_made_with_one_press(self):
        self.host()
        self.post("/api/table/forge", {"open": True}, token=self.dm)
        page = self.page()
        page.goto(self.base)
        page.fill(".welcome input[aria-label='Join code']", self.code)
        page.fill(".welcome input[aria-label='Your name']", "Bo")
        self.press(page, "Join", ".welcome")
        self.press(page, "Make a new character")
        self.shows(page, "New Character", "#who")
        page.wait_for_selector("main .gallery")
        made = [c for c in self.get("/api/characters", token=self.dm).body if c["name"] == "New Character"]
        self.assertEqual(len(made), 1)


# --------------------------------------------------------------------------
# the hints in index.html
# --------------------------------------------------------------------------

STATIC = re.compile(r"""^\s*(?:import|export)\b[^'"();]*?\bfrom\s+['"]([^'"]+)['"]|^import\s+['"]([^'"]+)['"]""", re.M)
STARTS = ("app.js", "ui/ribbon.js", "ui/joingate.js", "ui/welcome.js")
FIRST = {"player": "modes/now/now.js", "dm": "modes/dm/screen-mode.js"}


def imported(seat):
    """Every script a seat needs before its first screen is up: what app.js
    brings, and what it asks for on the way there."""
    seen, queue = [], [APP / p for p in (*STARTS, FIRST[seat])]
    while queue:
        path = queue.pop(0).resolve()
        name = path.relative_to(APP.resolve()).as_posix()
        if name in seen:
            continue
        seen.append(name)
        for a, b in STATIC.findall(path.read_text(encoding="utf-8")):
            queue.append(path.parent / (a or b))
    return seen


def read_at_boot(seat):
    src = (APP / "app.js").read_text(encoding="utf-8")
    names = re.findall(r"'([\w-]+)'", re.search(r" compendia\(('.*?)\)", src, re.S).group(1))
    more = {"data/srd-effects.json"}
    if seat == "dm":
        src = (APP / "modes/dm/shared.js").read_text(encoding="utf-8")
        body = re.search(r"function dmData\(\) \{(.*?)\n\}", src, re.S).group(1)
        names += re.findall(r"compendium(?:WithCustom)?\('([\w-]+)'\)", body)
        more.add("data/dm-tables.json")
    else:
        names.append("spells")
    return {f"data/compendium/{n}.json" for n in names} | more


class Hints(unittest.TestCase):
    def setUp(self):
        self.html = (APP / "index.html").read_text(encoding="utf-8")

    def hinted(self, seat):
        """What both seats are given, and what this one is given besides."""
        both = re.findall(r'<link rel="(?:module)?preload"[^>]* href="\./([^"]+)">', self.html)
        lists = re.search(r"var list=dm\?`([^`]*)`\s*:`([^`]*)`", self.html).groups()
        return both, lists[seat != "dm"].split()

    def compare(self, need, kind):
        for seat in FIRST:
            with self.subTest(seat):
                want = need(seat)
                have = [f for f in sum(self.hinted(seat), []) if f.endswith(kind)]
                self.assertEqual(len(have), len(set(have)), "a hint is there twice")
                self.assertEqual(sorted(want - set(have)), [], "add these to index.html")
                self.assertEqual(sorted(set(have) - want), [], "take these out of index.html")

    def test_the_scripts_are_the_import_graph(self):
        self.assertGreater(min(len(imported(seat)) for seat in FIRST), 30, "the walk found too little")
        self.compare(lambda seat: set(imported(seat)), ".js")

    def test_the_data_is_what_boot_reads(self):
        self.compare(read_at_boot, ".json")


if __name__ == "__main__":
    if "--worker" in sys.argv:
        work()
    else:
        unittest.main()
