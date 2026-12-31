"""The DM's own sounds: who may save and read them, what plays when one is broken, and the list in Settings."""
import base64
import json
import re
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import tests.test_words as words
from tools import soundpack
from tests._harness import LiveServer
from tests.test_v36_keys import Kept, connectors
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
ROOT = Path(__file__).resolve().parent.parent
MP3 = (ROOT / "app/assets/sfx/crit.mp3").read_bytes()
OTHER = (ROOT / "app/assets/sfx/heal.mp3").read_bytes()


def url(body=MP3):
    return "data:audio/mpeg;base64," + base64.b64encode(body).decode()


class TheFolder(LiveServer):
    def folder(self):
        return self.sandbox.data / "sounds"

    def keep(self, name="letter", audio=None, token=None, about=None):
        return self.post("/api/sounds/keep", {"name": name, "audio": audio or url(), "about": about or {"prompt": "wax and paper", "volume": 0.5}}, token=token)

    def test_kept_played_and_put_away(self):
        self.assertEqual(self.get("/api/sounds").body, {"sounds": {}})
        said = self.keep(about={"prompt": "wax", "volume": 0.5, "start": 0.1, "length": 0.7, "colour": "red"})
        self.assertEqual(said.status, 200)
        row = said.body["sounds"]["letter"]
        self.assertEqual((row["prompt"], row["volume"], row["start"], row["length"], "colour" in row), ("wax", 0.5, 0.1, 0.7, False))
        got = self.get("/api/sounds/letter.mp3")
        self.assertEqual((got.status, got.headers["Content-Type"], got.raw), (200, "audio/mpeg", MP3))
        self.assertEqual(got.headers["X-Content-Type-Options"], "nosniff")
        self.keep(audio=url(OTHER))
        self.assertEqual(self.get("/api/sounds/letter.mp3").raw, OTHER)
        self.assertNotEqual(self.get("/api/sounds").body["sounds"]["letter"]["v"], row["v"])
        # What was replaced was paid for, so it is still there.
        self.assertEqual([p.read_bytes() for p in (self.folder() / "old").iterdir()], [MP3])
        self.assertEqual(self.post("/api/sounds/drop", {"name": "letter"}).body["sounds"], {})
        self.assertEqual(self.get("/api/sounds/letter.mp3").status, 404)
        self.assertEqual(len(list((self.folder() / "old").iterdir())), 2)

    def test_a_player_hears_and_neither_saves_nor_reads_how(self):
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")["token"]
        self.assertEqual(self.keep(token=dm["token"]).status, 200)
        for token, no in ((kim, 403), (None, 401), ("nobody", 401)):
            with self.subTest(token=token):
                self.assertEqual(self.keep(token=token).status, no)
                self.assertEqual(self.post("/api/sounds/drop", {"name": "letter"}, token=token).status, no)
        row = self.get("/api/sounds", token=kim).body["sounds"]["letter"]
        self.assertEqual(set(row), {"v", "volume", "start", "length"})
        self.assertEqual(self.get("/api/sounds/letter.mp3", token=kim).raw, MP3)
        self.assertIn("prompt", self.get("/api/sounds", token=dm["token"]).body["sounds"]["letter"])
        for path in ("/api/sounds", "/api/sounds/letter.mp3"):
            self.assertEqual(self.get(path).status, 401)

    def test_only_sounds_of_the_app_and_only_mp3(self):
        for name in ("nothing", "../letter", "letter.mp3", "", None, 5, ["letter"]):
            self.assertEqual(self.keep(name=name).status, 400, name)
        for audio in (url(b"<html>"), url(b""), "data:text/html;base64,AAAA", "data:audio/mpeg;base64,***", "x", 7):
            self.assertEqual(self.keep(audio=audio).status, 400, audio)
        self.assertFalse(self.folder().exists())
        for path in ("/api/sounds/sounds.json", "/api/sounds/..%2Fevents.mp3", "/api/sounds/old", "/api/sounds/nothing.mp3"):
            self.assertEqual(self.get(path).status, 404, path)

    def test_a_list_nobody_can_read_still_plays(self):
        self.folder().mkdir()
        (self.folder() / "letter.mp3").write_bytes(MP3)
        for text in ("{", "[]", '{"letter": 5}', '{"letter": {"volume": "loud", "start": -3, "length": true}}'):
            (self.folder() / "sounds.json").write_text(text)
            row = self.get("/api/sounds").body["sounds"]["letter"]
            self.assertEqual((row["volume"], row["start"], row["length"]), (1, 0, None))


    def test_a_list_edited_by_hand_loses_nothing(self):
        self.keep(name="item")
        path = self.folder() / "sounds.json"
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
        self.assertEqual(set(self.keep().body["sounds"]), {"item", "letter"})
        self.assertIn("item", json.loads(path.read_text(encoding="utf-8")))
        path.write_text("{ broken")
        self.assertEqual(self.keep().status, 200)
        self.assertIn("{ broken", [p.read_text() for p in (self.folder() / "old").glob("sounds-*.json")])

    def test_a_full_disk_takes_nothing_away(self):
        with TemporaryDirectory() as at:
            folder = Path(at)
            self.assertIsNone(soundpack.keep(folder, "letter", url(), {}))
            was, write = sorted(p.name for p in folder.iterdir()), Path.write_bytes

            def full(path, body):
                write(path, body[:10])
                raise OSError(28, "No space left on device")
            with mock.patch.object(Path, "write_bytes", full), self.assertRaises(OSError):
                soundpack.keep(folder, "letter", url(OTHER), {})
            self.assertEqual(sorted(p.name for p in folder.iterdir()), was)
            self.assertEqual((folder / "letter.mp3").read_bytes(), MP3)

    def test_a_link_goes_nowhere(self):
        self.folder().mkdir()
        (self.sandbox.data / "secret.txt").write_text("tokens")
        try:
            (self.folder() / "letter.mp3").symlink_to(self.sandbox.data / "secret.txt")
        except OSError:
            self.skipTest("no links on this computer")
        self.assertEqual(self.get("/api/sounds").body["sounds"], {})
        self.assertEqual(self.get("/api/sounds/letter.mp3").status, 404)


class TheRepo(unittest.TestCase):
    def test_none_of_them_is_in_git_or_offline(self):
        kept = subprocess.run(["git", "ls-files", "data", "*.mp3"], cwd=ROOT, capture_output=True, text=True).stdout.split()
        self.assertEqual([p for p in kept if not p.startswith("app/assets/sfx/")], [])
        self.assertNotIn("sounds/", re.sub(r"modes/settings/sounds\.js", "", (ROOT / "app/sw.js").read_text()))

    def test_the_list_and_the_app_name_the_same(self):
        named = json.loads((ROOT / "app/data/sound-prompts.json").read_text())["sounds"]
        sfx, beds = ((ROOT / "app/core" / n).read_text() for n in ("sfx.js", "providers.js"))

        def ids(text, name):
            text = text[text.index(f"const {name} = {{"):]
            return set(re.findall(r"'?\b([\w-]+)'?: \{ label", text[:text.index("\n};")]))
        self.assertEqual({k for k, v in named.items() if v["set"] == "A"}, ids(sfx, "STINGS"))
        self.assertEqual({k for k, v in named.items() if v["set"] in "BDF"}, ids(sfx, "OWN"))
        self.assertEqual({k for k, v in named.items() if v["set"] == "C"}, ids(beds, "BEDS") | ids(beds, "OWN_BEDS"))

    def test_every_sound_that_is_named_is_played_somewhere(self):
        """One in the list that no screen plays is paid for and never heard."""
        code = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "app").rglob("*.js") if "sim" not in p.parts and p.name not in ("sounds.js", "providers.js"))
        head, _, rest = code.partition("export const OWN = {")
        code = head + rest[rest.index("\n};"):]                          # its own row is no place where it is heard
        made = re.compile(r"hit-|spell-(?!cast)|(dice|hit|spell-cast|coins|letter)-\d$")   # put together from a kind, a school or a number
        for name, about in json.loads((ROOT / "app/data/sound-prompts.json").read_text())["sounds"].items():
            if about["set"] in "BDF" and not made.match(name):
                self.assertRegex(code, rf"'{name}'", name)

    def test_no_sound_says_how_a_check_went(self):
        text = (ROOT / "app/ui/components/checkside.js").read_text()
        self.assertEqual(re.findall(r"sfx\.play\('([\w-]+)'\)", text), ["dm-asks"])


class Asked(Kept, LiveServer):
    def test_what_goes_to_the_maker(self):
        self.give("elevenlabs")
        body = {"prompt": "rain", "capability": "table_sfx", "seconds": 30, "influence": 0.4, "loop": True}
        deal = self.get("/api/providers?seconds=30").body["willDo"]["table_sfx"]["make"]
        self.assertAlmostEqual(deal["cents"], self.get("/api/providers").body["willDo"]["table_sfx"]["make"]["cents"] * 7.5)
        agreed = {k: deal[k] for k in ("service", "model", "cents")}
        self.assertTrue(self.post("/api/sfx/generate", {**body, "agreed": agreed}).body["askTwice"], "36 cents is more than one press may cost")
        self.assertEqual(self.post("/api/sfx/generate", {**body, "agreed": {**agreed, "twice": {"cents": deal["cents"]}}}).status, 200)
        sent = [json.loads(a["body"]) if isinstance(a, dict) and isinstance(a.get("body"), (str, bytes)) else a for a in self.box.asked]
        self.assertIn("prompt_influence", str(sent))
        self.assertIn("'loop': True", str(sent).replace('"loop": true', "'loop': True"))


HEAR = """() => { window.played = []; const start = AudioBufferSourceNode.prototype.start;
  AudioBufferSourceNode.prototype.start = function (...a) { if (this.buffer && this.buffer.length > 2) window.played.push([+this.buffer.duration.toFixed(2), this.loop, a[1] || 0]); return start.apply(this, a); }; }"""
LONG = "async (id) => { const s = await import('/core/sfx.js'); const { buf, cut } = await s.load(id); return [+buf.duration.toFixed(2), Boolean(cut)]; }"


class OnTheScreen(Kept, Screens):
    def own(self, **files):
        here = self.sandbox.data / "sounds"
        here.mkdir(exist_ok=True)
        for name, body in files.items():
            (here / f"{name.replace('_', '-')}.mp3").write_bytes(body)

    def loud(self, page):
        page.evaluate(HEAR)
        page.evaluate("async () => { const a = await import('/core/audio.js'); a.setEnabled(true); a.unlock(); }")
        self.until(page, "async () => (await import('/core/audio.js')).context()?.state === 'running'")

    def test_the_dms_own_first_and_the_free_one_when_it_is_broken(self):
        self.own(heal=MP3, hit=b"ID3 this is no sound", letter=OTHER)
        page = self.open("sheet")
        self.loud(page)
        crit, _ = page.evaluate(LONG, "crit")
        self.assertEqual(page.evaluate(LONG, "heal"), [crit, True])
        self.assertFalse(page.evaluate(LONG, "hit")[1])
        self.assertFalse(page.evaluate(LONG, "downed")[1])
        page.evaluate(LONG, "letter")
        play = "async (id) => { const s = await import('/core/sfx.js'); return s.play(id); }"
        self.assertTrue(page.evaluate(play, "letter")["ok"])
        self.assertEqual(page.evaluate(play, "coins"), {"ok": False, "reason": "no sound of your own for that"})
        page.evaluate(LONG, "dice")
        self.assertEqual(page.evaluate(play, "dm-asks")["id"], "dice")
        self.assertEqual(page.crashed, [])

    def test_what_somebody_else_did_is_heard(self):
        self.own(**{n: OTHER for n in ("letter", "condition", "item", "blessing")})
        self.host()
        kim = self.join(self.code, "Kim")["token"]
        self.post("/api/table/claim", {"characterId": "kim"}, token=kim)
        page = self.open("sheet", token=kim)
        self.loud(page)
        names = page.evaluate("""async () => {
          const s = await import('/core/sfx.js'); await s.pack();
          const { offer } = await import('/ui/cards.js'); const { heroMoved } = await import('/ui/cards-live.js');
          for (const id of ['letter', 'condition', 'item', 'blessing']) await s.load(id);
          const count = (fn) => { const had = window.played.length; fn(); return window.played.length - had; };
          const { getState } = await import('/core/store.js'); const was = getState().character;
          const out = {};
          out.letter = count(() => offer({ id: 'l1', kind: 'letter', title: 'x' }));
          out.again = count(() => offer({ id: 'l1', kind: 'letter', title: 'x' }));
          out.check = count(() => offer({ id: 'c1', kind: 'check', title: 'x' }));
          out.condition = count(() => heroMoved(was, { ...was, conditions: ['Poisoned'] }));
          out.nothing = count(() => heroMoved(was, { ...was, notes: 'x' }));
          return out; }""")
        self.assertEqual(names, {"letter": 1, "again": 0, "check": 0, "condition": 1, "nothing": 0})

    def test_a_bed_of_ones_own_and_a_new_one(self):
        self.own(rain=MP3, forest=OTHER)
        self.host()
        page = self.open("dm-stage", role="dm", token=self.dm)
        page.set_viewport_size({"width": 1300, "height": 900})
        page.evaluate(HEAR)
        self.press(page, "Forest")
        self.until(page, "() => window.played.some((p) => p[1])")
        self.press(page, "Rain")
        self.until(page, "() => window.played.filter((p) => p[1]).length === 2")
        self.press(page, "Quiet")
        self.assertEqual(page.locator("main button:text-is('Swamp')").count(), 0)
        self.assertEqual(page.crashed, [])

    def test_made_heard_kept_and_taken_back(self):
        self.give("elevenlabs")
        self.host()
        asked = []

        def make(prompt, now, **kw):
            asked.append((prompt, kw))
            return {"ok": True, "provider": "elevenlabs", "model": now["model"], "audio": url()}
        self.patch(mock.patch.object(connectors, "generate_sound", make))
        page = self.open("settings", role="dm", token=self.dm)
        page.evaluate(HEAR)
        page.on("dialog", lambda d: d.accept())
        page.click("summary:text-is('Your own sounds')")
        page.click("[data-sound='letter'] > summary")
        self.shows(page, "Your words go to ElevenLabs", "[data-sound='letter']")
        self.assertRegex(page.inner_text("[data-sound='letter'] [data-does='make']"), r"Make one \(.+\)")
        page.fill("[data-sound='letter'] textarea", "wax and paper")
        page.click("[data-sound='letter'] [data-does='make']")
        self.until(page, "() => window.played.length > 0")
        self.assertEqual((asked[0][0], asked[0][1]["influence"], asked[0][1]["seconds"]), ("wax and paper", 0.6, 1.2))
        self.assertFalse((self.sandbox.data / "sounds").exists(), "nothing is kept that nobody kept")
        page.click("[data-sound='letter'] [data-does='keep']")
        self.shows(page, "Yours", "[data-sound='letter'] summary")
        row = self.get("/api/sounds", token=self.dm).body["sounds"]["letter"]
        self.assertEqual((row["prompt"], row["length"]), ("wax and paper", 0.7))
        page.click("[data-sound='letter'] [data-does='back']")
        self.shows(page, "None yet", "[data-sound='letter'] summary")
        self.assertEqual(page.crashed, [])

    def test_a_player_has_no_such_list(self):
        self.host()
        kim = self.join(self.code, "Kim")["token"]
        page = self.open("settings", token=kim)
        self.shows(page, "Sound with no key and no network")
        self.assertEqual(page.locator("text=Your own sounds").count(), 0)


if __name__ == "__main__":
    unittest.main()
