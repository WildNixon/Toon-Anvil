"""The world moves (app/core/moves.js): what the factions do off the screen.
What a player is sent of it, asked for by hand; the rules, run in a browser as
the Deck runs them; and the Deck itself."""
from __future__ import annotations

import unittest

import tests.test_words as words
from tests.test_private import Seated
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

FACTIONS = [
    {"id": "f1", "name": "The Tide Court", "standing": -5, "agenda": "They drown the old bridge.", "public": True, "colour": "#105810"},
    {"id": "f2", "name": "Lamplighters", "standing": 4, "agenda": "", "public": False, "colour": "#e88828",
     "ties": [{"id": "tie-1", "to": {"kind": "factions", "id": "f1"}, "words": "hates", "way": "out", "feeling": -2, "shown": False}]},
    {"id": "f3", "name": "Salt [Guild]", "standing": 0, "agenda": "", "public": False, "colour": "#2888e8"}]
MOVES = {"seed": 99, "every": 7, "size": 6, "last": 11, "n": 0, "again": 0, "powers": {}, "party": {}, "open": []}
WORLD = {**CAMPAIGN, "factions": FACTIONS, "regions": [*CAMPAIGN["regions"], {"id": "r2", "name": "High Fen", "terrain": "forest", "priceMod": 1.95}]}


class WhoReads(Seated):
    def test_a_player_is_sent_nothing_of_it(self):
        secret = {**MOVES, "powers": {"f1": {"aim": "secret", "folk": "SECRETFOLK"}}, "open": [{"id": "mv", "line": "SECRETLINE"}]}
        self.assertEqual(self.put("/api/campaigns/c", {**WORLD, "moves": secret}, token=self.dm).status, 200)
        for token in (self.ann, None):
            for path in ("/api/campaigns", "/api/campaigns/c", "/api/changes?since=0"):
                raw = self.get(path, token=token).raw
                self.assertNotIn(b"SECRET", raw, path)
                self.assertNotIn(b'"moves"', raw, path)
        self.assertEqual(self.get("/api/campaigns/c", token=self.dm).body["moves"]["open"][0]["line"], "SECRETLINE")


    def test_whom_a_quest_helps_is_the_dms_alone(self):
        self.put("/api/campaigns/c", WORLD, token=self.dm)
        quest = {"id": "q1", "campaignId": "c", "kind": "quest", "name": "The Bridge", "shown": True, "state": "open", "told": ["state", "giver", "where", "reward"],
                 "steps": [], "threads": [], "helpsId": "f2", "crossesId": "f1", "parts": [{"id": "a", "text": "Go.", "who": "party"}]}
        self.assertEqual(self.put("/api/pages/q1", quest, token=self.dm).status, 200)
        for path in ("/api/pages", "/api/pages/q1", "/api/pages?light=1"):
            raw = self.get(path, token=self.ann).raw
            self.assertNotIn(b"helpsId", raw)
            self.assertNotIn(b"crossesId", raw)
        self.assertIn(b"The Bridge", self.get("/api/pages", token=self.ann).raw)


class Rules(Screens):
    """In the page, so that it is the code the Deck runs."""

    def ask(self, js, arg=None):
        page = self.open("dm-deck", role="dm")
        return page.evaluate("""async ([body, world, arg]) => {
          const M = await import('/core/moves.js');
          const fresh = (seed = 99) => { const c = structuredClone(world); M.begin(c, seed); return c; };
          return new Function('M', 'fresh', 'arg', `return (async () => { ${body} })()`)(M, fresh, arg);
        }""", [js, WORLD, arg])

    def test_the_same_campaign_gives_the_same_turn_and_only_an_offer(self):
        got = self.ask("""
          const [a, b, other] = [fresh(), fresh(), fresh(100)];
          for (const c of [a, b, other]) M.workOut(c, 0);
          const { moves, ...rest } = a;
          const { moves: _, ...was } = fresh();
          return { same: JSON.stringify(a.moves.open) === JSON.stringify(b.moves.open), differs: JSON.stringify(a.moves.open) !== JSON.stringify(other.moves.open),
            untouched: JSON.stringify(rest) === JSON.stringify(was), days: a.moves.open.map((o) => o.day), kinds: a.moves.open.map((o) => o.kind),
            twice: M.workOut(a, 0), last: a.moves.last, ahead: M.workOut(a, 1) };""")
        self.assertTrue(got["same"] and got["differs"] and got["untouched"], got)
        self.assertEqual(len(got["days"]), 4)
        self.assertEqual(got["days"], sorted(got["days"]))
        self.assertTrue(all(12 <= d <= 18 for d in got["days"]), got["days"])
        self.assertIn("land", got["kinds"])
        # Another screen's press, and a second turn before its time, make nothing.
        self.assertEqual((got["twice"], got["last"], got["ahead"]), (False, 18, False))

    def test_keeping_and_taking_back_over_many_turns(self):
        got = self.ask("""
          const out = { back: 0, checked: 0, odd: [], done: 0, kinds: {}, seen: [] };
          for (let seed = 1; seed <= 25; seed += 1) {
            const c = fresh(seed);
            ['war', 'faith', 'wealth'].forEach((aim, i) => M.setPower(c, `f${i + 1}`, { aim }));
            for (let n = 0; n < 24; n += 1) {
              c.day = M.nextTurn(c).to;
              M.workOut(c, n);
              for (const o of c.moves.open) {
                const now = () => JSON.stringify([c.factions, c.regions, c.moves.powers]);
                const was = now();
                M.keepIn(c, o.id);
                if (M.keepIn(c, o.id) !== null) out.odd.push('kept twice');
                M.undoIn(c, o.id);
                out.checked += 1;
                if (now() === was) out.back += 1;
                M.keepIn(c, o.id);
                out.done += o.done ? 1 : 0;
                out.kinds[o.kind] = (out.kinds[o.kind] || 0) + 1;
                const text = [o.line, o.rumour.text, o.hook].join(' ');
                if (/[{}]|undefined|null|NaN/.test(text)) out.odd.push(text);
                // One the players do not know of is never named by gossip.
                if (/Lamplighters|Guild/.test(o.rumour.text)) out.odd.push(o.rumour.text);
              }
              for (const f of c.factions) {
                const p = M.powerOf(c, f.id);
                if (p.strength < 0 || p.strength > 5 || p.plan < 0 || p.plan > 5 || Math.abs(f.standing) > 10) out.odd.push(JSON.stringify([p, f.standing]));
              }
              for (const r of c.regions) if (!(r.priceMod >= 0.5 && r.priceMod <= 2)) out.odd.push(r.priceMod);
            }
          }
          return out;""")
        self.assertEqual(got["odd"], [])
        self.assertEqual(got["back"], got["checked"])
        self.assertGreater(got["done"], 25)
        self.assertEqual(set(got["kinds"]), {"plan", "strike", "recruit", "squeeze", "court", "party", "land"})

    def test_the_party_helping_them_is_advantage_and_crossing_them_the_opposite(self):
        got = self.ask("""
          const rate = (what) => {
            let ok = 0; let all = 0;
            for (let seed = 1; seed <= 300; seed += 1) {
              const c = fresh(seed);
              if (what) M.setParty(c, 'f3', what);
              M.workOut(c, 0);
              for (const o of c.moves.open.filter((x) => x.factionId === 'f3' && x.kind === 'plan')) { all += 1; ok += o.roll.ok ? 1 : 0; }
            }
            return ok / all;
          };
          return [rate('crossed'), rate(null), rate('helped')];""")
        self.assertLess(got[0] + 0.1, got[1])
        self.assertLess(got[1] + 0.1, got[2])

    def test_with_many_factions_everybody_gets_a_turn(self):
        got = self.ask("""
          const c = fresh();
          c.factions = Array.from({ length: 12 }, (_, i) => ({ id: `g${i}`, name: `G${i}`, standing: 0 }));
          M.setPower(c, 'g0', { aim: 'none' });
          const moved = new Set(); const sizes = [];
          for (let n = 0; n < 3; n += 1) { c.day = M.nextTurn(c).to; M.workOut(c, n);
            if (n === 1) M.rollAgain(c, n + 1);
            sizes.push(c.moves.open.length); c.moves.open.forEach((o) => moved.add(o.factionId)); }
          return { moved: [...moved].filter(Boolean).length, still: moved.has('g0'), sizes };""")
        self.assertEqual(got, {"moved": 11, "still": False, "sizes": [6, 6, 6]})

    def test_a_finished_plan_tells_the_agenda_to_the_dm_alone(self):
        got = self.ask("""
          for (let seed = 1; seed < 400; seed += 1) {
            const c = fresh(seed);
            M.setPower(c, 'f1', { plan: 5 });
            M.workOut(c, 0);
            const o = c.moves.open.find((x) => x.factionId === 'f1' && x.done);
            if (!o) continue;
            M.keepIn(c, o.id);
            return { page: M.eventOf(c, o), power: M.powerOf(c, 'f1'), id: M.eventOf(c, o).id === M.eventOf(c, o).id };
          }
          return null;""")
        self.assertEqual([(p["who"], p["text"]) for p in got["page"]["parts"]][1:], [("dm", "They drown the old bridge.")])
        self.assertNotIn("drown", got["page"]["parts"][0]["text"])
        self.assertEqual((got["page"]["shown"], got["power"]["plan"], got["power"]["strength"], got["id"]), (False, 0, 3, True))

    def test_a_fight_fits_the_party(self):
        got = self.ask("""
          const { compendium } = await import('/core/db.js');
          const all = await compendium('monsters');
          const cr = new Map(all.map((m) => [m.id, m]));
          const odd = []; const none = [];
          for (const folk of M.FOLK) for (let level = 1; level <= 20; level += 1) for (const heroes of [1, 4, 6]) {
            const levels = Array(heroes).fill(level);
            const f = M.muster(all, { folk, levels, seed: level });
            if (!f) { none.push([folk, level, heroes].join()); continue; }
            const heads = f.monsters.reduce((n, m) => n + m.count, 0);
            if (f.xp > f.budget || heads > Math.max(2, heroes * 2) || f.monsters.some((m) => cr.get(m.id).cr > level || cr.get(m.id).type !== folk)) odd.push([folk, level, heroes, f]);
          }
          return { odd, none, empty: M.muster([], { folk: 'fey', levels: [3] }) };""")
        self.assertEqual(got["odd"], [])
        self.assertEqual([x for x in got["none"] if not x.endswith(",1")], [])
        self.assertIsNone(got["empty"])


    def test_a_finished_quest_counts_once_for_whom_it_helps_and_crosses(self):
        got = self.ask("""
          const q = (state, more = {}) => ({ id: 'q1', kind: 'quest', name: 'The Bridge', state, helpsId: 'f2', crossesId: 'f1', ...more });
          const c = fresh();
          const what = (quests) => Object.fromEntries([...M.deedsOf(c, quests)].map(([id, d]) => [id, d.what]));
          const out = { open: what([q('open')]), done: what([q('done')]), failed: what([q('failed')]), gone: what([q('done', { helpsId: 'nobody' })]),
            evens: what([q('done'), q('done', { id: 'q2', helpsId: 'f1', crossesId: null })]) };
          M.setParty(c, 'f1', 'helped');
          out.said = what([q('done')]);
          M.setParty(c, 'f1', '');
          M.workOut(c, 0, [q('done')]);
          out.lines = c.moves.open.filter((o) => o.kind === 'deed').map((o) => [o.factionId, o.effects]);
          out.stood = c.factions.map((f) => f.standing);
          for (const o of c.moves.open) if (o.kind === 'deed') M.keepIn(c, o.id);
          out.stands = c.factions.map((f) => f.standing);
          for (const o of c.moves.open) if (o.kind === 'deed') M.undoIn(c, o.id);
          out.back = c.factions.map((f) => f.standing);
          out.after = what([q('done')]);
          M.rollAgain(c, 1, [q('done')]);
          out.again = c.moves.open.filter((o) => o.kind === 'deed').length;
          c.day = M.nextTurn(c).to;
          M.workOut(c, 1, [q('open')]);          // opened again, and done once more
          out.reopened = [c.moves.open.filter((o) => o.kind === 'deed').length, what([q('done')])];
          const old = structuredClone(c); delete old.moves;
          M.begin(old, 5, [q('done')]);
          out.old = M.deedsOf(old, [q('done')]).size;
          return out;""")
        both = {"f1": "crossed", "f2": "helped"}
        self.assertEqual((got["open"], got["done"], got["failed"], got["gone"]), ({}, both, {"f2": "crossed"}, {"f1": "crossed"}))
        self.assertEqual((got["evens"], got["said"]), ({"f1": None, "f2": "helped"}, {"f1": "helped", "f2": "helped"}))
        self.assertEqual(sorted(got["lines"]), [["f1", [{"k": "standing", "id": "f1", "by": -1}]], ["f2", [{"k": "standing", "id": "f2", "by": 1}]]])
        self.assertEqual((got["stood"], got["stands"], got["back"]), ([-5, 4, 0], [-6, 5, 0], [-5, 4, 0]))
        self.assertEqual((got["after"], got["again"], got["reopened"], got["old"]), ({}, 2, [0, both], 0))


class TheDeck(Screens):
    def desk(self, **moves):
        self.keep("campaigns", {**WORLD, **({"moves": {**MOVES, **moves}} if moves else {})})
        return self.open("dm-deck", role="dm")

    def now(self):
        return self.disk("campaigns", "c")

    def events(self):
        import json
        folder = self.sandbox.data / "pages"
        return [json.loads(p.read_text(encoding="utf-8")) for p in folder.glob("*.json")] if folder.exists() else []

    def test_from_nothing_to_a_line_on_the_timeline_and_back(self):
        page = self.desk()
        self.press(page, "Let them move")
        self.shows(page, "take power · a band · plan 0 of 6", ".moves-panel")
        page.get_by_label("What the party did to The Tide Court since the last turn").select_option("crossed")
        self.came(lambda: self.now()["moves"]["party"], {"f1": "crossed"})
        page.locator("[data-keep='moves:work']").click()
        self.shows(page, "What came of", ".moves-panel")
        offers = self.now()["moves"]["open"]
        self.assertEqual((len(offers), self.now()["moves"]["party"]), (4, {}))
        self.assertTrue(page.locator("[data-keep='moves:work']").is_disabled())
        self.assertEqual(self.events(), [])
        self.assertEqual(self.now()["factions"], FACTIONS)

        first = offers[0]
        page.locator(f"[data-keep='moves:keep:{first['id']}']").click()
        self.shows(page, "It happened", ".moves-offers")
        (event,) = self.events()
        self.assertEqual((event["kind"], event["day"], event["shown"], event["parts"][0]["text"]), ("event", first["day"], False, first["line"]))
        page.locator(f"[data-keep='moves:undo:{first['id']}']").click()
        self.came(self.events, [])
        self.came(lambda: self.now()["factions"], FACTIONS)

        page.locator(f"[data-keep='moves:leave:{first['id']}']").click()
        self.shows(page, "Bring it back", ".moves-offers")
        self.assertEqual(page.crashed, [])

    def test_a_hook_is_a_hidden_quest_and_a_fight_is_on_the_stage(self):
        page = self.desk(n=0)
        page.locator("[data-keep='moves:work']").click()
        self.shows(page, "What came of", ".moves-panel")
        page.locator("[data-keep^='moves:quest:']").first.click()
        self.shows(page, "Its quest", ".moves-offers")
        (quest,) = self.events()
        self.assertEqual((quest["kind"], quest["state"], quest["shown"], {p["who"] for p in quest["parts"]}), ("quest", "rumour", False, {"dm"}))
        if page.locator("[data-keep^='moves:fight:']").count() == 0:
            self.fail("this seed offers no fight: choose another")
        page.locator("[data-keep^='moves:fight:']").first.click()
        self.told(page, "Ready on the Stage")
        (fight,) = self.now()["encounterTemplates"]
        self.assertTrue(fight["monsters"] and all(m["count"] >= 1 for m in fight["monsters"]))
        page.goto(f"{self.base}/#dm-stage")
        self.shows(page, fight["name"], "main")
        self.assertEqual(page.crashed, [])

    def test_a_line_somebody_changed_stays_when_it_is_taken_back(self):
        page = self.desk(n=0)
        page.locator("[data-keep='moves:work']").click()
        self.shows(page, "What came of", ".moves-panel")
        page.locator("[data-keep^='moves:keep:']").first.click()
        self.shows(page, "It happened", ".moves-offers")
        (event,) = self.events()
        self.keep("pages", {**event, "shown": True})
        page.locator("[data-keep^='moves:undo:']").first.click()
        self.told(page, "so it stays")
        self.assertEqual(len(self.events()), 1)

    def test_what_is_not_saved_is_said_and_can_be_pressed_again(self):
        page = self.desk(n=0)
        page.locator("[data-keep='moves:work']").click()
        self.shows(page, "What came of", ".moves-panel")
        self.cut(page)
        page.locator("[data-keep^='moves:keep:']").first.click()
        self.until(page, "() => window.said.length > 0")
        self.assertEqual(self.events(), [])
        self.mend(page)
        page.locator("[data-keep^='moves:keep:']").first.click()
        self.shows(page, "It happened", ".moves-offers")
        self.assertEqual(len(self.events()), 1)
        self.assertEqual(page.crashed, [])

    def test_a_damaged_field_does_not_take_the_deck_down(self):
        page = self.desk(powers={"f1": None, "f2": {"aim": 7, "strength": "x"}}, party=None, open=[None, 3], last="x", every=0)
        self.shows(page, "take power", ".moves-panel")
        page.locator("[data-keep='moves:work']").click()
        self.shows(page, "What came of", ".moves-panel")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()

    def test_a_quest_is_linked_in_the_world_book_and_counts_when_it_is_done(self):
        self.keep("pages", {"id": "q1", "campaignId": "c", "kind": "quest", "name": "The Bridge", "shown": False, "state": "open", "told": [], "steps": [], "threads": [],
                            "parts": [{"id": "a", "text": "x", "who": "dm"}]})
        page = self.desk(n=0)
        page.goto(f"{self.base}/#dm-book/pages/q1")
        page.get_by_label("Doing it helps").select_option(label="Lamplighters")
        self.came(lambda: self.disk("pages", "q1").get("helpsId"), "f2")
        page.get_by_label("Doing it crosses").select_option(label="The Tide Court")
        self.came(lambda: self.disk("pages", "q1").get("crossesId"), "f1")
        page.goto(f"{self.base}/#dm-deck")
        self.shows(page, "Helps Lamplighters. Crosses The Tide Court", ".quest-board")
        page.locator("[data-keep='quest:done:q1']").click()
        # The panel hears of it without the Deck being opened again.
        self.shows(page, 'Counts in the next turn: "The Bridge" was done, which helped them.', ".moves-panel")
        page.locator("[data-keep='moves:work']").click()
        self.shows(page, '"The Bridge" was done', ".moves-offers")
        self.assertEqual(self.now()["moves"]["counted"], {"q1": "done"})
        self.assertEqual(page.locator(".moves-panel").get_by_text("Counts in the next turn").count(), 0)
        self.assertEqual(page.crashed, [])
