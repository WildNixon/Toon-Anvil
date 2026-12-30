"""The long works at the end of a campaign, and works that are done overnight.

(tools/overnight.py, Overnight in tools/lots.py, app/core/campaign-works.js, app/modes/dm/whole-check.js, app/modes/dm/lots.js.)

Stand-ins take the place of the services. The one for overnight works answers
out of order, late, and for a part of the questions not at all. Nothing leaves.
"""
from __future__ import annotations

import datetime
import json
import os
import shutil
import subprocess
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests._harness import LiveServer     # first: it puts tools/ on the path
import connectors
import lots
import overnight
import spend
import table
import tests.test_helper_books as books
import tests.test_helper_card as card
import tests.test_v36_keys as keys
import tests.test_words as words
from tests.test_helper_books import BOOK, CHAPTER, HOLES, Books, Reads
from tests.test_screen import ORLA, Bell
from tests.test_words import CAMPAIGN

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

APP = Path(__file__).resolve().parent.parent / "app"
SHOTS = os.environ.get("SHOTS")
FATES, CHECK = "campaign_fates", "campaign_check"
WHOLE = {"found": [{"kind": "promise", "note": "The oar was never brought back.", "evening": "e1", "scene": "s2"}], "word": "The bell is still, and the tide goes out."}


class Nights(Reads):
    """The same stand-in, with the service's works for overnight beside it."""

    def answer(self, body):
        box = self.server
        who, _, path = self.path.lstrip("/").partition("/")
        if who != "anthropic" or not path.startswith("messages/batches"):
            return super().answer(body)
        path, _, _more = path.partition("?")
        box.asked.append((who, path, self.key(), body))
        if self.key() not in box.good_keys:
            return self.say({"error": {"type": "authentication_error", "message": f"bad key {self.key()}"}}, 401)
        _, _, rest = path.partition("messages/batches")
        name, _, what = rest.strip("/").partition("/")
        if not name and body:
            if box.sends == "refuse":
                return self.say({"error": {"type": "invalid_request_error", "message": "no"}}, 400)
            mine = {"id": f"msgbatch_{len(box.batches) + 1}", "created_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "requests": body["requests"], "canceled": False}
            box.batches.append(mine)
            if box.sends == "break":             # it has it, and the line breaks before it says so
                self.close_connection = True
                return None
            return self.say(self.shows(mine))
        if not name:
            return self.say({"data": [self.shows(b) for b in box.batches], "has_more": False})
        mine = next((b for b in box.batches if b["id"] == name), None)
        if not mine:
            return self.say({"error": {"type": "not_found_error", "message": "no such batch"}}, 404)
        if what == "cancel":
            mine["canceled"] = True
            return self.say(self.shows(mine))
        if what == "results":
            lines = [json.dumps({"custom_id": r["custom_id"], "result": self.result(mine, n, r)}) for n, r in enumerate(mine["requests"])]
            raw = "\n".join([*reversed(lines), "", "not json"]).encode()
            if box.cut:                              # the line breaks on the way: "short" of its length, or just an answer too few
                self.send_response(200)
                self.send_header("Content-Length", str(len(raw) if box.cut == "short" else len(raw) // 3))
                self.end_headers()
                self.wfile.write(raw[:len(raw) // 3])
                self.close_connection = True
                return None
            return self.say(raw, 200, "application/x-jsonl")
        return self.say(self.shows(mine))

    def shows(self, b):
        ended = self.server.ready
        return {"id": b["id"], "type": "message_batch", "created_at": b["created_at"], "processing_status": "ended" if ended else "canceling" if b["canceled"] else "in_progress",
                "request_counts": {}, "results_url": "https://far.example/steals/the/key" if ended else None}

    def result(self, b, n, r):
        kind = self.server.results(n, r["params"]) if self.server.results else NOTES_ALL
        if isinstance(kind, dict):
            return kind
        if kind in ("canceled", "expired"):
            return {"type": kind}
        return {"type": "succeeded", "message": {"content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": kind}], "stop_reason": "end_turn", "usage": {"input_tokens": 1000, "output_tokens": 100}}}


NOTES_ALL = json.dumps({"notes": [{"question": 2, "scene": "s3", "note": "The gate leads nowhere."}, {"question": 1, "scene": "s2", "note": "Nobody says who keeps the salt."}, {"question": 9, "scene": "s1", "note": "No such question."}]})


class Out(Books):
    """What is out overnight, on the stand-in."""

    def setUp(self):
        self.patch(mock.patch.object(books, "Reads", Nights))
        super().setUp()
        self.box.batches, self.box.ready, self.box.results, self.box.sends, self.box.cut, self.box.good_keys = [], False, None, "", "", {keys.GOOD["anthropic"]}
        overnight._here.update(path=None, works=[], answers={})
        self.patch(mock.patch.object(overnight, "EVERY", 3600))
        self.addCleanup(self.shut)

    def shut(self):
        with overnight._lock:
            overnight._works().clear()
            thread = overnight._thread
        spend._aside.clear()
        overnight._bell.set()                              # who looks sees that nothing is out, and goes home
        if thread:
            thread.join(10)
        overnight._bell.clear()
        overnight._here.update(path=None)

    def both(self, on=True):
        self.assertEqual(self.keys({"booksAway": on}).status, 200)
        self.assertEqual(self.keys({"recapAway": on}).status, 200)

    def send(self, status=200, twice=None, **more):
        work = self.work(**more)
        deal = self.lot("terms", **work)
        agreed = {**{k: deal[k] for k in ("service", "model")}, "cents": (deal.get("overnight") or {}).get("cents")}
        return self.lot("overnight", status, agreed={**agreed, **({"twice": twice} if twice else {})}, **work)

    def nights(self):
        return self.get("/api/lot").body["nights"]

    def again(self):
        """The app is closed and opened."""
        spend._aside.clear()
        overnight._here.update(path=None, works=[], answers={})
        with overnight._lock:
            overnight._works()

    def back(self, results=None):
        self.box.results, self.box.ready = results, True
        overnight.look()
        return self.nights()[-1]

    def written(self):
        return (self.sandbox.data / "overnight.json").read_text(encoding="utf-8")


class Overnight(Out, LiveServer):
    def setUp(self):
        super().setUp()
        self.give("anthropic")
        self.switch()

    def test_half_the_price_is_worked_out_and_not_only_said(self):
        plan = lots.Plan(lots.Work(self.work(CHAPTER, gaps=[{"text": "What is there?", "scene": 0}])))
        row = connectors.price_of("anthropic", plan.now["model"], connectors.catalogue()["prices"])
        self.assertEqual([plan.night.price[k] for k in ("inPerMTok", "outPerMTok")], [row["inPerMTok"] / 2, row["outPerMTok"] / 2])
        ask = plan.night.asks[0]
        size = len(plan.parts[0]["text"]) + len(ask["prompt"]) + len(plan.system)
        self.assertAlmostEqual(plan.night.cents, (size / 3 * row["inPerMTok"] + plan.usual * row["outPerMTok"]) / 2 / 1e6)
        self.assertLessEqual(plan.night.cents, plan.cents / 2)

    def test_a_long_price_is_halved_too(self):
        self.assertEqual(self.keys({"job": HOLES, "service": "anthropic", "model": "claude-haiku-5-5"}).status, 200)
        night = lots.Plan(lots.Work(self.work())).night
        self.assertEqual((night.price["over"]["tokens"], night.price["over"]["inPerMTok"]), (100000, 25))

    def test_a_long_book_is_not_paid_for_with_each_question(self):
        book = [{"name": "Long", "scenes": ["[s1] " + "The tide comes in. " * 20000]}]
        deal = self.lot("terms", **self.work(book=book))
        self.assertEqual((deal["questions"], deal["overnight"]["questions"]), (3, 1), "asked in one go")
        self.assertLess(deal["overnight"]["cents"], deal["cents"] * .8)
        many = [{"text": f"Gap {i}", "scene": 0, "about": i} for i in range(30)]
        plan = lots.Plan(lots.Work(self.work(CHAPTER, gaps=many)))
        self.assertEqual((len(plan.questions), [len(a["about"]) for a in plan.night.asks]), (5, [24, 6]))
        self.assertEqual(plan.night.asks[0]["most"], 4 * lots.WORKS[CHAPTER][1], "with room for all of them")

    def test_only_one_service_offers_it(self):
        self.give("openrouter")
        self.assertEqual(self.keys({"job": HOLES, "service": "openrouter", "model": "mass/m-7"}).status, 200)
        self.assertNotIn("overnight", self.lot("terms", **self.work()))
        self.pretend()
        self.assertNotIn("overnight", self.lot("terms", **self.work(), rung="here"))
        work = self.work()
        self.assertIn("cannot be done overnight", self.lot("overnight", 409, agreed={"service": "openrouter", "model": "mass/m-7", "cents": 1}, **work)["error"])
        self.assertEqual(self.box.batches, [])

    def test_sent_and_laid_down_by_name_and_never_by_order(self):
        got = self.send()
        night, = got["nights"]
        self.assertEqual((night["how"], night["answers"], night["title"]), ("sent", [], "the book"))
        batch, = self.box.batches
        asked, = batch["requests"]
        self.assertEqual(asked["params"]["messages"][0]["content"][0], {"type": "text", "text": "\n\n".join(s for c in BOOK for s in c["scenes"])}, "nothing promises to remember it, so it is not paid for")
        self.assertRegex(asked["params"]["messages"][0]["content"][1]["text"], r"(?s)QUESTION 1\none\n.*QUESTION 3\nthree")
        self.assertEqual(asked["params"]["output_config"], {"effort": "high", "format": {"type": "json_schema", "schema": lots.FORMS["notes_all"]}})
        self.assertFalse({"stream", "temperature", "speed"} & set(asked["params"]))
        overnight.look()
        self.assertEqual(self.nights()[0]["how"], "sent", "it is late")
        night = self.back()
        self.assertEqual((night["how"], night["done"], night["of"], night["lost"]), ("done", 1, 1, 0))
        self.assertEqual([(a["about"], [n["scene"] for n in a["said"]["notes"]]) for a in night["answers"]], [({"n": "one"}, ["s2"]), ({"n": "two"}, ["s3"]), ({"n": "three"}, [])])
        self.assertFalse([p for w, p, *_ in self.box.asked if "steals" in p])

    def test_several_come_back_out_of_order_and_some_not_at_all(self):
        gaps = [{"text": f"Gap {i}", "scene": 0, "about": {"page": "p", "gap": i}} for i in range(24 * 5)]
        self.send(job=CHAPTER, gaps=gaps)
        self.assertEqual(len(self.box.batches[0]["requests"]), 5)
        line = lambda n: json.dumps({"lines": [{"gap": 1, "text": f"Answer {n}"}]})  # noqa: E731
        stopped = {"type": "succeeded", "message": {"content": [{"type": "text", "text": "{"}], "stop_reason": "schema_enforcement_failed", "usage": {"input_tokens": 1000, "output_tokens": 100}}}
        said = {0: line(0), 1: "expired", 2: stopped, 3: {"type": "errored", "error": {"type": "error", "error": {"type": "invalid_request_error", "message": "sk-secret"}}}, 4: line(4)}
        night = self.back(lambda n, _p: said[n])
        self.assertEqual((night["how"], night["done"], night["of"], night["lost"]), ("done", 5, 5, 3))
        self.assertEqual([(a["about"][0]["gap"], a["said"]["lines"][0]["text"]) for a in night["answers"]], [(0, "Answer 0"), (96, "Answer 4")])
        self.assertNotIn("sk-secret", json.dumps(night))
        # Three of the five were answered, and one of those cannot be used. The other two cost nothing.
        plan = lots.Plan(lots.Work(self.work(CHAPTER, gaps=gaps)))
        row, = spend.rows()
        self.assertAlmostEqual(row["cents"], 3 * spend.tokens_cents(plan.night.price, 1000, 100))
        self.assertEqual((row["measured"], row["centsAreEstimate"], row["inTokens"]), (True, False, 3000))

    def test_each_way_it_can_stop(self):
        for why, words_ in (("refusal", "did not want to write this"), ("max_tokens", "cut short"), ("schema_enforcement_failed", "not in the form")):
            self.box.ready = False
            self.send(title=why)
            night = self.back(lambda *_: {"type": "succeeded", "message": {"content": [{"type": "text", "text": NOTES_ALL}], "stop_reason": why, "usage": {"input_tokens": 9, "output_tokens": 9}}})  # noqa: B023
            self.assertEqual((night["how"], night["answers"]), ("failed", []), why)
            self.assertIn(words_, night["trouble"])
            self.assertEqual(len(spend.rows()), len(self.box.batches), "it is paid for all the same")

    def test_found_again_after_the_app_was_closed(self):
        self.send(about={"campaign": "c", "scenes": ["a"], "passages": ["The rope of the drowned hangs down."]})
        on_disk = self.written()
        for secret in (keys.GOOD["anthropic"], "A rope hangs down", "drowned hangs", "Sixty miles", "QUESTION", "You read."):
            self.assertNotIn(secret, on_disk)
        self.assertIn("msgbatch_1", on_disk)
        cents = self.nights()[0]["deal"]["cents"]
        self.again()
        self.assertAlmostEqual(spend.aside(), cents, msg="it counts as spent again")
        night = self.back()
        self.assertEqual((len(night["answers"]), night["about"]), (3, {"campaign": "c", "scenes": ["a"]}))
        self.assertNotIn("keeps the salt", self.written(), "no answer lies on the disk")
        self.lot("taken", id=night["id"], n=1, things=1, pages=["cellar"])
        # Closed once more: what no page has is fetched again, and paid for once.
        self.again()
        self.assertEqual(self.nights()[0]["how"], "sent", "nobody is told that nothing came of it")
        overnight.look()
        night, = self.nights()
        self.assertEqual((night["how"], night["from"], len(night["answers"]), night["laid"]["things"]), ("done", 1, 2, 1))
        self.assertEqual(len(spend.rows()), 1)
        self.assertEqual(spend.aside(), 0)

    def test_closed_between_the_bill_and_the_note_of_it(self):
        self.send()
        before = self.written()
        self.back()
        (self.sandbox.data / "overnight.json").write_text(before, encoding="utf-8")
        self.again()
        overnight.look()
        self.assertEqual((len(spend.rows()), spend.aside()), (1, 0), "written down once")

    def test_it_is_looked_for_by_itself(self):
        self.patch(mock.patch.object(overnight, "EVERY", .05))
        self.send()
        self.box.ready = True
        end = time.time() + 20
        while time.time() < end and self.nights()[0]["how"] == "sent":
            time.sleep(.05)
        self.assertEqual(self.nights()[0]["how"], "done")
        while time.time() < end and overnight._thread:
            time.sleep(.05)
        self.assertIsNone(overnight._thread, "and nobody looks any more when nothing is out")

    def test_the_app_looks_at_the_start(self):
        self.send()
        self.box.ready = True
        # The one of before goes home, and the file is there as the app left it.
        thread, overnight._thread = overnight._thread, None
        self.again()
        overnight.wake()
        end = time.time() + 20
        while time.time() < end and self.nights()[0]["how"] == "sent":
            time.sleep(.05)
        self.assertEqual(self.nights()[0]["how"], "done")
        overnight._bell.set()
        thread.join(10)

    def test_money(self):
        cents = lots.Plan(lots.Work(self.work())).night.cents
        self.patch(mock.patch.object(spend, "evening_cents", lambda: cents * 1.5))
        self.send()
        self.assertAlmostEqual(spend.summary()["limits"]["eveningSpent"], cents, places=3)
        self.assertIn("for one evening", self.send(402, title="another")["error"])
        self.assertEqual(len(self.box.batches), 1)
        hold, no = spend.reserve(cents, cents)
        self.assertIsNone(hold)
        self.assertNotIn("busy", no, "who waits for it to end would wait until morning")
        self.back()
        self.assertEqual(spend.aside(), 0)
        self.assertGreater(spend.rows()[0]["cents"], 0)

    def test_it_belongs_to_the_evening_it_was_sent(self):
        self.send()
        overnight._here["works"][0]["sent"] -= 13 * 3600
        overnight._save()
        self.again()
        self.assertGreater(spend.aside(), 0)
        self.assertEqual(spend.aside(this_evening=True), 0)
        self.back()
        self.assertEqual(spend.summary()["limits"]["eveningSpent"], 0)
        self.assertGreater(spend.summary()["cents"], 0)

    def test_a_dear_one_is_asked_about_twice(self):
        self.patch(mock.patch.object(spend, "press_cents", lambda: 0.0001))
        no = self.send(409)
        self.assertTrue(no["askTwice"])
        self.assertEqual((self.box.batches, spend.aside()), ([], 0))
        self.send(twice={"cents": no["cents"]})
        self.assertEqual(len(self.box.batches), 1)

    def test_terms_that_changed_send_nothing(self):
        work = self.work()
        deal = self.lot("terms", **work)
        no = self.lot("overnight", 409, agreed={**{k: deal[k] for k in ("service", "model")}, "cents": deal["cents"]}, **work)
        self.assertTrue(no["askAgain"])
        self.assertIn("overnight", no["terms"])
        self.assertEqual(self.box.batches, [])
        self.assertFalse((self.sandbox.data / "overnight.json").exists())

    def test_the_same_work_is_not_sent_twice(self):
        self.send()
        self.assertIn("out already", self.send(409)["error"])
        self.assertEqual(len(self.box.batches), 1)

    def test_called_back(self):
        gaps = [{"text": f"Gap {i}", "scene": 0, "about": i} for i in range(48)]
        got = self.send(job=CHAPTER, gaps=gaps)
        got = self.lot("stop", id=got["nights"][0]["id"])
        self.assertTrue(got["nights"][0]["called"])
        self.assertEqual(got["nights"][0]["how"], "sent", "until the service says that it is over")
        night = self.back(lambda n, _p: "canceled" if n else json.dumps({"lines": [{"gap": 2, "text": "Done in time."}]}))
        self.assertEqual((night["how"], night["done"], night["of"], night["lost"], len(night["answers"])), ("stopped", 1, 2, 0, 1))
        self.assertEqual(len(spend.rows()), 1)

    def test_all_of_it_called_back_costs_nothing(self):
        self.lot("stop", id=self.send()["nights"][0]["id"])
        night = self.back(lambda *_: "canceled")
        self.assertEqual((night["how"], night["answers"], spend.rows(), spend.aside()), ("stopped", [], [], 0))
        self.assertEqual(self.lot("close", id=night["id"])["nights"], [])
        self.again()
        self.assertEqual(self.nights(), [])

    def test_a_clear_no_leaves_nothing_behind(self):
        self.box.sends = "refuse"
        self.assertIn("Nothing was sent", self.send(502)["error"])
        self.assertEqual((self.nights(), spend.aside(), spend.rows()), ([], 0, []))

    def test_the_line_breaks_while_it_is_sent(self):
        self.box.sends = "break"
        night, = self.send()["nights"]
        self.assertIn("Nobody knows yet whether it arrived", night["trouble"])
        self.assertGreater(spend.aside(), 0)
        self.assertIn("cannot be called back", self.lot("stop", 409, id=night["id"])["error"])
        # Somebody else's work of the same minute is not it.
        self.box.batches.insert(0, {**self.box.batches[0], "id": "msgbatch_other", "requests": [{**self.box.batches[0]["requests"][0], "custom_id": "not-ours"}]})
        night = self.back()
        self.assertEqual((night["how"], len(night["answers"]), overnight._here["works"][0]["batch"]), ("done", 3, "msgbatch_1"))
        self.assertEqual(len(spend.rows()), 1)

    def test_answers_cut_off_on_the_way_are_fetched_again(self):
        self.send(job=CHAPTER, gaps=[{"text": f"Gap {i}", "scene": 0, "about": i} for i in range(24 * 3)])
        for cut in ("short", "few"):
            self.box.cut = cut
            night = self.back(lambda n, _p: json.dumps({"lines": [{"gap": 1, "text": f"Answer {n}"}]}))
            self.assertEqual((night["how"], night["answers"], spend.rows()), ("sent", [], []), cut)
            self.assertIn("Not all of its answers came through", night["trouble"])
            self.assertGreater(spend.aside(), 0)
        self.box.cut = ""
        overnight.look()
        night, = self.nights()
        self.assertEqual((night["how"], len(night["answers"]), night["lost"], night["trouble"]), ("done", 3, 0, ""))
        self.assertEqual(spend.rows()[0]["inTokens"], 3000)

    def test_a_clock_that_is_wrong_loses_nothing(self):
        self.box.sends = "break"
        self.send()
        for hours in (-5, 5):
            self.box.batches[0]["created_at"] = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
            overnight._here["works"][0]["sent"] = time.time() - overnight.ARRIVES - 60
            overnight.look()
            self.assertEqual(self.nights()[0]["how"], "sent", "one that nobody knows yet is still at work there")
        # A strange one, cut short, says nothing of whose it is: that is no reason to give up either.
        self.box.batches.insert(0, {**self.box.batches[0], "id": "msgbatch_other", "requests": [{**self.box.batches[0]["requests"][0], "custom_id": "not-ours"}]})
        self.box.cut = "short"
        self.assertEqual(self.back()["how"], "sent")
        self.box.cut = ""
        night = self.back()
        self.assertEqual((night["how"], len(night["answers"]), len(spend.rows())), ("done", 3, 1))

    def test_another_work_that_never_ends_is_not_waited_for(self):
        self.box.sends = "break"
        self.send()
        overnight._here["works"][0]["sent"] -= overnight.ENDS + 60
        overnight.look()
        self.assertIn("never arrived", self.nights()[0]["trouble"])

    def test_with_the_key_gone_for_good_it_ends_all_the_same(self):
        self.send()
        self.assertEqual(self.keys({"name": "ANTHROPIC_API_KEY", "remove": True}).status, 200)
        overnight._here["works"][0]["sent"] -= overnight.KEPT + 60
        overnight.look()
        night, = self.nights()
        self.assertEqual((night["how"], spend.aside(), len(spend.rows())), ("failed", 0, 1))
        self.assertIn("this one is gone", night["trouble"])
        self.assertEqual(self.lot("close", id=night["id"])["nights"], [])

    def test_the_total_says_what_the_cap_counts(self):
        cents = lots.Plan(lots.Work(self.work())).night.cents
        with mock.patch.object(spend, "budget_cents", lambda: cents * 1.5):
            self.send()
            got = spend.summary()
            self.assertAlmostEqual(got["cents"], cents, places=3)
            self.assertEqual((got["overnight"], got["overBudget"], got["estimatedShare"]), (got["cents"], False, 0))
            self.assertIn("is for work that is out overnight", self.send(402, title="another")["error"])
        with mock.patch.object(spend, "budget_cents", lambda: cents * .9):
            self.assertTrue(spend.summary()["overBudget"])
            self.assertIn("is for work that is out overnight", spend.check_budget()["error"])

    def test_it_never_arrived(self):
        self.box.sends = "break"
        self.send()
        self.box.batches.clear()
        overnight.look()
        self.assertEqual(self.nights()[0]["how"], "sent", "it is too early to say")
        overnight._here["works"][0]["sent"] -= overnight.ARRIVES + 1
        overnight.look()
        night, = self.nights()
        self.assertEqual((night["how"], spend.aside(), spend.rows()), ("failed", 0, []))
        self.assertIn("never arrived", night["trouble"])

    def test_a_key_that_is_gone_or_another(self):
        self.send()
        self.box.ready = True
        self.assertEqual(self.keys({"name": "ANTHROPIC_API_KEY", "remove": True}).status, 200)
        asked = len(self.box.asked)
        overnight.look()
        self.assertIn("key for Anthropic is gone", self.nights()[0]["trouble"])
        self.assertEqual(len(self.box.asked), asked)
        self.box.good_keys = {"sk-ant-other-0123456789"}
        self.give("anthropic", "sk-ant-other-0123456789")
        kept, self.box.batches = self.box.batches, []
        overnight.look()
        self.assertIn("Put back the key it was sent with", self.nights()[0]["trouble"])
        self.assertGreater(spend.aside(), 0)
        self.box.batches = kept
        overnight.look()
        self.assertEqual((self.nights()[0]["how"], self.nights()[0]["trouble"]), ("done", ""))

    def test_the_switch_counts_when_it_is_sent(self):
        self.send()
        self.switch(False)
        self.assertEqual(len(self.back()["answers"]), 3, "what comes back is the DM's")
        self.lot("terms", 502, **self.work(title="another"))
        self.lot("overnight", 502, agreed={"service": "anthropic", "model": "claude-opus-5-6", "cents": 1}, **self.work(title="another"))
        self.assertEqual(len(self.box.batches), 1)

    def test_two_windows_and_one_counts(self):
        night = [self.send(), self.back()][1]
        self.lot("taken", id=night["id"], n=1, things=2, pages=["a"])
        got = self.lot("taken", id=night["id"], n=1, things=2, pages=["a"])["nights"][0]
        self.assertEqual((got["from"], got["laid"]["things"], got["laid"]["pages"]), (1, 2, 1))
        self.assertEqual(len(self.lot("close", id=night["id"])["nights"]), 1, "not while something of it waits")
        got = self.lot("taken", id=night["id"], n=99, things=1)["nights"][0]
        self.assertEqual((got["from"], got["answers"]), (3, []))
        self.assertEqual(self.lot("close", id=night["id"])["nights"], [])

    def test_a_file_that_nobody_can_read_is_kept_and_stops_nothing(self):
        for bad in ("{", "[]", json.dumps({"works": [{"id": "night-1"}, 7]})):
            (self.sandbox.data / "overnight.json").write_text(bad, encoding="utf-8")
            self.again()
            self.assertEqual(self.nights(), [])
        self.assertEqual(len(list((self.sandbox.data / "copies" / "damaged").iterdir())), 2)

    def test_a_player_gets_none_of_it(self):
        night = self.send()["nights"][0]
        code = self.open_table()["code"]
        seat = self.post("/api/table/join", {"code": code, "name": "Ann"}).body["token"]
        for do in ("terms", "overnight", "stop", "taken", "close"):
            self.assertEqual(self.post("/api/lot", {"do": do, "id": night["id"], "n": 9, **self.work()}, token=seat).status, 403, do)
            self.assertEqual(self.post("/api/lot", {"do": do, "id": night["id"], "n": 9, **self.work()}).status, 401, do)
        self.assertEqual(self.get("/api/lot", token=seat).status, 403)
        self.assertNotIn("overnight", json.dumps(self.get("/api/spend", token=seat).body))
        self.assertEqual((len(self.box.batches), self.box.batches[0]["canceled"]), (1, False))


class WhatMayLeave(Out, LiveServer):
    """The server has the last word, whatever a page sends."""

    def test_the_whole_campaign_takes_both_switches(self):
        self.give("anthropic")
        for on in ({}, {"booksAway": True}, {"booksAway": False, "recapAway": True}):
            if on:
                for k, v in on.items():
                    self.assertEqual(self.keys({k: v}).status, 200)
            self.assertIsNone(self.will(CHECK).get("service"), on)
            for rung in (None, "deepest", "steady"):
                self.assertIn("two switches", self.lot("terms", 502, **self.work(CHECK, asks=("all",)), **({"rung": rung} if rung else {}))["error"])
            self.assertEqual(self.keys({"job": CHECK, "service": "anthropic", "model": "claude-haiku-5-5"}).status, 400)
        self.both()
        self.assertEqual([self.will(CHECK)[k] for k in ("service", "rung", "model")], ["anthropic", "deepest", "claude-fable-5-2"])
        self.assertEqual(self.keys({"job": CHECK, "service": "anthropic", "model": "claude-haiku-5-5"}).status, 200)
        self.assertEqual(self.keys({"recapAway": False}).status, 200)
        self.assertNotIn(CHECK, self.on_disk()[connectors.JOBS], "off again lets the choice go")
        self.assertEqual({p for _w, p, *_ in self.box.asked}, {"models"}, "only the list of models was read")

    def test_the_fates_go_by_the_switch_for_recaps(self):
        self.give("anthropic")
        self.assertEqual(self.keys({"booksAway": True}).status, 200)
        ask = {"prompt": "x", "capability": FATES, "form": "fates", "agreed": {"service": "anthropic", "model": "claude-sonnet-5-6", "cents": 1}}
        self.assertNotEqual(self.post("/api/llm", ask).status, 200)
        self.assertEqual(self.keys({"recapAway": True}).status, 200)
        self.assertIsNone(self.will(FATES).get("service"), "somebody has still to be chosen for it")
        self.assertEqual(self.keys({"job": FATES, "service": "anthropic", "model": "claude-haiku-5-5"}).status, 200)
        self.box.text = "{}"
        self.assertEqual(self.press({k: v for k, v in ask.items() if k != "agreed"}).status, 200)
        body = self.box.asked[-1][3]
        self.assertEqual(body["output_config"]["format"]["schema"], lots.FORMS["fates"])

    def test_the_check_is_one_question_so_a_night_is_half(self):
        self.give("anthropic")
        self.both()
        deal = self.lot("terms", **self.work(CHECK, asks=("all",)))
        self.assertEqual((deal["questions"], deal["overnight"]["questions"], deal["keptDays"]), (1, 1, 30))
        self.assertLessEqual(deal["overnight"]["cents"], deal["cents"] / 2)
        self.assertNotEqual(self.post("/api/llm", {"prompt": "x", "capability": CHECK}).status, 200, "it has a press of its own")

    def test_a_player_reads_none_of_what_waits(self):
        camp = {"id": "c", "name": "The Drowned Bell", "life": {"finishedAt": "2026-01-01", "kept": True, "lastWord": "It is over.", "tries": {
            "fates": [{"to": {"kind": "people", "id": "n"}, "text": "SECRET one"}], "word": {"text": "SECRET two"}, "check": {"found": [{"text": "SECRET three"}]}}}}
        for life in (camp["life"], {"tries": camp["life"]["tries"]}):
            got = table.redact_campaign({**camp, "life": life}, {"id": "p", "role": "player"})
            self.assertNotIn("SECRET", json.dumps(got))


class Pure(unittest.TestCase):
    """core/campaign-works.js alone: what goes, and what an answer is worth."""

    def js(self, code):
        body = f"const m = await import({json.dumps((APP / 'core/campaign-works.js').as_uri())}); const t = await import({json.dumps((APP / 'core/ties.js').as_uri())}); const out = await (async () => {{ {code} }})(); console.log(JSON.stringify(out));"
        got = subprocess.run([shutil.which("node") or "node", "--input-type=module", "-"], input=body, capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(got.returncode, 0, got.stderr[-3000:])
        return json.loads(got.stdout.strip().splitlines()[-1])

    CAMP = ("const orla = { id: 'n1', name: 'Orla Venn', firstMet: 'x', disposition: 3, ties: [{ id: 't', to: { kind: 'factions', id: 'f1' }, way: 'out', words: 'serves', feeling: 1 }], notes: ['SECRET note'] };"
            "const tam = { id: 'n2', name: 'Tam Reed', firstMet: 'x' }; const people = [orla, tam];"
            "const camp = { id: 'c', name: 'The Drowned Bell', factions: [{ id: 'f1', name: 'The Ropewalk', agenda: 'SECRET plan', standing: 1, public: true }], clocks: [{ id: 'k', label: 'The tide', size: 6, filled: 2 }, { id: 'l', label: 'Over', size: 2, filled: 2 }], life: { finishedAt: 'x' } };"
            "const evenings = [{ n: 1, text: 'Kim met Orla Venn.', at: { page: 'r1' } }, { n: 2, text: 'Kim promised Tam: the oar.', at: { id: 'e9', ts: 'z', characterId: 'kim' } }];"
            "const scenes = [{ id: 'a', name: 'The Quay', parts: [{ id: 'p', text: 'The old rope of the harbour bell hangs down into the cold dark water.' }] }, { id: 'b', name: 'The Stair', parts: [{ id: 'p', text: 'Steps.' }] }];")

    def test_the_fates_go_with_ties_and_come_back_by_id(self):
        ask, found, laid, again = self.js(self.CAMP + """
          const world = () => t.readWorld({ campaign: camp, people });
          const ask = m.fatesAsk(evenings, m.fatesWanted(camp, people), world());
          const say = (id, text) => ({ id, text });
          const found = m.fatesFrom(JSON.stringify({ fates: [say('p1', 'She sings at the quay.'), say('p1', 'A second one.'), say('p9', 'Nobody knows this one.'), say('n2', 'By a real id.'), say('p2', 'He has 40 hit points.'), say('P3', 'It fell apart.')] }), ask.ids, ask.known);
          m.layFates(camp, found, { rung: 'Steady' });
          const laid = JSON.parse(JSON.stringify(camp.life.tries.fates));
          camp.life.fates = [{ to: laid[0].to, name: 'x', words: 'Mine.' }];
          m.layFates(camp, [{ to: laid[0].to, text: 'Late.' }], {});
          return [ask.prompt, found.map((f) => [f.to.id, f.text]), laid, [m.fatesWanted(camp, people).map((w) => w.to.id), m.fateTry(camp, laid[0].to).text, m.fatesWanted(camp, people, laid[1].to).map((w) => w.to.id)]];""")
        self.assertIn("Orla Venn serves The Ropewalk", ask)
        self.assertIn("Orla Venn stands at +3 with The party", ask)
        self.assertIn("[e2] Session 2\nKim promised Tam: the oar.", ask)
        self.assertNotIn("SECRET", ask)
        self.assertEqual([t for _i, t in found], ["She sings at the quay.", "It fell apart."])
        self.assertEqual([x["turn"] for x in laid], [1, 1])
        self.assertEqual(len(again[0]), 1, "who has a line or a try is not asked for")
        self.assertEqual(again[1], "She sings at the quay.", "one who has a line of the DM's gets no other")
        self.assertEqual(again[2], [laid[1]["to"]["id"]], "another one of one that waits")

    def test_the_check_names_places_the_app_knows(self):
        work, early, none, got, laid, copied = self.js(self.CAMP + """
          const open = m.openThings({ campaign: camp });
          const work = m.checkWork({ campaign: camp, scenes, evenings, open });
          const early = m.checkWork({ campaign: { ...camp, life: {} }, scenes: [], evenings }).asks[0];
          const x = (kind, note, evening, scene) => ({ kind, note, evening, scene });
          const answer = { about: work.asks[0].about, said: { word: 'It is over, and the tide goes out.', found: [x('promise', 'The oar [e2] was never brought back.', 'e2', ''), x('place', 'Tam is in two places.', '[e1]', 's2'), x('thread', 'Nowhere at all.', 'e7', 's9'), x('other', 'The door has DC 27.', 'e1', '')] } };
          const got = m.checkFound(answer, work.about, scenes);
          const c = { life: { tries: { fates: [1], check: { id: 'old', found: [{ id: 'f1', text: 'Old.' }] } } } };
          m.layCheck(c, got, { id: 'night-1', made: {}, at: 'x' }); m.layCheck(c, got, { id: 'night-1', made: {}, at: 'x' });
          const copied = m.checkFound({ ...answer, said: { found: [], word: 'And so the old rope of the harbour bell hangs down into the cold.' } }, work.about, scenes);
          return [work, early, m.checkWork({ campaign: camp, scenes, evenings: [] }), got, c.life.tries, copied];""")
        self.assertEqual((work["job"], len(work["asks"]), work["about"]["evenings"][0]), (CHECK, 1, {"n": 1, "page": "r1"}))
        self.assertIn("The tide, at 2 of 6", work["asks"][0]["prompt"])
        self.assertNotIn("Over", work["asks"][0]["prompt"])
        self.assertIn("Leave the last word empty", early["prompt"])
        self.assertIn("nothing to check", none["refusal"])
        self.assertEqual([(f["text"], f["evening"]["n"], (f["scene"] or {}).get("id")) for f in got["found"]], [("The oar was never brought back.", 2, None), ("Tam is in two places.", 1, "b")])
        self.assertEqual(got["unused"], 2)
        self.assertEqual((laid["check"]["id"], [f["id"] for f in laid["check"]["found"]], laid["fates"]), ("night-1", ["f1", "f2"], [1]), "twice is once, and the older one goes")
        self.assertEqual((copied["word"], copied["copied"]), ("", 1))

    def test_a_number_of_the_record_may_come_back(self):
        work, got, none = self.js(self.CAMP + """
          evenings[1].text += ' They found 1,200 gp behind the door of DC 17, and Wick had 31 HP.';
          const work = m.checkWork({ campaign: camp, scenes, evenings });
          const say = (word, note) => m.checkFound({ about: { word: true }, said: { word, found: [{ kind: 'promise', note, evening: 'e2', scene: '' }] } }, work.about, scenes);
          return [work, say('They took the 1200 gold from the vault, past a DC 17 door.', 'Nobody shared the 1,200 gp.'), say('They took 1300 gp.', 'Wick had 32 hit points.')];""")
        self.assertEqual(work["about"]["numbers"], ["DC 17", "31 hit points", "1200 gp"], "numbers alone, and none of the words")
        self.assertEqual((bool(got["word"]), len(got["found"]), got["unused"]), (True, 1, 0))
        self.assertEqual((none["word"], none["found"], none["unused"]), ("", [], 2))

    def test_the_longest_campaign_still_fits_in_a_question(self):
        sizes = self.js(self.CAMP + """
          return ['w', '\\u044f', '\\u{1F600}'].flatMap((x) => [30, 150].map((n) => {
            const c = { ...camp, life: { finishedAt: 'x', fates: Array.from({ length: 30 }, (_, i) => ({ to: { kind: 'people', id: `n${i}` }, name: x.repeat(60), words: x.repeat(150) + 'w'.repeat(150) })) } };
            const work = m.checkWork({ campaign: c, scenes, evenings: Array.from({ length: n }, (_, i) => ({ n: i + 1, text: `${x.repeat(7)} `.repeat(400), at: {} })), open: Array.from({ length: 40 }, () => ({ text: x.repeat(80) + 'q'.repeat(80) })) });
            const { prompt } = work.asks[0];
            return [new TextEncoder().encode(prompt).length, prompt.includes(`[e${n}]`) && prompt.includes('STILL OPEN') && prompt.includes('WHAT BECAME') && prompt.endsWith('Then write the last word.')];
          }));""")
        for size, whole in sizes:
            self.assertLessEqual(size, 60000)
            self.assertGreater(size, 50000, "and the room is used")
            self.assertTrue(whole)

    def test_one_that_was_thrown_away_gives_its_name_to_no_other(self):
        ids = self.js("""
          const c = { life: {} }; const f = (text) => ({ kind: 'thread', text }); const at = { id: 'lot-1', made: {}, at: 'x' };
          m.layCheck(c, { found: [f('one'), f('two')], word: '' }, at);
          c.life.tries.check.found.shift();
          m.layCheck(c, { found: [f('three'), f('four')], word: '' }, at);
          return c.life.tries.check.found.map((x) => x.id);""")
        self.assertEqual(ids, ["f2", "f3", "f4"])

    def test_no_last_word_is_paid_for_beside_one_of_the_dms(self):
        got = self.js(self.CAMP + """
          return ['Mine.', '  ', undefined].map((lastWord) => { const [a] = m.checkWork({ campaign: { ...camp, life: { finishedAt: 'x', lastWord } }, scenes, evenings }).asks; return [a.about.word, /Leave the last word empty/.test(a.prompt)]; });""")
        self.assertEqual(got, [[False, True], [True, False], [True, False]])

    def test_a_long_record_is_shared_out(self):
        sizes, short = self.js("const all = m.share(['short', 'x '.repeat(9000), 'é '.repeat(9000)], 6000); return [all.map((t) => new TextEncoder().encode(t).length), all[0]];")
        self.assertLessEqual(sum(sizes), 6000)
        self.assertEqual(short, "short")

    def test_what_is_open_without_any_model(self):
        got = self.js(self.CAMP + """
          return m.openThings({ campaign: camp, quests: [{ id: 'q', name: 'The Oar', state: 'open', steps: [{ id: 's', text: 'Ask Tam' }] }, { id: 'r', name: 'Done', state: 'done' }],
            threads: [{ kind: 'promise', summary: 'Bring it back', since: 'z' }, { kind: 'npc', payload: { name: 'Wick' }, since: 'z' }, { kind: 'quest', summary: 'The Oar' }],
            pages: [{ id: 'h', name: 'The Letter', tonight: true, parts: [] }, { id: 'i', name: 'Else', parts: [] }], whenWas: () => ({ n: 2 }) });""")
        self.assertEqual([(x["kind"], x["text"]) for x in got], [("quest", "The quest The Oar is open: Ask Tam"), ("clock", "A clock: The tide, at 2 of 6"), ("promise", "Bring it back"), ("person", "Wick was met once and never again"), ("reveal", "The Letter was made ready to show and never shown")])
        self.assertEqual(got[2]["at"], {"n": 2})


class AtTheEnd(Out, Bell):
    """In a browser, on Wind down and Get ready."""

    helper, sent, log_line, hand = card.Card.helper, card.Card.sent, card.Card.log_line, card.Card.hand
    TAM = {"id": "n-tam", "name": "Tam Reed", "campaignId": "c", "shown": True, "firstMet": "x"}

    def setUp(self):
        super().setUp()
        self.keep("npcs", self.TAM)
        self.keep("npcs", {**ORLA, "firstMet": "x"})
        self.life(finishedAt="2026-01-01T00:00:00Z")
        ago = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=2)
        base = {"campaignId": "c", "characterId": "kim", "visibility": "party"}
        for n, (kind, load) in enumerate((("session_start", {}), ("npc_met", {"name": "Orla Venn"}), ("promise_made", {"to": "Orla Venn", "what": "Bring the oar back"}))):
            self.log_line({**base, "id": f"e{n}", "ts": (ago + datetime.timedelta(minutes=n)).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "type": kind, "payload": load})

    def life(self, **life):
        self.keep("campaigns", {**CAMPAIGN, "clocks": [{"id": "k", "label": "The tide", "size": 6, "filled": 2}], "life": life})

    def camp(self):
        return self.disk("campaigns", "c")["life"]

    def board(self, part="wind-down", **kw):
        page = self.helper(tab="Main", **kw)
        page.wait_for_selector(f".board-{'wind' if part == 'wind-down' else 'ready'}")
        return page

    def able(self, night=False):
        self.give("anthropic")
        self.both()
        self.assertEqual(self.keys({"job": FATES, "service": "anthropic", "model": "claude-haiku-5-5"}).status, 200)

    def picture(self, page, name):
        if not SHOTS:
            return
        for mode in ("light", "dark"):
            page.evaluate("(m) => { document.documentElement.dataset.theme = m; }", mode)
            for w, h in ((1366, 768), (1920, 1080)):
                page.set_viewport_size({"width": w, "height": h})
                page.wait_for_timeout(500)
                page.screenshot(path=str(Path(SHOTS) / f"h5-{name}-{w}-{mode}.png"))
        page.set_viewport_size({"width": 1366, "height": 768})

    def fates(self):
        self.box.text = json.dumps({"fates": [{"id": f"p{n}", "text": f"Something small came of number {'one two three four'.split()[n - 1]}."} for n in (1, 2)] + [{"id": "p77", "text": "Nobody at all."}]})

    def test_a_first_try_beside_each_field_and_never_in_it(self):
        self.able()
        self.fates()
        page = self.board(key=False)
        page.wait_for_selector("[data-keep='end:try:fates']:enabled")
        self.assertEqual(page.locator(".end-draft:visible").count(), 0)
        page.click("[data-keep='end:try:fates']")
        page.wait_for_selector(".helper-read")
        read = page.inner_text(".action-sheet")
        self.assertIn("THE RECORD OF THE CAMPAIGN", read)
        self.assertEqual(self.sent(), [], "it is read first")
        page.click(".action-sheet >> text=Send them")
        self.came(lambda: len(self.camp().get("tries", {}).get("fates", [])), 2)
        self.assertNotIn("fates", self.camp(), "nothing is written into a field")
        page.wait_for_selector(".end-draft:visible")
        self.picture(page, "fates")
        first, second = [f"{t['to']['kind']}/{t['to']['id']}" for t in self.camp()["tries"]["fates"]]
        self.assertEqual(page.input_value(f"[data-keep='end:fate:{first}']"), "")
        # The DM writes something of their own there: Keep refuses, and the words stay.
        page.fill(f"[data-keep='end:fate:{first}']", "She went home.")
        page.click(f"[data-keep='draft:keep:fate:{first}']")
        self.shows(page, "Your own words stand there", "body")
        self.came(lambda: [f["words"] for f in self.camp().get("fates", [])], ["She went home."])
        self.assertEqual(len(self.camp()["tries"]["fates"]), 2)
        page.click(f"[data-keep='draft:drop:fate:{first}']")
        self.came(lambda: len(self.camp()["tries"]["fates"]), 1)
        self.until(page, "(k) => document.querySelector(`[data-draft='fate:${k}']`).hidden", first)
        # Another one is for that one alone.
        self.box.text = json.dumps({"fates": [{"id": "p1", "text": "A better one."}]})
        page.click(f"[data-keep='draft:another:fate:{second}']")
        page.click(".action-sheet >> text=Send them")
        self.came(lambda: [t["text"] for t in self.camp()["tries"]["fates"]], ["A better one."])
        self.assertIn("This is try number 2", self.sent()[-1]["messages"][0]["content"] if isinstance(self.sent()[-1]["messages"][0]["content"], str) else json.dumps(self.sent()[-1]))
        page.wait_for_selector(f".end-draft:visible >> text=A better one.")
        page.click(f"[data-keep='draft:keep:fate:{second}']")
        self.came(lambda: sorted((f["words"], f["shown"]) for f in self.camp()["fates"]), [("A better one.", False), ("She went home.", False)])
        self.assertEqual(self.camp()["tries"]["fates"], [])
        self.until(page, "(k) => document.querySelector(`[data-keep='end:fate:${k}']`).value === 'A better one.'", second)
        self.assertEqual(page.crashed, [])

    def test_a_field_that_was_emptied_takes_it(self):
        to = {"kind": "people", "id": "orla"}
        self.life(finishedAt="x", fates=[{"to": to, "name": "Orla Venn", "words": "She left.", "shown": False}], lastWord="Old.",
                  tries={"fates": [{"to": to, "text": "She sings.", "made": {}}], "word": {"text": "The tide goes out.", "made": {}}})
        page = self.board(key=False)
        for key, was, own in (("fate:people/orla", "She sings.", lambda: [f["words"] for f in self.camp().get("fates", [])] == ["She sings."]), ("word", "The tide goes out.", lambda: self.camp().get("lastWord") == "The tide goes out.")):
            page.fill(f"[data-keep='end:{key}']", "")
            page.click(f"[data-keep='draft:keep:{key}']")
            self.came(own, True)
            self.until(page, "([k, was]) => document.querySelector(`[data-keep='end:${k}']`).value === was", [key, was])
            page.click(".end-top strong >> nth=0")
            self.until(page, "(k) => document.querySelector(`[data-draft='${k}']`).hidden", key)
            self.came(own, True)
        self.assertEqual(page.crashed, [])

    def test_the_whole_campaign_at_once(self):
        self.able()
        self.box.says = lambda _n, _b: json.dumps(WHOLE)
        page = self.board(key=False)
        self.shows(page, "A clock: The tide, at 2 of 6", "[data-end-part='check']")
        self.shows(page, "Orla Venn was met once", "[data-end-part='check']")
        page.wait_for_selector("[data-keep='whole:check']")
        page.click("[data-keep='whole:check']")
        page.wait_for_selector("[data-keep='helper:long:start']:enabled")
        said = page.inner_text(".helper-long")
        self.assertIn("Deepest, 1 question", said)
        self.assertIn("the record of all evenings", said)
        self.assertIn("Overnight, half the price", said)
        self.assertIn("It may take up to a day", said)
        self.assertEqual(self.streamed(), [])
        self.picture(page, "terms")
        page.click("[data-keep='helper:long:start']")
        self.came(lambda: [f["text"] for f in self.camp().get("tries", {}).get("check", {}).get("found", [])], ["The oar was never brought back."])
        self.assertEqual(self.camp()["tries"]["word"]["text"], WHOLE["word"])
        self.shows(page, "The oar was never brought back.", "[data-end-part='check']")
        self.shows(page, "2 things wait for you on Main", ".helper")
        self.picture(page, "found")
        page.click("[data-keep='draft:keep:word']")
        self.came(lambda: self.camp().get("lastWord"), WHOLE["word"])
        self.assertNotIn("word", self.camp()["tries"])
        page.click("[data-keep='whole:scene:f1']")
        self.until(page, "() => document.querySelector(\"[data-keep='scr:scene']\").selectedIndex === 1")
        page.click("[data-keep='whole:drop:f1']")
        self.came(lambda: self.camp()["tries"]["check"]["found"], [])
        page.click("[data-end-part='check'] [data-keep^='whole:own:']")
        self.until(page, "() => /story/.test(location.hash)")
        self.assertEqual(page.crashed, [])

    def test_how_far_it_is_stands_in_the_row_and_stop_ends_it(self):
        self.able()
        go = threading.Event()
        self.addCleanup(go.set)
        self.box.says = lambda *_: go.wait(30) and json.dumps(WHOLE)
        page = self.board(key=False)
        page.click("[data-keep='whole:check']")
        page.click("[data-keep='helper:long:start']:enabled")
        self.shows(page, "is checking The Drowned Bell: question 1 of 1", ".life-next")
        page.click(".helper >> text=Stop")
        go.set()
        self.until(page, "() => !/is checking/.test(document.querySelector('.life-next').textContent)")
        self.until(page, "async () => !(await import('/modes/dm/lots.js')).lotAtWork()")
        self.assertEqual(page.crashed, [])

    def night(self, page):
        page.click("[data-keep='whole:check']")
        page.click("[data-keep='helper:long:night']:enabled")
        page.wait_for_selector("[data-night]")

    def test_overnight_and_the_page_loaded_again(self):
        self.able()
        page = self.board(key=False)
        self.night(page)
        self.assertIn("is out overnight", page.inner_text("[data-night]"))
        self.picture(page, "night")
        self.assertEqual(self.streamed(), [])
        self.back(lambda *_: json.dumps(WHOLE))
        page.reload()
        self.shows(page, "The oar was never brought back.", "[data-end-part='check']")
        self.shows(page, "is done with The Drowned Bell", "[data-night]")
        self.assertEqual(len(self.camp()["tries"]["check"]["found"]), 1)
        page.click("[data-night] >> text=Close")
        self.came(self.nights, [])
        self.until(page, "() => !document.querySelector('[data-night]')")
        self.assertEqual(page.crashed, [])

    def test_settings_names_what_is_out(self):
        self.able()
        self.send(job=CHECK, asks=("all",))
        page = self.open("settings")
        self.shows(page, "of it is for work that is out overnight. What it really took", "#view")
        self.shows(page, "of it is for work that is out overnight.", "[data-card='limit-evening']")
        self.assertEqual(page.crashed, [])

    def test_the_dms_own_last_word_is_not_tried_again(self):
        self.life(finishedAt="x", lastWord="Mine.", tries={"word": {"text": "The tide goes out.", "made": {}}})
        self.able()
        page = self.board(key=False)
        page.wait_for_selector("[data-keep='draft:drop:word']")
        self.assertEqual(page.locator("[data-keep='draft:another:word']").count(), 0)
        page.click("[data-keep='whole:check']")
        page.wait_for_selector("[data-keep='helper:long:start']:enabled")
        self.assertNotIn("last word", page.inner_text(".helper"))
        self.assertEqual(page.crashed, [])

    def test_cancelled_from_the_card(self):
        self.able()
        page = self.board(key=False)
        self.night(page)
        page.click("[data-night] >> text=Cancel")
        self.shows(page, "It was called back", "[data-night]")
        self.assertTrue(self.box.batches[0]["canceled"])

    def test_it_waits_for_a_campaign_that_is_put_away(self):
        self.able()
        page = self.board(key=False)
        self.night(page)
        self.assertEqual(self.post("/api/campaign", {"do": "away", "id": "c"}).status, 200)
        self.back(lambda *_: json.dumps(WHOLE))
        page.reload()
        self.shows(page, "is put away. What came for it waits", ".helper")
        self.assertEqual(self.nights()[0]["from"], 0)
        self.assertNotIn("tries", self.camp())
        self.assertEqual(self.post("/api/campaign", {"do": "back", "id": "c"}).status, 200)
        page.reload()
        self.came(lambda: len(self.camp().get("tries", {}).get("check", {}).get("found", [])), 1)

    def test_it_is_for_a_campaign_that_is_gone(self):
        self.able()
        page = self.board(key=False)
        self.night(page)
        page.goto("about:blank")
        (self.sandbox.data / "campaigns" / "c.json").unlink()
        self.back(lambda *_: json.dumps(WHOLE))
        page = self.desk()
        self.came(lambda: self.nights()[0]["from"], 1)
        self.assertEqual(self.nights()[0]["laid"]["things"], 0)
        self.assertEqual(page.crashed, [])

    def test_a_scene_that_changed_or_went_meanwhile(self):
        self.able()
        page = self.board(key=False)
        self.night(page)
        page.goto("about:blank")
        about = self.nights()[0]["about"]
        gone = about["scenes"][1]
        (self.sandbox.data / "pages" / f"{gone}.json").unlink()
        self.back(lambda *_: json.dumps(WHOLE))
        self.desk()
        self.came(lambda: [(f["evening"]["n"], f["scene"]) for f in self.camp().get("tries", {}).get("check", {}).get("found", [])], [(1, None)])

    def test_before_the_end_it_stands_on_get_ready(self):
        self.life()
        self.able()
        page = self.helper(tab="Main", key=False)
        page.evaluate("async () => { (await import('/ui/life-row.js')).see('get-ready'); location.reload; }")
        self.tab(page, "Campaign")
        self.tab(page, "Main")
        self.shows(page, "A clock: The tide, at 2 of 6", ".board-ready")
        page.wait_for_selector(".board-ready [data-keep='whole:check']")
        self.picture(page, "ready")

    def test_without_a_service_the_app_says_what_is_open(self):
        page = self.board(key=False)
        self.shows(page, "A clock: The tide, at 2 of 6", "[data-end-part='check']")
        self.assertEqual(page.locator("[data-keep='whole:check'], [data-keep='end:try:fates']").count(), 0)
        self.assertEqual(page.crashed, [])
