"""Art, voices and sounds: one press has everything made that a campaign lacks, for no more than the DM said yes to."""
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import tests.test_v36_keys as keys
import tests.test_words as words
from tests._harness import LiveServer
from tests.test_soundpack import HEAR, MP3, OTHER, url
from tests.test_v36_keys import Kept
from tests.test_voicelines import Made
from tests.test_words import Screens
import studio

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
SHOTS = os.environ.get("DM_SHOTS")
LINE, ALOUD, SOUND = "line-abcd1234", "aloud-abcd1234", "sound-abcd1234"


class TheFolder(Kept, Made, LiveServer):
    def do(self, what, token=None, **body):
        return self.post(f"/api/studio/{what}", {"campaign": "c", **body}, token=token)

    def say(self, text="The bell rings twice.", sid=ALOUD, token=None, **more):
        return self.do("say", token, id=sid, row={"text": text, "name": "Tower", "page": "p1", "speaker": "narrator"},
                       **{"model": "eleven_v3", "voice": "voice00001", "credits": len(text), **more})

    def may(self):
        self.give("elevenlabs")
        self.assertEqual(self.keys({"booksAway": True}).status, 200)

    def test_a_text_of_the_book_goes_out_only_with_the_switch(self):
        self.give("elevenlabs")
        res = self.say()
        self.assertEqual(res.status, 502)
        self.assertIn("stay on this computer", res.body["error"])
        self.assertEqual(self.eleven.said, [])
        self.may()
        res = self.say("[low] The bell rings twice.")
        self.assertEqual(res.status, 200, res.raw)
        row = res.body["made"][ALOUD]
        self.assertEqual((row["text"], row["page"], row["kind"], row["voice"]), ("The bell rings twice.", "p1", "aloud", "Voice 1"))
        self.assertEqual(self.get(f"/api/studio/c/{ALOUD}.mp3").raw, MP3)
        self.eleven.answer = OTHER
        self.assertEqual(self.say().status, 200)
        # What it replaced was paid for.
        self.assertEqual([p.read_bytes() for p in (self.sandbox.data / "studio/c/old").glob("*.mp3")], [MP3])

    def test_no_more_credits_than_agreed(self):
        self.may()
        for bad in ({"credits": 3}, {"credits": 0}, {"credits": None}, {"credits": True}, {"voice": "voice99999"}, {"model": None}, {"sid": SOUND}, {"sid": "../x"}, {"text": "[low]"}, {"text": "a" * 2401}):
            self.assertEqual(self.say(**bad).status, 502, bad)
        self.assertEqual(self.eleven.said, [])

    def test_only_the_dm(self):
        self.may()
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")["token"]
        self.assertEqual(self.say(token=dm["token"]).status, 200)
        for token, no in ((kim, 403), (None, 401)):
            for what in ("plan", "say", "keep", "drop"):
                self.assertEqual(self.do(what, token, id=ALOUD, plan={}).status, no, what)
            for path in ("/api/studio/c", f"/api/studio/c/{ALOUD}.mp3"):
                self.assertEqual(self.get(path, token=token).status, no, path)
        self.assertIn(ALOUD, self.get("/api/studio/c", token=dm["token"]).body["made"])

    def test_a_recording_taken_out_while_the_list_is_read_is_left_out_of_it(self):
        """The list was no list then, and the DM got an error for it."""
        import voicelines
        with TemporaryDirectory() as tmp:
            where = Path(tmp)
            (where / "sounds.json").write_text(json.dumps({LINE: {"text": "Hello."}, SOUND: {"text": "a bell"}}), encoding="utf-8")
            (where / f"{SOUND}.mp3").write_bytes(MP3)
            look = studio.find
            with mock.patch.object(studio, "find", lambda w, sid: w / "gone.mp3" if sid == LINE else look(w, sid)):
                self.assertEqual(list(studio.listing(where)), [SOUND])
            with mock.patch.object(voicelines, "find", lambda w, *_: w / "gone.mp3"):
                self.assertEqual(voicelines.listing(where), {})

    def test_sounds_are_kept_and_put_away(self):
        row = {"name": "Bell", "text": "a bell", "page": "p1", "loop": True, "odd": 5}
        self.assertEqual(self.do("keep", id=SOUND, row=row, audio=url()).status, 200)
        got = self.get("/api/studio/c").body["made"][SOUND]
        self.assertEqual((got["name"], got["loop"], "odd" in got), ("Bell", True, False))
        for bad in ({"id": LINE}, {"audio": url(b"<html>")}, {"audio": None}, {"row": None}, {"campaign": "../x"}, {"campaign": ".."}, {"campaign": None}):
            self.assertEqual(self.do("keep", **{"id": SOUND, "row": row, "audio": url(), **bad}).status, 400, bad)
        self.assertEqual(self.do("drop", id=SOUND).body["made"], {})
        for path in (f"/api/studio/c/{SOUND}.mp3", "/api/studio/c/plan.json", "/api/studio/../c", "/api/studio/c/..%2Fx.mp3", "/api/studio/%2e%2e"):
            self.assertEqual(self.get(path).status, 404, path)

    def test_a_plan_from_another_window_is_not_written_over(self):
        one = self.do("plan", plan={"items": {}}).body["plan"]
        two = self.do("plan", plan={"items": {"a": {}}}, was=one["stamp"])
        self.assertEqual(two.status, 200)
        late = self.do("plan", plan={"items": {}}, was=one["stamp"])
        self.assertEqual(late.status, 400)
        self.assertIn("another window", late.body["error"])
        self.assertIn("a", self.get("/api/studio/c").body["plan"]["items"])
        self.assertEqual(self.do("plan", plan=[1]).status, 400)

    def test_a_list_nobody_can_read(self):
        with TemporaryDirectory() as at:
            where = Path(at)
            for text in ("{", "[]", "[" * 99999):
                (where / "plan.json").write_text(text)
                (where / "sounds.json").write_text(text[:9])
                self.assertEqual((studio.plan(where), studio.listing(where)), ({}, {}))
            # It is put away and not written over.
            studio.keep(where, SOUND, {"name": "Bell"}, url())
            studio.keep_plan(where, {"items": {}})
            self.assertEqual(sorted(p.name.split("-")[0] for p in (where / "old").iterdir()), ["plan", "sounds"])


ORLA = {"id": "orla", "name": "Orla Venn", "campaignId": "c", "role": "Harbor master", "notes": ["Wears a grey coat."]}
TOM = {"id": "tom", "name": "Tom Ash", "campaignId": "c", "role": "Smith", "portrait": "data:image/png;base64,AAAA"}
TOWER = {"id": "tower", "campaignId": "c", "kind": "lore", "name": "The Bell Tower", "source": "Book", "order": 1, "within": "root", "adventure": True, "parts": [
    {"id": "a", "text": "A rope hangs down out of the dark, and the stone is wet.", "as": "read"}, {"id": "b", "text": "Orla Venn waits here. She hides the key in her left boot."}]}
ROOT = {"id": "root", "campaignId": "c", "kind": "lore", "name": "The Salt Road", "order": 0, "adventure": True, "parts": [{"id": "r", "text": "An adventure."}]}
ITEMS = json.dumps({"items": [{"id": f"x{n}", "picture": "A tall figure in a long grey coat, lit by a lantern, rain behind.", "speaker": "sailor",
                               "lines": ["[tired] The tide waits for nobody.", "You need 15 gp for that.", "She hides the key in her left boot.", "Mind the rope."],
                               "sounds": [{"name": "Dripping", "words": "slow drips on stone", "seconds": 4, "loop": True}]} for n in range(1, 6)]})


class TheWords(Screens):
    """The pure half, run in a page."""

    def run_js(self, body, arg=None):
        page = self.open("sheet")
        out = page.evaluate("async (a) => { const s = await import('/core/studio.js'); " + body + " }", arg)
        self.assertEqual(page.crashed, [])
        return out

    def test_what_a_model_wrote_is_read_with_care(self):
        got = self.run_js("""const e = s.entriesOf({ people: a.people, pages: a.pages });
          const ask = s.studioAsk(s.batches(e)[0], { speakers: { sailor: 'A sailor' } });
          return { keys: e.map((x) => [x.key, x.has, (x.aloud || []).length]), said: s.studioFrom(a.items, ask.ids, { sailor: 'A sailor' }), prompt: ask.prompt, none: s.studioFrom('no', ask.ids) };""",
                          {"people": [ORLA, TOM], "pages": [ROOT, TOWER], "items": ITEMS})
        self.assertEqual(got["keys"], [["person:orla", False, 0], ["person:tom", True, 0], ["page:tower", False, 1]])
        orla, tower = got["said"]["person:orla"], got["said"]["page:tower"]
        # A price nobody set and a sentence of the book are no lines.
        self.assertEqual((orla["speaker"], orla["lines"]), ("sailor", ["[tired] The tide waits for nobody.", "Mind the rope."]))
        self.assertNotIn("sounds", orla)
        self.assertEqual((tower["sounds"][0]["loop"], "lines" in tower), (True, False))
        self.assertEqual(got["none"], {})
        self.assertIn("Orla Venn waits here", got["prompt"])

    def test_a_long_box_is_cut_between_sentences(self):
        got = self.run_js("return [s.inPieces(a), s.inPieces('x'.repeat(6000)).map((p) => p.length), s.inPieces('')];", "One two three. " * 400)
        self.assertEqual(" ".join(got[0]), ("One two three. " * 400).strip())
        self.assertTrue(all(len(p) <= 2400 and p.endswith(".") for p in got[0]))
        self.assertEqual((sum(got[1]), max(got[1]), got[2]), (6000, 2400, []))


class OnePress(Kept, Made, Screens):
    def setUp(self):
        super().setUp()
        self.patch(mock.patch.object(keys, "wav", lambda *_a: MP3))
        self.box.text = ITEMS
        for p in (ORLA, TOM):
            self.keep("npcs", p)
        for p in (ROOT, TOWER):
            self.keep("pages", p)
        self.host()

    def ready(self, books=True):
        for s in ("anthropic", "elevenlabs", "openai"):
            self.give(s)
        for job in ("npc_portrait", "dm_scene_picture", "dm_scene_map"):
            self.choose(job, "openai", "gpt-image-2.5-flare")
        self.assertEqual(self.keys({"booksAway": books}, token=self.dm).status, 200)

    def give(self, service, key=None):
        res = self.keys({"name": keys.NAMES[service], "value": keys.GOOD[service]}, token=self.dm)
        self.assertEqual(res.status, 200, res.raw)

    def choose(self, job, service, mid=None):
        self.assertEqual(self.keys({"job": job, "service": service, "model": mid}, token=self.dm).status, 200)

    def studio(self, off=("speakers", "app")):
        page = self.open("dm-screen", role="dm", token=self.dm)
        page.set_viewport_size({"width": 1366, "height": 900})
        page.evaluate("() => { window.asked = []; window.confirm = (words) => { window.asked.push(words); return true; }; }")
        page.evaluate(HEAR)
        self.at(page)
        for g in off:
            tick = page.locator(f"[data-group='{g}'] input:not([disabled])")
            if tick.count():
                tick.uncheck()
        return page

    def at(self, page):
        page.evaluate("() => { location.hash = 'dm-screen/campaign/world'; }")
        page.click("[aria-label='More of the world'] button:has-text('Art, voices and sounds')")
        page.wait_for_selector("[data-studio] .studio-groups")

    def made(self):
        return self.get("/api/studio/c", token=self.dm).body

    def shot(self, page, name):
        if SHOTS:
            page.locator("[data-studio]").screenshot(path=str(Path(SHOTS) / f"studio-{name}.png"))

    def test_everything_is_made_and_the_next_press_finds_nothing(self):
        self.ready()
        page = self.studio()
        self.shot(page, "before")
        page.click("[data-keep='studio:all']")
        self.shows(page, "made.", "[data-studio] [role='status']")
        self.shot(page, "after")
        asked = page.evaluate("() => window.asked")
        self.assertEqual(len(asked), 1, "one yes for all of it")
        for what in ("Claude", "ElevenLabs", "credits", "You do not read the words"):
            self.assertIn(what, asked[0])
        self.assertTrue(self.disk("npcs", "orla")["portrait"].startswith("data:image/"))
        self.assertEqual(self.disk("npcs", "tom")["portrait"], TOM["portrait"])
        tower = self.disk("pages", "tower")
        self.assertEqual(tower["pictureWho"], "dm")
        made = self.made()["made"]
        self.assertEqual(sorted(r["kind"] for r in made.values()), ["aloud", "line", "line", "line", "line", "sound"])
        self.assertEqual({r.get("speaker") for r in made.values() if r["kind"] != "sound"}, {"narrator", "sailor"})
        # The words Claude wrote were drawn, and no name went with them.
        drawn = [b["prompt"] for w, p, _k, b in self.box.asked if p == "images/generations"]
        self.assertEqual(len(drawn), 2)
        self.assertTrue(all("grey coat" in d and "Orla" not in d and "boot" not in d for d in drawn))
        self.assertEqual(page.locator("[data-keep='studio:all']").inner_text(), "Nothing to make")
        self.assertEqual(page.crashed, [])

    def test_without_the_switch_no_word_of_the_book_leaves(self):
        self.ready(books=False)
        page = self.studio()
        self.assertTrue(page.locator("[data-group='aloud'] input").is_disabled())
        self.shows(page, "let a service read parts of your books", "[data-group='aloud']")
        page.click("[data-keep='studio:all']")
        self.shows(page, "2 things made.", "[data-studio] [role='status']")
        sent = json.dumps([b for _w, _p, _k, b in self.box.asked])
        self.assertIn("Orla Venn", sent)
        for w in ("boot", "rope", "Harbor", "grey coat"):
            self.assertNotIn(w, sent)
        self.assertEqual((self.eleven.said, [a for a in self.box.asked if a[0] == "anthropic"]), ([], []))

    def test_no_is_no_and_only_the_words(self):
        self.ready()
        page = self.studio()
        page.evaluate("() => { window.confirm = () => { window.no = true; return false; }; }")
        page.click("[data-keep='studio:all']")
        self.until(page, "() => window.no")
        page.wait_for_selector("[data-keep='studio:all']:enabled")
        self.assertEqual([a for a in self.box.asked if a[1] in ("messages", "images/generations", "sound-generation")], [])
        page.evaluate("() => { window.confirm = () => true; }")
        page.click("[data-keep='studio:words']")
        self.shows(page, "1 thing made.", "[data-studio] [role='status']")
        self.assertEqual(self.made()["made"], {})
        # They can be read and changed, and the change is what goes out.
        page.click("[data-studio] summary:text-is('Read or change the words')")
        page.select_option("[data-keep='scr:studio:entry']", "person:orla")
        field = "[data-keep='scr:studio:person:orla:picture']"
        self.shot(page, "words")
        page.fill(field, "A small round woman with a red hat and a pipe.")
        page.press(field, "Tab")
        self.came(lambda: self.made()["plan"]["items"]["person:orla"]["picture"], "A small round woman with a red hat and a pipe.")
        page.click("[data-keep='studio:one:picture:person:orla']")
        self.came(lambda: self.disk("npcs", "orla")["portrait"][:11], "data:image/")
        self.assertIn("red hat", [b["prompt"] for _w, p, _k, b in self.box.asked if p == "images/generations"][-1])
        # One line recorded, and taken out again.
        page.locator("[data-keep^='studio:one:line-']").first.click()
        self.came(lambda: [r["kind"] for r in self.made()["made"].values()], ["line"])
        page.click("[data-keep^='studio:out:line-']")
        self.came(lambda: self.made()["made"], {})
        self.assertEqual(page.crashed, [])

    def test_what_fails_stops_it_and_what_came_stays(self):
        self.ready()
        page = self.studio()
        page.click("[data-keep='studio:words']")
        self.shows(page, "1 thing made.", "[data-studio] [role='status']")
        self.eleven.used = self.eleven.limit
        page.click("[data-keep='studio:all']")
        self.shows(page, "too few for this text", "[data-studio] [role='alert']")
        self.assertTrue(self.disk("npcs", "orla")["portrait"].startswith("data:image/"))
        self.assertEqual(self.eleven.said, [])
        self.assertEqual(page.crashed, [])

    def drawn(self):
        return [b["prompt"] for _w, p, _k, b in self.box.asked if p == "images/generations"]

    def words_first(self):
        page = self.studio()
        page.click("[data-keep='studio:words']")
        self.shows(page, "1 thing made.", "[data-studio] [role='status']")
        return page

    def ended(self, page):
        self.until(page, "() => !document.querySelector(\"[data-keep='studio:stop']\") && /made\\./.test(document.querySelector('[data-studio]').innerText)")

    def test_the_switch_turned_off_meanwhile_holds(self):
        self.ready()
        page = self.words_first()
        self.assertEqual(self.keys({"booksAway": False}, token=self.dm).status, 200)
        page.click("[data-keep='studio:all']")
        self.ended(page)
        self.assertTrue(self.drawn())
        for d in self.drawn():
            self.assertNotIn("grey coat", d)
        self.assertEqual([a for a in self.box.asked if a[1] == "sound-generation"], [])
        # And at the door itself, for a page that did not look.
        for path, body in (("/api/image", {"capability": "npc_portrait", "prompt": "x"}), ("/api/sfx/generate", {"capability": "table_sfx", "prompt": "x", "seconds": 4})):
            agreed = self.terms(path, body, token=self.dm)
            self.assertEqual(self.post(path, {**body, "book": True, "agreed": agreed}, token=self.dm).status, 403)
            self.assertEqual(self.post(path, {**body, "agreed": agreed}, token=self.dm).status, 200)

    def test_a_monster_goes_by_its_name_alone(self):
        thing = lambda i, name, **more: {"id": i, "kind": "foe", "name": name, "text": "It hides under the altar", "like": "", "by": "dm", **more}
        self.keep("pages", {**TOWER, "run": {"things": [thing("t1", "Gloomling"), *(thing(f"t{n}", "Readling", read=True) for n in range(2, 6))]}})
        self.ready(books=False)
        page = self.studio()
        page.click("[data-keep='studio:all']")
        self.ended(page)
        # Three in a row that could not be asked for would have stopped it.
        self.assertEqual(page.locator("[data-studio] [role='alert']").count(), 0)
        self.assertEqual(len(self.drawn()), 3)
        sent = " ".join(self.drawn())
        self.assertIn("Gloomling", sent)
        for w in ("altar", "Readling", "Like this: ."):
            self.assertNotIn(w, sent)

    def test_another_chapter_looked_at_meanwhile_is_not_made(self):
        self.keep("pages", {**TOWER, "id": "cave", "name": "The Far Cave", "order": 6, "parts": [{"id": "q", "text": "Water stands everywhere in this cave, cold and dark and very deep, with pillars of salt.", "as": "read"}]})
        self.ready()
        page = self.studio()
        scope = "[data-keep='scr:studio:scope']"
        page.select_option(scope, label="The Bell Tower")

        def look(route):
            page.evaluate("(s) => { const x = document.querySelector(s); x.value = 'all'; x.dispatchEvent(new Event('change', { bubbles: true })); }", scope)
            route.continue_()
        page.route("**/api/llm", look)
        page.click("[data-keep='studio:all']")
        self.ended(page)
        self.assertEqual([r["page"] for r in self.made()["made"].values() if r["kind"] == "aloud"], ["tower"])

    def test_the_words_typed_last_are_drawn_and_a_picture_put_in_meanwhile_stays(self):
        self.ready()
        page = self.words_first()
        page.click("[data-studio] summary:text-is('Read or change the words')")
        page.select_option("[data-keep='scr:studio:entry']", "person:orla")
        page.fill("[data-keep='scr:studio:person:orla:picture']", "A small round woman with a red hat.")
        mine = "data:image/png;base64,TUlORQ=="

        def other(route):
            self.keep("npcs", {**self.disk("npcs", "orla"), "portrait": mine})
            route.continue_()
        page.route("**/api/image", other)
        page.click("[data-keep='studio:one:picture:person:orla']")
        self.came(lambda: len(self.drawn()), 1)
        self.ended(page)
        self.assertIn("red hat", self.drawn()[0])
        self.assertEqual(self.disk("npcs", "orla")["portrait"], mine)
        self.assertEqual(page.crashed, [])

    def test_they_are_played_on_the_screen(self):
        self.ready()
        page = self.studio()
        page.click("[data-keep='studio:all']")
        self.shows(page, "made.", "[data-studio] [role='status']")
        page.close()
        self.keep("campaigns", {**words.CAMPAIGN, "screen": {"root": "root", "scene": "tower", "tab": "main"}})
        page = self.open("dm-screen", role="dm", token=self.dm)
        page.set_viewport_size({"width": 1366, "height": 900})
        page.evaluate(HEAR)
        page.wait_for_selector("[data-studio-scene] summary", state="attached")
        page.evaluate("() => { for (let d = document.querySelector('[data-studio-scene]'); d; d = d.parentElement) if (d.tagName === 'DETAILS') d.open = true; document.querySelector('[data-studio-scene] details').open = true; }")
        self.shows(page, "A rope hangs down", "[data-studio-scene]")
        page.wait_for_selector("[data-studio-scene] img")
        if SHOTS:
            page.screenshot(path=str(Path(SHOTS) / "studio-scene.png"))
        page.locator("[data-studio-scene] button:text-is('Play')").first.evaluate("(b) => b.click()")
        self.until(page, "() => window.played.length === 1")
        page.locator("[data-studio-scene] li:has-text('Dripping') button").evaluate("(b) => b.click()")
        self.until(page, "() => window.played.length === 2 && window.played[1][1]")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
