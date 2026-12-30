"""What a person makes reaches the screens that need it, and the way out takes
all of it along: custom spells on the sheet, the lists in Homebrew, a sandbox
with its Story, and closing the table from Setup."""
from __future__ import annotations

import json
from pathlib import Path

import tests.test_words as words
from tests._harness import ROOT
from tests.doors import cast, hero_page, spell_card
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

# As parse-content.js reads one out of a book: no class says it may have it.
ZAP = {"id": "zap-bolt", "name": "Zap Bolt", "level": 1, "school": None, "castingTime": "1 action", "range": "60 feet",
       "components": "V", "duration": "Concentration, up to 1 minute", "concentration": True, "ritual": False,
       "text": "A bolt that zaps.", "source": None, "custom": True}
FIZZ = {**ZAP, "id": "zap-cantrip", "name": "Zap Cantrip", "level": 0, "concentration": False}


class Caster(Screens):
    def setUp(self):
        super().setUp()
        for s in (ZAP, FIZZ):
            self.keep("custom-spells", s)

    def wizard(self, known, prepared):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "classes": [{"class": "wizard", "subclass": None, "level": 3}],
                                 "spells": {"known": known, "prepared": prepared}})


class OwnSpells(Caster):
    def test_one_is_picked_in_build_and_cast_on_the_sheet(self):
        self.wizard(["fire-bolt"], ["magic-missile"])
        page = self.open("build")
        page.fill("[aria-label='Search spells']", "zap")
        page.locator(".pick-row", has_text="Zap Bolt").locator("button:text-is('Prepare')").click()
        self.shows(page, "Prepared 2 of")
        self.assertEqual(page.locator("text=off-list").count(), 0)
        page.evaluate("() => { location.hash = 'sheet'; }")
        page.wait_for_selector(".hero-vitals")
        hero_page(page, "spells")
        spell_card(page, "Zap Bolt")
        page.click(".action-sheet summary:text-is('The whole text')")
        self.shows(page, "A bolt that zaps.", ".action-sheet")
        page.click(".action-sheet .f-main")
        self.until(page, "() => window.said.some((t) => t.includes('Zap Bolt cast at level 1'))")
        kim = self.disk("characters", "kim")
        self.assertEqual((kim["slotState"]["1"], kim["concentration"]), (1, "Zap Bolt"))
        self.assertEqual([e["payload"]["spell"] for e in self.story("spell_cast")], ["Zap Bolt"])
        self.assertEqual(page.crashed, [])

    def test_cantrips_too_and_one_that_was_removed_is_named(self):
        self.wizard(["fire-bolt", "zap-cantrip"], ["magic-missile", "gone-spell"])
        page = self.open("sheet")
        hero_page(page, "spells")
        for name in ("Zap Cantrip", "Fire Bolt", "Magic Missile"):
            self.assertEqual(page.locator("main .spell strong", has_text=name).count(), 1, name)
        self.shows(page, "Chosen, but not found here: gone-spell.")
        cast(page, "Zap Cantrip")
        self.until(page, "() => window.said.some((t) => t.includes('Zap Cantrip cast'))")
        self.assertEqual(page.crashed, [])

    def test_a_book_that_could_not_be_read_is_not_a_spell_that_was_removed(self):
        self.wizard(["fire-bolt"], ["zap-bolt"])
        page = self.open("build")
        lose = [1]                                          # one lost request is asked for again

        def drop(route):
            if lose[0]:
                lose[0] -= 1
                return route.abort()
            return route.continue_()
        page.route("**/api/custom-spells*", drop)
        go = lambda where, wait: (page.evaluate("(h) => { location.hash = h; }", where), page.wait_for_selector(wait))  # noqa: E731
        go("sheet", ".hero-vitals")
        hero_page(page, "spells")
        page.wait_for_selector(".spell:has-text('Zap Bolt')")
        lose[0] = 99                                        # and here it stays lost
        go("build", "main [data-rendered='build'] button:visible")
        go("sheet", ".hero-vitals")
        hero_page(page, "spells")
        self.shows(page, "could not be read just now", "main")
        self.assertNotIn("Take it out in Build", page.inner_text("main"))
        lose[0] = 0
        page.click("button:text-is('Look again')")
        page.wait_for_selector(".spell:has-text('Zap Bolt')")
        self.assertEqual(page.crashed, [])


OGRE = {"id": "bog-ogre", "name": "Bog Ogre", "cr": 3, "ac": 11, "hp": 60, "abilities": {}, "custom": True}


class OwnLists(Caster):
    def test_they_are_listed_and_removed_after_a_question(self):
        self.wizard([], ["zap-bolt"])
        # A name the rules have too: it is shown under an id of its own, and removed all the same.
        self.keep("custom-spells", {**ZAP, "id": "fire-bolt", "name": "Fire Bolt"})
        self.keep("custom-monsters", OGRE)
        self.keep("encounters", {"id": "fight", "name": "At the ford", "combatants": [{"monsterId": "bog-ogre"}]})
        page = self.open("dm-setup", role="dm")
        asked = []
        page.evaluate("() => { window.asked = []; window.confirm = (t) => { window.asked.push(t); return window.yes; }; }")

        def remove(kind, name, yes):
            page.evaluate("(y) => { window.yes = y; }", yes)
            fold = page.locator("details", has=page.locator(f"summary:text-is('{kind}')"))
            if fold.get_attribute("open") is None:
                fold.locator("summary").click()
            page.click(f"[aria-label='Remove {name}']")
            n = len(asked) + 1
            self.until(page, "(n) => window.asked.length === n", n)
            asked[:] = page.evaluate("() => window.asked")
            return asked[-1]
        self.assertIn("Kim Ironhand (hero)", remove("3 custom spells", "Zap Bolt", False))
        self.assertNotIn("they can read it there", asked[-1])
        self.assertTrue(self.disk("custom-spells", "zap-bolt"))
        # One that is kept from the players is a secret only as long as it is here.
        self.keep("custom-spells", {**self.disk("custom-spells", "zap-bolt"), "dmOnly": True})
        self.shows(page, "3 custom spells")
        page.reload()
        page.evaluate("() => { window.asked = []; window.confirm = (t) => { window.asked.push(t); return window.yes; }; }")
        asked.clear()
        self.assertIn("they can read it there", remove("3 custom spells", "Zap Bolt", False))
        remove("3 custom spells", "Zap Bolt", True)
        self.shows(page, "2 custom spells")
        self.assertNotIn("Still in use", remove("2 custom spells", "Zap Cantrip", True))
        self.shows(page, "1 custom spell")
        remove("1 custom spell", "Fire Bolt", True)
        self.assertIn("At the ford (fight)", remove("1 custom monster", "Bog Ogre", True))
        self.until(page, "() => !document.body.innerText.includes('Your monsters, items and spells')")
        left = [p.name for k in ("custom-spells", "custom-monsters") for p in (self.sandbox.data / k).glob("*.json")]
        self.assertEqual(left, [])
        self.assertEqual(page.crashed, [])


class FromTheFolder(Screens):
    PAGE = "<h1>Path of the Wire</h1><h2>3rd-level: Spark</h2><p>You gain a +1 bonus to AC.</p>"

    def test_the_folder_is_read_from_the_server_in_use(self):
        """The list and the files come from serverBase(), and one that is gone does not stop the rest."""
        page = self.page(role="dm", last="kim")
        page.route("**/api/**", lambda r: r.abort())
        page.route("**/samples/**", lambda r: r.abort())
        page.route("**/elsewhere/**", lambda r: r.continue_(url=r.request.url.replace("/elsewhere", "")))
        page.route("**/elsewhere/api/samples", lambda r: r.fulfill(json={"dir": "/brews", "files": [
            {"name": "wire.html", "url": "/samples/wire.html"}, {"name": "gone.html", "url": "/samples/gone.html"}]}))
        page.route("**/elsewhere/samples/wire.html", lambda r: r.fulfill(body=self.PAGE, content_type="text/html"))
        page.route("**/elsewhere/samples/gone.html", lambda r: r.fulfill(status=404, json={"error": "not found"}))
        source = (ROOT / "app/core/db.js").read_text(encoding="utf-8")
        moved = source.replace("return location.origin;", "return `${location.origin}/elsewhere`;")
        self.assertNotEqual(source, moved)
        page.route("**/core/db.js", lambda r: r.fulfill(body=moved, content_type="text/javascript"))
        page.goto(f"{self.base}/#dm-setup")
        page.click("button:text-is('Import from /brews')")
        page.wait_for_selector("button:text-is('Save to library')")
        self.assertNotIn("by hand below", page.inner_text("body"))



class Lich(Screens):
    def test_its_card_says_how_many_legendary_actions(self):
        page = self.open("dm-world", role="dm")
        page.locator("main input[type=text]:visible").first.fill("Lich")
        page.locator("main :text-is('Lich')").first.click()
        self.shows(page, "Legendary Action Uses: 3 (4 in Lair).")


class OutOfASandbox(Screens):
    MADE = """async () => {
      const { db } = await import('/core/db.js');
      const { log } = await import('/core/events.js');
      const put = (kind, r) => db.put(kind, r);
      await put('maps', { id: 'm1', name: 'My map', pins: [] });
      await put('campaigns', { id: 'c', name: 'Sandland', active: true, mapId: 'm1', timbres: { 'npc:npc-vex': { pitch: 2 } },
        factions: [], clocks: [], lore: [], regions: [] });
      await put('npcs', { id: 'npc-vex', name: 'Vex', campaignId: 'c', where: 'With [Kim](heroes/kim) on [it](maps/m1)',
        ties: [{ id: 'tie-1', to: { kind: 'heroes', id: 'kim' }, words: 'owes' }] });
      await put('characters', { ...HERO, name: 'Sand Kim', campaignId: 'c' });
      await put('npcs', { id: 'npc-lone', name: 'Lone', campaignId: null });
      await log('promise_made', { to: 'Vex', what: 'kim' }, { characterId: 'kim', campaignId: 'c' });
      await log('journal', { text: 'Only mine' }, { characterId: 'kim', campaignId: 'c', for: 'me' });
    }"""

    def setUp(self):
        super().setUp()
        for kind, name in (("npcs", "npc-vex"), ("maps", "m1")):
            self.keep(kind, {"id": name, "name": "Mine already", "campaignId": "c"})

    def sandbox_page(self):
        page = self.page(role="dm")
        page.goto(f"{self.base}/?storage=memory#dm-setup")
        page.wait_for_selector("#sandbox-bar .keep")
        return page

    def make(self, page):
        page.evaluate(self.MADE.replace("HERO", json.dumps(hero("kim", "Sand Kim"))))

    def all(self, kind):
        return {r["id"]: r for r in (json.loads(p.read_text(encoding="utf-8")) for p in (self.sandbox.data / kind).glob("*.json"))}

    def save(self, page, says):
        page.click("#sandbox-bar .keep")
        self.until(page, "(t) => (document.querySelector('#toast').innerText || '').includes(t)", says)

    def story_all(self):
        lines = [json.loads(line) for p in sorted(self.sandbox.data.glob("events*.jsonl"))
                 for line in p.read_text(encoding="utf-8").splitlines()]
        return [e for e in lines if e["type"] in ("promise_made", "journal")]

    def test_the_bar_counts_the_story(self):
        page = self.sandbox_page()
        self.assertEqual(page.get_attribute("#sandbox-bar", "data-count"), "0")
        page.evaluate("async () => { await (await import('/core/events.js')).log('journal', { text: 'One line' }); }")
        self.shows(page, "1 item made here", "#sandbox-bar")
        self.assertTrue(page.evaluate("() => { const e = new Event('beforeunload', { cancelable: true });"
                                      " window.dispatchEvent(e); return e.defaultPrevented; }"), "the tab closes without asking")

    def test_saved_beside_what_is_there_with_every_pointer(self):
        page = self.sandbox_page()
        self.make(page)
        self.save(page, "Saved 7 item(s)")
        # What was there is as it was.
        self.assertEqual(self.disk("characters", "kim")["name"], "Kim Ironhand")
        self.assertEqual(self.disk("campaigns", "c")["name"], "The Drowned Bell")
        kim, = [r for r in self.all("characters").values() if r["name"] == "Sand Kim (copy)"]
        camp, = [r for r in self.all("campaigns").values() if r["name"] == "Sandland (copy)"]
        vex, = [r for r in self.all("npcs").values() if r["name"] == "Vex (copy)"]
        chart, = [r for r in self.all("maps").values() if r["name"] == "My map (copy)"]
        self.assertEqual(self.all("npcs")["npc-lone"]["name"], "Lone")
        self.assertEqual((camp["mapId"], camp["active"], list(camp["timbres"])), (chart["id"], False, [f"npc:{vex['id']}"]))
        self.assertEqual((kim["campaignId"], vex["campaignId"], vex["ties"][0]["to"]["id"]), (camp["id"], camp["id"], kim["id"]))
        self.assertEqual(vex["where"], f"With [Kim](heroes/{kim['id']}) on [it](maps/{chart['id']})")
        lines = self.story_all()
        self.assertEqual([(e["characterId"], e["campaignId"]) for e in lines], [(kim["id"], camp["id"])] * 2)
        self.assertEqual(lines[1]["for"], "me")

    def test_saving_again_adds_only_what_is_new(self):
        page = self.sandbox_page()
        self.make(page)
        self.save(page, "Saved 7 item(s)")
        counts = {k: len(self.all(k)) for k in ("characters", "campaigns", "npcs", "maps")}
        self.save(page, "All of it was in your library already")
        page.evaluate("""async () => { const { db } = await import('/core/db.js');
          await db.put('characters', { ...(await db.get('characters', 'kim')), name: 'Sand Kim II' });
          await (await import('/core/events.js')).log('journal', { text: 'More' }, { characterId: 'kim', campaignId: 'c' }); }""")
        self.save(page, "Saved 2 item(s)")
        self.assertEqual(counts, {k: len(self.all(k)) for k in counts})
        self.assertEqual(len(self.story_all()), 3)
        kim, = [r for r in self.all("characters").values() if r["name"] == "Sand Kim II (copy)"]
        # Played on in the library since: that stays, and the sandbox's is a copy beside it.
        self.keep("characters", {**kim, "name": "Played on"})
        page.evaluate("""async () => { const { db } = await import('/core/db.js');
          await db.put('characters', { ...(await db.get('characters', 'kim')), name: 'Sand Kim III' }); }""")
        self.save(page, "kept as a copy")
        self.assertEqual({r["name"] for r in self.all("characters").values()}, {"Kim Ironhand", "Played on", "Sand Kim III (copy)"})
        self.assertEqual(len(self.story_all()), 3)

    def test_the_file_brings_the_story_back(self):
        page = self.sandbox_page()
        self.make(page)
        with page.expect_download() as got:
            page.click("#sandbox-bar .download")
        file = json.loads(Path(got.value.path()).read_text(encoding="utf-8"))
        self.assertEqual([e["type"] for e in file["events"]], ["promise_made", "journal"])
        out = page.evaluate("""async (text) => { const { MemoryAdapter } = await import('/core/db.js');
          const t = await import('/core/transfer.js'); const db = new MemoryAdapter();
          await t.restore(db, await t.planRestore(db, t.readFile(text)));
          return (await db.queryEvents({ own: '*' })).length; }""", json.dumps(file))
        self.assertEqual(out, 2)


class Measure(Screens):
    """The balance measure in Homebrew: with no network, and each campaign once."""
    BREW = """const { scrape } = await import('/homebrew/scraper.js');
      const { extract } = await import('/homebrew/ingest.js'); const { suggestAll } = await import('/homebrew/mapping.js');
      const { analyse } = await import('/homebrew/homebrew-ui.js');
      const page = await scrape(raw); const brew = suggestAll(extract(page.doc, { filename: 'kindled.html', title: page.title, raw }));"""
    RAW = (ROOT / "examples/kindled-blade-fighter.html").read_text(encoding="utf-8")

    def test_no_campaign_runs_twice_and_the_answer_is_the_same(self):
        page = self.page(role="dm", last="kim")
        source = (ROOT / "app/sim/campaign.js").read_text(encoding="utf-8")
        head = "export function runCampaign(cfg) {"
        self.assertIn(head, source)
        page.route("**/sim/campaign.js", lambda r: r.fulfill(content_type="text/javascript", body=source.replace(
            head, head + " (globalThis.ran ||= []).push(JSON.stringify([cfg.campaign?.id || 1, cfg.subclassId, cfg.seed, cfg.ablate || null, (cfg.sources?.homebrew || []).filter((b) => b.id === cfg.subclassId)]));")))
        page.goto(f"{self.base}/#dm-setup")
        page.wait_for_selector("main button:visible")
        out = page.evaluate("async (raw) => {" + self.BREW + """
          const seeds = 2;
          const a = await analyse(brew, { seeds });
          const ran = [...globalThis.ran];
          // The long way: everything measured anew, as it was done before.
          const { playFitted } = await import('/sim/fitted.js'); const { buildGuide } = await import('/sim/playguide.js');
          const { tune } = await import('/sim/tune.js'); const { loadVectors } = await import('/sim/vectors.js');
          const { compendia, dataFile } = await import('/core/db.js'); const { getState } = await import('/core/store.js');
          const c = await compendia('monsters', 'spells'); const { mechanics } = await dataFile('spell-mechanics.json');
          const sources = { ...getState().compendium, homebrew: [a.brew] };
          const campaign = await dataFile('test-campaign.json');
          const base = { sources, ...c, mechanics, campaign };
          const run = (seed, ablate) => playFitted({ classId: a.brew.class, subclassId: a.brew.id, seed, maxLevel: 20, ...base,
            ...(ablate ? { ablate } : {}) }).metrics.dpr;
          const effects = a.ablations.map((x) => { const on = { brewId: a.brew.id, featureId: x.featureId, effectType: x.effectType };
            return (run(0) - run(0, on) + run(1) - run(1, on)) / 2; });
          // Two of its five features are in a fight: what the bench then says of itself goes into its guide.
          const { thinWords } = await import('/homebrew/balance.js');
          const thin = thinWords({ brew: a.brew, campaign: campaign.id, result: { after: 1, axes: { dDmg: 1 }, idle: [] } });
          const guide = buildGuide({ brew: a.brew, ...base, seeds, ablations: a.ablations, corpus: await loadVectors().catch(() => null), thin });
          delete guide.generated; delete a.guide.generated;
          const sibling = a.analysis.sibling.metrics;
          const small = { brew: a.brew, ...base, seeds: 2, maxRounds: 1 };
          const mine = Object.fromEntries(['stDpr', 'dpr', 'fallRate', 'wipeRate', 'cpa', 'downRate', 'hits', 'hurt', 'helps'].map((k) => [k, a.guide.metrics[k]]));
          const same = Object.fromEntries(Object.keys(mine).map((k) => [k, sibling[k]]));
          return { ran, effects: [a.ablations.map((x) => x.dDpr), effects], guide: [JSON.stringify(a.guide), JSON.stringify(guide)],
            tuned: [JSON.stringify(await tune({ ...small, measured: { mine, sibling: same } })), JSON.stringify(await tune(small))] }; }""", self.RAW)
        self.assertGreater(len(out["effects"][0]), 2)
        self.assertEqual(len(out["ran"]), len(set(out["ran"])), "a campaign ran twice")
        self.assertEqual({json.loads(x)[0] for x in out["ran"]}, {"written-1"}, "the bench measures in the standard campaign, and the guide is of it too")
        # The same sum taken in another order: its last digits are not the answer.
        self.assertEqual(*[[round(x, 9) for x in side] for side in out["effects"]], "effects")
        for what in ("guide", "tuned"):
            self.assertEqual(*out[what], what)
        self.assertIn("Less than half of it was measured", out["guide"][0])

    def test_it_measures_with_no_network(self):
        page = self.page(role="dm", last="kim", workers="allow")
        page.goto(f"{self.base}/#dm-setup")
        page.evaluate("async () => { await navigator.serviceWorker.ready; }")
        self.until(page, "() => Boolean(navigator.serviceWorker.controller)")
        page.context.set_offline(True)
        got = page.evaluate("async (raw) => {" + self.BREW + " return (await analyse(brew, { seeds: 1 })).guide.combat.length; }", self.RAW)
        self.assertGreater(got, 0)


class Setup(Screens):
    def desk(self):
        page = self.open("dm-setup", role="dm", token=self.dm)
        page.wait_for_selector("[aria-label='Party size']")
        self.shows(page, "Ingest a homebrew page")
        return page

    def test_closing_there_ends_the_session_as_the_lobby_does(self):
        self.host()
        self.keep("preps", {"id": "prep-1", "campaignId": "c", "n": 1, "lines": [{"id": "l1", "step": "clues", "text": "Vex paid"}]})
        page = self.desk()
        self.press(page, "Close the table")
        self.shows(page, "1 clue carried over to the next prep sheet", "main")
        self.assertEqual([e["payload"]["via"] for e in self.story("session_end")], ["setup"])
        self.assertTrue(self.disk("preps", "prep-1")["over"])
        self.press(page, "Write the recap")
        page.wait_for_selector(".recap-write")
        self.assertEqual(page.crashed, [])

    def test_what_is_typed_outlives_somebody_joining(self):
        self.host()
        self.keep("custom-monsters", OGRE)
        page = self.desk()
        size = page.locator("[aria-label='Party size']")
        size.fill("6")
        page.wait_for_selector("summary:text-is('1 custom monster')")
        page.click("summary:text-is('1 custom monster')")
        size.focus()
        self.seat("Kim")
        self.shows(page, "1 player: Kim", "main")
        self.assertEqual(size.input_value(), "6")
        self.shows(page, "Forge 6 ready heroes", "main")
        self.assertTrue(size.evaluate("(n) => n === document.activeElement"))
        self.shows(page, "Bog Ogre", "main")
        self.assertEqual(page.crashed, [])

    def test_settings_names_every_dm_screen(self):
        page = self.open("settings", role="dm")
        names = page.evaluate("async () => (await import('/app.js')).MODES.filter((m) => m.shell === 'dm').map((m) => m.label)")
        page.click("#moved > summary")
        said = page.inner_text("#moved")
        self.assertEqual([n for n in names if n not in said], ["Screen"], "the one they stand on now")

    def test_a_fold_stays_open_when_an_answer_comes_late(self):
        """The page draws itself again when the sums arrive, and shut what was just opened."""
        page = self.open("settings", role="dm")
        for fold in ("Where did the old screens go?", "What is deliberately not offered"):
            page.evaluate("""async (fold) => {
              const { render } = await import('/modes/settings/settings.js');
              const root = document.querySelector('main');
              const real = window.fetch;
              let go;
              const held = new Promise((done) => { go = done; });
              window.fetch = async (url, ...rest) => {
                if (String(url).includes('/api/spend')) { window.asked = true; await held; }
                return real(url, ...rest);
              };
              window.asked = false;
              window.letGo = async () => { go(); await window.drawn; window.fetch = real; };
              window.find = () => [...document.querySelectorAll('details')].find((d) => d.querySelector('summary').textContent === fold);
              window.drawn = render(root);
            }""", fold)
            self.until(page, "() => window.asked && Boolean(window.find())")
            page.evaluate("() => { window.was = window.find(); window.was.open = true; }")
            page.evaluate("() => window.letGo()")
            with self.subTest(fold):
                self.assertFalse(page.evaluate("() => window.was.isConnected"), "it was not drawn again")
                self.assertTrue(page.evaluate("() => window.find().open"))
