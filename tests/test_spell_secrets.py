"""The name of a spell that the DM keeps back: in no answer to a player, not while
it is renamed, not when its file is broken, and not at the price of a slow list.

Asked of a real server, as somebody with the network tab open would. A rename is
done by the very function behind the button (app/modes/dm/spell-maker.js), and a
player asks after every single save of it, which is what a phone does.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

from tests._harness import ROOT, LiveServer, table
from tests.test_items import NODE, ask

LANCE = {"id": "tin-lance", "name": "Tin Lance", "level": 1, "dmOnly": True, "custom": True}
SECRET = b"tin lance"


def gives(*names, at="1"):
    return {"type": "always_prepared_spells", "byLevel": {at: list(names)}}


# A browser's window, as far as keeping a spell asks for one. Each write is followed by a look as the player.
KEEPS = """
import fs from 'node:fs';
const [,, app, port, dm, kim, job] = process.argv;
const kept = new Map([['toon-anvil.db', 'auto']]);
const box = { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v), removeItem: (k) => kept.delete(k) };
const home = 'http://127.0.0.1:' + port;
Object.assign(globalThis, { localStorage: box, sessionStorage: box, window: globalThis, addEventListener() {},
  location: { hostname: '127.0.0.1', origin: home, href: home + '/', protocol: 'http:', search: '', hash: '', pathname: '/', port, host: '127.0.0.1:' + port },
  document: { addEventListener() {}, querySelectorAll: () => [], querySelector: () => null, createElement: () => ({ style: {}, append() {}, setAttribute() {} }) } });
const web = fetch;
const told = [];
const { old, now, say } = JSON.parse(job);
const look = async (what) => {
  const all = await Promise.all(['homebrew', 'custom-items', 'custom-spells'].map(async (k) => (await web(home + '/api/' + k, { headers: { 'X-Toon-Token': kim } })).text()));
  if (all.join(' ').toLowerCase().includes(say)) told.push(what);
};
globalThis.fetch = async (url, more = {}) => {
  if (String(url).startsWith('file:')) return new Response(fs.readFileSync(new URL(url)));
  const got = await web(new URL(url, home), { ...more, headers: { ...(more.headers || {}), 'X-Toon-Token': dm } });
  if (more.method && more.method !== 'GET') await look(more.method + ' ' + new URL(url, home).pathname);
  return got;
};
const { db, initDb } = await import(app + '/core/db.js');
await initDb();
const maker = await import(app + '/modes/dm/spell-maker.js');
await maker.readSpells();
const was = await db.get('custom-spells', old.id);
if (job.includes('"meanwhile"')) await db.put('custom-spells', { ...was, text: 'Changed elsewhere.' });
const got = await maker.keepSpell({ ...was, ...now }, was);
await look('at rest');
console.log(JSON.stringify({ got, told }));
process.exit(0);
"""


class Seated(LiveServer):
    def setUp(self):
        super().setUp()
        self.sandbox.write_record("characters", "kim", {"id": "kim", "name": "Kim"})
        got = table.open_table("DM")
        self.dm = got["token"]
        seat = self.join(got["code"], "Kim")
        table.set_owner(seat["profile"]["id"], "kim")
        self.kim = seat["token"]

    def brew(self, rid="oath", **more):
        rec = {"id": rid, "kind": "class", "name": "Oath of Brass", "features": [], **more}
        self.sandbox.write_record("homebrew", rid, rec)
        return rec

    def spell(self, sid="tin-lance", **more):
        return self.sandbox.write_record("custom-spells", sid, {**LANCE, "id": sid, **more})

    def told(self, kind="homebrew", token=None):
        """What Kim is sent of a kind, each letter as itself."""
        got = self.get(f"/api/{kind}", token=token or self.kim)
        self.assertEqual(got.status, 200)
        return json.dumps(got.body, ensure_ascii=False).lower()


class ARename(Seated):
    @unittest.skipUnless(NODE, "node is not installed")
    def rename(self, say="tin lance", old=LANCE, **now):
        with tempfile.TemporaryDirectory() as there:
            script = Path(there) / "keep.mjs"
            script.write_text(KEEPS, encoding="utf-8")
            done = subprocess.run([NODE, "--experimental-default-type=module", str(script), (ROOT / "app").as_uri(), str(self.port), self.dm, self.kim,
                                   json.dumps({"old": old, "now": now, "say": say})], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return json.loads(done.stdout.splitlines()[-1])

    def names(self):
        return sorted((r["name"], r.get("sameAs"), r.get("dmOnly")) for r in self.get("/api/custom-spells", token=self.dm).body)

    def clean(self, now="Brass Lance", **more):
        got = self.rename(name=now, **more)
        self.assertTrue(got["got"]["ok"], got)
        self.assertEqual(got["told"], [], "a player read the old name after these saves")

    def test_what_only_an_option_names(self):
        self.brew(options={"knacks": [{"id": "a", "name": "A", "effects": [gives("Tin Lance")]}]})
        self.spell()
        self.clean()
        self.assertEqual(self.names(), [("Brass Lance", None, True), ("Tin Lance", "Brass Lance", True)])

    def test_a_table_beside_the_table_of_a_feature(self):
        self.brew(features=[{"name": "F", "effects": [gives("Shield")]}], spellTable={"byLevel": {"3": ["Tin Lance"]}})
        self.spell()
        self.clean()

    def test_a_suggestion_and_a_part_of_a_part(self):
        self.brew(features=[{"name": "F", "suggestions": [{"effect": gives("tin  lance")}]}])
        self.brew("two", subclasses=[{"spellList": ["Tin Lance"]}])
        self.spell()
        self.clean()

    def test_the_list_of_a_class_and_no_gap_between_the_saves(self):
        self.brew(spellList=[{"name": "Shield", "level": 1}, {"name": "Tin Lance", "level": 1}])
        self.spell()
        self.clean()

    def test_one_that_was_shown_until_now(self):
        """Its old name was no secret, and it is one from the moment it is kept back."""
        self.brew(spellList=[{"name": "Tin Lance", "level": 1}])
        self.spell(dmOnly=False)
        got = self.rename(name="Brass Lance", dmOnly=True)
        self.assertTrue(got["got"]["ok"], got)
        self.assertNotIn("at rest", got["told"])
        self.assertNotIn("PUT /api/custom-spells/tin-lance", got["told"])

    def test_a_name_of_other_letters(self):
        self.brew(spellList=[{"name": "\u706b\u7403", "level": 1}])
        self.spell(name="\u706b\u7403")
        self.clean("\u6c34\u7403", say="\u706b\u7403")

    def test_an_item_that_names_it(self):
        self.sandbox.write_record("custom-items", "ring", {"id": "ring", "name": "Ring", "effects": [gives("Tin Lance")]})
        self.spell()
        self.clean()

    def test_what_nothing_names_leaves_no_name_behind(self):
        """It would come to light with the spell, the day it is shown."""
        self.brew()
        self.spell()
        self.clean()
        self.assertEqual(self.names(), [("Brass Lance", None, True)])

    def test_a_change_that_is_refused_leaves_no_other_name(self):
        self.brew(spellList=[{"name": "Tin Lance", "level": 1}])
        self.spell(updatedAt="2026-12-26T10:00:00.000Z")
        got = self.rename(name="Brass Lance", old={**LANCE, "meanwhile": True})
        self.assertFalse(got["got"]["ok"], got)
        self.assertEqual((got["told"], self.names()), ([], [("Tin Lance", None, True)]))

    def test_a_hero_who_may_have_it_out_of_an_option_does_not_lose_it(self):
        self.brew(options={"knacks": [{"id": "a", "name": "A", "effects": [gives("Tin Lance")]}]})
        self.sandbox.write_record("characters", "kim", {"id": "kim", "name": "Kim", "classes": [{"class": "oath", "level": 3}]})
        self.spell(dmOnly=False)
        got = self.rename(name="Tin Lance", dmOnly=True)["got"]
        self.assertFalse(got["ok"])
        self.assertIn("Kim has this spell", got["say"])

    def test_there_and_back(self):
        self.brew(spellList=[{"name": "Tin Lance", "level": 1}, {"name": "Brass Lance", "level": 1}])
        self.spell()
        self.clean()
        self.clean("Tin Lance", say="brass lance", old=LANCE)
        self.assertNotIn("tin lance", self.told())


class WhatIsSent(Seated):
    def test_a_level_that_holds_one_text(self):
        self.brew(options={"k": [{"effects": [{"type": "always_prepared_spells", "byLevel": {"3": "Tin Lance", "5": "Shield"}}]}]}, spellList="Tin Lance")
        self.spell()
        self.assertNotIn("tin lance", self.told())
        self.assertIn("shield", self.told())

    def test_an_accent_that_is_a_letter_of_its_own(self):
        loose, whole = (unicodedata.normalize(form, "\u00c9p\u00e9e Song") for form in ("NFD", "NFC"))
        self.brew(spellList=[{"name": loose}, {"name": "Shield"}])
        self.spell(name=whole)
        self.assertNotIn("song", self.told())
        self.spell(name=loose)
        self.brew(spellList=[{"name": whole}, {"name": "Shield"}])
        self.assertNotIn("song", self.told())

    def test_a_file_that_cannot_be_read_is_no_way_round(self):
        """An id stays through a rename, and it is not always the name."""
        for sid in ("old-name", "tin-lance-own", "tin-lance"):
            self.brew(spellList=[{"name": n} for n in ("Tin Lance", "Shield", "Oak Coat", "Bark", "Never Made")])
            path = self.spell(sid)
            self.spell("oak-coat", name="Oak Coat", dmOnly=False)
            self.sandbox.write_record("custom-spells", "called-bark", {"id": "called-bark", "name": "Bark", "sameAs": "Oak Coat"})
            path.write_text("{", encoding="utf-8")
            told = self.told()
            self.assertNotIn("tin lance", told, sid)
            for name in ("shield", "oak coat", "bark"):
                self.assertIn(name, told, "what is shown stays")
            path.unlink()
            self.assertIn("never made", self.told(), "a spell nobody has made is no secret")

    def test_a_file_that_is_in_use(self):
        self.brew(spellList=[{"name": "Tin Lance"}, {"name": "Shield"}])
        self.spell("old-name")
        real = table.read_record

        def busy(path):
            if path.stem == "old-name":
                raise PermissionError(13, "in use")
            return real(path)
        with mock.patch.object(table, "read_record", busy):
            self.assertNotIn("tin lance", self.told())

    def test_an_item_of_the_dms_own(self):
        ring = {"id": "ring", "name": "Ring", "effects": [gives("Tin Lance", "Shield"), {"type": "ac_bonus", "value": 1}]}
        self.sandbox.write_record("custom-items", "ring", ring)
        self.sandbox.write_record("custom-items", "hidden", {"id": "hidden", "name": "Hidden", "dmOnly": True})
        self.spell()
        for seat in (self.kim, None, "nonsense"):
            for path in ("/api/custom-items", "/api/custom-items/ring", "/api/custom-items?whole=1"):
                got = self.get(path, token=seat)
                self.assertEqual(got.status, 200)
                self.assertNotIn(SECRET, got.raw.lower(), path)
                self.assertIn(b"Shield", got.raw)
        self.assertNotIn(SECRET, self.get("/api/custom-items/ring?as=kim", token=self.dm).raw.lower())
        self.assertEqual(self.get("/api/custom-items/hidden", token=self.kim).status, 404)
        self.assertEqual(self.get("/api/custom-items/ring", token=self.dm).body, ring)


class WhatItCosts(Seated):
    """Counted, not timed: how often a file is asked for in one answer."""

    def test_the_own_spells_are_looked_at_once_for_an_answer(self):
        for i in range(30):
            self.spell(f"s{i}", name=f"Own Spell {i}", dmOnly=i < 5)
        for i in range(40):
            self.brew(f"c{i}", spellList=[{"name": "Own Spell 1"}, {"name": "Own Spell 9"}])
        # Not saved this very moment: a folder's time is not fine enough to tell one save from the next.
        os.utime(self.sandbox.data / "custom-spells", (1_700_000_000, 1_700_000_000))
        real, asked = table.what_decides, []

        def counted(path):
            asked.append(path.parent.name)
            return real(path)
        with mock.patch.object(table, "what_decides", counted):
            told = self.told()
        self.assertNotIn("own spell 1\"", told)
        self.assertEqual(told.count("own spell 9"), 40)
        self.assertLessEqual(asked.count("custom-spells"), 60)

    def test_what_is_kept_back_in_the_middle_of_an_answer(self):
        """The names are not carried past a save: a class saved after its secret spell may be in the same answer."""
        for rid in ("a", "b"):
            self.brew(rid, spellList=[{"name": "Shield"}])
        self.spell("other", name="Other", dmOnly=True)
        real = table._names_spells

        def late(value):
            if isinstance(value, dict) and value.get("id") == "b" and "spellList" in value and not done:
                done.append(1)
                self.spell()
                value["spellList"].append({"name": "Tin Lance"})
            return real(value)
        done = []
        with mock.patch.object(table, "_names_spells", late):
            self.assertNotIn("tin lance", self.told())
        self.assertTrue(done)

    def test_the_rules_of_a_campaign_are_asked_once_for_an_answer(self):
        own = [{"id": "own-k0xx", "name": "R", "kind": "words", "says": " ".join(f"[](people/p{i})" for i in range(6))}]
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "name": "C", "active": True, "tableRules": {"v": 1, "set": {}, "own": own}})
        for i in range(6):
            self.sandbox.write_record("npcs", f"p{i}", {"id": f"p{i}", "name": f"P{i}", "shown": True})
        lines = [{"id": f"L{i}", "ts": "2026-12-26T10:00:00.000Z", "type": "rule_step", "campaignId": "camp",
                  "payload": {"rule": "own-k0xx", "to": i, "hero": "kim"}, "characterId": "kim"} for i in range(100)]
        (self.sandbox.data / "events.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
        with mock.patch.object(table, "_shown", wraps=table._shown) as shown:
            got = self.get("/api/events", token=self.kim).body
        self.assertEqual(len(got), 100)
        self.assertLessEqual(shown.call_count, 6)


@unittest.skipUnless(NODE, "node is not installed")
class TheShelf(unittest.TestCase):
    def shelf(self, script):
        return ask("const say = (x) => console.log(JSON.stringify(x)); const shelf = await import(app + 'core/spellshelf.js');\n"
                   "const gives = (...n) => ({ type: 'always_prepared_spells', byLevel: { 3: n } });\n" + script)

    def test_an_option_names_spells_too(self):
        """It is missing where nobody has it, and it goes by its other name."""
        got = self.shelf("""const brew = [{ id: 'b', name: 'B', features: [{ effects: [{ type: 'choice', options: [{ effects: [gives('Deep Song')] }] }] }], options: { knacks: [{ name: 'K', effects: [gives('Old Fire', 'Shield')] }] } }];
          const spells = [{ id: 'fireball', name: 'Fireball' }, { id: 'shield', name: 'Shield' }], as = [{ id: 'called-old-fire', name: 'Old Fire', sameAs: 'Fireball' }];
          const now = shelf.withNames(brew, as, spells);
          say([shelf.missingSpells(brew, spells).map((m) => m.name), shelf.missingSpells(brew, spells, as).map((m) => m.name), now[0].options.knacks[0].effects[0].byLevel[3],
            shelf.withNames(now, as, spells) === now, brew[0].options.knacks[0].effects[0].byLevel[3][0], shelf.withNames(now, [], spells)[0] === brew[0]]);""")
        self.assertEqual(got, [["Deep Song", "Old Fire"], ["Deep Song"], ["Fireball", "Shield"], True, "Old Fire", True])

    def test_a_name_that_stands_anywhere(self):
        got = self.shelf("""const at = (b) => shelf.namesSpell(b, 'Tin Lance');
          say([at({ features: [{ effects: [gives('Shield')] }], spellTable: { byLevel: { 3: ['tin  LANCE'] } } }), at({ options: { k: [{ effects: [gives('Tin Lance')] }] } }),
            at({ subclasses: [{ spellList: [{ name: 'Tin-Lance' }] }] }), at({ features: [{ effects: [{ byLevel: { 3: 'Tin Lance' } }] }] }),
            at({ features: [{ name: 'Tin Lance', text: 'Tin Lance', effects: [gives('Shield')] }] }), at(null)]);""")
        self.assertEqual(got, [True, True, True, True, False, False])


if __name__ == "__main__":
    unittest.main()
