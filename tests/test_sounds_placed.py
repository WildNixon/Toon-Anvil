"""Where the sounds of sets D and F are heard, by whom, and what a sound must not tell."""
import unittest

from tests import _ear as ear
from tests.test_v37_fight import FALLS, Table, setUpModule, tearDownModule  # noqa: F401  (the browser is lent)
from tests.test_words import Screens

PLAY = "async (id) => (await import('/core/sfx.js')).play(id)"


class Choosing(Screens):
    def test_by_damage_and_by_school(self):
        page = self.open("sheet")
        got = page.evaluate("""async () => { const s = await import('/core/sfx.js');
          s.spellIs({ name: 'A', school: 'Evocation' }); s.spellIs({ name: 'B', school: 'moon' });
          return [['Slashing', 'poison', 'fire', '2', 'moon', null, undefined].map(s.hitOf),
            [[{ amount: 3, type: 'slashing' }, { amount: 9, type: 'cold' }], [], [{ amount: 4 }], [{ amount: 5, type: 'fire' }, { amount: 5, type: 'acid' }]].map(s.hitOf),
            ['A', 'B', 'C', undefined].map(s.castOf)]; }""")
        self.assertEqual(got, [["hit-slash", "hit-acid-poison", "hit-fire", "hit", "hit", "hit", "hit"],
                               ["hit-cold", "hit", "hit", "hit-fire"], ["spell-evocation", "spell-cast", "spell-cast", "spell-cast"]])

    def test_without_a_file_it_is_as_it_was(self):
        page = self.open("sheet")
        ear.listen(page)
        got = {i: page.evaluate(PLAY, i) for i in ("hit-fire", "spell-illusion", "wild-magic", "chase", "card-drawn", "session-end", "dice-2", "worsens", "known", "travel", "breaks", "coins-2")}
        said = {i: r.get("id") for i, r in got.items()}
        self.assertEqual(said, {"hit-fire": "hit", "spell-illusion": "spell-cast", "wild-magic": "dice", "chase": "dice", "card-drawn": "dice", "session-end": "table-closed",
                                "dice-2": "dice", "worsens": None, "known": None, "travel": None, "breaks": None, "coins-2": None})

    def test_a_file_nobody_can_play_leaves_the_plain_one(self):
        ear.fill(self.sandbox, "hit-fire", "hit-2", body=b"ID3 this is no sound")
        page = self.open("sheet")
        ear.listen(page)
        self.assertEqual([page.evaluate(PLAY, i)["id"] for i in ("hit-fire", "hit", "hit", "hit")], ["hit"] * 4)

    def test_more_of_the_same_take_turns(self):
        ear.fill(self.sandbox, "dice-2", "dice-3", "coins-2")
        page = self.open("sheet")
        ear.listen(page)
        got = page.evaluate("""async () => { const s = await import('/core/sfx.js'); const real = Math.random; const out = [];
          for (const x of [0, 0.34, 0.99]) { Math.random = () => x; out.push(s.play('dice').id); }
          out.push(s.play('coins').id ?? null); Math.random = () => 0; out.push(s.play('coins').id ?? null); Math.random = real; return out; }""")
        self.assertEqual(got, ["dice", "dice-2", "dice-3", "coins-2", None])

    def test_what_a_phone_hears_of_its_own_hero(self):
        ear.fill(self.sandbox)
        self.host()
        kim = self.join(self.code, "Kim")["token"]
        self.post("/api/table/claim", {"characterId": "kim"}, token=kim)
        page = self.open("sheet", token=kim)
        ear.listen(page)
        got = page.evaluate("""async () => {
          const { heroMoved } = await import('/ui/cards-live.js'); const { getState } = await import('/core/store.js');
          const hero = getState().character; const wait = (n) => new Promise((r) => setTimeout(r, n));
          const e = (id, more = {}) => ({ id, name: 'E', rules: [], from: { name: 'x' }, ...more });
          const look = { id: 'r', name: 'A grey ring', qty: 1, veil: 'v1' };
          const out = {}; const go = async (name, was, now, ms = 0) => { heroMoved({ ...hero, ...was }, { ...hero, ...now }); await wait(ms); out[name] = window.heard.splice(0); };
          await go('known', { inventory: [look] }, { inventory: [{ id: 'r', name: 'Ring of Ice', qty: 1 }] });
          await go('look', { inventory: [look] }, { inventory: [{ ...look, name: 'A greyer ring' }] });
          await go('soon', { effects: [e('a')] }, { effects: [] });
          await go('ended', { effects: [] }, { effects: [] }, 1100);
          await go('over', { effects: [e('a')] }, { effects: [e('a', { over: { why: 'time' } })] }, 1100);
          await go('off', { effects: [e('a')] }, { effects: [] });
          await go('step', { effects: [] }, { effects: [e('b')] }, 1100);
          return out; }""")
        self.assertEqual(got, {"known": ["known"], "look": [], "soon": [], "ended": ["effect-ends"], "over": ["effect-ends"], "off": [], "step": ["blessing"]})
        self.assertEqual(page.crashed, [])

    def test_the_story_as_it_is_written_here(self):
        ear.fill(self.sandbox)
        page = self.open("sheet")
        ear.listen(page)
        got = page.evaluate("""async () => { const { heard } = await import('/core/events.js'); Math.random = () => 0;
          const s = await import('/core/sfx.js'); s.spellIs({ name: 'Mist', school: 'conjuration' });
          const say = (t, p) => { heard(t, p, { characterId: 'kim' }); return window.heard.splice(0); };
          return [say('damage_taken', { amount: 3, damageType: 'cold' }), say('damage_taken', { amount: 3 }), say('damage_taken', { amount: 3, via: 'dm' }), say('spell_cast', { spell: 'Mist' }),
            say('spell_cast', { level: 1, slotUsed: true }), say('item_lost', { item: 'x' }), say('promise_made', {}), say('promise_broken', {}), say('promise_kept', {})]; }""")
        self.assertEqual(got, [["hit-cold"], ["hit"], [], ["spell-conjuration"], ["spell-cast"], ["breaks"], ["promise"], ["promise-broken"], []])

    def test_the_end_of_the_evening(self):
        ear.fill(self.sandbox)
        for started in (True, False):
            with self.subTest(started=started):
                self.host(started=started)
                kim = self.join(self.code, "Kim")["token"]
                phone = self.open("sheet", token=kim)
                dm = self.open("lobby", role="dm", token=self.dm)
                dm.on("dialog", lambda d: d.accept())
                for page in (phone, dm):
                    ear.listen(page)
                self.press(dm, "Close the table")
                self.until(phone, "() => window.heard.length > 0")
                self.assertEqual(ear.heard(phone), ["session-end" if started else "table-closed"])
                self.told(dm, "The table is closed")
                self.assertEqual(ear.heard(dm), ["session-end"] if started else [])
                phone.close()
                dm.close()


class AtTheDesk(Table):
    def lay(self, rules, hidden=None):
        got = self.put("/api/campaigns/c", {**self.disk("campaigns", "c"), "tableRules": {"v": 1, "seen": 7, "set": rules, "own": []}}, token=self.dm)
        self.assertEqual(got.status // 100, 2, got.raw)
        if hidden:
            self.keep("rules-dm", {"id": "c", "hidden": {"set": hidden, "own": []}})

    def screen(self, tab):
        ear.fill(self.sandbox)
        dm = self.open("dm-screen", role="dm", token=self.dm)
        dm.set_viewport_size({"width": 1280, "height": 900})
        dm.evaluate("(t) => { location.hash = `#dm-screen/${t}`; }", tab)
        dm.wait_for_function("async () => (await import('/core/store.js')).getState().tableRules")
        ear.listen(dm)
        return dm

    def test_a_blow_is_heard_once_and_by_its_kind(self):
        ear.fill(self.sandbox)
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        ear.listen(dm)
        got = dm.evaluate("""async () => { const r = await import('/modes/dm/runner.js'); Math.random = () => 0; const out = [];
          const kim = r.state.combatants.find((c) => c.characterId === 'kim'); const foe = r.state.combatants.find((c) => c.side === 'enemy');
          const go = async (...x) => { await r.blow(...x); await new Promise((f) => setTimeout(f, 400)); out.push(window.heard.splice(0)); };
          await go(kim.id, -2, 'fire'); await go(kim.id, -2); await go(foe.id, -1, 'slashing'); await go(kim.id, 1);
          await go(foe.id, -3, null, { parts: [{ amount: 1, type: 'fire' }, { amount: 2, type: 'necrotic' }] });
          await go(kim.id, -1, null, { quiet: true, parts: [{ amount: 1, type: 'cold' }] });
          return out; }""")
        self.assertEqual(got, [["hit-fire"], ["hit"], ["hit-slash"], ["heal"], ["hit-necrotic"], []])
        self.assertEqual(dm.crashed, [])

    def test_the_party_moves_on(self):
        ear.fill(self.sandbox)
        self.keep("campaigns", {**self.disk("campaigns", "c"), "regions": [{"id": "r1", "name": "Salt March"}, {"id": "r2", "name": "High Moor"}], "currentRegionId": "r1"})
        dm = self.open("dm-deck", role="dm", token=self.dm)
        ear.listen(dm)
        if not dm.locator("button:text-is('Move party here'):visible").count():
            dm.locator("[data-keep='open:regions']").click()
        dm.locator("button:text-is('Move party here')").first.click()
        self.came(lambda: self.disk("campaigns", "c")["currentRegionId"], "r2")
        self.told(dm, "The party crossed into High Moor")
        self.assertEqual(ear.heard(dm), ["travel"])

    def roll(self, dm, table, n=1):
        dm.click(f"main [data-keep='table:roll:{table}']")
        self.until(dm, "(n) => document.querySelectorAll('.table-came').length === n", n)
        return ear.heard(dm)

    def test_rolls_that_have_a_sound_and_a_rule_that_only_the_dm_knows(self):
        on = {"on": True}
        self.lay({r: on for r in ("wild-magic", "odd-tables", "chases", "lingering-injuries")})
        dm = self.screen("campaign")
        dm.evaluate(FALLS, 0.0)                      # the first of the dice's three clips, and a wound that lays something is looked for below
        self.assertEqual(self.roll(dm, "wild-magic", 1), ["wild-magic"])
        self.assertEqual(self.roll(dm, "odd-deck", 2), ["card-drawn"])
        self.assertEqual(self.roll(dm, "chase-town", 3), ["chase"])
        self.assertEqual(self.roll(dm, "chase-town", 4), ["dice"], "the same chase goes on")
        dm.select_option("[data-keep='table:for']", "hero:kim")
        dm.evaluate(FALLS, 0.77)
        ear.heard(dm)
        self.roll(dm, "injuries", 5)
        dm.click(".table-came button:has-text('Give Kim Ironhand')")
        self.shows(dm, "Kim Ironhand has it: Hurt hand", ".table-came")
        self.assertEqual(ear.heard(dm), ["injury"])
        self.assertEqual(dm.crashed, [])

    def test_a_secret_rule_is_dice_like_any_other(self):
        on = {"on": True}
        self.lay({}, hidden={r: on for r in ("wild-magic", "odd-tables", "chases", "lingering-injuries")})
        dm = self.screen("campaign")
        dm.evaluate(FALLS, 0.0)
        for n, table in enumerate(("wild-magic", "odd-deck", "chase-town"), 1):
            self.assertEqual(self.roll(dm, table, n), ["dice"], table)

    def test_an_affliction_and_the_step_that_only_the_dm_knows(self):
        self.lay({"diseases": {"on": True}})
        dm = self.screen("campaign")
        dm.click("[data-keep='scr:fold:cling'] > summary")
        dm.select_option("[data-keep='ill:hero']", "kim")
        dm.select_option("[data-keep='ill:thing']", label="Grey fever")
        dm.click("[data-keep='ill:give']")
        self.shows(dm, "Shivers. Nobody else would notice.", "[data-keep='scr:fold:cling']")
        step = lambda: [x["step"] for x in self.disk("rules-dm", "c").get("ill", [])]
        said = []
        for words, want in (("Worse", [2]), ("Better", [1]), ("It is over", [])):
            dm.click(f"main .ill button:text-is('{words}')")
            self.came(step, want)
            self.until(dm, "() => !document.querySelector('main .ill') || !document.querySelector('main .ill').innerText.includes('Their sheet does not show it')")
            dm.wait_for_timeout(500)
            said.append(ear.heard(dm))
        self.assertEqual(said, [["worsens"], ["mends"], []], "the last step was one that nobody else knows of")
        self.assertEqual(dm.crashed, [])


if __name__ == "__main__":
    unittest.main()
