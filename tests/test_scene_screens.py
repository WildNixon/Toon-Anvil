"""The screens of a talk (3.12): the DM's panel, the phone's card, a person's sheet.

First what can be read in the sources: which fields and presses there are, and
which taps are guarded. Then one evening in a browser, on one real server: a DM
who opens a talk and overrules it, and a phone that sends one throw however
often it is tapped, and is never sent what the DM keeps back.
"""
from __future__ import annotations

import os
import re
import unittest
from pathlib import Path
from unittest import mock

from tests._harness import connectors
import tests.test_words as words
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

APP = Path(__file__).resolve().parent.parent / "app"
PANEL = (APP / "modes/dm/social.js").read_text(encoding="utf-8")
CARD = (APP / "ui/components/sceneside.js").read_text(encoding="utf-8")
SIDE = (APP / "ui/components/liveside.js").read_text(encoding="utf-8")


def calls(src, start):
    """Each call that begins with `start`, up to its own closing bracket."""
    out = []
    for m in re.finditer(re.escape(start), src):
        depth, i = 0, m.start() + start.index("(")
        while i < len(src):
            depth += {"(": 1, ")": -1}.get(src[i], 0)
            i += 1
            if not depth:
                break
        out.append(src[m.start():i])
    return out


class Sources(unittest.TestCase):
    def test_no_field_is_a_number_field(self):
        # The first of those on the Stage and on the sheet is the damage field.
        for name, src in (("social.js", PANEL), ("sceneside.js", CARD)):
            self.assertNotRegex(src, r"type:\s*['\"]number", name)
            self.assertIn("inputmode", src, name)

    def test_every_field_keeps_what_is_typed(self):
        for name, src in (("social.js", PANEL), ("sceneside.js", CARD)):
            fields = calls(src, "el('input'") + calls(src, "el('select'")
            self.assertGreater(len(fields), 4, name)
            for field in fields:
                self.assertIn("'data-keep'", field, name)

    def test_every_press_that_saves_is_guarded(self):
        # The table "Taps" of docs/foundry/research/3.12-design.md, row by row.
        for wants in ("tap = `talk:${id}`",                          # open, end, put back, get ready
                      "tap: `talk:${id}`", "tap: `talk:${move.id}`",  # use, put aside, allow
                      "const tap = `talk:${scene.id}:turn`", "const tap = `talk:${scene.id}:back`"):
            self.assertIn(wants, PANEL)
        for name in ("tableTurn", "stepBack"):
            body = re.search(rf"async function {name}\(.*?\n}}", PANEL, re.S).group(0)
            self.assertLess(body.index("secondTap(tap)"), body.index("await "), name)
        self.assertIn("oneAtATime(tap", PANEL)
        send = CARD[CARD.index("const go = (typed)"):CARD.index("if (lies) {")]
        self.assertIn("const tap = `talkmove:${scene.id}:${hero.id}`", CARD)
        self.assertLess(send.index("secondTap(tap)"), send.index("throwFor("))
        self.assertLess(send.index("throwFor("), send.index("newTap(tap)"))
        # Nothing is saved past the one door, which looks for the mark of a press.
        self.assertNotRegex(PANEL, r"db\.put\(|changeRecord\(")
        for call in calls(PANEL, "changeScene(") + calls(PANEL, "useMove(") + calls(PANEL, "passMove(") + calls(PANEL, "goLive("):
            self.assertIn("act: mark.act", call)

    def test_the_card_stands_under_you_are_next(self):
        self.assertRegex(CARD, r"class: '[^']*\brail-now\b")
        rail = SIDE[SIDE.index("export function railPanels"):]
        order = [rail.index(x) for x in ("fightAsks(redraw)", "betweenTurns(", "talkPanel(redraw)", "worldStrip()")]
        self.assertEqual(order, sorted(order))
        party = (APP / "modes/table/table.js").read_text(encoding="utf-8")
        self.assertLess(party.index("talkPanel(draw)"), party.index("class: 'party-cols'"))
        stage = (APP / "modes/dm/stage.js").read_text(encoding="utf-8")
        paint = stage[stage.index("function paint()"):]
        order = [paint.index(x) for x in ("runnerPanel({", "socialPanel({", "preparedPanel(), pressing")]
        self.assertEqual(order, sorted(order))

    def test_a_phone_asks_for_the_talk_and_not_for_the_rules(self):
        self.assertRegex(SIDE, r"LIVE_KINDS = \[[^\]]*'scenes'")
        self.assertNotRegex(re.search(r"MAP_NEWS = \[[^\]]*\]", SIDE).group(0), "scenes")
        self.assertIn("import('./sceneside.js')", SIDE)
        for src in (CARD, SIDE):
            self.assertNotRegex(src, r"core/social\.js|modes/dm/social\.js")
        shell = (APP / "sw.js").read_text(encoding="utf-8")
        for f in ("core/social.js", "core/scenes.js", "modes/dm/social.js", "ui/components/sceneside.js", "data/social.json", "data/social-dm.json"):
            self.assertIn(f"'./{f}'", shell)

    def test_a_phone_asks_for_the_small_file_only(self):
        self.assertIn("dataFile('social.json')", CARD)
        for src in (CARD, SIDE):
            self.assertNotRegex(src, r"social-dm|talkWords")

    def test_it_says_whose_words_they_are(self):
        self.assertNotIn("a player could look them up", PANEL)
        self.assertIn("are not sent to players", PANEL)

    def test_the_gym_reads_the_words_as_the_dm(self):
        self.assertNotRegex((APP / "sim/appgym.js").read_text(encoding="utf-8"), r"data/social")

    def test_the_end_is_told_by_the_store_alone(self):
        for src in (PANEL, CARD):
            self.assertNotIn("social_end", src)

    def test_the_words_are_the_plain_ones(self):
        for name, src in (("social.js", PANEL), ("sceneside.js", CARD)):
            said = " ".join(a or b for a, b in re.findall(r"'([A-Z][^'\n]*)'|`([A-Z][^`\n]*)`", src))
            for no in ("NPC", "scene", "Scene", "—", "invalid", "Error", "stance", "attitude", "npc", "record"):
                self.assertNotIn(no, re.sub(r"\$\{[^}]*\}", "", said), name)


OLD_TOM = {"id": "npc-old-tom", "name": "Old Tom", "shown": True, "campaignId": "c", "disposition": 0, "notes": [],
           "social": {"archetype": "keeper", "int": 12, "gates": [{"id": "g1", "axis": "fear", "at": 1, "text": "gives up the guild"}],
                      "motivations": [{"id": "x1", "text": "PLANTEDMOVES the children", "approach": "appeal", "found": False}],
                      "pitfalls": [{"id": "x2", "text": "PLANTEDPUTS off by coin", "approach": "bargain", "found": False}]}}
TALK = {"id": "scn-abcdefghij", "campaignId": "c", "title": "The toll at the bridge", "state": "ready", "cast": ["npc-old-tom"], "speaker": "npc-old-tom",
        "after": "PLANTEDAFTER passage", "interest": 2, "patience": 3, "flat": False, "simple": False, "showInterest": False, "helped": False,
        "objections": [{"id": "oa", "text": "I gave my word", "tags": ["honour"], "shown": True, "answered": False},
                       {"id": "ob", "text": "PLANTEDHELD and who pays", "tags": ["money"], "shown": False, "answered": False}],
        "people": {}, "facts": [], "claims": [], "tokens": [], "heard": [], "turns": [], "before": None, "rev": 0, "acts": [], "leans": {}}
# The dice are drawn as 32 bits. The ids are bytes, and stay random.
FALLS = """(x) => { const real = crypto.getRandomValues.bind(crypto);
  crypto.getRandomValues = (a) => (a.BYTES_PER_ELEMENT === 4 ? a.fill(Math.floor(x * (2 ** 32 - 1))) : real(a)); }"""
WIDE = """(at) => { const w = document.documentElement.clientWidth;
  return [...document.querySelectorAll(`${at}, ${at} *`)].filter((n) => { const r = n.getBoundingClientRect();
    return r.width && (r.right > w + 1 || r.left < -1); }).map((n) => `${n.tagName}.${n.className} ${n.textContent.slice(0, 30)}`).slice(0, 5); }"""
SMALL = """(at) => [...document.querySelectorAll(`${at} :is(button, select, summary, input:not([type=checkbox]))`)].filter((n) => n.offsetParent
  && n.getBoundingClientRect().height < 43.5).map((n) => `${n.tagName} ${n.textContent.trim().slice(0, 30)} ${Math.round(n.getBoundingClientRect().height)}`)"""
NAMELESS = """(at) => [...document.querySelectorAll(`${at} button`)].filter((n) => !(n.getAttribute('aria-label') || n.textContent).trim()).length"""


def speak(page, name):
    """On a phone each way to speak has a page of its own: the likeliest three from the talk, the rest behind More."""
    page.wait_for_selector(".frame.talk-card")
    if page.locator(".frame.is-talk-way").count():
        page.click("[data-keep='talk:back']")
        page.wait_for_selector(".frame.is-talk")
    way = f".talk-pick:has(strong:text-is('{name}'))"
    if not page.locator(f".frame {way}").count():
        page.click("[data-keep='talk:more']")
    page.click(f":is(.frame, .action-sheet) {way}")
    page.wait_for_selector(".frame.is-talk-way")


def shoot(page, name, where):
    folder = os.environ.get("TALK_SHOTS")
    if folder:
        page.locator(where).first.scroll_into_view_if_needed()
        page.locator(where).first.screenshot(path=f"{folder}/{name}.png")


class Evening(Screens):
    def setUp(self):
        super().setUp()
        self.keep("npcs", OLD_TOM)
        out = self.post("/api/table/open", {"name": "DM", "campaignId": "c"}).body
        self.dm, self.code = out["token"], out["code"]
        self.post("/api/table/start", {}, token=self.dm)
        self.kim = self.seat("Kim", "kim")

    def desk(self, width=1280):
        dm = self.open("dm-stage", role="dm", token=self.dm)
        dm.set_viewport_size({"width": width, "height": 900})
        dm.wait_for_selector(".talk-panel")
        return dm

    def phone(self, width=360):
        page = self.open("now", token=self.kim)
        page.set_viewport_size({"width": width, "height": 780})
        return page

    def scene(self):
        return self.disk("scenes", TALK["id"])

    def way(self, page, name):
        speak(page, name)

    def opened(self, **more):
        self.keep("scenes", {**TALK, **more})
        dm = self.desk()
        dm.click(".talk-panel > summary")
        self.press(dm, "Open it", ".talk-panel")
        self.press(dm, "Open it", ".talk-ask")
        dm.wait_for_selector(".talk-panel.is-on")
        self.came(lambda: self.scene()["state"], "live")
        return dm

    def total(self, dm, n):
        dm.fill(f"[data-keep='talk:{TALK['id']}:total']", str(n))
        self.press(dm, "Use the total", ".talk-panel")


KEPT = "() => caches.match('./data/social-dm.json').then(async (r) => Boolean(r && (await r.text()).includes('archetypes')))"


class TheAppsOwnWords(Evening):
    def came_in(self, role, token):
        page = self.page(role=role, token=token, last="kim", workers="allow")
        self.asked = []
        page.on("request", lambda r: self.asked.append(r.url))
        page.goto(self.base)
        page.wait_for_function("() => caches.match('./index.html').then(Boolean)", timeout=60_000)
        page.wait_for_function("() => caches.match('./modes/dm/social.js').then(Boolean)", timeout=60_000)
        return page

    def test_a_dms_screen_keeps_them_for_a_day_with_no_network_and_a_phone_never_does(self):
        dm = self.came_in("dm", self.dm)
        self.until(dm, KEPT.replace("() =>", "(_) =>", 1), None)
        dm.context.set_offline(True)
        self.assertEqual(dm.evaluate("() => fetch('./data/social-dm.json').then((r) => r.json()).then((r) => Object.keys(r.archetypes).length)"), 6)
        phone = self.came_in("player", self.kim)
        self.keep("scenes", {**TALK, "state": "live"})
        phone.wait_for_timeout(1500)
        self.assertFalse(phone.evaluate(KEPT))
        self.assertEqual(phone.evaluate("() => fetch('./data/social-dm.json').then((r) => r.status)"), 404)

    def test_a_browser_that_was_the_dms_lets_go_of_them(self):
        page = self.came_in("dm", self.dm)
        self.until(page, KEPT.replace("() =>", "(_) =>", 1), None)
        page.evaluate("(t) => localStorage.setItem('toonanvil.token', t)", self.kim)
        page.reload()
        self.until(page, "(_) => caches.match('./data/social-dm.json').then((r) => !r)", None)

    def test_without_a_seat_it_says_who_can_open_a_talk(self):
        page = self.page(role="dm")
        page.goto(f"{self.base}/#dm-stage")
        page.wait_for_function("() => document.documentElement.dataset.seat")
        said = page.evaluate("""async () => { const s = await import('/core/scenes.js'); await (await import('/core/session.js')).refresh();
          return [await s.talkWords(), s.noWordsWhy()]; }""")
        self.assertEqual(said, [None, "Only the DM of this table can open a talk. Join as the DM."])


class TheDesk(Evening):
    def test_a_talk_from_nothing_to_its_end(self):
        dm = self.desk()
        dm.click(".talk-panel > summary")
        self.press(dm, "New talk")
        form = ".talk-form"
        dm.select_option(f"{form} [data-keep$=':who']", "npc-old-tom")
        dm.fill(f"{form} [data-keep$=':title']", "The toll at the bridge")
        self.press(dm, "Get it ready")
        dm.wait_for_selector("[data-talk-ready]")
        got = [p for p in (self.sandbox.data / "scenes").glob("*.json")]
        self.assertEqual(len(got), 1)
        rid = got[0].stem
        self.press(dm, "Open it", ".talk-panel")
        self.press(dm, "Open it", ".talk-ask")
        dm.wait_for_selector(".talk-panel.is-on")
        self.shows(dm, "Interest 2 of 5", ".talk-clocks")
        # The clocks: two taps are two steps, and one change.
        dm.evaluate("""() => { const up = () => document.querySelector('.talk-panel [data-keep="talk:interest:up"]').click();
          up(); setTimeout(up, 150); }""")
        self.shows(dm, "Interest 4 of 5", ".talk-clocks")
        self.came(lambda: [t.get("hand") for t in self.disk("scenes", rid)["turns"]], [{"interest": 2}])
        dm.wait_for_function("() => !document.querySelector('.talk-panel [data-keep^=\"talk:back:\"]').disabled")
        dm.wait_for_timeout(500)
        self.press(dm, "Take the last one back")
        self.shows(dm, "Interest 2 of 5", ".talk-clocks")
        # No feeling is a number, whatever they feel.
        for _ in range(3):
            self.press(dm, "More afraid", ".talk-panel")
        self.came(lambda: self.disk("scenes", rid)["people"]["npc-old-tom"]["fear"], 3)
        self.shows(dm, "Fear is high enough: gives up the guild.", ".talk-gate")
        text = dm.inner_text(".talk-panel")
        self.assertRegex(text, "(?i)afraid")
        self.assertNotRegex(text, r"(?i)\b(fear|trust|respect|affection|suspicion|suspicious|afraid)\b\W{0,3}[+-]?\d")
        self.press(dm, "Seen", ".talk-gate")
        self.assertEqual(dm.locator(".talk-gate").count(), 0)
        self.press(dm, "End the talk")
        self.shows(dm, "A rumour goes round", ".talk-end")
        self.shows(dm, "waits 24 hours, or as long as you say", ".talk-end")
        self.press(dm, "End it", ".talk-end")
        self.came(lambda: self.disk("scenes", rid)["state"], "done")
        self.came(lambda: len(self.story("social_end")), 1)
        self.came(lambda: self.disk("scenes", rid).get("due"), None)
        self.assertEqual(dm.crashed, [])

    def test_a_turn_by_a_total_and_two_taps_are_one(self):
        dm = self.opened()
        dm.fill(f"[data-keep='talk:{TALK['id']}:total']", "15")
        dm.evaluate("""() => { const b = [...document.querySelectorAll('.talk-go button')].find((x) => x.textContent === 'Use the total'); b.click(); b.click(); }""")
        self.came(lambda: [t.get("total") for t in self.scene()["turns"]], [15])
        dm.wait_for_selector("[data-talk-cue]")
        self.assertEqual(dm.input_value(f"[data-keep='talk:{TALK['id']}:total']"), "")
        dm.wait_for_timeout(500)
        # The shorthand does the same, and "back" takes it back.
        short = f"[data-keep='talk:{TALK['id']}:short']"
        dm.fill(short, "threaten pressing 3")
        dm.press(short, "Enter")
        self.came(lambda: [t.get("stance") for t in self.scene()["turns"]], ["sincere", "pressing"])
        dm.wait_for_timeout(500)
        dm.fill(short, "back")
        dm.press(short, "Enter")
        self.came(lambda: len(self.scene()["turns"]), 1)
        self.came(lambda: [bool(e["payload"].get("back")) for e in self.story("social_turn")], [False, False, True])
        dm.fill(short, "sing to them")
        dm.press(short, "Enter")
        self.told(dm, "That was not understood")

    def test_a_second_tap_after_the_first_was_saved_is_not_a_second_turn(self):
        dm = self.opened()
        dm.evaluate("""() => { const go = () => [...document.querySelectorAll('.talk-go button')].find((x) => x.textContent === 'No roll: it works').click();
          go(); setTimeout(go, 300); }""")
        dm.wait_for_timeout(1500)
        self.assertEqual(len(self.scene()["turns"]), 1)

    def test_an_answer_that_was_lost_plays_nothing_twice(self):
        dm = self.opened()

        def swallow(route):
            if route.request.method == "PUT":
                route.fetch()
                route.abort()
            else:
                route.fallback()
        dm.route("**/api/scenes/**", swallow)
        self.total(dm, 18)
        self.came(lambda: len(self.scene()["turns"]), 1)
        dm.wait_for_timeout(700)
        dm.unroute("**/api/scenes/**")
        again = dm.locator(".talk-panel .is-trouble button", has_text="Try again")
        if again.count():
            again.first.click()
        self.shows(dm, "Interest 3 of 5", ".talk-clocks")
        self.assertEqual(len(self.scene()["turns"]), 1)

    def test_the_card_before_it_opens_says_what_the_dm_should_know(self):
        self.keep("npcs", {**OLD_TOM, "shown": False, "disposition": -4, "social": {**OLD_TOM["social"], "suspicion": 2}})
        self.keep("scenes", TALK)
        dm = self.desk()
        dm.click(".talk-panel > summary")
        self.press(dm, "Open it", ".talk-panel")
        for want in ("Players can't see Old Tom yet", "They are Hostile.", "They still suspect the party, a little."):
            self.shows(dm, want, ".talk-ask")
        self.assertNotIn("2", re.sub(r"\d+ times in 100.*", "", dm.inner_text(".talk-ask")))

    def test_it_is_below_the_damage_field_and_fits_a_phone(self):
        dm = self.opened()
        for sel in (".talk-panel details",):
            dm.evaluate("(s) => document.querySelectorAll(s).forEach((d) => { d.open = true; })", sel)
        for width in (390, 360):
            dm.set_viewport_size({"width": width, "height": 800})
            dm.wait_for_timeout(150)
            shoot(dm, f"desk-{width}", ".talk-panel")
            self.assertEqual(dm.evaluate(WIDE, ".talk-panel"), [], width)
            self.assertEqual(dm.evaluate(SMALL, ".talk-panel"), [], width)
        self.assertEqual(dm.evaluate(NAMELESS, ".talk-panel"), 0)
        self.assertEqual(dm.locator(".talk-panel input[type=number]").count(), 0)
        self.press(dm, "End the talk")
        dm.wait_for_selector(".talk-end")
        shoot(dm, "end-360", ".talk-panel")
        self.assertEqual(dm.evaluate(WIDE, ".talk-panel"), [])
        self.assertEqual(dm.evaluate(SMALL, ".talk-panel"), [])

    def test_enter_saves_words_that_a_redraw_put_back(self):
        """The browser tells of no change to words that code wrote, so Enter did nothing until the field was left."""
        book = self.open("dm-book", role="dm", token=self.dm)
        book.evaluate("() => { location.hash = '#dm-book/people/npc-old-tom'; }")
        book.locator("text=Old Tom").first.click()
        book.locator(".talk-sheet > details > summary").first.click()
        field = ".talk-sheet [data-keep$=':gate:new:1']"
        book.fill(field, "He names his brother")
        book.evaluate("() => import('./core/store.js').then((m) => m.repaint('data-talk-person'))")
        self.assertEqual(book.input_value(field), "He names his brother")
        book.press(field, "Enter")
        self.came(lambda: [g["text"] for g in self.disk("npcs", "npc-old-tom")["social"]["gates"]], ["gives up the guild", "He names his brother"])
        # Once, and not again when the field is left.
        book.keyboard.press("Tab")
        book.wait_for_timeout(400)
        self.assertEqual(len(self.disk("npcs", "npc-old-tom")["social"]["gates"]), 2)

    def test_a_persons_sheet_saves_one_field_and_leaves_the_rest(self):
        book = self.open("dm-book", role="dm", token=self.dm)
        book.evaluate("() => { location.hash = '#dm-book/people/npc-old-tom'; }")
        book.locator("text=Old Tom").first.click()
        fold = book.locator(".talk-sheet > details")
        fold.locator("summary").first.click()
        self.shows(book, "Only you can see this", ".talk-sheet")
        # A talk ends on another screen meanwhile.
        rec = self.disk("npcs", "npc-old-tom")
        rec["social"]["fear"] = 4
        self.assertEqual(self.request("PUT", "/api/npcs/npc-old-tom", rec, token=self.dm).status, 200)
        book.select_option(".talk-sheet [data-keep$=':archetype']", index=1)
        self.came(lambda: self.disk("npcs", "npc-old-tom")["social"]["archetype"] != "keeper", True)
        self.assertEqual(self.disk("npcs", "npc-old-tom")["social"]["int"], 12)
        self.assertEqual(len(self.disk("npcs", "npc-old-tom")["social"]["motivations"]), 1)
        for width in (390, 360):
            book.set_viewport_size({"width": width, "height": 800})
            book.wait_for_timeout(150)
            shoot(book, f"person-{width}", ".talk-sheet")
            self.assertEqual(book.evaluate(WIDE, ".talk-sheet"), [], width)
            self.assertEqual(book.evaluate(SMALL, ".talk-sheet"), [], width)


class ThePhone(Evening):
    def sent(self, page):
        """Every answer this page gets from the server."""
        got = []
        page.on("response", lambda r: got.append(r) if "/api/" in r.url and "stream" not in r.url else None)
        return got

    def moves(self):
        return [e["payload"] for e in self.story("social_move")]

    def test_one_throw_from_the_phone_to_the_dm_and_back(self):
        dm = self.opened()
        page = self.phone()
        self.shows(page, "A talk: The toll at the bridge", ".talk-card")
        self.shows(page, "Plenty of patience", ".talk-card")
        page.evaluate(FALLS, 0.6)
        self.way(page, "Appeal")
        page.check(".talk-card [data-keep^='talk:help:']")
        page.evaluate("() => { const b = document.querySelector('.talk-send'); b.click(); b.click(); }")
        self.shows(page, "Sent. The DM has it.", ".talk-card")
        self.came(lambda: len(self.moves()), 1)
        # It comes up at the DM's without a press, and well before the poll of 15 seconds.
        dm.wait_for_selector("[data-talk-move]", timeout=6000)
        self.shows(dm, "Kim Ironhand", "[data-talk-move]")
        # Another way is another move with the same dice, after a reload too.
        page.evaluate(FALLS, 0.1)
        self.way(page, "Bargain")
        self.press(page, "Send this instead")
        self.came(lambda: len(self.moves()), 2)
        page.reload()
        page.wait_for_selector(".talk-card")
        self.way(page, "Appeal")
        self.press(page, "Send this instead")
        self.came(lambda: len(self.moves()), 3)
        self.assertEqual([m["help"] for m in self.moves()[:2]], [True, True], "who helps is still there with another way")
        first, second, third = self.moves()
        self.assertEqual(first["dice"], second["dice"])
        self.assertEqual(first["dice"], third["dice"])
        self.assertEqual(len({first["throw"], second["throw"], third["throw"]}), 1)
        self.until(dm, "() => document.querySelectorAll('[data-talk-move]').length === 1 && /appeal/i.test(document.querySelector('[data-talk-move]').innerText)")
        shoot(dm, "move-wide", ".talk-panel")
        dm.evaluate("""() => { const b = document.querySelector('[data-keep^="talk:use:"]'); b.click(); b.click(); }""")
        self.came(lambda: len(self.scene()["turns"]), 1)
        self.shows(page, "The DM used it.", ".talk-card")
        self.shows(page, "Patience wearing thin", ".talk-card")
        # The next press throws anew.
        page.evaluate(FALLS, 0.1)
        self.way(page, "Appeal")
        self.press(page, "Roll and send", ".talk-card")
        self.came(lambda: len(self.moves()), 4)
        self.assertNotEqual(self.moves()[3]["throw"], first["throw"])

    def test_the_phone_is_told_nothing_the_dm_keeps_back(self):
        self.opened()
        page = self.phone()
        got = self.sent(page)
        page.reload()
        page.wait_for_selector(".talk-card")
        self.way(page, "Appeal")
        self.press(page, "Roll and send", ".talk-card")
        self.shows(page, "Sent. The DM has it.", ".talk-card")
        self.assertGreater(len(got), 5)
        for r in got:
            try:
                body = r.text()
            except Exception:                                    # noqa: BLE001
                continue
            self.assertNotIn("PLANTED", body, r.url)
        seen = page.inner_text(".talk-card")
        self.assertNotRegex(seen, r"\bDC\b|PLANTED|(?i:suspic|afraid|trust)")
        self.assertIn("I gave my word", seen)

    def test_a_fight_comes_first_and_nothing_goes_sideways(self):
        dm = self.opened()
        self.keep("encounters", {"id": "current", "started": True, "round": 1, "turn": 1, "edit": 1, "by": "x", "fightId": "f1", "combatants": [
            {"id": "c1", "kind": "pc", "characterId": "kim", "name": "Kim Ironhand", "side": "ally", "ac": 12, "hp": 28, "hpMax": 28, "temp": 0, "init": 20, "conditions": []},
            {"id": "c2", "kind": "monster", "name": "Cultist", "side": "enemy", "ac": 12, "hp": 60, "hpMax": 60, "temp": 0, "init": 9, "conditions": []}]})
        page = self.phone()
        page.wait_for_selector(".talk-card")
        page.wait_for_selector(".on-deck")
        self.assertFalse(page.evaluate("() => document.querySelector('.talk-card').open"))
        above = page.evaluate("() => document.querySelector('.on-deck').getBoundingClientRect().top < document.querySelector('.talk-card').getBoundingClientRect().top")
        self.assertTrue(above)
        self.assertTrue(page.evaluate("() => document.querySelector('.talk-card').getBoundingClientRect().top < document.querySelector('.act-bar').getBoundingClientRect().top"))
        page.click(".talk-card > summary")
        self.assertEqual(page.evaluate(WIDE, ".talk-card") + page.evaluate(SMALL, ".talk-card"), [], "the talk itself")
        self.way(page, "Deceive")
        page.evaluate("() => document.querySelectorAll('.talk-card details').forEach((d) => { d.open = true; })")
        for width in (390, 360):
            page.set_viewport_size({"width": width, "height": 800})
            page.wait_for_timeout(200)
            shoot(page, f"phone-{width}", ".talk-card")
            self.assertEqual(page.evaluate(WIDE, ".talk-card"), [], width)
            self.assertEqual(page.evaluate(SMALL, ".talk-card"), [], width)
        self.assertEqual(page.evaluate(NAMELESS, ".talk-card"), 0)
        self.assertEqual(dm.crashed + page.crashed, [])

    def test_what_was_not_sent_stays_and_is_sent_once(self):
        self.opened()
        page = self.phone()
        page.wait_for_selector(".talk-card")
        self.way(page, "Appeal")
        page.fill(".talk-card [data-keep^='talk:say:']", "Let us through")

        self.cut(page)
        self.press(page, "Roll and send", ".talk-card")
        self.shows(page, "Not sent:", ".talk-card")
        dice = page.inner_text(".talk-dice")
        self.assertEqual(page.input_value(".talk-card [data-keep^='talk:say:']"), "Let us through")
        self.mend(page)
        self.press(page, "Try again", ".talk-card")
        self.shows(page, "Sent. The DM has it.", ".talk-card")
        self.assertEqual([m["say"] for m in self.moves()], ["Let us through"])
        self.assertEqual(page.inner_text(".talk-dice"), dice)

    def test_the_card_goes_when_the_talk_is_over(self):
        self.opened()
        page = self.phone()
        page.wait_for_selector(".talk-card")
        back = {**self.scene(), "state": "ready"}
        self.assertEqual(self.request("PUT", f"/api/scenes/{TALK['id']}", back, token=self.dm).status, 200)
        self.told(page, "The talk is over.")
        self.until(page, "() => !document.querySelector('.talk-card')")


class TheDmDecides(Evening):
    """Every step can be overruled, and nothing is said that players should not read."""

    def line(self, rid, hero_id="kim", **more):
        body = {"sceneId": TALK["id"], "approach": "appeal", "stance": "sincere", "find": None, "help": False, "skill": "persuasion", "bonus": 2,
                "dice": [10, 4], "total": None, "token": None, "claim": None, "say": None, "lean": None, "added": None, "from": None, "throw": "t" + rid, **more}
        out = self.post("/api/events", [{"id": rid, "ts": "2026-01-01T10:00:00.000Z", "type": "social_move", "characterId": hero_id, "campaignId": "c", "payload": body}],
                        token=self.kim)
        self.assertEqual(out.status, 200, out.body)

    def test_the_total_can_be_changed_first_and_the_dc_is_explained(self):
        self.keep("npcs", {**OLD_TOM, "social": {**OLD_TOM["social"], "int": 16, "suspicion": 3}})
        dm = self.opened()
        self.line("ev-one", lean={"up": ["Enhance Ability"], "down": ["Frightened"]}, added=3, **{"from": "Guidance"})
        card = "[data-talk-move='ev-one']"
        dm.wait_for_selector(card)
        said = dm.inner_text(card)
        for want in ("16 for how clever they are", "2 more for what they said", "and more, because they suspect you", "+3 from Guidance",
                     "Advantage: Enhance Ability.", "Disadvantage: Frightened.", "So one die.", "That is 15"):
            self.assertIn(want, said)
        self.assertNotIn("3 more", said)
        dm.click(f"{card} summary:has-text('Change it first')")
        dm.click(f"{card} .talk-tick:has-text('Not Frightened for this')")
        self.shows(dm, "So the better of two dice.", card)
        self.came(lambda: self.scene()["leans"]["kim"]["off"], ["Frightened"])
        dm.fill(f"{card} [data-keep='talk:ev-one:total']", "30")
        # Before anything is pressed it says what that comes to, and another manner does not lose it.
        self.shows(dm, "That is 30: a great success.", card)
        dm.select_option(f"{card} [data-keep='talk:ev-one:stance']", "pressing")
        self.shows(dm, "That is 30: a great success.", card)
        dm.fill(f"{card} [data-keep='talk:ev-one:total']", "31")
        self.press(dm, "Use it", card)
        self.came(lambda: [(t["total"], t["stance"]) for t in self.scene()["turns"]], [(31, "pressing")])
        self.assertEqual(self.scene()["heard"][0]["what"], "done")

    def test_put_aside_changes_nothing_but_that(self):
        dm = self.opened()
        self.line("ev-one", approach="probe", find="pitfall", skill="insight")
        dm.wait_for_selector("[data-talk-move='ev-one']")
        self.press(dm, "Put aside", "[data-talk-move]")
        self.came(lambda: [h["what"] for h in self.scene()["heard"]], ["passed"])
        self.assertEqual((self.scene()["turns"], self.scene()["patience"]), ([], 3))
        dm.wait_for_selector("[data-talk-move]", state="detached")

    def test_something_prepared_is_allowed_and_played_for_one_that_was_said(self):
        dm = self.opened()
        self.line("ev-prep", approach="prepare", stance=None, dice=None, bonus=None, skill=None, throw=None, token={"id": None, "kind": "prep", "text": "An oath before a judge"})
        dm.wait_for_selector("[data-talk-move='ev-prep']")
        self.press(dm, "Allow it", "[data-talk-move]")
        self.came(lambda: [t["text"] for t in self.scene()["tokens"]], ["An oath before a judge"])
        page = self.phone()
        page.wait_for_selector(".talk-card")
        self.way(page, "Appeal")
        page.click(".talk-card summary:has-text('Play something')")
        page.click(".talk-card .talk-pick:has-text('An oath before a judge')")
        self.press(page, "Roll and send", ".talk-card")
        self.shows(dm, "No roll needed.", "[data-talk-move]")
        self.shows(dm, "It answers \"I gave my word\".", "[data-talk-move]")
        # And the DM may say that it does not.
        dm.select_option("[data-talk-move] [data-keep$=':fits']", "")
        self.shows(dm, "That is", "[data-talk-move]")
        dm.select_option("[data-talk-move] [data-keep$=':fits']", "oa")
        self.shows(dm, "No roll needed.", "[data-talk-move]")
        self.press(dm, "Use it", "[data-talk-move]")
        self.came(lambda: [t["result"] for t in self.scene()["turns"]], ["token"])
        self.shows(page, "Answered", ".talk-said")

    def test_a_secret_learned_during_the_talk_can_be_played_for_them(self):
        dm = self.opened()
        dm.click(".talk-panel summary:text-is('Play something')")
        self.shows(dm, "has nothing to play yet.", ".talk-panel")
        res = self.post("/api/events", [{"id": "ev-late", "ts": "2026-12-25T10:00:00.000Z", "type": "secret_learned", "characterId": "kim",
                                         "payload": {"what": "The toll was never lawful"}}], token=self.dm)
        self.assertEqual(res.status, 200, res.raw)
        self.press(dm, "No roll: it works")
        self.shows(dm, "The toll was never lawful", ".talk-panel")

    def test_the_rumour_goes_round_as_the_dm_wrote_it(self):
        dm = self.opened()
        self.press(dm, "End the talk")
        dm.fill(".talk-end [data-keep$=':rumour']", "Somebody paid at the bridge.")
        self.press(dm, "End it", ".talk-end")
        self.came(lambda: [e["payload"]["what"] for e in self.story("rumour_heard")], ["Somebody paid at the bridge."])

    def test_no_roll_it_works_goes_by_the_dc_of_that_moment(self):
        dm = self.opened()
        # Suspicion by hand is still being gathered when the button is pressed: it makes the DC 2 higher.
        dm.fill(f"[data-keep='talk:{TALK['id']}:short']", "suspicion 2")
        dm.evaluate("""() => {
          const f = document.querySelector('.talk-panel [data-keep$=":short"]');
          f.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
          [...document.querySelectorAll('.talk-go button')].find((x) => x.textContent === 'No roll: it works').click(); }""")
        self.came(lambda: [t.get("result") for t in self.scene()["turns"]], [None, "won"])

    def test_a_faction_players_would_learn_of_is_not_ticked(self):
        self.keep("campaigns", {**words.CAMPAIGN, "factions": [{"id": "f1", "name": "The Harbour Watch", "standing": 2, "public": True}]})
        tie = {"id": "tie-aaaaaaaaaa", "to": {"kind": "factions", "id": "f1"}, "words": "member of", "way": "out", "feeling": 0, "shown": False}
        self.keep("npcs", {**OLD_TOM, "ties": [tie]})
        dm = self.opened()
        self.press(dm, "End the talk")
        dm.click(".talk-end .talk-pick:has-text('Yes, and more')")
        self.shows(dm, "The Harbour Watch: +1, to Friendly (+3)", ".talk-end")
        self.shows(dm, "Players see this change.", ".talk-end")
        self.assertFalse(dm.is_checked(".talk-end [data-keep$=':factionOn']"))
        self.assertTrue(dm.is_checked(".talk-end [data-keep$=':on:npc-old-tom']"))
        self.press(dm, "End it", ".talk-end")
        self.came(lambda: self.disk("npcs", "npc-old-tom")["disposition"], 1)
        self.came(lambda: self.scene().get("due"), None)
        self.assertEqual(self.disk("campaigns", "c")["factions"][0]["standing"], 2)

    def test_a_veiled_name_is_asked_about_before_a_phone_reads_it(self):
        self.keep("drawer", {"id": "thing-1", "campaignId": "c", "state": "veiled", "to": "kim", "veil": "v1", "thing": {"id": "x", "name": "Moonblade", "kind": "magic"},
                             "cover": {"name": "A dull sword", "text": ""}})
        dm = self.opened()
        dm.click(".talk-panel summary:has-text('Play something')")
        dm.fill(f"[data-keep='talk:{TALK['id']}:give']", "The moonblade of the old queen")
        self.press(dm, "Hand it over")
        self.shows(dm, "They call it A dull sword.", ".talk-veil")
        self.press(dm, "Use that", ".talk-veil")
        self.came(lambda: [t["text"] for t in self.scene()["tokens"]], ["A dull sword of the old queen"])

    def test_what_was_not_written_down_and_what_cannot_be_read_are_said(self):
        self.keep("scenes", {**TALK, "state": "done", "end": {"how": "stopped", "deal": 1, "id": "no"},
                             "people": {"npc-old-tom": {"name": "Old Tom", "archetype": "keeper"}}, "due": {"people": [], "faction": None, "rumour": None, "end": True, "secrets": []}})
        (self.sandbox.data / "scenes" / "scn-broken.json").write_text("{", encoding="utf-8")
        dm = self.desk()
        self.shows(dm, "The talk is over, but not all of it was written down.", ".talk-panel")
        self.shows(dm, "This talk cannot be read", ".talk-panel")
        self.press(dm, "Try again", "[data-talk-due]")
        self.came(lambda: len(self.story("social_end")), 1)
        dm.wait_for_selector("[data-talk-due]", state="detached")

    def test_a_talk_from_last_time_asks_what_to_do(self):
        dm = self.opened()
        self.keep("scenes", {**self.scene(), "sessionId": "some-older-one"})
        dm.reload()
        self.shows(dm, "This talk is still open since last time.", ".talk-panel")
        self.press(dm, "Put it back", ".talk-panel")
        self.came(lambda: self.scene()["state"], "ready")


BESS = {**OLD_TOM, "id": "npc-bess", "name": "Bess", "social": {"archetype": "keeper", "int": 10}}


class WhatTheStoreSaidLast(Evening):
    """Late answers, two windows and quick thumbs: the panel shows, and changes, what is so."""

    line = TheDmDecides.line
    BACK = "Take the last one back"

    def feelings(self):
        return [self.scene()["people"][i]["affection"] for i in ("npc-old-tom", "npc-bess")]

    def played(self, dm, *totals):
        """Each total as a turn, one after the other, and the panel ready for the next press."""
        for n in totals:
            before = len(self.scene()["turns"])
            self.total(dm, n)
            self.came(lambda b=before: len(self.scene()["turns"]), before + 1)
            self.ready_for_more(dm)

    def ready_for_more(self, dm):
        # The app's own guard against a second tap is a stopwatch of 450 ms.
        dm.wait_for_function("() => ![...document.querySelectorAll('.talk-panel button')].some((b) => b.textContent === 'Saving')")
        dm.wait_for_timeout(500)

    def test_an_older_list_does_not_undo_the_last_turn(self):
        dm = self.opened()
        held = []
        dm.route("**/api/scenes", lambda r: held.append((r, r.fetch())) if r.request.method == "GET" and not held else r.fallback())
        self.line("ev-one")
        self.came(lambda: len(held), 1)
        self.played(dm, 15)
        now = self.scene()
        clocks = f"Interest {now['interest']} of 5"
        self.shows(dm, clocks, ".talk-clocks")
        self.assertNotEqual((now["interest"], now["patience"]), (2, 3))
        with dm.expect_response(lambda r: r.url.endswith("/api/scenes") and r.request.method == "GET"):
            held[0][0].fulfill(response=held[0][1])
        # The line of the phone came with that same read: when it is there, the answer has been taken.
        dm.wait_for_selector("[data-talk-move='ev-one']")
        dm.wait_for_timeout(300)
        self.assertIn(clocks, dm.inner_text(".talk-clocks"))
        self.assertIn(f"Patience {now['patience']} of 5", dm.inner_text(".talk-clocks"))
        self.assertIn("Turn by turn (1)", dm.inner_text(".talk-panel"))

    def test_try_again_takes_no_other_turn_back(self):
        dm = self.opened()
        self.played(dm, 15)
        self.cut(dm)
        self.press(dm, self.BACK)
        self.shows(dm, "Not saved. Try again.", ".talk-panel")
        self.mend(dm)
        self.played(dm, 25)
        self.press(dm, "Try again", ".talk-panel")
        self.told(dm, "Another turn came since. Nothing was taken back.")
        self.assertEqual([t["total"] for t in self.scene()["turns"]], [15, 25])
        dm.wait_for_selector(".talk-panel .is-trouble", state="detached")
        # And pressed for the one that is last, it goes.
        self.ready_for_more(dm)
        self.press(dm, self.BACK)
        self.came(lambda: [t["total"] for t in self.scene()["turns"]], [15])

    def test_what_was_not_saved_can_be_left(self):
        dm = self.opened()
        self.played(dm, 15)
        self.cut(dm)
        self.press(dm, self.BACK)
        self.shows(dm, "Not saved. Try again.", ".talk-panel")
        self.press(dm, "Leave it", ".talk-panel")
        dm.wait_for_selector(".talk-panel .is-trouble", state="detached")
        self.mend(dm)
        self.ready_for_more(dm)
        self.press(dm, self.BACK)
        self.came(lambda: self.scene()["turns"], [])

    def test_a_window_that_has_not_heard_takes_back_only_what_it_shows(self):
        dm = self.opened()
        self.played(dm, 15)
        dm.route("**/api/scenes", lambda r: r.abort())
        other = self.desk()
        other.wait_for_selector(".talk-panel.is-on")
        self.shows(other, "Turn by turn (1)", ".talk-panel")
        self.played(other, 25)
        self.assertIn("Turn by turn (1)", dm.inner_text(".talk-panel"))
        self.press(dm, self.BACK)
        self.told(dm, "Another turn came since. Nothing was taken back.")
        self.assertEqual([t["total"] for t in self.scene()["turns"]], [15, 25])
        # What came with the answer is drawn, and now it is the one that is pressed.
        self.shows(dm, "Turn by turn (2)", ".talk-panel")

    def test_what_is_spent_can_be_left_out_of_a_move(self):
        dm = self.opened(helped=True, tokens=[{"id": "tok-1", "heroId": "kim", "kind": "evidence", "text": "The ledger", "tags": ["truth"]}],
                         turns=[{"n": 1, "heroId": "kim", "approach": "appeal", "stance": "sincere", "result": "lost", "dc": 17, "total": 13, "moveId": None,
                                 "token": {"id": "tok-1", "kind": "evidence", "text": "The ledger"}, "replies": {}}])
        self.line("ev-one", help=True, token={"id": "tok-1", "kind": "evidence", "text": "The ledger"})
        card = "[data-talk-move='ev-one']"
        dm.wait_for_selector(card)
        self.shows(dm, "That was played already.", card)
        dm.click(f"{card} summary:has-text('Change it first')")
        dm.click(f"{card} .talk-tick:has-text('Without what is played')")
        self.shows(dm, "Somebody has helped already.", card)
        dm.click(f"{card} .talk-tick:has-text('Without the help')")
        # Two dice were thrown, 10 and 4. With the help gone the first one counts.
        self.shows(dm, "10 on the die", card)
        self.shows(dm, "That is 12", card)
        dm.set_viewport_size({"width": 360, "height": 800})
        dm.wait_for_timeout(150)
        self.assertEqual(dm.evaluate(WIDE, card) + dm.evaluate(SMALL, card), [])
        self.press(dm, "Use it", card)
        self.came(lambda: [(t["total"], (t["token"] or {}).get("id")) for t in self.scene()["turns"]], [(13, "tok-1"), (12, None)])
        self.assertEqual([h["what"] for h in self.scene()["heard"]], ["done"])

    def test_the_help_of_a_move_can_be_taken_off_while_it_is_there_to_have(self):
        dm = self.opened()
        self.line("ev-one", help=True)
        card = "[data-talk-move='ev-one']"
        self.shows(dm, "10 and 4 on the dice", card)
        dm.click(f"{card} summary:has-text('Change it first')")
        dm.click(f"{card} .talk-tick:has-text('Without the help')")
        self.shows(dm, "10 on the die", card)
        self.press(dm, "Use it", card)
        self.came(lambda: len(self.scene()["turns"]), 1)
        self.assertFalse(self.scene()["helped"])

    def two(self):
        self.keep("npcs", BESS)
        return self.opened(cast=["npc-old-tom", "npc-bess"])

    QUICK = """(ms) => { const at = (t) => [...document.querySelectorAll('.talk-panel button')].find((b) => b.firstChild?.textContent === t);
      at('Warmer').click(); setTimeout(() => at('Talk to Bess').click(), ms); }"""

    def test_a_feeling_goes_to_the_one_who_was_spoken_to(self):
        dm = self.two()
        dm.evaluate(self.QUICK, 100)
        self.came(lambda: self.scene()["speaker"], "npc-bess")
        dm.wait_for_timeout(700)
        self.assertEqual(self.feelings(), [1, 0])
        self.assertEqual([list(t["hand"]) for t in self.scene()["turns"]], [["feel"], ["speaker"]])
        # And the next one is for Bess.
        self.press(dm, "Warmer", ".talk-panel")
        self.came(self.feelings, [1, 1])

    def test_one_tapped_while_another_is_being_saved_goes_there_too(self):
        dm = self.two()
        held = []
        dm.route("**/api/scenes/**", lambda r: held.append(r) if r.request.method == "PUT" and not held else r.fallback())
        self.press(dm, "Warmer", ".talk-panel")
        self.came(lambda: len(held), 1)
        dm.evaluate(self.QUICK, 100)
        dm.wait_for_timeout(1300)
        self.assertEqual(self.scene()["speaker"], "npc-old-tom", "it waits for the taps before it")
        held[0].continue_()
        self.came(lambda: self.scene()["speaker"], "npc-bess")
        dm.wait_for_timeout(500)
        self.assertEqual(self.feelings(), [2, 0])

    def test_a_feeling_tried_again_does_not_change_hands(self):
        dm = self.two()
        self.cut(dm)
        self.press(dm, "Warmer", ".talk-panel")
        self.shows(dm, "Not saved. Try again.", ".talk-panel")
        self.mend(dm)
        self.press(dm, "Talk to Bess", ".talk-panel")
        self.came(lambda: self.scene()["speaker"], "npc-bess")
        self.shows(dm, "Not saved. Try again.", ".talk-panel")
        self.ready_for_more(dm)
        self.press(dm, "Try again", ".talk-panel")
        self.told(dm, "You are talking to somebody else by now. Nothing was changed.")
        self.assertEqual(self.feelings(), [0, 0])

    def test_put_back_and_changed_it_keeps_what_was_said_and_answered(self):
        dm = self.opened()
        said = [{**TALK["objections"][0], "answered": True}, {**TALK["objections"][1], "shown": True}]
        self.keep("scenes", {**self.scene(), "sessionId": "some-older-one", "interest": 3, "objections": said})
        dm.reload()
        self.shows(dm, "This talk is still open since last time.", ".talk-panel")
        self.press(dm, "Put it back", ".talk-panel")
        self.came(lambda: self.scene()["state"], "ready")
        self.ready_for_more(dm)
        if not dm.locator("[data-talk-ready]").is_visible():
            dm.click(".talk-panel > summary")
        self.press(dm, "Change", "[data-talk-ready]")
        dm.fill(".talk-form [data-keep$=':title']", "The toll, once more")
        self.press(dm, "Keep it", ".talk-form")
        self.came(lambda: self.scene()["title"], "The toll, once more")
        self.assertEqual([(o["id"], o["shown"], o["answered"]) for o in self.scene()["objections"]], [("oa", True, True), ("ob", True, False)])
        # Other words in the field of an answered one are another objection: it stands.
        self.keep("scenes", {**TALK, "objections": [{**said[0], "shown": True}]})
        dm.reload()
        dm.wait_for_selector(".talk-panel")
        if not dm.locator("[data-talk-ready]").is_visible():
            dm.click(".talk-panel > summary")
        self.press(dm, "Change", "[data-talk-ready]")
        dm.click(".talk-form summary:text-is('More')")
        dm.fill(".talk-form [data-keep$=':o:oa']", "The bridge is mine alone")
        self.press(dm, "Keep it", ".talk-form")
        self.came(lambda: [(o["text"], o["shown"], o["answered"]) for o in self.scene()["objections"]], [("The bridge is mine alone", True, False)])
        # With the one that was said taken out, the next is what they say at once.
        self.keep("scenes", TALK)
        dm.reload()
        dm.wait_for_selector(".talk-panel")
        if not dm.locator("[data-talk-ready]").is_visible():
            dm.click(".talk-panel > summary")
        self.press(dm, "Change", "[data-talk-ready]")
        dm.click(".talk-form summary:text-is('More')")
        dm.click(".talk-form [aria-label='Take out objection 1']")
        self.press(dm, "Keep it", ".talk-form")
        self.came(lambda: [(o["id"], o["shown"]) for o in self.scene()["objections"]], [("ob", True)])


class ALongSecret(Evening):
    def test_one_that_is_cut_at_an_emoji_can_be_played(self):
        res = self.post("/api/events", [{"id": "ev-long", "ts": "2026-12-25T10:00:00.000Z", "type": "secret_learned", "characterId": "kim",
                                         "payload": {"what": "x" * 199 + "\U0001f5dd is the key"}}], token=self.kim)
        self.assertEqual(res.status, 200, res.raw)
        self.opened()
        page = self.phone()
        page.wait_for_selector(".talk-card")
        self.way(page, "Appeal")
        page.click(".talk-card summary:has-text('Play something')")
        page.click(".talk-card .talk-hand .talk-pick:has-text('is the key')")
        self.press(page, "Roll and send", ".talk-card")
        self.shows(page, "Sent. The DM has it.", ".talk-card")
        self.assertEqual([e["payload"]["token"]["text"] for e in self.story("social_move")], ["x" * 199])


class AnotherWay(Evening):
    """"Say it another way", with the model's answer written here."""

    def setUp(self):
        super().setUp()
        up = mock.patch.object(connectors, "_reachable_all", lambda urls, **_k: {u: "11434" in u for u in urls})
        up.start()
        self.addCleanup(up.stop)

    def reworded(self, answer, status=200):
        """The desk after one turn, and the button pressed."""
        dm = self.opened()
        self.asked = []

        def model(route):
            self.asked.append(route.request.post_data_json)
            route.fulfill(status=status, json=answer)
        dm.route("**/api/llm", model)
        self.total(dm, 18)
        dm.wait_for_selector("[data-talk-cue]")
        self.press(dm, "Say it another way", ".talk-panel")
        self.came(lambda: len(self.asked), 1)
        return dm

    box = "[data-keep^='talk:other:']"

    def test_an_empty_rewording_shows_no_box(self):
        dm = self.reworded({"ok": True, "text": " \n "})
        self.told(dm, "It wrote nothing. Try again.")
        self.shows(dm, "Say it another way", ".talk-other")
        self.assertEqual(dm.locator(self.box).count(), 0)
        self.assertEqual(dm.locator(".talk-other button").count(), 1)

    def test_a_refusal_is_said_in_its_own_words(self):
        dm = self.reworded({"ok": False, "error": "The model sent no words back. Try again, or choose another in Settings."}, 502)
        self.told(dm, "The model sent no words back. Try again, or choose another in Settings.")
        self.assertEqual(dm.locator(self.box).count(), 0)

    def test_a_cut_rewording_says_it_stopped(self):
        dm = self.reworded({"ok": True, "text": "Tom looks at the door and", "cut": True})
        self.shows(dm, "It stopped in the middle. Change it, or ask again.", ".talk-other")
        self.assertEqual(dm.input_value(self.box), "Tom looks at the door and")
        shoot(dm, "another-way-cut", ".talk-now")
        dm.set_viewport_size({"width": 360, "height": 780})
        self.assertEqual(dm.evaluate(WIDE, ".talk-other"), [])
        shoot(dm, "another-way-cut-360", ".talk-now")

    def test_one_that_is_longer_than_fits_says_so_too(self):
        dm = self.reworded({"ok": True, "text": "x" * 301})
        self.shows(dm, "It stopped in the middle. Change it, or ask again.", ".talk-other")
        self.assertEqual(dm.input_value(self.box), "x" * 300)

    def test_keep_saves_the_words_and_a_reload_has_them(self):
        dm = self.reworded({"ok": True, "text": "Tom  looks at\nthe door."})
        self.shows(dm, "Another way to say it", ".talk-other")
        self.assertNotIn("It stopped", dm.inner_text(".talk-other"))
        self.assertEqual(self.asked[0]["maxTokens"], 120)
        self.assertIn(dm.inner_text("[data-talk-cue]"), self.asked[0]["prompt"])
        dm.fill(self.box, "Tom looks at the door, twice.")
        self.press(dm, "Keep", ".talk-other")
        self.came(lambda: self.scene()["turns"][-1]["replies"]["npc-old-tom"]["cue"], "Tom looks at the door, twice.")
        self.shows(dm, "Tom looks at the door, twice.", "[data-talk-cue]")
        dm.reload()
        self.shows(dm, "Tom looks at the door, twice.", "[data-talk-cue]")
        self.assertEqual(dm.crashed, [])


if __name__ == "__main__":
    unittest.main()
