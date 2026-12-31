"""What is kept, and who gets to see it: backups, a sandbox's party chest, and
an adventure that is joined, taken back, sold and opened.

The pure rules run in node. What a DM presses runs in a browser on the
adventure of test_v361_adventure.py.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from unittest import mock

import serve
import tests.test_words as words
from tests._harness import LiveServer
from tests.test_v361_adventure import BOX, MILL, Mill, beast, part, text

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

YARD, WHEEL = "1. The Traitor's Yard", "2. The Wheel"


@unittest.skipUnless(shutil.which("node"), "node is not here")
class Rules(unittest.TestCase):
    def node(self, body, given=None):
        js = """
          import { readFileSync } from 'node:fs';
          const at = process.argv[1];
          const given = JSON.parse(readFileSync(0, 'utf8'));
          globalThis.localStorage = globalThis.sessionStorage = { getItem: () => null, setItem() {}, removeItem() {} };
          const { MemoryAdapter } = await import(`${at}/core/db.js`);
          const t = await import(`${at}/core/transfer.js`);
          const bare = async (store, kind) => (await store.list(kind)).map(({ updatedAt, ...r }) => r);
        """ + body
        done = subprocess.run(["node", "--input-type=module", "-e", js, (serve.ROOT / "app").as_uri()], capture_output=True, text=True, encoding="utf-8",
                              timeout=60, input=json.dumps(given))
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_an_older_app_refuses_what_it_would_leave_out(self):
        """3.6.1 reads up to 2 and takes only the kinds it knows."""
        hero = {"id": "ann", "name": "Ann"}
        cases = {
            "nothing": ({}, 1), "hero": ({"characters": [{**hero, "effects": []}]}, 1), "fight": ({"encounters": [{"id": "current", "effects": {"r1": []}}]}, 1),
            "item": ({"custom-items": [{"id": "bell"}]}, 1), "page": ({"pages": [{"id": "pg-1"}]}, 2), "prep": ({"preps": [{"id": "p"}]}, 2),
            "trade": ({"trades": [{"id": "t"}]}, 3), "chest": ({"pages": [{"id": "pg-1"}], "chests": [{"id": "party"}]}, 3),
            "effect on a hero": ({"characters": [{**hero, "effects": [{"id": "e", "key": "bless"}]}]}, 3),
            "effect in a fight": ({"encounters": [{"id": "current", "effects": {"r1": [{"id": "e"}]}}]}, 3),
            "secret monster": ({"custom-monsters": [{"id": "m", "dmOnly": True}]}, 3), "secret item": ({"custom-items": [{"id": "m", "dmOnly": True}]}, 3),
            # 3.10 has no such kind, and would leave it out without a word.
            "drawer": ({"drawer": [{"id": "mk-1", "state": "waiting", "thing": {"name": "Ring of Tides"}}]}, 4),
            "drawer and a chest": ({"drawer": [{"id": "mk-1"}], "chests": [{"id": "party"}], "pages": [{"id": "pg-1"}]}, 4),
            # 3.11 has no talks, and would hand their lines to every phone. What a person feels is in no list of 3.6.1's either.
            "talk": ({"scenes": [{"id": "scn-1", "title": "At the mill", "state": "done"}]}, 5),
            "talk and the drawer": ({"scenes": [{"id": "scn-1"}], "drawer": [{"id": "mk-1"}]}, 5),
            "what a person feels": ({"npcs": [{"id": "n", "name": "Maren", "social": {"trust": 1}}]}, 3),
            "a person": ({"npcs": [{"id": "n", "name": "Maren"}]}, 1),
            "a turn's line": ({}, 5, "social_turn"), "a move's line": ({}, 5, "social_move"), "an end's line": ({}, 5, "social_end"),
            # 3.12 has no rules of a table. It would leave the DM's own out, and hand a phone the rest whole.
            "rules of the DM's own": ({"rules-dm": [{"id": "c"}], "scenes": [{"id": "scn-1"}]}, 6), "counts": ({"rule-counts": [{"id": "c"}]}, 6),
            "a campaign with rules": ({"campaigns": [{"id": "c", "tableRules": {"set": {"flanking": {"on": True}}}}]}, 6),
            "a campaign with a rule of its own": ({"campaigns": [{"id": "c", "tableRules": {"set": {}, "own": [{"id": "own-abcd"}]}}]}, 6),
            # Every campaign is founded with this, and 3.12 loses nothing by it.
            "a campaign as it is founded": ({"campaigns": [{"id": "c", "tableRules": {"v": 1, "seen": 1, "set": {}, "own": []}}]}, 1),
             "a campaign": ({"campaigns": [{"id": "c"}]}, 1),
            "a rule's line": ({}, 6, "rule_step"),
            "a rumour's line": ({}, 1, "rumour_heard"),
        }
        got = self.node("""
          const out = {};
          for (const [name, [records, type]] of Object.entries(given)) {
            const store = new MemoryAdapter();
            const events = type ? [{ id: 'e1', ts: '2026-12-24T10:00:00.000Z', type, payload: {} }] : [];
            await store.appendEvents(events);
            for (const [kind, rows] of Object.entries(records)) for (const r of rows) await store.put(kind, r);
            const file = await t.makeBackup(store);
            // A sandbox's file has no number at all, so it is a backup where one is needed.
            const box = t.sandboxFile?.({ records, events }) || {};
            out[name] = [file.version, box.version || 0, box.format || box.kind, t.readFile(JSON.stringify(box)).records];
          }
          console.log(JSON.stringify(out));
        """, {name: [case[0], case[2] if len(case) > 2 else None] for name, case in cases.items()})
        self.assertEqual({name: row[0] for name, row in got.items()}, {name: case[1] for name, case in cases.items()})
        self.assertEqual({name: row[1:3] for name, row in got.items()}, {
            name: [case[1], "toon-anvil-backup"] if case[1] > 2 else [0, "toon-anvil-sandbox"] for name, case in cases.items()})
        self.assertEqual([len(got["chest"][3][k]) for k in ("pages", "chests")], [1, 1], "and this app reads it back")
        self.assertEqual([r["thing"] for r in got["drawer"][3]["drawer"]], [{"name": "Ring of Tides"}])
        self.assertEqual([r["title"] for r in got["talk"][3]["scenes"]], ["At the mill"])

    def test_a_talk_out_of_a_sandbox(self):
        """It is kept with its people, under an id of its own where that one is taken, and is on at nobody's table."""
        got = self.node(self.KEEP + """
          const talk = (more) => ({ id: 'scn-1', campaignId: 'cbox', title: 'At the mill', state: 'live', cast: ['npc-1'], speaker: 'npc-1', after: 'npc-1',
            people: { 'npc-1': { name: 'Vex', trust: 1 } }, claims: [{ id: 'c1', npcId: 'npc-1', text: 'ann' }],
            tokens: [{ id: 't1', heroId: 'ann', kind: 'prep', text: 'ann' }], turns: [{ n: 1, heroId: 'ann', token: null, moveId: null }], ...more });
          await real.put('npcs', { id: 'npc-1', name: 'Somebody else' });
          await real.put('scenes', { id: 'scn-1', title: 'Another' });
          await box.put('scenes', talk());
          await box.put('scenes', talk({ id: 'scn-2', state: 'done' }));
          await box.appendEvents([{ id: 'scn-1:end', ts: '2026-12-24T10:00:00.000Z', type: 'social_end', payload: { sceneId: 'scn-1', npcIds: ['npc-1'] } }]);
          await save(); await save();
          const kept = await bare(real, 'scenes');
          const vex = (await real.list('npcs')).find((n) => n.name.startsWith('Vex')).id;
          const mine = kept.find((s) => s.title === 'At the mill (copy)');
          console.log(JSON.stringify([kept.map((s) => [s.title, s.state]), vex !== 'npc-1', mine.cast[0] === vex, mine.speaker === vex,
            Object.keys(mine.people)[0] === vex, mine.claims[0].npcId === vex, mine.claims[0].text, mine.after, mine.tokens[0].text, mine.id !== 'scn-1',
            (await real.queryEvents({ limit: 0 })).filter((e) => e.type === 'social_end').map((e) => [e.payload.sceneId === mine.id, e.payload.npcIds[0] === vex])]));
        """)
        self.assertEqual(got, [[["Another", None], ["At the mill (copy)", "ready"], ["At the mill", "done"]], True, True, True, True, True,
                               "ann", "npc-1", "ann", True, [[True, True]]])

    KEEP = """
      const [real, box] = [new MemoryAdapter(), new MemoryAdapter()];
      const kinds = t.BACKUP_KINDS.filter((k) => k !== 'encounters');
      const landed = new Map();
      const save = async (into = real) => t.keepIn(into, await t.contentsOf(box, kinds), landed);
      const chest = (id, inventory, currency = {}) => ({ id, campaignId: id === 'party' ? null : id, inventory, currency });
      const inside = async (id) => { const c = await real.get('chests', id);
        return c && { things: Object.fromEntries(c.inventory.map((x) => [x.name, x.qty])), coins: c.currency }; };
      await box.put('campaigns', { id: 'cbox', name: 'Box', active: true });
      await box.put('characters', { id: 'ann', name: 'Ann', campaignId: 'cbox', classes: [] });
      await box.put('pages', { id: 'pg-1', campaignId: 'cbox', kind: 'handout', shown: true, name: 'Rumour', parts: [{ id: 'a', text: 'All may read', who: 'party' }] });
      await box.put('npcs', { id: 'npc-1', campaignId: 'cbox', name: 'Vex', facts: [{ id: 'f', text: 'x', who: 'party' }] });
      await box.put('trades', { id: 'tr-1', campaignId: 'cbox', sides: [{ hero: 'ann' }, { hero: 'chest' }] });
    """

    def test_a_chest_changed_on_both_sides_moves_nobody(self):
        got = self.node(self.KEEP + """
          const out = [];
          await box.put('chests', chest('cbox', [{ id: 'b2', name: 'Lamp', qty: 1 }, { id: 'c', name: 'Cloak', qty: 1 }], { gp: 10 }));
          await save(); out.push(await inside('cbox'));
          await real.put('chests', chest('cbox', [{ id: 'b2', name: 'Lamp', qty: 1 }, { id: 'c', name: 'Cloak', qty: 1 }, { id: 'z', name: 'Rope', qty: 2 }], { gp: 4 }));
          await box.put('chests', chest('cbox', [{ id: 'b2', name: 'Lamp', qty: 3 }], { gp: 15, sp: 2 }));
          await save(); out.push(await inside('cbox'));
          out.push((await save()).records, await inside('cbox'));
          const homes = {};
          for (const k of ['campaigns', 'chests']) homes[k] = (await bare(real, k)).map((r) => r.id);
          for (const k of ['characters', 'pages', 'npcs', 'trades', 'chests']) homes[`${k} in`] = (await bare(real, k)).map((r) => r.campaignId);
          console.log(JSON.stringify([out, homes]));
        """)
        first = {"things": {"Lamp": 1, "Cloak": 1}, "coins": {"gp": 10}}
        # Two lamps and five gold came in, the cloak went out; the rope and the six gold spent there stay as they are.
        second = {"things": {"Lamp": 3, "Rope": 2}, "coins": {"gp": 9, "sp": 2}}
        self.assertEqual(got[0], [first, second, 0, second])
        self.assertEqual(got[1], {"campaigns": ["cbox"], "chests": ["cbox"], **{f"{k} in": ["cbox"] for k in ("characters", "pages", "npcs", "trades", "chests")}})

    def test_the_chest_of_no_campaign_is_filled_and_party_stays_a_word(self):
        got = self.node(self.KEEP + """
          await real.put('chests', chest('party', [{ id: 'r1', name: 'Rope', qty: 1 }, { id: 'x', name: 'Oil', qty: 1 }], { gp: 5 }));
          await box.put('chests', chest('party', [{ id: 'b1', name: 'Crown', qty: 1 }, { id: 'x', name: 'Acid', qty: 1 }], { gp: 900 }));
          const said = [await save(), await save()];
          await box.put('chests', chest('party', [{ id: 'b1', name: 'Crown', qty: 1 }, { id: 'x', name: 'Acid', qty: 3 }], { gp: 900 }));
          await save();
          console.log(JSON.stringify([await inside('party'), (await bare(real, 'chests')).map((c) => c.id), said.map((s) => s.records),
            (await real.get('pages', 'pg-1')).parts[0].who, (await real.get('npcs', 'npc-1')).facts[0].who]));
        """)
        self.assertEqual(got, [{"things": {"Rope": 1, "Oil": 1, "Crown": 1, "Acid": 3}, "coins": {"gp": 905}}, ["party"], [6, 0], "party", "party"])

    def test_what_lies_in_the_drawer_goes_along_and_is_called_by_no_new_name(self):
        """Its name is the thing's. "Something (copy)" would be a thing nobody made."""
        got = self.node(self.KEEP + """
          const rec = { id: 'mk-1', campaignId: 'cbox', state: 'veiled', thing: { name: 'Ring of Tides' }, cover: { name: 'A ring' }, veil: 'u-1' };
          await box.put('drawer', { ...rec });
          const first = await save(); const second = await save();
          const same = await bare(real, 'drawer');
          // The same id with another thing in it here, and the campaign's id taken as well.
          const other = new MemoryAdapter();
          await other.put('drawer', { id: 'mk-1', campaignId: 'mine', state: 'waiting', thing: { name: 'Rope of Climbing' } });
          await other.put('campaigns', { id: 'cbox', name: 'Another' });
          await t.keepIn(other, await t.contentsOf(box, kinds), new Map());
          const moved = (await other.list('campaigns')).find((c) => c.id !== 'cbox').id;
          console.log(JSON.stringify([same, rec, second.records, (await bare(other, 'drawer')).map((r) => [r.id === 'mk-1', r.campaignId === moved, r.name ?? null, r.thing.name, r.veil ?? null])]));
        """)
        self.assertEqual((got[0], got[2]), ([got[1]], 0))
        self.assertEqual(sorted(got[3]), [[False, True, None, "Ring of Tides", "u-1"], [True, False, None, "Rope of Climbing", None]])

    def test_a_chest_goes_with_a_campaign_that_had_to_move(self):
        got = self.node(self.KEEP + """
          await real.put('campaigns', { id: 'cbox', name: 'Another' });
          await real.put('chests', chest('cbox', [{ id: 'r1', name: 'Rope', qty: 1 }]));
          await box.put('chests', chest('cbox', [{ id: 'b2', name: 'Lamp', qty: 1 }]));
          await save();
          const { id } = (await real.list('campaigns')).find((c) => c.id !== 'cbox');
          const moved = await real.get('chests', id);
          console.log(JSON.stringify([await inside('cbox'), await inside(id), moved.campaignId === id, moved.name || null, (await real.get('characters', 'ann')).campaignId === id]));
        """)
        self.assertEqual(got, [{"things": {"Rope": 1}, "coins": {}}, {"things": {"Lamp": 1}, "coins": {}}, True, None, True])

    def test_the_rules_of_a_table_go_with_their_campaign(self):
        """They are found by the campaign's id: beside another campaign they would hide its rules."""
        got = self.node(self.KEEP + """
          const mine = { id: 'cbox', hidden: { set: { flanking: { on: true } }, own: [] } };
          const rules = async (store) => Object.fromEntries((await bare(store, 'rules-dm')).map((r) => [r.id, r]));
          await box.put('rules-dm', mine); await box.put('rule-counts', { id: 'cbox', counts: { x: { table: 3 } } });
          await box.appendEvents([{ id: 'e1', ts: '2026-01-01T00:00:00Z', type: 'beat', campaignId: 'cbox', payload: {} }]);
          const out = [];
          for (const there of ['nothing', 'another campaign', 'another with rules', 'the same with other rules']) {
            const lib = new MemoryAdapter(); const at = new Map(); const keep = async () => t.keepIn(lib, await t.contentsOf(box, kinds), at);
            if (there.startsWith('another')) await lib.put('campaigns', { id: 'cbox', name: 'Another', tableRules: { set: { flanking: { on: true } } } });
            if (there.startsWith('the same')) await lib.put('campaigns', await box.get('campaigns', 'cbox'));
            if (there.endsWith('rules')) await lib.put('rules-dm', { id: 'cbox', hidden: { set: {}, own: [{ id: 'own-real', name: 'R' }] } });
            const first = await keep(); const second = await keep();
            // What the sandbox changes after it was kept once comes after.
            await box.put('rules-dm', { ...mine, log: ['x'] }); await keep(); await box.put('rules-dm', mine);
            const camps = (await bare(lib, 'campaigns')).map((c) => c.id); const home = camps.find((id) => id !== 'cbox') || 'cbox'; const all = await rules(lib);
            out.push([there, camps.length, (await bare(lib, 'pages'))[0].campaignId === home, (await lib.queryEvents({ limit: 0 }))[0].campaignId === home,
              (await bare(lib, 'rule-counts')).map((r) => r.id === home), all[home].hidden.set.flanking?.on ?? null, all[home].log ?? null, 'name' in all[home],
              home === 'cbox' ? null : all.cbox?.hidden.own.map((r) => r.id) ?? 'none', second.records, first.copies]);
          }
          console.log(JSON.stringify(out));
        """)
        #                     campaigns, page, line, counts, its rules, brought up to date, a name, what stood there, twice, copies
        self.assertEqual(got, [["nothing", 1, True, True, [True], True, ["x"], False, None, 0, 0],
                               ["another campaign", 2, True, True, [True], True, ["x"], False, "none", 0, 1],
                               ["another with rules", 2, True, True, [True], True, ["x"], False, ["own-real"], 0, 1],
                               ["the same with other rules", 2, True, True, [True], True, ["x"], False, ["own-real"], 0, 1]])

    def test_a_lost_answer_or_a_second_hand_doubles_nothing(self):
        got = self.node(self.KEEP + """
          await real.put('chests', chest('party', [{ id: 'r1', name: 'Rope', qty: 1 }], { gp: 5 }));
          await box.put('chests', chest('party', [{ id: 'b1', name: 'Crown', qty: 1 }], { gp: 900 }));
          // Written, and the answer never came.
          const deaf = Object.create(real);
          deaf.put = async (kind, r) => { await real.put(kind, r); if (kind === 'chests') throw new Error('lost'); return r; };
          const said = await save(deaf).then(() => '', (e) => e.message);
          await save();
          const once = await inside('party');
          // Somebody puts oil in between the reading and the writing: the server says so, once.
          await box.put('chests', chest('party', [{ id: 'b1', name: 'Crown', qty: 1 }], { gp: 1000 }));
          let first = true;
          const busy = Object.create(real);
          busy.put = async (kind, r, base, how) => {
            if (kind !== 'chests' || !first) return real.put(kind, r);
            first = false;
            const now = await real.get('chests', 'party');
            const stored = await real.put('chests', { ...now, inventory: [...now.inventory, { id: 'o', name: 'Oil', qty: 1 }] });
            throw Object.assign(new Error('409'), { stored, base: Boolean(base && how.check) });
          };
          await save(busy);
          console.log(JSON.stringify([said, once, await inside('party')]));
        """)
        self.assertEqual(got, ["lost", {"things": {"Rope": 1, "Crown": 1}, "coins": {"gp": 905}},
                               {"things": {"Rope": 1, "Crown": 1, "Oil": 1}, "coins": {"gp": 1005}}])

    def test_the_very_same_chest_is_left(self):
        """Nothing is known of an earlier save, and it is there: its coins too, not only its things."""
        got = self.node(self.KEEP + """
          await real.put('chests', chest('party', [{ id: 'r1', name: 'Rope', qty: 2 }], { gp: 50 }));
          await box.put('chests', chest('party', [{ id: 'r1', name: 'Rope', qty: 2 }], { gp: 50 }));
          for (let i = 0; i < 3; i += 1) { landed.clear(); await save(); }
          const same = await inside('party');
          await box.put('chests', chest('party', [{ id: 'r1', name: 'Rope', qty: 3 }], { gp: 60 }));
          await save();
          console.log(JSON.stringify([same, await inside('party')]));
        """)
        self.assertEqual(got, [{"things": {"Rope": 2}, "coins": {"gp": 50}}, {"things": {"Rope": 3}, "coins": {"gp": 60}}])

    def test_a_lost_answer_and_then_a_second_hand(self):
        """It was written, the answer was lost, and somebody took a coin before it was saved again."""
        got = self.node(self.KEEP + """
          await real.put('chests', chest('party', [{ id: 'r1', name: 'Rope', qty: 1 }], { gp: 5 }));
          const deaf = (writes) => Object.assign(Object.create(real), { put: async (kind, r) => {
            if (kind !== 'chests') return real.put(kind, r);
            if (writes) await real.put(kind, structuredClone(r));
            throw new Error('lost'); } });
          const spend = async () => { const c = await real.get('chests', 'party');
            await real.put('chests', { ...c, currency: { gp: c.currency.gp - 1 } }); };
          const fill = (gp) => box.put('chests', chest('party', [{ id: 'b1', name: 'Crown', qty: 1 }], { gp }));
          const out = [];
          for (const [gp, tries] of [[900, [true]], [1000, [false]], [1100, [true, false]], [1200, [true, true]]]) {
            await fill(gp);
            for (const writes of tries) { await save(deaf(writes)).catch(() => {}); await spend(); }
            await save(); await save();
            out.push(await inside('party'));
          }
          console.log(JSON.stringify(out));
        """)
        self.assertEqual([x["things"] for x in got], [{"Rope": 1, "Crown": 1}] * 4)
        self.assertEqual([x["coins"]["gp"] for x in got], [904, 1003, 1101, 1199])

    def test_what_came_with_an_adventure_never_turns_up_by_chance(self):
        got = self.node("""
          const { makeShop } = await import(`${at}/modes/shop/stock.js`);
          const { rollHoard, hoardFromWords } = await import(`${at}/modes/dm/loot.js`);
          const tables = JSON.parse(readFileSync(new URL(`${at}/data/dm-tables.json`), 'utf8'));
          const item = (n, more = {}) => ({ id: `i${n}`, name: `Thing ${n}`, kind: 'magic', rarity: 'Rare', costCp: 100, custom: true, ...more });
          const all = [item(1), item(2), item(3, { name: 'Lamp of Ebb', dmOnly: true })];
          const drawn = new Set();
          for (let i = 0; i < 40; i += 1) for (const x of makeShop(all, 'arcane', 'city').stock) drawn.add(x.name);
          for (let seed = 1; seed < 200; seed += 1) for (const x of rollHoard({ tables, magicItems: all, cr: 14, seed }).items) drawn.add(x.name);
          console.log(JSON.stringify([[...drawn].sort(), hoardFromWords('The Lamp of Ebb', all).items.map((x) => x.name)]));
        """)
        self.assertEqual(got, [["Thing 1", "Thing 2"], ["Lamp of Ebb"]], "by its name the DM can still give it")


class Sandbox(words.Screens):
    """The same through the bar of a sandbox, into what the server keeps."""

    def test_its_party_chest_goes_into_the_one_that_is_there(self):
        self.keep("chests", {"id": "party", "campaignId": None, "inventory": [{"id": "r1", "name": "Rope", "qty": 1}], "currency": {"gp": 5}})
        page = self.page(role="dm")
        page.goto(f"{self.base}/?storage=memory#dm-setup")
        page.wait_for_selector("#sandbox-bar .keep")
        fill = """async (qty) => { const { db } = await import('/core/db.js');
          await db.put('chests', { id: 'party', campaignId: null, inventory: [{ id: 'b1', name: 'Crown', qty }], currency: { gp: 10 * qty } });
          await (await import('/core/events.js')).log('journal', { text: 'Loot' }); }"""

        def save(qty):
            page.evaluate(fill, qty)
            page.click("#sandbox-bar .keep")
            self.until(page, "() => /Saved 2 item/.test(document.querySelector('#toast').innerText || '')")
            page.evaluate("() => { document.querySelector('#toast').textContent = ''; }")
            chest = self.disk("chests", "party")
            return {x["name"]: x["qty"] for x in chest["inventory"]}, chest["currency"]
        self.assertEqual(save(1), ({"Rope": 1, "Crown": 1}, {"gp": 15}))
        self.assertEqual(save(3), ({"Rope": 1, "Crown": 3}, {"gp": 35}))
        self.assertEqual([p.name for p in (self.sandbox.data / "chests").glob("*.json")], ["party.json"])
        with page.expect_download() as got:
            page.click("#sandbox-bar .download")
        with open(got.value.path(), encoding="utf-8") as f:
            file = json.load(f)
        self.assertEqual((file["format"], file["version"], len(file["records"]["chests"])), ("toon-anvil-backup", 3, 1))


class Book(Mill):
    def again(self, page, name):
        """The World book with what is on disk now, open at one page."""
        page.reload()
        page.locator(".adv-contents, .adv-way").first.wait_for()
        page.evaluate("""() => { window.said = []; const t = document.querySelector('#toast');
          new MutationObserver(() => { if (!t.hidden) window.said.push(t.innerText.trim()); }).observe(t, { childList: true, subtree: true, attributes: true }); }""")
        self.turn(page, name)


class TakenBack(Book):
    def take(self, page):
        page.asked = []
        page.on("dialog", lambda d: page.asked.append(d.message))
        page.locator(".adv-way button").first.click()
        page.get_by_role("button", name="Take it all back").click()
        self.told(page, "gone again")

    def test_a_page_made_a_quest_stays_with_its_steps(self):
        page = self.brought()
        self.turn(page, WHEEL)
        page.get_by_label("Kind", exact=True).select_option("quest")
        self.came(lambda: self.one(WHEEL)["kind"], "quest")
        self.take(page)
        self.assertEqual([p["name"] for p in self.all("pages")], [WHEEL])
        self.told(page, f"1 you changed stayed. Still here: {WHEEL}.")

    def test_whatever_a_dm_can_change_keeps_it(self):
        """One change to each, and all of them are named."""
        page = self.brought()
        for name, more in {"Background": {"picture": "data:image/png;base64,AAAA"}, "Part 1. The Mill": {"kind": "place", "regionId": "r1"},
                           YARD: {"kind": "event", "day": 0}}.items():
            self.keep("pages", {**self.one(name), **more})
        marsh, = self.all("npcs")
        self.keep("npcs", {**marsh, "portrait": "data:image/png;base64,AAAA"})
        lamp, = self.all("custom-items")
        self.keep("custom-items", {**lamp, "rarity": "Common"})
        horror = next(m for m in self.all("custom-monsters") if m["name"] == "Reed Horror")
        self.keep("custom-monsters", {**horror, "ac": 13})
        self.again(page, WHEEL)
        self.take(page)
        sheet = page.locator(".action-sheet")
        sheet.wait_for()
        stayed = ["Background", "Part 1. The Mill", YARD, "Ellison Marsh", "Reed Horror", "Lamp of Ebb"]
        self.assertEqual(sorted(sheet.locator("li").all_inner_texts()), sorted(stayed))
        self.assertEqual(sorted(r["name"] for k in ("pages", "npcs", "custom-monsters", "custom-items") for r in self.all(k)), sorted(stayed))

    def test_showing_and_moving_is_no_change(self):
        page = self.brought()
        self.turn(page, YARD)
        page.get_by_role("button", name="Show to the players").click()
        self.told(page, "These words are on their phones now")
        page.get_by_text("Its place in the adventure").click()
        page.get_by_role("button", name="Move down").click()
        self.came(lambda: [n for _, n in self.pages()][2:4], [WHEEL, YARD])
        page.get_by_role("button", name="Players can see this page").first.click()
        self.came(lambda: self.one(YARD)["shown"], True)
        self.take(page)
        self.assertIn("also from the players' notes", page.asked[0])
        self.assertEqual([self.all(k) for k in ("pages", "npcs", "custom-monsters", "custom-items")], [[], [], [], []])

    def test_the_first_page_as_it_is_now_and_not_as_it_came(self):
        page = self.review()
        self.bring(page)
        root, = [p for p in self.all("pages") if not p.get("within")]
        self.keep("pages", {**root, "parts": [{**root["parts"][0], "text": "MINE"}]})
        page.get_by_role("button", name="Take it all back").click()
        self.told(page, "Still here: The Drowned Mill.")
        self.assertEqual([p["parts"][0]["text"] for p in self.all("pages")], ["MINE"])

    def test_what_a_prepared_fight_needs_is_named(self):
        page = self.brought()
        thug = next(m for m in self.all("custom-monsters") if m["name"] == "Mill Thug")
        self.keep("campaigns", {**self.disk("campaigns", "c"), "encounterTemplates": [{"id": "t", "name": "Yard", "monsters": [{"monsterId": thug["id"], "count": 2}]}]})
        self.turn(page, WHEEL)
        self.take(page)
        self.told(page, "A fight you prepared needs Mill Thug, so it stays.")


class Joined(Book, LiveServer):
    def setUp(self):
        super().setUp()
        got = self.open_table("DM")
        self.dm = got["token"]
        self.kim = self.join(got["code"], "Kim")["token"]

    def reads(self):
        return {p["name"]: [x["text"] for x in p.get("parts", [])] for p in self.get("/api/pages", token=self.kim).body}

    def join_up(self, page, name):
        self.again(page, name)
        page.asked = []
        page.on("dialog", lambda d: page.asked.append(d.message))
        page.get_by_text("Its place in the adventure").click()
        page.get_by_role("button", name="Join with the one before").click()
        self.came(lambda: name in [n for _, n in self.pages()], False)
        return page.asked[0]

    def test_a_hidden_page_stays_hidden_on_one_they_see(self):
        page = self.brought(token=self.dm)
        self.keep("pages", {**self.one(YARD), "shown": True})
        wheel = self.one(WHEEL)
        # Set ahead of time, or shown once and hidden again: the same record.
        self.keep("pages", {**wheel, "kind": "quest", "steps": [{"id": "s", "text": "Go", "done": False, "shown": False}],
                            "parts": [{**p, "who": "party"} for p in wheel["parts"]]})
        before = self.reads()
        said = self.join_up(page, WHEEL)
        self.assertEqual(self.reads(), before)
        self.assertIn(f"Players can see {YARD}, and {WHEEL} is hidden from them. Its text goes in for you alone", said)
        self.assertIn("This goes with the page: its steps.", said)
        self.assertIn("Ellison Marsh", self.one(YARD)["parts"][-1]["text"])

    def test_what_they_read_they_go_on_reading(self):
        page = self.brought(token=self.dm)
        yard, wheel = self.one(YARD), self.one(WHEEL)
        self.keep("pages", {**yard, "shown": True})
        self.keep("pages", {**wheel, "shown": True, "parts": [{**wheel["parts"][0], "who": "party"}, {"id": "own", "text": "SECRETOWN", "who": "dm"}]})
        read, = self.reads()[WHEEL]
        said = self.join_up(page, WHEEL)
        self.assertIn(f"What they can read on {WHEEL} they will read on {YARD}. The rest of it stays yours alone.", said)
        self.assertEqual(self.reads(), {YARD: [read]})

    def test_onto_a_hidden_page_they_lose_it_and_the_dm_is_told(self):
        page = self.brought(token=self.dm)
        wheel = self.one(WHEEL)
        self.keep("pages", {**wheel, "shown": True, "parts": [{**p, "who": "party"} for p in wheel["parts"]]})
        said = self.join_up(page, WHEEL)
        self.assertIn(f"they will not see any more, because {YARD} is hidden from them", said)
        self.assertEqual(self.reads(), {})

    def test_a_box_that_was_shown_can_still_be_hidden(self):
        page = self.brought(token=self.dm)
        self.turn(page, YARD)
        page.get_by_role("button", name="Show to the players").click()
        self.told(page, "These words are on their phones now")
        self.join_up(page, YARD)
        page.get_by_role("button", name="Hide it again").click()
        self.told(page, "Hidden from players")
        self.assertNotIn(BOX, json.dumps(self.get("/api/pages", token=self.kim).body))


class LongNames(Mill):
    def test_a_line_read_as_a_name_stops_nothing(self):
        long_ = "The Reeve of the Lower Weir " * 6
        self.shelve({**MILL, "monster.json": [*MILL["monster.json"],
                                              *({"id": f"r{n}", "title": long_ + n, "page": 9, "text": beast(long_ + n, "Medium humanoid, neutral", 12, 20, "1")} for n in "ab")],
                     "magic_item.json": [*MILL["magic_item.json"], {"id": "l2", "title": long_, "page": 9, "text": "Wondrous item, rare\nIt glows."}]})
        page = self.review()
        self.bring(page)
        self.assertEqual((len(self.all("custom-monsters")), len(self.all("custom-items")), len(self.pages())), (5, 2, 5))

    def test_what_is_refused_is_named(self):
        page = self.review()
        page.route("**/api/custom-monsters/*horror*", lambda r: r.fulfill(status=400, json={"error": "bad id"}) if r.request.method == "PUT" else r.fallback())
        page.locator(".adv").get_by_role("button", name="Bring in").first.click()
        self.shows(page, "Not all of it was saved. Reed Horror: ", ".adv")


class Unsorted(Mill):
    """The cover did not say enough for the shelf, and the reader found an adventure all the same."""

    def filed(self, category):
        book = {**self.shelf["categories"]["adventures"].pop(), "category": category, "adventure": True}
        self.shelf["categories"][category].append(book)
        return book

    def drop(self, book):
        page = self.desk()
        page.route("**/api/shelf/sections/**", lambda r: r.fulfill(json={"sections": [{"title": "Adventure Hooks", "body": "The mill stands still."}]}))
        page.route("**/api/shelf", lambda r: r.fulfill(json={**book, "ok": True, "adventure": self.library["documents"][0]["adventure"]})
                   if r.request.method == "POST" else r.fallback())
        page.locator("input[type=file][accept*=pdf]").last.set_input_files({"name": "Drowned_Mill.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4"})
        return page

    def test_it_opens_from_the_shelf_and_from_the_drop(self):
        book = self.filed("unsorted")
        page = self.review()
        page.close()
        self.drop(book).locator(".adv-rows").first.wait_for()

    def test_a_setting_that_is_dropped_gives_its_sections(self):
        """A few adventure hooks in it are enough for the reader to see an adventure."""
        page = self.drop(self.filed("settings"))
        page.locator(".file-row, .adv-rows").first.wait_for()
        self.assertEqual((page.locator(".adv-rows").count(), page.locator(".file-row strong").all_inner_texts()), (0, ["Adventure Hooks"]))

    def test_a_setting_can_be_read_both_ways(self):
        self.filed("settings")
        page = self.desk()
        row = page.locator(".shelf .desk-row")
        self.assertEqual(row.get_by_role("button").all_inner_texts()[:2], ["Open this adventure", "Ingest"])

    def test_a_campaign_begins_from_it(self):
        self.filed("unsorted")
        (self.sandbox.data / "campaigns" / "c.json").unlink()
        page = self.desk()
        page.locator(".panel", has_text="Start a campaign").get_by_role("button", name="Open this adventure").first.click()
        page.locator(".adv-rows").first.wait_for()

    def test_the_shelf_says_so(self):
        """The real list, from what the reader wrote down."""
        folder = serve.EXTRACTED / "drowned-mill"
        (folder / "_report.json").write_text(json.dumps({"written": {}, "adventure": {"title": "The Drowned Mill"}}), encoding="utf-8")
        row = {"file": "a.pdf", "category": "unsorted", "outputDir": str(folder)}
        with mock.patch.object(serve, "read_manifest", lambda: {"processed": {"h1": row, "h2": {**row, "outputDir": None}}}):
            rows = self.request("GET", "/api/shelf").body["categories"]["unsorted"]
        self.assertEqual([r["adventure"] for r in rows], [True, False])


if __name__ == "__main__":
    unittest.main()
