"""Who knows whom (3.5 plan, C8): what a player may not read of it, asked for
by hand on every route, and the web and the list on the screens."""
from __future__ import annotations

import json
import unittest

import tests.test_markdown as markdown
import tests.test_words as words
from tests.test_link import hero
from tests.test_private import Seated
from tests.test_words import CAMPAIGN

# That module takes the name away when it is read, so as not to run it twice.
Notes = markdown.OutAndIn.__bases__[0]
setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


def tie(rid, kind, other, says="owes", **more):
    return {"id": f"tie-{rid}", "to": {"kind": kind, "id": other}, "words": says, "way": "out", "feeling": -1, "shown": True, **more}


def person(rid, name, *ties, **more):
    return {"id": rid, "campaignId": "c", "name": name, "shown": True, **({"ties": list(ties)} if ties else {}), **more}


def faction(rid, name, *ties, public=True, **more):
    return {"id": rid, "name": name, "standing": 0, "agenda": "", "colour": "#105810", "public": public, **({"ties": list(ties)} if ties else {}), **more}


class WhatAPlayerIsSent(Seated):
    """A tie is there when it is shown and both ends are seen; else it is absent."""

    def setUp(self):
        super().setUp()
        for h in ("ann", "bo"):
            self.sandbox.write_record("characters", h, hero(h, h.title()))
        self.write()

    def write(self, ties=(), vex=(), fac=(), hidden=(), **more):
        for rec in (person("npc-mira", "Mira", *ties, **more), person("npc-vex", "Baron Vex", *vex, shown=False), person("npc-tam", "Tam")):
            self.sandbox.write_record("npcs", rec["id"], rec)
        self.sandbox.write_record("campaigns", "c", {**CAMPAIGN, "factions": [
            faction("fac-hand", "The Hand", *fac), faction("fac-crown", "The Crown", *hidden, public=False)]})

    def everything(self, token):
        return b"".join(self.get(p, token=token).raw for p in (
            "/api/npcs", "/api/npcs/npc-mira", "/api/npcs/npc-vex", "/api/npcs/npc-tam", "/api/campaigns", "/api/campaigns/c", "/api/changes?since=0"))

    def mine(self, token=None):
        return self.get("/api/npcs/npc-mira", token=token or self.ann).body

    def test_shown_and_both_ends_seen(self):
        good = [tie(1, "people", "npc-tam"), tie(2, "factions", "fac-hand", way="in"), tie(3, "heroes", "bo", feeling=2, way="both")]
        self.write(good, fac=[tie(4, "people", "npc-mira")])
        self.assertEqual(self.mine()["ties"], good)
        self.assertEqual(self.get("/api/campaigns/c", token=self.ann).body["factions"][0]["ties"], [tie(4, "people", "npc-mira")])
        self.assertEqual(self.get("/api/npcs", token=self.dm).body[0]["ties"], good)

    def test_nothing_says_that_there_is_more(self):
        clean = self.everything(self.ann)
        for bad in (tie(1, "people", "npc-vex", "SECRET"), tie(1, "factions", "fac-crown", "SECRET"), tie(1, "people", "npc-tam", "SECRET", shown=False),
                    tie(1, "heroes", "nobody", "SECRET"), tie(1, "people", "npc-gone", "SECRET")):
            with self.subTest(bad):
                self.write([bad], fac=[bad], vex=[tie(2, "people", "npc-mira", "SECRET")], hidden=[tie(3, "people", "npc-mira", "SECRET")])
                self.assertIn(b"SECRET", self.everything(self.dm))
                # To the byte what it is without any: no key, no count, no id.
                self.assertEqual(self.everything(self.ann), clean)

    def test_it_fails_closed(self):
        clean = self.everything(self.ann)
        for shown in (1, "true", "party", None, ["ann"], {}):
            self.write([tie(1, "people", "npc-tam", "SECRET", shown=shown)])
            self.assertEqual(self.everything(self.ann), clean, shown)
        for to in (None, "npc-tam", {}, {"kind": "people"}, {"kind": "pages", "id": "pg-1"}, {"kind": "people", "id": ["npc-tam"]},
                   {"kind": ["people"], "id": "npc-tam"}, {"kind": "people", "id": "../npcs/npc-tam"}, {"kind": "maps", "id": "m"}):
            self.write([tie(1, "people", "npc-tam", "SECRET", to=to)])
            self.assertEqual(self.everything(self.ann), clean, to)
        for ties in ("SECRET", {"a": "SECRET"}, 3, ["SECRET", None, 4]):
            self.write()
            self.sandbox.write_record("npcs", "npc-mira", {**person("npc-mira", "Mira"), "ties": ties})
            self.assertEqual(self.everything(self.ann), clean, ties)

    def test_only_the_fields_there_are(self):
        self.write([tie(1, "people", "npc-tam", note="SECRET", feeling="SECRET", way="SECRET", to={"kind": "people", "id": "npc-tam", "name": "SECRET"})])
        self.assertEqual(self.mine()["ties"], [{"id": "tie-1", "to": {"kind": "people", "id": "npc-tam"}, "words": "owes", "shown": True}])
        self.write([tie(1, "people", "npc-tam", "sent by [Baron Vex](people/npc-vex) to")])
        self.assertEqual(self.mine()["ties"][0]["words"], "sent by ... to")
        self.assertNotIn(b"vex", self.everything(self.ann).lower())

    def test_it_goes_when_an_end_does_and_comes_back(self):
        self.write([tie(1, "people", "npc-tam")])
        tam = person("npc-tam", "Tam")
        for shown, there in ((True, True), (False, False), (True, True)):
            self.assertEqual(self.put("/api/npcs/npc-tam", {**tam, "shown": shown}, token=self.dm).status, 200)
            self.assertEqual("ties" in self.mine(), there)
        self.delete("/api/npcs/npc-tam", token=self.dm)
        self.assertNotIn("ties", self.mine())

    def test_a_player_writes_none(self):
        res = self.put("/api/npcs/npc-mira", person("npc-mira", "Mira", tie(1, "people", "npc-tam")), token=self.ann)
        self.assertEqual(res.status, 403)
        self.assertNotIn("ties", self.mine(self.dm))


class OnTheScreens(Notes):
    maxDiff = None

    def cast(self, *mira, fac=(), tam=()):
        self.keep("npcs", person("npc-mira", "Mira", *mira))
        self.keep("npcs", person("npc-tam", "Tam", *tam, disposition=-2, notes=["Sold it to [Mira](people/npc-mira)."]))
        self.keep("npcs", person("npc-vex", "Baron Vex", shown=False))
        self.keep("campaigns", {**CAMPAIGN, "factions": [faction("fac-hand", "The Hand", *fac)]})

    def web(self, screen, who=None):
        if who:
            screen.locator(".book-list button", has_text=who).first.click()
        self.press(screen, "Who they know" if who else "Who knows whom")
        screen.wait_for_selector(".web")

    def add(self, screen, to, says, **more):
        self.press(screen, "Add a tie", ".web")
        screen.select_option(".action-sheet select", label=to)
        self.press(screen, "Next", ".action-sheet")
        screen.fill(".action-sheet input[type=text]", says)

    def drawn(self, screen):
        return dict(screen.evaluate("() => [...document.querySelectorAll('.web-node')].map((n) => [n.dataset.key, n.getAttribute('transform')])"))

    def test_added_in_two_steps_changed_and_removed(self):
        self.cast()
        screen = self.desk()
        self.web(screen, "Mira")
        self.shows(screen, "From your notes", ".web-list")
        self.add(screen, "Tam", "")
        self.press(screen, "hates", ".action-sheet")
        self.assertEqual(screen.input_value(".action-sheet select"), "-2")
        screen.locator(".action-sheet .web-way", has_text="Tam hates Mira").click()
        self.press(screen, "Add it", ".action-sheet")
        self.shows(screen, "Tam hates Mira", ".web-list")
        self.shows(screen, "Hate. Only you can see this", ".web-list")
        (saved,) = self.disk("npcs", "npc-mira")["ties"]
        self.assertRegex(saved.pop("id"), r"^tie-\w{10}$")
        self.assertEqual(saved, {"to": {"kind": "people", "id": "npc-tam"}, "words": "hates", "way": "in", "feeling": -2, "shown": False})

        # With a hero and a faction at the other end; a refusal keeps what was typed.
        self.add(screen, "Kim Ironhand", "")
        self.press(screen, "Add it", ".action-sheet")
        self.shows(screen, "Write what it is first", ".action-sheet")
        screen.fill(".action-sheet input[type=text]", "aunt of")
        self.cut(screen)
        self.press(screen, "Add it", ".action-sheet")
        self.until(screen, "() => document.querySelector('.action-sheet .form-err').textContent && !document.querySelector('.action-sheet button:disabled')")
        self.assertEqual(screen.input_value(".action-sheet input[type=text]"), "aunt of")
        self.mend(screen)
        self.press(screen, "Add it", ".action-sheet")
        self.shows(screen, "Mira aunt of Kim Ironhand", ".web-list")
        self.assertEqual(len(self.disk("npcs", "npc-mira")["ties"]), 2)

        # From the other end it is the same tie, and changed where it is kept.
        screen.click(".web-list button:text-is('Tam')")
        self.shows(screen, "Tam: ", ".web-list h3")
        screen.locator(".web-list button[aria-label='Change: Tam hates Mira.']").click()
        screen.locator(".action-sheet input[type=checkbox]").check()
        self.press(screen, "Save", ".action-sheet")
        self.shows(screen, "Players can see this", ".web-list")
        self.assertEqual([t["shown"] for t in self.disk("npcs", "npc-mira")["ties"]], [True, False])
        self.assertNotIn("ties", self.disk("npcs", "npc-tam"))
        screen.locator(".web-list button[aria-label='Change: Tam hates Mira.']").click()
        self.press(screen, "Remove this tie", ".action-sheet")
        self.until(screen, "() => !document.querySelector('.web-list').innerText.includes('hates')")
        self.assertEqual([t["words"] for t in self.disk("npcs", "npc-mira")["ties"]], ["aunt of"])
        self.press(screen, "Close", ".web")
        self.assertEqual(screen.crashed, [])

    def test_a_factions_tie_and_what_is_known_already(self):
        self.cast(fac=[tie(1, "people", "npc-tam", "pays", feeling=0)])
        (self.sandbox.data / "events.jsonl").write_text(json.dumps({"id": "e1", "ts": "2026-12-24T10:00:00.000Z", "type": "npc_relationship",
            "characterId": "kim", "campaignId": "c", "v": 2, "summary": "x", "payload": {"name": "Tam", "delta": 3}}) + "\n", encoding="utf-8")
        screen = self.desk()
        self.web(screen, "Tam")
        for line in ("The Hand pays Tam", "Tam is written of with Mira", "Tam stands at -2 with The party", "Kim Ironhand has gone +3 in play with Tam"):
            self.shows(screen, line, ".web-list")
        self.assertEqual(screen.locator(".web-list button:text-is('Change')").count(), 1, "only what was written here is changed here")
        self.press(screen, "Close", ".web")
        self.web(screen, "The Hand")
        self.add(screen, "Mira", "watches")
        self.press(screen, "Add it", ".action-sheet")
        self.shows(screen, "The Hand watches Mira", ".web-list")
        self.assertEqual([t["words"] for t in self.disk("campaigns", "c")["factions"][0]["ties"]], ["pays", "watches"])

    def test_a_tap_a_drag_and_the_keyboard(self):
        self.cast(tie(1, "people", "npc-tam"), tam=[tie(2, "people", "npc-vex", "serves", shown=False)])
        screen = self.desk()
        screen.set_viewport_size({"width": 390, "height": 844})
        self.web(screen)
        start = "() => document.querySelector('.web-pick, .web-bar select').selectedOptions[0].text"
        self.assertEqual(screen.evaluate(start), "Tam")
        screen.locator(".web-node", has_text="Mira").click()
        self.assertEqual(screen.evaluate(start), "Mira")
        self.assertNotIn("people/npc-vex", self.drawn(screen), "two steps away")
        self.press(screen, "Two steps", ".web")
        self.assertIn("people/npc-vex", self.drawn(screen))
        moved = "() => document.querySelector('.web-frame svg > g').getAttribute('transform')"
        before = screen.evaluate(moved)
        box = screen.locator(".web-node", has_text="Tam").locator(".web-shape").bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        screen.mouse.move(x, y)
        screen.mouse.down()
        screen.mouse.move(x + 60, y + 40, steps=4)
        screen.mouse.up()
        self.assertNotEqual(screen.evaluate(moved), before)
        self.assertEqual(screen.evaluate(start), "Mira", "a drag is not a tap")
        # Two fingers, the second put down and drawn apart.
        scale = "() => Number(/scale\\((.+)\\)/.exec(document.querySelector('.web-frame svg > g').getAttribute('transform'))[1])"
        was = screen.evaluate(scale)
        screen.evaluate("""([x, y]) => { const f = document.querySelector('.web-frame');
          const send = (type, pointerId, dx) => f.dispatchEvent(new PointerEvent(type, { pointerId, clientX: x + dx, clientY: y + 50, bubbles: true }));
          send('pointerdown', 91, 50); send('pointerdown', 92, 100); send('pointermove', 92, 150); send('pointerup', 91, 50); send('pointerup', 92, 150); }""", [x, y])
        self.assertAlmostEqual(screen.evaluate(scale), was * 2, places=3)
        # Every line is there to be seen, however near its ends are.
        for line in screen.evaluate("() => [...document.querySelectorAll('.web-line')].map((l) => l.getTotalLength())"):
            self.assertGreater(line, 20)
        # The picture is nothing to a screen reader, and the keyboard stays inside.
        self.assertEqual(screen.get_attribute(".web-frame", "aria-hidden"), "true")
        for _ in range(14):
            screen.keyboard.press("Tab")
            self.assertTrue(screen.evaluate("() => !!document.activeElement.closest('.web')"))
        screen.keyboard.press("Escape")
        self.assertEqual(screen.locator(".web").count(), 0)
        self.assertEqual(screen.evaluate("() => document.activeElement.innerText"), "Who knows whom")
        self.assertEqual(screen.crashed, [])

    def test_a_player_has_it_only_when_there_is_something_in_it(self):
        self.cast(tie(1, "people", "npc-vex", "SECRET"), tie(2, "people", "npc-tam", "OTHER", shown=False))
        self.host()
        kim = self.seat("Kim", "kim")
        phone = self.open("table", token=kim)
        self.heard_all(phone)
        phone.click("[data-door='world']")
        phone.wait_for_selector(".frame .world")
        self.assertEqual(phone.locator(".known").count(), 0)
        ties = [tie(1, "people", "npc-vex", "SECRET"), tie(2, "people", "npc-tam", "sister of")]
        self.assertEqual(self.put("/api/npcs/npc-mira", person("npc-mira", "Mira", *ties), token=self.dm).status, 200)
        self.press(phone, "Look at the web")
        self.shows(phone, "Mira sister of Tam", ".web-list")
        text = phone.evaluate("() => document.querySelector('.web').innerHTML")
        for never in ("SECRET", "Vex", "npc-vex", "Change", "Add a tie", "players", "notes"):
            self.assertNotIn(never, text)
        # Taken back while they look at it.
        self.assertEqual(self.put("/api/npcs/npc-mira", person("npc-mira", "Mira"), token=self.dm).status, 200)
        self.until(phone, "() => !document.querySelector('.web').innerText.includes('sister of')")
        self.press(phone, "Close", ".web")
        self.until(phone, "() => !document.querySelector('.known')")
        self.assertEqual(phone.crashed, [])

    def test_one_end_removed_and_put_back_and_renamed(self):
        self.cast(tie(1, "people", "npc-tam"))
        tam, ties = self.disk("npcs", "npc-tam"), self.disk("npcs", "npc-mira")["ties"]
        screen = self.desk()
        asked = []
        screen.on("dialog", lambda d: asked.append(d.message))
        screen.locator(".book-list button", has_text="Tam").first.click()
        screen.locator("main button", has_text="Remove").last.click()
        self.came(lambda: (self.sandbox.data / "npcs/npc-tam.json").exists(), False)
        self.assertNotIn("their ties", asked[0])
        self.web(screen, "Mira")
        self.shows(screen, "Mira: 0 ties", ".web-list")
        self.keep("npcs", {**tam, "name": "Tamsin"})
        screen = self.desk()
        screen.on("dialog", lambda d: asked.append(d.message))
        self.web(screen, "Mira")
        self.shows(screen, "Mira owes Tamsin", ".web-list")
        self.assertEqual(self.disk("npcs", "npc-mira")["ties"], ties)
        self.press(screen, "Close", ".web")
        screen.locator("main button", has_text="Remove").last.click()
        self.came(lambda: len(asked), 2)
        self.assertIn("their ties", asked[1])

    def test_out_as_notes_and_back(self):
        self.cast(tie(1, "people", "npc-tam"), tie(2, "heroes", "kim", "aunt of", shown=False), fac=[tie(3, "people", "npc-mira", way="both")])
        before = self.everything()
        screen = self.desk()
        path = self.take_out(screen)
        for asked in (True, False):
            for key in before:
                if key.startswith("npcs/"):
                    (self.sandbox.data / f"{key}.json").unlink(missing_ok=True)
            self.keep("campaigns", {**CAMPAIGN, "factions": []})
            screen = self.desk()
            self.bring(screen, path)
            if asked:
                screen.locator(".notes-tick").click()
            self.go(screen)
            got = self.everything()
            if asked:
                self.assertEqual(got, before)
            else:
                ties = got["npcs/npc-mira"]["ties"] + got["campaigns/c"]["factions"][0]["ties"]
                self.assertEqual([(t["id"], t["shown"]) for t in ties], [("tie-1", False), ("tie-2", False), ("tie-3", False)])

    def test_five_hundred_people(self):
        for i in range(500):
            self.keep("npcs", person(f"npc-{i}", f"Person {i}", *(tie(f"{i}-{j}", "people", f"npc-{(i * 7 + j * 131 + 1) % 500}") for j in range(3))))
        screen = self.desk()
        opened = []
        for wide, high in ((390, 844), (1280, 900)):
            screen.set_viewport_size({"width": wide, "height": high})
            opened.append(screen.evaluate("""async () => {
              const { openWeb } = await import('/ui/web.js');
              const t = performance.now();
              await openWeb();
              document.querySelector('.web').getBoundingClientRect();
              await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
              return performance.now() - t; }"""))
            self.assertLessEqual(screen.locator(".web-node").count(), 49)
            self.assertGreater(screen.locator(".web-node").count(), 4)
            screen.keyboard.press("Escape")
        print(f"500 people, 1500 ties: opened in {opened[0]:.0f} ms at 390 px, {opened[1]:.0f} ms at 1280 px")
        self.assertLess(max(opened), 1000)


if __name__ == "__main__":
    unittest.main()
