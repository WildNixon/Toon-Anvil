"""A failed save puts the spell on whoever failed, an attack with a save inside
asks for it, and a save that is made again at the end of a turn is asked for and
ends what it was against (PU-27, FIGHT-A1).

The rules in node, what a phone is sent, then the DM's desk with a phone beside it.
"""
from __future__ import annotations

import json
import unittest

import tests.test_words as words
from tests._harness import ROOT, table
from tests.doors import hero_page, spell_card
from tests.test_asks import wizard
from tests.test_items import NODE, ask
from tests.test_v37_fight import FALLS, FIGHT, HIGH, KIM, LOW, Table, shoot

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

READ = """
const f = await import(app + 'core/fight.js'); const m = await import(app + 'core/foemagic.js');
const all = async (file, key) => { const x = await read('compendium/' + file + '.json'); return x[key] || x; };
const [monsters, spells] = [await all('monsters', 'monsters'), await all('spells', 'spells')];
const acts = (name) => f.readActions(monsters.find((x) => x.name === name));
const act = (name, what) => acts(name).find((a) => a.name === what);
const end = (e) => e && `${e.at} ${e.whose} ${e.turns}`;
const puts = (p) => p && [p.names.join(' '), end(p.ends), p.again ? (p.again.next ? puts(p.again.next) : 'ends it') : null];
"""


@unittest.skipUnless(NODE, "node is needed to ask the shipped modules")
class WhatTheWordsSay(unittest.TestCase):
    def test_an_attack_with_a_save_inside(self):
        got = ask(READ + """
const then = (name, what) => { const t = act(name, what).then; return t && [t.ability, t.dc, puts(t.puts)]; };
const old = f.saveInside('Melee Weapon Attack: +4 to hit, reach 5 ft., one target. Hit: 4 (1d4 + 2) piercing damage, and the target must make a DC 11 Constitution saving throw, taking 9 (2d8) poison damage on a failed save, or half as much damage on a successful one.');
console.log(JSON.stringify({ ghoul: then('Ghoul', 'Claw'), cock: then('Cockatrice', 'Petrifying Bite'), pit: then('Pit Fiend', 'Bite'), pitHit: act('Pit Fiend', 'Bite').parts,
  wolf: then('Werewolf', 'Bite'), otyugh: then('Otyugh', 'Bite') || null, ogre: acts('Ogre').some((a) => a.then), old }));""")
        self.assertEqual(got["ghoul"], ["con", 10, ["Paralyzed", "end self 1", None]])
        self.assertEqual(got["cock"], ["con", 11, ["Restrained", "end self 1", ["Petrified", None, None]]])
        self.assertEqual((got["pit"], got["pitHit"]), (["con", 21, ["Poisoned", "end self 10", "ends it"]], [{"dice": "3d6+8", "type": "piercing"}]))
        self.assertEqual((got["wolf"], got["otyugh"], got["ogre"]), (["con", 12, None], None, False))
        self.assertEqual(got["old"], {"ability": "con", "dc": 11, "parts": [{"dice": "2d8", "type": "poison"}], "half": True, "puts": None})

    def test_a_save_that_is_made_again(self):
        got = ask(READ + """
const spell = (id) => puts(m.spellPuts(spells.find((s) => s.id === id)));
console.log(JSON.stringify({ quasit: puts(acts('Quasit').find((a) => a.name === 'Scare').puts), gorgon: puts(act('Gorgon', 'Petrifying Breath').puts),
  hold: spell('hold-person'), sleep: spell('sleep'), stone: spell('flesh-to-stone')?.[2] || null, plague: spell('contagion')?.[2] || null, charm: spell('charm-person')[2] }));""")
        self.assertEqual(got, {"quasit": ["Frightened", "end self 10", "ends it"], "gorgon": ["Restrained", "end self 1", ["Petrified", None, None]],
                               "hold": ["Paralyzed", "end self 10", "ends it"], "sleep": ["Incapacitated", "end self 1", ["Unconscious", "end self 10", None]],
                               "stone": None, "plague": None, "charm": None})

    def test_when_it_is_due(self):
        got = ask(READ + """
const again = (id, next = null) => ({ id, label: 'Scare', ability: 'wis', dc: 10, next });
const t = (id, on, more) => ({ id, on, name: 'Frightened', at: 'end', whose: on, turns: 9, cond: true, ...more });
const fight = { timers: [t('t1', 'a', { again: again('s1') }), t('t2', 'a', { name: 'Prone', again: again('s1') }), t('t3', 'b', { again: again('s1') }), t('t4', 'a', { again: again('s2', { names: ['Petrified'] }) }), t('t5', 'a')] };
const short = (list) => list.map((x) => [x.id, x.timers, Boolean(x.next)]);
console.log(JSON.stringify([short(f.savesDueAgain(fight, 'a')), short(f.savesDueAgain(fight, 'a', [fight.timers[3]])), short(f.savesDueAgain(fight, 'c')), short(f.savesDueAgain({}, 'a'))]));""")
        self.assertEqual(got, [[["s1|a", ["t1", "t2"], False]], [["s2|a", ["t4"], True], ["s1|a", ["t1", "t2"], False]], [], []])

    def test_every_marked_spell_is_all_or_nothing(self):
        """`onFail` in effects.json says that a failed save is the effect. It needs a save the app
        asks for, and nothing its caster still has to pick."""
        read = lambda name: json.loads((ROOT / "app/data" / name).read_text(encoding="utf-8"))         # noqa: E731
        effects, numbers = read("effects.json")["effects"], read("spell-mechanics.json")["mechanics"]
        marked = {k: v for k, v in effects.items() if v.get("onFail")}
        for key, spec in marked.items():
            with self.subTest(key):
                self.assertTrue(numbers[spec["spell"]].get("save"))
                self.assertTrue(spec.get("harm"))
                self.assertFalse({"choices", "amount", "self", "hidden"} & set(spec))
        for key in ("hold-person", "charm-person", "fear", "bane", "slow", "banishment"):
            self.assertIn(key, marked)
        # A hit gives these, or the caster picks, or walking into it does.
        for key in ("guiding-bolt", "blindness-deafness", "hunter-s-mark", "spirit-guardians"):
            self.assertNotIn(key, marked)


class WhatAPhoneIsSent(unittest.TestCase):
    def test_the_dc_of_a_save_made_again_is_the_dms(self):
        timer = {**FIGHT["timers"][0], "again": {"id": "s1", "label": "Scare", "ability": "wis", "dc": 10, "next": None}}
        out = table.redact_encounter({**FIGHT, "timers": [timer], "notes": {"again": [{"dc": 10}]},
                                      "call": {**FIGHT["call"], "lays": {"key": "bane"}, "again": {"id": "s1|c1"}}}, KIM)
        self.assertEqual(out["timers"], [FIGHT["timers"][0]])
        self.assertNotIn("notes", out)
        self.assertFalse({"lays", "again"} & set(out["call"]))


class TheDesk(Table):
    def of(self, name):
        return next(c for c in self.shared()["combatants"] if c["name"] == name)

    def conds(self, name):
        return self.of(name)["conditions"]

    def laid(self, name):
        return [e["name"] for e in (self.shared().get("effects") or {}).get(self.of(name)["id"], []) if not e.get("over")]

    def up(self, dm, who):
        for _ in range(6):
            if f"{who}'s turn" in dm.inner_text(".fight-now"):
                return
            self.press(dm, "Next turn")
            dm.wait_for_timeout(200)
        self.fail(f"{who} never came up")

    def only(self, dm, who):
        """This one saves, and nobody else."""
        ticked = dm.locator(".call-form [aria-label='Who makes the save'] [aria-pressed='true']")
        while ticked.count():
            ticked.first.click()
        dm.click(f".call-who button:text-is('{who}')")

    def done(self, dm):
        dm.locator(".call-open button.act:text-matches('^(Apply|Done)')").click()
        dm.wait_for_selector(".call-open", state="detached")

    def test_a_players_spell_is_put_on_who_fails_and_ends_with_the_save(self):
        self.keep("characters", wizard(spells={"known": [], "prepared": ["hold-person"]}))
        dm = self.desk()
        dm.evaluate(FALLS, LOW)
        self.fight(dm, ("Bandit", 1), ("Ogre", 1))
        kim = self.open("sheet", token=self.kim)
        kim.set_viewport_size({"width": 360, "height": 640})
        hero_page(kim, "spells")
        spell_card(kim, "Hold Person")
        kim.click(".action-sheet .f-ways button:has-text('Level 3')")
        kim.click(".action-sheet .f-main")
        kim.wait_for_selector(".give-who")
        shoot(kim, "leave-it")
        self.press(kim, "Leave it to the save", ".action-sheet")
        kim.wait_for_selector(".give-who", state="detached")
        self.shows(dm, "Kim Ironhand cast Hold Person: WIS save DC 14", ".cast-call")
        self.press(dm, "Ask for the save")
        tick = dm.locator(".call-form label:has-text('Whoever fails has Hold Person from Kim Ironhand: Paralyzed') input")
        self.assertTrue(tick.is_checked())
        shoot(dm, "lays-form", ".call-form")
        dm.click(".call-form button:text-is('Ask 2')")
        self.shows(dm, "Hold Person on a failure", ".call-open")
        self.assertIn("Hold Person is only for a humanoid, and does nothing to Ogre", dm.inner_text(".call-open li:has-text('Ogre')"))
        self.assertNotIn("only for", dm.inner_text(".call-open li:has-text('Bandit')"))
        self.done(dm)
        self.came(lambda: self.laid("Bandit"), ["Hold Person"])
        self.assertEqual((self.laid("Ogre"), self.conds("Ogre")), ([], []))
        self.assertIn("Paralyzed", self.line(dm, "Bandit").inner_text())
        self.came(lambda: self.disk("characters", "kim").get("toGive") or [], [])
        dm.wait_for_timeout(300)
        self.assertEqual(dm.locator(".cast-owed").count(), 0)
        # Its turn ends: the save again, against the DC of the caster's sheet. Left for a round, it is still one.
        self.up(dm, "Bandit")
        self.assertEqual(dm.locator(".again-call").count(), 0)
        self.press(dm, "Next turn")
        self.shows(dm, "Bandit saves again against Hold Person: WIS save DC 14", ".again-call")
        self.press(dm, "Next turn")
        self.up(dm, "Bandit")
        self.press(dm, "Next turn")
        self.shows(dm, "Ogre's turn", ".fight-now")
        self.assertEqual(dm.locator(".again-call").count(), 1)
        shoot(dm, "again", ".again-call")
        dm.reload()
        self.shows(dm, "Bandit saves again", ".again-call")
        dm.evaluate(FALLS, LOW)
        self.press(dm, "Ask for the save", ".again-call")
        self.done(dm)
        self.assertEqual(self.laid("Bandit"), ["Hold Person"])
        self.assertEqual(dm.locator(".again-call").count(), 0)
        self.up(dm, "Bandit")
        self.press(dm, "Next turn")
        dm.evaluate(FALLS, HIGH)
        self.press(dm, "Ask for the save", ".again-call")
        self.shows(dm, "Hold Person is over for who makes it", ".call-open")
        self.done(dm)
        self.came(lambda: self.laid("Bandit"), [])
        self.assertNotIn("Paralyzed", self.line(dm, "Bandit").inner_text())
        self.assertEqual(dm.crashed + kim.crashed, [])

    def test_the_question_goes_away_when_the_dm_has_done_it(self):
        self.keep("characters", wizard(spells={"known": [], "prepared": ["hold-person"]}))
        dm = self.desk()
        dm.evaluate(FALLS, LOW)
        self.fight(dm, ("Bandit", 1))
        kim = self.open("sheet", token=self.kim)
        kim.set_viewport_size({"width": 360, "height": 640})
        hero_page(kim, "spells")
        spell_card(kim, "Hold Person")
        kim.click(".action-sheet .f-ways button:has-text('Level 2')")
        kim.click(".action-sheet .f-main")
        kim.wait_for_selector(".give-who")
        self.press(dm, "Ask for the save")
        dm.click(".call-form button:text-is('Ask 1')")
        self.done(dm)
        self.came(lambda: self.laid("Bandit"), ["Hold Person"])
        kim.wait_for_selector(".give-who", state="detached")
        self.assertEqual(self.disk("characters", "kim")["concentration"], "Hold Person")
        self.assertEqual(kim.crashed, [])

    def test_a_condition_picked_by_hand_is_the_only_one(self):
        self.keep("characters", wizard(concentration="Hold Person", concentrationId="h-1"))
        dm = self.desk()
        dm.evaluate(FALLS, LOW)
        self.fight(dm, ("Bandit", 1))
        self.assertEqual(self.post("/api/events", {"id": "e-1", "type": "spell_cast", "characterId": "kim", "ts": "2099-01-01T00:00:00.000Z",
            "payload": {"spell": "Hold Person", "level": 2, "act": "act-0001", "ask": {"spellId": "hold-person", "save": "wis", "dc": 13, "half": False, "damage": [], "targets": 1}}},
            token=self.kim).status // 100, 2)
        self.press(dm, "Ask for the save")
        dm.select_option("[data-keep^='call:cond:']", "Prone")
        self.assertFalse(dm.locator("[data-keep^='call:lays']").is_checked())
        dm.click(".call-form button:text-is('Ask 1')")
        self.done(dm)
        self.came(lambda: self.conds("Bandit"), ["Prone"])
        self.assertEqual(self.laid("Bandit"), [])

    def held(self, *foes, damage=(), act="act-0001"):
        """Kim holds Hold Person, the DM asked for its save, and nobody applied it yet."""
        self.keep("characters", wizard(concentration="Hold Person", concentrationId="h-1", toGive=[{"act": "act-0001", "name": "Hold Person", "key": "hold-person", "held": "h-1"}]))
        dm = self.desk()
        dm.evaluate(FALLS, LOW)
        self.fight(dm, *(foes or [("Bandit", 1)]))
        self.assertEqual(self.post("/api/events", {"id": "e-1", "type": "spell_cast", "characterId": "kim", "ts": "2099-01-01T00:00:00.000Z",
            "payload": {"spell": "Hold Person", "level": 2, "act": act, "ask": {"spellId": "hold-person", "save": "wis", "dc": 13, "half": False, "damage": [], "targets": 1}}},
            token=self.kim).status // 100, 2)
        self.press(dm, "Ask for the save")
        if damage:
            dm.fill("[data-keep^='call:damage']", *damage)
        return dm

    def test_a_cast_with_an_odd_name_hurts_all_the_same(self):
        """What a phone writes in the log is no reason for a save that cannot be applied."""
        dm = self.held(damage=("4",), act="x")
        dm.click(".call-form button:text-is('Ask 1')")
        self.done(dm)
        self.came(lambda: self.of("Bandit")["hpMax"] - self.of("Bandit")["hp"], 4)
        self.assertEqual(dm.crashed, [])

    def test_the_phone_gave_it_while_the_blow_was_under_way(self):
        """It is there once, and nobody is told that it is not."""
        dm = self.held(damage=("4",))
        dm.click(".call-who button:text-is('Ann Ashdown')")
        dm.click(".call-form button:text-is('Ask 2')")
        dm.click(".call-open button[aria-label='Ann Ashdown failed']")
        gave = []

        def go(route):
            if not gave:
                gave.append(self.post("/api/give", {"act": "act-0001", "do": "give", "key": "hold-person", "by": "kim", "level": 2,
                                                    "to": [{"row": self.of("Bandit")["id"]}]}, token=self.kim).status)
            return route.fallback()
        dm.route("**/api/land", go)
        dm.evaluate("""() => { window.toasts = []; new MutationObserver(() => window.toasts.push(document.querySelector('#toast')?.innerText || ''))
          .observe(document.body, { subtree: true, childList: true, characterData: true }); }""")
        self.done(dm)
        self.assertEqual(gave, [200])
        self.came(lambda: self.laid("Bandit"), ["Hold Person"])
        self.came(lambda: self.of("Bandit")["hpMax"] - self.of("Bandit")["hp"], 4)
        dm.wait_for_timeout(300)
        self.assertNotIn("was not put on", " ".join(dm.evaluate("() => window.toasts")))
        self.assertEqual(dm.crashed, [])

    def test_another_window_of_the_dm_gave_it_to_a_hero_meanwhile(self):
        """The same with no damage and a sheet: the DM's page has not heard of it when the answer comes."""
        dm = self.held(damage=())
        self.only(dm, "Ann Ashdown")
        dm.click(".call-form button:text-is('Ask 1')")
        dm.click(".call-open button[aria-label='Ann Ashdown failed']")
        gave, landed = [], []

        def go(route):
            if not gave:
                gave.append(self.post("/api/give", {"act": "act-0001", "do": "give", "key": "hold-person", "by": "kim", "level": 2,
                                                    "to": [{"hero": "ann"}]}, token=self.dm).status)
            answer = route.fetch()
            landed.append(1)
            return route.fulfill(response=answer)
        # The news of it is slower than the answer to the press.
        dm.route("**/api/characters**", lambda r: r.fallback() if landed or r.request.method != "GET" else r.abort())
        dm.route("**/api/land", go)
        dm.evaluate("""() => { window.toasts = []; new MutationObserver(() => window.toasts.push(document.querySelector('#toast')?.innerText || ''))
          .observe(document.body, { subtree: true, childList: true, characterData: true }); }""")
        self.done(dm)
        self.assertEqual(gave, [200])
        dm.wait_for_timeout(300)
        self.assertNotIn("was not put on", " ".join(dm.evaluate("() => window.toasts")))
        self.assertEqual([x for x in dm.crashed if 'did not load' not in x], [])      # those were cut off here

    def test_a_sheet_that_was_lost_leaves_the_cast_unused(self):
        """Nobody got the spell yet. Once the sheet is there again it is the cast's own, and the phone asks no more."""
        dm = self.held(damage=("4",))
        self.only(dm, "Ann Ashdown")
        dm.click(".call-who button:text-is('Kim Ironhand')")
        dm.click(".call-form button:text-is('Ask 2')")
        dm.click(".call-open button[aria-label='Ann Ashdown failed']")
        path = self.sandbox.data / "characters/ann.json"
        whole = path.read_bytes()
        path.write_text("{half")
        press = dm.locator(".call-open button.act:text-matches('^Apply')")
        press.click()
        self.shows(dm, "damaged or gone", "#toast")
        self.came(lambda: bool((self.shared().get("call") or {}).get("lays", {}).get("gave")), False)
        path.write_bytes(whole)
        press.click()
        self.came(lambda: [e["id"].startswith("act-0001-") for e in self.disk("characters", "ann").get("effects") or []], [True])
        self.came(lambda: self.disk("characters", "kim").get("toGive") or [], [])
        self.assertEqual(dm.crashed, [])

    def test_an_answer_that_never_came(self):
        """The spell is in the same request as the blow: neither is there, and pressed again both are, once."""
        dm = self.held()
        dm.click(".call-form button:text-is('Ask 1')")
        left = [3]

        def lose(route):
            left[0] -= 1
            return route.abort() if left[0] >= 0 else route.fallback()
        dm.route("**/api/land", lose)
        dm.locator(".call-open button.act:text-matches('^Apply')").click()
        self.shows(dm, "Nobody is hurt twice", "#toast")
        self.assertEqual(self.laid("Bandit"), [])
        self.done(dm)
        self.came(lambda: self.laid("Bandit"), ["Hold Person"])
        self.assertEqual(dm.crashed, [])

    def test_a_page_lost_just_after_leaves_nobody_without_the_spell(self):
        dm = self.held(damage=["4"])
        self.assertIn("Kim Ironhand", dm.inner_text(".call-form"))
        dm.click(".call-who button:text-is('Ann Ashdown')")
        dm.click(".call-form button:text-is('Ask 2')")
        dm.click(".call-open button[aria-label='Ann Ashdown failed']")
        full, sent = self.of("Bandit")["hp"], []

        def lose(route):
            sent.append(route.request.post_data_json)
            if len(sent) == 1:
                route.fetch()
            route.abort()
        dm.route("**/api/land", lose)
        dm.route("**/api/give", lambda r: (sent.append("a second step"), r.abort()))
        dm.locator(".call-open button.act:text-matches('^Apply')").click()
        self.came(lambda: len(sent) > 0, True)
        dm.reload()
        self.came(lambda: self.laid("Bandit"), ["Hold Person"])
        ann = self.disk("characters", "ann")
        self.assertEqual(([e["name"] for e in ann["effects"]], ann["hp"]["current"], self.of("Bandit")["hp"]), (["Hold Person"], 24, full - 4))
        self.assertEqual((self.disk("characters", "kim").get("toGive") or [], [x for x in sent if x == "a second step"]), ([], []))

    def test_who_answers_later_gets_it_too(self):
        dm = self.held()
        dm.click(".call-who button:text-is('Ann Ashdown')")
        dm.click(".call-form button:text-is('Ask 2')")
        dm.locator(".call-open button.act:text-is('Apply to 1')").click()
        self.came(lambda: self.laid("Bandit"), ["Hold Person"])
        dm.reload()
        dm.click(".call-open button[aria-label='Ann Ashdown failed']")
        self.done(dm)
        self.came(lambda: [e["name"] for e in self.disk("characters", "ann").get("effects") or []], ["Hold Person"])
        self.assertEqual(self.laid("Bandit"), ["Hold Person"])

    def test_a_caster_who_let_go_is_said_and_the_blow_stands(self):
        dm = self.held(damage=["4"])
        dm.click(".call-form button:text-is('Ask 1')")
        full = self.of("Bandit")["hp"]
        kim = self.disk("characters", "kim")
        self.assertEqual(self.put("/api/characters/kim?changed=concentration,concentrationId", {**kim, "concentration": None, "concentrationId": None}, token=self.kim).status, 200)
        dm.locator(".call-open button.act:text-matches('^Apply')").click()
        self.told(dm, "Hold Person was not put on Bandit: Kim Ironhand is not concentrating on it")
        self.assertEqual((self.laid("Bandit"), self.of("Bandit")["hp"], dm.crashed), ([], full - 4, []))

    def test_the_claw_of_a_ghoul_asks_for_its_save(self):
        dm = self.desk()
        dm.evaluate(FALLS, HIGH)
        self.fight(dm, ("Ghoul", 1))
        phone = self.open("now", token=self.kim)
        self.up(dm, "Ghoul")
        dm.click("button[aria-label='Who Ghoul attacks']")
        dm.click(".action-sheet button:has-text('Kim Ironhand')")
        dm.locator(".acts button[aria-label^='Claw']").first.click()
        shoot(dm, "claw", ".swings")
        dm.locator(".swings button:text-is('Save: DC 10 Con')").click()
        self.assertEqual((dm.input_value("[data-keep^='call:dc']"), dm.input_value("[data-keep^='call:cond:']"), dm.input_value("[data-keep^='call:ends']")),
                         ("10", "Paralyzed", "end|self|1"))
        dm.click(".call-form button:text-is('Ask 1')")
        dm.click(".call-open button[aria-label='Kim Ironhand failed']")
        self.done(dm)
        self.came(lambda: self.disk("characters", "kim").get("conditions"), ["Paralyzed"])
        dm.locator(".swings button:text-is('Asked. Again: DC 10 Con')").wait_for()
        self.assertEqual(dm.crashed + phone.crashed, [])

    def test_what_a_foe_put_on_a_hero_is_saved_against_again(self):
        """Its DC is the stat block's and no phone's. Back takes the question away with the turn."""
        dm = self.desk()
        dm.evaluate(FALLS, HIGH)
        self.fight(dm, ("Quasit", 1))
        phone = self.open("now", token=self.kim)
        self.up(dm, "Quasit")
        dm.click(".acts button[aria-label^='Scare']")
        self.assertTrue(dm.locator("[data-keep^='call:repeats']").is_checked())
        shoot(dm, "repeats", ".call-form")
        self.only(dm, "Kim Ironhand")
        dm.click(".call-form button:text-is('Ask 1')")
        dm.click(".call-open button[aria-label='Kim Ironhand failed']")
        self.done(dm)
        self.came(lambda: self.disk("characters", "kim").get("conditions"), ["Frightened"])
        sent = phone.evaluate("async () => (await (await import('/core/db.js')).db.get('encounters', 'current'))")
        self.assertNotIn("again", json.dumps(sent))
        self.up(dm, "Kim Ironhand")
        self.press(dm, "Next turn")
        self.shows(dm, "Kim Ironhand saves again against Scare: WIS save DC 10", ".again-call")
        self.press(dm, "Back")
        self.shows(dm, "Kim Ironhand's turn", ".fight-now")
        self.assertEqual(dm.locator(".again-call").count(), 0)
        self.press(dm, "Next turn")
        self.press(dm, "Ask for the save", ".again-call")
        dm.click(".call-open button[aria-label='Kim Ironhand made it']")
        self.done(dm)
        self.came(lambda: self.disk("characters", "kim").get("conditions"), [])
        self.came(lambda: [t for t in self.shared()["timers"] if t["name"] == "Frightened"], [])
        self.assertEqual(dm.crashed + phone.crashed, [])

    def test_a_second_failure_is_worse(self):
        dm = self.desk()
        dm.evaluate(FALLS, LOW)
        self.fight(dm, ("Gorgon", 1), ("Ogre", 1))
        self.up(dm, "Gorgon")
        dm.click(".acts button[aria-label^='Petrifying Breath']")
        self.shows(dm, "a second failure is Petrified", ".call-form")
        self.only(dm, "Ogre")
        dm.click(".call-form button:text-is('Ask 1')")
        self.done(dm)
        self.came(lambda: self.conds("Ogre"), ["Restrained"])
        self.up(dm, "Ogre")
        self.press(dm, "Next turn")
        self.shows(dm, "Ogre saves again against Petrifying Breath: CON save DC 15. A failure is Petrified.", ".again-call")
        self.press(dm, "Ask for the save", ".again-call")
        self.done(dm)
        self.came(lambda: self.conds("Ogre"), ["Petrified"])
        self.assertEqual(dm.locator(".again-call").count(), 0)

    def test_a_foes_spell_is_held_by_the_foe(self):
        dm = self.desk()
        dm.evaluate(FALLS, HIGH)
        self.fight(dm, ("Lich", 1))
        self.up(dm, "Lich")
        dm.click(".acts-spells button[aria-label='Frightening Gaze: Fear: ask for the save']")
        self.shows(dm, "Whoever fails has Fear from Lich: Frightened", ".call-form")
        dm.click(".call-who button:text-is('Kim Ironhand')")
        dm.click(".call-form button:text-is('Ask 1')")
        dm.click(".call-open button[aria-label='Kim Ironhand failed']")
        self.done(dm)
        self.came(lambda: [e["name"] for e in self.disk("characters", "kim").get("effects") or []], ["Fear"])
        # The lich lets it go, and it is over.
        dm.evaluate("""async () => { const r = await import('/modes/dm/runner.js');
          r.applyTo(r.state.combatants.find((x) => x.name === 'Lich').id, -5000); r.publish(); }""")
        self.came(lambda: [e["name"] for e in self.disk("characters", "kim").get("effects") or [] if not e.get("over")], [])
        self.assertEqual(dm.crashed, [])


if __name__ == "__main__":
    unittest.main()
