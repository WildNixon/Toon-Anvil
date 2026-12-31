"""Spoken lines for the DM: the words, the voices they get, and that no more credits go than the DM has."""
import contextlib
import io
import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from tests._harness import ROOT, LiveServer
import connectors
import voicelines

MP3 = (ROOT / "app/assets/sfx/crit.mp3").read_bytes()
OTHER = (ROOT / "app/assets/sfx/heal.mp3").read_bytes()
KEY = "k-7Qm2Zt9Lw4Xs8Rb1"


def voice(n, gender, age="middle_aged", accent="british", category="premade", about=""):
    return {"voice_id": f"voice{n:05d}", "name": f"Voice {n}", "category": category, "description": about,
            "labels": {"gender": gender, "age": age, "accent": accent}}


class Eleven:
    """The service, as its own pages describe it."""

    def __init__(self, left=100000, voices=None):
        self.limit, self.used, self.late = 120000, 120000 - left, False
        self.has = voices or [voice(n, "male" if n % 2 else "female") for n in range(50)]
        self.models = [{"model_id": "eleven_v3", "can_do_text_to_speech": True, "model_rates": {"character_cost_multiplier": 1.0}},
                       {"model_id": "eleven_v4", "can_do_text_to_speech": True, "requires_alpha_access": True}]
        self.said, self.answer, self.refuses = [], MP3, None

    def __call__(self, path, body=None, timeout=30):
        if self.refuses:
            raise self.refuses
        if path == "/v1/user/subscription":
            return json.dumps({"character_count": self.used, "character_limit": self.limit, "next_character_count_reset_unix": 1800000000}).encode()
        if path == "/v1/models":
            return json.dumps(self.models).encode()
        if path.startswith("/v2/voices"):
            second = "next_page_token=two" in path
            half = len(self.has) // 2
            return json.dumps({"voices": self.has[half:] if second else self.has[:half], "has_more": not second, "next_page_token": "two"}).encode()
        self.said.append((path, body))
        self.used += 0 if self.late else len(body["text"])
        return self.answer


class Made(unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.eleven = Eleven()
        self.far = mock.patch.object(voicelines, "_ask", self.eleven)
        self.far.start()
        self.addCleanup(self.far.stop)
        self.addCleanup(setattr, voicelines, "_after", (0.0, 0))
        voicelines._after = (0.0, 0)


class TheWords(unittest.TestCase):
    def setUp(self):
        self.book = voicelines.book()

    def test_every_line_can_be_named_said_and_read(self):
        kinds, texts = set(), []
        for name, who in self.book["speakers"].items():
            self.assertRegex(name, r"^[a-z]+$")
            self.assertEqual(set(who["voice"]), {"gender", "age", "accent", "words"})
            self.assertTrue(0.7 <= who["speed"] <= 1.2 and 0 <= who["stability"] <= 1, name)
            kinds |= set(who["lines"])
            texts += [t for ts in who["lines"].values() for t in ts]
        self.assertEqual(kinds, set(self.book["kinds"]))
        self.assertEqual(len(texts), len(set(texts)))
        for t in texts:
            self.assertTrue(3 <= len(voicelines.shown(t)) <= 130, t)
            self.assertNotRegex(voicelines.shown(t), r"[\[\]\u2014\u2013]")

    def test_a_shop_and_a_talk_have_something_for_each_moment(self):
        who = self.book["speakers"]
        for name in ("merchant", "stallholder"):
            self.assertLessEqual({"meet", "sell", "haggle", "sold", "yes", "no", "bye"}, set(who[name]["lines"]), name)
        for name in set(who) - {"narrator"}:
            self.assertLessEqual({"meet", "talk", "yes", "doubt", "cross", "no", "bye"}, set(who[name]["lines"]), name)

    def test_whoever_comes_first_is_not_the_only_one_to_speak(self):
        first = list(voicelines.lines().values())[:len(self.book["speakers"])]
        self.assertEqual(len({r["speaker"] for r in first}), len(first))

    def test_no_recording_is_in_git(self):
        kept = subprocess.run(["git", "ls-files", "*.mp3"], cwd=ROOT, capture_output=True, text=True).stdout.split()
        self.assertEqual([p for p in kept if not p.startswith("app/assets/sfx/")], [])


class TheMaker(Made):
    def test_each_speaker_gets_a_voice_that_suits(self):
        with TemporaryDirectory() as d:
            at = voicelines.desk(Path(d))
            self.assertEqual(at["model"], "eleven_v3")             # the newer one is not open to this account
            self.assertEqual(len(at["voices"]), 50)
            who = voicelines.book()["speakers"]
            self.assertEqual(set(at["cast"]), set(who))
            for name, v in at["cast"].items():
                self.assertEqual(int(v["id"][5:]) % 2, who[name]["voice"]["gender"] == "male", name)
            self.assertEqual(len({v["id"] for v in at["cast"].values()}), len(who))
            voicelines.choose(Path(d), "hag", "voice00001")
            again = voicelines.desk(Path(d))["cast"]
            self.assertEqual(again["hag"]["name"], "Voice 1")
            self.assertEqual([n for n, v in again.items() if v["id"] == "voice00001"], ["hag"])
            for bad in (("nobody", "voice00001"), ("hag", "voice99999"), (None, None)):
                self.assertRaises(voicelines.Refused, voicelines.choose, Path(d), *bad)

    def test_who_has_spoken_goes_on_speaking(self):
        with TemporaryDirectory() as at:
            folder = Path(at)
            has = voicelines.voices()
            other = next(v for v in has if v["id"] != voicelines.cast(folder, has)["hag"]["id"])
            voicelines._write_json(folder, "lines.json", {"hag-meet-1": {"text": "x", "voice": other["name"], "voice_id": other["id"], "made": "2026-01-01"}, "gone": 3})
            self.assertEqual(voicelines.cast(folder, has)["hag"]["id"], other["id"])
            # The DM's own word is over it, and a voice that has left the account is not asked for.
            voicelines.choose(folder, "hag", has[0]["id"], has)
            self.assertEqual(voicelines.cast(folder, has)["hag"]["id"], has[0]["id"])
            (folder / "cast.json").unlink()
            left = [v for v in has if v["id"] != other["id"]]
            self.assertIn(voicelines.cast(folder, left)["hag"]["id"], [v["id"] for v in left])

    def test_more_speakers_than_voices_share_them_out(self):
        with TemporaryDirectory() as at:
            few = voicelines.voices()[:12]
            got = [c["id"] for c in voicelines.cast(Path(at), few).values()]
            self.assertEqual(len(got), len(self.speakers()))
            self.assertLessEqual(max(map(got.count, got)), 7)

    @staticmethod
    def speakers():
        return voicelines.book()["speakers"]

    def test_a_cloned_voice_is_never_given_by_itself(self):
        self.eleven.has = [voice(1, "male"), voice(2, "female")] + [voice(n, "female", category="cloned") for n in range(3, 9)]
        with TemporaryDirectory() as d:
            self.assertEqual({v["id"] for v in voicelines.desk(Path(d))["cast"].values()}, {"voice00001", "voice00002"})

    def test_made_kept_and_what_it_replaced_put_away(self):
        with TemporaryDirectory() as d:
            now, v = voicelines.model(), voicelines.voices()[0]
            text = voicelines.lines()["ghost-meet-1"]["text"]
            out = voicelines.make(Path(d), "ghost-meet-1", now, v, most=len(text))
            self.assertEqual(out, {"credits": len(text), "left": 100000 - len(text)})
            path, body = self.eleven.said[0]
            self.assertIn(v["id"], path)
            self.assertEqual((body["text"], body["model_id"], body["voice_settings"]["stability"]), (text, "eleven_v3", 0.5))
            row = voicelines.listing(Path(d))["ghost-meet-1"]
            self.assertEqual((row["text"], row["voice"]), (voicelines.shown(text), v["name"]))
            self.assertNotIn("[", row["text"])
            self.eleven.answer = OTHER
            voicelines.make(Path(d), "ghost-meet-1", now, v, most=999)
            self.assertEqual((Path(d) / "ghost-meet-1.mp3").read_bytes(), OTHER)
            self.assertEqual([p.read_bytes() for p in (Path(d) / "old").iterdir()], [MP3])

    def test_a_model_that_reads_aloud_gets_no_directions(self):
        self.eleven.models = [{"model_id": "eleven_multilingual_v2", "can_do_text_to_speech": True}]
        with TemporaryDirectory() as d:
            voicelines.make(Path(d), "ghost-meet-1", voicelines.model(), voicelines.voices()[0], most=999)
        self.assertNotIn("[", self.eleven.said[0][1]["text"])

    def test_no_more_goes_than_there_is(self):
        now, v = voicelines.model(), voicelines.voices()[0]
        with TemporaryDirectory() as d:
            self.eleven.used = self.eleven.limit - 5
            self.assertRaisesRegex(voicelines.Refused, "5 credits are left", voicelines.make, Path(d), "ogre-meet-1", now, v, most=999)
            self.eleven.used = 0
            self.assertRaisesRegex(voicelines.Refused, "and not 3", voicelines.make, Path(d), "ogre-meet-1", now, v, most=3)
            self.assertRaisesRegex(voicelines.Refused, "are to stay", voicelines.make, Path(d), "ogre-meet-1", now, v, most=999, leave=119999)
            self.assertRaises(voicelines.Refused, voicelines.make, Path(d), "../x", now, v, most=999)
            self.assertEqual(self.eleven.said, [])
            # Their count comes late: the second line knows of the first.
            need = len(voicelines.lines()["ogre-meet-1"]["text"])
            self.eleven.late, self.eleven.used = True, self.eleven.limit - need - 1
            voicelines.make(Path(d), "ogre-meet-1", now, v, most=999)
            self.assertRaisesRegex(voicelines.Refused, "1 credits are left", voicelines.make, Path(d), "ogre-meet-1", now, v, most=999)

    def test_what_is_no_recording_is_not_kept(self):
        self.eleven.answer = b"<html>"
        with TemporaryDirectory() as d:
            self.assertRaises(voicelines.Refused, voicelines.make, Path(d), "ogre-meet-1", voicelines.model(), voicelines.voices()[0], most=999)
            self.assertEqual(voicelines.listing(Path(d)), {})

    def by_hand(self, folder, *args):
        with mock.patch.object(voicelines, "FOLDER", Path(folder)), contextlib.redirect_stdout(io.StringIO()) as said:
            code = voicelines.main(list(args))
        return code, said.getvalue()

    def test_by_hand(self):
        with TemporaryDirectory() as d:
            code, said = self.by_hand(d)
            self.assertEqual((code, self.eleven.said), (0, []))
            self.assertIn("Nothing was sent", said)
            many = len(voicelines.book_names())
            self.assertEqual(self.by_hand(d, "--first")[0], 0)
            self.assertEqual(len({p for p, _ in self.eleven.said}), many)
            self.assertEqual(self.by_hand(d, "--first")[0], 0)
            self.assertEqual(len(self.eleven.said), many)          # they have theirs
            code, said = self.by_hand(d, "--make", "--only", "ogre", "--most", "200")
            self.assertEqual(code, 0)
            self.assertIn("would go past 200", said)
            self.assertLessEqual(sum(len(b["text"]) for _, b in self.eleven.said[many:]), 200)
            self.assertEqual(self.by_hand(d, "--make", "--only", "nobody")[0], 1)
            self.eleven.refuses = OSError("no net")
            code, said = self.by_hand(d, "--make")
            self.assertEqual(code, 1)
            self.assertIn("could not be reached", said)


class AtTheTable(Made, LiveServer):
    def test_the_dm_alone(self):
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")["token"]
        want = {"id": "ogre-meet-1", "voice": "voice00001", "model": "eleven_v3", "credits": 100}
        for token, no in ((kim, 403), (None, 401)):
            for path in ("/api/lines", "/api/lines/desk", "/api/lines/ogre-meet-1.mp3"):
                self.assertEqual(self.get(path, token=token).status, no, path)
            self.assertEqual(self.post("/api/lines/make", want, token=token).status, no)
            self.assertEqual(self.post("/api/lines/cast", {"speaker": "hag", "voice": "voice00002"}, token=token).status, no)
        self.assertEqual(self.eleven.said, [])
        said = self.post("/api/lines/make", want, token=dm["token"])
        self.assertEqual(said.status, 200, said.body)
        self.assertIn("ogre-meet-1", said.body["made"])
        got = self.get("/api/lines/ogre-meet-1.mp3", token=dm["token"])
        self.assertEqual((got.status, got.headers["Content-Type"], got.raw), (200, "audio/mpeg", MP3))
        self.assertEqual(self.post("/api/lines/cast", {"speaker": "hag", "voice": "voice00002"}, token=dm["token"]).status, 200)
        self.assertEqual(self.get("/api/lines/desk", token=dm["token"]).body["cast"]["hag"]["id"], "voice00002")

    def test_what_was_not_agreed_to_is_not_sent(self):
        want = {"id": "ogre-meet-1", "voice": "voice00001", "model": "eleven_v3", "credits": 100}
        for wrong in ({"credits": None}, {"credits": True}, {"credits": 0}, {"credits": 2}, {"voice": "../x"}, {"voice": ["a"]}, {"model": None}, {"model": "other"}, {"id": "../ogre"}, {"id": 4}):
            self.assertIn(self.post("/api/lines/make", {**want, **wrong}).status, (400, 502), wrong)
        self.assertEqual(self.eleven.said, [])
        self.assertEqual(self.get("/api/lines/nothing.mp3").status, 404)

    def test_the_key_is_never_said(self):
        self.far.stop()
        with mock.patch.object(connectors, "key_for", lambda name: KEY), mock.patch.object(connectors, "_open", side_effect=OSError(f"bad {KEY}")):
            out = self.get("/api/lines/desk")
        self.assertEqual(out.status, 502)
        self.assertNotIn(KEY, json.dumps(out.body))
        self.far.start()
