"""What opening the app costs, and what a press or a piece of news costs.

Each test counts: what the server sent, what a screen asked for, how often it
was drawn. In a real browser against a real server, as in test_link.py, and
skipped where Playwright is not installed.
"""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tests.test_words as words
from tests._harness import QuietHandler, serve
from tests.test_link import APP, Browser, hero

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


class Worker(Browser):
    """The service worker keeps every file, and asks for none of them twice."""

    def setUp(self):
        super().setUp()
        self.app = Path(tempfile.mkdtemp(prefix="toon-anvil-test-app-")) / "app"
        self.addCleanup(shutil.rmtree, self.app.parent, True)
        shutil.copytree(APP, self.app)
        swap = mock.patch.object(serve, "APP", self.app)
        swap.start()
        self.addCleanup(swap.stop)
        self.sent = sent = []

        class Counting(QuietHandler):
            def send_response(self, code, message=None):
                sent.append((self.path, int(code)))
                super().send_response(code, message)
        self.srv.RequestHandlerClass = Counting

    def kept(self, page, version, path):
        return page.evaluate("async ([v, p]) => (await (await caches.open(v)).match(p))?.text()", [version, path])

    def write(self, path, was, now):
        file = self.app / path
        text = file.read_text(encoding="utf-8")
        self.assertIn(was, text)
        file.write_text(text.replace(was, now, 1), encoding="utf-8")

    def test_nothing_is_sent_twice_and_nothing_old_stays(self):
        version = "toon-anvil-v" + (APP.parent / "VERSION").read_text(encoding="utf-8").strip()
        page = self.page(workers="allow")
        page.goto(self.base)
        page.wait_for_function("() => !!navigator.serviceWorker?.controller", timeout=60000)
        whole = [p for p, code in self.sent if code == 200 and not p.startswith("/api/")]
        self.assertGreater(len(whole), 150, "the worker did not fetch the shell")
        twice = sorted({p for p in whole if whole.count(p) > 1 and p != "/sw.js"})
        self.assertEqual(twice, [], "these were sent a second time")

        # An update: one script the page had, one it had not, one rules file.
        # The rules file is the one an old copy would be answered from for good.
        self.write("sw.js", version, "toon-anvil-v99.0.0")
        self.write("core/rng.js", "/**", "/** the new one")
        self.write("modes/dm/loot.js", "/**", "/** the new one")
        self.write("data/compendium/feats.json", "[", "[ ")
        self.sent.clear()
        page.evaluate("async () => { await (await navigator.serviceWorker.getRegistration()).update(); }")
        self.until(page, "async () => (await caches.keys()).join() === 'toon-anvil-v99.0.0'", timeout=60)
        for path in ("core/rng.js", "modes/dm/loot.js", "data/compendium/feats.json"):
            self.assertEqual(self.kept(page, "toon-anvil-v99.0.0", f"/{path}"),
                             (self.app / path).read_text(encoding="utf-8"), path)
        whole = sorted({p for p, code in self.sent if code == 200 and not p.startswith("/api/")})
        self.assertEqual(whole, ["/core/rng.js", "/data/compendium/feats.json", "/modes/dm/loot.js", "/sw.js"],
                         "only what changed is sent again")


class Asking(words.Screens):
    """A screen asks for what it shows, and once."""

    def asked(self, mode, role="dm", token=None):
        """Everything one screen asked for when it opened."""
        page = self.page(role=role, last="kim", token=token)
        page.asked = []
        page.on("request", lambda r: page.asked.append(r.url.replace(self.base, "")))
        page.goto(f"{self.base}/#{mode}")
        page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
        page.wait_for_timeout(400)
        return page

    def test_a_screen_loads_no_rules_it_does_not_show(self):
        for mode in ("dm-deck", "dm-setup"):
            with self.subTest(mode):
                got = " ".join(self.asked(mode).asked)
                for book in ("monsters", "magic-items", "glossary"):
                    self.assertNotIn(f"compendium/{book}.json", got)

    def test_a_screen_loads_no_code_for_one_small_helper(self):
        for mode, not_these in (("dm-book", ("dm/loot.js", "dm/generators.js", "dm/panels.js")),
                                ("dm-story", ("dm/loot.js", "dm/generators.js", "dm/panels.js")),
                                ("dm-stage", ("connectors-panel.js",))):
            with self.subTest(mode):
                got = " ".join(self.asked(mode).asked)
                for script in not_these:
                    self.assertNotIn(script, got)

    def test_the_stage_reads_the_tables_once(self):
        page = self.asked("dm-stage")
        self.assertEqual(sum(u.endswith("dm-tables.json") for u in page.asked), 1)
        self.shows(page, "today's sky")

    def test_the_lobby_reads_the_campaigns_once_for_one_hit(self):
        self.host()
        page = self.asked("lobby", token=self.dm)
        page.asked.clear()
        self.hit("kim", 9)
        self.until(page, "async () => (await import('/core/store.js')).getState().characters[0].hp.current === 9")
        page.wait_for_timeout(300)
        self.assertEqual(page.asked.count("/api/campaigns"), 1, page.asked)

    def held(self, page, this, until):
        """`this` is answered only once `until` has been asked for. A page that
        waits for the one before it asks for the other never opens."""
        waiting, seen = [], []

        def hold(route):
            if seen:
                route.fallback()
            else:
                waiting.append(route)

        def let_go(route):
            seen.append(route.request.url)
            route.fallback()
            while waiting:
                waiting.pop().fallback()
        page.route(f"**{this}", hold)
        page.route(f"**{until}", let_go)
        return seen

    def test_what_does_not_wait_for_an_answer_is_asked_at_once(self):
        self.host()
        for role, mode, this, until in (
                ("player", "sheet", "/api/homebrew", "/api/table"),
                ("player", "sheet", "/api/encounters/current", "/data/dm-tables.json"),
                ("dm", "dm-stage", "/api/custom-monsters", "/api/encounters/current")):
            with self.subTest(f"{mode}: {this}"):
                page = self.page(role=role, last="kim",
                                 token=self.dm if role == "dm" else self.seat(f"Kim {this[-9:]}", None))
                page.set_default_timeout(6000)
                seen = self.held(page, this, until)
                page.goto(f"{self.base}/#{mode}")
                page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
                self.assertTrue(seen)

    def test_nothing_is_asked_twice_or_for_nothing_at_the_start(self):
        for role, mode in (("player", "sheet"), ("dm", "dm-stage")):
            with self.subTest(mode):
                asked = self.asked(mode, role=role).asked
                files = [u for u in asked if not u.startswith("/api/")]
                self.assertEqual(sorted({u for u in files if files.count(u) > 1}), [])
                self.assertEqual(asked.count("/api/health"), 1)
                for unread in ("conditions.json", "_meta.json"):
                    self.assertNotIn(unread, " ".join(files))
                other = "modes/sheet/sheet.js" if role == "dm" else "sim/encounter.js"
                self.assertNotIn(other, " ".join(files))


class Late(words.Screens):
    """What is fetched after the first screen is missed by nobody."""

    WIZARD = {**hero("wiz", "Wanda"), "classes": [{"class": "wizard", "subclass": None, "level": 3}],
              "spells": {"known": [], "prepared": ["magic-missile"]}}

    def hp(self):
        return self.disk("characters", "kim")["hp"]["current"]

    def test_the_stage_does_not_wait_for_the_spells_and_the_sheet_does(self):
        self.keep("characters", self.WIZARD)
        page = self.page(role="dm", last="wiz")
        waiting = []
        page.route("**/spells.json", lambda r: waiting.append(r))
        page.goto(f"{self.base}/#dm-stage")
        page.wait_for_selector("main [data-rendered='dm-stage'] button:visible")
        page.click("#seat")
        page.wait_for_function("() => document.querySelector('#modehead').innerText.includes('Play')")
        page.wait_for_timeout(300)
        self.assertEqual(page.locator("#hp-amount").count(), 0, "the sheet came without its spells")
        for route in waiting:
            route.fallback()
        page.wait_for_selector("#hp-amount")
        self.press(page, "Spells", "main")
        self.shows(page, "Magic Missile", "main")

    def test_the_first_blow_waits_for_the_fight_and_lands(self):
        page = self.page(last="kim")
        waiting = []
        page.route("**/modes/dm/runner.js", lambda r: waiting.append(r))
        page.goto(f"{self.base}/#sheet")
        page.fill("#hp-amount", "9")
        self.press(page, "Damage", "main")
        page.wait_for_timeout(300)
        self.assertEqual(self.hp(), 28)
        page.unroute("**/modes/dm/runner.js")
        for route in waiting:
            route.fallback()
        self.came(self.hp, 19)

    def test_the_fight_is_there_before_the_first_blow(self):
        page = self.page(last="kim")
        lost = self.drop(page, "/modes/dm/runner.js")
        with page.expect_response("**/modes/dm/runner.js"):
            page.goto(f"{self.base}/#sheet")
            page.wait_for_selector("#hp-amount")
        self.assertTrue(lost)
        page.wait_for_timeout(200)
        page.route("**/modes/dm/runner.js", lambda r: r.abort())
        page.fill("#hp-amount", "9")
        self.press(page, "Damage", "main")
        self.came(self.hp, 19)

    def test_a_blow_that_could_not_be_worked_out_says_so(self):
        page = self.page(last="kim")
        page.route("**/modes/dm/runner.js", lambda r: r.abort())
        page.goto(f"{self.base}/#sheet")
        page.fill("#hp-amount", "9")
        self.press(page, "Damage", "main")
        self.shows(page, "part of the app did not arrive", "#toast")
        self.assertEqual(self.hp(), 28)
