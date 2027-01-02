"""Where a campaign stands, and the one thing to do next (core/life.js, ui/life-row.js).

First what is worked out, alone in Node. Then the row in a browser: that its one
button does the thing, that a session goes with Run, that Space presses it. And
that a player gets neither the row nor what it is worked out from.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest

import tests.test_v361_adventure as adventure
import tests.test_words as words
from tests.test_link import hero
from tests.test_screen import APP, BELL, Bell
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

GO = "[data-keep='life:go']"


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Worked(unittest.TestCase):
    def js(self, body):
        code = (f"const l = await import({json.dumps((APP / 'core/life.js').as_uri())}); const s = await import({json.dumps((APP / 'core/screen.js').as_uri())});"
                f"const pages = {json.dumps(BELL)}; const c = {json.dumps({**CAMPAIGN, 'regions': []})};"
                "const at = (more = {}) => { const { step, night, next } = l.lifeOf({ campaign: c, pages, tab: 'main', ...more }); return [step, next.does, next.words, next.button, night]; };"
                "const full = (p) => s.openGaps(p).reduce((q, g) => s.skipGap(q, g.id), p); const ready = pages.map(full);"
                f"const out = await (async () => {{ {body} }})(); console.log(JSON.stringify(out));")
        fake = ("globalThis.localStorage = { getItem: () => null, setItem() {} }; globalThis.document = { addEventListener() {}, createElement: () => ({}), querySelector: () => null };"
                "globalThis.addEventListener = () => {}; globalThis.window = globalThis; globalThis.location = { hash: '', origin: 'http://x' };")
        got = subprocess.run(["node", "--input-type=module", "-e", fake + code], capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-1500:])
        return json.loads(got.stdout.splitlines()[-1])

    def test_a_book_is_brought_in_first(self):
        got = self.js("""const book = { ...c, sourceSlug: 'salt', sourceName: 'The Salt Bell.pdf' }, reading = { name: 'The Salt Bell', page: 60, pages: 96 };
          return [at({ campaign: null, pages: [] }), at({ campaign: null, pages: [], reading }), at({ campaign: book, pages: [] }), at({ pages: [], reading }), at({ campaign: book }),
            at({ campaign: { ...book, filed: [{ book: 'x', id: 'y', as: 'lore' }] }, pages: [] }), at({ campaign: book, pages: [], nights: 1 }), at({ pages: [] })];""")
        self.assertEqual([x[:2] for x in got], [["bring-in", "begin"], ["bring-in", "reading"], ["bring-in", "book"], ["bring-in", "reading"], ["get-ready", "fill"],
                                                ["get-ready", "host"], ["play", "start"], ["get-ready", "host"]])
        self.assertEqual(got[2][2], "look through The Salt Bell")
        self.assertIn("page 60 of 96", got[1][2])

    def test_what_blocks_play_comes_before_the_players(self):
        got = self.js("""const drafted = pages.map((p) => (p.id === 'ch1' ? s.putDrafts(p, s.openGaps(p).map((g) => ({ id: g.id, text: 'A line of a model.' }))) : p));
          const cellar = ready.map((p) => (p.id === 'cellar' ? pages.find((x) => x.id === 'cellar') : p));
          const marsh = ready.map((p) => (p.id === 'ch2' ? pages.find((x) => x.id === 'ch2') : p));
          return [at(), at({ pages: cellar }), at({ pages: marsh }), at({ pages: drafted }), at({ pages: ready, table: { open: true } }), at({ pages: ready, table: { open: true }, players: 3 }),
            l.lifeOf({ campaign: c, pages: cellar }).next.scene];""")
        self.assertEqual([x[1] for x in got[:6]], ["fill", "fill", "host", "drafts", "code", "start"])
        self.assertEqual(got[0][2], "fill 4 open things in The Bell Tower")
        self.assertEqual((got[1][2], got[6]), ("fill 2 open things in The Salt Cellar", "cellar"), "another scene of the same chapter")
        self.assertTrue(all(x[0] == "get-ready" for x in got[:6]))

    def test_a_session_one_thing_after_the_other(self):
        got = self.js("""const on = { open: true, started: true }, at2 = (scene, more) => at({ campaign: { ...c, screen: { scene } }, table: on, nights: 4, ...more });
          return [at2('cellar', { fight: { wait: 4 } }), at2('cellar', { tab: 'combat', fight: { in: 4, foes: 3 } }), at2('cellar', { fight: { in: 4, on: true, who: 'Ada' } }), at2('cellar', { fight: { done: 'cellar' } }), at2('fire'),
            at2('fire', { tab: 'talk' }), at2('ch2', { tab: 'out' }), at2('ch2', { tab: 'elsewhere' }), at2('x', { pages: [] }), at({ nights: 4 }), at({ nights: 4, ended: true }), at({ table: on })];""")
        self.assertEqual([x[1] for x in got], ["foes", "fight", "turn", "scene", "tab", "scene", "close", "tab", "close", "start", "recap", "tab"])
        self.assertEqual({x[0] for x in got}, {"play"})
        self.assertEqual([x[4] for x in got], [4] * 9 + [None, None, 1])
        self.assertEqual((got[2][2], got[4][3], got[9][2]), ("Ada's turn", "Open Talk", "begin session 5"))

    def test_the_foes_come_before_the_fight(self):
        got = self.js("""const on = { open: true, started: true }, talk = pages.map((p) => (p.id === 'cellar' ? { ...p, run: { opens: 'talk' } } : p.id === 'fire' ? { ...p, run: { opens: 'combat' } } : p));
          const at2 = (scene, tab, fight, more) => at({ campaign: { ...c, screen: { scene } }, table: on, nights: 1, tab, fight, ...more });
          return [at2('cellar', 'combat', { in: 1, foes: 0, wait: 4 }), at2('cellar', 'main', { wait: 0 }), at2('cellar', 'combat', { wait: 0 }), at2('cellar', 'combat', { in: 1, foes: 0, wait: 0 }), at2('cellar', 'combat', { in: 1, foes: 1, wait: 0 }),
            at2('cellar', 'main', { wait: 4 }, { pages: talk }), at2('cellar', 'talk', { wait: 4 }, { pages: talk }), at2('fire', 'combat', { wait: 1 }, { pages: talk })];""")
        self.assertEqual([x[1] for x in got], ["foes", "tab", "scene", "scene", "fight", "tab", "scene", "foes"])
        self.assertEqual(got[2][2], "no foes to bring in. Add one here, or go on to By the Fire")
        self.assertEqual((got[5][2], got[5][3]), ("the scene is played on Talk", "Open Talk"), "the tab the DM chose wins")
        self.assertEqual((got[6][2], got[7][2]), ("go on to By the Fire", "the scene is played on Combat"))

    def test_the_same_evening_is_the_same_session(self):
        got = self.js("return [at({ nights: 2 }), at({ nights: 2, goesOn: true })];")
        self.assertEqual([x[2] for x in got], ["begin session 3", "go on with session 2"])

    def test_only_the_dm_ends_it(self):
        got = self.js("""const over = { ...c, life: { finishedAt: 'x' } }, away = { ...c, life: { finishedAt: 'x', putAwayAt: 'y' } };
          return [at({ campaign: over, nights: 3, ended: true }), at({ campaign: over, nights: 3 }), at({ campaign: over, table: { open: true, started: true } }), at({ campaign: away }), at({ campaign: { ...c, life: 'broken' }, nights: 3 })];""")
        self.assertEqual([x[:2] for x in got], [["wind-down", "recap"], ["wind-down", "wind"], ["wind-down", "close"], ["put-away", "begin"], ["play", "start"]])

    def test_what_was_filed_is_kept_once(self):
        got = self.js("""const x = {}, a = { title: 'The March', body: 'Salt.' }; for (const as of ['lore', 'region']) l.keepFiled(x, { book: 'B', id: l.sectionId(a), as, ref: ['places', 'r'] });
          l.keepFiled(x, { book: 'C', id: 'z', as: 'npc', ref: null }); return { n: x.filed.length, as: l.filedOf(x, 'B').get(l.sectionId(a)).as, none: l.filedOf({ filed: [null, 3] }, 'B').size };""")
        self.assertEqual(got, {"n": 2, "as": "region", "none": 0})


class Row(Bell):
    def desk(self, part="main", token=None):
        page = self.open("dm-screen", role="dm", token=token)
        self.tab(page, part)
        page.wait_for_selector("#life:not([data-waits]) .life-go")
        return page

    def says(self, page, words, button=None):
        self.until(page, "(w) => document.querySelector('.life-next').textContent.includes(w)", words)
        if button:
            self.assertEqual(page.get_attribute(GO, "data-says"), button)

    def step(self, page):
        return page.inner_text(".life-steps [aria-current='step']")

    def running(self, page):
        return page.get_attribute("[data-keep='scr:run']", "aria-pressed") == "true"

    def played(self, n=1):
        with (self.sandbox.data / "events.jsonl").open("a", encoding="utf-8") as f:
            for i in range(n):
                f.write(json.dumps({"id": f"n{i}", "ts": f"2026-01-0{i + 1}T20:00:00Z", "type": "session_start", "cat": "session", "v": 2, "campaignId": "c", "sessionId": f"s-{i}", "payload": {}}) + "\n")

    def test_the_whole_evening_with_one_button(self):
        page = self.desk("Main")
        self.assertEqual(self.step(page), "Get ready")
        self.says(page, "fill 4 open things in The Bell Tower", "Fill them")
        page.click(GO)
        self.came(lambda: len(self.disk("pages", "ch1").get("run", {}).get("lines", [])), 4)
        for name in ("The Salt Cellar", "By the Fire"):
            self.says(page, name)
            page.click(GO)
        self.says(page, "ask the players in", "Open the table")
        page.click(GO)
        page.wait_for_selector("main [data-rendered='dm-screen'] .ready-door .big-code")      # the code stands on the board
        page.click("main button:text-is('Open the Lobby')")
        page.wait_for_selector("main [data-rendered='lobby'] .big-code")
        self.assertFalse(page.locator("#life").is_visible())
        self.assertFalse(self.running(page))
        page.click("main button:text-is('Start the session')")
        page.wait_for_selector("main [data-rendered='dm-screen']")
        self.assertTrue(self.running(page), "a session that started in the Lobby runs the screen")
        self.until(page, "() => document.querySelector(\".life-steps [aria-current='step']\")?.innerText === 'Play, session 1'")
        # One press of the switch undoes it, and the session goes on.
        page.click("[data-keep='scr:setup']")
        self.assertFalse(self.running(page))
        self.assertIn("session 1", self.step(page))
        page.click("[data-keep='scr:run']")
        page.click("[data-keep='scr:close']")
        self.shows(page, "That was tonight", "main")
        self.assertFalse(self.running(page))
        self.assertEqual([e["payload"]["via"] for e in self.story("session_end")], ["screen"])
        self.assertEqual([e["payload"]["via"] for e in self.story("session_start")], ["lobby"])
        self.says(page, "write down how it went", "Write the recap")
        page.click(GO)
        page.wait_for_selector(".recap-write")
        page.click("#modes [data-place='main']")
        # Opened again the same evening it is the same session, and the row says so.
        self.says(page, "go on with session 1", "Start the session")
        page.click(GO)
        self.until(page, "() => document.querySelector(\".life-steps [aria-current='step']\")?.innerText === 'Play, session 1'")
        self.assertEqual(len({e["sessionId"] for e in self.story("session_start")}), 1)
        self.assertEqual(page.crashed, [])

    def test_what_ended_is_said_of_its_own_campaign_until_the_next_start(self):
        self.keep("campaigns", {**CAMPAIGN, "id": "d", "name": "Ash on the Water", "active": False})
        page = self.desk("Main")
        for press in ("scr:start", "scr:close"):
            page.click(f"[data-keep='{press}']")
        self.shows(page, "That was tonight", "main")
        self.go_to(page, "Ash on the Water")
        self.assertNotIn("Write the recap", page.inner_text("body"))
        self.assertNotIn("That was tonight", page.inner_text("main"))
        self.go_to(page, CAMPAIGN["name"])
        self.shows(page, "That was tonight", "main")
        page.click("[data-keep='scr:start']")
        page.wait_for_selector("[data-keep='scr:close']")
        self.assertNotIn("That was tonight", page.inner_text("main"))
        self.assertEqual(page.crashed, [])

    def go_to(self, page, name):
        page.click(".life-camp")
        page.click(f".life-list button:text-is('{name}')")
        self.until(page, "(n) => document.querySelector('.life-camp').textContent === n && !document.querySelector('#life').hasAttribute('data-waits')", name)

    def test_two_buttons_at_once_start_one_session(self):
        self.played()
        page = self.desk("Main")
        opened = []
        page.on("request", lambda r: opened.append(r.url) if r.url.endswith("/api/table/open") else None)
        self.says(page, "begin session 2")
        page.evaluate("(go) => { document.querySelector(\"[data-keep='scr:start']\").click(); document.querySelector(go).click(); }", GO)
        page.wait_for_selector("[data-keep='scr:close']")
        page.wait_for_timeout(500)
        self.assertEqual((len(opened), len(self.story("session_start"))), (1, 2))
        self.assertEqual(page.crashed, [])

    def cellar(self, **scene):
        self.keep("campaigns", {**CAMPAIGN, "screen": {"scene": "cellar"}})
        self.keep("pages", {**next(p for p in BELL if p["id"] == "cellar"), **scene})
        self.host()
        return self.desk("Main", token=self.dm)

    def test_only_heroes_of_this_campaign_and_the_foes_first(self):
        self.keep("characters", {**self.disk("characters", "kim"), "campaignId": "c"})
        self.keep("characters", {**self.disk("characters", "kim"), "id": "zed", "name": "Zed Elsewhere", "campaignId": "d"})
        page = self.cellar()
        self.tab(page, "Combat")
        page.click("main button:text-is('+ Kim Ironhand')")
        self.says(page, "the scene is a fight", "Bring the foes in")
        page.click(GO)
        self.says(page, "5 in the fight", "Start the fight")
        names = page.inner_text("main")
        self.assertEqual(page.locator("main .combatant").count(), 5, "Kim once, and nobody of another campaign")
        self.assertIn("Goblin Warrior 3", names)
        self.assertEqual(page.crashed, [])

    def test_a_fight_without_foes_does_not_hold_up_the_evening(self):
        page = self.cellar(parts=[{"id": "x", "who": "dm", "text": "Two [Salt Wights](monsters/salt-wight) guard the salt."}])
        self.says(page, "the scene is a fight", "Open Combat")
        page.click(GO)
        self.says(page, "no foes to bring in. Add one here, or go on to By the Fire", "Next scene")
        page.click(GO)
        self.came(lambda: self.disk("campaigns", "c")["screen"]["scene"], "fire")

    def test_drafts_are_shown_in_set_up(self):
        self.keep("pages", self.drafted("ch1"))
        page = self.desk("Main")
        page.click("[data-keep='scr:run']")
        self.says(page, "look at 4 drafts", "Look at them")
        page.click(GO)
        self.until(page, "() => document.querySelector(\"[data-keep='scr:setup']\").getAttribute('aria-pressed') === 'true'")
        self.shows(page, "A line of a model.", "main")
        self.assertEqual(page.crashed, [])

    def drafted(self, rid):
        code = (f"const s = await import({json.dumps((APP / 'core/screen.js').as_uri())}); const p = {json.dumps(next(p for p in BELL if p['id'] == rid))};"
                "console.log(JSON.stringify(s.putDrafts(p, s.openGaps(p).map((g) => ({ id: g.id, text: 'A line of a model.' })))));")
        fake = ("globalThis.localStorage = { getItem: () => null, setItem() {} }; globalThis.document = { addEventListener() {}, createElement: () => ({}), querySelector: () => null };"
                "globalThis.addEventListener = () => {}; globalThis.window = globalThis; globalThis.location = { hash: '', origin: 'http://x' };")
        return json.loads(subprocess.run(["node", "--input-type=module", "-e", fake + code], capture_output=True, encoding="utf-8", timeout=60, check=True).stdout)

    def test_the_stage_tells_the_row_too(self):
        self.keep("campaigns", {**CAMPAIGN, "id": "d", "name": "Ash on the Water", "active": False})
        page = self.open("dm-stage", role="dm")
        self.says(page, "fill 4 open things in The Bell Tower", "Fill them")
        self.go_to(page, "Ash on the Water")
        self.says(page, "ask the players in")
        self.assertEqual(page.crashed, [])

    def test_an_open_table_goes_by_the_new_name(self):
        dm = self.post("/api/table/open", {"name": "DM", "campaignId": "c", "campaignName": CAMPAIGN["name"]}).body["token"]
        named = lambda: self.get("/api/table", token=dm).body["campaignName"]
        self.keep("campaigns", {**CAMPAIGN, "name": "The Bell Below"})
        self.assertEqual(named(), "The Bell Below")
        self.assertNotIn("Bell", self.get("/api/table").raw.decode(), "whoever has no seat is not told")
        (self.sandbox.data / "campaigns" / "c.json").unlink()
        self.assertEqual(named(), CAMPAIGN["name"], "of one that is gone, the name it had")

    def test_started_from_the_row_the_table_opens_too(self):
        self.played(3)
        page = self.desk("Main")
        self.says(page, "begin session 4", "Start the session")
        page.evaluate("() => document.activeElement.blur()")
        page.keyboard.press("Space")
        self.told(page, "The code for the players is")
        self.until(page, "() => document.querySelector(\".life-steps [aria-current='step']\")?.innerText === 'Play, session 4'")
        self.assertTrue(self.running(page))
        table = self.get("/api/table", token=page.evaluate("() => localStorage.getItem('toonanvil.token')")).body
        self.assertTrue(table["started"])
        self.assertEqual(table["campaignName"], CAMPAIGN["name"])
        self.assertEqual(len(self.story("session_start")), 4)
        self.assertEqual(page.crashed, [])

    def test_a_fight_from_its_foes_to_the_next_scene(self):
        self.keep("campaigns", {**CAMPAIGN, "screen": {"scene": "cellar"}})
        self.host()
        page = self.desk("Main", token=self.dm)
        self.says(page, "the scene is a fight", "Bring the foes in")
        page.click(GO)
        self.says(page, "in the fight", "Start the fight")
        self.assertEqual(page.get_attribute(".scr-body", "aria-label"), "Combat")
        self.assertEqual(page.locator("main .combatant").count(), 5, "three goblins, an ogre and the one hero")
        page.click(GO)
        self.says(page, "'s turn", "Next turn")
        was = page.inner_text(".life-next")
        page.evaluate("() => document.activeElement.blur()")
        page.keyboard.press("Space")
        self.until(page, "(w) => document.querySelector('.life-next').innerText !== w", was)
        page.click("main button:text-is('Clear')")
        self.says(page, "go on to By the Fire", "Next scene")
        page.click(GO)
        self.came(lambda: self.disk("campaigns", "c")["screen"]["scene"], "fire")
        self.assertEqual(page.crashed, [])

    def test_on_the_stage_the_row_begins_the_fight_and_moves_the_turn_on(self):
        self.keep("campaigns", {**CAMPAIGN, "screen": {"scene": "cellar"}})
        self.host()
        page = self.desk("Main", token=self.dm)
        self.says(page, "the scene is a fight", "Bring the foes in")
        page.click(GO)
        self.says(page, "in the fight", "Start the fight")
        page.evaluate("() => { location.hash = '#dm-stage'; }")
        self.until(page, "() => document.querySelector('#view').dataset.rendered === 'dm-stage'")
        self.says(page, "in the fight", "Start the fight")
        page.click(GO)
        self.says(page, "'s turn", "Next turn")
        for turn in (1, 2):
            page.click(GO)
            self.came(lambda: self.disk("encounters", "current").get("turn"), turn)
        self.assertEqual(page.evaluate("location.hash"), "#dm-stage", "it stays where the DM is")
        self.assertEqual(page.crashed, [])

    def test_a_press_before_the_stage_is_ready_is_not_sent_to_another_screen(self):
        """The row had the words of the screen before, and the press went to Combat."""
        self.keep("campaigns", {**CAMPAIGN, "screen": {"scene": "cellar"}})
        self.host()
        page = self.desk("Main", token=self.dm)
        self.says(page, "the scene is a fight", "Bring the foes in")
        page.click(GO)
        self.says(page, "in the fight", "Start the fight")
        late, held = [], [True]
        page.route("**/api/pages*", lambda r: late.append(r) if held[0] else r.continue_())
        page.evaluate("() => { location.hash = '#dm-stage'; }")
        self.until(page, "() => document.querySelector('#view').dataset.rendered === 'dm-stage'")
        self.until(page, "() => document.querySelector('#life').hasAttribute('data-waits')")
        page.keyboard.press("Space")
        for _ in range(100):
            if late:
                break
            page.wait_for_timeout(50)
        self.assertTrue(late)
        held[0] = False
        for r in late:
            r.continue_()
        page.wait_for_selector("#life:not([data-waits]) .life-go")
        self.assertEqual(page.evaluate("location.hash"), "#dm-stage")
        page.click(GO)
        self.says(page, "'s turn", "Next turn")
        self.assertEqual(page.crashed, [])

    def test_on_the_stage_the_row_follows_the_buttons_of_the_stage(self):
        """It said "Close the table" all through a fight that was begun there, and Space would have closed it."""
        self.keep("characters", hero("ann", "Ann Ashdown"))
        self.host()
        page = self.open("dm-stage", role="dm", token=self.dm)
        page.wait_for_selector("#life:not([data-waits]) .life-go")
        before = page.get_attribute(GO, "data-says")
        self.press(page, "Everyone")
        self.press(page, "Roll initiative & start")
        self.says(page, "'s turn", "Next turn")
        page.evaluate("() => { document.activeElement.blur(); window.confirm = () => { window.asked = true; return true; }; }")
        self.came((self.sandbox.data / "encounters" / "current.json").exists, True)     # the fight is drawn before it is kept
        page.keyboard.press("Space")
        self.came(lambda: self.disk("encounters", "current").get("turn"), 1)
        self.assertIsNone(page.evaluate("() => window.asked || null"))
        page.click("main button:text-is('Clear')")
        self.until(page, "(w) => document.querySelector('.life-go').dataset.says === w", before)
        self.assertEqual(page.crashed, [])

    def test_space_is_only_the_rows_when_nothing_else_has_it(self):
        page = self.desk("Main")
        lines = lambda: len((self.disk("pages", "ch1").get("run") or {}).get("lines", []))
        self.assertEqual(page.inner_text(f"{GO} kbd"), "Space")
        page.focus("[data-keep='scr:scene']")
        page.keyboard.press("Space")
        page.keyboard.press("Escape")
        page.focus("main details > summary")
        for key in ("Shift+Tab", "Tab", "Space"):
            page.keyboard.press(key)
        self.assertTrue(page.evaluate("() => document.activeElement.matches('main details > summary') && document.activeElement.parentNode.open"))
        self.tab(page, "Campaign")
        page.fill("[data-keep='scr:house']", "A flask")
        page.keyboard.press("Space")
        self.assertEqual(page.input_value("[data-keep='scr:house']"), "A flask ")
        page.click(".life-camp")
        page.keyboard.press("Escape")
        page.evaluate("() => document.activeElement.blur()")
        page.keyboard.press("Control+Space")
        page.wait_for_timeout(300)
        self.assertEqual(lines(), 0)
        at = page.evaluate("() => { document.activeElement.blur(); return scrollY; }")
        page.keyboard.press("Space")
        self.came(lines, 4)
        self.assertEqual(page.evaluate("() => scrollY"), at, "the page does not scroll")

    def day(self):
        return self.disk("campaigns", "c")["day"]

    def clicked(self, page, sel):
        """A press of the mouse, which leaves the focus there."""
        page.click(sel)
        page.wait_for_selector("#life:not([data-waits]) .life-go")

    def test_after_a_press_of_the_mouse_space_is_the_next_thing(self):
        page = self.cellar()
        page.set_viewport_size({"width": 1366, "height": 768})
        self.says(page, "the scene is a fight", "Bring the foes in")
        self.clicked(page, "[data-keep='clock:1440']")
        self.came(self.day, 13)
        self.assertEqual(page.evaluate("() => document.activeElement.dataset.keep"), "clock:1440", "the focus is where the press was")
        page.keyboard.press("Space")
        self.says(page, "5 in the fight", "Start the fight")
        self.assertEqual(self.day(), 13)
        self.clicked(page, "[data-keep='scr:run']")
        page.keyboard.press("Space")
        self.says(page, "'s turn", "Next turn")
        # A blow, a key of the desk, and Space more than once: the turn moves, and nobody is hit again.
        who = "[...document.querySelectorAll('.combatant')].find((n) => n.innerText.includes('Ogre')).querySelector('[data-keep^=\"hit:\"]').dataset.keep.slice(4)"
        ogre = page.evaluate("() => " + who)
        self.assertTrue(page.evaluate("() => { window.blows = []; document.addEventListener('click', (e) => { const b = e.target.closest('button'); if (b && !b.matches('.life-go')) window.blows.push(b.dataset.keep || b.innerText); }, true); return true; }"))
        page.fill(f"[data-keep='amount:{ogre}']", "5")
        self.clicked(page, f"[data-keep='hit:{ogre}']")
        hp = lambda: next(c["hp"] for c in self.disk("encounters", "current")["combatants"] if c["id"] == ogre)        # noqa: E731
        most = next(c["hpMax"] for c in self.disk("encounters", "current")["combatants"] if c["id"] == ogre)
        self.came(hp, most - 5)
        turn = lambda: page.inner_text(".life-next")        # noqa: E731
        for _ in range(3):
            page.keyboard.press("ArrowDown")
            page.focus(f"[data-keep='hit:{ogre}']")      # as a screen that is drawn again gives it back
            was = turn()
            page.keyboard.press("Space")
            self.until(page, "(w) => document.querySelector('.life-next').innerText !== w", was)
        self.assertEqual(hp(), most - 5)
        self.assertEqual(page.evaluate("() => window.blows"), [f"hit:{ogre}"])
        self.assertEqual(page.crashed, [])

    def test_a_tick_set_with_the_mouse_is_not_taken_out_by_space(self):
        page = self.cellar()
        self.keep("campaigns", {**self.disk("campaigns", "c"), "screen": {"scene": "cellar", "house": [{"id": "h1", "text": "A flask", "on": False}]}})
        page.reload()
        self.tab(page, "Campaign")
        page.click("[data-keep='height:world']")
        self.says(page, "the scene is a fight", "Bring the foes in")
        tick, on = "[data-keep='scr:house:h1']", lambda: self.disk("campaigns", "c")["screen"]["house"][0]["on"]
        self.clicked(page, tick)
        self.came(on, True)
        page.focus(tick)
        page.keyboard.press("Space")
        self.says(page, "5 in the fight", "Start the fight")
        self.assertTrue(on())
        # Whoever comes to it by Tab sets it with Space.
        self.tab(page, "Campaign")
        page.focus(tick)
        for key in ("Shift+Tab", "Tab", "Space"):
            page.keyboard.press(key)
        self.came(on, False)
        self.says(page, "5 in the fight", "Start the fight")
        self.assertEqual(page.crashed, [])

    def test_space_on_a_tick_is_not_lost_when_the_screen_is_drawn_in_between(self):
        page = self.cellar()
        house = [{"id": "h1", "text": "A flask", "on": False}]
        self.keep("campaigns", {**self.disk("campaigns", "c"), "screen": {"scene": "cellar", "house": house}})
        page.reload()
        self.tab(page, "Campaign")
        page.click("[data-keep='height:world']")
        tick, on = "[data-keep='scr:house:h1']", lambda: self.disk("campaigns", "c")["screen"]["house"][0]["on"]
        again = """async () => {
          const was = document.activeElement;
          await (await import('/modes/dm/deck.js')).heard({ id: 'c' }, { all: true });
          return !was.isConnected;
        }"""
        page.wait_for_selector(tick)
        page.focus(tick)
        for key in ("Shift+Tab", "Tab"):
            page.keyboard.press(key)
        page.keyboard.down("Space")
        self.assertTrue(page.evaluate(again), "it was drawn again")
        page.keyboard.up("Space")
        self.came(on, True)
        # Once, and not twice. And with nothing in between it is the browser's own, as before.
        page.wait_for_timeout(300)
        self.assertTrue(on())
        page.keyboard.press("Space")
        self.came(on, False)
        page.wait_for_timeout(300)
        self.assertFalse(on())
        self.assertEqual(page.crashed, [])

    def test_whoever_goes_by_tab_presses_with_space(self):
        page = self.cellar()
        page.set_viewport_size({"width": 1366, "height": 768})
        self.says(page, "the scene is a fight", "Bring the foes in")
        page.focus("[data-keep='clock:60']")
        page.keyboard.press("Tab")
        page.keyboard.press("Tab")
        self.assertEqual(page.evaluate("() => document.activeElement.dataset.keep"), "clock:1440")
        page.keyboard.press("Space")
        self.came(self.day, 13)
        page.wait_for_timeout(300)
        self.says(page, "the scene is a fight", "Bring the foes in")
        self.assertEqual(self.day(), 13, "one press is one")

    def test_a_sheet_and_a_list_have_space_themselves(self):
        page = self.cellar()
        page.set_viewport_size({"width": 1366, "height": 768})
        self.says(page, "the scene is a fight", "Bring the foes in")
        page.keyboard.press("?")
        page.wait_for_selector(".key-list")
        # The sheet came with a key, and has the focus on its button.
        page.keyboard.press("Space")
        page.wait_for_selector(".key-list", state="detached")
        # Opened with the mouse, the list has the focus on its first button.
        page.click(".life-camp")
        page.wait_for_selector(".life-list button:focus")
        page.keyboard.press("Space")
        page.wait_for_selector("[aria-label='New name']")
        page.keyboard.press("Escape")
        page.click("#hour .clock-now")
        page.wait_for_selector("#hour .clock-list button:focus")
        page.keyboard.press("Space")
        self.came(lambda: self.disk("campaigns", "c").get("time"), 490)
        self.says(page, "the scene is a fight", "Bring the foes in")
        # Something that comes up while the key is down is not answered, and nothing is done under it.
        page.evaluate("() => document.activeElement.blur()")
        page.keyboard.down("Space")
        page.evaluate("() => { import('/ui/kit.js').then((k) => k.askSheet('Sure?', (done) => [Object.assign(document.createElement('button'), { className: 'sheet-act', type: 'button', textContent: 'Yes', onclick: () => { window.yes = true; done(1); } })])); }")
        page.wait_for_selector(".sheet-act:focus")
        page.keyboard.up("Space")
        page.wait_for_timeout(300)
        self.assertEqual((page.evaluate("() => window.yes"), page.locator(".sheet-act:focus").count()), (None, 1))
        self.says(page, "the scene is a fight", "Bring the foes in")

    def test_a_draft_that_takes_the_focus_leaves_space_to_the_row(self):
        page = self.cellar()
        page.set_viewport_size({"width": 1366, "height": 768})
        self.says(page, "the scene is a fight", "Bring the foes in")
        self.clicked(page, "[data-keep='clock:60']")
        self.came(lambda: self.disk("campaigns", "c").get("time"), 540)
        page.evaluate("""async () => { const { asDraft } = await import('/modes/dm/draft-keys.js'); const n = document.createElement('div'); window.kept = [];
          const does = (what) => () => window.kept.push(what); asDraft(n, { key: 'x', name: 'x', keep: does('keep'), another: does('another'), drop: does('drop') }); document.body.append(n); n.focus(); }""")
        self.assertEqual(page.evaluate("() => document.activeElement.dataset.draft"), "x")
        page.keyboard.press("Space")
        self.says(page, "5 in the fight", "Start the fight")
        self.assertEqual(page.evaluate("() => window.kept"), [])

    def test_no_letter_works_behind_the_list_of_campaigns(self):
        page = self.desk("Main")
        page.click(".life-camp")
        page.wait_for_selector(".life-list button:focus")
        side = "() => document.querySelector('.desk').classList.contains('is-side-shut')"
        folded = page.evaluate(side)
        for key in ("2", "b", "?", "]", "n"):
            page.keyboard.press(key)
        page.wait_for_timeout(300)
        self.assertEqual((page.get_attribute(".scr-body", "aria-label"), page.evaluate(side), page.locator(".life-list").count(), page.locator(".key-list").count()), ("Main", folded, 1, 0))
        page.keyboard.press("Escape")
        self.assertEqual(page.locator(".life-list").count(), 0)
        page.keyboard.press("2")
        page.wait_for_selector(".scr-body[aria-label='Combat']")

    def test_another_campaign_and_another_name(self):
        self.keep("campaigns", {**CAMPAIGN, "id": "d", "name": "Ash on the Water", "active": False})
        page = self.desk("Main")
        page.click(".life-camp")
        page.click(".life-list button:text-is('Rename')")
        page.fill("[aria-label='New name']", "The Bell Below")
        page.keyboard.press("Enter")
        self.came(lambda: self.disk("campaigns", "c")["name"], "The Bell Below")
        self.until(page, "() => document.querySelector('.life-camp').textContent === 'The Bell Below'")
        self.assertEqual(self.disk("campaigns", "c")["day"], 12)
        page.click(".life-camp")
        page.click(".life-list button:text-is('Ash on the Water')")
        self.until(page, "() => document.querySelector('.life-camp').textContent === 'Ash on the Water'")
        self.came(lambda: [self.disk("campaigns", x)["active"] for x in "cd"], [False, True])
        self.says(page, "ask the players in")
        self.assertEqual(page.crashed, [])

    def test_it_is_one_row_on_the_five_places_and_nowhere_else(self):
        page = self.desk("Main")
        for width in (1920, 1366, 1100, 981, 800, 390):
            page.set_viewport_size({"width": width, "height": 768})
            for place in ("main", "combat", "out", "talk", "campaign", "party"):
                page.click(f"#modes [data-place='{place}']")
                box = page.locator("#life").bounding_box()
                self.assertLessEqual(box["height"], 48)
                if width > 720:
                    self.assertEqual(box["height"], 44)
                # A chart is drawn anew for its width one frame after it is shown (ui/charts/frame.js).
                got = page.evaluate("""async () => { for (let i = 0; i < 3; i += 1) await new Promise(requestAnimationFrame);
                  const r = document.querySelector('#life'), b = r.querySelector('.life-go').getBoundingClientRect();
                  return [document.documentElement.scrollWidth - innerWidth, r.scrollWidth - r.clientWidth, b.right <= innerWidth, b.height >= 24, r.querySelectorAll('.act').length]; }""")
                self.assertLessEqual(max(got[:2]), 0, (width, place))
                self.assertEqual(got[2:], [True, True, 1], (width, place))
        self.assertEqual(page.locator("#modes [data-place]").count(), 6)
        page.set_viewport_size({"width": 1366, "height": 768})
        page.evaluate("() => { location.hash = '#dm-deck'; }")
        page.wait_for_selector("main [data-rendered='dm-deck'] button:visible")
        self.assertTrue(page.locator("#life").is_visible())
        page.evaluate("() => { location.hash = '#dm-prep'; }")
        page.wait_for_selector("main [data-rendered='dm-prep']")
        self.assertFalse(page.locator("#life").is_visible())

    def test_all_that_is_open_is_filled_at_once(self):
        page = self.desk("Main")
        page.click("[data-keep='scr:fold:numbers'] > summary")
        page.click("[data-keep='scr:todo:all']")
        self.came(lambda: [x["by"] for x in self.disk("pages", "ch1").get("run", {}).get("lines", [])], ["app"] * 4)
        self.shows(page, "This scene is ready", "main")
        self.assertEqual(page.get_attribute(".scr-body", "aria-label"), "Main")

    def test_a_player_gets_no_row_and_no_word_of_it(self):
        self.keep("campaigns", {**CAMPAIGN, "life": {"finishedAt": "SECRET"}, "filed": [{"book": "SECRET", "id": "x", "as": "lore", "ref": None}]})
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        for path in ("/api/campaigns", "/api/campaigns/c"):
            self.assertNotIn(b"SECRET", self.get(path, token=kim["token"]).raw, path)
            self.assertIn(b"SECRET", self.get(path, token=dm["token"]).raw, path)
        asked = []
        page = self.page(role="player", token=kim["token"])
        page.on("request", lambda r: asked.append(r.url))
        page.goto(f"{self.base}/#now")
        page.wait_for_selector("main [data-rendered='now'] button:visible")
        page.wait_for_timeout(500)
        self.assertEqual(page.locator("#life").count(), 0)
        self.assertEqual([u for u in asked if re.search(r"life(-row)?\.js", u)], [])


class Books(Screens):
    """What the Deck forgot: that a book came in, and which of its sections were filed."""

    def deck(self, campaign, category, sections=()):
        self.keep("campaigns", {**CAMPAIGN, "regions": [], **campaign})
        page = self.page(role="dm")
        page.route("**/api/shelf", lambda r: r.fulfill(json={"categories": {category: [
            {"slug": "salt", "document": "salt", "name": "The Salt Bell.pdf", "category": category, "extractedOk": True, "hash": "h", "pages": 9, "written": {}}]}}))
        page.route("**/api/shelf/sections/**", lambda r: r.fulfill(json={"sections": list(sections)}))
        page.goto(f"{self.base}/#dm-deck")
        page.wait_for_selector("main [data-rendered='dm-deck'] button:visible")
        return page

    def test_the_offer_goes_when_the_adventure_is_in(self):
        page = self.deck({"sourceSlug": "salt", "sourceName": "The Salt Bell.pdf"}, "adventures")
        self.shows(page, "The book is on the shelf", "main")
        page.wait_for_selector("#life:not([data-waits])")
        self.assertEqual(page.get_attribute(GO, "data-says"), "Look through")
        for p in BELL:
            self.keep("pages", p)
        page.reload()
        page.wait_for_selector("main [data-rendered='dm-deck'] .today")
        self.assertNotIn("The book is on the shelf", page.inner_text("main"))
        page.wait_for_selector("#life:not([data-waits])")
        self.assertEqual(page.get_attribute(GO, "data-says"), "Fill them")

    def test_what_was_filed_stands_after_a_reload(self):
        page = self.deck({"sourceSlug": "salt", "sourceName": "The Salt Bell.pdf"}, "settings",
                         [{"title": "The March", "body": "Salt and reeds."}, {"title": "The Guild", "body": "They buy it."}])
        page.click(GO)                                            # the row opens the book itself
        row = page.locator(".file-row", has_text="The March")
        row.locator("button:text-is('lore')").click()
        self.came(lambda: [(f["book"], f["as"], f["ref"][0]) for f in self.disk("campaigns", "c").get("filed", [])], [("The Salt Bell.pdf", "lore", "pages")])
        page.reload()
        page.wait_for_selector("main [data-rendered='dm-deck'] .today")
        page.click("button:text-is('Ingest')")
        self.shows(page, "filed as lore", "main")
        self.assertEqual(page.locator(".file-row button:text-is('lore')").count(), 1, "only the other one can still be filed")
        # As the wrong thing, or deleted since: it can be filed again.
        row.locator("button:text-is('File it again')").click()
        row.locator("button:text-is('faction')").click()
        self.came(lambda: [f["as"] for f in self.disk("campaigns", "c")["filed"]], ["faction"])
        self.shows(page, "filed as faction", "main")

    def test_the_bench_belongs_to_its_campaign(self):
        page = self.deck({"sourceSlug": "salt", "sourceName": "The Salt Bell.pdf"}, "settings", [{"title": "The March", "body": "Salt and reeds."}])
        self.keep("campaigns", {**CAMPAIGN, "id": "d", "name": "Ash on the Water", "active": False})
        page.click(GO)
        page.wait_for_selector(".file-row")
        for name, rows in (("Ash on the Water", 0), (CAMPAIGN["name"], 1)):
            page.click(".life-camp")
            page.click(f".life-list button:text-is('{name}')")
            self.until(page, "(n) => document.querySelector('.life-camp').textContent === n", name)
            self.assertEqual(page.locator(".file-row").count(), rows, name)


class Import(adventure.Mill):
    def test_after_an_import_the_way_leads_to_what_is_open(self):
        page = self.review()
        page.evaluate("() => localStorage.setItem('toonanvil.dmrun', 'true')")
        page.reload()
        page.locator(".shelf").get_by_role("button", name="Open this adventure").click()
        page.locator(".adv-rows").first.wait_for()
        self.bring(page)
        page.click("[data-keep='adv-open']")
        page.wait_for_selector("main [data-rendered='dm-screen'] .scr-body[aria-label='Main']")
        self.assertEqual(page.get_attribute("[data-keep='scr:setup']", "aria-pressed"), "true", "Run hides what is open")
        self.assertIn("still open", page.inner_text("main"))
        page.wait_for_selector("#life:not([data-waits])")
        self.assertEqual(page.inner_text(".life-steps [aria-current='step']"), "Get ready")
        self.assertEqual(page.crashed, [])
        page.evaluate("() => { location.hash = '#dm-deck'; }")
        page.wait_for_selector("main [data-rendered='dm-deck'] .today")
        self.assertNotIn("The book is on the shelf", page.inner_text("main"))
