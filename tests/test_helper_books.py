"""The works that read a book: the switch, several questions in one lot, and what comes of them.

(app/core/book-works.js, app/core/fit.js, app/modes/dm/lots.js, tools/lots.py, and what a book is let do in tools/connectors.py.)

Stand-ins take the place of every service and of Ollama. Nothing leaves.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
import unittest
from unittest import mock

from tests._harness import LiveServer     # first: it puts tools/ on the path
import connectors
import lots
import spend
import table
import tests.test_v36_keys as keys
import tests.test_words as words
from tests.test_helper_card import HERE, Card
from tests.test_helpers_rungs import Rungs
from tests.test_screen import APP, BELL, Bell

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

FILL, CHAPTER, HOLES, FIT = "dm_screen_draft", "dm_chapter_draft", "dm_book_holes", "dm_fit_fight"
BOOK = [{"name": "The Tower", "scenes": ["[s1] The Bell Tower\nA rope hangs down.", "[s2] The Cellar\nSalt."]}, {"name": "The Road", "scenes": ["[s3] The Marsh Road\nSixty miles."]}]
NOTES = json.dumps({"notes": [{"scene": "s2", "note": "Nobody says who keeps the salt."}]})
LINES = json.dumps({"lines": [{"gap": 1, "text": "The tide comes in."}]})


class Reads(keys.StandIn):
    """The same stand-in, that also answers piece by piece, remembers a book, and is an Ollama."""

    def answer(self, body):
        box = self.server
        who, _, path = self.path.lstrip("/").partition("/")
        if who == "ollama" and path == "api/tags":
            return self.say({"models": box.pulled}) if box.pulled is not None else self.say({"error": "x"}, 500)
        if not body.get("stream") and who != "ollama":
            return super().answer(body)
        box.asked.append((who, path, self.key(), body))
        n = sum(1 for _w, _p, _k, b in box.asked if b.get("stream")) - 1
        text = box.says(n, body) if box.says else box.text
        if box.instead:
            return self.say(*box.instead)
        if who == "ollama" and not body.get("stream"):
            return self.say({"response": text, "prompt_eval_count": 9, "eval_count": 5, "done_reason": "stop"})
        self.send_response(200)
        self.end_headers()
        send = getattr(self, f"as_{who}")
        try:
            send(text, body)
        except (BrokenPipeError, ConnectionResetError):
            box.gone = True

    def line(self, raw):
        self.wfile.write(raw.encode() + b"\n")
        self.wfile.flush()

    def event(self, kind, **more):
        self.line(f"event: {kind}\ndata: {json.dumps({'type': kind, **more})}\n")

    def wait(self):
        """Silent, until it is let go or the other side has gone."""
        box = self.server
        box.waits.set()
        end = time.time() + 10
        while box.silent and time.time() < end:
            self.event("ping") if self.path.startswith("/anthropic") else self.line("")
            time.sleep(.05)

    def as_anthropic(self, text, body):
        box, parts = self.server, body["messages"][0]["content"]
        book = parts[0]["text"] if isinstance(parts, list) else ""
        size, known = len(book) // 4, book in box.knows
        box.knows.add(book)
        self.event("message_start", message={"usage": {"input_tokens": 50, "output_tokens": 1, "cache_creation_input_tokens": 0 if known else size, "cache_read_input_tokens": size if known else 0}})
        self.wait()
        if box.breaks == "error":
            return self.event("error", error={"type": "overloaded_error", "message": "Overloaded"})
        for i in range(0, len(text), 7):
            self.event("content_block_delta", index=0, delta={"type": "text_delta", "text": text[i:i + 7]})
        if box.breaks == "off":
            return None
        self.event("message_delta", delta={"stop_reason": box.stops}, usage={"output_tokens": 40})
        return self.event("message_stop")

    def as_router(self, text, body):
        self.wait()
        for i in range(0, len(text), 7):
            self.line("data: " + json.dumps({"choices": [{"delta": {"content": text[i:i + 7]}, "finish_reason": None}]}))
        self.line("data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": "stop"}]}))
        self.line("data: " + json.dumps({"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 40, "cost": 0.0123}}))
        self.line("data: [DONE]")

    as_openai = as_router

    def as_ollama(self, text, body):
        self.wait()
        for i in range(0, len(text), 7):
            self.line(json.dumps({"response": text[i:i + 7], "done": False}))
        self.line(json.dumps({"response": "", "done": True, "done_reason": "stop", "prompt_eval_count": 90, "eval_count": 12}))


class Books(Rungs):
    def setUp(self):
        self.patch(mock.patch.object(keys, "StandIn", Reads))
        super().setUp()
        box = self.box
        box.says, box.knows, box.silent, box.waits, box.stops, box.breaks, box.gone = None, set(), False, threading.Event(), "end_turn", "", False
        box.pulled = [{"name": "small:1b"}]
        connectors._ollama_kept.clear()
        lots._now = None
        self.addCleanup(self.over)

    def over(self):
        self.box.silent = False
        if lots._now:
            lots.stop(lots._now.id)
            self.ended()

    def switch(self, on=True):
        res = self.keys({"booksAway": on})
        self.assertEqual(res.status, 200, res.raw)

    def pretend(self):
        at = f"http://127.0.0.1:{self.box.server_address[1]}/ollama"
        self.patch(mock.patch.dict(os.environ, {"OLLAMA_URL": at, "OLLAMA_MODEL": "small:1b"}))
        self.patch(mock.patch.object(connectors, "_reachable_all", lambda urls, **_k: {u: "/ollama" in u for u in urls}))

    def lot(self, do, status=200, **more):
        res = self.post("/api/lot", {"do": do, **more})
        self.assertEqual(res.status, status, res.raw)
        return res.body

    def work(self, job=HOLES, asks=("one", "two", "three"), gaps=None, **more):
        if job in lots.ALONE:       # a question for each power, with no book before them
            return {"job": job, "system": "You read.", "asks": [{"prompt": a, "about": f"power-{a}"} for a in asks], "title": "the powers", **more}
        asks = [{"prompt": "THE GAPS", "gaps": gaps}] if gaps else [{"prompt": a, "about": {"n": a}} for a in asks]
        return {"job": job, "system": "You read.", "book": BOOK, "asks": asks, "title": "the book", **more}

    def begin(self, status=200, twice=None, **work):
        work = self.work(**work)
        deal = self.lot("terms", **work)
        agreed = {k: deal.get(k) for k in ("service", "model", "cents")}
        return self.lot("start", status, agreed={**agreed, **({"twice": twice} if twice else {})}, **work)

    def state(self):
        return self.get("/api/lot").body["lot"]

    def thrown(self):
        """What waits is thrown away, as the DM does it, or no other work may start."""
        self.assertIsNone(self.lot("close", id=lots._now.id, lose=True)["lot"])

    def ended(self):
        end = time.time() + 10
        while time.time() < end:
            if lots._now.how != "works":
                return lots._now.said()
            time.sleep(.02)
        self.fail("the lot goes on and on")

    def streamed(self):
        return [b for _w, _p, _k, b in self.box.asked if b.get("stream")]


class TheSwitch(Books, LiveServer):
    def test_it_is_off_and_only_a_real_true_is_on(self):
        self.give("anthropic")
        for bad in (None, "true", 1, [True], {"a": 1}):
            self.file.write_text(json.dumps({**self.on_disk(), connectors.JOBS: {"booksAway": bad, "recapAway": True}}), encoding="utf-8")
            self.assertIs(self.get("/api/providers").body["booksAway"], False, bad)
            self.assertIsNone(self.will(FILL).get("service"), "the switch for recaps opens nothing for books")
        for bad in ("true", 1, None, []):
            self.assertEqual(self.keys({"booksAway": bad}).status, 400, bad)
        self.switch()
        self.assertIs(self.on_disk()[connectors.JOBS]["booksAway"], True)

    def test_with_it_off_every_book_work_is_refused_whatever_the_page_says(self):
        self.give("anthropic")
        for job in connectors.BOOK_JOBS:
            for rung in (None, "steady", "deep", "deepest"):
                asked = {"prompt": "x", "capability": job, "provider": "anthropic", "agreed": {"service": "anthropic", "model": "claude-sonnet-5-6", "cents": 1}, **({"rung": rung} if rung else {})}
                self.assertNotEqual(self.post("/api/llm", asked).status, 200, (job, rung))
                if job in lots.WORKS:
                    self.assertIn("Settings, under Helpers", self.lot("start", 502, **self.work(job), rung=rung, agreed=asked["agreed"])["error"])
            self.assertEqual(self.keys({"job": job, "service": "anthropic"}).status, 400, job)
        self.assertEqual(self.box.asked, [])

    def test_with_it_on_each_is_on_its_rung(self):
        self.give("anthropic")
        self.switch()
        self.assertEqual([(self.will(j)["service"], self.will(j)["rung"]) for j in connectors.BOOK_JOBS],
                         [("anthropic", r) for r in ("steady", "steady", "deep", "steady", "quick", "steady", "quick", "steady", "steady", "steady")])
        # The DM's other words are not a book.
        self.assertIsNone(self.will("social_cue").get("service"))
        self.assertIsNone(self.will("session_recap").get("service"))
        self.assertNotEqual(self.post("/api/llm", {"prompt": "x", "capability": "social_cue", "provider": "anthropic"}).status, 200)
        self.assertEqual(self.box.asked, [])

    def test_the_mark_in_the_catalogue_is_not_enough(self):
        cat = json.loads(json.dumps(connectors.catalogue()))
        next(c for c in cat["capabilities"] if c["id"] == "social_cue").update(book=True, providers=["ollama", "anthropic"])
        self.patch(mock.patch.object(connectors, "catalogue", lambda: cat))
        self.give("anthropic")
        self.switch()
        self.assertIsNone(self.will("social_cue").get("service"))

    def test_turned_off_it_lets_go_of_who_was_chosen(self):
        self.give("anthropic")
        self.switch()
        self.pretend()
        for job, service, mid in ((HOLES, "anthropic", "claude-haiku-5-5"), (FILL, "ollama", "small:1b"), ("npc_voice", "anthropic", "claude-haiku-5-5")):
            self.assertEqual(self.keys({"job": job, "service": service, "model": mid}).status, 200, job)
        self.switch(False)
        left = self.on_disk()[connectors.JOBS]
        self.assertNotIn("booksAway", left)
        self.assertEqual(sorted(left), sorted([FILL, "npc_voice"]))

    def test_an_ollama_elsewhere_counts_as_leaving(self):
        self.pretend()
        self.assertEqual(self.will(HOLES)["service"], "ollama")
        with mock.patch.dict(os.environ, {"OLLAMA_URL": "http://10.0.0.9:11434"}), mock.patch.object(connectors, "_reachable_all", lambda urls, **_k: {u: "11434" in u for u in urls}):
            for job in (*connectors.BOOK_JOBS, "social_cue", "session_recap"):
                self.assertIn("another computer (http://10.0.0.9:11434)", self.will(job)["refusal"], job)
            self.assertEqual(self.get("/api/providers").body["ollamaElsewhere"], "http://10.0.0.9:11434")
            self.switch()
            self.assertEqual((self.will(FILL)["service"], self.will(FILL)["away"]), ("ollama", True))
            self.assertIn("refusal", self.will("social_cue"))

    def test_pictures_drawn_on_another_computer_count_as_leaving(self):
        for at, away in (("http://127.0.0.1:7860", None), ("http://10.0.0.9:7860", True)):
            with mock.patch.dict(os.environ, {"SD_URL": at}):
                deal = self.will("npc_portrait")
                self.assertEqual((deal["service"], deal["paid"], deal.get("away")), ("sd-local", False, away))

    def test_a_model_that_runs_at_the_company_counts_as_leaving(self):
        self.pretend()
        self.box.text = "Words."
        ask = {"prompt": "x", "capability": "social_cue", "provider": "ollama"}
        for row in ({"name": "small:1b", "remote_host": "https://far.example"}, {"name": "small:1b", "remote_model": "big"}):
            self.box.pulled = [row]
            connectors._ollama_kept.clear()
            self.assertIn("own service and not on this computer", self.will(FILL)["refusal"])
        # It became one a moment ago, or the list does not name it, or does not come: asked again before the words go.
        for pulled in ([{"name": "small:1b", "remote_host": "https://far.example"}], [{"name": "other:1b"}], None):
            self.box.pulled = [{"name": "small:1b"}]
            connectors._ollama_kept.clear()
            self.assertEqual(self.will(FILL)["service"], "ollama")
            self.box.pulled = pulled
            self.assertNotEqual(self.post("/api/llm", ask).status, 200, pulled)
        self.assertEqual(self.box.asked, [])
        self.box.pulled = [{"name": "small:1b"}]
        connectors._ollama_kept.clear()
        self.assertEqual(self.post("/api/llm", ask).status, 200)
        self.assertTrue(connectors._runs_elsewhere(None, "qwen9:cloud"))
        self.assertTrue(connectors._runs_elsewhere({"name": "x"}, "huge:300b-cloud"))

    def test_words_for_this_computer_never_go_by_a_proxy(self):
        self.pretend()
        with mock.patch.dict(os.environ, {"http_proxy": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9", "no_proxy": "", "NO_PROXY": ""}):
            self.assertEqual(self.post("/api/llm", {"prompt": "x", "capability": "social_cue", "provider": "ollama"}).status, 200)
            self.begin()
            self.box.says = lambda *_: NOTES
            self.assertGreater(self.ended()["done"], 0)

    def test_a_player_is_told_nothing_and_may_do_nothing(self):
        self.give("anthropic")
        self.switch()
        self.box.says = lambda *_: NOTES
        self.begin()
        self.ended()
        table_ = self.open_table()
        seat = self.post("/api/table/join", {"code": table_["code"], "name": "Ann"}).body["token"]
        said = self.get("/api/providers", token=seat).body
        self.assertEqual([k for k in ("booksAway", "ollamaElsewhere", "willDo", "rungs") if k in said], [])
        for do in ("terms", "start", "stop", "taken"):
            self.assertEqual(self.post("/api/lot", {"do": do, **self.work()}, token=seat).status, 403, do)
            self.assertEqual(self.post("/api/lot", {"do": do, **self.work()}).status, 401, do)
        self.assertEqual((self.get("/api/lot", token=seat).status, self.get("/api/lot").status), (403, 401))
        self.assertNotIn("salt", str(self.get("/api/lot", token=seat).raw))
        self.assertIn(self.keys({"booksAway": False}, token=seat).status, (401, 403))


class TheLot(Books, LiveServer):
    def setUp(self):
        super().setUp()
        self.give("anthropic")
        self.switch()
        self.box.says = lambda *_: NOTES

    def test_the_book_goes_first_and_is_paid_for_once(self):
        deal = self.lot("terms", **self.work())
        self.assertEqual((deal["service"], deal["model"], deal["questions"], deal["parts"], deal["keptDays"]), ("anthropic", "claude-opus-5-6", 3, 1, 30))
        self.assertLess(deal["againCents"], deal["cents"])
        self.assertEqual(self.streamed(), [], "asking the price sends nothing")
        self.begin()
        end = self.ended()
        self.assertEqual((end["how"], end["done"], len(end["answers"])), ("done", 3, 3), end)
        sent = self.streamed()
        one = sent[0]
        self.assertEqual(one["messages"][0]["content"][0], {"type": "text", "text": "\n\n".join(s for c in BOOK for s in c["scenes"]), "cache_control": {"type": "ephemeral"}})
        self.assertEqual([b["messages"][0]["content"][1]["text"] for b in sent], ["one", "two", "three"])
        for b in sent:
            self.assertEqual({k: v for k, v in b.items() if k != "messages"}, {k: v for k, v in one.items() if k != "messages"}, "one word that differs, and the book is not found again")
            self.assertEqual(b["messages"][0]["content"][0], one["messages"][0]["content"][0])
            self.assertEqual(b["output_config"], {"effort": "high", "format": {"type": "json_schema", "schema": lots.FORMS["notes"]}})
            self.assertFalse({"temperature", "thinking", "tools"} & set(b))
        rows = spend.rows()[-3:]
        self.assertEqual(len(rows), 3)
        self.assertGreater(rows[0]["cents"], rows[1]["cents"], "the second one reads what the first one left there")
        self.assertAlmostEqual(end["cents"], sum(r["cents"] for r in rows), places=4)

    def test_every_form_is_one_a_service_takes(self):
        def walk(f):
            self.assertLessEqual(set(f), {"type", "properties", "required", "additionalProperties", "items", "enum"})
            if f["type"] == "object":
                self.assertIs(f["additionalProperties"], False)
                self.assertEqual(set(f["required"]), set(f["properties"]))
                for x in f["properties"].values():
                    walk(x)
            if f["type"] == "array":
                walk(f["items"])
        for f in lots.FORMS.values():
            walk(f)
        good = {"lines": [{"gap": 1, "text": "x"}]}
        self.assertTrue(lots.fits(good, lots.FORMS["lines"]))
        for bad in ([], {}, {"lines": {}}, {"lines": [{"gap": "1", "text": "x"}]}, {"lines": [{"gap": True, "text": "x"}]}, {"lines": [{"gap": 1}]}, {**good, "more": 1}):
            self.assertFalse(lots.fits(bad, lots.FORMS["lines"]), bad)
        self.assertEqual(lots.read(f"```json\n{json.dumps(good)}\n```", lots.FORMS["lines"]), good)
        self.assertIsNone(lots.read("[" * 100_000, lots.FORMS["lines"]))

    def test_the_other_services_are_asked_for_a_form_too(self):
        for service, mid in (("openrouter", "mass/m-7"), ("openai", "gpt-4o-mini")):
            self.box.asked.clear()
            self.give(service)
            self.assertEqual(self.keys({"job": HOLES, "service": service, "model": mid}).status, 200)
            self.begin(asks=("one",))
            end = self.ended()
            self.assertEqual((end["how"], len(end["answers"])), ("done", 1), (service, end))
            b, = self.streamed()
            self.assertEqual(b["response_format"], {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": lots.FORMS["notes"]}})
            self.assertRegex(b["messages"][-1]["content"], r"(?s)^\[s1\].*one$")
            self.thrown()

    def test_on_this_computer(self):
        self.pretend()
        self.switch(False)
        self.begin()
        end = self.ended()
        self.assertEqual((end["how"], end["done"], end["cents"], end["deal"]["paid"]), ("done", 3, 0, False), end)
        sent = self.streamed()
        self.assertEqual({w for w, _p, _k, _b in self.box.asked}, {"ollama"})
        self.assertEqual(len({b["options"]["num_ctx"] for b in sent}), 1, "another size loads the model anew")
        self.assertTrue(all(b["format"] == lots.FORMS["notes"] and b["prompt"].startswith("You read.\n\n[s1]") for b in sent))

    def test_a_long_book_goes_in_parts(self):
        chapters = [(f"c{i}", [f"[s{i * 2 + j}] " + "x" * 380 for j in range(2)]) for i in range(4)]
        whole, = lots.parts(chapters, 10_000)
        self.assertEqual(whole["scenes"], list(range(8)))
        two = lots.parts(chapters, 450)
        self.assertEqual([p["scenes"] for p in two], [[0, 1, 2, 3], [4, 5, 6, 7]], "between chapters")
        small = lots.parts(chapters, 150)
        self.assertEqual([p["scenes"] for p in small], [[i] for i in range(8)], "a chapter too long is cut between its scenes")
        self.assertTrue(all(len(p["text"]) <= 40 for p in lots.parts([("c", ["\u00e9" * 100])], 10)))
        with mock.patch.object(lots, "_room", lambda _n: 1040):
            book = [{"name": c, "scenes": [s * 9 for s in ss]} for c, ss in chapters]
            deal = self.lot("terms", **{**self.work(), "book": book})
            self.assertGreater(deal["parts"], 1)
            self.assertEqual(deal["questions"], 3 * deal["parts"])
            # A thing to fill in one scene goes only with the part that has it.
            one = {**self.work(), "book": book, "asks": [{"prompt": "x", "gaps": [{"text": "y", "scene": 7}]}]}
            self.assertEqual(self.lot("terms", **one)["questions"], 1)

    def test_a_thing_to_fill_is_asked_only_where_its_scene_is_sent(self):
        book = [{"name": "c", "scenes": [f"[s{i + 1}] " + "x" * 700 for i in range(14)]}]
        gaps = [{"scene": i, "text": f"In [s{i + 1}] a.", "about": {"gap": i}} for i in range(14)]
        self.box.says = lambda *_: LINES
        with mock.patch.object(lots, "_room", lambda _n: 1040):
            self.begin(job=CHAPTER, book=book, gaps=gaps)
        end = self.ended()
        self.assertGreater(end["parts"], 1)
        asked = []
        for b in self.streamed():
            sent, ask = (p["text"] for p in b["messages"][0]["content"])
            mine = re.findall(r"(?m)^(\d+)\. In (\[s\d+\])", ask)
            self.assertTrue(mine and ask.startswith("THE GAPS\n1. In "))
            self.assertLessEqual(len(mine), lots.GAPS_IN_ONE)
            self.assertEqual([m for m in mine if m[1] not in sent], [], "the model would have to make it up")
            asked += [m[1] for m in mine]
        self.assertEqual(asked, [f"[s{i + 1}]" for i in range(14)])
        self.assertEqual([a["gap"] for x in end["answers"] for a in x["about"]], list(range(14)))

    def test_stop_ends_the_question_under_way(self):
        self.box.silent = True
        lot = self.begin()["lot"]
        self.assertTrue(self.box.waits.wait(5))
        self.assertEqual(self.state()["how"], "works")
        at = time.time()
        self.lot("stop", id=lot["id"])
        end = self.ended()
        self.assertLess(time.time() - at, 2)
        self.assertEqual((end["how"], end["done"], end["mayBePaid"]), ("stopped", 0, True))
        self.assertIn("may be paid for", end["trouble"])
        self.assertEqual(len(self.streamed()), 1, "no question after it")
        self.assertGreater(spend.rows()[-1]["cents"], 0, "what may be billed is counted")

    def test_only_one_at_a_time_and_the_answers_are_given_once(self):
        self.box.silent = True
        lot = self.begin()["lot"]
        self.assertIn("at work on something long", self.begin(409)["error"])
        self.box.silent = False
        end = self.ended()
        self.assertEqual((end["id"], len(end["answers"]), end["from"]), (lot["id"], 3, 0))
        left = self.lot("taken", id=lot["id"], n=2)["lot"]
        self.assertEqual((left["from"], [a["about"] for a in left["answers"]]), (2, [{"n": "three"}]))
        self.assertEqual(self.lot("taken", id="another", n=3)["lot"]["from"], 2)
        self.assertEqual(self.lot("taken", id=lot["id"], n=99)["lot"]["answers"], [])

    def test_answers_that_wait_are_not_replaced_by_another_work(self):
        lot = self.begin()["lot"]
        self.ended()
        self.lot("taken", id=lot["id"], n=1)
        asked = len(self.streamed())
        no = self.begin(409, asks=["four"])
        self.assertIn("What the helper brought for the book is not saved on its pages yet", no["error"])
        self.assertTrue(no["waits"])
        self.assertEqual((len(self.streamed()), self.state()["id"], len(self.state()["answers"])), (asked, lot["id"], 2), "nothing sent, nothing lost")
        # It goes only on the DM's word, and that of the right one.
        for more in ({}, {"lose": "yes"}, {"lose": True, "id": "another"}):
            self.assertEqual(self.lot("close", **{"id": lot["id"], **more})["lot"]["id"], lot["id"])
        self.assertIsNone(self.lot("close", id=lot["id"], lose=True)["lot"])
        self.assertNotEqual(self.begin(asks=["four"])["lot"]["id"], lot["id"])
        self.ended()
        self.lot("taken", id=self.state()["id"], n=1)
        self.begin()
        self.assertEqual(len(self.ended()["answers"]), 3, "with all of them taken the next one starts as ever")

    def test_one_at_work_is_not_closed(self):
        self.box.silent = True
        lot = self.begin()["lot"]
        self.assertEqual(self.lot("close", id=lot["id"], lose=True)["lot"]["how"], "works")

    def test_what_was_laid_down_is_counted_once_for_all_windows(self):
        lot = self.begin()["lot"]
        self.ended()
        came = {"things": 2, "unused": 1, "pages": ["cellar", "fire"]}
        self.lot("taken", id=lot["id"], n=1, **came)
        self.assertEqual(self.lot("taken", id=lot["id"], n=1, **came)["lot"]["laid"], {"things": 2, "unused": 1, "pages": 2}, "another window laid the same")
        self.lot("taken", id=lot["id"], n=2, things="9", unused=True, pages=[1, "cellar"])
        self.assertEqual(self.state()["laid"], {"things": 2, "unused": 1, "pages": 2})

    def test_it_waits_for_a_small_press_beside_it(self):
        other = object()
        def says(n, _b):
            if n == 0:
                spend._held[other] = 99.99
                threading.Timer(.8, spend._held.pop, (other, None)).start()
            return NOTES
        self.box.says = says
        self.begin()
        end = self.ended()
        self.assertEqual((end["how"], len(end["answers"]), end["trouble"]), ("done", 3, ""))

    def test_stop_while_it_waits_sends_and_costs_nothing(self):
        other = object()
        self.addCleanup(spend._held.pop, other, None)
        self.box.says = lambda *_: spend._held.update({other: 99.99}) or NOTES
        lot = self.begin()["lot"]
        end = time.time() + 5
        while self.state()["done"] < 1 and time.time() < end:
            time.sleep(.02)
        rows = len(spend.rows())
        self.lot("stop", id=lot["id"])
        end = self.ended()
        self.assertEqual((end["how"], end["mayBePaid"], len(self.streamed()), len(spend.rows())), ("stopped", False, 1, rows))

    def test_it_leaves_room_for_a_small_press(self):
        self.box.silent = True
        deal = self.lot("terms", **self.work())
        with mock.patch.dict(os.environ, {spend.EVENING_ENV: str(deal["cents"] + 1)}):
            self.begin()
            self.assertTrue(self.box.waits.wait(5))
            hold, no = spend.reserve(.01, .1)
            spend.settle(hold)
        self.assertIsNone(no, "it says that the DM can go on")

    def test_stop_between_two_questions_was_sent_to_nobody(self):
        line = connectors.Line()
        line.sock = object()          # of the question before
        line.ended = True
        got = connectors.generate_text("x", connectors.plan(HOLES, "text"), system="", max_tokens=10, temperature=.5, cap_id=HOLES, book="b", schema=lots.FORMS["notes"], line=line)
        self.assertEqual((got["ended"], got.get("notKnown"), got["error"]), (True, None, "Stopped."))
        self.assertEqual(self.streamed(), [])

    def test_the_terms_and_the_limits_hold(self):
        work = self.work()
        got = self.lot("start", 409, **work, agreed={"service": "anthropic", "model": "claude-opus-5-6", "cents": .0001})
        self.assertTrue(got["askAgain"])
        self.assertEqual(got["terms"]["questions"], 3)
        self.lot("start", 409, **work)
        with mock.patch.object(spend, "twice", lambda c, t: None if t else {"ok": False, "error": "dear", "askTwice": True, "cents": c}):
            dear = self.begin(409)
            self.assertTrue(dear["askTwice"])
        self.spent_before(99.99)
        self.assertEqual(self.begin(402)["ok"], False)
        self.assertEqual(self.streamed(), [])

    def test_the_switch_and_the_limit_are_asked_before_each_question(self):
        def off(n, _b):
            if n == 0:
                self.keys({"booksAway": False})
            return NOTES
        self.box.says = off
        self.begin()
        end = self.ended()
        self.assertEqual((end["how"], end["done"], len(end["answers"]), len(self.streamed())), ("failed", 1, 1, 1))
        self.assertIn("The rest was not sent", end["trouble"])
        self.thrown()
        self.switch()
        self.box.asked.clear()
        self.box.says = lambda n, _b: self.spent_before(100) or NOTES
        self.begin()
        end = self.ended()
        self.assertEqual((end["how"], end["done"], len(self.streamed())), ("failed", 1, 1))

    def test_an_answer_nobody_can_use_is_thrown_away(self):
        self.box.says = lambda n, _b: "Here are my notes: none" if n == 1 else NOTES
        self.begin()
        end = self.ended()
        self.assertEqual((end["how"], end["done"], len(end["answers"])), ("done", 3, 2), "one is an accident")
        self.assertEqual(end["lost"], 1, "and the DM is told")
        self.thrown()
        self.box.says = lambda *_: "no"
        self.box.asked.clear()
        self.begin()
        self.assertEqual((self.ended()["how"], len(self.streamed())), ("failed", 2), "two are not")
        for why in ("max_tokens", "schema_enforcement_failed", "refusal"):
            self.box.says, self.box.stops = (lambda *_: NOTES), why
            self.begin(asks=("one",))
            end = self.ended()
            self.assertEqual((end["how"], end["answers"]), ("failed", []), why)
            self.assertGreater(end["cents"], 0, "it was billed all the same")

    def test_a_stream_that_breaks(self):
        for how, says in (("off", "one"), ("error", "one")):
            self.box.breaks = how
            before = len(spend.rows())
            self.begin(asks=("one", "two"))
            end = self.ended()
            self.assertEqual((end["how"], end["answers"]), ("failed", []), how)
            self.assertEqual(len(self.streamed()), 1, "it is not asked on and on")
            self.assertGreater(len(spend.rows()), before, "it had begun, so it may be billed")
            self.box.asked.clear()

    def test_what_is_no_lot(self):
        good = self.work()
        for bad in ({"job": "npc_voice"}, {"job": []}, {"job": FILL}, {"book": []}, {"book": [{"scenes": [1]}]}, {"book": "x"}, {"asks": []}, {"asks": [{"prompt": ""}]}, {"asks": [{}] * 3}, {"system": None},
                    {"asks": [{"prompt": "x"}] * 61}, {"asks": [{"prompt": "x", "gaps": [{"text": "y", "scene": 40}]}]},
                    {"asks": [{"prompt": "x", "gaps": []}]}, {"asks": [{"prompt": "x", "gaps": [{"text": "y"}]}]}, {"asks": [{"prompt": "x", "gaps": [None]}]}):
            for do in ("terms", "start"):
                self.lot(do, 400, **{**good, **bad})
        self.lot("dance", 400)
        self.assertEqual(self.post("/api/llm", {"prompt": "x", "capability": HOLES, "provider": "anthropic"}).status, 400)
        self.assertEqual(self.streamed(), [])

    def test_it_ends_with_nothing_to_find(self):
        self.box.says = lambda *_: '{"notes": []}'
        self.begin()
        self.assertEqual(self.ended()["how"], "done")


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class WhoIsAsked(unittest.TestCase):
    def test_words_that_leave_are_asked_about_whether_paid_or_free(self):
        """onTerms() in app/core/providers.js, for all that is written and drawn."""
        here = {"service": "ollama", "label": "Ollama", "model": "m", "name": "m", "cents": 0, "paid": False}
        away, paid = {**here, "away": True}, {**here, "service": "openai", "label": "OpenAI", "cents": 2, "paid": True}
        # who does it now, what stood beside the button, always?, is the DM asked?
        cases = [(here, None, True, False), (here, here, False, False), (away, None, True, True), (away, None, False, True), (away, away, False, False), (away, away, True, True),
                 (away, here, False, True), (paid, paid, False, False), (paid, None, False, True), (paid, paid, True, True)]
        code = ("globalThis.localStorage = { getItem: () => null, setItem() {} }; globalThis.document = { addEventListener() {}, createElement: () => ({}), querySelector: () => null }; globalThis.addEventListener = () => {}; "
                "globalThis.window = globalThis; globalThis.location = { hash: '', origin: 'http://x' };"
                f"const p = await import({json.dumps((APP / 'core' / 'providers.js').as_uri())}); const out = [];"
                f"for (const [deal, shown, always] of {json.dumps(cases)}) {{ let said = null; let sent = 0; globalThis.confirm = (words) => {{ said = words; return false; }};"
                "globalThis.fetch = async () => ({ ok: true, json: async () => ({ available: true, willDo: { job: deal } }) });"
                "await p.onTerms('job', async () => { sent += 1; return { ok: true }; }, { shown, always, words: 'The bell rang.' }); out.push([said, sent, p.writerName(deal)]); }"
                "console.log(JSON.stringify(out));")
        got = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-1500:])
        for case, (said, sent, who) in zip(cases, json.loads(got.stdout)):
            self.assertEqual((bool(said), sent), (case[3], int(not case[3])), case)
            self.assertEqual(who, "the model on this computer" if case[0] is here else "Ollama (m), on another computer" if case[0] is away else "OpenAI (m)")
            if said:
                self.assertIn(f"These words go to {who}:\n\nThe bell rang.\n\n{'It is free.' if case[0] is away else 'It costs: about 2 cents.'}", said)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Reading(unittest.TestCase):
    def js(self, body):
        fake = "globalThis.localStorage = { getItem: () => null, setItem() {} }; globalThis.document = { addEventListener() {}, createElement: () => ({}), querySelector: () => null }; globalThis.addEventListener = () => {}; globalThis.window = globalThis; globalThis.location = { hash: '', origin: 'http://x' };"
        at = lambda f: json.dumps((APP / "core" / f).as_uri())
        code = (f"{fake} const w = await import({at('book-works.js')}); const s = await import({at('screen.js')}); const f = await import({at('fit.js')}); const t = await import({at('scene-things.js')});"
                f"const pages = {json.dumps(BELL)}; const scenes = pages.slice(1); console.log(JSON.stringify((() => {{ {body} }})()));")
        got = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-1500:])
        return json.loads(got.stdout.splitlines()[-1])

    def test_the_book_is_the_same_whatever_the_dm_settled(self):
        got = self.js("""const a = w.holesWork(scenes, { name: 'The Salt Bell' }); const g = s.openGaps(scenes[0])[0];
          const b = w.holesWork([s.keepLine(scenes[0], { ...g, text: 'The tide takes it.' }), ...scenes.slice(1)], { name: 'The Salt Bell' });
          return { a, same: JSON.stringify([a.book, a.system]) === JSON.stringify([b.book, b.system]), told: b.asks.every((x) => x.prompt.includes('The tide takes it.')), none: w.holesWork([{ id: 'x', parts: [] }]) };""")
        self.assertTrue(got["same"] and got["told"])
        self.assertIsNone(got["none"])
        self.assertEqual([len(c["scenes"]) for c in got["a"]["book"]], [3, 1])
        self.assertTrue(got["a"]["book"][1]["scenes"][0].startswith("[s4] The Marsh Road\n"))
        self.assertNotIn("](", json.dumps(got["a"]["book"]))
        self.assertEqual([x["about"]["kind"] for x in got["a"]["asks"]], ["hole-who", "hole-door", "hole-thread"])

    def test_a_note_stands_on_a_scene_the_app_numbered(self):
        got = self.js("""const say = (scene, note) => ({ scene, note }); const ids = scenes.map((p) => ({ id: p.id }));
          const by = w.holesFound({ about: { kind: 'hole-who' }, said: { notes: [say('s2', 'Nobody says who [s1] keeps the salt.'), say('[S3]', 'The fire has no name for its keeper.'), say('s9', 'Not a scene at all.'), say('cellar', 'By its id, which it was not given.'),
            say('s0', 'There is no such one.'), say('s2', 'A DC 29 check is missing here.'), say(2, 'No string.'), null] } }, ids, scenes);
          let p = s.putNoticed(scenes[1], by.get('cellar'), { rung: 'Deep' }); p = s.putNoticed(p, by.get('cellar')); const id = p.noticed[0].id;
          const gapsBefore = s.openGaps(p).length, kept = s.keepNoticed(p, id), again = s.putNoticed(kept, by.get('cellar')); const gap = s.openGaps(kept).find((g) => g.id === id);
          return { by: [...by], n: p.noticed.length, more: s.openGaps(kept).length - gapsBefore, waits: [s.noticedWaits(p).length, s.noticedWaits(kept).length, s.noticedWaits(again).length], gap, offer: s.offerFor(gap),
            filled: s.openGaps(s.keepLine(kept, { ...gap, text: 'Old Bram keeps it.' })).some((g) => g.id === id), gone: s.dropNoticed(p, id).noticed, odd: s.noticedOf({ noticed: [null, 1, { id: 'a', kind: 'constructor', text: 'x' }] }) };""")
        self.assertEqual([[k, [x["text"] for x in v]] for k, v in got["by"]], [["cellar", ["Nobody says who keeps the salt."]], ["fire", ["The fire has no name for its keeper."]]])
        self.assertEqual((got["n"], got["more"], got["waits"], got["gap"]["tab"], got["filled"], got["gone"], got["odd"]), (1, 1, [1, 0, 0], "talk", False, [], []))
        self.assertNotRegex(got["offer"], r"[{}]")

    def test_the_gaps_of_a_chapter(self):
        got = self.js("""const mine = scenes.slice(0, 3); const work = w.chapterWork(mine, { level: 1, name: 'The Bell Tower' }); const open = w.openIn(mine);
          const by = w.chapterLines({ about: work.asks[0].gaps.map((g) => g.about), said: { lines: [{ gap: 1, text: 'The tide takes it.' }, { gap: 1, text: 'A second for the same.' }, { gap: 2, text: 'A DC 28 check stops them.' }, { gap: 99, text: 'For no gap at all.' }] } }, mine, 1);
          return { n: open.length, asked: work.asks[0].gaps.map((g) => mine[g.scene].id === g.about.page && g.text.startsWith(`In [s${g.scene + 1}] `)), first: work.asks[0].gaps[0].about, by: [...by], none: w.chapterWork(mine.map((p) => s.openGaps(p).reduce((q, g) => s.skipGap(q, g.id), p))) };""")
        self.assertEqual(got["asked"], [True] * got["n"])
        self.assertEqual(got["by"], [[got["first"]["page"], [{"id": got["first"]["gap"], "text": "The tide takes it."}]]])
        self.assertIsNone(got["none"])

    def test_the_app_counts_what_is_fair(self):
        got = self.js("""const thug = { cr: 0.5 }, boss = { cr: 2 };
          const go = (foes, levels) => f.fitFight(foes.map(([id, stat, count]) => ({ id, name: id, stat, count })), levels);
          const many = go([['thug', thug, 12], ['boss', boss, 1]], [1, 1, 1, 1]); const few = go([['rat', thug, 2]], [3, 3, 3, 3]);
          return { many, few, one: go([['boss', boss, 1]], [1]), nobody: go([['thug', thug, 3]], []), again: go(Object.entries(few.counts).map(([id, n]) => [id, thug, n]), [3, 3, 3, 3]),
            words: f.fitWords(many), ask: f.fitAsk({ name: 'x' }, 'words', many), wrong: ['Three of them fled.', 'Only 2 are left.', 'Half the band is out.', 'Most of the band is out at sea.'].map((x) => Boolean(f.fitWrong(x))),
            kept: s.withCounts(s.setCounts(scenes[1], { ogre: 0, 'goblin-warrior': 2, x: 'many' }), s.sceneOf(scenes[1]).foes).map((x) => [x.id, x.count]) };""")
        self.assertLess(got["many"]["counts"]["thug"], 12)
        self.assertEqual(got["many"]["counts"]["boss"], 1, "nobody the scene names is taken out")
        self.assertGreater(got["few"]["counts"]["rat"], 2)
        self.assertEqual(got["few"]["now"]["word"], "Moderate")
        self.assertEqual((got["one"], got["nobody"], got["again"]), (None, None, None))
        self.assertNotRegex(got["ask"]["prompt"], r"\d")
        self.assertEqual(got["wrong"], [True, True, True, False])
        self.assertEqual(got["kept"][:2], [["goblin-warrior", 2], ["ogre", 0]])

    def test_a_hard_fight_is_never_made_an_easy_one(self):
        got = self.js("""const go = (stat, count, levels) => f.fitFight([{ id: 'a', name: 'Ogre', stat, count }], levels); const out = [];
          for (const cr of [0.25, 0.5, 1, 2, 3, 4, 5, 6, 8]) for (const level of [1, 2, 3, 4, 5, 7, 9]) for (const heroes of [3, 4, 5]) for (let n = 1; n <= 12; n += 1) {
            const fit = go({ cr }, n, Array(heroes).fill(level)); if (fit && fit.was.word !== 'Low') out.push([fit.now.word, fit.counts.a < n, f.fitWords(fit)]); }
          return { out, two: go({ cr: 2 }, 2, [3, 3, 3]), more: go({ cr: 2 }, 6, [3, 3, 3]) };""")
        self.assertGreater(len(got["out"]), 100)
        self.assertEqual([x for x in got["out"] if x[0] == "Low" or not x[1]], [])
        self.assertIsNone(got["two"], "two is too hard and one is too easy: there is nothing to offer")
        self.assertEqual((got["more"]["counts"], got["more"]["now"]["word"]), ({"a": 2}, "High"), "less hard is still an offer")
        self.assertEqual([w for _x, _y, w in got["out"] if "fewer than one" in w and "1 instead" not in w], [])

    def test_new_notes_push_out_none_that_is_kept(self):
        got = self.js("""const note = (i) => ({ kind: 'hole-who', text: `Nobody says who number ${'abcdefghijklmnopqrstuvwxyz'[i]} is.` });
          let p = s.putNoticed(scenes[1], [note(0)]); p = s.keepNoticed(p, p.noticed[0].id);
          p = s.putNoticed(p, Array.from({ length: 25 }, (_, i) => note(i + 1)));
          return { kept: p.noticed.filter((x) => x.kept).map((x) => x.text), open: s.openGaps(p).some((g) => g.kind === 'hole-who'), waits: s.noticedWaits(p).length };""")
        self.assertEqual(got, {"kept": ["Nobody says who number a is."], "open": True, "waits": 20})

    def test_a_draft_in_the_form_or_as_lines(self):
        got = self.js("""const g = s.openGaps(scenes[1]); return [s.readDraft('{"lines": [{"gap": 1, "text": "They want the salt."}], "opens": "combat"}', g), s.readDraft('{"lines": [', g), s.readDraft('1. They want the salt.\\nOPENS: talk', g)];""")
        self.assertEqual([(len(x["drafts"]), x["opens"]) for x in got], [(1, "combat"), (0, None), (1, "talk")])


class NoPlayer(unittest.TestCase):
    def test_a_page_goes_out_without_any_of_it(self):
        seat = {"id": "p", "role": "player", "characterIds": ["kim"]}
        got = table.redact_page({**BELL[1], "shown": True, "noticed": [{"id": "h", "kind": "hole-who", "text": "SECRET", "kept": True}], "drafts": [{"id": "d", "text": "SECRET"}],
                                 "run": {"counts": {"ogre": 1}, "lines": [{"id": "h", "text": "SECRET"}]}, "parts": [{"id": "a", "who": "party", "text": "Open."}]}, seat)
        self.assertIn("Open.", json.dumps(got))
        self.assertNotIn("SECRET", json.dumps(got))
        self.assertFalse({"noticed", "drafts", "run"} & set(got))


class OnTheDesk(Books, Card):
    """In a browser, with a key and the switch on, on the real server."""

    def away(self, **kw):
        self.give("anthropic")
        self.switch()
        return self.helper(**kw)

    def start(self, page):
        page.wait_for_selector("[data-keep='helper:long:start']:enabled")
        page.click("[data-keep='helper:long:start']")

    def test_the_switch_says_what_it_means(self):
        self.give("anthropic")
        page = self.open("settings", role="dm")
        card = "[data-card='helpers']"
        page.wait_for_selector("[data-act='books-away']")
        self.shows(page, "Your books stay on this computer.", card)
        for said in ("leave this computer and go to that company", "for up to 30 days", "Many books may not be passed on. Whether you may is for you to know."):
            self.assertIn(said, page.inner_text(card))
        self.assertEqual(page.get_attribute("[data-act='books-away']", "aria-checked"), "false")
        page.click("[data-act='books-away']")
        self.until(page, "() => document.querySelector(\"[data-act='books-away']\").getAttribute('aria-checked') === 'true'")
        self.assertIs(self.on_disk()[connectors.JOBS]["booksAway"], True)
        self.assertNotIn("Your books stay on this computer.", page.inner_text(card))
        self.assertEqual(page.crashed, [])

    def test_a_scene_is_filled_by_a_service_only_with_the_switch(self):
        page = self.helper()
        self.assertNotIn("fill", self.offers(page))
        self.switch()
        page.reload()
        page.wait_for_selector("[data-offer='fill'] .helper-do:enabled")
        self.assertRegex(page.inner_text("[data-offer='fill']"), r"Steady, .*cents?\. Sends only this scene of your book")
        self.box.text = json.dumps({"lines": [{"gap": 1, "text": "The tide takes them to the stair."}], "opens": "out"})
        page.click("[data-keep='helper:do:fill']")
        self.came(lambda: [d["text"] for d in self.disk("pages", "ch1").get("drafts", [])], ["The tide takes them to the stair."])
        b, = self.sent()
        self.assertEqual(b["output_config"]["format"]["schema"], lots.FORMS["scene"])
        self.assertIn("A rope hangs down", b["messages"][0]["content"])
        self.assertEqual(page.crashed, [])

    def test_a_chapter_goes_on_while_the_dm_is_elsewhere(self):
        self.box.silent = True
        self.box.says = lambda _n, b: json.dumps({"lines": [{"gap": i, "text": f"The tide takes thing {'abcdef'[i - 1]}."} for i in range(1, 7)]})
        page = self.away(tab="Campaign")
        page.click("[data-keep='scr:draft:chapter']")
        page.wait_for_selector("[data-keep='helper:long:start']:enabled")
        card = page.inner_text(".helper-long")
        self.assertRegex(card, r"Steady, \d+ questions?\. (About|Less)")
        self.assertIn("This chapter of your book leaves this computer and goes to Anthropic", card)
        self.assertIn("read whole", card)
        self.assertEqual(self.streamed(), [], "nothing is sent before Start")
        self.start(page)
        page.wait_for_selector(".helper [data-keep='helper:long:stop']")
        self.assertIn("filling The Bell Tower: question 1 of", page.inner_text(".helper"))
        page.evaluate("() => { location.hash = '#settings'; }")
        page.wait_for_selector("[data-card='helpers']")
        self.box.silent = False
        self.ended()
        waiting = lambda: sum(len(self.disk("pages", p).get("drafts", [])) for p in ("ch1", "cellar", "fire"))
        self.came(lambda: waiting() > 3, True)
        self.assertEqual(self.disk("pages", "ch2").get("drafts", []), [], "another chapter")
        self.assertNotIn("lines", self.disk("pages", "ch1").get("run", {}), "none is kept by itself")
        self.came(lambda: lots.state()["lot"]["answers"], [])
        self.assertEqual(page.crashed, [])

    def test_the_book_is_read_for_holes_and_a_note_is_kept(self):
        kinds = iter(("The keeper of the salt has no name.", "The hatch in the floor leads nowhere.", "Nobody says what became of the first bell."))
        self.box.says = lambda *_: json.dumps({"notes": [{"scene": "s2", "note": next(kinds)}, {"scene": "s77", "note": "Not a scene."}]})
        page = self.away(scene="cellar", tab="Campaign")
        page.click("[data-keep='scr:draft:holes']")
        self.start(page)
        self.came(lambda: [x["kind"] for x in self.disk("pages", "cellar").get("noticed", [])], ["hole-who", "hole-door", "hole-thread"])
        self.shows(page, "3 notes wait for you, in 1 scene.", ".helper")
        self.tab(page, "Talk")
        page.wait_for_selector("[data-noticed='hole-who']")
        self.assertIn("The keeper of the salt has no name.", page.inner_text("main"))
        page.locator("[data-noticed='hole-who'] [data-keep^='draft:keep']").click()
        page.wait_for_selector("[data-gap='hole-who']")
        self.assertEqual([x.get("kept") for x in self.disk("pages", "cellar")["noticed"]], [True, None, None])
        self.tab(page, "Out")
        self.assertEqual(page.locator("[data-noticed]").count(), 2)
        page.locator("[data-noticed='hole-door']").get_by_role("button", name="Throw away").click()
        self.came(lambda: len(self.disk("pages", "cellar")["noticed"]), 2)
        self.assertEqual(page.crashed, [])

    def holes(self, page):
        page.click("[data-keep='scr:draft:holes']")
        self.start(page)

    def test_a_page_that_cannot_be_read_for_a_moment_loses_nothing(self):
        self.box.says = lambda n, _b: NOTES if n == 0 else '{"notes": []}'
        page = self.away(tab="Campaign")
        down = [True]
        page.route("**/api/pages/cellar", lambda r: r.fulfill(status=503, json={"error": "x"}) if down[0] else r.continue_())
        self.holes(page)
        self.shows(page, "cannot be saved just now", ".helper")
        self.assertEqual(len(self.state()["answers"]), 3)
        self.assertNotIn("found nothing missing", page.inner_text(".helper"))
        down[0] = False
        self.came(lambda: [x["text"] for x in self.disk("pages", "cellar").get("noticed", [])], ["Nobody says who keeps the salt."])
        self.shows(page, "The helper is done with The Salt Bell. 1 note waits for you, in 1 scene.", ".helper")

    def test_what_waits_for_a_campaign_put_away_is_kept_or_thrown_away_knowingly(self):
        self.box.silent = True
        self.box.says = lambda *_: NOTES
        page = self.away(tab="Campaign")
        self.holes(page)
        page.wait_for_selector(".helper [data-keep='helper:long:stop']")
        self.assertEqual(self.post("/api/campaign", {"do": "away", "id": "c"}).status, 200)
        self.keep("campaigns", {"id": "d", "name": "Ash on the Water", "day": 1, "active": True, "regions": [], "factions": [], "clocks": [], "lore": []})
        self.box.silent = False
        self.ended()
        page.reload()
        self.shows(page, "The Drowned Bell is put away. What came for it waits until you take it out again.", ".helper")
        page.click("[data-keep='helper:long:save']")
        page.click("[data-keep='helper:long:lose']")
        self.shows(page, "3 answers for The Salt Bell would be gone for good. The work cost", ".helper")
        page.click("[data-keep='helper:long:hold']")
        self.shows(page, "is put away. What came for it waits", ".helper")
        self.assertEqual(len(self.state()["answers"]), 3)
        page.click("[data-keep='helper:long:lose']")
        page.click("[data-keep='helper:long:lost']")
        self.came(self.state, None)
        self.until(page, "() => !document.querySelector(\"[data-keep='helper:long:lose'], [data-keep='helper:long:lost']\")")
        self.assertEqual(page.crashed, [])

    def test_what_came_for_a_campaign_that_was_deleted_holds_up_nothing(self):
        self.box.silent = True
        self.box.says = lambda *_: NOTES
        page = self.away(tab="Campaign")
        self.holes(page)
        page.wait_for_selector(".helper [data-keep='helper:long:stop']")
        self.assertEqual(self.post("/api/campaign", {"do": "away", "id": "c"}).status, 200)
        held = self.get("/api/campaign?id=c").body
        self.assertEqual(self.post("/api/campaign", {"do": "filed", "id": "c", "mark": held["mark"]}).status, 200)
        gone = self.post("/api/campaign", {"do": "delete", "id": "c", "name": "The Drowned Bell"})
        self.assertEqual(gone.status, 200, gone.body)
        self.assertFalse((self.sandbox.data / "pages" / "cellar.json").exists())
        self.box.silent = False
        self.ended()
        page.reload()
        self.came(lambda: self.state()["answers"], [])
        self.assertEqual(page.locator("[data-keep='helper:long:lose']").count(), 0)
        self.begin()
        self.assertEqual(page.crashed, [])

    def test_what_could_not_be_saved_is_still_told_when_the_work_ends(self):
        go = threading.Event()
        self.addCleanup(go.set)

        def says(n, _b):
            if n == 2:
                go.wait(20)
            return NOTES if n == 0 else '{"notes": []}'
        self.box.says = says
        page = self.away(tab="Campaign")
        page.route("**/api/pages/cellar", lambda r: r.fulfill(status=503, json={"error": "x"}))
        self.holes(page)
        # It was tried, and failed, while the third question was still out: that much was told already.
        self.until(page, "async () => { const m = await import('/modes/dm/lots.js'); return m.lotAtWork()?.answers?.length === 2; }")
        self.shows(page, "question 3 of 3", ".helper")
        go.set()
        self.shows(page, "cannot be saved just now", ".helper")
        self.assertEqual(page.crashed, [])

    def test_an_answer_thrown_away_is_not_nothing_missing(self):
        self.box.says = lambda n, _b: "no" if n == 0 else '{"notes": []}'
        page = self.away(tab="Campaign")
        self.holes(page)
        self.shows(page, "But 1 of its 3 questions brought nothing that could be used.", ".helper")
        self.assertIn("The rest found nothing missing.", page.inner_text(".helper"))
        self.assertNotIn("It found nothing missing.", page.inner_text(".helper"))
        page.click("[data-keep='helper:long:close']")
        # Notes came, and none stood on a scene there is.
        self.box.says = lambda *_: json.dumps({"notes": [{"scene": "s77", "note": "Not a scene at all."}]})
        self.box.asked.clear()
        self.holes(page)
        self.shows(page, "Nothing came of it that could be used.", ".helper")

    def test_the_end_counts_what_was_laid_before_a_reload(self):
        go = threading.Event()
        self.addCleanup(go.set)
        def says(n, _b):
            if n == 2:
                go.wait(20)
            return NOTES if n == 0 else '{"notes": []}'
        self.box.says = says
        page = self.away(tab="Campaign")
        self.holes(page)
        self.came(lambda: len(self.disk("pages", "cellar").get("noticed", [])), 1)
        self.came(lambda: lots._now.gone, 2)
        page.reload()
        page.wait_for_selector(".helper [data-keep='helper:long:stop']")
        go.set()
        self.shows(page, "1 note waits for you, in 1 scene.", ".helper")

    def test_this_computers_model_counts_on_campaign_too(self):
        page = self.away(tab="Campaign")
        # The scene that was picked is saved, and Campaign has gone to it. Opened anew before that, it stands at the world.
        page.wait_for_selector("[data-keep='scr:fill:scene']")
        self.local(page, json.dumps({"lines": [{"gap": 1, "text": "The tide takes them to the stair."}], "opens": "out"}), mixed=True)
        # An Ollama runs, and nobody was chosen, so a service with a key comes first.
        def said(r):
            got = self.get(r.request.url.split(str(self.port))[1]).body
            got["providers"]["ollama"]["configured"] = True
            if "rung=here" in r.request.url:
                got["willDo"].update({c["id"]: HERE for c in got["capabilities"] if c["kind"] == "llm"})
            r.fulfill(json=got)
        page.route("**/api/providers*", said)
        page.reload()
        self.tab(page, "Campaign")
        page.wait_for_selector("[data-keep='scr:draft:scene']:enabled")
        self.assertIn("Anthropic", page.inner_text("[data-keep='scr:draft:scene']"))
        page.click("[data-keep='helper:here']")
        self.until(page, "() => !/Anthropic/.test(document.querySelector(\"[data-keep='scr:draft:scene']\").textContent)")
        self.assertNotIn("goes to Anthropic", page.inner_text("main"))
        page.click("[data-keep='scr:draft:scene']")
        self.came(lambda: len(self.disk("pages", "ch1").get("drafts", [])), 1)
        self.assertEqual((self.asked[0]["rung"], self.asked[0]["agreed"]["service"]), ("here", "ollama"))
        self.assertEqual((self.sent(), page.evaluate("window.asks || []")), ([], []))
        self.assertEqual(page.crashed, [])

    def test_the_card_says_that_kept_lines_go_along(self):
        page = self.away(tab="Campaign")
        page.click("[data-keep='scr:draft:holes']")
        page.wait_for_selector("[data-keep='helper:long:start']:enabled")
        self.assertIn("Every scene of the book leaves this computer", page.inner_text(".helper-long"))
        page.click("[data-keep='helper:long:no']")
        page.click("[data-keep='scr:fill:scene']")
        self.came(lambda: bool(self.disk("pages", "ch1").get("run", {}).get("lines")), True)
        page.click("[data-keep='scr:draft:holes']")
        page.wait_for_selector("[data-keep='helper:long:start']:enabled")
        self.assertIn("Every scene of the book, with the lines you kept in them, your own too, leaves this computer", page.inner_text(".helper-long"))
        self.assertEqual(self.streamed(), [])

    def test_stop_from_the_card(self):
        self.box.silent = True
        page = self.away(tab="Campaign")
        page.click("[data-keep='scr:draft:holes']")
        self.start(page)
        page.click(".helper [data-keep='helper:long:stop']")
        self.shows(page, "The last question was already sent and may be paid for.", ".helper")
        self.assertEqual(lots._now.how, "stopped")
        page.click("[data-keep='helper:long:close']")
        self.assertEqual(page.locator("[data-keep='helper:long:close']").count(), 0)

    def test_a_fight_is_fitted_by_the_apps_own_numbers(self):
        self.box.text = "Seven of them left for the coast."
        page = self.away(scene="cellar", tab="Combat")
        page.wait_for_selector("[data-offer='fit'] .helper-do:enabled")
        before = page.inner_text("[aria-label='Foes of this scene']")
        page.click("[data-keep='helper:do:fit']")
        self.shows(page, "It said a number of its own", ".helper")
        self.assertEqual(page.locator(".helper-draft").count(), 0)
        self.box.text = "Most of them are out on the marsh, looking for the captain."
        page.click("[data-keep='helper:do:fit']")
        page.wait_for_selector(".helper-draft")
        self.assertIn("instead of", page.inner_text(".helper-draft"))
        self.assertNotIn("counts", self.disk("pages", "cellar").get("run", {}))
        page.locator(".helper-draft").get_by_role("button", name="Keep").click()
        self.came(lambda: bool(self.disk("pages", "cellar").get("run", {}).get("counts")), True)
        kept = self.disk("pages", "cellar")["run"]
        self.assertEqual([(x["text"], x["by"]) for x in kept["lines"]], [(self.box.text, "ai")])
        self.until(page, "(was) => document.querySelector(\"[aria-label='Foes of this scene']\").innerText !== was", before)
        self.assertEqual(page.crashed, [])


# The card's own tests are test_helper_card's.
for _name in [n for n in dir(Card) if n.startswith("test_") and n not in vars(OnTheDesk)]:
    setattr(OnTheDesk, _name, None)
del Bell, Card, Rungs


if __name__ == "__main__":
    unittest.main()
