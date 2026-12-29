"""What must hold when a class of the table's own is missing, stands beside another, or is changed.

docs/DESIGN-NOT-YETS.md, BREW-H2. The classes are made up (own_class_pages.py).
"""
from __future__ import annotations

import functools
import json
import re
import tempfile
import unittest
from pathlib import Path

import tests.test_words as words
from tests._harness import hurt
from tests.own_class_pages import KELP, STOKER, TINKER
from tests.test_items import NODE
from tests.test_own_class import BRASS, KIM, kim, record, run, shielded
from tests.test_own_origins import Origins

import extras
import giving

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


@functools.cache
def _kelp() -> str:
    return json.dumps(run("""const o = bench(PAGE); const by = o.pools[0]; Object.assign(o.cast, { how: 'points', pool: by.uid, most: by.most });
      o.features.find((f) => f.name === 'Deep Rites').suggestions.push({ effect: { type: 'always_prepared_spells', byLevel: { 5: ['Cure Wounds', 'Fly'] } }, confidence: 1, accepted: true });
      const r = own.finishedOrigin(o); r.features.find((f) => f.name === 'Deep Rites').effects = [{ type: 'always_prepared_spells', byLevel: { 5: ['Cure Wounds', 'Fly'] } }]; say(r);""", PAGE=KELP))


def kelp() -> dict:
    return json.loads(_kelp())


REEF = {"id": "reefbinder", "kind": "subclass", "name": "Reefbinder", "class": "kelp-wright", "ruleset": "2024",
        "features": [{"id": "reef", "name": "Reef", "level": 3, "text": "Coral.", "effects": [{"type": "resistance", "types": ["cold"]}]}]}
FIGHT = """
const eng = await import(app + 'core/engine.js'); globalThis.location ??= { origin: 'http://x', href: 'http://x/', search: '', hash: '' };
"""


@unittest.skipUnless(NODE, "node is not installed")
class WhenItIsNotHere(unittest.TestCase):
    """The hit points of a hero whose class this screen does not have."""

    HERO = kim(10, "stoker", hp={"max": 95, "current": 80, "temp": 0}, hitDice={"spent": {"stoker": 2}})

    def test_the_maximum_that_was_saved_stands(self):
        got = run("""const d = sheet(H); const e = sheet({ ...H, hp: { ...H.hp, override: 70 } }); const n = sheet({ ...H, hp: { current: 9 } });
          const two = sheet({ ...H, species: 'puddlefolk' }, C); const all = sheet(H, C);
          say([d.hp.max, d.hp.current, e.hp.max, n.hp.max, two.hp.max, all.hp.max, d.hitDice.pools[0].die, d.hitDice.pools[0].left]);""", H=self.HERO, C=record("stoker"))
        self.assertEqual(got[:3], [95, 80, 70])
        self.assertEqual(got[3], 10 + 2 + 9 * 7 - 2)          # nothing was saved, so a d8 is all there is to go by
        self.assertEqual(got[4:], [95, 95, None, 8])

    def test_a_blow_a_heal_and_the_rests_take_nothing_away(self):
        got = run(FIGHT + """const { strikeHero } = await import(app + 'modes/dm/runner.js');
          const s = sources({ compendium, homebrew: [] }); const now = (h) => h.hp.current;
          const d = derive(H, s); const short = eng.shortRest(H, d, { spendHitDice: 3 }).patch; const long = eng.longRest(H, d).patch;
          say([now(strikeHero(H, s, -5).hero), now(strikeHero(H, s, 5).hero), short.hp, short.hitDice.spent, long.hp.current, eng.suggestHitDice(d)]);""", H=self.HERO)
        self.assertEqual(got, [75, 85, {"max": 95, "current": 80, "temp": 0}, {"stoker": 2}, 95, {}])

    def test_a_species_that_gave_hit_points_is_missed_in_the_same_way(self):
        got = run("say(sheet({ ...K, species: 'puddlefolk', classes: [{ class: 'fighter', level: 1 }], hp: { max: 21, current: 20 } }).hp);", K=KIM)
        self.assertEqual((got["max"], got["current"]), (21, 20))

    def test_a_backup_brings_the_hero_and_the_class_back(self):
        got = run("""const transfer = await import(app + 'core/transfer.js'); const book = compendium.classes.map((c) => c.id);
          const file = (records) => JSON.stringify({ format: 'toon-anvil-backup', version: 1, records, events: [] });
          const tried = (r) => { const x = transfer.readFile(r, book); return [x.error || null, (x.heroes || []).length, x.warnings || []]; };
          say([tried(file({ characters: [H], homebrew: [C] })), tried(file({ characters: [H] })), tried(JSON.stringify(H)), tried(file({ characters: [{ ...H, classes: 4 }] }))[1]]);""",
                  H=self.HERO, C=record("stoker"))
        self.assertEqual(got[0], [None, 1, []])
        self.assertEqual(got[1], [None, 1, ['Kim Ironhand has a class that is not in this file and not here: stoker. The hero comes back, and that class counts once it is added.']])
        self.assertIn('There is no class called "stoker".', got[2][0])
        self.assertEqual(got[3], 0)


@unittest.skipUnless(NODE, "node is not installed")
class BesideAnother(unittest.TestCase):
    """Two classes with a pool of one name keep two counts."""

    def test_a_pool_named_like_a_bundled_one(self):
        """Whichever class comes first, the bundled one keeps the name its own rules pay from."""
        mind = record("stoker")
        mind["features"][1]["effects"] = [{"type": "resource", "own": True, "name": "Channel Divinity", "max": "classlevel", "recharge": "long"},
                                          {"type": "action_option", "name": "Glare", "action": "action", "cost": {"resource": "Channel Divinity", "amount": 1}}]
        got = run("""const two = [{ class: 'cleric', level: 5 }, { class: 'stoker', level: 5 }]; const at = (classes, resourceState = {}) => { const d = sheet({ ...K, classes, resourceState }, C);
            return [d.resources.filter((r) => r.name.startsWith('Channel')).map((r) => [r.name, r.current, r.max]).sort((a, b) => a[0].length - b[0].length), d.actions.find((a) => a.name === 'Glare').cost.resource]; };
          say([at(two), at([two[1], two[0]]), at(two, { 'Channel Divinity': 1 }), at([two[1]])]);""", K=KIM, C=mind)
        mine = "Channel Divinity (Stoker)"
        self.assertEqual(got[0], [[["Channel Divinity", 2, 2], [mine, 5, 5]], mine])
        self.assertEqual(got[1], got[0])
        self.assertEqual(got[2], [[["Channel Divinity", 1, 2], [mine, 5, 5]], mine])
        self.assertEqual(got[3], [[["Channel Divinity", 5, 5]], "Channel Divinity"])

    def test_points_and_great_spells_pay_from_their_own(self):
        got = run("""const made = (page, name, pool) => { const o = bench(page.replaceAll('Tinker', name).replaceAll('tinker', name.toLowerCase())); o.great[6] = '10'; o.spells = '6: Sunbeam, Heal'; return own.finishedOrigin(o); };
          const [A, B] = [made(PAGE, 'Tinker'), made(PAGE, 'Binder')]; for (const c of [A, B]) c.features[1].effects = [{ type: 'always_prepared_spells', byLevel: { 1: ['Shield'] } }];
          const h = { ...K, classes: [{ class: 'tinker', level: 10 }, { class: 'binder', level: 10 }], choices: { 'own:tinker:great-6': 'sunbeam', 'own:binder:great-6': 'heal' } };
          const d = sheet(h, A, B); const { castNow } = await import(app + 'core/casting.js');
          const heal = castNow(h, d, { name: 'Heal', level: 6, classes: [] }, { pool: d.grantedSpells.find((s) => s.name === 'Heal').pool });
          say([d.resources.map((r) => r.name).sort(), d.grantedSpells.filter((s) => s.pool).map((s) => [s.name, s.pool]), d.saveDcs.map((x) => x.points.pool), heal.hero.resourceState]);""", K=KIM, PAGE=TINKER)
        self.assertEqual(got, [["Coils", "Coils (Binder)", "Great spell 6", "Great spell 6 (Binder)"], [["Sunbeam", "Great spell 6"], ["Heal", "Great spell 6 (Binder)"]],
                               ["Coils", "Coils (Binder)"], {"Great spell 6 (Binder)": 0}])


@unittest.skipUnless(NODE, "node is not installed")
class FromThePage(unittest.TestCase):
    def test_a_column_headed_bonus_is_the_proficiency_bonus(self):
        self.assertEqual([c["key"] for c in kelp()["columns"]], ["brine_points", "brine_limit", "foam_die"])
        got = run("""const cols = (p) => own.finishedOrigin(bench(p)).columns.map((c) => c.name); const other = PAGE.replaceAll('| Bonus |', '| Tide |');
          say([cols(other), cols(PAGE.replace('| Bonus |', '| Proficiency |')), cols(STOKER.replace('Ember Die', 'Bonus'))]);""", PAGE=KELP, STOKER=STOKER)
        self.assertEqual(got, [["Brine Points", "Brine Limit", "Foam Die"]] * 2 + [["Embers", "Bonus"]])

    def test_one_back_on_a_short_rest_and_all_on_a_long_one(self):
        rec = kelp()
        self.assertEqual(rec["features"][0]["effects"], [{"type": "resource", "own": True, "name": "Brine Points", "max": "brine_points", "recharge": "long", "shortRest": 1, "most": "brine_limit"}])
        got = run("""const words = ['When you finish a Short Rest, you regain two expended Brine Points. You regain all Brine Points when you finish a Long Rest.',
              'You regain all expended Brine Points when you finish a Short or Long Rest.', 'You regain all Brine Points when you finish a Long Rest and one when you finish a Short Rest.'];
          const old = PAGE.slice(PAGE.indexOf('You regain one'), PAGE.indexOf('### Level 1: Extra')); const pool = (r) => { const e = r.features[0].effects[0]; return [e.recharge, e.shortRest ?? null]; };
          const again = own.finishedOrigin(own.openOrigin(C)); const file = own.finishedOrigin(own.readOrigin(fromJson(JSON.stringify(C), {}).results[0]));
          const h = { ...K, classes: [{ class: 'kelp-wright', level: 5 }], resourceState: { 'Brine Points': 4 } }; const eng = await import(app + 'core/engine.js');
          say([words.map((w) => pool(own.finishedOrigin(bench(PAGE.replace(old, `${w}\\n\\n`))))), pool(again), pool(file), eng.shortRest(h, sheet(h, C)).patch.resourceState]);""", PAGE=KELP, C=rec, K=KIM)
        self.assertEqual(got, [[["long", 2], ["short", None], ["long", 1]], ["long", 1], ["long", 1], {"Brine Points": 5}])

    def test_magic_and_a_style_the_page_names_are_not_passed_over(self):
        got = run("""const o = bench(PAGE); const before = cls.classWarns(o); o.cast.how = 'as'; o.cast.as = 'cleric'; const s = bench(STOKER);
          say([before, o._guess.cast ?? null, o.style, own.finishedOrigin(o).features.find((f) => f.name === 'Fighting Style').effects.map((e) => e.from), cls.classWarns(o).filter((w) => /spellcasting/.test(w)), cls.classWarns(s), s._guess.cast ?? null]);""",
                  PAGE=KELP, STOKER=STOKER)
        self.assertEqual(got, [['The page names Wisdom as its spellcasting ability, and it is set to "It does not cast". Choose how it casts.'], True, "2", ["styles"], [], [], None])


@unittest.skipUnless(NODE, "node is not installed")
class WhenItIsChanged(unittest.TestCase):
    def test_a_column_taken_away_is_named_with_all_that_used_it(self):
        engine = record("tinker")
        engine["features"][-1]["effects"] = [{"type": "damage_rider", "dice": "2 coil_die", "trigger": "on_hit"}]
        got = run("""store.setState({ homebrew: [C, B] }); const o = own.openOrigin(C); const before = cls.classWarns(o); o.columns = o.columns.filter((c) => c.key !== 'coil_die');
          say([before.filter((w) => /coil_die|Coil Die/.test(w)), cls.classWarns(o).filter((w) => /Coil Die/.test(w)), own.originLacks(o, { classes: compendium.classes }, [], [])]);""", C=engine, B=BRASS)
        self.assertEqual(got[0], [])
        self.assertEqual(got[1], ['"Coil Die" is no longer a number of this class, and these use it: Great Engine; Brass Grip of Brass Hand. Those rules count for nothing until they name something else.'])

    def test_a_die_that_is_not_there_is_left_out_and_said(self):
        bare = record("tinker")
        bare["columns"] = []
        got = run("""const d = sheet({ ...K, classes: [{ class: 'tinker', level: 5, subclass: 'brass-hand' }] }, C, B);
          say([d.damageRiders, d.missing, d.resources.map((r) => [r.name, r.max, r.most ?? null, r.die ?? null]), d.saveDcs[0].points.most, sheet({ ...K, classes: [{ class: 'fighter', level: 5 }] }).missing ?? null]);""", K=KIM, C=bare, B=BRASS)
        self.assertEqual(got, [[], [{"from": "Brass Grip", "word": "coil_die"}, {"from": "Tinker", "word": "coil_limit"}, {"from": "Coils", "word": "coil_limit"}, {"from": "Coils", "word": "coil_die"}], [["Coils", 5, None, None]], 9, None])

    def test_a_die_that_comes_later_is_no_die_yet(self):
        late = record("tinker")
        late["columns"][1]["steps"] = [[5, "1d6"]]
        late["features"][1]["effects"] = [{"type": "unarmed_strike", "die": "coil_die"}, {"type": "damage_rider", "dice": "coil_die", "trigger": "on_hit"}]
        got = run("""const at = (level) => { const d = sheet({ ...K, classes: [{ class: 'tinker', level }] }, C); return [d.attacks[0].damage, d.damageRiders.map((r) => r.dice), d.resources[0].die ?? null, d.missing ?? null]; };
          say([at(1), at(9)]);""", K=KIM, C=late)
        self.assertEqual(got, [["1", [], None, None], ["1d6", ["1d6"], "1d6", None]])


@unittest.skipUnless(NODE, "node is not installed")
class OnPaper(unittest.TestCase):
    def test_the_scores_of_a_sheet_and_of_the_measure_follow_the_class(self):
        got = run("""const { sheetData, sheetJson, sheetHtml } = await import(app + 'homebrew/sheet.js'); const { makeCharacter } = await import(app + 'sim/campaign.js');
          const s = sources({ compendium, homebrew: [C, B] }); store.setState({ homebrew: [C, B] }); const d = sheetData(B, 10, s).derived;
          say([d.abilities, d.spellcasting.saveDc, makeCharacter('kelp-wright', 'reefbinder', 10, s).abilities.wis, makeCharacter('fighter', null, 10, s).abilities.str, sheetJson(B, 10, s), sheetHtml(B, 10, s).includes('Kelp Wright')]);""",
                  C=kelp(), B=REEF)
        self.assertEqual(got[0], {"wis": 15, "cha": 14, "con": 13, "dex": 12, "str": 10, "int": 8})
        self.assertEqual(got[1:4], [8 + 4 + 2, 15, 15])
        self.assertEqual((got[4]["className"], got[4]["spellcasting"]["slots"], got[4]["spellcasting"]["alwaysPrepared"]), ("Kelp Wright", [], ["Cure Wounds", "Fly"]))
        self.assertTrue(got[5])

    @unittest.skipIf(extras.missing(extras.WRITE_PDF), "reportlab is not installed")
    def test_the_printed_sheet_says_it_in_the_words_of_the_class(self):
        import make_pdf                                                  # noqa: PLC0415
        sheet = run("""const { sheetJson } = await import(app + 'homebrew/sheet.js');
          const s = sources({ compendium, homebrew: [C, B] }); store.setState({ homebrew: [C, B] }); say(sheetJson(B, 10, s));""", C=kelp(), B=REEF)
        heard, real = [], make_pdf.escape
        make_pdf.escape = lambda t: heard.append(str(t)) or real(t)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                make_pdf.build(sheet, Path(tmp) / "a.pdf")
        finally:
            make_pdf.escape = real
        said = " ".join(heard)
        self.assertIn("Fly", said)
        self.assertIn("Kelp Wright", said)
        self.assertNotIn("kelp-wright", said)

    def test_a_pool_and_its_column_are_said_once(self):
        got = run("""const up = await import(app + 'core/levelup.js'); const { columnsOf } = await import(app + 'core/rules2024.js');
          const at = (level) => sheet({ ...K, classes: [{ class: 'kelp-wright', level }] }, C);
          say([up.levelChanges(at(1), at(5)).rows.map((r) => r.name), columnsOf(at(5)).map((c) => c.name)]);""", K=KIM, C=kelp())
        self.assertEqual(sorted(got[0]), sorted(set(got[0])))
        self.assertIn("Brine Points", got[0])
        self.assertEqual(got[1], ["Brine Limit", "Foam Die"])


class AtTheServer(unittest.TestCase):
    def test_what_the_own_class_gives_counts_in_what_a_hero_may_give(self):
        rec = record("stoker")
        rec["features"] += [{"level": 20, "name": "Great Voice", "text": "", "effects": [{"type": "ability_increase", "add": {"cha": 4}, "max": 24}]},
                            {"level": 6, "name": "Far Walk", "text": "You know Arcana when you see it.", "effects": [{"type": "proficiency", "kind": "skill", "values": ["Survival"]}]}]
        rec["options"] = {"tricks": [{"id": "pick", "name": "Pick", "effects": [{"type": "proficiency", "kind": "tool", "values": ["Thieves' Tools"]}]}]}
        books = {"stoker": rec}
        at = lambda level, **more: {**kim(level, "stoker"), "abilities": {**KIM["abilities"], "cha": 16}, "choices": {}, **more}
        self.assertEqual([giving.may_know(at(n), "survival", books.get) for n in (5, 6)], [False, True])
        # What the page only offers, or only speaks of, is not theirs.
        self.assertEqual([giving.may_know(at(20), s, books.get) for s in ("athletics", "arcana")], [False, False])
        self.assertTrue(giving.may_use(at(1), "smith-s-tools", books.get))
        second = at(1, classes=[{"class": "fighter", "level": 1}, {"class": "stoker", "level": 1}])
        self.assertFalse(giving.may_use(second, "smith-s-tools", books.get))
        self.assertEqual([giving.may_use(at(3, choices=c), "thieves-tools", books.get) for c in ({}, {"own:stoker:tricks-1": "pick"})], [False, True])
        self.assertEqual([giving.ability_mod(at(n), "cha", books.get) for n in (19, 20)], [3, 5])
        # A record that is not a class, under a class's id, is not read as one.
        self.assertFalse(giving.may_use(at(1), "smith-s-tools", {"stoker": {**rec, "kind": "feat"}}.get))


    @unittest.skipUnless(NODE, "node is not installed")
    def test_the_line_of_tools_of_an_own_class_is_read_as_the_sheet_reads_it(self):
        lines = ["Thieves' Tools", "Smith\u2019s Tools, and Thieves\u2019 Tools", "Disguise Kit, Forgery Kit or Thieves\u2019 Tools", "Thieves' Tools or a Musical Instrument",
                 "Herbalism Kit if you have no Thieves' Tools", "Choose 1 Musical Instrument", "None"]
        recs = [{**record("stoker"), "toolProficiencies": line} for line in lines]
        hero = {**kim(1, "stoker"), "choices": {"tool-stoker": "lute"}}
        page = run("""const { slug } = await import(app + 'core/rules2024.js');
          say(RECS.map((c) => sheet(H, c).tools.map((t) => slug(t.name)).sort()));""", H=hero, RECS=recs)
        tools = [c["tool"] for c in giving.catalogue()["help"]["choices"] if c.get("tool")]
        for line, rec, said in zip(lines, recs, page):
            with self.subTest(line):
                self.assertEqual(sorted(t for t in tools if giving.may_use(hero, t, {"stoker": rec}.get)), [t for t in said if t in tools])
        self.assertEqual([("thieves-tools" in p, "lute" in p) for p in page], [(True, False), (True, False), (False, False), (False, False), (False, False), (False, True), (False, False)])


class OnTheScreens(Origins):
    def test_the_players_sheet_without_the_class(self):
        self.keep("characters", kim(10, "stoker", hp={"max": 95, "current": 80, "temp": 0}))
        page = self.open("sheet")
        self.shows(page, "This hero's class, stoker, is not among the rules here.", ".not-here")
        self.assertEqual(self.derived(page, "[d.hp.current, d.hp.max]"), [80, 95])
        for button, want in (("Damage", 75), ("Heal", 80)):
            hurt(page, 5, button)
            self.came(lambda: self.kim()["hp"]["current"], want)
        self.assertEqual(self.kim()["hp"]["max"], 95)
        self.assertEqual(page.crashed, [])

    def test_a_backup_with_such_a_hero_is_restored(self):
        page = self.open("settings")
        def bring(records):
            with page.expect_file_chooser() as chosen:
                page.click("button:text-is('Restore from a file')")
            text = json.dumps({"format": "toon-anvil-backup", "version": 1, "records": records, "events": []})
            chosen.value.set_files([{"name": "all.json", "mimeType": "application/json", "buffer": text.encode()}])
        who = kim(5, "kelp-wright", hp={"max": 60, "current": 41, "temp": 0}, id="mia", name="Mia Kelp")
        bring({"characters": [who]})
        self.shows(page, "Mia Kelp has a class that is not in this file and not here: kelp-wright.")
        page.locator(".staged button:text-is('Cancel')").click()
        bring({"characters": [who], "homebrew": [kelp()]})
        self.shows(page, "New here: 1 hero and 1 homebrew entry.")
        self.assertEqual(page.locator(".staged", has_text="not here").count(), 0)
        page.click("button:text-is('Add what is missing')")
        self.came(lambda: (self.sandbox.data / "characters" / "mia.json").exists() and self.disk("characters", "mia")["hp"], {"max": 60, "current": 41, "temp": 0})
        # The records are written one after another, the hero first: the class is waited for too.
        self.came(lambda: (self.sandbox.data / "homebrew" / "kelp-wright.json").exists() and self.disk("homebrew", "kelp-wright")["hitDie"], 12)
        page.wait_for_timeout(500)
        bring({"characters": [who]})
        self.shows(page, "Already here", ".staged")
        self.assertEqual(page.locator(".staged", has_text="not here").count(), 0)
        self.assertEqual(page.crashed, [])

    def test_the_review_says_it_all(self):
        page = self.bench()
        self.drop(page, ("kelp.md", KELP))
        self.press(page, "Open the review")
        box = self.origin(page, "Kelp Wright")
        self.assertIn('Choose how it casts.', box.inner_text())
        self.assertEqual(box.get_by_label("It comes back").first.input_value(), "one")
        self.assertEqual(box.get_by_label("A fighting style").input_value(), "2")
        chips = dict(zip(box.locator(".hb-feature summary strong").all_text_contents(), box.locator(".hb-feature summary .chip").all_text_contents()))
        self.assertEqual([chips[n] for n in ("Brine", "Extra Attack", "Fighting Style", "Deep Rites")], ["counted below", "counted", "counted below", "text only"])
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Kelp Wright is saved.")
        self.assertEqual(self.disk("homebrew", "kelp-wright")["features"][0]["effects"][0]["shortRest"], 1)
        self.assertEqual(page.crashed, [])

    def test_its_name_everywhere(self):
        self.keep("homebrew", kelp())
        self.keep("homebrew", REEF)
        self.keep("characters", kim(5, "kelp-wright", "reefbinder", hp={"max": 60, "current": 60, "temp": 0}, campaignId="camp"))
        self.keep("campaigns", {"id": "camp", "name": "Tides", "active": True})
        self.host()
        token = self.seat("Kim", "kim")
        for screen, role in (("sheet", "player"), ("build", "player"), ("table", "player"), ("dm-stage", "dm"), ("dm-setup", "dm")):
            page = self.open(screen, role=role, token=token if role == "player" else self.dm)
            page.wait_for_selector("[title*='Kelp Wright 5']", state="attached") if screen == "dm-stage" else self.shows(page, "Kelp Wright", "body")
            if screen == "dm-setup":
                self.shows(page, "Kelp Wright \u00b7 1/1 features live", "main")
            with self.subTest(screen):
                self.assertEqual(re.findall(r"(?i)[^\n]*kelp-wright[^\n]*", page.locator("body").inner_text()), [])
                self.assertEqual(page.locator("[title*='kelp-wright' i]").count(), 0)
                self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
