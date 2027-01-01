"""The rules a table plays by: the file of them, how they stand, and the DM's desk.

The file is held to the plan it was made from and to what the app really does:
a rule says "Not built yet" until some code asks for it. The shipped modules are
asked in node. What a player may know is held to the server's own answer.
"""
from __future__ import annotations

import copy
import json
import re
import unittest
from unittest import mock

from tests._harness import ROOT, Sandbox, table
import tests.test_link as link
from tests.test_items import NODE, ask, data
from tests.test_link import Browser
from tests.test_tablerules_secret import BOOK, COUNTS, DMS, FIXED, HUNT, RULES, STRESS

FILE = data("table-rules.json")
RULE = {r["id"]: r for r in FILE["rules"]}
PLAN = (ROOT / "docs" / "ACTION-PLAN-MECHANICS.md").read_text(encoding="utf-8")
# The rows that came after the plan: | M-01 | name | family | says | stands | how | packet | n |
LATER = {m[0]: m[1:] for m in re.findall(r"^\| (M-\d\d) \| (.*?) \| (.*?) \| .*? \| (?:lacks|partly) \| (.*?) \| (.*?) \| \d+ \|$",
                                         (ROOT / "docs" / "MECHANICS-FROM-LIBRARY.md").read_text(encoding="utf-8"), re.M)}
MAGIC = {"M-12", "M-34", *(f"M-{n}" for n in range(22, 29))}
CARRIED = {"self", "press", "table", "words", "later"}
BUILDER = "Playing the Game Character Creation Equipment Spells Feats Rules Glossary Gameplay Toolbox Magic Items"


class TheFile(unittest.TestCase):
    def test_every_row_of_the_plan_that_has_a_packet_is_in_it(self):
        rows = re.findall(r"^\| ([A-G][\d.]+) \| (.*?) \| (has|partly|lacks) \| (.*?) \| (.*?) \|$", PLAN, re.M)
        want = {r[0] for r in rows if re.search(r"\bP\d", r[4])}
        self.assertGreater(len(want), 200)
        want |= set(LATER)
        have = {x for r in FILE["rules"] for x in r.get("rows", [])}
        self.assertEqual((sorted(want - have), sorted(have - want)), ([], []))

    def test_the_families_are_the_ones_of_the_plan_and_none_is_empty(self):
        ids = [f["id"] for f in FILE["families"]]
        self.assertEqual([f["name"] for f in FILE["families"]], [
            "The base of the game", "Fighting", "Dying and healing", "Rest", "Magic", "Gear and loads", "Magic items", "Building a hero",
            "Minds, souls and standing", "Journey and world", "Between adventures", "Monsters", "The table"])
        order = [ids.index(r["family"]) for r in FILE["rules"]]
        self.assertEqual(order, sorted(order))
        self.assertEqual(set(order), set(range(len(ids))))

    def test_the_rows_that_came_after_the_plan(self):
        """52, each once, off, in the family and with the packet its table gives it."""
        self.assertEqual(sorted(LATER), [f"M-{n:02}" for n in range(1, 53)])
        family = {f["name"]: f["id"] for f in FILE["families"]}
        how = {"runs itself": "self", "press": "press", "tracked": "table"}
        built = {"M-31", "M-36"}                 # the party chest: test_v37_trade_screens.py; a use that comes back with a level: test_trackers.py
        built |= {row for row, (*_, packet) in LATER.items() if packet.startswith("P5")}      # what the table says and plays: test_rules_in_words.py
        built |= {"M-16", "M-24", "M-46", "M-49"}      # rolled on a table: test_ruletables.py
        built |= {"M-17", "M-33"}                # what clings to a hero: test_afflictions.py
        built |= {"M-02", "M-06", "M-07", "M-08", "M-41"}      # the DM's presses: test_presses.py
        for row, (_, where, goes, packet) in LATER.items():
            mine = [r for r in FILE["rules"] if row in r.get("rows", [])]
            with self.subTest(row):
                self.assertEqual(len(mine), 1)
                r = mine[0]
                self.assertEqual(r["family"], "magic-items" if row in MAGIC else family[where])
                self.assertEqual((r["source"], r["book"]["on"]), ({"from": "house"}, False))
                if row in built and packet in ("P8", "P9"):
                    self.assertEqual((r["carried"], r.get("waits"), r["hooks"]), ("press", None, ["dm:table" if packet == "P8" else "dm:cling"]))
                    continue
                if row in built and packet == "P7":
                    self.assertEqual((r["carried"], r.get("waits")), ("press", None))
                    self.assertTrue(r["hooks"][0] in ("dm:danger", "dm:mark", "roll:attack:ranged"), r["hooks"])
                    continue
                if row in built and not r.get("waits"):
                    # The server does not check it, so it does not say "Works by itself".
                    self.assertEqual(r["carried"], "table")
                    continue
                self.assertEqual(r["carried"], how[goes])
                self.assertTrue(r["waits"] and r["today"], "it says what it waits for, and what the table does meanwhile")
                if re.match(r"P\d", packet):
                    self.assertEqual(r["waits"], re.match(r"P\d+", packet).group())
                self.assertNotIn("before", r)

    def test_magic_items_have_a_family_of_their_own(self):
        ids = [f["id"] for f in FILE["families"]]
        self.assertEqual(ids[ids.index("gear") + 1], "magic-items")
        self.assertLessEqual({"attunement", "more-crafting", "sentient-items", "artifacts", "growing-items", "odd-tables"},
                             {r["id"] for r in FILE["rules"] if r["family"] == "magic-items"})

    def test_no_row_tells_how_many_books_it_is_from(self):
        for r in FILE["rules"]:
            self.assertNotRegex(json.dumps(r), r"(?i)\bM-\d+ |of \d+ books|\d books|your books", r["id"])

    def test_a_record_is_whole(self):
        self.assertEqual(len(RULE), len(FILE["rules"]))
        for r in FILE["rules"]:
            with self.subTest(r["id"]):
                self.assertRegex(r["id"], r"^[a-z][a-z0-9-]{1,59}$")
                self.assertNotRegex(r["id"], "^own-", "that is the DM's own")
                self.assertIn(r["kind"], {"variant", "subsystem", "gate", "effect", "tracker", "words"})
                self.assertIn(r["source"]["from"], {"srd", "house"})
                self.assertIn(r["carried"], CARRIED - {"later"})
                self.assertTrue(r["name"] and r["says"].endswith("."))
                self.assertIsInstance(r["book"]["on"], bool)
                self.assertTrue(set(r.get("hooks", [])) <= {h for h in r.get("hooks", []) if re.match(r"^[a-z][a-z0-9:_-]{0,59}$", h)})
                for key in ("conflicts", "needs", "replaces", "see"):
                    self.assertEqual([x for x in r.get(key, []) if x not in RULE], [])
                if r.get("waits") and r["book"]["on"]:
                    self.assertEqual(r["before"], {"on": False}, "the book has it and the app does not")
                if r.get("before") and not r.get("waits"):
                    self.assertTrue(1 <= r.get("since", 0) <= FILE["version"], "say since which version the app has it")
                keys = [s["key"] for s in r.get("settings", [])]
                self.assertEqual(len(keys), len(set(keys)))
                self.assertEqual(sorted(r["book"].get("settings", {})), sorted(keys))

    def test_what_the_book_says_fits_the_setting(self):
        for r in FILE["rules"]:
            for s in r.get("settings", []):
                with self.subTest(f"{r['id']}.{s['key']}"):
                    said = r["book"]["settings"][s["key"]]
                    self.assertTrue(s["says"])
                    self.assertIn(s["carried"], CARRIED - {"later"})
                    if s["kind"] == "choice":
                        self.assertIn(said, [o["v"] for o in s["options"]])
                        self.assertTrue(all(o["says"] for o in s["options"]))
                    elif s["kind"] == "number":
                        self.assertTrue(s["least"] <= said <= s["most"])
                    else:
                        self.assertIs(type(said), bool)

    def test_the_server_can_read_every_id_key_and_option(self):
        """A player is sent a setting only when its key and values are words the server takes."""
        for r in FILE["rules"]:
            sent = table._settings_seen(r.get("settings"))
            mine = [s for s in r.get("settings", []) if not s.get("dm")]
            self.assertEqual([s["key"] for s in sent], [s["key"] for s in mine])
            self.assertEqual([len(s.get("options", [])) for s in sent], [len(s.get("options", [])) for s in mine], r["id"])
            values = {s["key"]: r["book"]["settings"][s["key"]] for s in mine}
            self.assertEqual(table._values_seen(values, sent), values, r["id"])
        everything = {"v": 1, "set": {i: {"on": True} for i in RULE}, "own": []}
        self.assertIsNone(table.refuse_rules("campaigns", {"id": "c", "tableRules": everything}))

    def test_no_rule_of_the_file_reaches_a_score_a_dc_or_the_most_hit_points(self):
        self.assertIsNone(table.refuse_rules("campaigns", {"id": "c", "tableRules": {"own": [
            {**r, "id": f"own-{n:04}"} for n, r in enumerate(FILE["rules"])]}}))

    def test_a_rule_is_not_built_until_the_app_asks_for_it(self):
        """And one that the app asks for says so no longer."""
        code = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "app").rglob("*.js"))
        asked = set(re.findall(r"(?:settingsOf|isOn)\([^()]*(?:\([^()]*\))?[^()]*,\s*'([a-z][a-z0-9-]+)'", code))
        # What the app did before it had switches, or shows and leaves to the table.
        old = {i for i, r in RULE.items() if r.get("lock") or r.get("switchWaits") or r.get("kept")} | {"opportunity-attacks"}
        built = {i for i, r in RULE.items() if not r.get("waits")}
        # Points that a player spends are read by their kind, and a ready one that others are made from has no switch to ask for.
        old |= {i for i, r in RULE.items() if r.get("whose") == "player" or r.get("makes")}
        self.assertIn("poolsOnSheet(sources.tableRules", code)
        # One that is rolled on a table is found by its table: tests/test_ruletables.py plays them.
        old |= {t["rule"] for t in data("rule-tables.json")["tables"]} | {"random-tables"}
        self.assertIn("tablesOf(f, dm, r.id)", code)
        # And what clings to a hero by its thing: tests/test_afflictions.py.
        old |= {t["rule"] for t in data("afflictions.json")["things"]}
        self.assertIn("thingsOf(f, recordOf(campaign), r.id)", code)
        # And what a place does, by its danger: tests/test_dangers.py.
        old |= {t["rule"] for t in data("dangers.json")["dangers"]}
        self.assertIn("dangersOf(f, dm, r.id)", code)
        self.assertEqual(sorted(built - old - asked), [], "nothing asks for these: they need `waits`")
        self.assertEqual(sorted(asked - built), [], "the app asks for these: take their `waits` out")
        for i in sorted(asked & built):
            self.assertIn(i, RULE)
        for i in sorted(built - asked):
            for s in RULE[i].get("settings", []):
                if RULE[i].get("whose") == "player":
                    self.assertIn(f"state.settings.{s['key']}", code)
                    continue
                self.assertTrue(s.get("waits") or RULE[i].get("kept"), f"{i}.{s['key']}: nothing asks for it")

    def test_the_sets_name_rules_and_values_that_are_there(self):
        self.assertEqual([s["name"] for s in FILE["sets"]], ["As the 2024 rules", "Gritty", "Heroic"])
        for one in FILE["sets"]:
            for rid, to in one["set"].items():
                settings = {s["key"]: s for s in RULE[rid].get("settings", [])}
                self.assertEqual(table._values_seen(to.get("settings"), list(settings.values())), to.get("settings", {}), rid)

    def test_no_name_of_a_book_or_a_file_is_in_it(self):
        text = json.dumps(FILE)
        self.assertNotRegex(text, r"(?i)\.pdf|player's handbook|dungeon master's guide|tasha|xanathar|strixhaven|ravenloft|theros|eberron")
        for r in FILE["rules"]:
            if r["source"]["from"] == "srd":
                self.assertIn(r["source"].get("at", "Equipment").split(":")[0], BUILDER)

    def test_plain_words(self):
        for r in FILE["rules"]:
            for text in [r["says"], r.get("onSays", ""), r.get("offSays", ""), r.get("today", ""), r.get("note", "")]:
                self.assertNotRegex(text, r"[—–;]| - |!", r["id"])
                self.assertLess(len(text), 200, r["id"])


NODE_DB = """
const { MemoryAdapter, initDb, db } = await import(app + 'core/db.js');
const store = new MemoryAdapter(); await initDb({ inject: store });
const T = await import(app + 'core/tablerules.js');
const book = await read('table-rules.json');
const S = await import(app + 'core/store.js');
"""


@unittest.skipUnless(NODE, "needs node")
class HowTheyStand(unittest.TestCase):
    def test_the_version_of_the_file_is_the_one_a_campaign_starts_from(self):
        got = ask(NODE_DB + """const { newCampaign } = await import(app + 'core/campaign.js');
          console.log(JSON.stringify([T.RULES_VERSION, newCampaign('Marsh').tableRules]))""")
        self.assertEqual(got, [FILE["version"], {"v": 1, "seen": FILE["version"], "set": {}, "own": []}])

    def test_nothing_set_is_the_book_or_what_the_app_did(self):
        got = ask(NODE_DB + """const of = (laid) => T.joinRules(book, laid);
          console.log(JSON.stringify(['{}', '{"seen":1}', '{"set":7,"own":"x"}', 'null', '{"seen":' + book.version + '}'].map((t) => of(JSON.parse(t)).list.map((r) =>
            [r.id, r.differs, r.state.on, r.offer, r.mayPress && Boolean(r.waits)]))))""")
        for n, rules in enumerate(got):
            self.assertEqual(len(rules), len(RULE))
            for rid, differs, on, offer, odd in rules:
                r = RULE[rid]
                # A campaign from before the rule plays as it did, and is offered it.
                old = bool(r.get("before")) and not r.get("waits") and n < 4
                want = r["before"].get("on", r["book"]["on"]) if old else r["book"]["on"] and not r.get("waits")
                self.assertEqual((differs, on, offer, odd), (False, want, old and (want != r["book"]["on"] or bool(r["before"].get("settings"))), False), rid)

    def test_what_is_not_built_cannot_be_on(self):
        waiting = [i for i, r in RULE.items() if r.get("waits")]
        got = ask(NODE_DB + f"""const laid = {{ seen: 1, set: Object.fromEntries({json.dumps(waiting)}.map((i) => [i, {{ on: true }}])) }};
          const j = T.joinRules(book, laid);
          console.log(JSON.stringify([j.list.filter((r) => r.waits && (r.state.on || r.differs || r.goes !== 'later' || T.stateSays(r) !== 'Not built yet')).map((r) => r.id),
            j.list.filter((r) => !r.waits && r.goes === 'later').map((r) => r.id), T.shownRules(j).length, T.stateSays(j.get('classes')), T.stateSays(j.get('rests')), j.get('classes').mayPress]))""")
        self.assertEqual(got, [[], [], 0, "Always on", "On", False])

    def test_a_rule_the_book_has_and_this_table_never_used_is_offered_once(self):
        """On the day it is built. An older campaign plays on as it did."""
        got = ask(NODE_DB + """const mine = { version: 2, families: [{ id: 'a', name: 'A' }], rules: [{ id: 'instant', family: 'a', kind: 'variant',
            carried: 'self', book: { on: true }, before: { on: false }, since: 2 }] };
          const is = (laid) => { const r = T.joinRules(mine, laid).get('instant'); return [r.state.on, r.offer, r.differs]; };
          console.log(JSON.stringify([is({ seen: 1 }), is({}), is({ seen: 2 }), is({ seen: 1, set: { instant: { on: false } } }), is({ seen: 1, set: { instant: { on: true } } })]))""")
        self.assertEqual(got, [[False, True, False], [False, True, False], [True, False, False], [False, False, True], [True, False, False]])

    def test_settings_stay_in_their_bounds(self):
        got = ask(NODE_DB + """const mine = { rules: [{ id: 'f', kind: 'variant', carried: 'press', book: { on: false, settings: { gives: 'plus2', n: 3 } },
            settings: [{ key: 'gives', kind: 'choice', options: [{ v: 'adv' }, { v: 'plus2' }], carried: 'press' }, { key: 'n', kind: 'number', least: 1, most: 5, carried: 'words' }] }] };
          const is = (settings) => T.settingsOf(T.joinRules(mine, { set: { f: { on: true, settings } } }), 'f');
          console.log(JSON.stringify([is({ gives: 'adv', n: 5 }), is({ gives: 'three', n: 9 }), is({ n: '4' }), is([]), T.settingsOf(null, 'f') ?? 'none',
            T.joinRules(mine, {}).get('f').goes, T.bounded(mine.rules[0].settings[1], 99), T.isOn(undefined, 'f', true)]))""")
        self.assertEqual(got, [{"on": True, "gives": "adv", "n": 5}, *[{"on": True, "gives": "plus2", "n": 3}] * 3, "none", "words", 5, True])

    def test_families_count_what_is_on_and_changed_and_search_looks_in_all(self):
        got = ask(NODE_DB + """const j = T.joinRules(book, { seen: book.version, set: { 'opportunity-attacks': { on: false } }, own: [{ id: 'own-abcd', name: 'Tide', kind: 'words', family: 'nowhere' }] });
          const f = T.byFamily(j);
          console.log(JSON.stringify([f.map((x) => [x.id, x.on, x.changed, x.rules.length, x.later]), f.at(-1).rules.some((r) => r.id === 'own-abcd'),
            [...new Set(T.searchRules(j, 'horse').map((r) => r.family))].length, T.searchRules(j, 'rest HIT dice').map((r) => r.id), T.shownRules(j).map((r) => r.id), T.inUse(j).map((r) => r.id)]))""")
        self.assertEqual([x[0] for x in got[0]], [f["id"] for f in FILE["families"]])
        self.assertEqual(sum(x[3] for x in got[0]), len(RULE) + 1)
        fighting = next(x for x in got[0] if x[0] == "fighting")
        self.assertEqual(fighting[2], 1)
        self.assertTrue(got[1])
        self.assertGreater(got[2], 1)
        self.assertIn("rests", got[3])
        self.assertEqual(got[4:], [["opportunity-attacks"], ["opportunity-attacks", "own-abcd"]])

    def test_poison_and_disease_each_find_all_four(self):
        got = ask(NODE_DB + """const j = T.joinRules(book, {}); console.log(JSON.stringify(['poison', 'poisons', 'disease', 'diseases'].map((w) => T.searchRules(j, w).map((r) => r.id))))""")
        for found in got:
            self.assertLessEqual({"more-poisons", "poison-goods", "weapon-coating", "diseases"}, set(found))

    def test_a_rule_that_moved_to_another_family_keeps_how_it_stood(self):
        got = ask(NODE_DB + """const j = T.joinRules(book, { v: 1, seen: 2, set: { attunement: { on: true, settings: { limit: 5 } } }, own: [] }); const r = j.get('attunement');
          console.log(JSON.stringify([r.state.on, r.family, T.byFamily(j).find((f) => f.id === 'magic-items').rules.some((x) => x.id === 'attunement')]))""")
        self.assertEqual(got, [True, "magic-items", True])

    def test_failing_by_so_much_is_to_have_a_button(self):
        self.assertEqual((RULE["degrees"]["carried"], RULE["degrees"].get("waits")), ("press", None))

    def test_no_rule_changes_a_sheet_that_has_none(self):
        """The sheets of eight made heroes, leaf for leaf, with no rules, an untouched table and everything set."""
        got = ask(NODE_DB + """const { forgeParty } = await import(app + 'core/pregen.js'); const D = await import(app + 'core/ruledesk.js');
          const { compendia, dataFile } = await import(app + 'core/db.js');
          const c = await compendia('classes', 'species', 'backgrounds', 'feats', 'equipment'); c.srdEffects = await dataFile('srd-effects.json');
          const was = S.sources({ compendium: c, homebrew: [] });
          const heroes = forgeParty(8, was, 7).map((h, i) => ({ ...(h.character || h), id: 'h' + i }));
          // Points to spend are the one thing a sheet gets by itself: they are looked at alone.
          const all = { seen: 1, set: Object.fromEntries(book.rules.filter((r) => r.id !== 'luck-points').map((r) => [r.id, { on: !r.book.on }])) };
          const moves = (laid) => D.whatMoves(heroes, was, { ...was, tableRules: laid && T.joinRules(book, laid) });
          console.log(JSON.stringify([[heroes.length, ...[null, {}, { seen: 1 }, all].map((laid) => moves(laid).length)],
            moves({ set: { 'luck-points': { on: true } } }).map((h) => h.moves.map((m) => [m.name, m.was, m.now]))]))""")
        self.assertEqual(got[0], [8, 0, 0, 0, 0])
        self.assertEqual(got[1], [[["Action, luck and fate points", None, 3]]] * 8)


@unittest.skipUnless(NODE, "needs node")
class AsTheServerSaysIt(unittest.TestCase):
    """What the screens believe a player may know is what the server sends."""

    def cases(self):
        yield "the whole of it", RULES, DMS, COUNTS
        yield "nothing kept back", RULES, None, None
        yield "an empty table", {}, None, None
        for bad in (None, 7, [], {"set": 7}, {"own": {}}, {"set": {"flanking": 3}, "own": [7, None]}):
            yield f"{bad}", bad, None, None
        yield "hidden cannot be read", RULES, {"id": "camp", "hidden": 7}, None
        yield "hidden's set cannot", RULES, {"id": "camp", "hidden": {"set": []}}, None
        shown = copy.deepcopy(RULES)
        shown["own"].append(HUNT)
        shown["set"].update({"own-q7ra": {"on": True}, "dread": {"on": True}})
        yield "a secret one is in it too", shown, DMS, COUNTS
        yield "and shown", shown, {"id": "camp"}, COUNTS
        for name, more in {"every effect": {"rules": [{"type": k, **v} for k, v in FIXED.items()] + [{"type": "ac_bonus", "value": 1, "x": 2}]},
                           "a long text": {"says": "\U0001F409" * 900, "name": "a" * 99}, "marked": {"secret": True}, "marked by a word": {"seen": "secret"},
                           "a kind nobody knows": {"kind": "spell"}, "deep": {"rules": [{"type": "x", "rules": [[[[[[[[1]]]]]]]]}]},
                           "starts": {"starts": 5}, "odd numbers": {"settings": [{"key": "n", "kind": "number", "least": True, "most": 1e12}]},
                           "an empty list": {"hidden": [], "secret": ""}}.items():
            one = {"v": 1, "set": {"own-k3x9": {"on": True, "settings": {"most": 4, "n": 2}, "only": ["a", 7, "b c"]}}, "own": [{**STRESS, **more}]}
            yield name, one, None, COUNTS

    def test_the_view_of_a_player(self):
        cases, want = list(self.cases()), []
        box = Sandbox()
        box.__enter__()
        self.addCleanup(box.__exit__, None, None, None)
        path = box.dir / "table-rules.json"
        path.write_text(json.dumps({"rules": BOOK}), encoding="utf-8")
        for hid in ("kim", "bo"):                # a count is a hero's, and of nobody else
            box.write_record("characters", hid, {"id": hid})
        with mock.patch.object(table, "RULE_BOOK", path):
            for n, (_, laid, dm, counts) in enumerate(cases):
                cid = f"camp{n}"
                if dm is not None:
                    box.write_record("rules-dm", cid, {**dm, "id": cid})
                if counts is not None:
                    box.write_record("rule-counts", cid, {**counts, "id": cid})
                want.append(table.player_rules({"id": cid, "tableRules": laid}))
        self.assertGreater(len([w for w in want if w.get("own")]), 5)
        got = ask(NODE_DB + f"""const cases = {json.dumps([[c[1], c[2], c[3]] for c in cases])}; const small = {{ rules: {json.dumps(BOOK)} }};
          console.log(JSON.stringify(cases.map(([tableRules, dm, counts]) => T.playerView({{ tableRules }}, small, {{ dm, counts }}))))""")
        for case, w, g in zip(cases, want, got):
            with self.subTest(case[0]):
                self.assertEqual(g, json.loads(json.dumps(w)))

    def test_which_may_be_secret(self):
        cases = [STRESS, HUNT, *BOOK, *FILE["rules"], *({"kind": "tracker", **m} for m in (
            {}, {"rules": []}, {"rules": [{"type": "x"}]}, {"spend": [{"name": "x"}]}, {"spend": []}, {"whose": "player"}, {"whose": "dm"}, {"lock": "stays"},
            {"hooks": []}, {"hooks": ["dm:day"]}, {"hooks": ["roll:save"]}, {"hooks": "dm:day"}, {"hooks": [7]}, {"steps": [{"rules": [{}]}]}, {"steps": [{"rules": []}]},
            {"steps": 7}, {"hooks": 7}, {"rules": 1}, {"rules": 0}, {"kind": "variant"}, {"kind": "variant", "hooks": ["dm:foe"]}))]
        want = [table.may_be_secret(c) for c in cases]
        self.assertEqual({True, False}, set(want))
        scopes = [None, [], "attack", ["attack"], ["save"], ["spell_attack", "initiative"], ["unarmored_defense"], ["all"], ["save_dc"], ["undefined"], ["attack", "hp"], [7]]
        subs = [{"type": "ability_substitution", "replace": "con", "with": "cha", "scope": s} for s in scopes]
        self.assertEqual(ask(NODE_DB + f"console.log(JSON.stringify({json.dumps(subs)}.map(T.changesAScore)))"), [table._changes_a_score(e) for e in subs])
        self.assertEqual(ask(NODE_DB + f"console.log(JSON.stringify({json.dumps(cases)}.map(T.mayBeSecret)))"), want)

    def test_every_field_of_an_effect(self):
        src = (ROOT / "app/core/tablerules.js").read_text(encoding="utf-8")
        block = re.search(r"EFFECT_FIELDS = new Set\(\[(.*?)\]\)", src, re.S).group(1)
        self.assertEqual(set(re.findall(r"'(\w+)'", block)), set(table.EFFECT_FIELDS))


# A book of four rules that are built, and one that is not, so that the desk is
# tried now and not when the first packet lands.
DESK = NODE_DB + """
const D = await import(app + 'core/ruledesk.js'); const C = await import(app + 'core/campaign.js');
const ruled = { version: 1, families: [{ id: 'a', name: 'A' }], sets: [{ id: 'g', name: 'Gritty', set: { rest: { on: true, settings: { days: 7 } }, later: { on: true }, gone: { on: true } } }], rules: [
  { id: 'flank', name: 'Flank', family: 'a', kind: 'variant', carried: 'press', hooks: ['roll:attack:melee'], book: { on: false, settings: { gives: 'plus2' } },
    settings: [{ key: 'gives', says: 'Gives', kind: 'choice', options: [{ v: 'adv', says: 'Advantage' }, { v: 'plus2', says: '+2' }], carried: 'press' }] },
  { id: 'rest', name: 'Rest', family: 'a', kind: 'variant', carried: 'self', lock: 'stays', book: { on: true, settings: { days: 1, worth: 0 } },
    settings: [{ key: 'days', says: 'Days', kind: 'number', least: 1, most: 7, carried: 'self' }, { key: 'worth', says: 'Worth', kind: 'number', least: 0, most: 9, dm: true, carried: 'self' }] },
  { id: 'mobs', name: 'Mobs', family: 'a', kind: 'variant', carried: 'press', hooks: ['dm:foe'], book: { on: false } },
  { id: 'base', name: 'Base', family: 'a', kind: 'subsystem', carried: 'self', lock: 'always', book: { on: true } },
  { id: 'later', name: 'Later', family: 'a', kind: 'variant', carried: 'self', waits: 'P9', book: { on: true }, before: { on: false } }] };
const real = globalThis.fetch;
globalThis.fetch = async (u) => (String(u).endsWith('table-rules.json') ? { ok: true, status: 200, json: async () => ruled } : real(u));
await db.put('campaigns', { id: 'camp', name: 'Camp', active: true, day: 4, tableRules: { v: 1, seen: 1, set: {}, own: [] } });
const say = (x) => console.log(JSON.stringify(x));
let desk = await D.readDesk();
const set = async () => (await db.get('campaigns', 'camp')).tableRules.set;
const lines = async () => (await db.queryEvents({})).map((e) => [e.payload, e.summary, e.campaignId, e.characterId]);
const fight = { started: true, fightId: 'f-1', round: 3 };
"""


@unittest.skipUnless(NODE, "needs node")
class TheDesk(unittest.TestCase):
    def test_a_change_its_line_and_the_way_back(self):
        got = ask(DESK + """
          desk = await D.changeRule(desk, 'flank', { on: true }, { fight });
          const [one, inStore] = [structuredClone(await set()), S.getState().tableRules.get('flank').state.on];
          desk = await D.changeRule(desk, 'rest', { settings: { days: 99, worth: 4 } });
          desk = await D.changeRule(desk, 'rest', { settings: { worth: 5 } });       // the DM's own setting: no line
          desk = await D.changeRule(desk, 'rest', { on: false });                     // it has no switch
          desk = await D.changeRule(desk, 'base', { on: false });
          desk = await D.changeRule(desk, 'later', { on: true });
          const [two, told, log] = [structuredClone(await set()), await lines(), D.history(desk).map((e) => [e.round ?? null, e.moves.map((m) => [m.id, m.says])])];
          desk = await D.undo(desk); desk = await D.undo(desk);
          const three = structuredClone(await set());
          desk = await D.undo(desk); desk = await D.undo(desk);
          say([one, inStore, two, told, log, three, await set(), D.lastChange(desk), D.history(desk, 'flank').length])""")
        one, in_store, two, told, log, three, four, last, flank = got
        self.assertEqual((one, in_store), ({"flank": {"on": True, "settings": {"gives": "plus2"}}}, True))
        self.assertEqual(two["rest"], {"on": True, "settings": {"days": 7, "worth": 5}})
        self.assertEqual(sorted(two), ["flank", "rest"])
        self.assertEqual(told, [[{"rule": "flank", "on": True, "day": 4, "round": 3}, "The DM turned Flank on, round 3", "camp", None],
                                [{"rule": "rest", "settings": {"days": 7}, "day": 4}, "The DM changed Rest (Days: 7)", "camp", None]])
        self.assertEqual(log, [[None, [["rest", ["Worth: 5, not 4"]]]], [None, [["rest", ["Days: 7, not 1", "Worth: 4, not 0"]]]], [3, [["flank", ["turned on"]]]]])
        self.assertEqual(three["rest"], {"on": True, "settings": {"days": 1, "worth": 0}})
        self.assertEqual(four["flank"], {"on": False, "settings": {"gives": "plus2"}}, "the entry stays, or its lines leave the Story")
        self.assertEqual((last, flank), (None, 2))

    def test_a_change_waits_for_the_end_of_the_fight(self):
        got = ask(DESK + """
          desk = await D.changeRule(desk, 'flank', { on: true, settings: { gives: 'adv' } }, { fight, after: true });
          const waiting = [T.stateSays(desk.rules.get('flank')), await set()];
          desk = await D.applyWaiting(desk, fight);
          const during = structuredClone(await set());
          const none = await D.rulesAfterFight(desk.campaign, fight);
          const after = await D.rulesAfterFight(desk.campaign, null);
          const then = structuredClone(await set());
          desk = await D.changeRule(after, 'flank', { on: false }, { fight, after: true });
          desk = await D.applyWaiting(desk, { ...fight, fightId: 'f-2' });                 // a new fight
          const next = structuredClone(await set());
          desk = await D.changeRule(desk, 'flank', { on: true }, { fight, after: true });
          desk = await D.dropWaiting(desk, 'flank');
          say([waiting, during, Object.keys(none.dm.wait), then, await db.get('rules-dm', 'camp').then((d) => d.wait), next, await D.rulesAfterFight(desk.campaign, null),
            (await set()).flank.on])""")
        self.assertEqual(got, [["Waiting for the fight to end", {}], {}, ["flank"], {"flank": {"on": True, "settings": {"gives": "adv"}}}, {},
                               {"flank": {"on": False, "settings": {"gives": "adv"}}}, None, False])

    def test_a_secret_leaves_no_word(self):
        got = ask(DESK + """
          desk = await D.changeRule(desk, 'mobs', { on: true });
          const said = (await lines()).length;
          desk = await D.hideRule(desk, 'mobs');
          const hidden = [await set(), (await db.get('rules-dm', 'camp')).hidden.set, desk.rules.get('mobs').state.on, desk.rules.get('mobs').secret, T.shownRules(desk.rules).length];
          desk = await D.changeRule(desk, 'mobs', { on: false });
          const more = [(await lines()).length - said, structuredClone(await set())];
          desk = await D.showRule(desk, 'mobs');
          const shown = [await set(), (await db.get('rules-dm', 'camp')).hidden.set];
          const refused = await D.hideRule(desk, 'flank').then(() => 'hidden', (e) => e.message);
          say([hidden, more, shown, refused.startsWith('This cannot be secret')])""")
        self.assertEqual(got, [[{}, {"mobs": {"on": True}}, True, True, 0], [0, {}], [{"mobs": {"on": False}}, {}], True])

    def test_it_is_hidden_before_it_leaves_the_campaign(self):
        got = ask(DESK + """
          desk = await D.changeRule(desk, 'mobs', { on: true });
          const order = []; const put = store.put.bind(store);
          store.put = (kind, r) => { order.push([kind, Boolean((kind === 'campaigns' ? r.tableRules.set : r.hidden.set).mobs)]); return put(kind, r); };
          desk = await D.hideRule(desk, 'mobs'); desk = await D.showRule(desk, 'mobs'); say(order)""")
        self.assertEqual(got, [["rules-dm", True], ["campaigns", False], ["campaigns", True], ["rules-dm", False]])

    def test_a_set_is_a_whole_table_and_one_undo(self):
        got = ask(DESK + """
          desk = await D.changeRule(desk, 'flank', { on: true, only: ['kim'] });
          desk = await D.saveSet(desk, ' Winter table ');
          const plan = D.setPlan(desk, D.setsOf(desk).find((s) => s.id === 'g'));
          desk = await D.takePlan(desk, plan);
          const taken = structuredClone(await set());
          const back = D.setPlan(desk, D.setsOf(desk).find((s) => s.mine));
          desk = await D.undo(desk);
          say([plan.moves.map((m) => m.id), plan.notYet, plan.unknown, taken, back.moves.map((m) => [m.id, m.to.on, m.to.settings]), await set(), D.setsOf(desk).filter((s) => s.mine).map((s) => [s.name, s.set]),
            D.history(desk)[0].name, D.setPlan(desk, D.setsOf(desk).find((s) => s.mine)).moves.length]);""")
        ids, not_yet, unknown, taken, back, undone, mine, name, none = got
        self.assertEqual((ids, not_yet, unknown), (["flank", "rest"], ["Later"], ["gone"]))
        self.assertEqual(taken, {"flank": {"on": False, "settings": {"gives": "plus2"}, "only": ["kim"]}, "rest": {"on": True, "settings": {"days": 7, "worth": 0}}})
        self.assertEqual([b[:2] for b in back], [["flank", True], ["rest", True]])
        self.assertEqual((undone["flank"]["on"], undone["rest"]["settings"]["days"]), (True, 1))
        self.assertEqual(mine, [["Winter table", {"flank": {"on": True, "settings": {"gives": "plus2"}}}]], "no hero goes into a set")
        self.assertEqual((name, none), ("Taken back: Gritty", 0))

    def test_a_copy_put_back_is_noticed(self):
        got = ask(DESK + """
          desk = await D.changeRule(desk, 'flank', { on: true });
          const quiet = (await D.noticeOutside(desk)) === desk;
          await C.changeCampaign(desk.campaign, (c) => { c.tableRules.set = {}; });
          desk = await D.noticeOutside(await D.readDesk());
          const once = D.history(desk).map((e) => [e.outside ?? false, e.moves.map((m) => m.says)]);
          desk = await D.noticeOutside(await D.readDesk());
          say([quiet, once, D.history(desk).length])""")
        self.assertEqual(got, [True, [[True, [["turned off"]]], [False, [["turned on"]]]], 2])

    def test_a_file_out_and_in(self):
        own = {**STRESS, "rules": [], "source": {"from": "book", "file": "FILENAME.pdf", "page": 417093}}
        got = ask(DESK + f"""const own = {json.dumps(own)}, hunt = {json.dumps(HUNT)};
          await C.changeCampaign(desk.campaign, (c) => {{ c.tableRules.own = [own]; c.tableRules.set = {{ 'own-k3x9': {{ on: true, only: ['kim'] }}, flank: {{ on: true, settings: {{ gives: 'adv' }} }} }}; }});
          await db.put('rules-dm', {{ id: 'camp', hidden: {{ set: {{ 'own-q7ra': {{ on: true }} }}, own: [hunt] }}, counts: {{ 'own-q7ra': {{ table: 4 }} }}, log: [] }});
          desk = await D.readDesk();
          const [plain, whole] = [D.rulesFile(desk), D.rulesFile(desk, {{ secret: true }})];
          await db.put('campaigns', {{ id: 'two', name: 'Two', day: 1 }}); await db.del('rules-dm', 'camp');
          let two = await D.readDesk(await db.get('campaigns', 'two'));
          const plan = D.filePlan(two, whole); const before = (await db.get('campaigns', 'two')).tableRules ?? null;
          two = await D.takePlan(two, plan);
          const again = D.filePlan(two, whole);
          say([JSON.stringify(plain), JSON.stringify(whole), before, two.campaign.tableRules, two.dm.hidden, again.own.length, again.moves.length, S.getState().tableRules === null || S.getState().tableRules.get('flank').state.on])""")
        plain, whole, before, laid, hidden, new, moves, _ = got
        for word in ("Marsh", "own-q7ra", "FILENAME", "417093", "kim"):
            self.assertNotIn(word, plain)
        self.assertNotIn("FILENAME", whole)
        self.assertNotIn('"counts"', whole)
        self.assertIsNone(before)
        self.assertEqual((laid["set"]["flank"], laid["set"]["own-k3x9"]["on"]), ({"on": True, "settings": {"gives": "adv"}}, True))
        self.assertEqual([r["id"] for r in laid["own"]], ["own-k3x9"])
        self.assertEqual(([r["id"] for r in hidden["own"]], hidden["set"]), (["own-q7ra"], {"own-q7ra": {"on": True}}))
        self.assertEqual((new, moves), (0, 0), "the same file twice does nothing")
        self.assertIsNone(table.refuse_rules("campaigns", {"id": "two", "tableRules": laid}))

    def test_what_a_file_may_not_bring(self):
        bad = [{"id": "flank", "name": "Bundled", "kind": "words"}, {"id": "x", "name": "Odd id", "kind": "words"}, {"id": "own-aaaa", "name": "No kind"},
               *({"id": f"own-bad{n}", "name": k, "kind": "effect", "rules": [{"type": k, **v}]} for n, (k, v) in enumerate(FIXED.items())),
               {"id": "own-deep", "name": "Deep", "kind": "tracker", "steps": [{"from": 1, "rules": [{"type": "x", "options": [{"rules": [{"type": "hp_max", "value": 9}]}]}]}]},
               {"id": "own-sly1", "name": "Sly", "kind": "tracker", "whose": "player"}, 7]
        file = {"format": "toon-anvil-rules", "version": 1, "name": "Theirs", "own": [*bad, {"id": "own-good", "name": "Good", "kind": "words", "says": "Fine."}],
                "set": {"rest": {"on": True, "settings": {"days": 70}}, "nobody": {"on": True}, "own-sly1": {"on": True, "secret": True}, "own-bad0": {"on": True}}}
        got = ask(DESK + f"""const file = {json.dumps(file)};
          await C.changeCampaign(desk.campaign, (c) => {{ c.tableRules.own = [{{ id: 'own-good', name: 'Mine', kind: 'words' }}]; }});
          desk = await D.readDesk(); const plan = D.filePlan(desk, file); desk = await D.takePlan(desk, plan);
          const no = (f) => {{ try {{ D.filePlan(desk, f); return 'taken'; }} catch (e) {{ return e.message; }} }};
          const nasty = JSON.parse('{{"format":"toon-anvil-rules","version":1,"own":[],"set":{{"__proto__":{{"on":true}}}}}}');
          const nastier = {{ format: 'toon-anvil-rules', version: 1, set: {{}}, own: [JSON.parse('{{"id":"own-evil","name":"E","kind":"words","settings":[{{"__proto__":{{"x":1}}}}]}}')] }};
          say([plan.refused.map((r) => r.name), plan.unknown, plan.bounded, plan.moves.find((m) => m.id === 'rest').to, desk.campaign.tableRules.own.map((r) => [r.name, r.id === 'own-good']),
            [no(null), no({{}}), no({{ ...file, version: 9 }}), no(nasty)].includes('taken'), D.filePlan(desk, nastier).refused.length,
            desk.rules.list.find((r) => r.name === 'Good').state.on])""")
        self.assertEqual(got, [["Bundled", "Odd id", "No kind", *FIXED, "Deep", "A rule with no name", "Sly"][:3] + [*FIXED, "Deep", "Sly", "A rule with no name"],
                               ["nobody"], ["Rest: Days: 7"], {"on": True, "settings": {"days": 7, "worth": 0}}, [["Mine", True], ["Good", False]], False, 1, False])

    def test_two_screens_change_two_rules(self):
        got = ask(DESK + """// As the server does it: a save from an older copy is refused, and comes back with the newer one.
          const put = store.put.bind(store);
          store.put = async (kind, r, from) => { const had = await store.get(kind, r.id);
            if (from && JSON.stringify(had) !== JSON.stringify(from)) throw Object.assign(new Error('changed'), { status: 409, stored: structuredClone(had) });
            return put(kind, structuredClone(r)); };
          const other = await D.readDesk();
          desk = await D.changeRule(desk, 'flank', { on: true });
          await D.changeRule(other, 'rest', { settings: { days: 3 } });
          const d = await db.get('rules-dm', 'camp'); say([await set(), d.log.length, (await D.noticeOutside(await D.readDesk())).dm.log.length])""")
        self.assertEqual((sorted(got[0]), got[1], got[2]), (["flank", "rest"], 2, 2))

    def test_the_rules_in_hand_are_the_ones_of_the_campaign_played(self):
        got = ask(DESK + """const is = () => { const r = S.getState().tableRules; return r === undefined ? 'not read' : r === null ? 'none' : r.get('flank').state.on; };
          await db.put('campaigns', { id: 'old', name: 'Old' }); await C.placeRules(await db.get('campaigns', 'camp'));
          const out = [is()]; desk = await D.changeRule(desk, 'flank', { on: true }); out.push(is());
          let two = await D.readDesk(await db.get('campaigns', 'old')); two = await D.changeRule(two, 'flank', { on: true }); two = await D.changeRule(two, 'flank', { on: false }); out.push(is());
          const had = S.getState().tableRules; await C.changeCampaign(desk.campaign, (c) => { c.day += 1; }); out.push(S.getState().tableRules === had);
          await db.put('campaigns', { id: 'bare', name: 'Bare' }); await C.setActive('bare'); out.push(is()); out.push(S.sources().tableRules); say(out)""")
        self.assertEqual(got, [False, True, True, True, "none", None])

    def test_a_slow_read_does_not_bring_the_old_rules_back(self):
        got = ask(DESK + """await C.placeRules(desk.campaign); const old = structuredClone(desk.campaign);
          await new Promise((ok) => { setTimeout(ok, 5); }); desk = await D.changeRule(desk, 'flank', { on: true });
          await C.placeRules(old); say(S.getState().tableRules.get('flank').state.on)""")
        self.assertIs(got, True)

    def test_whose_phone_is_behind(self):
        got = ask(DESK + """const E = await import(app + 'core/events.js');
          E.setContext({ rules: 'aaa', characterId: 'kim' }); await E.log('roll', { total: 3 }); await E.log('journal', { text: 'x' });
          E.setContext({ rules: null, characterId: 'bo' }); await E.log('roll', { total: 3 }); const ev = await E.query({});
          say([ev.map((e) => e.rules ?? null), D.whoseIsBehind(ev, 'bbb'), D.whoseIsBehind(ev, 'aaa'), D.whoseIsBehind(ev, 'bbb', '2999')])""")
        self.assertEqual(got, [["aaa", None, None], ["kim", "bo"], ["bo"], []])

    def test_a_line_with_no_words_is_given_them(self):
        got = ask(DESK + """const E = await import(app + 'core/events.js'); await C.placeRules(await db.get('campaigns', 'camp'));
          await db.appendEvents([{ id: 'a', type: 'rule_changed', payload: { rule: 'flank', on: true, settings: { gives: 'adv' } } }, { id: 'b', type: 'rule_step', payload: { rule: 'gone', from: 1, to: 2 } }]);
          say([(await E.query({})).map((e) => e.summary), (await E.wholeLog()).map((e) => e.summary)])""")
        want = ["The DM turned Flank on (Gives: Advantage)", "A rule of the table: 1 to 2"]
        self.assertEqual(got, [want, want])

    def test_the_dry_run_compares_every_leaf(self):
        got = ask(DESK + """const { compendia, dataFile } = await import(app + 'core/db.js'); const { forgeParty } = await import(app + 'core/pregen.js');
          const c = await compendia('classes', 'species', 'backgrounds', 'feats', 'equipment'); c.srdEffects = await dataFile('srd-effects.json');
          const was = S.sources({ compendium: c, homebrew: [] });
          const heroes = forgeParty(3, was, 5).map((h, i) => ({ ...(h.character || h), id: 'h' + i, name: 'H' + i }));
          const base = heroes[0]; const other = { ...base, customFeatures: [{ name: 'X', text: 'x', effects: [{ type: 'speed_bonus', value: 10 }, { type: 'ac_bonus', value: 1 }] }] };
          // The same hero with a feature, against without: whatMoves takes two sources, so the hero is swapped on the way.
          const { derive } = await import(app + 'core/derive.js');
          const one = structuredClone(base); let n = 0; Object.defineProperty(one, 'customFeatures', { enumerable: true, get: () => ((n += 1), swap ? other.customFeatures : base.customFeatures) });
          let swap = false; const will = { get classes() { swap = true; return was.classes; }, ...Object.fromEntries(Object.entries(was).filter(([k]) => k !== 'classes')) };
          const moved = D.whatMoves([one], was, will); say([moved[0]?.moves.map((m) => [m.name, m.now - m.was]).sort(), D.leafSays('saves.wis.mod'), D.leafSays('skills.stealth.disadvantage')])""")
        self.assertIn(["Speed", 10], got[0])
        self.assertIn(["Armor Class", 1], got[0])
        self.assertEqual(got[1:], ["Wisdom saves", "Stealth: Disadvantage"])


def setUpModule():
    if link.sync_playwright is None:
        return
    link._pw = link.sync_playwright().start()
    try:
        link._browser = link.gym.launch(link._pw)
    except Exception as exc:                                     # noqa: BLE001
        print(f"no browser, so the browser tests are skipped: {type(exc).__name__}")


def tearDownModule():
    link.close_browser()
    link._pw = link._browser = None


STAND = """async () => { const s = (await import('/core/store.js')).getState(); const r = s.tableRules;
  const e = await import('/core/events.js');
  return [r === undefined ? 'not read' : r === null ? 'none' : r.get('opportunity-attacks').state.on, e.getContext().rules || null, Boolean(s.derived)]; }"""
WAIT = """async (want) => { const { getState } = await import('/core/store.js'); for (let i = 0; i < 200; i += 1) {
  const r = getState().tableRules; if (r && r.get('opportunity-attacks').state.on === want) return true; await new Promise((ok) => { setTimeout(ok, 200); }); } return false; }"""


class OnAPhone(Browser):
    """A phone has the rules before its first sheet, and hears of a change."""

    def lay(self, on, **more):
        got = self.put("/api/campaigns/camp", {"id": "camp", "name": "Camp", "active": True, "day": 1,
                                               "tableRules": {"v": 1, "seen": 1, "set": {"opportunity-attacks": {"on": on}}, "own": []}, **more}, token=self.dm)
        self.assertEqual(got.status, 200, got.raw)

    def host(self):
        out = self.post("/api/table/open", {"name": "DM", "campaignId": "camp"}).body
        self.dm, self.code = out["token"], out["code"]
        self.post("/api/table/start", {}, token=self.dm)

    def test_the_rules_come_with_the_hero_and_change_with_the_table(self):
        self.host()
        self.lay(False)
        kim = self.seat("Kim", "kim")
        page = self.page(token=kim, last="kim")
        page.goto(self.base + "/#sheet")
        page.wait_for_selector("#view [data-rendered='sheet']")
        on, stamp, drawn = page.evaluate(STAND)
        self.assertEqual((on, drawn), (False, True))
        self.assertEqual(stamp, self.get("/api/table", token=kim).body["rules"])
        page.evaluate("async () => { await (await import('/core/events.js')).log('roll', { total: 7 }); }")
        self.lay(True)
        self.assertTrue(page.evaluate(WAIT, True), "the phone never heard of it")
        page.wait_for_function("async (had) => (await import('/core/events.js')).getContext().rules !== had", arg=stamp)
        _, now, _ = page.evaluate(STAND)
        self.assertEqual(now, self.get("/api/table", token=kim).body["rules"])
        rolled = [e for e in self.get("/api/events", token=self.dm).body if e["type"] == "roll"]
        self.assertEqual([e.get("rules") for e in rolled], [stamp])

    def test_a_table_with_no_rules_is_drawn_as_ever(self):
        self.host()
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "name": "Camp", "active": True})
        page = self.page(token=self.seat("Kim", "kim"), last="kim")
        asked = []
        page.on("request", lambda r: asked.append(r.url))
        page.goto(self.base + "/#sheet")
        page.wait_for_selector("#view [data-rendered='sheet']")
        self.assertEqual(page.evaluate(STAND), ["none", None, True])
        self.assertEqual([u for u in asked if "table-rules.json" in u], [], "a table with no rules pays nothing for them")

    def test_a_lost_answer_stops_no_boot_and_is_asked_for_again(self):
        self.host()
        self.lay(False)
        page = self.page(token=self.seat("Kim", "kim"), last="kim")
        lost = []

        def lose(route):
            if len(lost) < 6:
                lost.append(1)
                return route.abort()
            return route.continue_()
        page.route("**/api/campaigns", lose)
        page.goto(self.base + "/#sheet")
        page.wait_for_selector("#view [data-rendered='sheet']")
        self.assertTrue(page.evaluate(WAIT, False), "it was never asked for again")
        self.assertGreater(len(lost), 3)


if __name__ == "__main__":
    unittest.main()
