"""The world moves (app/core/moves.js): what the factions do off the screen.
What a player is sent of it, asked for by hand; the rules, run in a browser as
the Deck runs them; and the Deck itself."""
from __future__ import annotations

import json
import re
import unittest

import tests.test_words as words
from tests import _ear as ear
from tests._harness import ROOT
from tests.test_link import hero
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

    def test_a_region_changes_hands_and_back(self):
        got = self.ask("""
          const out = { took: 0, freed: 0, odd: [] };
          for (let seed = 1; seed <= 200; seed += 1) {
            const c = fresh(seed);
            c.regions[0].heldBy = 'f1';
            M.setPower(c, 'f2', { aim: 'war', strength: 5 });
            M.setPower(c, 'f3', { aim: 'power', plan: 5, strength: 4 });
            M.workOut(c, 0);
            for (const o of c.moves.open) {
              const hold = o.effects.find((e) => e.k === 'hold');
              if (!hold) continue;
              const was = JSON.stringify(c.regions);
              const region = c.regions.find((r) => r.id === hold.id);
              if (o.kind === 'strike') { out.took += 1; if (region.heldBy !== 'f1' || hold.to !== 'f2') out.odd.push(o); }
              else { out.freed += 1; if (!o.done || (region.heldBy && region.heldBy !== 'nobody')) out.odd.push(o); }
              if (!o.line.includes(' holds ')) out.odd.push(o.line);
              M.keepIn(c, o.id);
              if (region.heldBy !== hold.to) out.odd.push('not held');
              M.undoIn(c, o.id);
              if (JSON.stringify(c.regions) !== was) out.odd.push('not back');
              // Whoever the DM gave it to since keeps it.
              M.keepIn(c, o.id); region.heldBy = 'f9'; M.undoIn(c, o.id);
              if (region.heldBy !== 'f9') out.odd.push('taken from f9');
              c.regions = JSON.parse(was);
            }
          }
          return out;""")
        self.assertEqual(got["odd"], [])
        self.assertGreater(min(got["took"], got["freed"]), 10, got)

    def test_a_standing_moved_by_anything_counts_and_the_worlds_own_does_not(self):
        got = self.ask("""
          const c = fresh();
          const what = () => Object.fromEntries([...M.deedsOf(c)].map(([id, d]) => [id, [d.what, d.stood]]));
          const out = { none: what() };
          c.factions[0].standing += 2; c.factions[1].standing -= 1;       // a talk, and a clock
          out.moved = what();
          M.workOut(c, 0);
          out.counted = what();
          c.moves.open.push({ id: 'x', kind: 'party', factionId: 'f3', day: 12, line: 'L', hook: 'H', rumour: { text: 'R', true: true }, effects: [{ k: 'standing', id: 'f3', by: 1 }], state: 'open' });
          M.keepIn(c, 'x');
          out.own = [c.factions[2].standing, what()];
          M.undoIn(c, 'x');
          out.back = what();
          delete c.moves.stood;                                           // from before there was one
          c.factions[0].standing = 9;
          out.old = what();
          return out;""")
        self.assertEqual(got, {"none": {}, "moved": {"f1": ["helped", 2], "f2": ["crossed", -1]}, "counted": {}, "own": [1, {}], "back": {}, "old": {}})

    def test_what_was_kept_is_news_where_it_happened_from_its_day_on(self):
        got = self.ask("""
          const c = fresh();
          const offer = (id, day, more = {}) => ({ id, kind: 'land', factionId: null, regionId: 'r2', day, line: `L ${id}`, hook: 'H', rumour: { text: 'R', true: false }, effects: [], state: 'open', ...more });
          c.moves.open = [offer('a', 12, { lay: { name: 'Fever', rules: [], time: {} } }), offer('b', 15), offer('c', 11, { regionId: 'r9' })];
          for (const o of c.moves.open) M.keepIn(c, o.id);
          const ids = (region) => M.newsIn(c, region).map((x) => x.id);
          const out = { now: ids('r2'), lay: M.newsIn(c, 'r2')[0].lay.name, elsewhere: ids('r9') };
          c.day = 15; out.later = ids('r2');
          M.undoIn(c, 'b'); out.undone = ids('r2');
          c.day = 60; out.old = ids('r2');
          for (let i = 0; i < 40; i += 1) { c.moves.open = [offer(`n${i}`, i)]; M.keepIn(c, `n${i}`); }
          out.most = M.newsOf(c).length;
          return out;""")
        self.assertEqual(got, {"now": ["a"], "lay": "Fever", "elsewhere": ["c"], "later": ["b", "a"], "undone": ["a"], "old": [], "most": 20})

    def test_gossip_does_not_name_a_region_nobody_has_heard_of(self):
        got = self.ask("""
          const said = [];
          for (let seed = 1; seed <= 60; seed += 1) {
            const c = fresh(seed);
            c.regions[1].shown = false;
            for (let n = 0; n < 6; n += 1) { c.day = M.nextTurn(c).to; M.workOut(c, n); said.push(...c.moves.open.map((o) => o.rumour.text)); }
          }
          return said.filter((s) => s.includes('High Fen'));""")
        self.assertEqual(got, [])

    def test_every_effect_it_offers_is_one_the_app_can_count(self):
        got = self.ask("""
          const W = await import('/core/moves-words.js');
          const { readRolls } = await import('/core/tilts.js');
          const all = [...W.LAND, ...Object.values(W.PARTY_LAY).map((lay) => ({ lay }))].flatMap((x) => (x.lay ? [x.lay] : []));
          return { n: all.length, odd: all.filter((l) => !l.name || !l.says || !l.rules.length || l.rules.some((r) => r.type === 'advantage_rule' && !readRolls(r.on))) };""")
        self.assertEqual((got["n"], got["odd"]), (8, []))


class TheDeck(Screens):
    def desk(self, **moves):
        self.keep("campaigns", {**WORLD, **({"moves": {**MOVES, **moves}} if moves else {})})
        return self.room(self.open("dm-deck", role="dm"))

    def room(self, page):
        """Its room on Campaign is behind a button."""
        if not page.locator(".moves-panel").count():
            page.locator("[data-keep='open:moves']").click()
        page.wait_for_selector(".moves-panel")
        return page

    def now(self):
        return self.disk("campaigns", "c")

    def events(self):
        import json
        folder = self.sandbox.data / "pages"
        return [json.loads(p.read_text(encoding="utf-8")) for p in folder.glob("*.json")] if folder.exists() else []

    def test_from_nothing_to_a_line_on_the_timeline_and_back(self):
        ear.fill(self.sandbox, "world-turns", "travel")
        page = self.desk()
        ear.listen(page)
        self.press(page, "Let them move")
        self.shows(page, "take power · a band · plan 0 of 6", ".moves-panel")
        page.get_by_label("What the party did to The Tide Court since the last turn").select_option("crossed")
        self.came(lambda: self.now()["moves"]["party"], {"f1": "crossed"})
        page.locator("[data-keep='moves:work']").click()
        self.shows(page, "What came of", ".moves-panel")
        offers = self.now()["moves"]["open"]
        self.assertEqual((len(offers), self.now()["moves"]["party"]), (4, {}))
        self.assertEqual(ear.heard(page), ["world-turns"])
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

    def test_a_hook_is_a_hidden_quest_and_a_fight_is_on_combat(self):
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
        self.told(page, "Ready on Combat")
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

    def test_a_quest_is_linked_in_the_world_book_and_counts_when_it_is_done(self):
        self.keep("pages", {"id": "q1", "campaignId": "c", "kind": "quest", "name": "The Bridge", "shown": False, "state": "open", "told": [], "steps": [], "threads": [],
                            "parts": [{"id": "a", "text": "x", "who": "dm"}]})
        page = self.desk(n=0)
        page.goto(f"{self.base}/#dm-book")
        page.get_by_text("The Bridge").first.click()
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


class AtTheTable(Screens):
    """What was kept is felt: on the DM's screen, on a phone, and on the hero."""

    def setUp(self):
        super().setUp()
        self.keep("characters", hero("bo", "Bo Reed"))
        lay = {"name": "The well sickness", "says": "Fever and weak knees. Checks are 1 lower.", "rules": [{"type": "check_bonus", "value": -1}], "harm": True, "time": {"rest": "long"}}
        offer = {"id": "mv-1", "kind": "land", "factionId": None, "regionId": "r1", "day": 12, "line": "A sickness goes from house to house in [Salt March](places/r1).", "why": [],
                 "hook": "A healer asks for a plant.", "rumour": {"text": "[The Tide Court](factions/f1) sold them the water.", "true": False}, "state": "open", "lay": lay,
                 "effects": [{"k": "price", "id": "r1", "by": 0.1}]}
        self.keep("campaigns", {**WORLD, "moves": {**MOVES, "n": 1, "last": 18, "span": {"from": 12, "to": 18}, "open": [offer]}})
        self.host()
        self.kim = self.seat("Kim", claim="kim")
        self.seat("Bo", claim="bo")

    def effects(self, who):
        return [e["name"] for e in self.disk("characters", who).get("effects") or []]

    def test_a_kept_line_reaches_the_phone_the_shop_and_the_hero(self):
        phone = self.open("rp", token=self.kim)
        desk = self.open("dm-deck", role="dm", token=self.dm)
        self.shows(desk, "The world moves (1)", ".today-do")
        if not desk.locator(".moves-panel").count():
            desk.locator("[data-keep='open:moves']").click()
        self.assertEqual(desk.locator(".news-line").count(), 0)
        desk.locator("[data-keep='moves:keep:mv-1']").click()
        # Beside every tab, and at once.
        self.shows(desk, "A sickness goes from house to house", ".desk-side .news-line")
        self.assertEqual(self.disk("campaigns", "c")["regions"][0]["priceMod"], 1.1)
        self.assertNotIn("Word is going round", phone.inner_text("body"))

        desk.locator("[data-keep='news:tell:mv-1']").click()
        self.shows(desk, "The players heard it", ".desk-side .news-line")
        self.shows(phone, "The Tide Court sold them the water.", ".card-up")
        self.shows(phone, "Word is going round", ".card-up")
        (line,) = self.story("rumour_heard")
        self.assertEqual((line["payload"]["what"], line["campaignId"], line.get("characterId")), ("The Tide Court sold them the water.", "c", None))
        raw = self.get("/api/events?type=rumour_heard", token=self.kim).raw + self.get("/api/campaigns/c", token=self.kim).raw
        for secret in (b"not true", b"healer", b"sickness", b'"true"', b'"moves"'):
            self.assertNotIn(secret, raw)

        # One hero by name, and then the rest: nobody has it twice.
        desk.get_by_label('"The well sickness" for').select_option(label="Kim Ironhand")
        desk.get_by_role("button", name='Give Kim Ironhand "The well sickness"').click()
        self.came(lambda: self.effects("kim"), ["The well sickness"])
        self.assertEqual(self.effects("bo"), [])
        # It is on the disk before the screen is done with it, and until then a second press counts for nothing.
        desk.get_by_role("button", name='Give Bo Reed "The well sickness"').click()
        self.came(lambda: self.effects("bo"), ["The well sickness"])
        self.assertEqual(self.effects("kim"), ["The well sickness"])
        phone.goto(f"{self.base}/#sheet")
        self.shows(phone, "The well sickness", "main")

        # A phone that opens now is told nothing it could have read.
        late = self.open("rp", token=self.seat("Late"))
        late.wait_for_timeout(1500)
        self.assertEqual(late.locator(".card-up", has_text="Word is going round").count(), 0)
        self.assertEqual((phone.crashed, desk.crashed, late.crashed), ([], [], []))

    def ill(self):
        return [(x["hero"], x["thing"]["name"], x["step"]) for x in (self.disk("rules-dm", "c") if (self.sandbox.data / "rules-dm" / "c.json").exists() else {}).get("ill", [])]

    def with_diseases(self):
        line = {"id": "mv-1", "day": 12, "factionId": None, "regionId": "r1", "line": "A sickness goes from house to house.", "hook": "A healer asks for a plant.",
                "rumour": {"text": "Do not drink from the old well.", "true": True},
                "lay": {"name": "The well sickness", "says": "Fever and weak knees. Checks are 1 lower.", "rules": [{"type": "check_bonus", "value": -1}], "harm": True, "time": {"rest": "long"}}}
        self.keep("campaigns", {**WORLD, "day": 13, "moves": {**MOVES, "n": 1, "news": [line]},
                                "tableRules": {"v": 1, "seen": 7, "set": {"diseases": {"on": True}}, "own": []}})
        self.keep("rules-dm", {"id": "c", "things": [{"id": "own-1", "rule": "diseases", "name": "SECRETPOX", "steps": [{"says": "Spots."}, {"says": "More spots."}]}]})
        desk = self.open("dm-deck", role="dm", token=self.dm)
        desk.wait_for_selector("[data-keep='news:sick:mv-1']")
        return desk

    def test_a_sickness_of_the_world_is_a_disease_with_steps(self):
        desk = self.with_diseases()
        self.assertEqual(desk.eval_on_selector("[data-keep='news:sick:mv-1']", "(s) => s.selectedOptions[0].textContent"), "Grey fever")
        self.shows(desk, "Caught from bad water.", ".desk-side .news-line")
        desk.get_by_label('"Grey fever" for').select_option(label="Kim Ironhand")
        desk.get_by_role("button", name='Give Kim Ironhand "Grey fever"').click()
        self.came(self.ill, [("kim", "Grey fever", 1)])
        self.shows(desk, "Kim Ironhand: Grey fever", ".desk-side .news-line")
        if desk.locator("[data-keep='scr:fold:cling']:not([open])").count():
            desk.click("[data-keep='scr:fold:cling'] > summary")
        self.shows(desk, "Kim Ironhand: Grey fever", "[data-keep='scr:fold:cling']")
        self.assertEqual(self.effects("kim"), [], "the first step is the DM's alone")
        # It is due on the next day, like any other.
        self.assertEqual(self.put("/api/campaigns/c", {**self.disk("campaigns", "c"), "day": 14}, token=self.dm).status // 100, 2)
        self.shows(desk, "Constitution save, DC 12.", ".desk-waits")
        desk.click(".desk-waits .ill button:text-is('Failed it')")
        self.came(lambda: self.effects("kim"), ["Grey fever"])
        # Whoever has it is not offered again, on a page that is opened new too. The rest is Bo.
        desk.reload()
        desk.locator("[data-keep='news:give:mv-1']").click()
        self.came(self.ill, [("kim", "Grey fever", 2), ("bo", "Grey fever", 1)])
        self.until(desk, "() => !document.querySelector(\"[data-keep='news:give:mv-1']\")")
        self.assertEqual(desk.crashed, [])

    def test_the_dm_says_which_sickness_it_is(self):
        desk = self.with_diseases()
        desk.select_option("[data-keep='news:sick:mv-1']", label="SECRETPOX")
        self.came(lambda: self.disk("campaigns", "c")["moves"]["news"][0].get("sick"), "own-1")
        self.assertNotIn(b"SECRETPOX", self.get("/api/campaigns/c", token=self.kim).raw)
        desk.get_by_label('"SECRETPOX" for').select_option(label="Bo Reed")
        desk.get_by_role("button", name='Give Bo Reed "SECRETPOX"').click()
        self.came(self.ill, [("bo", "SECRETPOX", 1)])
        self.came(lambda: self.effects("bo"), ["SECRETPOX"])
        # The one bad night it was before is still there.
        desk.select_option("[data-keep='news:sick:mv-1']", value="")
        desk.get_by_label('"The well sickness" for').select_option(label="Kim Ironhand")
        desk.get_by_role("button", name='Give Kim Ironhand "The well sickness"').click()
        self.came(lambda: self.effects("kim"), ["The well sickness"])
        self.assertEqual(self.ill(), [("bo", "SECRETPOX", 1)])
        self.assertEqual(desk.crashed, [])

    def test_what_is_chosen_while_a_gift_is_being_saved_is_kept(self):
        desk = self.with_diseases()
        desk.evaluate("""() => { const f = window.fetch; window.fetch = async (u, o) => { const r = await f(u, o);
          if (o?.method && o.method !== 'GET') await new Promise((ok) => setTimeout(ok, 500)); return r; }; }""")
        desk.locator("[data-keep='news:give:mv-1']").click()
        desk.select_option("[data-keep='news:sick:mv-1']", label="SECRETPOX")
        desk.select_option("[data-keep='news:sick:mv-1']", value="")
        self.came(lambda: sorted(self.ill()), [("bo", "Grey fever", 1), ("kim", "Grey fever", 1)])
        self.came(lambda: self.disk("campaigns", "c")["moves"]["news"][0].get("sick"), "")
        self.shows(desk, "The well sickness", ".desk-side .news-line")
        self.assertEqual(desk.crashed, [])

    def test_the_disease_it_is_at_first_is_in_the_app(self):
        things = json.loads((ROOT / "app" / "data" / "afflictions.json").read_text(encoding="utf-8"))["things"]
        words_ = (ROOT / "app" / "core" / "moves-words.js").read_text(encoding="utf-8")
        first = re.search(r"SICKNESS_IS = '([^']+)'", words_).group(1)
        self.assertIn((first, "diseases"), [(t["id"], t["rule"]) for t in things])
        self.assertEqual(words_.count("name: SICKNESS,"), 1)

    def test_on_the_page_of_its_region_and_only_there_where_the_party_is(self):
        camp = self.disk("campaigns", "c")
        item = {k: camp["moves"]["open"][0][k] for k in ("id", "day", "factionId", "regionId", "line", "hook", "rumour", "lay")}
        self.keep("campaigns", {**camp, "moves": {**camp["moves"], "open": [], "news": [item, None, {"id": "bad", "day": 12, "regionId": "r1"}]}})
        page = self.open("dm-deck", role="dm", token=self.dm)
        page.evaluate("() => { location.hash = '#dm-screen/campaign/region/r1'; }")
        self.shows(page, "A sickness goes from house to house", "[aria-label='What goes on here']")
        page.evaluate("() => { location.hash = '#dm-screen/combat'; }")
        self.shows(page, "What goes on here", ".desk-side")
        self.assertEqual(page.locator(".desk-side [data-keep='news:give:mv-1']").count(), 1)
        self.keep("campaigns", {**self.disk("campaigns", "c"), "currentRegionId": "r2"})
        page.reload()
        page.wait_for_selector(".desk-side")
        self.assertEqual(page.locator(".desk-side .news-line").count(), 0)
        page.evaluate("() => { location.hash = '#dm-screen/campaign/region/r1'; }")
        self.shows(page, "A sickness goes from house to house", "[aria-label='What goes on here']")
        self.assertEqual(page.locator("[data-keep='news:give:mv-1']").count(), 0)
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
