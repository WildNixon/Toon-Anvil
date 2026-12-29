"""What a hero can play in a talk, what they bring to a roll, and which moves wait.

The app's own files run in node, against a real server where one is asked.

Run: python3 -m unittest tests.test_scene_hand
"""
from __future__ import annotations

import unittest

import tests.test_v37_fix_rules as sheets
import tests.test_words as words
from tests.test_scene_twice import Node, move, ready

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

AT = "2026-12-24T10:00:00.000Z"


class OwnRoll(unittest.TestCase):
    """Out of a sheet that derive() made, so that nothing here knows a spell."""
    node = sheets.TheSheet.node

    def rolls(self, *effects, skill="persuasion", **more):
        return self.node("""const { ownRoll } = await import(`${at}/app/core/scenes.js`);
          const h = hero('fighter', 1, lay(...given.effects), { skills: ['persuasion'], ...given.more });
          return ownRoll(derive(h, sources), given.skill);""", effects=list(effects), skill=skill, more=more)

    def test_the_number_and_nothing_else(self):
        got = self.rolls()
        self.assertEqual((got["up"], got["down"], got["dice"]), ([], [], []))
        self.assertGreaterEqual(got["mod"], 4, "Charisma 18")
        nobody = self.node("const { ownRoll } = await import(`${at}/app/core/scenes.js`); return [ownRoll(null, 'insight'), ownRoll({ skills: {} }, 'x')];")
        self.assertEqual(nobody, [{"mod": 0, "up": [], "down": [], "dice": []}] * 2)

    def test_guidance_is_for_the_skill_it_was_laid_for(self):
        on = self.rolls(["guidance", {"choice": "persuasion"}])
        self.assertEqual([(d["dice"], d["less"]) for d in on["dice"]], [("1d4", False)])
        self.assertEqual(self.rolls(["guidance", {"choice": "insight"}])["dice"], [])

    def test_bless_is_for_attacks_and_saves(self):
        self.assertEqual(self.rolls("bless")["dice"], [])

    def test_what_leans(self):
        self.assertEqual(len(self.rolls(["enhance-ability", {"choice": "cha"}])["up"]), 1)
        self.assertEqual(self.rolls(["enhance-ability", {"choice": "str"}])["up"], [])
        for condition in ("Frightened", "Poisoned"):
            got = self.rolls(conditions=[condition])
            self.assertEqual((got["up"], len(got["down"])), ([], 1), condition)

    def test_exhaustion_is_in_the_number(self):
        self.assertEqual(self.rolls(exhaustion=2)["mod"], self.rolls()["mod"] - 4)

    def test_a_help_for_the_next_check_stays_out_of_a_talk(self):
        got = self.node("""const { ownRoll } = await import(`${at}/app/core/scenes.js`);
          const next = [{ id: 'h', name: 'Help: Persuasion' }];
          const skill = (up) => ({ skills: { persuasion: { mod: 4, tilt: { up, down: [] }, dice: [], next } } });
          return [ownRoll(skill(['Help: Persuasion']), 'persuasion').up, ownRoll(skill(['Help: Persuasion', 'Enhance Ability']), 'persuasion').up];""")
        self.assertEqual(got, [[], ["Enhance Ability"]])

    def test_reliable_talent_counts_in_a_talk(self):
        got = self.node("""const { lift, ownRoll } = await import(`${at}/app/core/scenes.js`);
          const d = derive(hero('rogue', 7, [], { skills: ['persuasion'] }), sources);
          return [lift([4, 15], ownRoll(d, 'persuasion')), lift([4, 15], ownRoll(d, 'arcana')), ownRoll(d, 'persuasion').floor];""")
        self.assertEqual(got[:2], [[10, 15], [4, 15]])
        self.assertIn("Reliable Talent", got[2]["from"])


class TheHand(Node):
    def test_all_of_it_in_its_order(self):
        def ev(i, kind, hero="ann", to="party", **payload):
            return {"id": i, "ts": AT, "type": kind, "characterId": hero, "for": to, "payload": payload}

        events = [ev("p1", "promise_kept", to_="x", what="the bridge"), ev("p2", "promise_kept", **{"to": "party"}),
                  ev("s1", "secret_learned", what="Old", threadKey="k1"), ev("s2", "secret_learned", to="me", what="Mine alone"),
                  ev("s3", "secret_learned", what="Told already", threadKey="k3"), ev("s4", "secret_learned", what="  "),
                  ev("s5", "secret_learned", "bo", what="Not hers"), ev("s6", "secret_learned", to="dm", what="Newest"),
                  ev("u1", "secret_used", "bo", what="other words", threadKey="k3"), ev("m1", "promise_made", what="still open"),
                  ev("f1", "encounter_end", None, outcome="lost"), ev("f2", "encounter_end", None, outcome="won")]
        events[0]["payload"] = {"to": "Odo", "what": "the bridge"}
        events[1]["payload"] = {"what": "to nobody"}
        got = self.node("""
          const pages = [{ id: 'h1', kind: 'handout', name: 'A map', createdAt: '2026-12-01' }, { id: 'h2', kind: 'handout', name: 'A letter', createdAt: '2026-12-05' },
            { id: 'l1', kind: 'lore', name: 'The marsh' }, { id: 'h3', kind: 'handout', name: '' }];
          const given_ = [{ id: 't1', heroId: 'ann', kind: 'prep', text: 'Read the ledger' }, { id: 't2', heroId: 'bo', kind: 'prep', text: 'No' }];
          const all = t.handOf({ events: given.events, pages, heroId: 'ann', given: given_ });
          const less = t.handOf({ events: given.events, pages, heroId: 'ann', given: given_, played: ['t1', 's2', 'h1', 'f2'] });
          const lost = t.handOf({ events: given.events.slice(0, -1), heroId: 'ann' });
          say([all, less.map((x) => x.id), lost.map((x) => x.id), t.handOf({ heroId: 'ann' })]);""", events=events)
        self.assertEqual([(t["id"], t["kind"], t["text"], t["onlyMine"]) for t in got[0]], [
            ("t1", "prep", "Read the ledger", False), ("s6", "secret", "Newest", False), ("s2", "secret", "Mine alone", True),
            ("s1", "secret", "Old", False), ("h2", "evidence", "A letter", False), ("h1", "evidence", "A map", False),
            ("p1", "favour", "Kept a promise to Odo: the bridge", False), ("f2", "force", "Won the last fight", False)])
        self.assertEqual(got[1], ["s6", "s1", "h2", "p1"])
        self.assertEqual(got[2], ["s6", "s2", "s1", "p1"], "the last one was lost")
        self.assertEqual(got[3], [])

    def test_only_what_this_seat_was_sent(self):
        """The phone of another player makes the hand of the same hero out of less."""
        self.send(*({"id": f"s{i}", "ts": AT, "type": "secret_learned", "characterId": "ann", "campaignId": "camp-x", "v": 2, "for": to,
                     "payload": {"what": f"what {i}"}} for i, to in enumerate(("me", "dm", "party"))))
        hand = "say(t.handOf({ events: await db.queryEvents({ limit: 0 }), heroId: 'ann' }).map((x) => x.id));"
        self.assertEqual([self.node(hand, token=who) for who in ("ann", "bo", "dm")], [["s2", "s1", "s0"], ["s2"], ["s2", "s1"]])

    def test_what_the_dm_ticked_is_laid_over_a_move(self):
        got = self.node("""
          const s = { leans: { ann: { up: ['A favour owed'], down: ['Rain'], off: ['Poisoned', 'Help'], attitude: 'hostile' } } };
          const line = { id: 'mv-1', heroId: 'ann', approach: 'appeal', stance: 'sincere', find: null, claim: ' ', token: { kind: 'prep', text: 'x' },
            lean: { up: ['Help', 'Enhance Ability'], down: ['Poisoned', 'Rain'] }, attitude: 'friendly', help: 'yes' };
          say([t.moveFor(s, line), t.moveFor({}, { heroId: 'bo', approach: 'appeal', stance: 'sincere', attitude: 'friendly', token: { id: 's1', kind: 'secret', text: 'y' } })]);""")
        self.assertEqual(got[0], {"id": "mv-1", "heroId": "ann", "approach": "appeal", "stance": "sincere", "find": None, "claim": None, "help": False,
                                  "token": {"kind": "prep", "text": "x", "id": "mv-1"}, "attitude": "hostile",
                                  "lean": {"up": ["Enhance Ability", "A favour owed"], "down": ["Rain"]}})
        self.assertEqual((got[1]["id"], got[1]["attitude"], got[1]["lean"], got[1]["token"]["id"]), (None, None, None, "s1"))

    def test_who_may_prepare(self):
        got = self.node("""
          const token = (heroId, sessionId, kind = 'prep') => ({ id: 'x', heroId, sessionId, kind, text: 'x' });
          const scenes = [{ state: 'done', tokens: [token('ann', 's1')] }, { state: 'live', tokens: [token('bo', 's2'), token('cy', 's2', 'evidence')] }, { state: 'ready' }];
          say([[['ann'], 's1'], [['ann'], 's2'], [['cy', 'bo'], 's2'], [['cy'], 's2'], [['ann'], null], [['bo'], null]].map((a) => t.mayPrepare(scenes, ...a)));""")
        self.assertEqual(got, [False, True, False, True, True, False], "once in a session, and with none open once in the talk that is on")

    def test_which_talk_is_on(self):
        got = self.node("""
          const row = (id, state, campaignId, liveAt) => ({ id, state, campaignId, liveAt });
          const rows = [row('a', 'ready', 'c'), row('b', 'live', 'c', '2'), row('d', 'live', 'c', '1'), row('e', 'live', null, '1'), { id: 'x', _error: 'unreadable', campaignId: 'c' }, null];
          say([t.liveOf(rows, 'c').id, t.liveOf(rows, { id: 'c' }).id, t.liveOf(rows, null).id, t.liveOf(rows, 'other'), t.scenesOf(rows, 'c').map((s) => s.id)]);""")
        self.assertEqual(got, ["d", "d", "e", None, ["a", "b", "d"]])

    def test_an_id_says_nothing(self):
        got = self.node("say(Array.from({ length: 200 }, () => t.newScene({ campaignId: 'camp-x', title: 'Baron Vex', cast: ['npc-vex'] }).id));")
        self.assertEqual(len(set(got)), 200)
        for i in got:
            self.assertRegex(i, "^scn-[a-z2-9]{10}$")

    def test_the_moves_are_there_after_the_whole_story_was_read(self):
        """The Story leaves them out, so what is chosen from it would find none."""
        self.keep("scenes", ready(state="live", liveAt=AT))
        self.send(move(1))
        got = self.node("""const e = await import(`${given.app}/core/events.js`);
          await e.wholeLog(); say((await e.logOf(['social_move'])).map((x) => x.id));""")
        self.assertEqual(got, ["mv-ann-1"])


class InTheStory(Node):
    def test_what_each_line_says(self):
        got = self.node("""
          const e = await import(`${given.app}/core/events.js`);
          const line = (type, payload) => e.describe(type, payload);
          say([line('social_end', { sceneId: 's', title: 'The mill' }), line('social_end', { title: 'The mill', deal: 1 }), line('rumour_heard', { what: 'Word is out' }),
            line('social_turn', { n: 2, approach: 'appeal', stance: 'sincere', result: 'won', dc: 15, total: 17 }), line('social_turn', { n: 2, back: true }),
            e.openThreads([{ id: 'r', ts: '1', type: 'rumour_heard', payload: { what: 'Word is out', threadKey: 'rumour:s' } }]).map((x) => [x.kind, x.key])]);""")
        self.assertEqual(got, ["The talk is over: The mill", "The talk is over: The mill. A no", "Word is out",
                               "Talk, turn 2: appeal, sincere. 17 against DC 15, it worked", "Talk, turn 2: taken back", [["rumour", "rumour:s"]]])

    def test_the_steps_of_a_talk_are_in_no_total(self):
        got = self.node("""
          const e = await import(`${given.app}/core/events.js`);
          const ev = (type, sessionId, cat) => ({ id: type, ts: '2026-12-24T10:00:00.000Z', type, cat, sessionId, payload: {} });
          const some = [ev('journal', 's1', 'rp'), ev('social_end', 's1', 'world')];
          const more = [...some, ev('social_turn', 's2', 'world'), ev('social_move', 's3', 'social')];
          say([JSON.stringify(e.summarise(some)) === JSON.stringify(e.summarise(more)), more.map(e.isPlay)]);""")
        self.assertEqual(got, [True, [True, False, False, False]])


class OnRoleplay(words.Screens):
    def test_a_rumour_is_in_a_column_of_its_own(self):
        self.log = [{"id": "scn-a:rumour", "ts": AT, "type": "rumour_heard", "campaignId": None,
                     "payload": {"what": "Word is that Maren took them in", "threadKey": "rumour:scn-a"}, "summary": "Word is that Maren took them in"}]
        self.assertEqual(self.post("/api/events", self.log).status, 200)
        page = self.page(role="player", last="kim")
        page.goto(f"{self.base}/#rp")
        # A phone has one list, and each row of it says what it is.
        page.wait_for_selector("[data-end='rumour']")
        rows = page.locator("[data-end]:has-text('Word is that Maren took them in')")
        self.assertEqual((rows.count(), rows.first.get_attribute("data-end")), (1, "rumour"))
        self.assertIn("A rumour", rows.first.inner_text())


if __name__ == "__main__":
    unittest.main()
