"""A cast reaches the DM's fight (3.10): the save it asks for is the fight's own.

What the server lets a player ask and lets a phone know, what the rules of
app/core/fight.js settle, and the DM's desk with a phone beside it. The casts
are posted as a phone posts them: what the sheet sends is tested with the sheet.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
import unittest
from unittest import mock

from tests.doors import hero_page, spell_card
import tests.test_words as words
from tests._harness import LiveServer, table
from tests.test_items import NODE, READER, ROOT
from tests.test_link import hero
from tests.test_v37_fight import DM, FALLS, FIGHT, HIGH, KIM, LOW, MID, Table, shoot

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

HOLD = {"spellId": "hold-person", "save": "wis", "dc": 13, "half": False, "damage": [], "targets": 2}
BALL = {"spellId": "fireball", "save": "dex", "dc": 13, "half": True, "damage": [{"amount": 28, "type": "fire"}]}


def cast(eid, spell, ask, who="kim", **more):
    return {"id": eid, "type": "spell_cast", "characterId": who, "ts": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
            "payload": {"spell": spell, "level": 3, **({"ask": ask} if ask is not None else {}), **more}}


def wizard(hid="kim", name="Kim Ironhand", level=5, best=16, **more):
    return {**hero(hid, name), "classes": [{"class": "wizard", "subclass": None, "level": level}],
            "abilities": {"str": 8, "dex": 12, "con": 14, "int": best, "wis": 10, "cha": 10},
            "inventory": [{"id": "pouch", "name": "Component Pouch", "qty": 1}], **more}      # what most spells need


class AtTheServer(unittest.TestCase):
    """The functions alone: what is kept of an ask, and what a player is sent."""

    def kept(self, ask):
        return table.plain_ask(cast("e1", "Fireball", ask))["payload"].get("ask")

    def test_an_ask_is_rebuilt_from_what_is_known(self):
        self.assertEqual(self.kept({**BALL, "targets": 3, "hp": 0, "foes": ["c2"]}), {**BALL, "targets": 3})
        for bad in ({"save": "luck"}, {"save": None}, {"save": ["dex"]}, {"dc": 0}, {"dc": 41}, {"dc": 15.0}, {"dc": "15"},
                    {"dc": True}, {"dc": None}):
            with self.subTest(bad):
                ev = table.plain_ask(cast("e1", "Fireball", {**BALL, **bad}))
                self.assertNotIn("ask", ev["payload"])
                self.assertEqual(ev["payload"]["spell"], "Fireball")          # the cast did happen
        for field, sent, want in (
                ("half", 1, False), ("half", "true", False), ("damage", "28", []), ("damage", None, []),
                ("damage", [{"amount": 5}], [{"amount": 5, "type": None}]),
                ("damage", [{"amount": 5.0, "type": "fire"}, {"amount": 1000, "type": "fire"}, {"amount": 9, "type": "cold", "by": "x"}],
                 [{"amount": 9, "type": "cold"}]),
                ("damage", [{"amount": 1, "type": "love"}, 7, {"amount": True}, {"amount": 9, "type": "cold"}], []),
                ("targets", 0, None), ("targets", 21, None), ("targets", 2.0, None), ("targets", True, None),
                ("spellId", "../x", None), ("spellId", "a" * 61, None), ("spellId", "fireball\n", None), ("spellId", 5, None)):
            with self.subTest(field=field, sent=sent):
                self.assertEqual(self.kept({**BALL, field: sent}).get(field), want)
        for ask in (None, [], "wis", 4):
            self.assertNotIn("ask", table.plain_ask({"type": "spell_cast", "payload": {"ask": ask}})["payload"])
        other = {"type": "roll", "payload": {"ask": "x"}}
        self.assertIs(table.plain_ask(other), other)

    def test_a_phone_is_not_told_who_was_asked_nor_with_what(self):
        call = {**FIGHT["call"], "damage": 39, "type": None, "parts": [{"amount": 28, "type": "fire"}, {"amount": 11, "type": "cold"}],
                "inAura": ["c2"], "from": {"event": "e-77", "spellId": "fireball", "characterId": "ann"}}
        call["answers"]["c2"]["why"] = "Advantage, Magic Resistance"
        call["answers"]["c2"]["faces"] = [3, 2]
        fight = {**FIGHT, "asked": ["e-55"], "call": call}
        for show in ({}, {"showEnemyHp": True}):
            for out in (table.redact_encounter({**fight, **show}, KIM), table.redact_encounter({**fight, **show}, None)):
                if out.get("asked"):                              # nobody seated and no table: this computer's own
                    continue
                self.assertEqual(set(out["call"]) - {"id", "ability", "label", "showDc", "targets", "answers"}, set())
                self.assertEqual(out["call"]["targets"], ["c1"])
                text = json.dumps(out)
                for secret in ("e-55", "e-77", "asked", "parts", "inAura", "Magic Resistance", '"from"', '"dc"', '"half"', "39", "28"):
                    self.assertNotIn(secret, text)
        self.assertNotIn("asked", table.redact_encounter(fight, KIM))
        self.assertEqual(table.redact_encounter(fight, DM)["asked"], ["e-55"])
        self.assertEqual(fight["asked"], ["e-55"])

    def test_the_other_players_hear_the_cast_and_not_the_save(self):
        line = {**cast("e1", "Hold Person", HOLD, result="WIS save DC 13"), "summary": "Hold Person: WIS save DC 13"}
        ann = {"id": "p-ann", "role": "player", "characterIds": ["ann"]}
        told = table.redact_events([line], ann)[0]
        self.assertEqual(told["payload"]["spell"], "Hold Person")
        self.assertNotIn("ask", told["payload"])
        self.assertNotIn("13", told["summary"] + told["payload"]["result"])
        self.assertEqual(table.redact_events([line], KIM)[0], line)            # the caster's own
        self.assertEqual(table.redact_events([line], DM)[0], line)
        self.assertIn("ask", line["payload"])
        # The dice of that cast are a line of their own, in every phone's Dice list.
        dice = {"id": "e2", "type": "roll", "characterId": "kim", "payload": {"label": "Fireball, DEX save DC 13", "total": 28},
                "summary": "Fireball, DEX save DC 13: 28"}
        told = table.redact_events([dice], ann)[0]
        self.assertEqual((told["payload"], told["summary"]), ({"label": "Fireball, DEX save", "total": 28}, "Fireball, DEX save: 28"))
        for who in (KIM, DM):
            self.assertEqual(table.redact_events([dice], who)[0], dice)

    def test_a_ritual_is_said_by_its_own_player(self):
        def why(who, hid, **said):
            ev = {"type": "spell_cast", "characterId": hid, "payload": {"spell": "Alarm", "level": 1, **said}}
            return table.refuse_readers([ev], who)
        held = {"profiles": {p["id"]: p for p in (KIM, DM, {"id": "p-ann", "role": "player", "characterIds": ["ann"]})}}
        with mock.patch.object(table, "read", lambda: held):
            self.assertEqual(why(KIM, "ann", ritual=True, minutes=99999), "only the player of that hero says that they cast a Ritual")
            for who, hid, said in ((KIM, "kim", {"ritual": True}), (KIM, "free", {"ritual": True}), (DM, "ann", {"ritual": True}),
                                   (None, "ann", {"ritual": True}), (KIM, "ann", {})):
                with self.subTest(who=who, hero=hid, said=said):
                    self.assertIsNone(why(who, hid, **said))

    def test_the_range_of_a_dc(self):
        """5: proficiency 3, and 16 to 20 in the best score. An honest one is always in it."""
        self.assertEqual(table.dc_range(wizard()), (10, 16))
        self.assertLessEqual(table.dc_range(wizard(level=1, best=15))[1], 14)
        for level, best, dc in ((1, 17, 13), (1, 17, 14), (4, 17, 14), (8, 17, 16), (12, 15, 17), (19, 20, 20), (20, 20, 21)):
            low, high = table.dc_range(wizard(level=level, best=best))
            with self.subTest(level=level, best=best):
                self.assertTrue(low <= dc <= high, (low, high))
        robe = wizard(inventory=[{"name": "Robe of the Archmagi", "equipped": True, "attuned": True}])
        self.assertGreaterEqual(table.dc_range(robe)[1], 18)
        for odd in (None, [], {"classes": [{"class": "wizard", "level": 2.5}]}, {"abilities": "x"}, {"abilities": {"int": "16"}}):
            self.assertIsNone(table.dc_range(odd))


class OverTheWire(LiveServer):
    """The same by the server's own doors, as each seat."""

    def setUp(self):
        super().setUp()
        for hid, name in (("kim", "Kim Ironhand"), ("ann", "Ann Ashdown"), ("free", "Nobody's")):
            self.sandbox.write_record("characters", hid, wizard(hid, name))
        out = self.post("/api/table/open", {"name": "DM"}).body
        self.dm, code = out["token"], out["code"]
        self.post("/api/table/start", {}, token=self.dm)
        self.seats = {}
        for hid in ("kim", "ann"):
            self.seats[hid] = self.post("/api/table/join", {"code": code, "name": hid}).body["token"]
            self.assertEqual(self.post("/api/table/claim", {"characterId": hid}, token=self.seats[hid]).status, 200)
        self.fight = {**FIGHT, "fightId": "f1", "asked": ["e-old"], "edit": 1,
                      "call": {**FIGHT["call"], "parts": [{"amount": 63, "type": "fire"}], "inAura": ["c2"],
                               "from": {"event": "e-now", "spellId": "fireball", "characterId": "kim"}}}
        self.assertLess(self.put("/api/encounters/current", self.fight, token=self.dm).status, 300)

    def say(self, ev, who="kim"):
        return self.post("/api/events", ev, token=self.dm if who == "dm" else self.seats[who])

    def told(self, who):
        out = self.get("/api/events?limit=0", token=self.dm if who == "dm" else self.seats[who]).body
        return [e for e in out if e["type"] == "spell_cast"]

    def test_a_player_writes_no_fight(self):
        mine = {**self.fight, "asked": [], "edit": 2}
        self.assertEqual(self.put("/api/encounters/current", mine, token=self.seats["kim"]).status, 403)
        self.assertEqual(self.delete("/api/encounters/current", token=self.seats["kim"]).status, 403)
        self.assertEqual(self.post("/api/encounters", mine, token=self.seats["kim"]).status // 100, 4)
        self.assertEqual(self.get("/api/encounters/current", token=self.dm).body["asked"], ["e-old"])

    def test_no_answer_of_the_server_holds_a_secret(self):
        self.assertEqual(self.say(cast("e-1", "Fireball", BALL)).status // 100, 2)
        for path in ("/api/encounters/current", "/api/encounters", "/api/changes?since=0", "/api/events?limit=0",
                     "/api/events?cursor=", "/api/events?type=spell_cast", "/api/events?own=*", "/api/events?character=kim"):
            with self.subTest(path):
                res = self.get(path, token=self.seats["ann"])
                text = res.raw.decode()
                for secret in ("e-old", "e-now", '"asked"', '"parts"', '"inAura"', '"from"', '"ask"', '"dc"', '"damage"'):
                    self.assertNotIn(secret, text)
        self.assertIn("e-old", self.get("/api/encounters/current", token=self.dm).raw.decode())
        self.assertEqual(self.told("ann")[0]["payload"]["spell"], "Fireball")

    def test_only_with_ones_own_hero_and_a_dc_it_could_have(self):
        res = self.say(cast("e-1", "Fireball", BALL, "ann"))
        self.assertEqual((res.status, res.body["error"]), (403, "only the player of that hero asks the DM for a save"))
        self.assertEqual(self.say(cast("e-2", "Fireball", {**BALL, "dc": 30})).status, 403)
        self.assertEqual(self.say(cast("e-3", "Fireball", {**BALL, "dc": 2})).status, 403)
        self.assertEqual(self.say(cast("e-4", "Fireball", BALL, None)).status, 403)
        # One bad line stops the lot, so none slips in beside a good one.
        self.assertEqual(self.say([cast("e-5", "Fireball", BALL), cast("e-6", "Fireball", BALL, "ann")]).status, 403)
        self.assertEqual(self.told("dm"), [])
        for ev, who in ((cast("e-10", "Fireball", {**BALL, "dc": 14}), "kim"), (cast("e-11", "Fireball", BALL, "free"), "kim"),
                        (cast("e-12", "Light", None, "kim"), "kim"), (cast("e-13", "Fireball", {**BALL, "dc": 30}), "dm"),
                        (cast("e-14", "Fireball", {**BALL, "dc": "x"}), "kim")):
            with self.subTest(ev["id"]):
                self.assertEqual(self.say(ev, who).status // 100, 2)
        got = {e["id"]: e for e in self.told("dm")}
        self.assertEqual(got["e-10"]["payload"]["ask"]["dc"], 14)
        self.assertEqual(got["e-10"]["fightId"], "f1")
        self.assertNotIn("ask", got["e-14"]["payload"])

    def test_a_homebrew_rule_for_a_dc_is_not_held_against_a_player(self):
        self.sandbox.write_record("homebrew", "h1", {"id": "h1", "effects": [{"type": "spell_dc", "value": 9}]})
        self.assertEqual(self.say(cast("e-1", "Fireball", {**BALL, "dc": 24})).status // 100, 2)

    def test_the_answer_of_a_hero_that_a_cast_caught(self):
        good = {"call": "s1", "total": 14, "nat": 12, "by": "player", "who": "Kim"}
        for who, hid, want in (("kim", "kim", 2), ("kim", "ann", 4), ("kim", "free", 4), ("dm", "ann", 2)):
            with self.subTest(who=who, hero=hid):
                self.assertEqual(self.say({"type": "save_rolled", "characterId": hid, "payload": good}, who).status // 100, want)

    def test_with_no_table_open_anybody_at_this_computer_may(self):
        self.assertEqual(self.post("/api/table/close", {}, token=self.dm).status, 200)
        self.assertEqual(self.post("/api/events", cast("e-1", "Fireball", {**BALL, "dc": 30}, "ann")).status // 100, 2)


RULES = READER + """
const f = await import(app + 'core/fight.js');
const book = await read('compendium/monsters.json');
const stat = (id) => { const m = book.find((x) => x.id === id); if (!m) throw new Error(id); return m; };
const row = (id, more = {}) => ({ id, name: id, kind: 'monster', side: 'enemy', hp: 40, hpMax: 80, conditions: [], stat: id ? stat(id) : null, ...more });
const typed = (id, more = {}) => ({ id, name: id, kind: 'monster', side: 'enemy', hp: 40, hpMax: 80, conditions: [], ...more });
const FROM = (spellId) => ({ event: 'e1', spellId, characterId: 'kim' });
const call = (spell, parts, targets, more = {}) => f.newCall({ ability: 'dex', dc: 15, half: true, parts, targets, ...(spell ? { from: FROM(spell) } : {}), ...more });
const always = (n) => ({ die: () => n, int: () => n, next: () => (n - 0.5) / 20 });
const edge = (r, c, rows = [r]) => { const e = f.foeEdge(r, c, { rows }); return [e.fails ? 'fails' : e.passes ? 'passes' : e.waits ? 'waits' : 'rolls', e.advantage ? 'adv' : e.disadvantage ? 'dis' : '']; };
const settle = (r, parts, pass, die = 10, more = {}) => { const c = call('fireball', parts, [r.id], more); f.decideCall(c, r.id, pass);
  const d = f.settleCall(c, [r], { rng: always(die) })[0]; return [d.amount, d.healed, d.hp, d.falls, d.stays]; };
const out = {};
"""
SAYS = "\nconsole.log(JSON.stringify(out));"


@unittest.skipUnless(NODE, "node is not installed")
class TheRules(unittest.TestCase):
    """app/core/fight.js with the monsters as they ship."""

    def node(self, script):
        done = subprocess.run([NODE, "--input-type=module", "-e", RULES + script + SAYS, "--", str(ROOT)],
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        return json.loads(done.stdout)

    def test_which_casts_wait(self):
        got = self.node("""
const ask = { save: 'wis', dc: 13, half: false, damage: [], targets: 2, spellId: 'hold-person' };
const line = (id, more = {}, a = ask) => ({ id, type: 'spell_cast', characterId: 'kim', fightId: 'f1', payload: { spell: 'Hold Person', ask: a }, ...more });
const fight = { fightId: 'f1', started: true, round: 2, turn: 1, asked: ['e2'], combatants: [{ id: 'a' }, { id: 'b' }] };
const all = [line('e1'), line('e2'), line('e3', { fightId: 'f0' }), line('e4', { fightId: undefined }), line('e5', { type: 'roll' }),
  line('e6', {}, null), line('e7', {}, { ...ask, dc: 'x' }), line('e8', {}, { ...ask, save: 'toString' }), line(7), line('e9')];
const ids = (x) => x.map((o) => o.id);
out.open = ids(f.openAsks(all, fight));
out.now = ids(f.openAsks(all, { ...fight, call: { from: { event: 'e1' } } }));
out.none = [f.openAsks(all, { ...fight, started: false }), f.openAsks(all, null), f.openAsks(null, fight)];
out.key = [f.turnKeyOf(fight), f.turnKeyOf({ ...fight, started: false }), f.turnKeyOf(null)];
out.spec = f.newCall(f.callFrom(f.openAsks(all, fight)[0], { targets: ['b'] }));
delete out.spec.id;
out.plain = Object.keys(f.newCall({ ability: 'dex', dc: 10, targets: ['a'], damage: 5 }));
""")
        self.assertEqual((got["open"], got["now"], got["none"]), (["e1", "e9"], ["e9"], [[], [], []]))
        self.assertEqual(got["key"], ["f1|2|b", None, None])
        self.assertEqual(got["spec"], {
            "ability": "wis", "dc": 13, "label": "Hold Person", "showDc": False, "damage": None, "type": None, "half": False,
            "targets": ["b"], "answers": {}, "parts": [], "inAura": [],
            "from": {"event": "e1", "spellId": "hold-person", "characterId": "kim"}})
        self.assertEqual(got["plain"], ["id", "ability", "dc", "label", "showDc", "damage", "type", "half", "targets", "answers"])

    def test_how_a_foe_rolls(self):
        got = self.node("""
const by = (spell, ability = 'wis') => call(spell, [], [], { ability });
out.passes = [edge(row('stone-golem'), by('flesh-to-stone', 'con')), edge(row('ogre'), by('flesh-to-stone', 'con')),
  edge(row('zombie'), by('sleep')), edge(row('gorgon'), by('sleep')), edge(row('ogre'), by('sleep'))];
out.fails = [edge(row('awakened-tree'), by('blight', 'con')), edge(row('ogre'), by('blight', 'con')),
  edge(row('ogre', { conditions: ['Stunned'] }), by('fireball', 'dex')), edge(row('ogre', { conditions: ['Stunned'] }), by('fireball', 'con'))];
out.edges = [edge(row('ogre'), by('ensnaring-strike', 'str')), edge(row('goblin-warrior'), by('ensnaring-strike', 'str')),
  edge(row('stone-golem'), by('fireball', 'dex')), edge(row('stone-golem'), by(null, 'dex')),
  edge(row('stone-golem'), by('shatter', 'con')), edge(row('animated-armor'), by('shatter', 'con')),
  edge(typed('Bandit'), by('charm-person')), edge(row('ogre', { conditions: ['Restrained'] }), by('fireball', 'dex')),
  edge(row('stone-golem', { conditions: ['Restrained'] }), by('fireball', 'dex'))];
out.waits = ['enthrall', 'animal-messenger', 'geas', 'scrying'].map((s) => edge(row('ogre'), by(s))[0]);
out.waits.push(edge(row('rakshasa'), by('hold-person'))[0]);
const c = call('geas', [], ['ogre']); f.rollCall(c, [row('ogre')], () => 2, always(9), (r) => f.foeEdge(r, c));
out.nothing = c.answers;
const s = call('sleep', [], ['zombie', 'ogre', 'gorgon'], { ability: 'wis' }); f.decideCall(s, 'gorgon', false);
const rows = ['zombie', 'ogre', 'gorgon'].map((x) => row(x));
f.rollCall(s, rows, () => 2, always(9), (r) => f.foeEdge(r, s, { rows }));
out.sleep = s.answers;
out.left = [f.leftToDm(row('vampire'), by('fireball')), f.leftToDm(row('troll'), by('fireball')), f.leftToDm(row('stone-golem'), by(null)),
  f.leftToDm(row('stone-golem'), by('fireball')), f.leftToDm(row('berserker'), by('fireball')),
  ...['shatter', 'blight', 'flesh-to-stone', 'sleep', 'ensnaring-strike'].map((x) => f.leftToDm(typed('T'), by(x)))];
""")
        self.assertEqual([x[0] for x in got["passes"]], ["passes", "rolls", "passes", "passes", "rolls"])
        self.assertEqual([x[0] for x in got["fails"]], ["fails", "rolls", "fails", "rolls"])
        self.assertEqual([x[1] for x in got["edges"]], ["adv", "", "adv", "", "", "dis", "adv", "dis", ""])
        self.assertEqual((got["waits"], got["nothing"]), (["waits"] * 5, {}))
        self.assertEqual((got["sleep"]["zombie"]["pass"], got["sleep"]["zombie"]["faces"]), (True, []))
        self.assertEqual((got["sleep"]["ogre"]["total"], got["sleep"]["ogre"]["pass"]), (11, False))
        self.assertFalse(got["sleep"]["gorgon"]["pass"])                        # the DM's word goes before
        vampire, troll, by_hand, golem, berserker, *typed = got["left"]
        self.assertEqual((troll, by_hand, golem, berserker), (["Regeneration"], ["Magic Resistance"], [], []))
        self.assertEqual([vampire[0][:20], vampire[1]], ["Legendary Resistance", "Misty Escape"])
        self.assertEqual(typed, [["A Construct has Disadvantage"], ["A Plant fails"], ["A Construct succeeds"],
                                 ["One immune to Exhaustion succeeds"], ["Large or larger has Advantage"]])

    def test_the_two_traits(self):
        got = self.node("""
const cap = (more) => row('hobgoblin-captain', more); const c = (inAura = []) => call(null, [], [], { ability: 'wis', inAura });
const ogre = row('ogre'); const hand = typed('T'); const ally = typed('A', { side: 'ally' });
out.self = [edge(cap(), c()), ...['Incapacitated', 'Stunned', 'Prone'].map((x) => edge(cap({ conditions: [x] }), c())), edge(cap({ hp: 0 }), c())].map((x) => x[1]);
out.near = [edge(ogre, c(['ogre']), [ogre, cap()]), edge(hand, c(['T']), [hand, cap()]), edge(ogre, c(), [ogre, cap()]),
  edge(ogre, c(['ogre']), [ogre, cap({ conditions: ['Paralyzed'] })]), edge(ally, c(['A']), [ally, cap()])].map((x) => x[1]);
out.named = [f.leftToDm(ogre, c(), { rows: [ogre, cap()] }), f.leftToDm(ogre, c(['ogre']), { rows: [ogre, cap()] }), f.leftToDm(cap(), c(), { rows: [ogre, cap()] })];
const mad = (hp) => row('berserker', { hp, hpMax: 67 });
out.half = [33, 34].map((hp) => edge(mad(hp), c())[1]);
out.attack = [f.traitEdge(mad(33)), f.traitEdge(mad(34)), f.traitEdge(row('boar', { hp: 1 })), f.traitEdge(row('giant-boar', { hp: 1 }))];
out.both = edge(row('berserker', { hp: 10, conditions: ['Restrained'] }), call(null, [], []))[1];
""")
        self.assertEqual(got["self"], ["adv", "", "", "adv", ""])
        self.assertEqual(got["near"], ["adv", "adv", "", "", ""])
        self.assertEqual(got["named"], [["Aura of Authority"], [], []])
        self.assertEqual((got["half"], got["both"]), (["adv", ""], ""))
        self.assertEqual(got["attack"], [{"attack": ["Bloodied Frenzy"], "save": ["Bloodied Frenzy"]}, {"attack": [], "save": []},
                                         {"attack": ["Bloodied Fury"], "save": []}, {"attack": [], "save": []}])

    def test_what_each_one_takes(self):
        got = self.node("""
const fire = (n) => [{ amount: n, type: 'fire' }];
out.evades = [settle(row('assassin'), fire(29), true), settle(row('assassin'), fire(29), false),
  settle(row('assassin', { conditions: ['Stunned'] }), fire(29), false)].map((x) => x[0]);
out.stone = [settle(row('ogre', { conditions: ['Petrified'] }), fire(29), false), settle(typed('T', { conditions: ['Petrified'] }), [{ amount: 9, type: null }], false)].map((x) => x[0]);
out.golem = settle(row('iron-golem', { hp: 70 }), fire(28), false);
out.flesh = settle(row('flesh-golem'), [{ amount: 21, type: 'lightning' }], true);
out.down = settle(row('iron-golem', { hp: 0 }), fire(29), false);
out.troll = settle(row('troll', { hp: 20 }), fire(28), false);
out.zombie = [settle(row('zombie', { hp: 10, hpMax: 15 }), fire(11), false, 13), settle(row('zombie', { hp: 10, hpMax: 15 }), fire(11), false, 12),
  settle(row('zombie', { hp: 10, hpMax: 15 }), [{ amount: 11, type: 'radiant' }], false, 20)];
// Two kinds, each halved and resisted by itself, and one save for the sum.
out.two = settle(typed('T', { resistances: ['cold'] }), [{ amount: 15, type: 'fire' }, { amount: 11, type: 'cold' }], true);
out.kinds = f.callDamage(Object.assign(call('x', [{ amount: 15, type: 'fire' }, { amount: 11, type: 'cold' }], ['T']), { answers: { T: { pass: true } } }), 'T');
""")
        self.assertEqual((got["evades"], got["stone"]), ([0, 14, 29], [14, 4]))
        self.assertEqual(got["golem"], [0, 28, 80, False, None])                # no higher than it had at most
        self.assertEqual(got["down"], [0, 0, 0, False, None], "one at 0 does not get up by it")
        self.assertEqual(got["flesh"][:3], [0, 10, 50])
        self.assertEqual(got["troll"], [28, 0, 0, False, None])
        stands, falls, holy = got["zombie"]
        self.assertEqual(stands, [11, 0, 1, False, {"dc": 16, "face": 13, "total": 16, "saved": True}])
        self.assertEqual((falls[2], falls[3], falls[4]["saved"], holy[2:]), (0, True, False, [0, True, None]))
        self.assertEqual((got["two"][:3], got["kinds"]), ([9, 0, 31], 12))

    def test_the_fight_after_it_and_what_the_story_says(self):
        got = self.node("""
const rows = [typed('Mage', { concentrating: 'Bless', temp: 5 }), typed('Low', { hp: 5, concentrating: 'Fly' }), row('troll', { hp: 9 }),
  typed('Friend', { side: 'ally', kind: 'pc', characterId: null, hp: 3 }), { ...typed('Kim', { side: 'ally', kind: 'pc', characterId: 'kim' }) }, typed('Late')];
const c = call('fireball', [{ amount: 24, type: 'fire' }, { amount: 6, type: 'cold' }], rows.map((r) => r.id));
for (const r of rows.slice(0, 5)) f.decideCall(c, r.id, false);
const fight = { fightId: 'f1', started: true, combatants: rows, call: c, asked: [...Array(200).keys()].map(String) };
const was = JSON.stringify(fight);
const done = f.settleCall(c, rows, { rng: always(5) });
const did = f.landCall(fight, done, { linked: (r) => r.characterId === 'kim', by: 'ann' });
out.same = JSON.stringify(fight) === was;
out.rows = did.fight.combatants.map((r) => [r.name, r.hp, r.temp ?? null, r.concentrating ?? null, r.concentrationSaves?.due.length ?? 0]);
out.owes = did.fight.combatants[0].concentrationSaves.due[0].dc;
out.call = did.fight.call.targets; out.asked = [did.fight.asked.length, did.fight.asked.at(-1), did.fight.asked[0]];
out.events = did.events.map((e) => [e.type, e.characterId, e.payload.target ?? null, e.payload.amount ?? null]);
f.decideCall(did.fight.call, 'Late', true);
const end = f.landCall(did.fight, f.settleCall(did.fight.call, did.fight.combatants, {}));
out.end = [end.fight.call, end.fight.asked.filter((x) => x === 'e1').length, f.openAsks([{ id: 'e1', type: 'spell_cast', fightId: 'f1', payload: { ask: { save: 'dex', dc: 9 } } }], end.fight)];
const hand = f.newCall({ ability: 'dex', dc: 10, damage: 9, targets: ['Mage'] }); f.decideCall(hand, 'Mage', false);
const by = f.landCall({ combatants: rows, call: hand }, f.settleCall(hand, rows), { by: 'ann' });
out.by = [by.events[0].characterId, 'asked' in by.fight];
""")
        self.assertTrue(got["same"], "the fight that was handed over was changed")
        by_name = {r[0]: r[1:] for r in got["rows"]}
        self.assertEqual(by_name["Mage"], [15, 0, "Bless", 1])                  # 30, less 5 temporary, and one save
        self.assertEqual((by_name["Low"][0], by_name["Low"][2], by_name["troll"][0], by_name["Friend"][0]), (0, None, 0, 0))
        self.assertEqual((by_name["Kim"][0], by_name["Late"][0]), (40, 40))     # the runner's, and one who has not answered
        self.assertEqual(got["owes"], 15)
        self.assertEqual((got["call"], got["asked"]), (["Late"], [200, "e1", "1"]))
        self.assertEqual(got["events"], [
            ["damage_dealt", "kim", "Mage", 30], ["damage_dealt", "kim", "Low", 30], ["kill", "kim", "Low", None],
            ["damage_dealt", "kim", "troll", 30], ["damage_taken", None, "Friend", 30], ["downed", None, "Friend", None]])
        self.assertEqual((got["end"], got["by"]), ([None, 1, []], ["ann", False]))


class TheDesk(Table):
    """The DM's screen, a phone, and the one server between them."""

    def setUp(self):
        super().setUp()
        self.n = 0

    def cast(self, spell, ask, hero_id="kim", token=None, **more):
        self.n += 1
        res = self.post("/api/events", cast(f"e-{self.n}", spell, ask, hero_id, **more), token=token or self.kim)
        self.assertEqual(res.status // 100, 2, res.body)
        return f"e-{self.n}"

    def test_from_the_cast_to_the_hit_points(self):
        dm = self.desk()
        dm.evaluate(FALLS, MID)
        self.fight(dm, ("Zombie", 1), ("Ogre", 1))
        ann = self.open("now", token=self.ann)
        first = self.cast("Fireball", {**BALL, "damage": [{"amount": 13, "type": "fire"}, {"amount": 9, "type": "cold"}]})
        second = self.cast("Hold Person", HOLD)
        self.shows(dm, "Kim Ironhand cast Fireball: DEX save DC 13", ".cast-call")
        self.until(dm, "() => document.querySelectorAll('.cast-call').length === 2")
        shoot(dm, "cast-waits", ".cast-call")
        # Fireball gives no number of targets, so nobody is ticked.
        dm.click("button[aria-label='Ask for the save against Fireball, cast by Kim Ironhand']")
        dm.wait_for_selector(".call-form")
        self.assertEqual(dm.input_value("[data-keep^='call:dc:']"), "13")
        self.assertEqual([dm.input_value(f"[data-keep^='call:{k}:']") for k in ("damage", "type", "damage1", "type1")],
                         ["13", "fire", "9", "cold"])
        self.assertEqual(dm.locator(".call-form [aria-label='Who makes the save'] [aria-pressed='true']").count(), 0)
        self.assertTrue(dm.is_disabled(".cast-call button:text-is('Ask for the save')"))
        self.shows(dm, "One save is asked at a time", ".cast-call")
        dm.click(".call-picks button:text-is('Every foe')")
        dm.click(".call-who button:text-is('Ann Ashdown')")
        dm.click(".call-form button:text-is('Ask 3')")
        self.shows(ann, "Dexterity save", ".save-ask")
        self.assertIn("Fireball", ann.inner_text(".save-ask"))
        self.assertNotIn("13", ann.inner_text(".save-ask"))
        self.shows(dm, "13 fire and 9 cold", ".call-open")
        ann.fill(".save-ask input:visible", "4")
        ann.click(".save-ask button:text-is('Send'):visible")
        self.shows(dm, "4, real dice: failed", ".call-open")
        shoot(dm, "cast-asked", ".call-open")
        # The zombie rolls 11 - 2: it fails, falls, and does not stay up on 11 + 3 against 27.
        dm.click(".call-open button:text-matches('^Apply to 3')")
        self.came(lambda: self.disk("characters", "ann")["hp"]["current"], 6)
        self.came(lambda: self.shared().get("asked"), [first])
        rows = {c["name"]: c["hp"] for c in self.shared()["combatants"]}
        self.assertEqual((rows["Zombie"], rows["Ogre"]), (0, 68 - 22))
        self.came(lambda: sorted((e["characterId"], e["payload"]["target"], e["payload"]["amount"]) for e in self.story("damage_dealt")),
                  [("kim", "Ogre", 22), ("kim", "Zombie", 22)])
        self.came(lambda: [e["payload"]["name"] for e in self.story("kill")], ["Zombie"])
        self.came(lambda: [(e["characterId"], e["payload"]["amount"]) for e in self.story("damage_taken")], [("ann", 22)])
        # Hold Person is still there, and only one foe stands: it is ticked by itself.
        self.assertEqual(dm.locator(".cast-call").count(), 1)
        self.press(dm, "Ask for the save")
        ticked = dm.locator(".call-form [aria-label='Who makes the save'] [aria-pressed='true']").all_inner_texts()
        self.assertEqual(ticked, ["Ogre"])
        dm.click(".call-form button:text-is('Ask 1')")
        self.assertEqual(dm.locator(".cast-call").count(), 0)
        self.came(lambda: bool(self.shared().get("call")), True)    # saved, so that the None below is the drop and not the time before
        self.press(dm, "Drop it")                                # nothing was applied: it waits again
        self.shows(dm, "Kim Ironhand cast Hold Person: WIS save DC 13, 2 targets", ".cast-call")
        self.came(lambda: self.shared().get("call"), None)       # a page that reloads takes its last save with it
        dm.reload()
        self.shows(dm, "Hold Person", ".cast-call")
        self.assertEqual(dm.locator(".cast-call").count(), 1)
        self.press(dm, "Nothing to ask")
        self.came(lambda: self.shared().get("asked"), [first, second])
        self.assertEqual(dm.locator(".cast-call").count(), 0)
        self.assertNotIn("zombie", json.dumps(self.story("spell_cast")).lower())
        self.assertEqual(dm.crashed + ann.crashed, [])

    def test_what_the_traits_do_and_what_is_the_dms(self):
        dm = self.desk()
        dm.evaluate(FALLS, HIGH)
        self.fight(dm, ("Hobgoblin Captain", 1), ("Ogre", 1), ("Berserker", 1), ("Rakshasa", 1))
        self.cast("Hold Person", {**HOLD, "targets": 5})
        self.shows(dm, "Hold Person", ".cast-call")
        self.press(dm, "Ask for the save")
        self.shows(dm, "Who is within 10 feet of Hobgoblin Captain?", ".call-near")
        self.assertEqual(dm.locator(".call-near [aria-pressed='true']").count(), 0)
        dm.click("button[aria-label='Ogre is within 10 feet']")
        shoot(dm, "cast-form", ".call-form")
        dm.click(".call-form button:text-is('Ask 4')")
        open_ = lambda who: dm.locator(f".call-open li:has-text('{who}')").inner_text()     # noqa: E731
        self.assertIn("Advantage, Aura of Authority", open_("Hobgoblin Captain"))
        self.assertIn("Advantage, Aura of Authority", open_("Ogre"))
        self.assertIn("Yours to settle: Aura of Authority", open_("Berserker"))
        self.assertIn("Yours to settle: Greater Magic Resistance", open_("Rakshasa"))
        self.assertIn("has not answered", open_("Rakshasa"))
        shoot(dm, "cast-traits", ".call-open")
        self.press(dm, "Drop it")
        # Its attack begins by the rules, and the DM's own choice holds.
        for _ in range(9):
            if "Berserker's turn" in dm.inner_text(".fight-now"):
                break
            self.press(dm, "Next turn")
            dm.wait_for_timeout(120)
        self.assertIn("Berserker's turn", dm.inner_text(".fight-now"))
        box = "select[aria-label='How Berserker rolls']"
        self.assertNotIn("Bloodied", dm.locator(box).inner_text())
        self.shows(dm, "Advantage within 10 feet of Hobgoblin Captain", ".acts-aim")
        # The other window starts from this turn, so the table must have it first.
        self.came(lambda: (lambda f: f["combatants"][f["turn"]]["name"])(self.shared()), "Berserker")
        shown = self.shared()
        for c in shown["combatants"]:
            if c["name"] == "Berserker":
                c["hp"] = c["hpMax"] // 2
        self.assertEqual(self.put("/api/encounters/current", {**shown, "edit": shown["edit"] + 1, "by": "other"}, token=self.dm).status // 100, 2)
        self.until(dm, f"() => document.querySelector(\"{box}\")?.innerText.includes('by the rules: advantage (Bloodied Frenzy)')")
        dm.select_option(box, label="one d20")
        self.assertEqual(dm.input_value(box), "one")
        self.assertEqual(dm.crashed, [])

    def test_the_words_of_a_spell_the_dm_settles(self):
        dm = self.desk()
        self.fight(dm, ("Ogre", 1))
        self.cast("Geas", {**HOLD, "spellId": "geas", "targets": 1})
        self.shows(dm, "Geas", ".cast-call")
        self.press(dm, "Ask for the save")
        dm.click(".call-form button:text-is('Ask 1')")
        self.shows(dm, "if it can't understand your command", ".call-words")
        self.shows(dm, "has not answered", ".call-open")
        dm.click("button[aria-label='Roll for Ogre']")
        self.until(dm, "() => /\\d+.*: (made it|failed)/.test(document.querySelector('.call-open li').innerText)")

    def test_a_save_called_by_hand(self):
        dm = self.desk()
        dm.evaluate(FALLS, HIGH)
        self.fight(dm, ("Zombie", 1), ("Stone Golem", 1))
        self.press(dm, "Call for a save")
        dm.click(".call-form button.pick:text-is('Con')")
        dm.fill("[data-keep^='call:dc:']", "30")
        dm.fill("[data-keep^='call:damage:']", "15")
        dm.click(".call-picks button:text-is('Every foe')")
        dm.click(".call-form button:text-is('Ask 2')")
        golem = dm.locator(".call-open li:has-text('Stone Golem')").inner_text()
        self.assertIn("Yours to settle: Magic Resistance", golem)
        self.assertNotIn("Advantage", golem)
        dm.click(".call-open button:text-is('Apply to 2')")
        self.told(dm, "Zombie stays up at 1: Undead Fortitude, 22 against DC 20")
        self.came(lambda: {c["name"]: c["hp"] for c in self.shared()["combatants"]}["Zombie"], 1)
        self.assertEqual(self.story("kill"), [])

    def test_a_monsters_own_save_keeps_its_kinds_apart(self):
        dm = self.desk()
        dm.evaluate(FALLS, MID)
        self.fight(dm, ("Salamander", 1))
        self.press(dm, "Next turn")
        self.press(dm, "Next turn")
        dm.click("button[aria-label='Constrict: ask for the save']")
        dm.wait_for_selector(".call-form")
        self.assertEqual([dm.input_value(f"[data-keep^='call:type{k}:']") for k in ("", "1")], ["bludgeoning", "fire"])
        dm.click(".call-form button:text-is('Ask 2')")
        self.came(lambda: [p["type"] for p in ((self.shared().get("call") or {}).get("parts") or [])], ["bludgeoning", "fire"])
        self.assertNotIn("from", self.shared()["call"])

    def test_a_cast_that_hurt_them_is_seen_to_when_another_windows_fight_comes(self):
        dm = self.desk()
        dm.evaluate(FALLS, LOW)
        self.fight(dm, ("Ogre", 1))
        event = self.cast("Fireball", BALL)
        self.shows(dm, "Fireball", ".cast-call")
        self.press(dm, "Ask for the save")
        dm.click(".call-who button:text-is('Ann Ashdown')")
        dm.click(".call-form button:text-is('Ask 1')")
        dm.click("button[aria-label='Ann Ashdown failed']")
        self.came(lambda: len(((self.shared().get("call") or {}).get("answers")) or {}), 1)
        was, away = self.shared(), "**/api/encounters/**"
        before = self.disk("characters", "ann")["hp"]["current"]
        # The chances may go out once more behind the answer. Cut off in the middle of that, the desk rightly applies nothing.
        self.until(dm, "async () => (await (await import('/modes/dm/runner.js')).publish()).unchanged === true")
        dm.route(away, lambda r: r.fallback() if r.request.method == "GET" else r.abort())
        dm.click(".call-open button:text-matches('^Apply')")
        self.came(lambda: self.disk("characters", "ann")["hp"]["current"] < before, True)
        hurt = self.disk("characters", "ann")["hp"]["current"]
        # Another window's fight, in which she is still asked, takes the place of this one.
        self.assertEqual(self.put("/api/encounters/current", {**was, "edit": was["edit"] + 1, "by": "other"}, token=self.dm).status // 100, 2)
        dm.unroute(away)
        self.came(lambda: (self.shared().get("call"), self.shared().get("asked")), (None, [event]))
        self.assertEqual(dm.locator(".cast-call").count(), 0)
        self.assertEqual(self.disk("characters", "ann")["hp"]["current"], hurt)

    def test_and_when_the_desk_meets_that_fight_with_its_own_send(self):
        """Nothing told the desk of the other fight: its send is refused, and what it takes over still asks Ann."""
        dm = self.desk()
        dm.evaluate(FALLS, LOW)
        self.fight(dm, ("Ogre", 1))
        event = self.cast("Fireball", BALL)
        self.shows(dm, "Fireball", ".cast-call")
        self.press(dm, "Ask for the save")
        dm.click(".call-who button:text-is('Ann Ashdown')")
        dm.click(".call-form button:text-is('Ask 1')")
        dm.click("button[aria-label='Ann Ashdown failed']")
        self.came(lambda: len(((self.shared().get("call") or {}).get("answers")) or {}), 1)
        was, before = self.shared(), self.disk("characters", "ann")["hp"]["current"]
        dm.click(".call-open button:text-matches('^Apply')")
        self.came(lambda: self.disk("characters", "ann")["hp"]["current"] < before, True)
        hurt = self.disk("characters", "ann")["hp"]["current"]
        dm.wait_for_timeout(600)                                    # the save itself is one act, and it is there
        # From here not a word of any fight arrives, and the DM's next step does not go out.
        dm.route("**/api/encounters**", lambda r: r.abort())
        self.press(dm, "Next turn")
        dm.wait_for_timeout(300)
        self.assertEqual(self.put("/api/encounters/current", {**was, "edit": self.shared()["edit"] + 1, "by": "other"}, token=self.dm).status // 100, 2)
        # Now its sends arrive, and nobody redraws the desk: it has to send on by itself.
        left = dm.evaluate("""async () => {
          const r = await import('/modes/dm/runner.js');
          await new Promise((ok) => { setTimeout(ok, 600); });
          return Boolean(r.callShown());
        }""")
        self.assertFalse(left)
        dm.unroute("**/api/encounters**")
        dm.route("**/api/encounters**", lambda r: r.abort() if r.request.method == "GET" else r.fallback())
        self.came(lambda: dm.wait_for_timeout(50) or (self.shared().get("call"), self.shared().get("asked")), (None, [event]))
        self.assertEqual(self.disk("characters", "ann")["hp"]["current"], hurt)

    def test_two_windows_and_one_blow(self):
        dm = self.desk()
        dm.evaluate(FALLS, LOW)
        self.fight(dm, ("Ogre", 1))
        self.cast("Fireball", BALL)
        self.shows(dm, "Fireball", ".cast-call")
        self.press(dm, "Ask for the save")
        dm.click(".call-who button:text-is('Ogre')")
        dm.click(".call-who button:text-is('Ann Ashdown')")
        dm.click(".call-form button:text-is('Ask 2')")
        dm.click("button[aria-label='Ann Ashdown failed']")
        self.came(lambda: len(((self.shared().get("call") or {}).get("answers")) or {}), 2)
        other = self.desk()
        self.shows(other, "Apply to 2", ".call-open")
        # Both press before either has heard of the other.
        for page in (dm, other):
            page.evaluate("async () => { window.ok = [...document.querySelectorAll('.call-open button')].find((b) => b.innerText.startsWith('Apply')); }")
        dm.evaluate("() => window.ok.click()")
        other.evaluate("() => window.ok.click()")
        self.came(lambda: self.shared().get("call"), None)
        # Her fall is the last line of it: time for a second blow after that.
        self.came(lambda: len(self.story("downed")), 1)
        dm.wait_for_timeout(1200)
        self.assertEqual({c["name"]: c["hp"] for c in self.shared()["combatants"]}["Ogre"], 68 - 28)
        self.assertEqual(self.disk("characters", "ann")["hp"]["current"], 0)
        self.assertEqual([len(self.story(k)) for k in ("damage_dealt", "damage_taken", "downed")], [1, 1, 1])
        self.assertEqual(dm.crashed + other.crashed, [])

    def test_nobodys_blow_waits_for_the_story(self):
        """Their lines come with the blows, in one act: a desk that was loaded anew while
        the lines were on their way hurt the ogre, and nobody else ever."""
        dm = self.desk()
        dm.evaluate(FALLS, LOW)
        self.fight(dm, ("Ogre", 1))
        self.cast("Fireball", {**BALL, "damage": [{"amount": 10, "type": "fire"}]})
        self.shows(dm, "Fireball", ".cast-call")
        self.press(dm, "Ask for the save")
        dm.click(".call-picks button:text-is('Everyone')")
        dm.click(".call-form button:text-is('Ask 3')")
        for who in ("Kim Ironhand", "Ann Ashdown"):
            dm.click(f"button[aria-label='{who} failed']")
        # Not a line leaves the page by itself.
        dm.route("**/api/events", lambda r: r.abort() if r.request.method == "POST" else r.fallback())
        dm.click(".call-open button:text-is('Apply to 3')")
        self.came(lambda: [self.disk("characters", who)["hp"]["current"] for who in ("kim", "ann")], [18, 18])
        self.assertEqual({c["name"]: c["hp"] for c in self.shared()["combatants"]}["Ogre"], 58)
        # And the Story reads as it did.
        self.came(lambda: [(e["type"], e["payload"]["target"]) for e in self.story() if e["type"].startswith("damage_")],
                  [("damage_dealt", "Ogre"), ("damage_taken", "Kim Ironhand"), ("damage_taken", "Ann Ashdown")])
        self.assertEqual(dm.crashed, [])

    def test_a_sheet_that_could_not_be_saved_stays_in_the_save(self):
        dm = self.desk()
        dm.evaluate(FALLS, LOW)
        self.fight(dm, ("Ogre", 1))
        self.cast("Fireball", {**BALL, "damage": [{"amount": 10, "type": "fire"}]})
        self.shows(dm, "Fireball", ".cast-call")
        self.press(dm, "Ask for the save")
        dm.click(".call-picks button:text-is('Everyone')")
        dm.click(".call-form button:text-is('Ask 3')")
        for who in ("Kim Ironhand", "Ann Ashdown"):
            dm.click(f"button[aria-label='{who} failed']")
        ann = self.sandbox.data / "characters" / "ann.json"
        whole = ann.read_text(encoding="utf-8")
        ann.write_text(whole[:40], encoding="utf-8")                # her file is damaged
        dm.click(".call-open button:text-is('Apply to 3')")
        self.shows(dm, "Apply to 1", ".call-open")
        ann.write_text(whole, encoding="utf-8")
        # A desk that read the heroes just then says so of her.
        self.assertRegex(dm.inner_text(".call-open"), r"Ann Ashdown|ann \(damaged file\)")
        self.came(lambda: self.disk("characters", "kim")["hp"]["current"], 18)
        self.assertEqual(self.disk("characters", "ann")["hp"]["current"], 28)
        dm.click(".call-open button:text-is('Apply to 1')")
        self.came(lambda: self.disk("characters", "ann")["hp"]["current"], 18)
        self.assertEqual({c["name"]: c["hp"] for c in self.shared()["combatants"]}["Ogre"], 58)

    def test_the_button_says_applying_and_a_second_press_does_nothing(self):
        dm = self.desk()
        dm.evaluate(FALLS, LOW)
        self.fight(dm, ("Ogre", 1))
        self.cast("Fireball", {**BALL, "damage": [{"amount": 10, "type": "fire"}]})
        self.shows(dm, "Fireball", ".cast-call")
        self.press(dm, "Ask for the save")
        dm.click(".call-picks button:text-is('Everyone')")
        dm.click(".call-form button:text-is('Ask 3')")
        dm.click("button[aria-label='Ann Ashdown failed']")
        self.came(lambda: len(((self.shared().get("call") or {}).get("answers")) or {}), 2)
        held, slow = [], [True]
        dm.route("**/api/land", lambda r: r.fallback() if not slow[0] else held.append(r))
        dm.click(".call-open button:text-is('Apply to 2')")
        self.shows(dm, "Applying", ".call-open")
        self.assertTrue(dm.is_disabled(".call-open button:text-is('Applying')"))
        self.assertTrue(dm.is_disabled(".call-open button:text-is('Drop it')"))
        again = "() => import('/modes/dm/runner.js').then((m) => m.applyCall())"
        self.assertIsNone(dm.evaluate(again))
        self.assertEqual(self.disk("characters", "ann")["hp"]["current"], 28)        # nobody before it is all written
        slow[0] = False
        for r in held:
            r.continue_()
        self.came(lambda: self.disk("characters", "ann")["hp"]["current"], 18)
        self.shows(dm, "Apply to 0", ".call-open")                  # Kim has not answered
        self.assertEqual({c["name"]: c["hp"] for c in self.shared()["combatants"]}["Ogre"], 58)
        self.assertEqual(dm.crashed, [])

    def test_a_fight_read_again_in_the_middle_hurts_nobody_twice(self):
        """It was all written and no answer came, and another window changed the fight meanwhile."""
        dm = self.desk()
        dm.evaluate(FALLS, LOW)
        self.fight(dm, ("Ogre", 1))
        self.cast("Fireball", {**BALL, "damage": [{"amount": 10, "type": "fire"}]})
        self.shows(dm, "Fireball", ".cast-call")
        self.press(dm, "Ask for the save")
        dm.click(".call-who button:text-is('Ogre')")
        dm.click(".call-who button:text-is('Ann Ashdown')")
        dm.click(".call-form button:text-is('Ask 2')")
        dm.click("button[aria-label='Ann Ashdown failed']")
        self.came(lambda: len(((self.shared().get("call") or {}).get("answers")) or {}), 2)
        away = "**/api/land"
        dm.route(away, lambda r: (r.fetch(), r.abort()))
        dm.click(".call-open button:text-is('Apply to 2')")
        self.came(lambda: self.disk("characters", "ann")["hp"]["current"], 18)
        shown = self.shared()
        self.assertIsNone(shown["call"])
        # It did something there: a write with nothing new in it takes no place.
        next(c for c in shown["combatants"] if c["name"] == "Ogre")["conditions"] = ["Prone"]
        self.assertEqual(self.put("/api/encounters/current", {**shown, "edit": shown["edit"] + 1, "by": "other"}, token=self.dm).status // 100, 2)
        self.until(dm, "() => !document.querySelector('.call-open')")   # the screen has read what is so
        dm.unroute(away)
        dm.wait_for_timeout(600)
        self.assertEqual([(c["hp"], c["conditions"]) for c in self.shared()["combatants"] if c["name"] == "Ogre"], [(58, ["Prone"])])
        self.assertEqual(self.disk("characters", "ann")["hp"]["current"], 18)
        self.assertEqual(dm.crashed, [])

    def test_a_hero_missed_while_another_save_is_open(self):
        """The next save was asked before the sheet's own save failed: the DM is told what to put on by hand.
        With no server, where one sheet is saved after the other: at a table it is one act."""
        dm = self.alone(self.disk("characters", "kim"), self.disk("characters", "ann"))
        self.press(dm, "Everyone")
        self.press(dm, "Roll initiative & start")

        def ask(damage):
            self.press(dm, "Call for a save")
            dm.click(".call-who button:text-is('Ann Ashdown')")
            dm.fill("[data-keep^='call:dc']", "13")
            if damage:
                dm.fill("[data-keep^='call:damage']", damage)
                dm.select_option("[data-keep^='call:type']", "cold")
            dm.click(".call-form button:text-is('Ask 1')")
        ask("14")
        dm.click("button[aria-label='Ann Ashdown made it']")
        dm.evaluate("() => { window.slow = true; }")
        dm.click(".call-open button:text-is('Apply to 1')")
        self.until(dm, "() => window.out")                          # her sheet is on its way
        ask("")
        self.shows(dm, "Ann Ashdown", ".call-open")
        dm.evaluate("() => { window.slow = false; }")
        self.told(dm, "Another save is open by now, so put it on by hand with Hit: Ann Ashdown 7 cold.")
        self.assertFalse(dm.evaluate("() => window.said.some((t) => t.includes('still in the save'))"))
        self.assertEqual(dm.locator(".call-one.is-waiting").count(), 1)     # the second save, and nobody has answered it
        self.assertEqual(dm.evaluate("() => window.hpOf('ann')"), 28)

    def test_the_evasion_of_a_hero(self):
        rogue = {"classes": [{"class": "rogue", "subclass": None, "level": 9}]}
        self.keep("characters", {**hero("ann", "Ann Ashdown"), **rogue})
        self.keep("characters", {**hero("kim", "Kim Ironhand"), **rogue, "conditions": ["Incapacitated"]})
        dm = self.desk()
        self.fight(dm, ("Ogre", 1))
        for passed, left, words_ in ((False, 5, "takes 5 (Evasion)"), (True, 0, "takes nothing (Evasion)")):
            before = {h: self.disk("characters", h)["hp"]["current"] for h in ("ann", "kim")}
            self.cast("Fireball", {**BALL, "damage": [{"amount": 10, "type": "fire"}]})
            self.shows(dm, "Fireball", ".cast-call")
            self.press(dm, "Ask for the save")
            for who in ("Ann Ashdown", "Kim Ironhand"):
                dm.click(f".call-who button:text-is('{who}')")
            dm.click(".call-form button:text-is('Ask 2')")
            for who in ("Ann Ashdown", "Kim Ironhand"):
                dm.click(f"button[aria-label='{who} {'made it' if passed else 'failed'}']")
            with self.subTest(passed=passed):
                self.assertIn(words_, dm.locator(".call-open li:has-text('Ann')").inner_text())
                self.assertNotIn("Evasion", dm.locator(".call-open li:has-text('Kim')").inner_text())
                dm.click(".call-open button:text-is('Apply to 2')")
                self.came(lambda: self.disk("characters", "kim")["hp"]["current"], before["kim"] - (5 if passed else 10))
                self.came(lambda: self.disk("characters", "ann")["hp"]["current"], before["ann"] - left)
        self.assertEqual([e["payload"]["amount"] for e in self.story("damage_taken") if e["characterId"] == "ann"], [5])
        self.assertEqual(dm.crashed, [])

    def test_a_hero_takes_two_kinds_as_one_blow(self):
        self.keep("characters", {**hero("ann", "Ann Ashdown"), "concentration": {"name": "Bless", "spellId": "bless"},
                                 "inventory": [{"id": "r", "name": "Cloak", "equipped": True, "attunement": False,
                                                "effects": [{"type": "resistance", "damageTypes": ["cold"], "types": ["cold"]}]}]})
        dm = self.desk()
        self.fight(dm, ("Ogre", 1))
        self.cast("Ice Storm", {**BALL, "damage": [{"amount": 9, "type": "bludgeoning"}, {"amount": 7, "type": "cold"}]})
        self.shows(dm, "Ice Storm", ".cast-call")
        self.press(dm, "Ask for the save")
        dm.click(".call-who button:text-is('Ann Ashdown')")
        dm.click(".call-form button:text-is('Ask 1')")
        dm.click("button[aria-label='Ann Ashdown failed']")
        dm.click(".call-open button:text-is('Apply to 1')")
        self.came(lambda: self.disk("characters", "ann")["hp"]["current"], 28 - 9 - 3)
        self.assertEqual(len(self.disk("characters", "ann")["concentrationSaves"]["due"]), 1)
        self.came(lambda: [e["payload"]["amount"] for e in self.story("damage_taken")], [12])

    def test_the_sheet_beside_the_dc(self):
        self.keep("characters", wizard())
        dm = self.desk()
        self.fight(dm, ("Ogre", 1))
        self.cast("Hold Person", {**HOLD, "dc": 14})
        self.cast("Fireball", {**BALL, "dc": 16})
        self.until(dm, "() => document.querySelectorAll('.cast-call').length === 2")
        self.shows(dm, "Kim Ironhand's sheet says DC 14 now.")
        self.assertEqual(dm.locator(".cast-call:has-text('sheet says')").count(), 1)

    def test_an_older_read_that_comes_late_takes_no_cast_away(self):
        dm = self.desk()
        self.fight(dm, ("Ogre", 1))
        held = []
        # The read of the first cast asks for the journal too, and that answer is slow.
        dm.route(re.compile(r"/api/events\?.*journal"), lambda r: r.fallback() if held else held.append(r))
        self.cast("Hold Person", HOLD)
        for _ in range(200):
            if held:
                break
            dm.wait_for_timeout(50)
        self.assertTrue(held)
        self.cast("Fireball", BALL)
        self.until(dm, "() => document.querySelectorAll('.cast-call').length === 2")
        held[0].continue_()
        dm.wait_for_timeout(800)
        # Anything that draws the Stage again shows what it knows now.
        self.assertEqual(dm.evaluate("async () => (await import('/modes/dm/runner.js')).castsWaiting().map((x) => x.spell).sort()"),
                         ["Fireball", "Hold Person"])

    def test_a_ritual_is_said_until_it_is_put_away(self):
        self.cast("Alarm", None, ritual=True, minutes=10)          # before the DM's page was opened: the Story's
        time.sleep(1)
        dm = self.desk()
        dm.wait_for_timeout(1100)
        self.assertEqual(dm.locator(".ritual-note").count(), 0)
        self.cast("Wish", None, ritual=True, minutes=99999)        # no such Ritual, so nothing is said
        self.cast("Detect Magic", None, ritual=True, minutes=10)
        self.shows(dm, "Kim Ironhand casts Detect Magic as a Ritual. 10 minutes pass.", ".ritual-note")
        self.assertEqual(dm.locator(".ritual-note").count(), 1)
        shoot(dm, "ritual", ".ritual-note")
        self.press(dm, "Put it away")
        self.assertEqual(dm.locator(".ritual-note").count(), 0)
        self.cast("Light", None)
        dm.wait_for_timeout(500)
        self.assertEqual(dm.locator(".ritual-note").count(), 0)
        self.assertEqual(dm.crashed, [])

    def test_on_a_small_screen(self):
        dm = self.desk()
        self.fight(dm, ("Hobgoblin Captain", 1), ("Ogre", 2))
        two = {**BALL, "damage": [{"amount": 28, "type": "bludgeoning"}, {"amount": 11, "type": "lightning"}]}
        self.cast("Detect Magic", None, ritual=True, minutes=10)
        self.cast("Mordenkainen's Extraordinarily Long Faithful Storm", two)
        self.cast("Hold Person", HOLD)
        self.until(dm, "() => document.querySelectorAll('.cast-call').length === 2")
        small = """(where) => { const bad = [...document.querySelectorAll(where + ' :is(button, input:not([type=checkbox]), select)')]
          .filter((b) => b.offsetParent && b.getBoundingClientRect().height < 43.5).map((b) => b.innerText || b.dataset.keep);
          return [document.documentElement.scrollWidth - innerWidth, bad]; }"""
        for step, where in (("waits", ".cast-call"), ("form", ".call-form"), ("open", ".call-open")):
            if step == "form":
                dm.locator(".cast-call button:text-is('Ask for the save')").first.click()
                dm.click(".call-picks button:text-is('Everyone')")
            if step == "open":
                dm.click(".call-form button:text-matches('^Ask ')")
            for width in (390, 360):
                dm.set_viewport_size({"width": width, "height": 800})
                dm.wait_for_timeout(150)
                with self.subTest(step=step, width=width):
                    self.assertEqual(dm.evaluate(small, where), [0, []])
                    self.assertEqual(dm.evaluate(small, ".ritual-note"), [0, []])
                shoot(dm, f"small-{step}-{width}", where)
            shoot(dm, f"small-{step}-full")


class FromTheSheet(Table):
    """The whole way, nothing posted by hand: a phone casts, the desk asks, the foes roll, it lands."""

    def tap(self, page, spell, way=None):
        """The card of the spell on the Spells page, a way to pay for it, and its button."""
        spell_card(page, spell)
        if way:
            page.click(f".action-sheet .f-ways button:has-text('{way}')")
        page.click(".action-sheet .f-main")

    def test_a_wizard_casts_and_the_foes_take_it(self):
        self.keep("characters", wizard(spells={"known": [], "prepared": ["fireball", "hold-person", "detect-magic"]}))
        dm = self.desk()
        dm.evaluate(FALLS, MID)                                  # every foe rolls an 11
        self.fight(dm, ("Ogre", 1), ("Zombie", 1), ("Stone Golem", 1))
        kim = self.open("sheet", token=self.kim)
        kim.set_viewport_size({"width": 390, "height": 844})
        kim.evaluate(FALLS, MID)                                 # each d6 a 4: 32 fire
        ann = self.open("now", token=self.ann)
        hero_page(kim, "spells")
        self.tap(kim, "Fireball")
        self.shows(kim, "The DM is asked: DEX save DC 14")
        shoot(kim, "whole-phone-cast")
        self.shows(dm, "Kim Ironhand cast Fireball: DEX save DC 14", ".cast-call")
        self.assertNotIn("sheet says", dm.inner_text(".cast-call"))
        shoot(dm, "whole-desk-waits")
        self.press(dm, "Ask for the save")
        self.assertEqual((dm.input_value("[data-keep^='call:dc:']"), dm.input_value("[data-keep^='call:damage:']"),
                          dm.input_value("[data-keep^='call:type:']")), ("14", "32", "fire"))
        dm.click(".call-picks button:text-is('Every foe')")
        shoot(dm, "whole-desk-form")
        dm.click(".call-form button:text-is('Ask 3')")
        self.shows(dm, "Advantage, Magic Resistance", ".call-open")
        shoot(dm, "whole-desk-rolled")
        shoot(kim, "whole-phone-asked")
        dm.click(".call-open button:text-matches('^Apply to 3')")
        self.came(lambda: len(self.shared().get("asked") or []), 1)
        # 11 - 1, 11 - 2 and 11 - 1 all miss 14; the zombie's 11 + 3 does not hold it against 37.
        self.assertEqual({c["name"]: c["hpMax"] - c["hp"] for c in self.shared()["combatants"] if c["kind"] != "pc"},
                         {"Ogre": 32, "Zombie": 15, "Stone Golem": 32})
        self.came(lambda: sorted((e["characterId"], e["payload"]["target"], e["payload"]["amount"]) for e in self.story("damage_dealt")),
                  [("kim", "Ogre", 32), ("kim", "Stone Golem", 32), ("kim", "Zombie", 32)])
        self.came(lambda: [e["payload"]["name"] for e in self.story("kill")], ["Zombie"])
        shoot(dm, "whole-desk-landed")
        # Ann's phone names the spell and its dice, and not the DC.
        ann.click("[data-keep='room:fight']")
        self.shows(ann, "Fireball, DEX save", ".dice-rail")
        self.assertNotIn("DC", ann.inner_text(".dice-rail"))
        shoot(kim, "whole-phone-landed")
        # A second slot on this very turn is asked about, by the desk's own mark. The
        # ids of the Story are dealt by the same dice, so those have to fall another way.
        kim.evaluate(FALLS, LOW)
        self.tap(kim, "Hold Person", "Level 3")
        kim.wait_for_selector(".action-sheet .cast-asks")
        self.assertEqual(kim.locator(".cast-asks li").all_inner_texts(),
                         ["You cast Fireball with a slot this turn. The 2024 rule is one spell slot a turn."])
        shoot(kim, "whole-phone-second")
        self.press(kim, "Cast anyway", ".action-sheet")
        self.shows(dm, "Kim Ironhand cast Hold Person: WIS save DC 14, 2 targets", ".cast-call")
        self.press(dm, "Ask for the save")                       # two foes stand, so both are ticked
        self.assertEqual(dm.locator(".call-form [aria-label='Who makes the save'] [aria-pressed='true']").count(), 2)
        shoot(dm, "whole-desk-second")
        # Who is held is asked too. The DM has not said yet, so nobody is for now.
        self.press(kim, "Nobody: it missed, or they saved", ".action-sheet")
        # A Ritual on the phone is a note on the desk.
        kim.evaluate(FALLS, HIGH)
        self.tap(kim, "Detect Magic", "Ritual, 10 minutes")
        self.press(kim, "Cast it, and let Hold Person go", ".action-sheet")
        self.shows(dm, "Kim Ironhand casts Detect Magic as a Ritual. 10 minutes pass.", ".ritual-note")
        shoot(dm, "whole-desk-ritual")
        self.assertEqual((dm.crashed, kim.crashed, ann.crashed), ([], [], []))


if __name__ == "__main__":
    unittest.main()
