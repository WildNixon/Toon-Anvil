"""The world's history in the DM's hand: a kept line on its region's page (W5),
what the DM struck and stated and the years after it (W6), and a battle or a town
opened (W7). docs/ACTION-PLAN-WORLD.md says what each is for.
"""
from __future__ import annotations

import json
import re
import time
import unittest

import tests.test_words as words
from tests.test_history_tool import node
from tests.test_my_regions import FACTIONS, REGIONS, answer, camp
from tests.test_words import Screens
from tests.test_world_bridge import at_war, land_of
import world_bridge
import world_history

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

strike = lambda e, i="s1", **more: {"id": i, "do": "strike", **{k: e[k] for k in ("at", "kind", "subject", "other")}, **more}
state = lambda ago, a, b, i="w1": {"id": i, "do": "state", "ago": ago, "subject": a, "other": b}
tales = lambda got, *kinds: [(e["at"], e["kind"], e["line"]) for e in got["events"] if e["kind"] in kinds]


class WhatIsRuled(unittest.TestCase):
    """Worked by the engine itself."""

    def setUp(self):
        world_history._last.clear()
        self.addCleanup(world_history._last.clear)

    def make(self, *rulings, seed=3, land=None, years=300, small=True):
        got = world_history.make(seed, years, small=small, land=land or land_of(8), rulings=list(rulings))
        self.assertEqual(got["faults"], 0)
        return got

    def fits(self, got):
        return [r["fits"] for r in got["ruled"]]

    def test_a_war_that_is_struck_is_gone_with_its_peace_and_comes_back(self):
        first = self.make()
        war, second = [e for e in first["events"] if e["kind"] == "war"][:2]
        over = next(e["at"] for e in first["events"] if e["kind"] == "peace" and e["at"] > war["at"])
        struck = self.make(strike(war))
        self.assertEqual(self.fits(struck), [True])
        in_it = lambda got: [e for e in got["events"] if war["at"] <= e["at"] <= over and e["about"] == "war"]
        self.assertTrue(in_it(first))
        self.assertEqual(in_it(struck), [])
        self.assertIn(second["at"], [e["at"] for e in struck["events"] if e["kind"] == "war"])
        before = lambda got: [e for e in got["events"] if e["at"] < war["at"]]
        self.assertEqual([e["line"] for e in before(struck)], [e["line"] for e in before(first)], "no year before it changes")
        self.assertEqual(self.make(), first, "taken back, and it is the first history again")
        both = self.make(strike(second, "b"), strike(war, "a"))
        self.assertEqual([(r["id"], r["fits"]) for r in both["ruled"]], [("b", True), ("a", True)], "in the order they came")
        self.assertEqual(tales(both, "peace", "war"), [])

    def test_what_can_be_struck_stays_away(self):
        kinds = set()
        for seed in (1, 2, 5):
            got = self.make(seed=seed)
            for e in got["events"]:
                if e["kind"] in kinds or not (e["kind"] in world_bridge.STRIKES or e["kind"].endswith(" ruined")):
                    continue
                kinds.add(e["kind"])
                new = self.make(strike(e), seed=seed)
                with self.subTest(seed=seed, line=e["line"]):
                    self.assertEqual(self.fits(new), [True])
                    self.assertEqual([x["line"] for x in new["events"] if x["at"] == e["at"] and x["kind"] == e["kind"] and (x["subject"], x["other"]) == (e["subject"], e["other"])], [])
        self.assertLessEqual({"war", "battle", "walls ruined", "failed harvest", "sickness"}, kinds)
        peace = next(e for e in got["events"] if e["kind"] == "peace")
        self.assertEqual(self.fits(self.make(strike(peace), seed=5)), [False], "a peace is struck with its war")

    def test_a_war_of_the_dms_own(self):
        plain = self.make()
        got = self.make(state(200, "f-1", "f-0"))
        (war,) = [e for e in got["events"] if e.get("stated")]
        self.assertEqual((war["at"], war["kind"], {war["subject"], war["other"]}, self.fits(got)), (700, "war", {"f-0", "f-1"}, [True]))
        self.assertRegex(war["line"], r"^(The 7 Banners went to war with Kesh|Kesh went to war with the 7 Banners)")
        self.assertTrue([e for e in got["events"] if e["kind"] == "peace" and 700 < e["at"] <= 705])
        self.assertEqual([e for e in plain["events"] if e["at"] < 700], [e for e in got["events"] if e["at"] < 700])
        self.assertNotIn("DM", json.dumps(got["events"]))
        free = self.make(state(150, "f-0", "r-06"))                # a place that nobody holds stands for itself
        self.assertEqual(self.fits(free), [True])

    def test_each_is_tried_again_and_none_is_lost_without_a_word(self):
        war = next(e for e in self.make()["events"] if e["kind"] == "war")
        rows = [strike(war), state(200, "f-0", "f-1"), strike({**war, "at": war["at"] + 1}, "s2"), state(1, "f-0", "f-2", "w2"), state(900, "f-0", "f-2", "w3"),
                state(200, "f-0", "f-9", "w4"), state(199, "f-0", "f-1", "w5"), strike({**war, "kind": "choice"}, "s3")]
        got = self.make(*rows)
        self.assertEqual(self.fits(got), [True, True] + [False] * 6)
        self.assertEqual([r["id"] for r in got["ruled"]], [r["id"] for r in rows])
        for r in got["ruled"][2:]:
            self.assertRegex(r["why"], r"^[A-Z].+\.$")
        # The regions changed: the one who was at war holds nothing any more.
        land = land_of(8)
        for p in land["places"]:
            p["power"] = None if p["power"] in (war["subject"], war["other"]) else p["power"]
        land["powers"] = [p for p in land["powers"] if p["id"] not in (war["subject"], war["other"])]
        self.assertEqual(self.fits(self.make(strike(war), land=land)), [False])

    def test_a_war_of_today_is_not_struck(self):
        land = at_war((0, 1, "war"))
        got = self.make(land=land)
        war = next(e for e in got["events"] if e.get("today"))
        new = self.make(strike(war), state(8, "f-0", "f-1"), land=land)
        self.assertEqual(self.fits(new), [False, False])
        for seed in (1, 3):                                # nor what it brought, and it says why
            e = next(e for e in self.make(land=land, seed=seed)["events"] if e["at"] >= 895 and (e["kind"].endswith(" ruined") or e["kind"] in world_bridge.FIGHTS))
            self.assertIn("a war that is on today", self.make(strike(e), land=land, seed=seed)["ruled"][0]["why"])
        self.assertEqual([self.fits(self.make(state(ago, "f-0", "f-1"), land=land, seed=1)) for ago in (18, 19)], [[False], [True]])
        self.assertEqual(new["events"], got["events"])

    def test_one_that_goes_against_another_says_so(self):
        war = next(e for e in self.make()["events"] if e["kind"] == "war")
        self.assertIn("Take that back first", self.make(strike(war), state(900 - war["at"], war["subject"], war["other"]))["ruled"][1]["why"])
        self.assertEqual(self.make(state(200, "f-0", "f-1"), state(200, "f-1", "f-0", "w2"))["ruled"][1]["why"], "You have said that already.")
        said = state(200, "f-0", "f-1")
        got = self.make(said, strike({"at": 700, "kind": "war", "subject": next(e["subject"] for e in self.make(said)["events"] if e.get("stated")),
                                      "other": next(e["other"] for e in self.make(said)["events"] if e.get("stated"))}))
        self.assertEqual(self.fits(got), [True, False])
        self.assertIn("Take that back instead", got["ruled"][1]["why"])

    def test_a_war_that_begins_as_the_last_one_ends_does_not_hide_its_battles(self):
        land = {"places": [{"id": f"r{i}", "name": f"R{i}", "size": "large", "terrain": "forest", "coast": True, "power": f"f{i}"} for i in range(3)],
                "powers": [{"id": f"f{i}", "name": f"F{i}"} for i in range(3)], "touch": [["r0", "r1", "land"], ["r1", "r2", "land"]]}
        rows = world_bridge.checked_rulings([state(59, "f0", "f1", "a"), state(58, "f1", "f2", "b"), state(57, "f0", "f1", "c")])
        got = world_bridge.work(1, 60, world_bridge.checked(land), rows)
        self.assertEqual(([r["fits"] for r in got["ruled"]], got["faults"]), ([True] * 3, 0))
        self.assertIn((2, "battle", "r1", "f0"), [(e["year"], e["kind"], e["subject"], e["other"]) for e in got["told"]])
        (peace,) = [e for e in got["told"] if e["kind"] == "peace" and e["year"] == 3 and {e["subject"], e["other"]} == {"f0", "f1"}]
        self.assertNotIn("never came to a battle", peace["line"])

    def test_what_is_refused(self):
        ok = strike({"at": 700, "kind": "war", "subject": "a", "other": "b"})
        for bad in ("x", [3], [{}], [{**ok, "do": "lift"}], [{**ok, "id": ""}], [{**ok, "at": "700"}], [{**ok, "at": True}], [{**ok, "at": -1}], [{**ok, "other": None}], [{**ok, "kind": "x" * 50}],
                    [ok, ok], [{**ok, "id": str(i)} for i in range(world_bridge.MOST_RULED + 1)], [{"id": "w", "do": "state", "subject": "a", "other": "b"}]):
            with self.assertRaises(world_history.Refused) as no:
                world_history.make(3, 300, land=land_of(4), rulings=bad)
            self.assertRegex(str(no.exception), r"^[A-Z].+\.$")

    def test_the_second_process_says_the_same(self):
        rows = [state(200, "f-0", "f-1")]
        here = self.make(*rows)
        world_history._last.clear()
        self.assertEqual(world_history.make(3, 300, small=True, land=land_of(8), rulings=rows, apart=True), here)

    def test_the_small_ones_that_are_left_out_are_named(self):
        all_, some = self.make(), self.make(small=False)
        self.assertEqual(all_["quiet"], [])
        key = lambda e: [e[k] for k in ("at", "kind", "subject", "other", "says")]
        self.assertEqual(sorted([*some["quiet"], *map(key, some["events"])]), sorted(map(key, all_["events"])))


class WhatIsOpened(unittest.TestCase):
    def setUp(self):
        world_history._last.clear()
        self.addCleanup(world_history._last.clear)

    def test_the_battle_told_is_the_one_of_its_line_in_ten_seeds(self):
        land, seen = world_bridge.checked(land_of(8)), 0
        names = sorted((x["name"] for x in land["places"] + land["powers"]), key=len, reverse=True)
        for seed in range(1, 11):
            book = {}
            run, rulings, teller = world_bridge.begin(land, seed, 900, book)
            run.to(900, rulings)
            began = time.perf_counter()
            told = teller.told([{**e, "mark": (e["subject"], e["other"])} for e in run.told()])
            world_bridge._battles(told, book, teller)
            self.assertLess(time.perf_counter() - began, 1)
            for raw, e in ((e, t) for t in told if t["kind"] == "battle" for e in run.events[t["year"]] if e["kind"] == "battle" and (e["subject"], e["other"]) == t["mark"]):
                seen += 1
                won = book[(raw["year"], *t_mark(raw))]["winner"]
                self.assertRegex(raw["line"], {0: "and had the field", 1: "and held the field", None: "neither had the field"}[won])
                text = " ".join(e["told"])
                self.assertLessEqual(len(e["told"]), world_bridge.TELL)
                self.assertNotRegex(text, r"Zq[prz]|None")
                if won is not None:                        # who broke at the end is the one who lost
                    attacker, holder = teller.name(raw["other"]), teller.name(teller.over[raw["subject"]]["token"])
                    end = next(line for line in reversed(e["told"]) if re.search(r"broke |cut down|apart", line))
                    loser = (holder, attacker)[won]
                    if " broke " in end and "broke right" not in end:
                        self.assertIn(loser[1:], end)
        self.assertGreater(seen, 15)
        self.assertTrue(names)

    def test_the_account_changes_no_history(self):
        land = world_bridge.checked(land_of(8))
        runs = [world_bridge.begin(land, 4, 900, book) for book in (None, {})]
        for run, rulings, _teller in runs:
            run.to(900, rulings)
        self.assertEqual(runs[0][0].chain[900], runs[1][0].chain[900])

    def test_every_region_has_its_town(self):
        got = world_history.make(3, 300, land=land_of(32))
        self.assertEqual(sorted(got["towns"]), sorted(p["id"] for p in land_of(32)["places"]))
        for town in got["towns"].values():
            self.assertTrue(town["quarters"])
            for s in [*town["quarters"], *([town["walls"]] if town["walls"] else [])]:
                self.assertEqual(s["since"] is None, s["condition"] == "whole")


t_mark = lambda e: (e["subject"], e["other"])


def use(body, **given):
    """Of core/history-use.js (u) and core/world-history.js (h), in node."""
    return node("const u = await import(app + '/core/history-use.js');\n" + body, **given)


def line(i, kind, subject, other="", year=690, text="Hale laid siege to Salt March.", **more):
    return {"id": i, "campaignId": "c", "kind": "event", "name": "", "shown": False, "year": year, "createdAt": "2026-12-20T10:00:00.000Z", "parts": [{"id": "pt", "text": text, "who": "party"}],
            "fromHistory": {"at": 700, "kind": kind, "subject": subject, "other": other, "seed": 7, "names": [], "line": text, "mine": True, "who": [x for x in (subject, other) if x], "says": "x",
                            "why": ["an old rivalry"], **more}}


ASKED = {"years": 300, "ends": 699, "seed": 7, "names": [], "rules": "r-1", "mine": True, "mark": "m1"}


class WhatItIsGoodFor(unittest.TestCase):
    CAMP = {"id": "c", "day": 3, "regions": [{"id": "r1", "name": "Salt March", "priceMod": 1}, {"id": "r2", "name": "Nine", "heldBy": "f1"}, {"id": "r3", "name": "Hale", "heldBy": "f2"}],
            "factions": [{"id": "f1", "name": "North"}, {"id": "f2", "name": "Rope"}], "worldHistory": {**ASKED, "land": {"places": {"r1": {"size": "tiny"}}}}}

    def test_on_which_regions_a_line_stands(self):
        pages = [line("a", "siege", "r1", "f2"), line("b", "war", "f1", "f2"), line("c", "siege", "gone"), {**line("d", "siege", "r1"), "fromHistory": {"subject": "r1"}}, {"id": "e", "parts": []}]
        self.assertEqual(use("return g.pages.map((p) => u.regionsIn(p, g.c));", pages=pages, c=self.CAMP), [["r1"], ["r2", "r3"], [], [], []])

    def test_a_price_and_a_tie_are_offered_and_taken_back(self):
        got = use("""
          const offers = (c) => g.pages.map((p) => u.offersIn(p, c));
          const { doOne, undoOne } = await import(app + '/core/moves.js');
          const c = structuredClone(g.c);
          const first = offers(c);
          const did = [first[0][0], first[1][0]].map((o) => doOne(c, o.e, 'tie-1'));
          const { landOf } = await import(app + '/core/world-land.js');
          const stands = landOf(c).stands.length;
          const then = structuredClone(c);
          did.forEach((e) => undoOne(c, e));
          return { first, then, back: c, stands, tied: u.offersIn(g.pages[1], then).length, done: u.offersIn(g.pages[0], { ...c, worldHistory: { ...c.worldHistory, did: [{ id: first[0][0].id, e: did[0] }] } }) };""",
                  pages=[line("a", "siege", "r1", "f2"), line("b", "war", "f1", "f2", year=420), line("c", "siege", "r1", "f2", year=420), line("d", "market raised", "r1")], c=self.CAMP)
        self.assertEqual([[o["e"]["k"] for o in row] for row in got["first"]], [["price"], ["tie"], [], []], "what was long ago moves no price")
        self.assertEqual(got["then"]["regions"][0]["priceMod"], 1.2)
        self.assertEqual([(t["to"]["id"], t["past"], t["shown"]) for t in got["then"]["factions"][0]["ties"]], [("f2", True, False)])
        self.assertEqual((got["stands"], got["tied"], got["done"]), (0, 0, []), "a tie out of the history does not go back into it")
        self.assertEqual(got["back"], self.CAMP)

    def test_a_tie_the_dm_writes_in_counts_again_and_is_made_once(self):
        got = use("""
          const { landOf } = await import(app + '/core/world-land.js');
          const { db, initDb, MemoryAdapter } = await import(app + '/core/db.js');
          const tie = (words) => landOf({ ...g.c, factions: [{ ...g.c.factions[0], ties: [{ id: 't', to: { kind: 'factions', id: 'f2' }, words, feeling: -1, past: true }] }, g.c.factions[1]] }).stands.map((s) => s.how);
          await initDb({ inject: new MemoryAdapter() });
          await db.put('campaigns', structuredClone(g.c));
          for (const p of g.pages) await u.doOffer(await db.get('campaigns', 'c'), p, u.offersIn(p, g.c)[0]);
          const c = await db.get('campaigns', 'c');
          return [tie('once fought a war with'), tie('at war with'), c.factions.flatMap((f) => f.ties || []).length, u.didOf(c).length];""",
                  pages=[line("a", "war", "f1", "f2"), line("b", "peace", "f1", "f2")], c=self.CAMP)
        self.assertEqual(got, [[], ["war"], 1, 1])

    def test_a_copy_of_the_campaign_offers_nothing_twice(self):
        got = use("""
          const f = await import(app + '/core/campaign-file.js');
          const { db, initDb, MemoryAdapter } = await import(app + '/core/db.js');
          await initDb({ inject: new MemoryAdapter() });
          await db.put('campaigns', g.c);
          await db.put('pages', g.page);
          await u.doOffer(g.c, g.page, u.offersIn(g.page, g.c)[0]);
          const file = f.readCampaignFile(JSON.stringify(await f.makeCampaignFile(db, 'c', '1')));
          await f.openCampaignFile(db, await f.planOpen(db, file, { copy: true }));
          const c = (await db.list('campaigns')).find((x) => x.id !== 'c');
          const page = (await db.list('pages')).find((p) => p.campaignId === c.id);
          return [page.id !== 'pg-a', u.didOf(c).length, u.offersIn(page, c).length];""", page=line("pg-a", "siege", "r1", "f2"), c={**self.CAMP, "name": "One"})
        self.assertEqual(got, [True, 1, 0])

    def test_what_is_kept_beside_what_was_asked(self):
        rows = [{"id": "ru-1", "do": "strike", "at": 700, "kind": "war", "subject": "f1", "other": "f2", "line": "x"}, {"id": "ru-2", "do": "state", "ago": 9, "subject": "f1", "other": "f2"}]
        bad = [None, {}, {**rows[0], "at": "7"}, {**rows[1], "other": ""}, {**rows[0], "do": "lift"}]
        got = use("""
          const c = { worldHistory: { land: { a: 1 }, rulings: [...g.bad, ...g.rows], did: [{ id: 'd', e: { id: 'r' } }] } };
          const read = h.ruledOf(c);
          h.remember(c, { seed: 1 });
          const kept = c.worldHistory;
          h.remember(c, { seed: 2 }, []);
          return [read, kept, c.worldHistory, h.toRule(read)];""", rows=rows, bad=bad)
        self.assertEqual(got, [rows, {"seed": 1, "land": {"a": 1}, "rulings": rows, "did": [{"id": "d", "e": {"id": "r"}}]}, {"seed": 2, "land": {"a": 1}, "did": [{"id": "d", "e": {"id": "r"}}]},
                               [{k: v for k, v in rows[0].items() if k != "line"}, rows[1]]])

    def test_a_kept_line_that_is_gone_is_known_from_one_that_is_left_out(self):
        pages = [line("here", "war", "f1", "f2"), line("gone", "siege", "r1", "f2"), line("small", "market raised", "r2"), line("other", "siege", "r1", "f2", seed=8), line("words", "war", "f1", "f2", says="y")]
        made = {"mine": True, "seed": 7, "names": [], "events": [{"at": 700, "kind": "war", "subject": "f1", "other": "f2", "says": "x"}], "quiet": [[700, "market raised", "r2", "", "x"]]}
        self.assertEqual(use("return h.goneFrom(g.pages, g.made).map((p) => p.id);", pages=pages, made=made), ["gone", "words"])

    def test_a_town_in_few_words(self):
        town = {"quarters": [{"name": "the old middle", "kind": "old middle", "bearing": "the middle", "condition": "whole", "since": None, "why": ""},
                             {"name": "the temple quarter", "kind": "temple", "bearing": "south", "condition": "in ruin", "since": 840, "why": "in the siege"},
                             {"name": "the market quarter", "kind": "market", "bearing": "east", "condition": "whole", "since": None, "why": ""}], "walls": None}
        got = use("""const e = (kind) => ({ kind }); return [u.townWords(g.town, (at) => at - 201), ...['temple ruined', 'market raised', 'war'].map((k) => [u.buildingIn(e(k)), u.placeIn(e(k), g.town, { name: 'Hale' }).name])];""", town=town)
        self.assertEqual(got, [["An old middle, and round it the temple quarter to the south and the market quarter to the east.", "It has no walls.", "In ruin: the temple (in ruin since year 639, in the siege)."],
                               ["temple", "The ruined temple of Hale"], ["market", "The chief town of Hale"], [None, "The chief town of Hale"]])


TOWN = {"quarters": [{"name": "the old middle", "kind": "old middle", "bearing": "the middle", "condition": "whole", "since": None, "why": ""},
                     {"name": "the temple quarter", "kind": "temple", "bearing": "south", "condition": "in ruin", "since": 840, "why": "in the siege"}], "walls": None}


class InTheBrowser(Screens):
    HERE = ".world-history-panel"

    def setUp(self):
        super().setUp()
        self.keep("campaigns", camp(*[dict(r) for r in REGIONS], factions=[{**f, "ties": []} for f in FACTIONS], worldHistory=ASKED))
        self.host()
        self.asked, self.unfit = [], set()

    def reply(self, route):
        body = json.loads(route.request.post_data)
        self.asked.append(body)
        e = lambda at, rank, kind, about, subject, text, other="", **more: {"at": at, "year": at - 900 + body["years"], "rank": rank, "kind": kind, "about": about, "subject": subject, "other": other, "secret": False,
                                                                          "line": text, "causes": ["a claim on land"], "who": [x for x in (subject, other) if x], "says": "x", **more}
        made = answer(body, more=[e(701, 2, "battle", "war", "r2", "The people of Salt March fought House: North at District 9 and won the field.", "r1", told=["At first light they met.", "House: North broke before noon."]),
                                  e(840, 2, "temple ruined", "realm", "r1", "The temple of Salt March fell into ruin in the siege."), e(898, 2, "siege", "war", "r1", "The Ropewalk laid siege to Salt March.", "f2")])
        ruled = body.get("rulings", [])
        gone = {(r["at"], r["kind"]) for r in ruled if r["do"] == "strike"}
        made["events"] = [x for x in made["events"] if (x["at"], x["kind"]) not in gone]
        made["events"] += [e(900 - r["ago"], 1, "war", "war", r["subject"], "A war of your own began.", r["other"], stated=True) for r in ruled if r["do"] == "state"]
        made["ruled"] = [{"id": r["id"], "fits": r["do"] not in self.unfit, "why": "It is not in the history of your regions as they are now." if r["do"] in self.unfit else ""} for r in ruled]
        route.fulfill(json={**made, "towns": {"r1": TOWN}, "quiet": []})

    def story_page(self):
        page = self.page(role="dm", last="kim", token=self.dm)
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.route("**/api/world/history", self.reply)
        page.goto(f"{self.base}/#dm-story")
        page.wait_for_selector(f"{self.HERE} [data-keep='worldhistory:keep:700:war:r1:f1'], {self.HERE} [data-keep='worldhistory:keep:720:sickness:r1:']")
        return page

    def key(self, page, name):
        return page.locator(f"{self.HERE} [data-keep='worldhistory:{name}']")

    history = lambda self: self.disk("campaigns", "c")["worldHistory"]
    pages = lambda self, kind: [p for p in self.get(f"/api/pages?kind={kind}", token=self.dm).body if p["campaignId"] == "c"]

    def test_kept_found_on_its_region_and_made_a_quest(self):
        page = self.story_page()
        self.key(page, "keep:898:siege:r1:f2").click()
        self.came(lambda: len(self.pages("event")), 1)
        (kept,) = self.pages("event")
        self.assertEqual(kept["fromHistory"]["why"], ["a claim on land"])
        page.evaluate("() => { location.hash = '#dm-screen/campaign/region/r1'; }")
        box = "[aria-label='From its history']"
        self.shows(page, "Year 697 The Ropewalk laid siege to Salt March.", box)
        self.shows(page, "Because: a claim on land.", box)
        page.get_by_role("button", name="Make a quest of it").click()
        self.shows(page, "Its quest", box)
        (quest,) = self.pages("quest")
        self.assertEqual((quest["state"], quest["regionId"], quest["shown"], {p["who"] for p in quest["parts"]}), ("rumour", "r1", False, {"dm"}))
        self.assertIn("Because: a claim on land.", quest["parts"][0]["text"])
        # What the DM adds for themself is not told with it.
        self.keep("pages", {**kept, "parts": [*kept["parts"], {"id": "own", "text": "Vex opened the gate.", "who": "dm"}]})
        page.reload()
        self.shows(page, "Vex opened the gate.", box)
        # A rumour: The Ropewalk is not known to the players, so it asks.
        page.evaluate("() => { window.asked = []; window.yes = false; window.confirm = (said) => { window.asked.push(said); return window.yes; }; }")
        page.get_by_role("button", name="Tell it as a rumour").click()
        self.assertIn("The Ropewalk", page.evaluate("() => window.asked[0]"))
        self.assertEqual(self.story("rumour_heard"), [])
        page.evaluate("() => { window.yes = true; }")
        page.get_by_role("button", name="Tell it as a rumour").click()
        self.shows(page, "The players heard it", box)
        self.assertEqual([e["payload"]["what"] for e in self.story("rumour_heard")], ["The Ropewalk laid siege to Salt March."])
        # A price is an offer, with its Undo, in a list of its own.
        self.assertEqual(self.disk("campaigns", "c")["regions"][0]["priceMod"], 1)
        page.get_by_role("button", name="Raise prices in Salt March by 20%").click()
        self.shows(page, "Prices in Salt March went up by 20%.", box)
        self.came(lambda: self.disk("campaigns", "c")["regions"][0]["priceMod"], 1.2)
        page.goto(f"{self.base}/#dm-story")
        self.shows(page, "What your kept lines changed", self.HERE)
        page.locator(f"{self.HERE} [data-did] button").click()
        self.came(lambda: (self.disk("campaigns", "c")["regions"][0]["priceMod"], "did" in self.history()), (1, False))
        self.until(page, "(s) => !document.querySelector(s).innerText.includes('What your kept lines changed')", self.HERE)
        self.assertEqual(page.crashed, [])

    def test_a_player_has_no_cause_seed_or_subject_of_it(self):
        self.keep("pages", {**line("pg-1", "siege", "r1", "f2"), "shown": True})
        self.keep("campaigns", {**self.disk("campaigns", "c"), "worldHistory": {**ASKED, "rulings": [{"id": "ru-1", "do": "state", "ago": 9, "subject": "f1", "other": "f2"}],
                                                                              "did": [{"id": "price:pg-1", "page": "pg-1", "line": "secret line", "day": 1, "e": {"k": "price", "id": "r1", "by": .2}}]}})
        kim = self.seat("Kim", claim="kim")
        raw = json.dumps([self.get(path, token=kim).body for path in ("/api/pages", "/api/pages/pg-1", "/api/pages?kind=event", "/api/campaigns", "/api/campaigns/c")])
        self.assertIn("Hale laid siege to Salt March.", raw)
        for word in ("fromHistory", "an old rivalry", "ru-1", "secret line", "worldHistory", "r1:"):
            self.assertNotIn(word, raw)

    def test_struck_stated_and_taken_back(self):
        page = self.story_page()
        war = "700:war:r1:f1"
        self.key(page, f"keep:{war}").click()
        self.came(lambda: len(self.pages("event")), 1)
        self.key(page, f"open:{war}").click()
        self.key(page, f"strike:{war}").click()
        self.shows(page, "What you ruled", self.HERE)
        self.shows(page, "It never happened: Salt March went to war with House: North.", self.HERE)
        self.assertEqual(self.key(page, f"keep:{war}").count(), 0)
        self.shows(page, "Kept, and not in this history any more", self.HERE)
        (rule,) = self.history()["rulings"]
        self.assertEqual({k: rule[k] for k in ("do", "at", "kind", "subject", "other")}, {"do": "strike", "at": 700, "kind": "war", "subject": "r1", "other": "f1"})
        self.assertEqual(self.asked[-1]["rulings"], [{k: v for k, v in rule.items() if k != "line"}])
        self.assertEqual(len(self.pages("event")), 1, "what was kept is not changed")
        # One of their own.
        self.key(page, "state").click()
        self.key(page, "state:add").click()
        self.assertEqual(len(self.history()["rulings"]), 1)
        self.key(page, "state:one").select_option("f1")
        self.key(page, "state:two").select_option("f2")
        self.key(page, "state:year").fill("500")
        self.key(page, "state:add").click()
        self.shows(page, "It happened: war between House: North and The Ropewalk.", self.HERE)
        self.shows(page, "A war of your own began.", self.HERE)
        self.assertIn("Year 500", page.inner_text(f"{self.HERE} [data-ruling]:last-child"))
        self.assertEqual(self.history()["rulings"][1]["ago"], 199)
        self.assertEqual([self.key(page, f"state:{k}").input_value() for k in ("one", "two", "year")], ["", "", ""])
        self.assertEqual(page.locator(f"{self.HERE} [data-ruling]").count(), 2)
        # It is there after a reload. When the map has changed since, what no longer fits says so, and stays.
        page.close()
        self.unfit = {"strike"}
        page = self.story_page()
        self.shows(page, "One of these no longer fits", self.HERE)
        self.shows(page, "It no longer fits, so it does nothing now.", self.HERE)
        self.assertEqual(len(self.history()["rulings"]), 2)
        # A new one that does not fit is not saved, and the history stays.
        said = page.inner_text(self.HERE)
        self.key(page, "open:720:sickness:r1:").click()
        self.key(page, "strike:720:sickness:r1:").click()
        self.until(page, "() => document.querySelector('#toast').innerText.includes('not in the history')")
        self.assertEqual(len(self.history()["rulings"]), 2)
        self.assertIn("A sickness came to Salt March.", page.inner_text(self.HERE))
        self.assertIn("A sickness came to Salt March.", said)
        self.unfit = set()
        for _ in range(2):
            page.locator(f"{self.HERE} [data-ruling] button").first.click()
            page.wait_for_function("(s) => !document.querySelector(s).innerText.includes('Working')", arg=self.HERE)
        self.came(lambda: "rulings" in self.history(), False)
        self.assertEqual(self.key(page, f"keep:{war}").inner_text(), "Kept")
        # Another screen made another one since: nothing is ruled on the old, and the new one comes.
        self.assertEqual(self.put("/api/campaigns/c", {**self.disk("campaigns", "c"), "worldHistory": {**ASKED, "seed": 8, "ends": 650}}, token=self.dm).status, 200)
        page.wait_for_timeout(600)
        self.key(page, f"open:{war}").click()
        self.key(page, f"strike:{war}").click()
        page.wait_for_function("(s) => document.querySelector(s).innerText.includes('to 650')", arg=self.HERE)
        self.assertEqual((self.history()["seed"], "rulings" in self.history(), self.asked[-1]["seed"]), (8, False, 8))
        self.assertEqual(page.crashed, [])

    def test_a_battle_and_a_ruin_are_saved_and_never_written_over(self):
        page = self.story_page()
        fight = "701:battle:r2:r1"
        self.key(page, f"open:{fight}").click()
        self.shows(page, "At first light they met. House: North broke before noon.", self.HERE)
        self.key(page, f"led:{fight}:0").fill("Captain Orrel")
        self.key(page, f"save:{fight}").click()
        self.shows(page, "Open it in the World book", self.HERE)
        (told,) = [p for p in self.pages("lore") if p["name"].startswith("The battle of")]
        self.assertEqual((told["name"], told["shown"], told["regionId"]), ("The battle of District 9, year 500", False, "r2"))
        self.assertIn("Captain Orrel led the people of Salt March.", told["parts"][0]["text"])
        ruin = "840:temple ruined:r1:"
        self.key(page, f"open:{ruin}").click()
        self.assertEqual(self.key(page, f"save:{fight}").count(), 0, "one is open at a time")
        self.shows(page, "In ruin: the temple (in ruin since year 639, in the siege).", self.HERE)
        self.key(page, f"save:{ruin}").click()
        self.shows(page, "Open it in the World book", self.HERE)
        (place,) = [p for p in self.pages("place") if p["name"] == "The ruined temple of Salt March"]
        self.assertEqual((place["shown"], place["regionId"]), (False, "r1"))
        self.assertIn("Year 639. The temple of Salt March fell into ruin in the siege.", place["parts"][0]["text"])
        # It has a living map, as every place has, also while a book is played that it is not in.
        self.keep("pages", {"id": "pg-book", "campaignId": "c", "kind": "lore", "name": "The book", "adventure": True, "parts": [{"id": "x", "text": "x", "who": "dm"}]})
        self.keep("pages", {"id": "pg-one", "campaignId": "c", "kind": "lore", "name": "The gate", "within": "pg-book", "order": 1, "parts": [{"id": "x", "text": "x", "who": "dm"}]})
        page.evaluate("() => { location.hash = '#dm-screen/out'; }")
        page.click("[data-keep='maproom:world']")
        page.wait_for_selector(".map-room .lm-stage")
        page.select_option("[data-keep='mr:which']", place["id"])
        self.until(page, "(id) => document.querySelector(\"[data-keep='mr:which']\").value === id && document.querySelector('.map-room .lm-stage')", place["id"])
        # With the DM's own words in it, it is left alone.
        self.keep("pages", {**place, "parts": [{"id": "pt", "text": "Mine.", "who": "dm"}]})
        page.close()
        page = self.story_page()
        self.key(page, f"open:{ruin}").click()
        self.key(page, f"save:{ruin}").click()
        self.until(page, "() => document.querySelector('#toast').innerText.includes('Nothing was written over it')")
        self.assertEqual(self.disk("pages", place["id"])["parts"][0]["text"], "Mine.")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
