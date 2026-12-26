"""The DM's desk for the drawer when two windows press at once, and when an
answer is lost on the way: no look is left without its truth, and no press
makes a thing nobody asked for.

The shipped modules run in node over the store in memory. The second window's
press is run inside the first one's save, which is where it does its harm.
"""
import json
import unittest

from tests.test_items import NODE, ask

DESK = """
globalThis.localStorage = globalThis.sessionStorage = { getItem: () => null, setItem() {}, removeItem() {} };
globalThis.document = { documentElement: { dataset: {} }, addEventListener() {}, querySelector: () => null };
const { MemoryAdapter, initDb, db } = await import(app + 'core/db.js');
const panel = await import(app + 'modes/dm/drawer-panel.js');
const { newRecord } = await import(app + 'modes/dm/drawer.js');
const { makeItem } = await import(app + 'modes/shop/making.js');
const books = { equipment: await read('compendium/equipment.json'), items: await read('compendium/magic-items.json') };
const store = new MemoryAdapter();
await initDb({ inject: store });
const RECIPE = { base: 'ring', properties: [{ id: 'ward-1' }, { id: 'climb' }], quirk: { id: 'hums' } };
const { item: RING } = makeItem(RECIPE, books);
const cover = { name: 'Grey band', text: '' };
await db.put('campaigns', { id: 'c', name: 'C', active: true, day: 3 });
for (const id of ['ann', 'bo']) await db.put('characters', { id, name: id === 'ann' ? 'Ann' : 'Bo', campaignId: 'c', classes: [], inventory: [] });
const make = async () => (await db.add('drawer', newRecord({ thing: RING, made: RECIPE, campaignId: 'c' }))).record.id;
// Puts its own function before the store's; `real` is the call as it is.
const spoil = (name, fn) => { store[name] = (...args) => fn(() => MemoryAdapter.prototype[name].apply(store, args), ...args); };
const mend = () => { for (const name of ['put', 'add', 'get', 'del', 'list']) delete store[name]; };
const once = (work) => { let done = false; return async () => { if (!done) { done = true; await work(); } }; };
const packs = async () => (await db.list('characters')).map((h) => h.inventory.map((i) => i.name));
/** The end of it, and what "Say what it is" says to whoever holds a look. */
const end = async () => {
  mend();
  const records = (await db.list('drawer')).map((r) => r.state).sort();
  const held = await packs();
  for (const r of (await db.list('drawer')).filter((x) => x.state === 'veiled')) await panel.sayOut(r.id);
  return { records, held, told: await packs() };
};
"""
TRUE = "Watchful Ring of the Gecko"


@unittest.skipUnless(NODE, "needs node")
class TwoWindows(unittest.TestCase):
    def press(self, script):
        return ask(DESK + script)

    def knows(self, got, records=("veiled",)):
        self.assertEqual(got["records"], list(records))
        self.assertEqual(got["held"], [["Grey band"], []])
        self.assertEqual(got["told"], [[TRUE], []], "the truth could still be said")

    def test_pressed_between_the_two_saves_of_a_gift(self):
        for away in ("takeBack", "throwAway"):
            for when in ("before", "after"):
                with self.subTest(away, when=when):
                    self.knows(self.press("""
                      const id = await make();
                      const other = once(() => panel.%s(id));
                      spoil('put', async (real, kind) => {
                        if (kind !== 'characters') return real();
                        if ('%s' === 'before') await other();
                        const out = await real();
                        await other();
                        return out;
                      });
                      await panel.giveOut(id, 'ann', { cover, books });
                      console.log(JSON.stringify(await end()));""" % (away, when)))

    def test_the_look_lands_while_the_other_window_is_past_its_own_look(self):
        """The other window has counted who holds it, none, and has not written yet."""
        for away in ("takeBack", "throwAway"):
            with self.subTest(away):
                self.knows(self.press("""
                  const id = await make();
                  let land; let landed; let looked;
                  const hold = new Promise((r) => { land = r; }); const there = new Promise((r) => { landed = r; });
                  const reached = new Promise((r) => { looked = r; });
                  spoil('put', async (real, kind) => {
                    if (kind === 'characters') { looked(); await hold; return real(); }
                    return real();
                  });
                  const gift = panel.giveOut(id, 'ann', { cover, books });
                  await reached;
                  let lists = 0;
                  spoil('list', async (real, kind) => {
                    const out = await real();
                    if (kind === 'chests' && (lists += 1) === 1) { land(); await gift; }
                    return out;
                  });
                  const other = await panel.%s(id);
                  if (other.ok) throw new Error('it was said to be done');
                  console.log(JSON.stringify(await end()));""" % away))

    def test_given_between_the_look_and_the_delete(self):
        self.knows(self.press("""
          const id = await make();
          const gift = once(() => panel.giveOut(id, 'ann', { cover, books }));
          let first = true;
          spoil('get', async (real, kind) => { const out = await real(); if (kind === 'drawer' && first) { first = false; await gift(); } return structuredClone(out); });
          const out = await panel.throwAway(id);
          if (out.ok) throw new Error('it was thrown away');
          console.log(JSON.stringify(await end()));"""))

    def test_gone_to_another_hero_meanwhile_each_gift_has_its_truth(self):
        got = self.press("""
          const id = await make();
          const other = once(async () => { await panel.takeBack(id); await panel.giveOut(id, 'bo', { cover, books }); });
          spoil('put', async (real, kind, rec) => { if (kind === 'characters' && rec.id === 'ann') await other(); return real(); });
          await panel.giveOut(id, 'ann', { cover, books });
          console.log(JSON.stringify(await end()));""")
        self.assertEqual(got, {"records": ["veiled", "veiled"], "held": [["Grey band"], ["Grey band"]], "told": [[TRUE], [TRUE]]})

    def test_thrown_away_as_before_and_a_delete_that_fails_keeps_it(self):
        got = self.press("""
          const seen = [];
          for (const how of ['fails', 'lost', 'fine']) {
            const id = await make();
            if (how !== 'fine') spoil('del', async (real) => { if (how === 'lost') await real(); throw new Error('no'); });
            const { ok } = await panel.throwAway(id);
            mend();
            seen.push([how, ok, (await db.get('drawer', id))?.state ?? null]);
          }
          console.log(JSON.stringify(seen));""")
        self.assertEqual(got, [["fails", False, "waiting"], ["lost", True, None], ["fine", True, None]])


@unittest.skipUnless(NODE, "needs node")
class TheAnswerIsLost(unittest.TestCase):
    # The add lands and says nothing; with `blind`, nobody can look after it either.
    LOSE = """
      const lose = (blind) => {
        let landed = false;     // add() looks before it writes, so the look goes blind only then
        spoil('add', async (real, kind) => { await real(); if (kind === 'drawer') { landed = true; throw new Error('no answer'); } });
        if (blind) spoil('get', async (real, kind) => { if (kind === 'drawer' && landed) throw new Error('gone'); return real(); });
      };
      await panel.readDrawer();
      const press = { veiled: () => panel.giveVeiled(RING, 'ann', { cover, books }), made: () => panel.keepMade(RECIPE) };
    """

    def test_a_new_thing_is_in_the_drawer_once(self):
        for what, state in (("veiled", "veiled"), ("made", "waiting")):
            for blind in (False, True):
                with self.subTest(what, blind=blind):
                    got = ask(DESK + self.LOSE + """
                      lose(%s);
                      const first = await press.%s();
                      mend();
                      if ((await db.list('drawer')).length !== 1) throw new Error('the first press did not land');
                      const second = first.ok ? null : await press.%s();
                      console.log(JSON.stringify({ first, second, states: (await db.list('drawer')).map((r) => r.state), packs: await packs() }));
                    """ % (json.dumps(blind), what, what))
                    self.assertEqual(got["states"], [state])
                    self.assertEqual(got["packs"], [["Grey band"] if what == "veiled" else [], []])
                    if blind:
                        self.assertFalse(got["first"]["ok"])
                        self.assertIn("not known", got["first"]["say"])
                        self.assertTrue(got["second"]["ok"])
                    else:
                        self.assertTrue(got["first"]["ok"])

    def test_one_that_was_changed_meanwhile_is_not_the_one_asked_for(self):
        got = ask(DESK + self.LOSE + """
          lose(true);
          await press.made();
          mend();
          const [was] = await db.list('drawer');
          await panel.keepMade({ ...RECIPE, name: 'Another one' }, was.id);
          const { ok } = await press.made();
          console.log(JSON.stringify([ok, (await db.list('drawer')).length]));""")
        self.assertEqual(got, [True, 2])

    def test_two_presses_that_are_answered_make_two(self):
        got = ask(DESK + self.LOSE + """
          await press.made(); await press.made();
          console.log(JSON.stringify((await db.list('drawer')).length));""")
        self.assertEqual(got, 2)

    def test_a_refused_one_is_said_and_made_once_by_the_next_press(self):
        got = ask(DESK + self.LOSE + """
          spoil('add', () => { throw new Error('the disk is full'); });
          const { ok, say } = await press.made();
          mend();
          await press.made();
          console.log(JSON.stringify([ok, say, (await db.list('drawer')).length]));""")
        self.assertEqual(got, [False, "the disk is full", 1])

    def test_a_gift_nobody_can_say_the_start_of_is_not_called_unsaved(self):
        got = ask(DESK + """
          const id = await make();
          let landed = false;
          spoil('put', async (real, kind) => { const out = await real(); if (kind === 'drawer') { landed = true; throw new Error('no answer'); } return out; });
          spoil('get', async (real, kind) => { if (kind === 'drawer' && landed) throw new Error('gone'); return real(); });
          const { ok, say } = await panel.giveOut(id, 'ann', { cover, books });
          mend();
          console.log(JSON.stringify([ok, say, (await db.get('drawer', id)).state, (await packs())[0]]));""")
        self.assertEqual([got[0], got[2], got[3]], [False, "veiled", []])
        self.assertIn("not known if it left the drawer", got[1])


@unittest.skipUnless(NODE, "needs node")
class WhatItLooksToBeWorth(unittest.TestCase):
    def test_coin_is_counted_as_the_purse_counts_it(self):
        """What is smaller than a copper piece is not rounded away: it is refused."""
        got = ask(DESK + """
          const w = panel.worthFrom;
          console.log(JSON.stringify([w('', 'gp') === undefined, w(' ', 'gp') === undefined, w('2.5', 'gp'), w('0.29', 'gp'), w('1.15', 'gp'), w('3', 'sp'), w('0', 'gp'), w('2', 'pp'),
            Number.isInteger(w('0.001', 'gp')), Number.isInteger(w('ten', 'gp')), Number.isInteger(w('', 'gp', true))]));""")
        self.assertEqual(got, [True, True, 250, 29, 115, 30, 0, 2000, False, False, False])


if __name__ == "__main__":
    unittest.main()
