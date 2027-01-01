"""The DM's one screen: five tabs, Set up and Run, on an invented adventure.

The first class is the reading and the arithmetic alone (core/screen.js), run in
Node. The rest is the screen in a browser: what stands where, what a press
saves, and what a player is never sent.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

import tests.test_v36_keys as keys
import tests.test_words as words
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
APP = Path(__file__).resolve().parent.parent / "app"

READ = "Salt wind blows through a cracked bell. Something shuffles in the dark below."
ROOF = ("A rope hangs down. A character who makes a successful DC 14 Dexterity (Acrobatics) check swings across. On a failed check, the character falls "
        "and takes 7 (2d6) bludgeoning damage.\n\nA DC 12 Intelligence (History) check tells whose bell it was.\n\nThe door to the stair is locked.")
TRAP = "Trap. The third step is trapped. A successful DC 15 Wisdom (Perception) check shows a wire. When somebody steps on it, a grate falls: DC 13 Dexterity saving throw, or 10 (3d6) piercing damage."
FIGHT = ("Three [Goblin Warriors](monsters/goblin-warrior) and an [Ogre](monsters/ogre) guard the salt. The [Bandit Captain](monsters/bandit-captain) fled to the coast last week.\n\n"
         "If the party rings the bell, two more goblins arrive on round 3.")
TALK = "[Orla Venn](people/orla) waits by the fire. A DC 13 Charisma (Persuasion) check makes her say \u201cthe tide took them all, every last one\u201d."
ROAD = "It is 60 miles of road and marsh to the lighthouse, three days of travel. The travel is slow in the marsh."


def page(rid, name, order, *parts, depth=1, **more):
    return {"id": rid, "kind": "lore", "campaignId": "c", "name": name, "shown": False, "adventure": "adv", "book": "salt-bell", "within": "root", "order": order, "depth": depth,
            "createdAt": f"2026-01-01T00:00:{order % 60:02d}Z", "parts": [{"id": f"{rid}-{i}", "who": "dm", **p} for i, p in enumerate(parts)], **more}


BELL = [
    {**page("root", "The Salt Bell", 0), "within": None, "depth": 0},
    page("ch1", "The Bell Tower", 10, {"text": READ, "as": "read"}, {"text": ROOF}, {"text": TRAP}),
    page("cellar", "The Salt Cellar", 20, {"text": FIGHT}, depth=2),
    page("fire", "By the Fire", 30, {"text": TALK}, depth=2),
    page("ch2", "The Marsh Road", 40, {"text": ROAD}),
]
ORLA = {"id": "orla", "name": "Orla Venn", "campaignId": "c", "shown": False, "notes": ["She sold the bell."], "disposition": 0}


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Reading(unittest.TestCase):
    def js(self, body):
        code = f"const s = await import({json.dumps((APP / 'core/screen.js').as_uri())}); const pages = {json.dumps(BELL)}; const out = await (async () => {{ {body} }})(); console.log(JSON.stringify(out));"
        fake = "globalThis.localStorage = { getItem: () => null, setItem() {} }; globalThis.document = { addEventListener() {}, createElement: () => ({}), querySelector: () => null }; globalThis.addEventListener = () => {}; globalThis.window = globalThis; globalThis.location = { hash: '', origin: 'http://x' };"
        got = subprocess.run(["node", "--input-type=module", "-e", fake + code], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-1500:])
        return json.loads(got.stdout.splitlines()[-1])

    def test_a_scene_out_of_its_words(self):
        tower, cellar, fire, road = self.js("return ['ch1', 'cellar', 'fire', 'ch2'].map((id) => s.sceneOf(pages.find((p) => p.id === id)));")
        self.assertEqual([(c["dc"], c["ask"]["skill"], bool(c["cost"])) for c in tower["checks"]], [(14, "acrobatics", True), (12, "history", False)])
        self.assertIn("falls", tower["checks"][0]["cost"])
        trap, = tower["traps"]
        self.assertEqual((trap["spot"]["dc"], trap["save"]["ask"]["save"], trap["harm"], trap["missing"]), (15, "dex", "10 (3d6) piercing damage", ["disarm"]))
        self.assertEqual([(f["id"], f["count"], f.get("named")) for f in cellar["foes"]], [("goblin-warrior", 3, None), ("ogre", 1, None), ("bandit-captain", 1, True)])
        self.assertEqual(cellar["ifs"][0]["when"], "the party rings the bell")
        self.assertEqual(len(cellar["waves"]), 1)
        self.assertEqual(fire["people"], ["orla"])
        self.assertEqual([x["kind"] for x in (tower, cellar, fire, road)], ["explore", "fight", "talk", "road"])

    def test_gaps_are_filled_kept_and_left_out(self):
        got = self.js("""let p = pages.find((x) => x.id === 'cellar'); const all = s.openGaps(p); const kinds = all.map((g) => g.kind);
          p = s.putDrafts(p, [{ id: all[0].id, text: 'They want the salt.' }, { id: 'gone', text: 'x' }]); const drafts = p.drafts.length;
          p = s.keepLine(p, { ...all[0], text: 'They want the salt.', by: 'ai' }); const left = p.drafts.length;
          p = s.skipGap(p, all[1].id); const open = s.openGaps(p).map((g) => g.kind);
          p = s.dropLine(p, all[0].id); return { kinds, drafts, left, open, again: s.openGaps(p).map((g) => g.kind), offer: s.offerFor(all[0], { level: 3 }) };""")
        self.assertEqual(got["kinds"], ["way-out", "lost"])
        self.assertEqual((got["drafts"], got["left"], got["open"], got["again"]), (1, 0, [], ["way-out"]))
        self.assertNotRegex(got["offer"], r"[{}]")

    def test_what_a_model_answers(self):
        got = self.js("""const p = pages.find((x) => x.id === 'cellar'); const ask = s.draftAsk(p, s.openGaps(p), { level: 3, about: 'The Salt Bell' });
          return { ask, a: s.readDraft('Sure!\\n1. They are **cold** and\\nwant fire.\\n2) The tide takes them out.\\n2. twice\\n9. nothing\\nOPENS: combat\\nBye', ask.gaps), b: s.readDraft('', ask.gaps) };""")
        self.assertEqual([d["text"] for d in got["a"]["drafts"]], ["They are cold and want fire.", "The tide takes them out."])
        self.assertEqual((got["a"]["opens"], got["b"]["drafts"]), ("combat", []))
        self.assertNotIn("](", got["ask"]["prompt"])

    def test_the_odds_and_the_fight(self):
        got = self.js("""const h = (n, mod) => ({ name: n, skills: { stealth: { mod } }, saves: { dex: { mod } }, attacks: [{ name: 'Axe', attackBonus: 5, damage: '1d8', damageBonus: 3, perAction: 1 }], level: 1 });
          const ask = { skill: 'stealth', tool: null, ability: '', save: null }; const two = [h('A', 5), h('B', 0)];
          const foe = { name: 'Rat', ac: 12, hp: 10, actions: [{ name: 'Bite', text: 'Melee Weapon Attack: +4 to hit, reach 5 ft. Hit: 5 (1d6 + 2) Piercing damage.' }] };
          const us = two.map((d) => ({ d, hp: 12, max: 12, ac: 14 })); const f = s.forecast(us, [{ stat: foe, hp: 10, max: 10, ac: 12 }], 2);
          return { odds: s.oddsOf(two, ask, 15), f, words: s.forecastWords(f), lost: s.forecastWords(s.forecast(us, Array(20).fill({ stat: foe, hp: 90, max: 90, ac: 18 }))), none: s.oddsOf([], ask, 15) };""")
        odds = got["odds"]
        self.assertAlmostEqual(odds["any"], 1 - .45 * .7)
        self.assertAlmostEqual(odds["all"], .55 * .3)
        self.assertAlmostEqual(odds["group"], odds["any"])
        self.assertEqual(odds["best"]["name"], "A")
        self.assertTrue(got["f"]["won"])
        self.assertEqual((got["f"]["points"][0]["round"], got["f"]["points"][0]["us"]), (2, 1))
        self.assertIn("The party falls", got["lost"])
        self.assertEqual(got["none"]["any"], 0)

    def test_attacks_in_the_words_of_older_books(self):
        got = self.js("""const f = await import(%s);
          const hit = (t) => `Melee Weapon Attack: +4 to hit, reach 5 ft., one target. Hit: 5 (1d6 + 2) ${t} damage.`;
          const bear = (text) => ({ actions: [{ name: 'Multiattack', text }, { name: 'Bite', text: hit('piercing') }, { name: 'Claws', text: hit('slashing') }] });
          const [, bite] = f.readActions(bear('x'));
          const [breath] = f.readActions({ actions: [{ name: 'Fire Breath (Recharge 5-6)', text: 'Each creature must make a DC 13 Dexterity saving throw, taking 10 (3d6) fire damage on a failed save, or half as much on a successful one.' }] });
          const foes = f && s.sceneOf(pages.find((p) => p.id === 'cellar')).foes;
          return { bite, breath, two: f.multiattack(bear('It makes three attacks: one with its bite and two with its claws.')), claws: f.multiattack(bear('It makes two claw attacks.')), foes };""" % json.dumps((APP / "core/fight.js").as_uri()))
        self.assertEqual((got["bite"]["kind"], got["bite"]["bonus"], got["bite"]["parts"]), ("attack", 4, [{"dice": "1d6+2", "type": "piercing"}]))
        self.assertEqual([got["breath"][k] for k in ("kind", "ability", "dc", "half")], ["save", "dex", 13, True])
        self.assertEqual(got["two"], [[{"name": "Bite", "n": 1}, {"name": "Claws", "n": 2}]])
        self.assertEqual(got["claws"], [[{"name": "Claws", "n": 2}]])
        self.assertEqual({x["id"]: (x["count"], bool(x.get("named"))) for x in got["foes"]}["bandit-captain"][1], True)

    def test_a_list_of_rooms_is_a_map(self):
        got = self.js("""const t = await import(%s); const r = t.roomsIn('1. Gate | mud | 2, 9\\n2) Well | rope |\\n2. Again | x | 1\\nwords\\n3. Alone | |');
          const m = t.layOut(r), big = t.layOut(t.roomsIn(Array.from({ length: 30 }, (_, i) => `${i + 1}. R | | ${i ? 1 : 2}`).join('\\n')));
          return { r, m, spots: new Set(big.cells.map((c) => `${c.x},${c.y}`)).size, none: t.layOut([]), bad: t.readThing('NAME: X\\nLIKE: No Such\\nTEXT: y', 'foe', [{ id: 'a', name: 'Ape' }]),
            seen: ['map', 'foe'].map((kind) => t.pictureWords({ kind, name: 'Out of the book', text: kind === 'map' ? '1. Book hall | x | 2\\n2. Book well | |' : 'Book words', read: true }, 'Ape')),
            stays: t.ideasOf(t.putIdea({}, { id: 'a', kind: 'foe', name: 'x', read: true }))[0].read,
            odd: t.thingsOf({ run: { things: [null, 1, { id: 'a', kind: 'constructor', name: 'x' }] } }) };""" % json.dumps((APP / "core/scene-things.js").as_uri()))
        self.assertEqual([(r["n"], r["name"], r["to"]) for r in got["r"]], [(1, "Gate", [2]), (2, "Well", [1]), (3, "Alone", [])])
        self.assertEqual(got["m"]["ways"], [[1, 2]])
        self.assertNotIn("ook", " ".join(got["seen"]), "what a model wrote with the page before it goes to nobody")
        self.assertIn("Ape", got["seen"][1])
        self.assertTrue(got["stays"])
        self.assertEqual((got["spots"], got["none"]["cells"], got["bad"], got["odd"]), (30, [], None, []))

    def test_the_road(self):
        got = self.js("""const c = { screen: { road: { to: 'the light', miles: 60, done: 0, pace: 'normal', water: 5, food: 40 } } }; const r = s.roadOf(c);
          const a = s.dayOnRoad(r, 4), b = s.dayOnRoad(a.road, 4), d = s.dayOnRoad(b.road, 4); return { a, b, d, bad: s.roadOf({ screen: { road: { pace: 'constructor', miles: 'x' } } }), none: s.roadOf({}) };""")
        self.assertEqual((got["a"]["road"]["done"], got["a"]["short"], got["b"]["short"], got["d"]["there"], got["d"]["road"]["done"]), (24, [], ["water"], True, 60))
        self.assertEqual((got["bad"]["pace"], got["bad"]["miles"], got["none"]), ("normal", 0, None))


class Bell(Screens):
    def setUp(self):
        super().setUp()
        for p in BELL:
            self.keep("pages", p)
        self.keep("npcs", ORLA)

    def desk(self):
        return self.open("dm-screen", role="dm")

    def tab(self, page, name):
        page.locator("#modes [data-place]").filter(has_text=name if name != "Combat" else re.compile("^Combat")).first.click()

    def words(self, page):
        return page.inner_text("main")


class OneScreen(Bell):
    def at(self, scene, tab, run=False, answer=None):
        page = self.desk()
        if answer is not None:
            self.model(page, answer)
        page.select_option("[data-keep='scr:scene']", scene)
        self.until(page, "(s) => document.querySelector(\"[data-keep='scr:scene']\").value === s", scene)
        if run:
            page.click("[data-keep='scr:run']")
        self.tab(page, tab)
        return page

    def test_what_is_read_stays_at_its_line_when_the_screen_is_drawn_again(self):
        page = self.at("ch1", "Out of combat")
        page.set_viewport_size({"width": 1400, "height": 800})
        page.add_style_tag(content=".scr-text { max-height: 40px !important; } .beside { max-height: 90px !important; }")
        page.evaluate("""async () => { const p = document.createElement('p'); p.style.height = '900px'; p.textContent = 'Looked up';
          (await import('/ui/beside.js')).putBeside('A rule', p); }""")
        boxes = [".scr-text", ".beside", ".desk-side"]
        # In one breath with the drawing: nobody has been told of the scroll yet.
        redraw = """([boxes, tops]) => { boxes.forEach((b, i) => { document.querySelector(b).scrollTop = tops[i]; document.querySelector(b).was = true; });
          document.querySelector("[data-keep='scr:run']").click(); }"""
        page.wait_for_selector(".scr-text")
        page.evaluate(redraw, [boxes, [12, 30, 25]])
        self.until(page, "(boxes) => boxes.every((b) => document.querySelector(b) && !document.querySelector(b).was)", boxes)
        self.until(page, "(boxes) => boxes.map((b) => document.querySelector(b).scrollTop).join() === '12,30,25'", boxes, timeout=5)
        # Something else is looked up: that begins at its top.
        page.evaluate("""async () => { const p = document.createElement('p'); p.style.height = '900px'; (await import('/ui/beside.js')).putBeside('Another', p); }""")
        self.assertEqual(page.evaluate("() => document.querySelector('.beside').scrollTop"), 0)
        self.assertEqual(page.crashed, [])

    def model(self, page, answer):
        """A model on this computer that always says this."""
        self.asked = []
        def llm(r):
            self.asked.append(r.request.post_data_json)
            r.fulfill(json={"ok": True, "provider": "ollama", "text": answer(self.asked[-1]["prompt"]) if callable(answer) else answer})
        got = self.get("/api/providers").body
        got["providers"]["ollama"]["configured"] = True
        got["willDo"]["dm_screen_draft"] = got["willDo"]["dm_scene_idea"] = {"service": "ollama", "label": "Ollama", "model": "m", "name": "m", "cents": 0, "paid": False}
        page.route("**/api/llm", llm)
        page.route("**/api/providers*", lambda r: r.fulfill(json=got))
        page.reload()
        page.wait_for_selector("main [data-rendered='dm-screen'] button:visible")

    def test_every_tab_of_every_scene_stands(self):
        page = self.desk()
        for scene in ("ch1", "cellar", "fire", "ch2"):
            page.select_option("[data-keep='scr:scene']", scene)
            for run in ("scr:setup", "scr:run"):
                page.click(f"[data-keep='{run}']")
                self.assertEqual(page.locator("#modes [data-place]").count(), 6)
                for name in ("Main", "Combat", "Out", "Talk", "Campaign"):
                    self.tab(page, name)
                    self.assertGreater(len(self.words(page)), 150)
        for width in (1280, 390):
            page.set_viewport_size({"width": width, "height": 850})
            for name in ("Main", "Combat", "Out", "Talk", "Campaign"):
                self.tab(page, name)
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 0, f"{name} at {width}")
        self.assertEqual(page.crashed, [])

    def test_a_gap_is_kept_and_run_shows_only_that(self):
        page = self.at("ch1", "Out")
        gap = page.locator(".scr-gap").first
        gap.get_by_role("button", name="Keep").first.click()
        self.came(lambda: len(self.disk("pages", "ch1").get("run", {}).get("lines", [])), 1)
        line = self.disk("pages", "ch1")["run"]["lines"][0]
        self.assertEqual(line["by"], "app")
        self.assertGreater(page.locator(".scr-gap").count(), 0)
        page.click("[data-keep='scr:run']")
        self.assertEqual(page.locator(".scr-gap").count(), 0)
        self.assertIn(line["text"][:40], self.words(page))
        self.assertEqual(page.crashed, [])

    def test_the_conditions_are_looked_up_when_the_fold_is_opened(self):
        page = self.at("ch1", "Main")
        page.click("[data-keep='scr:fold:numbers'] > summary")          # under the board, while it is got ready
        book = page.locator("details", has=page.locator("> summary", has_text=re.compile("^Conditions$")))
        book.locator("> summary").click()
        self.until(page, "() => [...document.querySelectorAll('.scr-body details details > summary')].some((s) => s.textContent === 'Grappled')")
        self.assertEqual(page.crashed, [])

    def test_a_scene_opens_on_its_tab_while_it_runs(self):
        page = self.at("ch1", "Main", run=True)
        page.select_option("[data-keep='scr:scene']", "cellar")
        self.until(page, "() => document.querySelector('.scr-body').getAttribute('aria-label') === 'Combat'")
        page.select_option("[data-keep='scr:scene']", "ch2")
        self.until(page, "() => document.querySelector('.scr-body').getAttribute('aria-label') === 'Out of combat'")

    def test_the_road_day_is_one_save(self):
        page = self.at("ch2", "Out")
        page.click("[data-keep='scr:road:new']")
        self.assertEqual(page.input_value("[data-keep='scr:road:miles']"), "60")
        page.fill("[data-keep='scr:road:water']", "1")
        page.click("[data-keep='scr:road:go']")
        page.wait_for_selector("[data-keep='scr:road:day']")
        saves = []
        page.on("request", lambda q: saves.append(q.url) if q.method != "GET" and "/campaigns/" in q.url else None)
        page.click("[data-keep='scr:road:day']")
        self.came(lambda: (self.disk("campaigns", "c")["day"], self.disk("campaigns", "c")["screen"]["road"]["done"]), (13, 24))
        self.assertEqual(len(saves), 1)
        self.assertEqual(self.disk("campaigns", "c")["screen"]["road"]["water"], 0)

    def test_drafts_wait_and_nothing_leaves_a_run(self):
        page = self.at("ch1", "Campaign", answer="1: The rope snaps.\n2: A gull screams.")
        page.click("[data-keep='scr:draft:scene']")
        self.came(lambda: bool(self.disk("pages", "ch1").get("drafts")), True)
        self.assertEqual({a["capability"] for a in self.asked}, {"dm_screen_draft"})
        self.tab(page, "Out")
        self.assertIn("The rope snaps", self.words(page))
        page.click("[data-keep='scr:run']")
        self.assertNotIn("The rope snaps", self.words(page))

    def test_a_monster_out_of_a_model_has_the_books_numbers(self):
        like = []
        def answer(prompt):
            like.append(prompt.split("THE LIST\n")[1].split("\n")[0])
            return f"**NAME:** Brine Widow\nLIKE: {like[0]}.\nTEXT: Salt hangs from its legs. It wants the bell to stay quiet."
        page = self.at("ch1", "Combat", answer=answer)
        page.click("[data-keep='scr:invent:foe']")
        page.get_by_role("button", name="Keep Brine Widow").click()
        body = lambda: self.disk("pages", "ch1")
        self.came(lambda: len((body().get("run") or {}).get("things", [])), 1)
        self.assertEqual(body()["ideas"], [])
        thing = body()["run"]["things"][0]
        rec = self.disk("custom-monsters", thing["record"])
        base = next(m for m in json.loads((APP / "data/compendium/monsters.json").read_text(encoding="utf-8")) if m["name"] == like[0])
        self.assertEqual((rec["basedOn"], rec["dmOnly"], rec["name"], rec["hp"], rec["ac"], thing["by"]), (base["id"], True, "Brine Widow", base["hp"], base["ac"], "ai"))
        self.assertEqual(rec["traits"][0]["name"], "What it is")
        self.assertIn("Salt hangs", self.words(page))

    def test_an_answer_nobody_can_use_is_told(self):
        page = self.at("ch1", "Combat", answer="I would love to help!")
        page.click("[data-keep='scr:invent:foe']")
        self.tab(page, "Campaign")
        self.until(page, "() => document.querySelector('main .is-trouble')?.textContent.includes('could not be used')")
        self.assertFalse(self.disk("pages", "ch1").get("ideas"))

    def test_an_item_by_hand(self):
        page = self.at("ch1", "Out")
        page.click("[data-keep='scr:make:item']")
        box = page.locator("[aria-label='Treasure here']")
        box.locator("input").first.fill("The Tidewatch Lamp")
        value = box.locator("select option").nth(1).get_attribute("value")
        box.locator("select").select_option(value)
        box.locator("textarea").fill("It burns green when a ship is near.")
        box.get_by_role("button", name="Keep it").click()
        self.came(lambda: [t["name"] for t in (self.disk("pages", "ch1").get("run") or {}).get("things", [])], ["The Tidewatch Lamp"])
        rec = self.disk("custom-items", self.disk("pages", "ch1")["run"]["things"][0]["record"])
        self.assertEqual((rec["basedOn"], rec["dmOnly"]), (value, True))
        self.assertTrue(rec["text"].startswith("It burns green"))
        page.click("[data-keep='scr:run']")
        self.assertIn("The Tidewatch Lamp", self.words(page))
        self.assertEqual(page.crashed, [])

    def test_a_map_is_drawn_and_goes_among_the_maps_hidden(self):
        page = self.at("cellar", "Out")
        page.click("[data-keep='scr:make:map']")
        box = page.locator("[aria-label='The map']")
        box.locator("input").first.fill("The Salt Cellar")
        box.locator("textarea").fill("1. Stair | wet steps | 2\n2. Vault | salt sacks | 3, 4\n3. Drain | a grate |\n4. Bell pit | the bell |")
        box.get_by_role("button", name="Keep it").click()
        page.wait_for_selector(".scr-map")
        self.assertEqual(page.locator(".scr-map rect").count(), 4)
        page.get_by_role("button", name="Put it among the maps").click()
        maps = lambda: [json.loads(f.read_text(encoding="utf-8")) for f in (self.sandbox.data / "maps").glob("*.json")]
        self.came(lambda: [(m["name"], m["shown"]) for m in maps()], [("The Salt Cellar", False)])
        self.assertTrue(maps()[0]["image"])
        self.assertEqual(page.crashed, [])

    def test_what_is_made_belongs_to_the_scene_that_was_picked(self):
        """The pick is still being saved, and then it is not saved at all."""
        page = self.desk()
        page.evaluate("""() => { const real = window.fetch; window.saves = [];
          window.fetch = async (...a) => { if ((a[1]?.method || 'GET') !== 'GET' && String(a[0]?.url || a[0]).includes('/api/campaigns')) {
            if (!await new Promise((done) => window.saves.push(done))) throw new TypeError('no way through'); } return real(...a); }; }""")
        page.select_option("[data-keep='scr:scene']", "cellar")
        self.until(page, "() => window.saves.length === 1")
        self.tab(page, "Out")
        page.click("[data-keep='scr:make:map']")
        box = page.locator("[aria-label='The map']")
        box.locator("input").first.fill("The Salt Cellar")
        box.locator("textarea").fill("1. Stair | wet steps |")
        box.get_by_role("button", name="Keep it").click()
        page.wait_for_selector(".scr-map")
        made = lambda p: [t["name"] for t in (self.disk("pages", p).get("run") or {}).get("things", [])]
        self.came(lambda: made("cellar"), ["The Salt Cellar"])
        self.assertEqual(made("ch1"), [])
        page.evaluate("() => window.saves[0](true)")
        self.came(lambda: self.disk("campaigns", "c")["screen"]["scene"], "cellar")
        page.select_option("[data-keep='scr:scene']", "ch1")
        self.until(page, "() => window.saves.length === 2 && !document.querySelector('.scr-map')")
        page.evaluate("() => { const real = window.saves.push; window.saves.push = (f) => { f(false); return real.call(window.saves, f); }; window.saves[1](false); }")
        page.wait_for_selector(".scr-map")
        self.assertEqual(page.input_value("[data-keep='scr:scene']"), "cellar")
        self.assertEqual(self.disk("campaigns", "c")["screen"]["scene"], "cellar")

    def test_a_player_gets_none_of_it(self):
        self.keep("campaigns", {**CAMPAIGN, "screen": {"root": "root", "road": {"to": "SECRET"}}})
        self.keep("pages", {**BELL[1], "shown": True, "run": {"lines": [{"id": "x", "tab": "out", "kind": "if", "when": "a", "text": "SECRET", "by": "dm"}], "things": [{"id": "t", "kind": "foe", "name": "SECRET"}]},
                            "drafts": [{"id": "x", "text": "SECRET"}], "ideas": [{"id": "y", "kind": "map", "name": "SECRET"}]})
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        for path in ("/api/campaigns", "/api/campaigns/c", "/api/pages", "/api/pages/ch1", "/api/custom-monsters"):
            self.assertNotIn(b"SECRET", self.get(path, token=kim["token"]).raw, path)


class Paid(keys.Kept, Bell):
    """With a key: only the DM's few words go, and only after a yes."""

    def asking(self, yes):
        page = self.desk()
        page.evaluate("(y) => { window.yes = y; window.asks = []; window.confirm = (t) => { window.asks.push(t); return window.yes; }; }", yes)
        return page

    def asked(self, page):
        return page.evaluate("() => window.asks")

    def test_words_go_and_the_scene_does_not(self):
        self.give("openrouter")
        self.choose("dm_scene_idea", "openrouter", "ink/quill-1")
        self.box.text = "NAME: The Low Vault\n1. Gate | mud | 2\n2. Well | rope |"
        page = self.asking(True)
        self.tab(page, "Out")
        page.wait_for_selector("[data-keep='scr:invent:map']")
        page.click("[data-keep='scr:invent:map']")
        self.told(page, "Say in a few words")
        self.assertEqual([p for _w, p, *_ in self.box.asked if p == "chat/completions"], [])
        page.fill("[data-keep='scr:thing:wish:map']", "a flooded vault")
        page.click("[data-keep='scr:invent:map']")
        page.wait_for_selector("[data-idea='map']")
        self.assertIn("a flooded vault", self.asked(page)[0])
        self.assertIn("OpenRouter", self.asked(page)[0])
        sent = json.dumps([b for _w, p, _k, b in self.box.asked if p == "chat/completions"])
        self.assertIn("a flooded vault", sent)
        for word in ("Salt Bell", "Bell Tower", "cracked bell", "Orla", "rope hangs"):
            self.assertNotIn(word, sent)

    def test_no_is_no(self):
        self.give("retrodiffusion")
        self.choose("dm_scene_picture", "retrodiffusion", "rd_lite__default")
        self.keep("pages", {**BELL[1], "run": {"things": [{"id": "t", "kind": "item", "name": "Lamp", "text": "It is green.", "by": "dm"}]}})
        page = self.asking(False)
        self.tab(page, "Out")
        page.click("[data-keep='scr:draw:t']")
        self.told(page, "Nothing was sent")
        self.assertEqual([p for _w, p, *_ in self.box.asked if p == "inferences"], [])
        page.evaluate("() => { window.yes = true; }")
        page.click("[data-keep='scr:draw:t']")
        page.wait_for_selector(".scr-picture")
        self.came(lambda: self.disk("pages", "ch1")["run"]["things"][0]["picture"][:14], "data:image/png")
        order, = [b for _w, p, _k, b in self.box.asked if p == "inferences"]
        self.assertIn("Lamp. It is green.", order["prompt"])


if __name__ == "__main__":
    unittest.main()
