"""One evening with a talk in it: a DM and two phones, in browsers, on one real server.

The DM makes somebody up, gets a talk with them ready and opens it. One player
rolls, the other plays what they found, the DM uses, overrules and takes back,
the talk ends in a deal, and the next time that person remembers. Every answer
the phones get is kept, each frame of the stream too, and searched for what
only the DM may know: feelings, Suspicion, the DC, what was not said, what would
move them, and that a talk was being prepared at all.

TALK_SHOTS=<folder> writes the screens at each step.
"""
from __future__ import annotations

import http.client
import os
import re
import threading
import unittest

import tests.test_words as words
from tests.test_link import hero
from tests.test_scene_screens import FALLS, SMALL, WIDE, speak
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

TITLE = "The seal on the grain"
SAID = "It would have to be worth my while."
NEXT = "The ledger is watched"
THEN = "And who hears of it?"
HELD = "KEPTHELD I had a brother"
MOVES = "KEPTMOVES a house by the sea"
PUTS = "KEPTPUTS talk of what is right"
GATE = "KEPTGATE names the go-between"
AFTER = "KEPTAFTER the seal itself"
WAITS = "KEPTLATER a second talk"
NAME = "Sable Orrin"
RID = "npc-sable-orrin"
PRESSES = "() => { window.pressed = 0; addEventListener('click', () => { window.pressed += 1; }, true); }"
# Every answer of the server, piece by piece as it comes, so that a stream is in it as well.
TAPPED = """(() => {
  const real = window.fetch;
  window.fetch = async (...a) => {
    const r = await real(...a);
    if (r.url.includes('/api/')) (async () => {
      const way = new URL(r.url).pathname + new URL(r.url).search; let all = '';
      try { const on = r.clone().body.getReader(), as = new TextDecoder();
        for (;;) { const { done, value } = await on.read(); if (done) break; all += as.decode(value, { stream: true }); if (/stream/.test(way)) { window.kept(way, all); all = ''; } }
      } catch { /* the page went on */ }
      window.kept(way, all);
    })();
    return r;
  };
  const Own = window.EventSource;
  window.EventSource = class extends Own { constructor(...a) { super(...a); this.addEventListener('message', (e) => window.kept('stream', e.data)); } };
})()"""
# No field of the DM's side of a talk, whatever stands in it. In quotes: these are keys.
FIELDS = re.compile(r'"(trust|respect|fear|affection|suspicion|motivations|pitfalls|gates|social|archetype|dc|replies|reply|people|leans|acts|claims|facts|speaker|npcIds|deal|before|due|heldBack)"\s*:')


class Evening(Screens):
    def setUp(self):
        super().setUp()
        self.keep("characters", hero("ren", "Ren Ashdown"))
        self.keep("campaigns", {**words.CAMPAIGN, "factions": [{"id": "f1", "name": "The Harbour Watch", "standing": 2, "public": True}]})
        self.keep("pages", {"id": "pg-bill", "name": "The unpaid bill", "kind": "handout", "campaignId": "c", "createdAt": "2026-01-01T10:00:00.000Z",
                            "shown": True, "parts": [{"id": "pt-a", "text": "Forty crowns, never paid.", "who": "party"}]})
        out = self.post("/api/table/open", {"name": "DM", "campaignId": "c"}).body
        self.dm, self.code = out["token"], out["code"]
        self.post("/api/table/start", {}, token=self.dm)
        self.tokens = {"kim": self.seat("Kim", "kim"), "ren": self.seat("Ren", "ren")}
        self.raw = []
        self.stop = False

    def tearDown(self):
        self.stop = True
        super().tearDown()

    def listen(self, who, token):
        """The stream as the server sends it, by somebody who is no browser."""
        def run():
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
            try:
                conn.request("GET", "/api/stream?since=0", headers={"X-Toon-Token": token} if token else {})
                answer = conn.getresponse()
                while not self.stop and (line := answer.readline()):
                    self.raw.append((who, "stream", line.decode("utf-8")))
            except (OSError, ValueError, http.client.HTTPException):
                pass
            finally:
                conn.close()
        threading.Thread(target=run, daemon=True).start()

    def phone(self, who):
        page = self.page(role="player", last=who, token=self.tokens[who])
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.expose_function("kept", lambda way, text: self.raw.append((who, way, text)))
        page.add_init_script(TAPPED)
        page.set_viewport_size({"width": 360, "height": 780})
        page.goto(f"{self.base}/#now")
        page.wait_for_selector("main button:visible")
        return page

    def look(self, page, name, where):
        """Nothing sideways, everything big enough for a thumb, and a picture when one is asked for."""
        page.wait_for_timeout(150)
        self.assertEqual(page.evaluate(WIDE, where), [], name)
        if page.viewport_size["width"] < 500:
            self.assertEqual(page.evaluate(SMALL, where), [], name)
        folder = os.environ.get("TALK_SHOTS")
        if folder:
            page.locator(where).first.screenshot(path=os.path.join(folder, f"{name}.png"))

    def both(self, name):
        """The DM's screen as wide as it is, and as a phone."""
        for width in (1280, 360):
            self.desk.set_viewport_size({"width": width, "height": 900})
            self.look(self.desk, f"{name}-{width}", ".talk-panel")
        self.desk.set_viewport_size({"width": 1280, "height": 900})

    def nothing_told(self, *extra, since=0):
        """None of what is the DM's is in any answer so far."""
        self.assertGreater(len(self.raw), 10)
        for who, way, text in self.raw[since:]:
            for no in ("KEPT", *extra):
                self.assertNotIn(no, text, f"{who} {way}")
            self.assertIsNone(FIELDS.search(text), f"{who} {way}: {text[:300]}")
            self.assertNotRegex(text, r"\bDC \d|social_turn", f"{who} {way}")

    def scene(self, rid=None):
        return self.disk("scenes", rid or self.rid)

    def go(self, mode):
        self.desk.evaluate("(m) => { location.hash = m; }", mode)
        self.desk.wait_for_selector(f"main [data-rendered='{mode}']")

    def way(self, page, name):
        speak(page, name)

    def test_an_evening(self):
        kim, ren = self.phone("kim"), self.phone("ren")
        for who, token in (("kim's stream", self.tokens["kim"]), ("a stream with no seat", None)):
            self.listen(who, token)
        dm = self.desk = self.open("dm-stage", role="dm", token=self.dm)
        dm.set_viewport_size({"width": 1280, "height": 900})
        dm.evaluate(PRESSES)

        # 1. Somebody new, and a talk with them. The person's own side is written in the World book.
        dm.click(".talk-panel > summary")
        self.press(dm, "New talk")
        form = ".talk-form"
        if not dm.locator(f"{form} [data-keep$=':name']").is_visible():
            dm.click(f"{form} summary:has-text('Somebody new')")
        dm.fill(f"{form} [data-keep$=':name']", NAME)
        dm.select_option(f"{form} [data-keep$=':kind']", "official")
        self.press(dm, "Add them", form)
        self.shows(dm, NAME, f"{form} .talk-who")
        dm.fill(f"{form} [data-keep$=':title']", TITLE)
        dm.click(f"{form} summary:text-is('More')")
        dm.fill(f"{form} [data-keep$=':after']", AFTER)
        dm.fill(f"{form} .talk-objection input", SAID)
        for i, held in enumerate((NEXT, THEN, HELD), 1):
            dm.click(f"{form} button[aria-label='Another objection']")
            dm.locator(f"{form} .talk-objection > .talk-line input").nth(i).fill(held)
        self.both("1-form")
        self.press(dm, "Get it ready")
        dm.wait_for_selector("[data-talk-ready]")
        self.rid = dm.get_attribute("[data-talk-ready]", "data-talk-ready")
        self.assertEqual([o["text"] for o in self.scene()["objections"]], [SAID, NEXT, THEN, HELD])

        self.go("dm-book")
        dm.locator(f"main [data-rendered='dm-book'] :text('{NAME}')").first.click()
        fold = dm.locator(".talk-sheet > details")
        fold.locator("summary").first.click()
        for key, words_, way in (("motivations", MOVES, "bargain"), ("pitfalls", PUTS, "threaten")):
            field = f".talk-sheet [data-keep$=':talk:{key}:new:0']"
            dm.fill(field, words_)
            dm.press(field, "Enter")
            self.came(lambda k=key: [x["text"] for x in self.disk("npcs", RID)["social"].get(k, [])], [words_])
            made = self.disk("npcs", RID)["social"][key][0]["id"]
            dm.select_option(f".talk-sheet [data-keep$=':{key}:{made}:way']", way)
            self.came(lambda k=key: self.disk("npcs", RID)["social"][k][0]["approach"], way)
        field = ".talk-sheet [data-keep$=':gate:new:0']"
        dm.fill(field, GATE)
        dm.press(field, "Enter")
        self.came(lambda: len(self.disk("npcs", RID)["social"].get("gates", [])), 1)
        self.look(dm, "1-person", ".talk-sheet")

        # The phones know nothing of it: not of the talk, not of the person, not that anything is up.
        kim.wait_for_timeout(300)
        self.nothing_told(TITLE, NAME, RID, SAID, self.rid, "scn-", '"kind": "scenes"', '"kind":"scenes"')
        self.assertEqual(kim.locator(".talk-card").count() + ren.locator(".talk-card").count(), 0)

        # 2. It opens. Hidden still, the person is "Someone"; then the DM shows them.
        self.go("dm-stage")
        # The list may come after the panel. A press on the heading of one that stands open already would fold it.
        dm.wait_for_selector("[data-talk-ready]", state="attached")
        if not dm.locator(".talk-panel").evaluate("(box) => box.open"):
            dm.click(".talk-panel > summary")
        self.press(dm, "Open it", "[data-talk-ready]")
        self.shows(dm, f"Players can't see {NAME} yet.", ".talk-ask")
        self.both("2-ask")
        self.press(dm, "Open it", ".talk-ask")
        for page in (kim, ren):
            self.shows(page, TITLE, ".talk-card")
            self.shows(page, "Someone", ".talk-card")
            self.shows(page, SAID, ".talk-card")
        self.nothing_told(NAME, RID)
        self.both("2-open")
        shown = {**self.disk("npcs", RID), "shown": True}
        self.assertEqual(self.request("PUT", f"/api/npcs/{RID}", shown, token=self.dm).status, 200)
        self.shows(kim, NAME, ".talk-card")

        # 3. Kim rolls. It comes up at the DM's by itself, and costs the DM one press.
        kim.evaluate(FALLS, 0.72)
        self.way(kim, "Appeal")
        kim.fill(".talk-card [data-keep^='talk:say:']", "You know us. Let the grain through.")
        self.look(kim, "3-kim-before", ".talk-card")
        self.press(kim, "Roll and send", ".talk-card")
        self.shows(kim, "Sent. The DM has it.", ".talk-card")
        dm.wait_for_selector("[data-talk-move]", timeout=6000)
        self.shows(dm, "You know us. Let the grain through.", "[data-talk-move]")
        self.look(kim, "3-kim-sent", ".talk-card")
        self.both("3-move")
        # Ren hears nothing of it.
        self.assertFalse([t for w, _, t in self.raw if w == "ren" and "Let the grain through" in t])
        before = dm.evaluate("() => { window.pressed = 0; return 0; }")
        self.press(dm, "Use it", "[data-talk-move]")
        self.came(lambda: [t["total"] for t in self.scene()["turns"]], [15])
        self.assertEqual(dm.evaluate("() => window.pressed") - before, 1, "a turn from a phone is one press for the DM")
        self.shows(kim, "The DM used it.", ".talk-card")
        self.look(kim, "3-kim-after", ".talk-card")
        self.way(kim, "Appeal")
        self.assertEqual(kim.input_value(".talk-card [data-keep^='talk:say:']"), "", "what was said is not said again with the next turn")
        kim.click("[data-keep='talk:back']")
        self.both("3-after")
        self.nothing_told(NEXT, THEN)

        # 4. Ren plays what the party found: it answers them, with no roll.
        self.way(ren, "Present evidence")
        ren.click(".talk-card summary:has-text('Play something')")
        ren.click(".talk-card .talk-hand .talk-pick:has-text('The unpaid bill')")
        self.look(ren, "4-ren", ".talk-card")
        ren.evaluate(FALLS, 0.3)
        self.press(ren, "Roll and send", ".talk-card")
        dm.wait_for_selector("[data-talk-move]", timeout=6000)
        # Its tags say truth, and what was said is about coin. The DM says that it fits.
        dm.select_option("[data-talk-move] [data-keep$=':fits']", label=SAID)
        self.shows(dm, "No roll needed.", "[data-talk-move]")
        self.both("4-token")
        interest = self.scene()["interest"]
        self.press(dm, "Use it", "[data-talk-move]")
        self.came(lambda: [t["result"] for t in self.scene()["turns"]][1:], ["token"])
        self.assertEqual(self.scene()["interest"], interest + (interest < 3))
        self.shows(ren, "Answered", ".talk-card")
        self.shows(kim, "Answered", ".talk-card")

        # 5. Kim lies badly. The DM overrules the total, thinks better of it, and takes it back.
        kim.evaluate(FALLS, 0.05)
        self.way(kim, "Deceive")
        kim.fill(".talk-card [data-keep^='talk:claim:']", "The Watch sent us")
        self.press(kim, "Roll and send", ".talk-card")
        dm.wait_for_selector("[data-talk-move]", timeout=6000)
        move = dm.get_attribute("[data-talk-move]", "data-talk-move")
        dm.click("[data-talk-move] summary:has-text('Change it first')")
        dm.fill(f"[data-keep='talk:{move}:total']", "25")
        self.shows(dm, "That is 25", "[data-talk-move]")
        self.both("5-overruled")
        held = {k: self.scene()[k] for k in ("interest", "patience", "people", "objections", "claims")}
        self.press(dm, "Use it", "[data-talk-move]")
        self.came(lambda: [t["total"] for t in self.scene()["turns"]][2:], [25])
        self.shows(kim, "The DM used it.", ".talk-card")
        self.press(dm, "Take the last one back")
        self.came(lambda: len(self.scene()["turns"]), 2)
        self.assertEqual({k: self.scene()[k] for k in held}, held)
        # The move waits again, on both screens, and now goes as it fell: a lie that fails, and Suspicion.
        dm.wait_for_selector("[data-talk-move]", timeout=6000)
        self.shows(kim, "Sent. The DM has it.", ".talk-card")
        self.assertEqual(dm.input_value(f"[data-keep='talk:{move}:total']"), "")
        self.shows(dm, "That is 1: ", "[data-talk-move]")
        self.press(dm, "Use it", "[data-talk-move]")
        self.came(lambda: len(self.scene()["turns"]), 3)
        self.assertTrue(self.scene()["turns"][2]["result"].startswith("lost"))
        self.assertEqual(self.scene()["people"][RID]["suspicion"], 2)
        self.shows(dm, "suspicious", ".talk-feel")
        self.assertNotRegex(dm.inner_text(".talk-panel"), r"(?i)\b(fear|trust|respect|affection|suspicion|suspicious)\b\W{0,3}[+-]?\d")
        self.both("5-after")
        self.look(kim, "5-kim", ".talk-card")
        self.look(ren, "5-ren", ".talk-card")
        self.nothing_told()

        # 6. The DM ends it in a deal.
        warmth = self.scene()["people"][RID]
        self.press(dm, "End the talk")
        dm.click(".talk-end .talk-pick:has(strong:text-is('Yes, at a price'))")
        dm.fill(".talk-end [data-keep$=':rumour']", "Somebody at the harbour can be bought.")
        self.both("6-end")
        self.press(dm, "End it", ".talk-end")
        self.came(lambda: (self.scene()["state"], self.scene().get("due")), ("done", None))
        self.assertEqual(self.scene()["end"]["id"], "price")
        for page in (kim, ren):
            self.until(page, "() => !document.querySelector('.talk-card')")
        self.came(lambda: [len(self.story(t)) for t in ("social_end", "rumour_heard")], [1, 1])
        self.assertEqual(self.story("rumour_heard")[0]["payload"]["what"], "Somebody at the harbour can be bought.")

        # 7. They remember: in the record, in the World book, and when the next talk opens.
        after = self.disk("npcs", RID)["social"]
        for axis in ("trust", "respect", "fear", "affection", "suspicion"):
            self.assertEqual(after[axis], warmth[axis], axis)
        self.assertEqual([t["id"] for t in after["talks"]], [self.rid])
        self.keep("scenes", {**self.scene(), "id": "scn-later00000", "title": WAITS, "state": "ready", "turns": [], "end": None, "facts": [],
                             "claims": [], "heard": [], "interest": 2, "patience": 3, "objections": []})
        self.go("dm-book")
        self.go("dm-stage")
        # The list may come after the panel. A press on the heading of one that stands open already would fold it.
        dm.wait_for_selector("[data-talk-ready]", state="attached")
        if not dm.locator(".talk-panel").evaluate("(box) => box.open"):
            dm.click(".talk-panel > summary")
        self.press(dm, "Open it", "[data-talk-ready='scn-later00000']")
        self.shows(dm, "They still suspect the party, a little.", ".talk-ask")
        self.both("7-again")

        # And for all of the evening, on every way there is.
        kim.reload()
        kim.wait_for_selector("main button:visible")
        for mode in ("rp", "chronicle", "table"):
            kim.goto(f"{self.base}/#{mode}")
            kim.wait_for_selector(f"main [data-rendered='{mode}']")
        self.shows(kim, "", "body")
        kim.wait_for_timeout(400)
        self.nothing_told("scn-later")
        ways = {(w, re.sub(r"[?].*", "", way)) for w, way, _ in self.raw}
        for need in (("kim", "/api/scenes"), ("ren", "/api/scenes"), ("kim", "stream"), ("kim's stream", "stream"), ("a stream with no seat", "stream")):
            self.assertIn(need, ways)
        # The same look finds it all in what the DM gets.
        told = "".join(self.get(f"/api/{kind}", token=self.dm).raw.decode("utf-8") for kind in ("scenes", "npcs"))
        self.assertIn("KEPTHELD", told)
        self.assertIsNotNone(FIELDS.search(told))
        self.assertEqual(dm.crashed + kim.crashed + ren.crashed, [])


if __name__ == "__main__":
    unittest.main()
