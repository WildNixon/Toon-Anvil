"""The helper writes like the book a campaign came from, in every work it does.

Three invented adventures in clearly different manners (tests/style_books) go in, and what the DM reads
about each is true. Then the joining: which book it is, what the server lets out and what it holds back,
what the DM is told of it, and that a player gets none of it. What is measured, and how, is in
app/core/book-voice.js and tests/test_book_voice.py; the joining is app/modes/dm/voice.js.

Stand-ins take the place of every service and of Ollama. Nothing leaves.
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import unittest
from functools import lru_cache
from pathlib import Path
from unittest import mock

from tests._harness import LiveServer     # first: it puts tools/ on the path
import connectors
import lots
import serve
import shelf
import table
import tests.test_words as words
from tests.test_helper_books import BOOK, Books
from tests.test_helper_card import ASK, DRAFT, Card
from tests.test_screen import APP, BELL
from tests.test_v361_adventure import Mill
from tests.test_words import CAMPAIGN

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

BOOKS_AT = Path(__file__).resolve().parent / "style_books"
NAMES = {"grim": "The Sump House", "ornate": "Of the Vesperine Court", "comic": "The Great Goose Panic of Little Wobbling"}
SOUNDS = "[data-keep='helper:sounds']"
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * 32).decode()
PASSAGE = "The lamp went out before anybody had thought to count the boots."

GAPS = [{"scene": 0, "text": "In [s1] what the tide does."}, {"scene": 1, "text": "In [s2] who keeps the salt."}]


def sections(which):
    """As the reader of PDFs leaves a book: [{title, parts: [{kind, text}]}]."""
    out = []
    for bit in re.split(r"(?m)^# ", (BOOKS_AT / f"{which}.txt").read_text(encoding="utf-8")):
        if bit.strip():
            title, _, rest = bit.partition("\n")
            parts = [p.strip() for p in re.split(r"\n\s*\n", rest) if p.strip()]
            out.append({"title": title, "parts": [{"kind": "read", "text": p[2:]} if p.startswith("> ") else {"kind": "text", "text": p} for p in parts]})
    return out


def pages(which, camp="c", at="2026-01-01"):
    """The same book after it was brought in (core/adventure.js)."""
    root = f"pg-root-{which}"
    top = {"id": root, "campaignId": camp, "kind": "lore", "name": NAMES[which], "source": NAMES[which], "adventure": f"adv-{which}", "book": which, "createdAt": at, "parts": []}
    return [top] + [{"id": f"pg-{which}-{i}", "campaignId": camp, "kind": "lore", "name": s["title"], "within": root, "adventure": f"adv-{which}", "book": which, "order": (i + 1) * 10, "depth": 1,
                     "createdAt": at, "parts": [{"id": f"pt-{i:07d}{n:07d}", "text": p["text"], "who": "dm", **({"as": "read"} if p["kind"] == "read" else {})} for n, p in enumerate(s["parts"])]}
                    for i, s in enumerate(sections(which))]


def js(body, **given):
    code = (f"const m = await import({json.dumps((APP / 'core/book-voice.js').as_uri())}); const g = {json.dumps(given)}; "
            f"console.log(JSON.stringify((() => {{ {body} }})() ?? null));")
    # Not on the command line: Windows has room there for 32,000 letters.
    got = subprocess.run(["node", "--input-type=module", "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=90)
    if got.returncode:
        raise AssertionError(got.stderr[-1500:])
    return json.loads(got.stdout.splitlines()[-1])


@lru_cache(None)
def _voice(which):
    return json.dumps(js("return m.makeVoice(g.c, g.pages);", c={"id": "c", "sourceSlug": which}, pages=pages(which)))


def voice(which, **more):
    return {**json.loads(_voice(which)), **more}


def sent_of(which, job):
    """The passages that go with a request of this job."""
    return js("return m.voiceFor(g.v, g.job).passages.map((p) => p.text);", v=voice(which), job=job)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ThreeBooks(unittest.TestCase):
    maxDiff = None

    def test_what_the_dm_reads_about_each_is_true(self):
        got = {w: js("return m.inPlainWords(g.v);", v=voice(w)) for w in NAMES}
        self.assertEqual(got["grim"], ["Short sentences of about 7 words, in plain words.",
                                       'What is read aloud speaks to the players as "you", in the present tense, in about 40 words.',
                                       "It is grim, it seldom jokes. American spelling, distances in feet and miles."])
        self.assertEqual(got["ornate"], ["Long sentences of about 33 words, in rich, old-fashioned words.",
                                         'What is read aloud tells of the place and does not say "you", in the past tense, in about 70 words.',
                                         "It seldom jokes. British spelling, distances in feet and miles."])
        self.assertEqual(got["comic"], ["Sentences of about 12 words, in plain words.",
                                        'What is read aloud tells of the place and does not say "you", in the present tense, in about 55 words.',
                                        "People speak often, it is often funny. British spelling, distances in metres."])

    def test_the_numbers_are_those_of_the_book(self):
        """Counted here once more, in the simplest way."""
        for which in NAMES:
            boxes = [len(p["text"].split()) for s in sections(which) for p in s["parts"] if p["kind"] == "read"]
            said = voice(which)["measured"]
            self.assertEqual(said["boxes"], len(boxes), which)
            self.assertLess(abs(said["box"] - sorted(boxes)[len(boxes) // 2]), 6, which)

    def test_the_prompts_differ_for_every_work(self):
        every = js("return Object.entries(m.MANNER).map(([job, kind]) => [job, kind, g.all.map((v) => (['picture', 'map'].includes(kind) ? m.lookWords(v, job) : m.voiceFor(v, job).system))]);",
                   all=[voice(w) for w in NAMES])
        self.assertGreaterEqual(len(every), 13)
        for job, _kind, three in every:
            self.assertEqual(len(set(three)), 3, job)
            self.assertTrue(all(three), job)
            for which, said in zip(NAMES, three):
                self.assertNotIn(NAMES[which], said, job)
        # The page and the server keep the same list of works that take passages.
        self.assertEqual(sorted(j for j, k, _ in every if k not in ("picture", "map")), sorted(connectors.MANNER))

    def test_the_passages_are_of_each_book(self):
        for which in NAMES:
            whole = " ".join(p["text"] for s in sections(which) for p in s["parts"])
            for p in js("return m.voiceFor(g.v, 'dm_ask').passages;", v=voice(which)):
                self.assertIn(p["text"], whole)
                self.assertNotRegex(p["text"], r"\d")

    def test_a_book_that_is_not_english_says_so(self):
        who = ("Wächter", "Müller", "Fischer", "Schmied", "Bettler", "Priester", "Jäger", "Händler", "Hirte", "Köhler", "Bäcker", "Schreiber", "Fährmann", "Töpfer")
        german = " ".join(f"Der {w} steht am Rand des Moores, und niemand geht nach Einbruch der Nacht zu ihm. Die Tür von dem {w} ist aus grauem Holz. Er schläft auf der Treppe und träumt von einer Glocke. "
                          f"Wenn die Helden den {w} wecken, erzählt er ihnen von dem Licht unter dem Wasser." for w in who)
        page = {"id": "pg-1", "campaignId": "c", "kind": "lore", "name": "Am Rand", "book": "turm", "adventure": "adv-t", "within": "root", "createdAt": "1", "parts": [{"id": "pt-aaaaaaaaaaaaaa", "text": german, "who": "dm"}]}
        said, line, sure = js("const v = m.makeVoice(g.c, g.p); return [m.inPlainWords(v), m.soundsLike(v), m.howSure(v)];", c={"id": "c", "sourceSlug": "turm"}, p=[{"id": "root", "kind": "lore", "name": "Der Turm", "source": "Der Turm", "book": "turm", "adventure": "adv-t", "createdAt": "1", "parts": []}, page])
        self.assertIn("not in English, so there is little to go by", line)
        self.assertIn("little to go by", sure)
        self.assertNotRegex(" ".join(said), r"plain words|tense|spelling|grim|funny|jokes", "nothing the app cannot know")

    def test_a_very_short_book_says_so(self):
        page = {"id": "pg-1", "campaignId": "c", "kind": "lore", "name": "The Room", "book": "one", "adventure": "adv-o", "within": "root", "createdAt": "1",
                "parts": [{"id": "pt-aaaaaaaaaaaaaa", "text": "You see a door. It is shut. A bell hangs over it and the rope is wet. Somebody was here an hour ago, and somebody will be here again. The floor is cold. Nobody has swept it since the frost. A coat hangs on a nail, and the pockets are full of sand.", "who": "dm"}]}
        line, sure = js("const v = m.makeVoice(g.c, g.p); return [m.soundsLike(v), m.howSure(v)];", c={"id": "c", "sourceSlug": "one"}, p=[{"id": "root", "kind": "lore", "name": "One Room", "source": "One Room", "book": "one", "adventure": "adv-o", "createdAt": "1", "parts": []}, page])
        self.assertIn("of which there is little to go by", line)
        self.assertIn("so this is a guess", sure)


class TheServerHoldsThem(Books, LiveServer):
    """Whatever the page sends along: the server decides."""

    def went(self):
        return [json.dumps(b, ensure_ascii=False) for _w, _p, _k, b in self.box.asked if b.get("messages") or b.get("prompt")]

    def recaps(self):
        self.assertEqual(self.keys({"recapAway": True}).status, 200)
        self.choose("session_recap", "anthropic", "claude-haiku-5-5")

    def ask_for(self, job, status=200, samples=PASSAGE, **more):
        body = {"prompt": "x", "system": "OWN WORDS.", "capability": job, "samples": samples, **more}
        deal = self.will(job)
        res = self.post("/api/llm", {**body, "agreed": {**{k: deal.get(k) for k in ("service", "model")}, "cents": deal.get("cents")}, **({} if deal.get("service") else {"provider": "anthropic"})})
        if status:
            self.assertEqual(res.status, status, (job, res.raw))
        return res

    def test_off_no_work_lets_a_passage_out(self):
        self.give("anthropic")
        self.recaps()                                     # that one is for the DM's own words
        for job in connectors.MANNER:
            self.ask_for(job, status=None)
        sent = self.went()
        self.assertEqual(len(sent), 6, "those that are no book and nobody's own words, and the recap")
        for body in sent:
            self.assertIn("OWN WORDS.", body)
            self.assertNotIn(PASSAGE, body)

    def test_on_each_that_goes_takes_them_along(self):
        self.give("anthropic")
        self.recaps()
        self.choose("campaign_fates", "anthropic", "claude-haiku-5-5")      # the DM's record: only by a service chosen for it
        self.switch()
        for job in connectors.MANNER:
            if job in lots.WORKS:                           # that one has a road of its own, below
                self.assertEqual(self.ask_for(job, status=None).status, 400)
            elif job == "social_cue":                       # what was said in a talk never goes to a service
                self.assertNotEqual(self.ask_for(job, status=None).status, 200)
            else:
                before = len(self.went())
                self.ask_for(job)
                self.assertIn(PASSAGE, self.went()[before], job)
        # And from the press after the switch is off, none.
        self.switch(False)
        before = len(self.went())
        self.ask_for("dm_ask")
        self.assertNotIn(PASSAGE, self.went()[before])

    def test_a_work_without_a_manner_takes_none(self):
        self.give("anthropic")
        self.switch()
        for job in ("rule_words", "foe_turn", "what_changed", "dm_fit_fight", "dm_book_holes"):
            self.assertIn(self.ask_for(job, status=None).status, (400, 502), job)
        for bad in (["x"], {"a": 1}, "x" * 9000):
            self.assertEqual(self.ask_for("dm_ask", status=None, samples=bad).status, 400)
        self.assertEqual(self.box.asked, [])

    def test_a_model_here_may_have_them(self):
        self.pretend()
        for job in ("dm_ask", "npc_voice", "social_cue", "session_recap", "dm_screen_draft"):
            before = len(self.went())
            self.ask_for(job, provider="ollama")
            self.assertIn(PASSAGE, "".join(self.went()[before:]), job)

    def test_an_ollama_elsewhere_is_a_service(self):
        with mock.patch.dict(os.environ, {"OLLAMA_URL": "http://10.0.0.9:11434"}), mock.patch.object(connectors, "_reachable_all", lambda urls, **_k: {u: "11434" in u for u in urls}):
            now = connectors.plan("dm_ask", "text")
            self.assertEqual(now["service"], "ollama")
            self.assertFalse(connectors.samples_go(now))
            self.switch()
            self.assertTrue(connectors.samples_go(connectors.plan("dm_ask", "text")))

    def test_the_price_has_the_passages_in_it(self):
        self.give("anthropic")
        self.switch()
        letters, long = 9000, ("lamp and boots " * 500)[:7000]
        less, more = (connectors.plan("dm_screen_draft", "text", letters=letters + n)["cents"] for n in (0, len(long) + 2))
        self.assertGreater(more, less)
        deal = self.will("dm_screen_draft")
        say = lambda cents: self.post("/api/llm", {"prompt": "x" * (letters - 10), "system": "y" * 10, "capability": "dm_screen_draft", "samples": long,
                                                   "agreed": {**{k: deal[k] for k in ("service", "model")}, "cents": cents, "twice": {"cents": 9999}}}).status
        self.assertEqual((say(less), len(self.box.asked), say(more)), (409, 0, 200))

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_a_price_that_is_the_same_each_time_has_room_for_them(self):
        """The works that carry nobody's own words cost what the catalogue says. The manner and the passages are in that."""
        jobs = [c for c in connectors.catalogue()["capabilities"] if c["id"] in connectors.MANNER and c["contentClass"] == "none"]
        self.assertGreaterEqual(len(jobs), 5)
        for which in NAMES:
            added = js("return Object.fromEntries(g.jobs.map((j) => { const x = m.voiceFor(g.v, j); return [j, x.system.length + x.samples.length]; }));", v=voice(which), jobs=[c["id"] for c in jobs])
            for c in jobs:
                self.assertLess(added[c["id"]] / 4 + 90, c["est"]["inTokens"], (which, c["id"]))

    # ---- a long work

    def test_a_lot_takes_them_along_and_says_so_first(self):
        self.give("anthropic")
        self.switch()
        work = self.work("dm_chapter_draft", gaps=GAPS, samples=PASSAGE)
        deal = self.lot("terms", **work)
        self.assertIs(deal["samples"], True)
        self.assertGreater(deal["cents"], self.lot("terms", **self.work("dm_chapter_draft", gaps=GAPS))["cents"])
        agreed = {k: deal[k] for k in ("service", "model", "cents")}
        said = self.lot("start", 409, agreed=agreed, **work)
        self.assertTrue(said.get("askAgain"), "the page did not know that they go")
        self.assertEqual(self.streamed(), [])
        self.box.says = lambda *_: json.dumps({"lines": [{"gap": 1, "text": "The tide."}, {"gap": 2, "text": "Salt."}]})
        self.lot("start", agreed={**agreed, "samples": True}, **work)
        self.ended()
        self.assertIn(PASSAGE, json.dumps(self.streamed()[0], ensure_ascii=False))

    def test_the_switch_is_turned_off_half_way(self):
        self.give("anthropic")
        self.switch()
        asks = [{"prompt": f"scene {i}", "gaps": GAPS[:1], "about": {"n": i}} for i in range(4)]
        work = {"job": "dm_chapter_draft", "system": "You fill.", "book": BOOK, "asks": asks, "title": "the chapter", "samples": PASSAGE}
        deal = self.lot("terms", **work)

        def says(n, _body):
            if n == 1:
                self.switch(False)
            return json.dumps({"lines": [{"gap": 1, "text": f"Line {n}."}]})
        self.box.says = says
        self.lot("start", agreed={**{k: deal[k] for k in ("service", "model", "cents")}, "samples": True}, **work)
        end = self.ended()
        self.assertEqual(len(self.streamed()), 2, end)
        self.assertIn("The rest was not sent", end["trouble"])

    def test_a_lot_that_may_go_on_goes_on_without_them(self):
        """The refusal above comes first today. If a work ever goes on, its passages still stay here."""
        self.give("anthropic")
        self.switch()
        work = {"job": "dm_chapter_draft", "system": "You fill.", "book": BOOK, "asks": [{"prompt": f"s {i}", "gaps": GAPS[:1], "about": {"n": i}} for i in range(3)], "title": "t", "samples": PASSAGE}
        deal = self.lot("terms", **work)
        gone = {"on": True}
        real = connectors.books_away
        self.patch(mock.patch.object(connectors, "samples_go", lambda _now: gone["on"] and real()))

        def says(n, _body):
            gone["on"] = n < 1
            return json.dumps({"lines": [{"gap": 1, "text": f"Line {n}."}]})
        self.box.says = says
        self.lot("start", agreed={**{k: deal[k] for k in ("service", "model", "cents")}, "samples": True}, **work)
        self.ended()
        self.assertEqual([PASSAGE in json.dumps(b, ensure_ascii=False) for b in self.streamed()], [True, True, False])

    # ---- players

    def test_a_player_gets_nothing_of_it(self):
        kept = {"v": 1, "book": {"key": "SECRET", "name": "SECRET"}, "passages": [{"id": "x", "text": "SECRET"}], "said": {"text": "SECRET"}}
        self.assertNotIn("voice", table.redact_campaign({**CAMPAIGN, "voice": kept}, {"role": "player", "characterId": "kim"}))
        self.sandbox.write_record("campaigns", "c", {**CAMPAIGN, "voice": kept})
        dm = self.open_table()
        kim = self.post("/api/table/join", {"code": dm["code"], "name": "Kim"}).body["token"]
        for path in ("/api/campaigns", "/api/campaigns/c"):
            res = self.get(path, token=kim)
            self.assertEqual(res.status, 200)
            self.assertNotIn(b"SECRET", res.raw, path)


class OnTheDesk(Books, Card):
    """In a browser, on the real server."""

    def setUp(self):
        super().setUp()
        for mod in (serve, shelf):
            self.patch(mock.patch.object(mod, "EXTRACTED", self.sandbox.data.parent / "extracted"))

    def campaign(self, which="grim", **more):
        self.keep("campaigns", {**CAMPAIGN, "sourceSlug": None, "sourceName": f"{which}.pdf", "voice": voice(which), **more})

    def line(self, page, want):
        self.until(page, "([s, w]) => (document.querySelector(s)?.textContent || '').includes(w)", [SOUNDS, want])

    def opened(self, page):
        page.click(SOUNDS)
        page.wait_for_selector(".sounds")

    def system(self, n=-1):
        return json.dumps(self.sent()[n]["system"], ensure_ascii=False)

    # ---- the right book

    def test_a_campaign_from_before_gets_it_once_and_keeps_it(self):
        """The PDF is gone, and a second book came in later."""
        for p in BELL:
            (self.sandbox.data / "pages" / f"{p['id']}.json").unlink()
        for p in pages("grim") + pages("comic", at="2026-06-01"):
            self.keep("pages", p)
        self.keep("campaigns", {**CAMPAIGN, "sourceSlug": None, "sourceName": f"{NAMES['grim']}.pdf"})
        page = self.helper(scene="pg-comic-0")
        self.line(page, NAMES["grim"])
        self.came(lambda: self.disk("campaigns", "c").get("voice", {}).get("measured", {}).get("sentences"), "short")
        kept = self.disk("campaigns", "c")
        # Drawn again, and read anew: nothing is measured or saved again.
        for tab in ("Main", "Talk", "Out"):
            self.tab(page, tab)
        page.reload()
        self.line(page, NAMES["grim"])
        page.wait_for_timeout(500)
        self.assertEqual(self.disk("campaigns", "c"), kept)
        self.assertEqual(page.crashed, [])

    def test_another_campaign_has_its_own(self):
        self.campaign("grim")
        self.keep("campaigns", {**CAMPAIGN, "id": "d", "name": "The Other", "active": False, "sourceSlug": None, "sourceName": "comic.pdf", "voice": voice("comic")})
        for p in BELL:
            self.keep("pages", {**p, "id": f"d-{p['id']}", "campaignId": "d", **({"within": f"d-{p['within']}"} if p.get("within") else {})})
        page = self.helper()
        self.line(page, NAMES["grim"])
        self.keep("campaigns", {**self.disk("campaigns", "c"), "active": False})
        self.keep("campaigns", {**self.disk("campaigns", "d"), "active": True})
        page.reload()
        self.line(page, NAMES["comic"])
        self.box.text = "A goose."
        self.ask(page, "What sits on the roof?")
        page.wait_for_selector(DRAFT)
        self.assertIn("often funny", self.system())
        self.assertNotIn("It is grim", self.system())

    # ---- what goes, and what the DM is told

    def test_what_is_said_to_leave_is_what_leaves(self):
        self.campaign()
        page = self.helper()
        self.assertIn("how your book is written, in a few words", page.inner_text(".helper-terms"))
        self.assertNotIn("passage", page.inner_text(".helper-terms"))
        self.box.text = "A gull sits on the bell and will not move."
        self.ask(page, "What sits on the roof?")
        page.wait_for_selector(DRAFT)
        body = json.dumps(self.sent(), ensure_ascii=False)
        self.assertIn("Short sentences of about 7 words", body)
        self.assertNotIn(NAMES["grim"], body)
        for p in voice("grim")["passages"]:
            self.assertNotIn(p["text"], body)
        self.switch()
        page.reload()
        self.until(page, "() => /with \\d short passages? of it/.test(document.querySelector('.helper-terms')?.textContent || '')")
        told = int(re.search(r"with (\d) short passage", page.inner_text(".helper-terms")).group(1))
        self.ask(page, "Who rings it?")
        self.came(lambda: len(self.sent()), 2)
        self.assertEqual(sum(p["text"] in self.system().replace('\\"', '"') for p in voice("grim")["passages"]), told)
        self.assertFalse(page.evaluate("window.asks"), "the price beside the box had them in it")
        self.assertEqual(page.crashed, [])

    def test_every_offer_says_it(self):
        self.campaign()
        page = self.helper()
        for on in (False, True):
            self.switch(on)
            page.reload()
            page.wait_for_selector(".helper-do:enabled")
            for tab in ("Main", "Out", "Talk", "Combat"):
                self.tab(page, tab)
                page.wait_for_selector(".helper-do:enabled")
                for offer in page.locator("[data-offer]").all():
                    said, which = offer.inner_text(), offer.get_attribute("data-offer")
                    if "Sends only" not in said:
                        continue
                    if which in ("rule", "turn", "foe"):
                        self.assertNotIn("is written", said, which)
                    else:
                        self.assertIn("how your book is written", said, (tab, which))
                        self.assertEqual("short passage" in said, on, (tab, which))
        self.assertEqual(self.sent(), [])

    def test_a_copy_is_thrown_away_and_says_why(self):
        self.campaign()
        self.switch()
        page = self.helper()
        self.box.text = "Well then. " + sent_of("grim", "dm_ask")[0]
        self.ask(page, "What sits on the roof?")
        page.wait_for_selector(".helper .is-trouble")
        self.assertRegex(page.inner_text(".helper .is-trouble"), r"(?i)your book")
        self.assertEqual(page.locator(DRAFT).count(), 0)
        self.assertEqual(page.input_value(ASK), "What sits on the roof?")
        self.assertEqual(page.crashed, [])

    # ---- the sheet

    def test_the_line_opens_what_was_worked_out(self):
        self.campaign()
        page = self.helper()
        self.line(page, f"Sounds like: {NAMES['grim']}")
        self.opened(page)
        self.assertEqual(page.evaluate("() => document.querySelector('.sounds').closest('.action-sheet').scrollTop"), 0, "read from its top")
        said = page.inner_text(".sounds")
        for word in ("Short sentences of about 7 words", "It is grim", "Passages that show it", "go only to a model on this computer"):
            self.assertIn(word, said)
        page.fill("[data-keep='sounds:said']", "Funnier than that, and in the past tense")
        page.click("[data-keep='sounds:keep']")
        self.came(lambda: self.disk("campaigns", "c")["voice"].get("said", {}).get("text"), "Funnier than that, and in the past tense")
        self.until(page, "() => document.querySelector('.sounds').textContent.includes('past tense')")
        ticks = page.locator(".sounds-list input")
        first = voice("grim")["passages"]
        off = next(i for i in range(ticks.count()) if not ticks.nth(i).is_checked())
        ticks.nth(off).click()
        self.came(lambda: first[off]["id"] in self.disk("campaigns", "c")["voice"].get("picked", []), True)
        page.click("[data-keep='sounds:own']")
        self.came(lambda: "picked" in self.disk("campaigns", "c")["voice"], False)
        page.click("[data-keep='sounds:on']")
        self.came(lambda: self.disk("campaigns", "c")["voice"].get("off"), True)
        page.keyboard.press("Escape")
        self.line(page, "turned off for this")
        self.assertNotIn("is written", page.inner_text(".helper-terms"))
        self.box.text = "A gull."
        self.ask(page, "What sits on the roof?")
        page.wait_for_selector(DRAFT)
        self.assertNotIn("sentences of about", json.dumps(self.sent()))
        self.assertEqual(page.crashed, [])

    def test_worked_out_again_without_the_book_it_stays(self):
        """The PDF has left the shelf, and nothing of it was brought in."""
        self.campaign()
        page = self.helper()
        self.opened(page)
        page.click("[data-keep='sounds:again']")
        self.until(page, "() => window.said.some((t) => t.includes('so it stays as it was'))")
        self.assertEqual(self.disk("campaigns", "c")["voice"], voice("grim"))
        self.assertNotIn("It is worked out again", " ".join(page.evaluate("window.said")))
        self.line(page, f"Sounds like: {NAMES['grim']}")
        self.assertEqual(page.crashed, [])

    def test_the_sheet_changes_the_campaign_it_was_opened_for(self):
        """In another window the DM goes to another campaign meanwhile."""
        self.campaign()
        self.keep("campaigns", {**CAMPAIGN, "id": "d", "name": "The Other", "active": False, "sourceSlug": None, "sourceName": "comic.pdf", "voice": voice("comic")})
        page = self.helper()
        self.opened(page)
        page.fill("[data-keep='sounds:said']", "Like a tired priest")
        two = page.context.new_page()
        two.goto(page.url)
        two.wait_for_selector(".helper")
        two.evaluate("async () => { const m = await import(new URL('core/campaign.js', document.baseURI).href); await m.setActive('d'); }")
        self.line(page, NAMES["comic"])
        other = self.disk("campaigns", "d")["voice"]
        self.assertIn(NAMES["grim"], page.inner_text(".sounds"))
        page.click("[data-keep='sounds:keep']")
        self.came(lambda: self.disk("campaigns", "c")["voice"].get("said", {}).get("text"), "Like a tired priest")
        page.locator(".sounds-list input").nth(1).click()
        self.came(lambda: bool(self.disk("campaigns", "c")["voice"].get("picked")), True)
        page.click("[data-keep='sounds:again']")
        self.until(page, "() => window.said.some((t) => t.includes('so it stays as it was'))")
        page.click("[data-keep='sounds:on']")
        self.came(lambda: self.disk("campaigns", "c")["voice"].get("off"), True)
        self.assertEqual(self.disk("campaigns", "d")["voice"], other)
        self.assertIn(NAMES["comic"], page.inner_text(SOUNDS), "the desk behind it stays where it is")
        self.assertEqual(page.crashed, [])

    def test_the_dm_says_which_book_it_is(self):
        """The first guess was wrong: the comic one came in first, by mistake."""
        for p in pages("comic") + pages("grim", at="2026-06-01"):
            self.keep("pages", p)
        self.campaign("comic", sourceName=None)
        page = self.helper(scene="pg-grim-0")
        self.line(page, NAMES["comic"])
        self.opened(page)
        page.locator("[data-keep='scr:sounds:book']").select_option(label=NAMES["grim"])
        self.came(lambda: self.disk("campaigns", "c")["voice"]["book"]["key"], "grim")
        self.assertEqual(self.disk("campaigns", "c")["voice"]["measured"]["sentences"], "short")
        self.line(page, NAMES["grim"])
        self.assertIn(f"came from {NAMES['grim']}", page.inner_text(".sounds"))
        self.assertEqual(page.crashed, [])

    def test_the_wrong_book_gives_way_when_it_was_taken_back(self):
        for p in BELL:
            (self.sandbox.data / "pages" / f"{p['id']}.json").unlink()
        for p in pages("grim"):
            self.keep("pages", p)
        self.campaign("comic", sourceName=None)
        page = self.helper(scene="pg-grim-0")
        self.line(page, NAMES["grim"])
        self.came(lambda: self.disk("campaigns", "c")["voice"]["book"]["key"], "grim")
        self.assertEqual(self.disk("campaigns", "c")["voice"]["measured"]["sentences"], "short")
        self.assertEqual(page.crashed, [])

    def test_the_box_that_asks_again_names_the_style(self):
        self.campaign()
        self.switch()
        page = self.helper()
        self.until(page, "() => /short passages? of it/.test(document.querySelector('.helper-terms')?.textContent || '')")
        page.evaluate("() => { window.asks = []; window.confirm = (t) => { window.asks.push(t); return false; }; }")

        def dearer(r):
            got = self.get(r.request.url.split(str(self.port))[1]).body
            for job in ("dm_ask", "dm_screen_draft"):
                got["willDo"][job]["cents"] = (got["willDo"][job]["cents"] or 0) + 1
            r.fulfill(json=got)
        page.route("**/api/providers*", dearer)
        self.ask(page, "What sits on the roof?")
        self.until(page, "() => window.asks.length === 1")
        self.tab(page, "Campaign")
        page.click("[data-keep='scr:draft:scene']:enabled")
        self.until(page, "() => window.asks.length === 2")
        for said, what in zip(page.evaluate("window.asks"), ("What sits on the roof?", "All that stands in ")):
            self.assertIn(what, said)
            self.assertRegex(said, r"With them goes how your book is written, in a few words, with \d short passages? of it\.")
        self.assertEqual(self.sent(), [])
        self.assertEqual(page.crashed, [])

    def test_a_damaged_style_breaks_nothing(self):
        for n, bad in enumerate(("x", {**voice("grim"), "passages": [None, *voice("grim")["passages"]]})):
            self.campaign(voice=bad)
            page = self.helper()
            self.opened(page)
            page.click("[data-keep='sounds:on']" if n else "[data-keep='sounds:again']")
            if n:
                self.came(lambda: self.disk("campaigns", "c")["voice"].get("off"), True)
            self.assertEqual(page.crashed, [], bad)

    def test_a_correction_goes_along(self):
        self.campaign(voice=voice("grim", said=js("return m.readCorrection('In the past tense, and like a tired priest', { texts: [] });")))
        page = self.helper()
        self.box.text = "A gull."
        self.ask(page, "What sits on the roof?")
        page.wait_for_selector(DRAFT)
        self.assertIn("past tense", self.system())
        self.assertIn("tired priest", self.system())

    def test_with_little_or_no_book_it_says_so(self):
        page = self.helper()
        self.line(page, "The Salt Bell, of which there is too little to go by")
        self.assertEqual(js("return m.soundsLike(null);")[:26], "Sounds like: no book yet. ")
        self.assertNotIn("is written", page.inner_text(".helper-terms"))

    # ---- pictures

    def test_a_picture_shows_the_words_before_the_press_and_sends_them(self):
        self.campaign()
        self.keep("pages", {**BELL[1], "run": {"things": [{"id": "sc1", "kind": "scene", "name": "The Low Vault", "text": "A flooded vault."}, {"id": "mp1", "kind": "map", "name": "The Vault", "rooms": [{"n": 1, "name": "Gate", "note": "mud", "to": [2]}, {"n": 2, "name": "Well", "note": "rope", "to": [1]}]}]}})
        page = self.helper(tab="Out")
        asked = []

        def drawn(r):
            asked.append(r.request.post_data_json)
            r.fulfill(json={"ok": True, "image": f"data:image/png;base64,{PNG}", "provider": "openai"})

        def can(r):
            got = self.get(r.request.url.split(str(self.port))[1]).body
            for c in ("dm_scene_picture", "dm_scene_map"):
                got["willDo"][c] = {"service": "openai", "label": "OpenAI", "model": "m", "name": "m", "cents": 1, "paid": True, "kind": "image"}
            r.fulfill(json=got)
        page.route("**/api/image", drawn)
        page.route("**/api/providers*", can)
        page.reload()
        page.wait_for_selector(".helper-do:enabled")
        self.until(page, "() => document.querySelector('main').textContent.includes('For the picture the app adds')")
        shown = [re.search(r'adds: "(.+)"', t).group(1) for t in page.locator("main .fine", has_text="For the picture the app adds").all_inner_texts()]
        self.assertTrue(shown and all("mud, reeds and standing water" in s for s in shown), shown)
        self.assertEqual(asked, [])
        page.locator("main").get_by_role("button", name=re.compile("^(Draw it|Paint this map)")).first.click()
        self.came(lambda: len(asked), 1)
        self.assertTrue(any(s in asked[0]["prompt"] for s in shown), asked)
        self.assertNotIn(NAMES["grim"], asked[0]["prompt"])
        self.assertEqual(page.crashed, [])

    # ---- the long work

    def test_a_long_work_says_it_and_drops_the_copies(self):
        self.campaign()
        copied = sent_of("grim", "dm_chapter_draft")[0]
        self.box.says = lambda _n, _b: json.dumps({"lines": [{"gap": 1, "text": copied}, *({"gap": i, "text": f"The tide takes thing {'abcdef'[i - 1]}."} for i in range(2, 7))]})
        self.give("anthropic")
        self.switch()
        page = self.helper(tab="Campaign")
        page.click("[data-keep='scr:draft:chapter']")
        page.wait_for_selector("[data-keep='helper:long:start']:enabled")
        self.assertRegex(page.inner_text(".helper-long"), r"With it goes how your book is written, in a few words, with \d short passages? of it")
        page.click("[data-keep='helper:long:start']")
        self.until(page, "() => /copied out of your book/.test(document.querySelector('main').textContent + window.said.join(' '))", timeout=20)
        kept = [d["text"] for p in ("ch1", "cellar", "fire") for d in self.disk("pages", p).get("drafts", [])]
        self.assertNotIn(copied, kept)
        sent = json.dumps(self.streamed()[0], ensure_ascii=False)
        self.assertIn("Short sentences of about 7 words", sent)
        self.assertTrue(any(json.dumps(p["text"], ensure_ascii=False)[1:-1] in sent for p in voice("grim")["passages"]))
        self.assertEqual(page.crashed, [])


class FromTheShelf(Mill):
    def test_bringing_a_book_in_keeps_how_it_is_written(self):
        self.shelve({"sections.json": [{"id": f"s{i}", "parent": None, "depth": 0, "title": s["title"], "front": False, "page": i + 1, "lastPage": i + 1, "parts": s["parts"], "text": ""}
                                       for i, s in enumerate(sections("grim"))]})
        page = self.brought()
        voices = lambda: [c["voice"] for c in self.all("campaigns") if c.get("voice")]
        self.came(lambda: [(v["book"]["key"], bool(v["measured"])) for v in voices()], [("drowned-mill", True)])
        self.assertEqual(voices()[0]["measured"]["sentences"], "short")
        self.assertTrue(voices()[0]["passages"])
        self.assertEqual(page.crashed, [])


for _name in [n for n in dir(Card) if n.startswith("test_") and n not in vars(OnTheDesk)]:
    setattr(OnTheDesk, _name, None)       # they run in their own file
del Card, Mill


if __name__ == "__main__":
    unittest.main()
