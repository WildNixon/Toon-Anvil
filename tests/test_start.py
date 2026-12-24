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
