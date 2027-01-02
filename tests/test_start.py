"""What opening the app costs, and what a press or a piece of news costs.

Each test counts: what the server sent, what a screen asked for, how often it
was drawn. In a real browser against a real server, as in test_link.py, and
skipped where Playwright is not installed.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import tests.test_words as words
from tests.doors import hero_page
from tests._harness import QuietHandler, serve, hp_box, hurt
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
        self.gone = gone = []

        class Counting(QuietHandler):
            def do_GET(self):
                if gone:                        # the line is cut before a word of an answer
                    self.close_connection = True
                    return
                super().do_GET()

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

    def test_an_update_takes_over_while_a_file_is_never_answered(self):
        """The browser waits with the next version as long as the old worker has a request open."""
        self.write("sw.js", "SLOW = 20000", "SLOW = 1500")
        self.write("sw.js", "LOST = 40000", "LOST = 3000")
        version = "toon-anvil-v" + (APP.parent / "VERSION").read_text(encoding="utf-8").strip()
        held, let_go = [], threading.Event()
        self.addCleanup(let_go.set)

        class Holding(self.srv.RequestHandlerClass):
            def do_GET(self):
                if "held=" in self.path or "no-such-picture" in self.path:
                    held.append(self.path)
                    let_go.wait(120)
                super().do_GET()
        self.srv.RequestHandlerClass = Holding
        page = self.page(workers="allow")
        page.goto(self.base)
        page.wait_for_function("() => !!navigator.serviceWorker?.controller", timeout=60000)
        page.evaluate("""() => { window.got = [];
          fetch('/core/rng.js?held=1').then(async (r) => got.push((await r.text()).length > 100), () => got.push('lost'));
          fetch('/assets/no-such-picture.png').then(() => got.push('came'), () => got.push('gone')); }""")
        for _ in range(100):
            if len(held) >= 2:
                break
            page.wait_for_timeout(50)
        self.assertEqual(len(held), 2)
        self.write("sw.js", version, "toon-anvil-v99.0.0")
        page.evaluate("async () => { await (await navigator.serviceWorker.getRegistration()).update(); }")
        self.until(page, "async () => (await caches.keys()).join() === 'toon-anvil-v99.0.0'", timeout=30)
        self.assertEqual(page.evaluate("got"), [True, "gone"], "what is kept is given, and what is not is a lost one")

    def test_nothing_is_sent_twice_and_nothing_old_stays(self):
        version = "toon-anvil-v" + (APP.parent / "VERSION").read_text(encoding="utf-8").strip()
        page = self.page(workers="allow")
        page.goto(self.base)
        page.wait_for_function("() => !!navigator.serviceWorker?.controller", timeout=60000)
        plain = re.compile(r"^/~[0-9a-f]{12}(?=/)")      # the mark of the version, serve.py app_mark
        whole = [plain.sub("", p) for p, code in self.sent if code == 200 and not p.startswith("/api/")]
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
        try:
            self.until(page, "async () => (await caches.keys()).join() === 'toon-anvil-v99.0.0'", timeout=60)
        except AssertionError:
            # Seen once in some thirty full runs, never on its own: say where it stands.
            self.fail("the update never took over: " + page.evaluate("""async () => { const n = {};
              for (const v of await caches.keys()) n[v] = (await (await caches.open(v)).keys()).length;
              const r = await navigator.serviceWorker.getRegistration();
              return JSON.stringify([n, r.installing?.state, r.waiting?.state, r.active?.state]); }""")
                + f", {len(self.sent)} answers, the last {self.sent[-3:]}")
        for path in ("core/rng.js", "modes/dm/loot.js", "data/compendium/feats.json"):
            self.assertEqual(self.kept(page, "toon-anvil-v99.0.0", f"/{path}"),
                             (self.app / path).read_text(encoding="utf-8"), path)
        whole = sorted({plain.sub("", p) for p, code in self.sent if code == 200 and not p.startswith("/api/")})
        # The page too: the mark in it is another one.
        self.assertEqual(whole, ["/", "/core/rng.js", "/data/compendium/feats.json", "/index.html", "/modes/dm/loot.js", "/sw.js"],
                         "only what changed is sent again")

        # A screen that nobody opened since the update opens without the server too: its file came
        # under the mark of the version before, and what it imports is one with what the page has.
        page.reload()
        page.wait_for_function("() => !!navigator.serviceWorker?.controller && !!document.querySelector('main [data-rendered]')", timeout=60000)
        self.gone.append(1)
        got = page.evaluate("""async () => { const store = await import('/core/store.js'); store.setState({ probe: 7 });
          try { const m = await import('/modes/settings/settings.js'); await import('/modes/dm/loot.js');
            const twice = performance.getEntriesByType('resource').map((r) => r.name).filter((n) => /~.*~/.test(n));
            return [Object.keys(m).length > 0, twice]; } catch (e) { return String(e); } }""")
        self.assertEqual(got, [True, []])


class TakesOver(unittest.TestCase):
    """A new version must not stay waiting behind the old one. The browser does
    that only now and then, so here it forgets the first ask every time."""

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_it_asks_again_once_it_is_installed(self):
        code = """
          import { readFileSync } from 'node:fs';
          import vm from 'node:vm';
          const on = {}, later = []; let installed = false, asked = 0, over = false;
          const self = { addEventListener: (n, f) => { on[n] = f; }, location: new URL('http://x/sw.js'),
            skipWaiting: async () => { asked += 1; if (installed) over = true; } };
          vm.runInNewContext(readFileSync('app/sw.js', 'utf8'), { self, console, URL, RegExp, Request, Response,
            fetch: async () => new Response('a file'), setTimeout: (f, ms) => later.push([ms, f]),
            caches: { open: async () => ({ put: async () => {} }), match: async () => undefined } });
          let wait; on.install({ waitUntil: (p) => { wait = p; } });
          await wait; installed = true;
          const first = asked; later.forEach(([, f]) => f());
          console.log(JSON.stringify({ first, over, last: Math.max(0, ...later.map(([ms]) => ms)) }));
        """
        done = subprocess.run(["node", "--input-type=module", "-e", code], cwd=APP.parent, capture_output=True,
                              text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual(got["first"], 1, "it asks at once, as before")
        self.assertTrue(got["over"], "the browser forgot the first ask, and it never asked again")
        self.assertLess(got["last"], 30000, "a browser stops an idle worker after 30 seconds")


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
        # The Deck was among them. It is on the DM's one screen now, which has the fight.
        for mode in ("dm-setup",):
            with self.subTest(mode):
                got = " ".join(self.asked(mode).asked)
                for book in ("monsters", "magic-items", "glossary"):
                    self.assertNotIn(f"compendium/{book}.json", got)

    def test_a_screen_loads_no_code_for_one_small_helper(self):
        for mode, not_these in (("dm-book", ("dm/loot.js", "dm/generators.js", "dm/panels.js")),
                                ("dm-story", ("dm/loot.js", "dm/generators.js", "dm/panels.js")),
                                ("dm-stage", ("connectors-panel.js",)),
                                ("dm-screen", ("core/ruledesk.js",))):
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
                if mode == "sheet":            # a seat with no hero has a way to one
                    self.press(page, "Pick a hero", "main")
                    page.wait_for_selector("main [data-rendered='lobby'] button:visible")

    def test_nothing_is_asked_twice_or_for_nothing_at_the_start(self):
        for role, mode in (("player", "now"), ("dm", "dm-screen")):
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
        page.wait_for_function("() => document.querySelector('#modehead').innerText.includes('Now')")
        page.wait_for_timeout(300)
        self.assertEqual(page.locator("main .act-bar").count(), 0, "the sheet came without its spells")
        for route in waiting:
            route.fallback()
        page.wait_for_selector("main .act-bar")
        page.click("#modes [data-place='hero']")
        hero_page(page, "spells")
        self.shows(page, "Magic Missile", "main")

    def test_the_first_blow_waits_for_the_fight_and_lands(self):
        page = self.page(last="kim")
        waiting = []
        page.route("**/modes/dm/runner.js", lambda r: waiting.append(r))
        page.goto(f"{self.base}/#sheet")
        hurt(page, 9)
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
            page.wait_for_selector(".hero-vitals")
        self.assertTrue(lost)
        page.wait_for_timeout(200)
        page.route("**/modes/dm/runner.js", lambda r: r.abort())
        hurt(page, 9)
        self.came(self.hp, 19)

    def test_a_blow_that_could_not_be_worked_out_says_so(self):
        page = self.page(last="kim")
        page.route("**/modes/dm/runner.js", lambda r: r.abort())
        page.goto(f"{self.base}/#sheet")
        hurt(page, 9)
        self.shows(page, "part of the app did not arrive", "#toast")
        self.assertEqual(self.hp(), 28)


class OnePress(words.Screens):
    """A press or a piece of news draws what shows it, and once."""

    def setUp(self):
        super().setUp()
        self.host()
        self.keep("npcs", {"id": "n1", "campaignId": "c", "name": "Ilse", "notes": []})
        self.keep("npcs", {"id": "n2", "campaignId": "c", "name": "Tobias", "notes": []})
        self.keep("pages", {"id": "pg-q", "campaignId": "c", "kind": "quest", "name": "The light", "giverId": "n1",
                            "state": "open", "parts": [], "steps": [], "createdAt": "2026-12-01", "updatedAt": "2026-12-01"})
        self.keep("pages", {"id": "pg-l", "campaignId": "c", "kind": "lore", "name": "The tide",
                            "parts": [], "createdAt": "2026-12-01", "updatedAt": "2026-12-01"})
        self.log("downed", {}, summary="Kim fell")

    def log(self, kind, payload, **more):
        """Somebody else writes one line in the story."""
        self.lines = getattr(self, "lines", 0) + 1
        line = {"id": f"ev-{self.lines}", "ts": f"2026-12-24T10:00:{self.lines:02}.000Z", "type": kind, "v": 2,
                "campaignId": "c", "characterId": "kim", "payload": payload, **more}
        self.assertEqual(self.post("/api/events", [line], token=self.dm, headers={"X-Toon-Client": "tablet"}).status, 200)

    def change(self, kind, rid, **more):
        self.assertEqual(self.put(f"/api/{kind}/{rid}", {**self.disk(kind, rid), **more}, token=self.dm,
                                  headers={"X-Toon-Client": "tablet"}).status, 200)

    def watched(self, mode, part):
        """The screen, counting how often each `part` of it is made anew."""
        page = self.open(mode, role="dm", token=self.dm)
        self.heard_all(page)
        page.wait_for_timeout(600)
        page.asked = []
        page.on("request", lambda r: page.asked.append(r.url.replace(self.base, "")) if re.search("/api/(?!health|changes|stream)", r.url) else None)
        page.evaluate("""(part) => { window.made = {};
          new MutationObserver((all) => { for (const m of all) for (const n of m.addedNodes) for (const [k, sel] of Object.entries(part))
            if (n.nodeType === 1 && (n.matches(sel) || n.querySelector(sel))) made[k] = (made[k] || 0) + 1;
          }).observe(document.querySelector('main'), { childList: true, subtree: true }); }""", part)
        return page

    def made(self, page):
        page.wait_for_timeout(900)
        got = page.evaluate("() => { const was = window.made; window.made = {}; return was; }")
        self.assertEqual(page.crashed, [])
        return got

    DECK = {"whole": "[data-board]", "quests": ".quest-row", "days": ".calendar-panel > *"}

    def test_a_day_is_drawn_once_and_what_is_half_typed_stays(self):
        self.log("day_advanced", {"day": 12}, cat="world")
        page = self.watched("dm-deck", self.DECK)
        page.fill("[data-keep='quest-name']", "Half a na")
        page.get_by_text("Advance the day").first.click()
        self.came(lambda: len(self.story("day_advanced")), 2)
        got = self.made(page)
        self.assertEqual((got["whole"], got["quests"]), (1, 1))
        self.shows(page, "Day 13", "main")
        self.assertEqual(page.input_value("[data-keep='quest-name']"), "Half a na")
        self.assertEqual(page.evaluate("() => document.activeElement.innerText"), "Advance the day")

    def test_a_roll_leaves_the_quests_and_the_days_alone(self):
        page = self.watched("dm-deck", self.DECK)
        page.locator("[data-keep='quest-name']").press_sequentially("Half")
        self.log("roll", {"total": 9})
        self.assertEqual(self.made(page), {})
        # A line they do show is there.
        self.log("quest_step", {"quest": "Lost keeper", "step": "Found the boat", "threadKey": "quest:lost keeper"},
                 summary="Lost keeper: Found the boat")
        self.until(page, "() => document.querySelector('.quest-offer')")
        self.log("downed", {"day": 12}, summary="Bo fell")
        self.until(page, "() => document.querySelector('main').textContent.includes('Bo fell')")
        self.assertNotIn("whole", self.made(page))
        page.keyboard.type(" a name")
        self.assertEqual(page.input_value("[data-keep='quest-name']"), "Half a name")

    def test_a_person_who_gave_no_quest_draws_no_quest(self):
        page = self.watched("dm-deck", self.DECK)
        self.change("npcs", "n2", name="Tobias Wick")
        self.change("pages", "pg-l", name="The high tide")
        self.assertEqual(self.made(page), {})
        self.change("npcs", "n1", name="Ilse of the marsh")
        self.shows(page, "From Ilse of the marsh", ".quest-board")
        self.change("pages", "pg-q", name="The light is out")
        self.shows(page, "The light is out", ".quest-board")

    STORY = {"whole": ".story-body"}

    def test_a_tap_on_the_story_asks_nothing(self):
        page = self.watched("dm-story", self.STORY)
        self.press(page, "Notable only", "main")
        self.until(page, "() => [...document.querySelectorAll('.feed-filters button')].at(-1).ariaPressed === 'true'")
        self.assertEqual(self.made(page), {"whole": 1})
        self.assertEqual(page.asked, [])

    def test_a_page_draws_the_story_once_and_a_late_line_still_comes(self):
        page = self.watched("dm-story", self.STORY)
        page.fill("[data-keep='story-search']", "Kim")
        self.made(page)
        self.change("pages", "pg-q", name="The light is out")
        self.shows(page, "The light is out", ".story-body")
        page.wait_for_timeout(1700)
        self.assertEqual(self.made(page), {"whole": 1})
        self.assertNotIn("/api/campaigns", page.asked)
        self.assertEqual(page.input_value("[data-keep='story-search']"), "Kim")
        # One line that the server tells nobody about, a moment after a page.
        reads = []

        def second(route):
            reads.append(1)
            if len(reads) == 2:
                with (self.sandbox.data / "events.jsonl").open("a", encoding="utf-8") as log:
                    log.write(json.dumps({"id": "late", "ts": "2026-12-24T11:00:00.000Z", "type": "journal", "v": 2, "for": "dm",
                                          "campaignId": "c", "characterId": "kim", "summary": "Kim was told late", "payload": {}}) + "\n")
            route.fallback()
        page.route("**/api/events?cursor=*", second)
        self.change("pages", "pg-l", name="The high tide")
        self.shows(page, "Kim was told late", ".story-body")

    def test_prep_asks_again_only_for_what_changed(self):
        page = self.watched("dm-prep", {"whole": ".prep-sheet"})
        self.hit("kim", 9)
        self.assertEqual(self.made(page), {"whole": 1})
        kinds = {u.split("?")[0].split("/")[2] for u in page.asked}
        self.assertEqual(kinds & {"campaigns", "npcs", "maps", "pages"}, set(), page.asked)
        self.change("npcs", "n2", name="Tobias Wick")
        self.until(page, "() => [...document.querySelectorAll('.prep-sheet option')].some((o) => o.textContent === 'Tobias Wick')")
        self.change("campaigns", "c", factions=[{"id": "f1", "name": "The Veil", "standing": 0}])
        self.until(page, "() => [...document.querySelectorAll('.prep-sheet option')].some((o) => o.textContent === 'The Veil')")

    def test_a_screen_that_opens_reads_the_pages_once(self):
        for mode in ("dm-story", "dm-prep"):
            with self.subTest(mode):
                page = self.page(role="dm", last="kim", token=self.dm)
                asked = []
                page.on("request", lambda r: asked.append(r.url) if "/api/pages" in r.url and "light=1" not in r.url else None)
                page.goto(f"{self.base}/#{mode}")
                page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
                page.wait_for_timeout(800)
                self.assertEqual(len(asked), 1, asked)
