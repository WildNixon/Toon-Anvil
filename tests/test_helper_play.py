"""The helper in play and after a session (core/play-works.js, modes/dm/after.js, rows of modes/dm/helper-offers.js).

With a stand-in for the services: what fits a talk, a fight, the road and the
evening after; what of the campaign goes out with each; that an answer can only
name what the app gave it; and that nothing is changed before the DM keeps it.
"""
from __future__ import annotations

import datetime
import json
import os
import shutil
import unittest
from pathlib import Path
from unittest import mock

import tests.test_helper_card as card
import tests.test_scene_screens as scenes
import tests.test_words as words
from tests._harness import LiveServer, connectors
from tests.test_helpers_rungs import Rungs
from tests.test_screen import Bell
from tests.test_words import CAMPAIGN

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

SHOTS = os.environ.get("SHOTS")
DRAFT = ".helper-draft"
JOBS = ("small_things", "foe_turn", "foe_turn_own", "three_ways", "three_ways_book", "what_changed")
STAT = {"id": "goblin-warrior", "name": "Goblin Warrior",
        "actions": [{"name": "Scimitar", "text": "_Melee Attack Roll:_ +4, reach 5 ft."}, {"name": "Shortbow", "text": "_Ranged Attack Roll:_ +4"}, {"name": "Mud Breath (Recharge 5-6)", "text": "DC 11"}],
        "bonusActions": [{"name": "Nimble Escape", "text": "Disengage or Hide."}]}
SAW = [{"id": "p", "kind": "pc", "side": "ally", "name": "Kim Ironhand", "characterId": "kim", "hp": 5, "hpMax": 28, "conditions": ["Prone", "Moon-sick"]},
       {"id": "g", "kind": "monster", "side": "enemy", "name": "Snag", "monsterId": "goblin-warrior", "hp": 4, "hpMax": 10, "conditions": [], "recharge": [{"name": "Mud Breath", "ready": False}]},
       {"id": "h", "kind": "monster", "side": "enemy", "name": "Old Rook", "monsterId": "goblin-warrior", "hp": 10, "hpMax": 10, "conditions": []}]
CLOCKS = [{"id": "ck1", "label": "The tide mill floods", "size": 6, "filled": 2}, {"id": "ck2", "label": "The debt is due", "size": 4, "filled": 4}]
QUEST = {"id": "q-1", "kind": "quest", "name": "The missing oar", "state": "open", "campaignId": "c", "createdAt": "2026-01-01T00:00:00Z",
         "parts": [], "steps": [{"id": "s1", "text": "Ask at the boathouse", "done": True}, {"id": "s2", "text": "Follow the wet rope", "done": False}]}


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Answers(unittest.TestCase):
    """What is asked and what an answer is worth, with no page and no model."""

    def js(self, body, **more):
        given = "".join(f"const {k} = {json.dumps(v)};" for k, v in {"stat": STAT, "saw": SAW, "clocks": CLOCKS, "quest": QUEST, **more}.items())
        return card.Numbers.js(self, "core/play-works.js", given + body)

    def test_the_foe_is_the_one_whose_turn_it_is_or_the_next(self):
        got = self.js("""const at = (turn, all = saw, started = true) => m.foeNext({ started, turn, combatants: all })?.id || null;
          return [at(0), at(1), at(2), at(2, saw.map((c) => (c.id === 'h' ? { ...c, hp: 0 } : c))), at(0, saw.slice(0, 1)), at(0, saw, false)];""")
        self.assertEqual(got, ["g", "g", "h", "g", None, None])

    def test_no_name_and_no_made_up_condition_goes_out(self):
        got = self.js("""const a = m.foeAsk(saw[1], stat, { combatants: saw, round: 2, known: ['Prone'], classOf: () => 'Fighter' }); return { all: a.system + a.prompt, p: a.prompt, acts: a.acts.map((x) => x.name) };""")
        for name in ("Kim", "Snag", "Rook", "Moon-sick"):
            self.assertNotIn(name, got["all"])
        self.assertIn("hero A, a Fighter: nearly down, prone", got["p"])
        self.assertIn("friend A: unhurt", got["p"])
        self.assertEqual(got["acts"], ["Scimitar", "Shortbow", "Nimble Escape"], "a breath that is not back is not there to pick")

    def test_it_picks_among_the_real_actions_by_number(self):
        got = self.js("""const a = m.foeAsk(saw[1], stat, { combatants: saw, known: [] }); const said = (x) => m.foePicked(typeof x === 'string' ? x : JSON.stringify(x), a);
          const good = said({ pick: 2, why: 'Hero A is nearly down, and friend A holds the door.' });
          const plain = said({ pick: 1, why: 'It gives its friend a chance to run, and it hates the hero a little.' }).why;
          return { plain, act: good.act.name, why: good.why, fence: said('```json\\n{"pick": 1, "why": "It is close."}\\n```').act.name,
            bad: [{ pick: 4, why: 'x' }, { pick: 0, why: 'x' }, { pick: '1', why: 'x' }, { pick: 1 }, { pick: 1, why: 'It hits for 9.' }, { pick: 1, why: 'x'.repeat(300) }, 'Scimitar', ''].map(said) };""")
        self.assertEqual((got["act"], got["why"], got["fence"]), ("Shortbow", "Kim Ironhand is nearly down, and Old Rook holds the door.", "Scimitar"))
        self.assertEqual(got["plain"], "It gives its friend a chance to run, and it hates the hero a little.", "only a letter is somebody")
        self.assertEqual(got["bad"], [None] * 8)

    def test_only_the_free_rules_word_for_word_are_free(self):
        got = self.js("""const own = { ...stat, custom: true }; const changed = { ...stat, actions: [{ name: 'Scimitar', text: 'The heir of Vell strikes.' }] };
          return [m.isFree(stat, [stat]), m.isFree(own, [own]), m.isFree(changed, [stat]), m.isFree({ ...stat, id: 'other' }, [stat]), m.isFree(own, [stat])];""")
        self.assertEqual(got, [True, False, False, False, False])

    def test_the_scene_goes_only_where_it_may(self):
        got = self.js("""const p = pages.find((x) => x.id === 'cellar'); const a = m.waysAsk('They burn the stairs'), b = m.waysAsk('They burn the stairs', { page: p, level: 2 });
          return { a: a.system + a.prompt, b: b.prompt, name: p.name, ways: m.waysFrom(JSON.stringify({ ways: ['1. The smoke drives them up.', 'The smoke drives them up.', 4, 'No', '**The cook** opens the hatch.', 'The fire goes out by itself.', 'A fourth way on.'] })), none: m.waysFrom('Sure!') };""")
        self.assertNotIn(got["name"], got["a"])
        self.assertIn(got["name"], got["b"])
        self.assertEqual(got["ways"], ["The smoke drives them up.", "The cook opens the hatch.", "The fire goes out by itself."])
        self.assertEqual(got["none"], [])

    def test_what_changed_can_only_name_what_the_app_gave(self):
        got = self.js("""const ids = m.changeable({ record: 'They met Orla on the quay.', people: [{ id: 'orla', name: 'Orla Venn' }, { id: 'x', name: 'Bram Holt' }], clocks, quests: [quest] });
          const say = (all) => m.changesFrom(JSON.stringify({ changes: all }), ids, 'They pay 50 gp.');
          return { ids: [...ids].map(([k, x]) => [k, x.kind, x.id]), prompt: m.changedAsk('They met Orla on the quay.', ids).prompt,
            good: say([{ id: 'p1', how: 'knows', text: 'The bell was sold.' }, { id: 'P1', how: 'warmer', text: '' }, { id: 'c1', how: 'moved', text: 'The rain went on.' }, { id: 'q1s1', how: 'done', text: 'They found it.' }]).map((x) => [x.kind, x.id, x.how]),
            bad: say([{ id: 'p9', how: 'knows', text: 'A thing.' }, { id: 'orla', how: 'knows', text: 'A thing.' }, { id: 'c1', how: 'done', text: 'x' }, { id: 'p1', how: 'dead', text: 'x' }, { id: 'p1', how: 'knows', text: '' }, { id: 'c1', how: 'moved', text: 'The DC is 19.' }, null, 'p1']),
            twice: say([{ id: 'c1', how: 'moved', text: 'a' }, { id: 'c1', how: 'moved', text: 'b' }, { id: 'p1', how: 'warmer', text: 'a' }, { id: 'p1', how: 'colder', text: 'b' }]).length,
            cased: say([{ id: 'c1', how: 'moved', text: 'a' }, { id: 'C1', how: 'moved', text: 'b' }, { id: 'p1', how: 'warmer', text: 'a' }, { id: ' P1', how: 'colder', text: 'b' }]).map((x) => x.how),
            price: say([{ id: 'p1', how: 'knows', text: 'The party owes her 50 gp.' }, { id: 'p1', how: 'knows', text: 'The party owes her 60 gp.' }]).map((x) => x.text), nothing: say([]), none: m.changesFrom('Nothing much.', ids) };""")
        self.assertEqual(got["ids"], [["p1", "person", "orla"], ["c1", "clock", "ck1"], ["q1", "quest", "q-1"], ["q1s1", "step", "q-1"]], "nobody who is not in the record, no full clock, no step that is done")
        self.assertNotIn("Bram", got["prompt"])
        self.assertEqual(got["good"], [["person", "orla", "knows"], ["person", "orla", "warmer"], ["clock", "ck1", "moved"], ["step", "q-1", "done"]])
        self.assertEqual((got["bad"], got["twice"], got["none"], got["nothing"]), (None, 2, None, []), "all of it thrown away is not the same as nothing changed")
        self.assertEqual(got["cased"], ["moved", "warmer"], "one clock moves once, however its id is written")
        self.assertEqual(got["price"], ["The party owes her 50 gp."], "a price that stands in the record may be said again")

    def test_what_to_prepare_next_is_the_apps_own_sum(self):
        got = self.js("""return m.nextUp({ scene: { name: 'The cellar' }, open: 2, drafts: 1, fight: 'Too hard.', today: 3,
            clocks: [{ id: 'a', label: 'The flood', size: 4, filled: 3 }, { id: 'b', label: 'The debt', size: 4, filled: 1, dueDay: 5 }, { id: 'z', label: 'Far', size: 8, filled: 1 }], quests: [quest, { ...quest, id: 'q-2', name: 'Find the heir', steps: [] }], met: [{ name: 'Orla' }] })
          .concat(m.nextUp({})).map((x) => `${x.step}: ${x.text}`);""")
        self.assertEqual(got, ["start: Begin at The cellar: 2 open things to fill and 1 draft to look at.", "monsters: The fight in The cellar: Too hard.",
                               "scenes: The flood strikes at its next step. Know what happens then.", "scenes: The debt strikes in 2 days. Know what happens then.",
                               "scenes: The missing oar: next is Follow the wet rope.",
                               "scenes: Find the heir is open, and no next step is written down. What comes next?", "people: Orla met the party. What do they want next?"])

    def test_the_app_has_every_small_thing_itself(self):
        got = card.Numbers.js(self, "modes/dm/generators.js", "const t = %s; return ['name', 'inn', 'rumour', 'sign', 'war', 'taunt', 'last'].map((k) => [m.small(t, k, 's1'), m.small(t, k, 's1') === m.small(t, k, 's1')]);"
                              % (card.APP / "data/dm-tables.json").read_text(encoding="utf-8"))
        self.assertTrue(all(len(text) > 8 and same and "undefined" not in text for text, same in got), got)


class WhatMayLeave(Rungs, LiveServer):
    """The server has the last word, whatever a page sends."""

    def llm(self, job, token=None, **more):
        body = {"capability": job, "prompt": "THE KIND: a sign", **more}
        if token:
            return self.request("POST", "/api/llm", body, token=token)
        return self.press(body)

    def test_the_catalogue_has_them(self):
        caps = {c["id"]: c for c in connectors.catalogue()["capabilities"]}
        self.assertEqual({j: (caps[j]["contentClass"], caps[j].get("book", False)) for j in JOBS},
                         {"small_things": ("none", False), "foe_turn": ("none", False), "foe_turn_own": ("user", True), "three_ways": ("none", False), "three_ways_book": ("user", True), "what_changed": ("user", False)})
        self.assertTrue(all(caps[j]["forSeat"] == "dm" and caps[j]["status"] == "built" for j in JOBS))

    def test_the_dms_own_words_wait_for_their_switch(self):
        self.give("anthropic")
        for job in ("foe_turn_own", "three_ways_book", "what_changed"):
            self.assertIsNone(self.will(job).get("service"), job)
        self.assertEqual(self.keys({"booksAway": True}).status, 200)
        self.assertEqual({j: self.will(j).get("service") is not None for j in ("foe_turn_own", "three_ways_book", "what_changed")},
                         {"foe_turn_own": True, "three_ways_book": True, "what_changed": False}, "books are not the record of an evening")
        for switch in ({"booksAway": False}, {"recapAway": True}):
            self.assertEqual(self.keys(switch).status, 200)
        self.assertIsNone(self.will("what_changed").get("service"), "with the switch on somebody has still to be chosen for it")
        self.assertIsNone(self.will("foe_turn_own").get("service"))
        self.assertEqual(self.keys({"job": "what_changed", "service": "anthropic", "model": self.will("dm_ask")["model"]}).status, 200)
        self.assertEqual(self.will("what_changed")["service"], "anthropic")
        self.assertEqual(self.keys({"recapAway": False}).status, 200)
        self.assertIsNone(self.will("what_changed").get("service"), "off again lets the choice go")

    def test_a_player_gets_none_of_it(self):
        self.give("anthropic")
        out = self.post("/api/table/open", {"name": "DM"}).body
        self.keep_hero()
        kim = self.post("/api/table/join", {"code": out["code"], "name": "Kim"}).body["token"]
        for job in JOBS:
            res = self.llm(job, token=kim)
            self.assertIn(res.status, (401, 403), job)
        self.assertEqual(self.models(), [])

    def keep_hero(self):
        self.sandbox.write_record("characters", "kim", {"id": "kim", "name": "Kim Ironhand"})


class Desk(Rungs, Bell):
    token = None
    # Its ways to look and press, without its tests.
    offers, sent, log_line = card.Card.offers, card.Card.sent, card.Card.log_line

    def session(self, page=None):
        dm = self.post("/api/table/open", {"name": "DM", "campaignId": "c"}).body["token"]
        self.post("/api/table/start", {}, token=dm)
        self.token = dm
        return dm

    def model(self, page, answer, only=None, away=None):
        """Like local(), with an answer for each job, and `only` the jobs a model here can do. `away`: a paid service, or an Ollama elsewhere."""
        self.asked = []
        deal = away or card.HERE

        def llm(r):
            self.asked.append(r.request.post_data_json)
            said = answer(self.asked[-1])
            r.fulfill(json={"ok": True, "provider": deal["service"], "text": said if isinstance(said, str) else json.dumps(said), **({"spend": {"cents": deal["cents"]}} if away else {})})

        def said(r):
            got = self.get(r.request.url.split(str(self.port))[1], token=self.token).body
            got["providers"]["ollama"]["configured"] = not away
            for c in got["capabilities"]:
                if c["kind"] == "llm":
                    got["willDo"][c["id"]] = deal if (only is None or c["id"] in only) and (not away or away.get("away") or c.get("contentClass") == "none") else {}
            r.fulfill(json=got)
        page.route("**/api/llm", llm)
        page.route("**/api/providers*", said)
        page.reload()
        page.wait_for_selector(".helper-do:enabled")

    def at(self, tab, scene="ch1", size=(1366, 900), token=None):
        page = self.open("dm-screen", role="dm", token=token)
        page.set_viewport_size({"width": size[0], "height": size[1]})
        page.wait_for_selector(".helper")
        page.select_option("[data-keep='scr:scene']", scene)
        self.tab(page, tab)
        return page

    def fight(self, stat=None, turn=1, token=None):
        foes = [{**c, "conditions": [], "recharge": []} for c in SAW[1:]]
        if stat:
            self.keep("custom-monsters", stat)
            foes = [{**c, "monsterId": stat["id"]} for c in foes]
        now = {"id": "current", "name": "F", "started": True, "fightId": "f-9", "round": 1, "turn": turn, "edit": 3, "by": "x",
               "combatants": [{**SAW[0], "ac": 15, "init": 18, "conditions": []}, {**foes[0], "init": 12, "ac": 15}, {**foes[1], "init": 9, "ac": 15}]}
        self.assertEqual(self.request("PUT", "/api/encounters/current", now, token=token).status, 200)

    def picture(self, page, name):
        if SHOTS:
            page.wait_for_timeout(400)
            page.screenshot(path=str(Path(SHOTS) / f"h4-{name}.png"))


class InPlay(Desk):
    def test_on_the_road(self):
        token = self.session()
        page = self.at("Out", token=token)
        self.model(page, lambda b: {"ways": ["The ferryman saw them.", "The rope gives way.", "A bell rings under the water."]} if b["capability"] == "three_ways" else "The Patient Oar, a shop with no door")
        self.tab(page, "Out")
        page.wait_for_selector("[data-offer='small'] .helper-do:enabled")
        self.assertEqual(self.offers(page)[0], "npc")
        self.assertIn("small", self.offers(page))
        self.assertNotIn("ways", self.offers(page), "what takes longer is a press away")
        self.assertIn("Somebody they meet here", page.inner_text("[data-offer='npc']"))
        # One press for each kind, with a flavour or without.
        page.click("[data-keep='helper:do:small']")
        page.fill("[data-keep='helper:small']", "by the sea")
        self.picture(page, "road-small")
        page.click("[data-keep='helper:kind:sign']")
        page.wait_for_selector(DRAFT)
        ask, = self.asked
        self.assertEqual((ask["capability"], "FLAVOUR: by the sea" in ask["prompt"], "shop sign" in ask["prompt"]), ("small_things", True, True))
        self.assertNotIn("Bell", ask["prompt"] + ask["system"], "nothing of the book")
        self.assertIn("A shop sign", page.inner_text(DRAFT))
        page.locator(DRAFT).press("r")
        self.came(lambda: len(self.asked), 2)
        self.assertIn("shop sign", self.asked[1]["prompt"], "another one is of the same kind")
        self.until(page, "() => document.querySelector('.helper-draft:not([aria-busy])') && !document.querySelector('[data-keep^=\"draft:another\"]').disabled")
        page.locator(DRAFT).press("Enter")
        self.came(lambda: [x["text"] for x in self.disk("pages", "ch1").get("run", {}).get("lines", [])], ["The Patient Oar, a shop with no door"])
        # The app's own list, with no model.
        page.click("[data-keep='helper:own:rumour']")
        self.shows(page, "The app rolled this", DRAFT)
        self.assertEqual(len(self.asked), 2)
        page.locator(DRAFT).press("Escape")
        # Three ways on, behind More.
        page.click("[data-keep='helper:more']")
        page.click("[data-keep='helper:do:ways']")
        page.fill("[data-keep='helper:ways']", "They sank the ferry")
        page.press("[data-keep='helper:ways']", "Enter")
        self.until(page, "() => document.querySelectorAll('.helper-draft').length === 3")
        self.picture(page, "road-ways")
        self.assertEqual(self.asked[2]["form"], "ways")
        self.assertEqual(page.locator("[data-keep^='draft:another']").count(), 0)
        page.locator(DRAFT).nth(1).get_by_role("button", name="Throw away").click()
        self.until(page, "() => document.querySelectorAll('.helper-draft').length === 2")
        self.assertEqual(len(self.disk("pages", "ch1")["run"]["lines"]), 1)
        page.locator(DRAFT).first.get_by_role("button", name="Keep").click()
        self.came(lambda: [(x["kind"], x["when"], x["text"]) for x in self.disk("pages", "ch1")["run"]["lines"][1:]], [("if", "They sank the ferry", "The ferryman saw them.")])
        self.assertEqual(page.crashed, [])

    def test_a_service_gets_the_typed_words_and_no_scene(self):
        token = self.session()
        page = self.at("Out", token=token)
        self.model(page, lambda b: {"ways": ["The ferryman saw them."]}, away={"service": "anthropic", "label": "Anthropic", "model": "m", "name": "m", "cents": 0.1, "paid": True, "rung": "steady"})
        self.tab(page, "Out")
        page.click("[data-keep='helper:more']")
        page.wait_for_selector("[data-offer='ways'] .helper-do:enabled")
        self.assertIn("Sends only what you type", page.inner_text("[data-offer='ways']"))
        self.assertIn("It takes longer", page.inner_text("[data-offer='ways']"))
        page.click("[data-keep='helper:do:ways']")
        page.fill("[data-keep='helper:ways']", "They sank the ferry")
        page.press("[data-keep='helper:ways']", "Enter")
        page.wait_for_selector(DRAFT)
        scene = self.disk("pages", "ch1")["name"]
        self.assertNotIn(scene, self.asked[0]["prompt"] + self.asked[0]["system"])
        self.assertEqual(page.crashed, [])

    def test_a_foe_of_the_free_rules(self):
        token = self.session()
        self.fight(token=token)
        page = self.at("Combat", token=token)
        self.model(page, lambda b: {"pick": 2, "why": "Hero A is far off and nearly down."} if b["capability"] == "foe_turn" else "Not one step more!")
        self.tab(page, "Combat")
        page.wait_for_selector("[data-offer='foe'] .helper-do:enabled")
        self.assertEqual(self.offers(page), ["foe", "rule", "cry"])
        self.picture(page, "fight")
        page.set_viewport_size({"width": 1366, "height": 700})
        self.until(page, "() => [...document.querySelectorAll('.helper-offer')].filter((n) => n.offsetParent).length === 2")
        self.picture(page, "fight-low")
        page.set_viewport_size({"width": 1366, "height": 900})
        page.click("[data-keep='helper:do:foe']")
        page.wait_for_selector(DRAFT)
        ask, = self.asked
        self.assertEqual((ask["capability"], ask["form"]), ("foe_turn", "foe"))
        self.assertNotRegex(ask["prompt"], "Kim|Snag|Rook")
        self.assertIn("Shortbow: Kim Ironhand is far off and nearly down.", page.inner_text(DRAFT))
        self.picture(page, "fight-foe")
        page.locator(DRAFT).get_by_role("button", name="Keep").click()
        self.came(lambda: (self.disk("encounters", "current").get("notes") or {}).get("lines"), ["Do next: Shortbow: Kim Ironhand is far off and nearly down."])
        # The players' copy of the fight has no notes.
        out = self.get("/api/table", token=token).body
        kim = self.post("/api/table/join", {"code": out["code"], "name": "Kim", "characterId": "kim"}).body["token"]
        theirs = self.get("/api/encounters/current", token=kim)
        self.assertEqual(theirs.status, 200)
        self.assertNotIn("Do next", theirs.raw if isinstance(theirs.raw, str) else json.dumps(theirs.body))
        # A cry has the kind of the foe, and no name of the campaign.
        page.click("[data-keep='helper:do:cry']")
        page.click("[data-keep='helper:kind:war']")
        self.came(lambda: len(self.asked), 2)
        self.assertIn("WHO SAYS IT: Goblin Warrior", self.asked[1]["prompt"])
        self.assertNotIn("Snag", self.asked[1]["prompt"])
        self.assertEqual(page.crashed, [])

    def test_kept_before_the_turn_it_waits_for_it(self):
        token = self.session()
        self.fight(turn=0, token=token)
        page = self.at("Combat", token=token)
        self.model(page, lambda b: {"pick": 1, "why": "It is close."})
        self.tab(page, "Combat")
        page.click("[data-keep='helper:do:foe']")
        page.wait_for_selector(DRAFT)
        page.locator(DRAFT).get_by_role("button", name="Keep").click()
        self.came(lambda: (self.disk("encounters", "current").get("notes") or {}).get("next"), {"g": "Do next: Scimitar: It is close."})
        page.locator("button:has-text('Next turn'):visible").first.click()
        self.shows(page, "Do next: Scimitar: It is close.", ".turn-notes")
        page.locator("button:has-text('Next turn'):visible").first.click()
        self.until(page, "() => !document.querySelector('.turn-notes')")
        self.assertEqual(page.crashed, [])

    def test_back_keeps_what_was_kept(self):
        token = self.session()
        self.fight(turn=0, token=token)
        page = self.at("Combat", token=token)
        self.model(page, lambda b: {"pick": 1, "why": "It is close."})
        self.tab(page, "Combat")
        page.click("[data-keep='helper:do:foe']")
        page.wait_for_selector(DRAFT)
        page.locator(DRAFT).get_by_role("button", name="Keep").click()
        line = "Do next: Scimitar: It is close."
        notes = lambda: self.disk("encounters", "current").get("notes") or {}  # noqa: E731
        self.came(lambda: notes().get("next"), {"g": line})
        go = lambda words: page.locator(f"button:has-text('{words}'):visible").first.click()  # noqa: E731
        go("Next turn")
        self.shows(page, line, ".turn-notes")
        # Too early: it waits again, and stands there again when the turn comes.
        go("Back")
        self.came(lambda: (self.disk("encounters", "current")["turn"], notes().get("next"), notes().get("lines")), (0, {"g": line}, []))
        go("Next turn")
        self.shows(page, line, ".turn-notes")
        # Past it and back: it is that turn again.
        go("Next turn")
        self.until(page, "() => !document.querySelector('.turn-notes')")
        go("Back")
        self.shows(page, line, ".turn-notes")
        # Also when this page has forgotten the steps it took.
        self.came(lambda: (self.disk("encounters", "current")["turn"], notes().get("lines")), (1, [line]))
        page.reload()
        self.shows(page, line, ".turn-notes")
        go("Back")
        self.came(lambda: (self.disk("encounters", "current")["turn"], notes().get("next")), (0, {"g": line}))
        self.assertEqual(page.crashed, [])

    def test_kept_while_another_window_saves_it_is_still_there(self):
        token = self.session()
        self.fight(token=token)
        page = self.at("Combat", token=token)
        self.model(page, lambda b: {"pick": 1, "why": "It is close."})
        self.tab(page, "Combat")
        page.click("[data-keep='helper:do:foe']")
        page.wait_for_selector(DRAFT)
        first = []

        def other(route):
            # The other window is in between: its hit is saved before this one reaches the server.
            if route.request.method == "PUT" and not first:
                now = self.disk("encounters", "current")
                now["combatants"][1]["hp"] = 1
                first.append(self.request("PUT", "/api/encounters/current", {**now, "edit": now["edit"] + 1, "by": "other"}, token=token).status)
            route.continue_()
        page.route("**/api/encounters/current*", other)
        page.locator(DRAFT).get_by_role("button", name="Keep").click()
        self.came(lambda: (self.disk("encounters", "current").get("notes") or {}).get("lines"), ["Do next: Scimitar: It is close."])
        self.assertEqual(first, [200])
        self.assertEqual(self.disk("encounters", "current")["combatants"][1]["hp"], 1)
        self.shows(page, "Do next: Scimitar: It is close.", ".turn-notes")
        self.assertEqual(page.crashed, [])

    def test_a_foe_of_the_dms_own_goes_to_nobody_without_the_switch(self):
        token = self.session()
        self.fight(stat={**STAT, "id": "mudling", "name": "Mudling"}, token=token)
        page = self.at("Combat", token=token)
        paid = {"service": "anthropic", "label": "Anthropic", "model": "m", "name": "m", "cents": 0.1, "paid": True, "rung": "quick"}
        self.model(page, lambda b: "x", away=paid)
        self.tab(page, "Combat")
        page.wait_for_selector("[data-offer='cry']")
        self.assertFalse({"foe", "foe-own"} & set(self.offers(page)))
        page.unroute("**/api/llm")
        page.unroute("**/api/providers*")
        self.model(page, lambda b: {"pick": 1, "why": "It is close."})
        self.tab(page, "Combat")
        page.wait_for_selector("[data-offer='foe-own'] .helper-do:enabled")
        self.assertIn("Nothing leaves this computer", page.inner_text("[data-offer='foe-own']"))
        page.click("[data-keep='helper:do:foe-own']")
        page.wait_for_selector(DRAFT)
        self.assertEqual(self.asked[0]["capability"], "foe_turn_own")

    def test_an_answer_that_names_no_action_is_thrown_away(self):
        token = self.session()
        self.fight(token=token)
        page = self.at("Combat", token=token)
        self.model(page, lambda b: {"pick": 9, "why": "It casts a spell."})
        self.tab(page, "Combat")
        page.click("[data-keep='helper:do:foe']")
        self.shows(page, "It named no action this foe has", ".helper")
        self.assertEqual(page.locator(DRAFT).count(), 0)

    def test_without_a_service_the_small_things_are_the_apps_own(self):
        token = self.session()
        page = self.at("Out", token=token)
        self.assertEqual(page.locator(".helper-do").count(), 0)
        page.click("[data-keep='helper:lists']")
        page.click("[data-keep='helper:own:sign']")
        self.shows(page, "The app rolled this", DRAFT)
        page.locator(DRAFT).get_by_role("button", name="Keep").click()
        self.came(lambda: len(self.disk("pages", "ch1").get("run", {}).get("lines", [])), 1)
        self.assertEqual(page.crashed, [])


class InATalk(card.InATalk):
    test_the_line_goes_into_the_talk = None      # that one is in its own file

    def test_one_offer_fits_the_talk(self):
        dm = self.opened()
        self.total(dm, 18)
        dm.wait_for_selector("[data-talk-cue]")
        dm.evaluate("() => { location.hash = 'dm-screen/talk'; }")
        dm.wait_for_selector("[data-offer='cue'] button:enabled")
        self.assertIn(" says next", dm.inner_text("[data-offer='cue']"))
        self.assertEqual(dm.locator("[data-offer='npc']").count(), 0, "one offer for what a person says")
        if SHOTS:
            dm.set_viewport_size({"width": 1366, "height": 900})
            dm.screenshot(path=str(Path(SHOTS) / "h4-talk.png"))
        # A mind that changed moves the talk that is still on, one step, and no lasting regard.
        was = self.scene()["interest"]
        said = dm.evaluate("""async () => { const a = await import('/modes/dm/after.js'); const x = { kind: 'person', id: 'npc-old-tom', name: 'Old Tom', how: 'warmer', text: '' };
          const S = { people: [{ id: 'npc-old-tom', name: 'Old Tom' }], pages: [], campaign: {} }; const before = a.says(x, S); await a.keepChange(x, S); return before; }""")
        self.assertIn("Interest one step up", said)
        self.came(lambda: self.scene()["interest"], was + 1)
        self.assertEqual(self.disk("npcs", "npc-old-tom").get("disposition", 0), scenes.OLD_TOM.get("disposition", 0))
        # Nobody here can say it: then somebody new is offered, and the talk goes to no service.
        for name, fake in (("_reachable_all", lambda urls, **_k: {u: False for u in urls}), ("key_for", lambda name: "x" * 60 if name == connectors.KEYS["anthropic"] else None)):
            now = mock.patch.object(connectors, name, fake)
            now.start()
            self.addCleanup(now.stop)
        dm.reload()
        dm.wait_for_selector("[data-offer='npc'] button")
        self.assertEqual(dm.locator("[data-offer='cue']").count(), 0)
        self.assertEqual(dm.crashed, [])


class After(Desk):
    def setUp(self):
        super().setUp()
        self.keep("campaigns", {**CAMPAIGN, "clocks": CLOCKS})
        self.keep("pages", QUEST)
        ago = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=2)
        at = lambda m: (ago + datetime.timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%S.000Z")  # noqa: E731
        base = {"campaignId": "c", "characterId": "kim", "visibility": "party"}
        for n, (kind, load) in enumerate((("session_start", {}), ("npc_met", {"name": "Orla Venn"}), ("promise_made", {"to": "Orla Venn", "what": "Bring the oar back"}))):
            self.log_line({**base, "id": f"e{n}", "ts": at(n), "type": kind, "payload": load})

    CHANGES = {"changes": [{"id": "p1", "how": "knows", "text": "The party has the oar."}, {"id": "p1", "how": "warmer", "text": "They were kind to her."}, {"id": "c1", "how": "moved", "text": "It rained all night."},
                           {"id": "q1s1", "how": "done", "text": "They followed it."}, {"id": "c7", "how": "moved", "text": "Nobody knows this one."}]}

    def test_what_changed_is_kept_line_by_line(self):
        page = self.at("Campaign")
        self.model(page, lambda b: self.CHANGES)
        self.tab(page, "Campaign")
        page.wait_for_selector("[data-offer='changed'] .helper-do:enabled")
        self.assertEqual(self.offers(page)[:2], ["changed", "next"])
        self.picture(page, "after")
        page.click("[data-keep='helper:do:changed']")
        self.until(page, "() => document.querySelectorAll('.helper-draft').length === 4")
        self.picture(page, "after-changed")
        self.assertIn("Orla Venn", self.asked[0]["prompt"])
        self.assertIn("from 2 to 3 of 6", page.inner_text(".helper-drafts"))
        same = lambda: (self.disk("campaigns", "c")["clocks"][0]["filled"], self.disk("npcs", "orla").get("disposition"), self.disk("npcs", "orla")["notes"], self.disk("pages", "q-1")["steps"][1]["done"])  # noqa: E731
        self.assertEqual(same(), (2, 0, ["She sold the bell."], False), "nothing before Keep")
        keep = lambda n: page.locator(DRAFT).nth(n).get_by_role("button", name="Keep").click()  # noqa: E731
        keep(2)
        self.came(lambda: same()[0], 3)
        self.until(page, "() => document.querySelectorAll('.helper-draft').length === 3")
        keep(1)
        self.came(lambda: same()[1], 1)
        self.until(page, "() => document.querySelectorAll('.helper-draft').length === 2")
        keep(0)
        self.came(lambda: same()[2], ["She sold the bell.", "Knows now: The party has the oar."])
        self.until(page, "() => document.querySelectorAll('.helper-draft').length === 1")
        keep(0)
        self.came(lambda: same()[3], True)
        self.assertEqual(self.disk("campaigns", "c")["clocks"][1]["filled"], 4)
        self.assertEqual(page.crashed, [])

    def say(self, n, kind, load):
        ts = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=60 - n)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        self.log_line({"campaignId": "c", "characterId": "kim", "visibility": "party", "id": f"m{n}", "ts": ts, "type": kind, "payload": load})

    def test_the_evening_is_read_as_it_is_at_the_press(self):
        page = self.at("Campaign")
        self.model(page, lambda b: {"changes": []})
        self.tab(page, "Campaign")
        page.wait_for_selector("[data-offer='changed'] .helper-do:enabled")
        # The same evening goes on, and nobody draws the card again.
        self.say(1, "promise_made", {"to": "Orla Venn", "what": "Mend the green lamp"})
        page.click("[data-keep='helper:do:changed']")
        self.came(lambda: len(self.asked), 1)
        self.assertIn("Mend the green lamp", self.asked[0]["prompt"])
        self.shows(page, "It found nothing that changed", ".helper")
        # Another evening, and the DM comes back from another screen.
        self.say(2, "session_start", {})
        self.say(3, "npc_met", {"name": "Orla Venn", "where": "the salt gate"})
        page.evaluate("() => { location.hash = 'settings'; }")
        self.until(page, "() => !document.querySelector('.helper')")
        page.evaluate("() => { location.hash = 'dm-screen'; }")
        page.wait_for_selector(".helper")
        self.tab(page, "Campaign")
        self.shows(page, "What changed in session 2", "[data-offer='changed']")
        page.click("[data-keep='helper:do:changed']")
        self.came(lambda: len(self.asked), 2)
        self.assertIn("the salt gate", self.asked[1]["prompt"])
        self.assertNotIn("Mend the green lamp.", self.asked[1]["prompt"].split("**Still open.**")[0], "the evening before is not in it")
        self.assertEqual(page.crashed, [])

    def test_a_long_evening_is_read_to_its_end(self):
        self.keep("npcs", {"id": "zed", "name": "Zedrick Moor", "campaignId": "c", "shown": False, "notes": [], "disposition": 0})
        for n in range(18):
            self.say(n, "npc_met", {"name": f"Walkon{n} Pell"})
        self.say(20, "npc_met", {"name": "Zedrick Moor"})
        page = self.at("Campaign")
        self.model(page, lambda b: {"changes": []})
        self.tab(page, "Campaign")
        page.click("[data-keep='helper:do:changed']")
        self.came(lambda: len(self.asked), 1)
        record, lists = self.asked[0]["prompt"].split("PEOPLE\n")
        self.assertIn("met Zedrick Moor", record)
        self.assertIn("Zedrick Moor", lists)
        self.assertNotIn("more things", record)
        # One that is too long loses its start, and says so.
        for n in range(21, 59):
            self.say(n, "promise_made", {"to": "Orla Venn", "what": f"Errand {n} " + "salt and rope " * 30})
        for n in range(40):
            self.say(59 + n / 100, "promise_made", {"to": "Orla Venn", "what": f"Late errand {n} " + "salt and rope " * 30})
        self.say(59.9, "npc_met", {"name": "Zedrick Moor", "where": "the last boat"})
        self.shows(page, "It found nothing that changed", ".helper")
        page.click("[data-keep='helper:more']")
        page.click("[data-keep='helper:do:changed']")
        self.came(lambda: len(self.asked), 2)
        self.assertIn("The start of this evening is left out", self.asked[1]["prompt"])
        self.assertIn("the last boat", self.asked[1]["prompt"])
        self.assertEqual(page.crashed, [])

    def test_a_line_that_is_so_already_cannot_be_kept(self):
        page = self.at("Campaign")
        self.model(page, lambda b: {"changes": [{"id": "c1", "how": "moved", "text": "It rained."}]})
        self.tab(page, "Campaign")
        page.click("[data-keep='helper:do:changed']")
        page.wait_for_selector(DRAFT)
        self.keep("campaigns", {**self.disk("campaigns", "c"), "clocks": [{**CLOCKS[0], "filled": 6}]})
        page.reload()
        page.wait_for_selector(DRAFT)
        self.assertIn("not there any more, or it is so already", page.inner_text(DRAFT))
        page.locator(DRAFT).get_by_role("button", name="Keep").click()
        self.told(page, "not there any more") if page.evaluate("() => Boolean(window.said)") else page.wait_for_timeout(300)
        self.assertEqual(page.locator(DRAFT).count(), 1)
        self.assertEqual(self.disk("campaigns", "c")["clocks"][0]["filled"], 6)

    def test_what_to_prepare_next_needs_no_model(self):
        page = self.at("Main")
        page.wait_for_selector("[data-offer='next'] .helper-do")
        self.assertIn("No model is asked", page.inner_text("[data-offer='next']"))
        page.click("[data-keep='helper:do:next']")
        self.tab(page, "Campaign")
        page.wait_for_selector(DRAFT)
        said = page.inner_text(DRAFT)
        for part in ("The app worked this out", "Follow the wet rope", "Orla Venn met the party", "Bring the oar back"):
            self.assertIn(part, said)
        self.picture(page, "after-next")
        self.assertEqual(list((self.sandbox.data / "preps").glob("*.json")) if (self.sandbox.data / "preps").exists() else [], [])
        page.locator(DRAFT).get_by_role("button", name="Keep").click()
        def lines():
            all_ = list((self.sandbox.data / "preps").glob("*.json"))
            return len(json.loads(all_[0].read_text(encoding="utf-8"))["lines"]) if all_ else 0
        self.until(page, "() => !document.querySelector('.helper-draft')")
        n = lines()
        self.assertGreaterEqual(n, 4)
        # Once more: the same lines are not put there twice.
        self.tab(page, "Main")
        page.click("[data-keep='helper:do:next']")
        self.tab(page, "Campaign")
        page.locator(DRAFT).get_by_role("button", name="Keep").click()
        self.until(page, "() => !document.querySelector('.helper-draft')")
        self.assertEqual(lines(), n)
        self.assertEqual(self.sent(), [])
        self.assertEqual(page.crashed, [])

    def test_the_record_is_read_before_it_goes_to_a_service(self):
        self.give("anthropic")
        self.keys({"recapAway": True})
        self.assertEqual(self.keys({"job": "what_changed", "service": "anthropic", "model": self.will("dm_ask")["model"]}).status, 200)
        page = self.at("Campaign")
        page.wait_for_selector("[data-offer='changed'] .helper-do:enabled")
        self.assertIn("You read it first", page.inner_text("[data-offer='changed']"))
        for more in ("clocks", "quests", "steps"):
            self.assertIn(more, page.inner_text("[data-offer='changed']"), "the names of these go out too")
        page.click("[data-keep='helper:do:changed']")
        page.wait_for_selector(".helper-read")
        self.assertIn("Orla Venn", page.inner_text(".helper-read blockquote"))
        self.picture(page, "after-read")
        page.get_by_role("button", name="Do not send").click()
        self.until(page, "() => !document.querySelector('.helper-read')")
        self.assertEqual(self.sent(), [])

    def test_the_record_is_read_before_it_goes_to_another_computer(self):
        """An Ollama elsewhere is free, and is not here."""
        page = self.at("Campaign")
        self.model(page, lambda b: {"changes": []}, away={"service": "ollama", "label": "Ollama", "model": "small:1b", "name": "small:1b", "cents": 0, "paid": False, "away": True})
        self.tab(page, "Campaign")
        page.wait_for_selector("[data-offer='changed'] .helper-do:enabled")
        self.assertIn("Your Ollama on another computer, free", page.inner_text("[data-offer='changed']"))
        page.click("[data-keep='helper:do:changed']")
        page.wait_for_selector(".helper-read")
        self.assertIn("These words go to Ollama (small:1b), on another computer. It is free.", page.inner_text(".helper-read"))
        self.assertIn("Orla Venn", page.inner_text(".helper-read blockquote"))
        page.get_by_role("button", name="Do not send").click()
        self.until(page, "() => !document.querySelector('.helper-read')")
        self.assertEqual(self.asked, [])


if __name__ == "__main__":
    unittest.main()
