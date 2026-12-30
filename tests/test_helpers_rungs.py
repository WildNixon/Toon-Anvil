"""Five rungs of models, how hard they think, two limits, and what is thrown away.

No service is asked: `Kept` puts a stand-in in the place of every one.
"""
from __future__ import annotations

import json
import os
import time
import unittest
from unittest import mock

from tests._harness import LiveServer, serve     # first: it puts tools/ on the path
import connectors
import spend
import tests.test_words as words
from tests.test_v36_keys import FAR, Kept

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

VOICE = {"prompt": "A ferryman.", "capability": "npc_voice"}             # Quick
IDEA = {"prompt": "A thing in a well.", "capability": "dm_scene_idea"}   # Steady
CLAUDE = {"here": None, "quick": "claude-haiku-5-5", "steady": "claude-sonnet-5-6", "deep": "claude-opus-5-6", "deepest": "claude-fable-5-2"}


class Rungs(Kept):
    def will(self, job, **asked):
        query = "&".join(f"{k}={v}" for k, v in asked.items())
        return self.get(f"/api/providers?{query}").body["willDo"][job]

    def rung(self, rung, service=None, mid=None, status=200):
        res = self.keys({"rung": rung, "service": service, "model": mid})
        self.assertEqual(res.status, status, res.raw)
        return res.body

    def press(self, body, **asked):
        deal = self.will(body["capability"], **asked)
        return self.post("/api/llm", {**body, **asked, "agreed": {k: deal.get(k) for k in ("service", "model", "cents")}})

    def ollama(self):
        self.patch(mock.patch.object(connectors, "_reachable_all", lambda urls, **_k: {u: "11434" in u for u in urls}))

    def models(self):
        return [b["model"] for _w, p, _k, b in self.box.asked if p in ("messages", "chat/completions")]

    def spent_before(self, cents, ago=60):
        """A row in the ledger from `ago` seconds back."""
        spend.record(cap_id="x", provider="openrouter", model="m", kind="llm", usage={}, prices={}, cost_cents=cents)
        if ago:
            rows = spend.rows()
            rows[-1]["at"] = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - ago))
            spend.LEDGER.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


class WhichModel(Rungs, LiveServer):
    def test_the_catalogue_holds_together(self):
        cat = connectors.catalogue()
        self.assertEqual([r["name"] for r in cat["rungs"]], ["Here", "Quick", "Steady", "Deep", "Deepest"])
        for r in cat["rungs"]:
            by = {e["service"]: e.get("model") for e in r["try"]}
            self.assertEqual(by.get("anthropic"), CLAUDE[r["id"]])
            self.assertEqual(r["try"][-1]["service"], "ollama", "this computer is there for whoever has no key")
            for s, m in by.items():
                if m:
                    self.assertIn(m, cat["prices"][s]["models"], "a model with a known price")
        ids = set(CLAUDE)
        for c in cat["capabilities"]:
            if c["kind"] == "llm":
                self.assertIn(c["rung"], ids, c["id"])
                self.assertIn(c["effort"], connectors.ROOM_BY_EFFORT, c["id"])

    def test_each_job_goes_to_the_model_of_its_rung(self):
        self.give("anthropic")
        for body in (VOICE, IDEA):
            self.assertEqual(self.press(body).status, 200)
        self.assertEqual(self.models(), ["claude-haiku-5-5", "claude-sonnet-5-6"])
        self.assertEqual((self.will("npc_voice")["rung"], self.will("npc_voice")["name"]), ("quick", "Claude Haiku 5.5"))

    def test_the_first_with_a_key_wins_and_this_computer_is_last(self):
        self.ollama()
        self.assertEqual(self.will("npc_voice")["service"], "ollama")
        self.give("openai")
        self.assertEqual(self.will("npc_voice")["service"], "openai")
        self.give("anthropic")
        self.assertEqual(self.will("npc_voice")["service"], "anthropic")

    def test_another_model_behind_a_rung(self):
        for s in ("anthropic", "openrouter"):
            self.give(s)
        self.rung("quick", "openrouter", "ink/quill-1")
        self.assertEqual(self.press(VOICE).status, 200)
        self.assertEqual(self.press(IDEA).status, 200)
        self.assertEqual(self.models(), ["ink/quill-1", "claude-sonnet-5-6"], "only that rung")
        self.assertAlmostEqual(self.will("npc_voice")["cents"], 850 * 2e-4 + 180 * 1e-3)
        self.rung("quick")
        self.assertEqual(self.will("npc_voice")["model"], "claude-haiku-5-5")

    def test_a_rung_whose_key_is_gone_is_refused_and_not_handed_on(self):
        for s in ("anthropic", "openrouter"):
            self.give(s)
        self.rung("quick", "openrouter", "ink/quill-1")
        self.keys({"name": "OPENROUTER_API_KEY", "remove": True})
        self.assertIn("its key is gone", self.will("npc_voice")["refusal"])
        self.press(VOICE)
        self.assertEqual(self.models(), [])

    def test_what_cannot_stand_behind_a_rung(self):
        self.give("openrouter")
        for rung, service, mid in (("nope", "openrouter", "ink/quill-1"), ("here", "openrouter", "ink/quill-1"), ("quick", "anthropic", "claude-haiku-5-5"),
                                   ("quick", "elevenlabs", "x"), ("quick", "openrouter", "ink/none"), ("quick", "openrouter", None), (["quick"], "openrouter", "ink/quill-1"),
                                   ({"a": 1}, None, None)):
            self.rung(rung, service, mid, 400)
        self.assertNotIn(connectors.RUNGS, self.on_disk())
        self.assertEqual(self.keys({"rung": "quick", "service": "openrouter", "model": "ink/quill-1"}, headers=FAR).status, 403)

    def test_a_choice_for_one_job_beats_the_rung(self):
        for s in ("anthropic", "openai"):
            self.give(s)
        self.choose("npc_voice", "openai", "gpt-6-luna")
        self.rung("quick", "anthropic", "claude-haiku-5-5")
        self.assertEqual((self.will("npc_voice")["model"], self.will("npc_voice")["rung"]), ("gpt-6-luna", None))
        self.assertEqual(self.on_disk()[connectors.JOBS]["npc_voice"]["service"], "openai")

    def test_a_model_set_outside_the_app_is_kept(self):
        self.give("anthropic")
        with mock.patch.dict(os.environ, {"ANTHROPIC_MODEL": "claude-opus-5"}):
            self.assertEqual([self.will(j)["model"] for j in ("npc_voice", "dm_scene_idea")], ["claude-opus-5"] * 2)
            self.rung("steady", "openrouter", "ink/quill-1", 400)

    def test_a_server_of_the_dms_own_is_asked_for_no_model_it_never_heard_of(self):
        self.give("openai")
        with mock.patch.dict(os.environ, {"OPENAI_URL": connectors.OPENAI_URL + "/mine"}):
            self.assertEqual(self.will("dm_scene_idea")["model"], "gpt-4o-mini")

    def test_another_rung_for_one_press(self):
        for s in ("anthropic", "openai"):
            self.give(s)
        self.choose("npc_voice", "openai", "gpt-6-luna")
        self.assertEqual(self.press(VOICE, rung="deep").status, 200)
        self.assertEqual(self.press(VOICE).status, 200)
        self.assertEqual(self.models(), ["claude-opus-5-6", "gpt-6-luna"], "one press, and the choice is as it was")
        # What was agreed to is the other rung, so the server says no.
        cheap = self.will("npc_voice")
        res = self.post("/api/llm", {**VOICE, "rung": "deepest", "agreed": {k: cheap[k] for k in ("service", "model", "cents")}})
        self.assertEqual((res.status, res.body["askAgain"]), (409, True))
        for wrong in ("nope", "", 3, ["deep"], {"id": "deep"}):
            self.assertFalse(self.post("/api/llm", {**VOICE, "rung": wrong, "agreed": {}}).body["ok"], wrong)
        self.assertEqual(len(self.models()), 2)

    def test_the_dms_own_words_stay_here_on_every_rung(self):
        for s in ("anthropic", "openai", "openrouter"):
            self.give(s)
        self.rung("steady", "anthropic", "claude-haiku-5-5")
        self.assertEqual(self.keys({"recapAway": True}).status, 200)
        mine = [c["id"] for c in connectors.catalogue()["capabilities"] if c.get("contentClass") == "user" and c["status"] == "built"]
        self.assertIn("dm_screen_draft", mine)
        for job in mine:
            for rung in (None, *CLAUDE):
                got = connectors.plan(job, "text", rung=rung)
                self.assertIn("refusal", got, (job, rung))
                self.assertFalse(self.post("/api/llm", {"prompt": "x", "capability": job, "rung": rung,
                                                        "agreed": {"service": "anthropic", "model": "claude-opus-5-6", "cents": 1}}).body["ok"])
        self.assertEqual(self.models(), [])
        self.ollama()
        for job in mine:
            self.assertEqual({connectors.plan(job, "text", rung=r)["service"] for r in (None, "here")}, {"ollama"})

    def test_the_model_on_this_computer_is_the_dms_to_choose(self):
        self.ollama()
        with mock.patch.object(connectors, "_get_json", lambda *_a, **_k: {"models": [{"name": "small:1b"}]}):
            self.rung("here", "ollama", "small:1b")
        self.assertEqual({self.will(j)["model"] for j in ("social_cue", "npc_voice")}, {"small:1b"})

    def test_players_are_told_nothing_of_it(self):
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        self.assertIn("rungs", self.get("/api/providers", token=dm["token"]).body)
        self.assertIn("limits", self.get("/api/spend", token=dm["token"]).body)
        for token in (kim["token"], None):
            self.assertNotIn("rungs", self.get("/api/providers", token=token).body)
            self.assertNotIn("limits", self.get("/api/spend", token=token).body)

    def test_what_settings_is_told(self):
        self.give("anthropic")
        got = {r["id"]: r for r in self.get("/api/providers").body["rungs"]}
        self.assertEqual({k: r["model"] for k, r in got.items()}, CLAUDE)
        self.assertEqual({k for k, r in got.items() if r["keptDays"]}, {"deep", "deepest"})
        self.assertLess(got["quick"]["cents"], .1)
        for old in ("claude-fable-5-1", "claude-fable-5"):
            with mock.patch.dict(os.environ, {"ANTHROPIC_MODEL": old}):
                self.assertEqual(self.will("dm_scene_idea")["keptDays"], 30, old)
        # Of a model nobody knows it is not said: its price is a guess, and this would be another.
        self.assertNotIn("keptDays", connectors.price_of("anthropic", "claude-none", connectors.catalogue()["prices"]))
        rows = self.get("/api/models?rung=quick&service=anthropic").body["models"]
        self.assertEqual([r["id"] for r in rows], ["claude-haiku-5-5"])
        self.assertFalse(self.get("/api/models?rung=here&service=anthropic").body.get("ok"))


    def test_how_long_words_are_kept_is_in_every_list(self):
        self.give("anthropic")
        self.keys({"recapAway": True})
        names = ("claude-haiku-5-5", "claude-opus-5-6", "claude-fable-5-2", "claude-fable-5-1", "claude-fable-5")
        self.box.instead = ({"data": [{"id": n} for n in names]},)
        for asked in ("rung=deepest", "job=session_recap", "job=npc_voice"):
            rows = self.get(f"/api/models?{asked}&service=anthropic").body["models"]
            self.assertEqual([r.get("keptDays") for r in rows], [None, 30, 30, 30, 30], asked)

    def test_the_terms_say_when_it_is_automatic(self):
        self.ollama()
        self.assertFalse(self.will("npc_voice")["automatic"], "it stays here")
        for s in ("anthropic", "openrouter"):
            self.give(s)
        self.assertIs(self.will("npc_voice")["automatic"], True)
        self.rung("quick", "openrouter", "ink/quill-1")
        self.assertIs(self.will("npc_voice")["automatic"], False)
        self.rung("quick")
        self.choose("npc_voice", "anthropic", "claude-haiku-5-5")
        self.assertIs(self.will("npc_voice")["automatic"], False)


class HowHard(Rungs, LiveServer):
    def said(self, effort):
        real = connectors.catalogue()
        for c in real["capabilities"]:
            if c["id"] == "npc_voice":
                c.pop("effort")
                if effort:
                    c["effort"] = effort
        with mock.patch.object(connectors, "catalogue", lambda: real):
            self.assertEqual(self.press({**VOICE, "maxTokens": 100}).status, 200)
        return self.box.asked[-1][3]

    def test_a_job_says_how_hard(self):
        self.give("anthropic")
        for effort, sent in (("high", "high"), ("medium", "medium"), (None, "low"), ("wild", "low")):
            body = self.said(effort)
            self.assertEqual(body["output_config"], {"effort": sent})
            self.assertEqual(body["max_tokens"], 100 + connectors.ROOM_BY_EFFORT[sent])
            for never in ("thinking", "temperature", "tool_choice"):
                self.assertNotIn(never, body)
            self.assertEqual([m["role"] for m in body["messages"]], ["user"])


class Limits(Rungs, LiveServer):
    def limit(self, name, cents):
        self.assertEqual(self.keys({"name": name, "value": cents}).status, 200)

    def limits(self):
        return self.get("/api/spend").body["limits"]

    def setUp(self):
        super().setUp()
        self.addCleanup(spend._owed.clear)
        self.addCleanup(spend._held.clear)
        self.give("anthropic")

    def test_they_are_there_without_being_asked_for(self):
        got = self.limits()
        self.assertEqual((got["eveningCents"], got["pressCents"], got["eveningOwn"]), (100, 25, False))
        self.limit(spend.EVENING_ENV, 300)
        self.assertEqual((self.limits()["eveningCents"], self.limits()["eveningOwn"]), (300, True))
        self.keys({"name": spend.EVENING_ENV, "remove": True})
        self.assertEqual(self.limits()["eveningCents"], 100)
        self.assertEqual(self.keys({"name": spend.PRESS_ENV, "value": 0}).status, 400)

    def test_an_evening_used_up(self):
        self.spent_before(101)
        res = self.press(VOICE)
        self.assertEqual((res.status, res.body["overEvening"], self.models()), (402, True, []))
        for part in ("$1.00", "$1.01", "in the last 12 hours", "Nothing was sent", "Settings, under Helpers"):
            self.assertIn(part, res.body["error"])
        self.limit(spend.EVENING_ENV, 200)
        self.assertEqual(self.press(VOICE).status, 200)

    def test_what_would_go_over_it(self):
        self.spent_before(99.9)
        self.assertEqual(self.press(VOICE).status, 200, "a hundredth of a cent still fits")
        self.assertEqual(self.press(IDEA).status, 402)

    def test_yesterday_is_another_evening(self):
        self.spent_before(500, ago=13 * 3600)
        self.assertEqual(self.limits()["eveningSpent"], 0)
        self.assertEqual(self.press(VOICE).status, 200)

    def test_opening_the_table_does_not_begin_a_new_evening(self):
        self.spent_before(500, ago=600)
        self.assertEqual(self.press(VOICE).status, 402)
        dm = self.open_table()
        got = self.get("/api/spend", token=dm["token"]).body["limits"]
        self.assertEqual((got["eveningSpent"], "sinceTable" in got), (500, False))
        _hold, refusal = spend.reserve(.01, .01)
        self.assertIn("in the last 12 hours", refusal["error"])

    def test_a_long_press_is_held_to_what_it_will_cost(self):
        """The usual press fits, and this one is known not to."""
        long = {**IDEA, "prompt": "well " * 75000, "rung": "deepest"}
        deal = self.will("dm_scene_idea", rung="deepest")
        agreed = {**{k: deal[k] for k in ("service", "model", "cents")}, "twice": {"cents": 9999}}
        for spent, limit, name in ((98, 100, "overEvening"), (0, 98 + 100, "overBudget")):
            if spent:
                self.spent_before(spent)
            else:
                self.limit(spend.EVENING_ENV, 100_000)
                self.limit(connectors.CAP, limit)
            res = self.post("/api/llm", {**long, "agreed": agreed})
            self.assertEqual((res.status, res.body.get(name), self.models()), (402, True, []), res.body)
        self.assertEqual(spend._held, {})
        self.limit(connectors.CAP, 10_000)
        self.assertEqual(self.post("/api/llm", {**long, "agreed": agreed}).status, 200)

    def test_a_long_press_nobody_answered_counts_as_long(self):
        self.limit(spend.EVENING_ENV, 100_000)
        long = {**IDEA, "prompt": "well " * 75000, "rung": "deepest"}
        deal = self.will("dm_scene_idea", rung="deepest")
        self.box.hangs = True
        self.post("/api/llm", {**long, "agreed": {**{k: deal[k] for k in ("service", "model", "cents")}, "twice": {"cents": 9999}}})
        row = self.ledger()[-1]
        self.assertTrue(row["notKnown"])
        self.assertGreater(row["cents"], 100)

    def test_only_one_call_with_no_price_at_a_time(self):
        self.spent_before(99)
        first, refusal = spend.reserve(None, None)
        self.assertIsNone(refusal)
        none, refusal = spend.reserve(None, None)
        self.assertIsNone(none)
        self.assertIn("gives no price is under way", refusal["error"])
        priced, refusal = spend.reserve(.1, .1)
        self.assertIsNone(refusal, "one whose price is known still fits")
        spend.settle(priced)
        spend.settle(first)
        again, refusal = spend.reserve(None, None)
        self.assertIsNone(refusal)
        spend.settle(again)

    def test_calls_at_once_do_not_pass_it_together(self):
        self.spent_before(99)
        first, refusal = spend.reserve(.6, .6)
        self.assertIsNone(refusal)
        none, refusal = spend.reserve(.6, .6)
        self.assertIsNone(none)
        self.assertIn("under way", refusal["error"])
        spend.settle(first)
        self.assertEqual(spend._held, {})

    def test_what_the_disk_did_not_take_still_counts(self):
        spend.LEDGER.mkdir(parents=True)
        self.spent_before(120, ago=0)
        self.assertEqual(self.press(VOICE).status, 402)

    def test_a_cap_from_before_is_as_it_was(self):
        self.limit(connectors.CAP, 50)
        self.spent_before(51, ago=20 * 3600)
        res = self.press(VOICE)
        self.assertEqual((res.status, res.body["overBudget"], res.body["budgetCents"]), (402, True, 50))
        self.assertIn("spending cap", res.body["error"])

    def test_a_dear_press_is_asked_about_twice(self):
        self.limit(spend.PRESS_ENV, 1)
        long = {**IDEA, "prompt": "well " * 3000, "rung": "deepest"}
        deal = self.will("dm_scene_idea", rung="deepest")
        agreed = {k: deal[k] for k in ("service", "model", "cents")}
        res = self.post("/api/llm", {**long, "agreed": agreed})
        self.assertEqual((res.status, res.body["askTwice"], self.models()), (409, True, []))
        self.assertGreater(res.body["cents"], deal["cents"], "these words are longer than the price was for")
        self.assertIn("without asking again", res.body["error"])
        for wrong in (True, {}, {"cents": None}, {"cents": True}, {"cents": res.body["cents"] / 2}, {"cents": "9999"}):
            self.assertEqual(self.post("/api/llm", {**long, "agreed": {**agreed, "twice": wrong}}).status, 409, wrong)
        self.assertEqual((self.models(), spend._held), ([], {}))
        self.assertEqual(self.post("/api/llm", {**long, "agreed": {**agreed, "twice": {"cents": res.body["cents"]}}}).status, 200)
        self.assertEqual(self.post("/api/llm", {**VOICE, "agreed": self.terms("/api/llm", VOICE)}).status, 200, "a small one is not asked about")


class WhatItCost(Rungs, LiveServer):
    def answer(self, text="Fog.", stop="end_turn", **usage):
        self.box.instead = ({"content": [{"type": "text", "text": text}] if text else [], "stop_reason": stop,
                             "usage": {"input_tokens": 100, "output_tokens": 200, **usage}},)

    def setUp(self):
        super().setUp()
        self.give("anthropic")

    def test_remembered_words_have_their_own_price(self):
        self.answer(cache_read_input_tokens=1_000_000, cache_creation_input_tokens=100_000)
        for rung, cents in (("steady", .22 + 10 + 25), ("deep", .44 + 20 + 50), ("deepest", .88 + 20 + 100),
                            ("quick", .055 + 5 + 6.25)):              # over 100,000 the smallest has its dearer price
            self.limit_off()
            self.assertEqual(self.press(IDEA, rung=rung).status, 200)
            row = self.ledger()[-1]
            self.assertAlmostEqual(row["cents"], cents, msg=rung)
            self.assertEqual((row["inTokens"], row["cacheReadTokens"], row["cacheWriteTokens"], row["centsAreEstimate"]), (100, 1_000_000, 100_000, False))

    def limit_off(self):
        self.assertEqual(self.keys({"name": spend.EVENING_ENV, "value": 1_000_000}).status, 200)

    def test_none_remembered_is_as_before(self):
        self.answer(cache_read_input_tokens=0, cache_creation_input_tokens=None)
        self.press(IDEA)
        row = self.ledger()[-1]
        self.assertAlmostEqual(row["cents"], .22)
        self.assertNotIn("cacheReadTokens", row)

    def test_where_no_price_for_them_is_known_they_are_not_free(self):
        self.assertAlmostEqual(spend.tokens_cents({"inPerMTok": 100, "outPerMTok": 500}, 0, 0, 1_000_000, 1_000_000), 100 + 125)

    def test_a_long_call_on_the_smallest(self):
        price = connectors.price_of("anthropic", "claude-haiku-5-5", connectors.catalogue()["prices"])
        self.assertAlmostEqual(spend.tokens_cents(price, 100_000, 0), 1)
        self.assertAlmostEqual(spend.tokens_cents(price, 200_000, 1_000_000), 10 + 250)

    def test_an_answer_that_is_none_is_thrown_away_and_counted(self):
        for stop, part in (("refusal", "did not want to write this"), ("max_tokens", "cut short"),
                           ("schema_enforcement_failed", "not in the form")):
            self.answer("Half a sentence and th", stop)
            before = len(self.ledger())
            res = self.press(IDEA)
            self.assertEqual((res.status, res.body["ok"], res.body["stopped"]), (502, False, stop))
            self.assertIn(part, res.body["error"])
            self.assertNotIn(b"Half a sentence", res.raw)
            self.assertEqual(len(self.ledger()), before + 1)
            self.assertAlmostEqual(self.ledger()[-1]["cents"], .22)
        self.answer("", "max_tokens")
        self.assertIn("used up its room before it wrote a word", self.press(IDEA).body["error"])

    def test_the_other_services_are_cut_short_alike(self):
        for service in ("openai", "openrouter"):
            self.give(service)
            self.choose("npc_voice", service, {"openai": "gpt-6-luna", "openrouter": "ink/quill-1"}[service])
            for text, why, stopped, part in (("Half a sen", "length", "max_tokens", "cut short, so it was thrown away"),
                                             ("", "length", None, "used up its room before it wrote a word"),
                                             ("Half a sen", "content_filter", "refusal", "did not want to write this")):
                self.box.instead = ({"choices": [{"message": {"content": text}, "finish_reason": why}],
                                     "usage": {"prompt_tokens": 100, "completion_tokens": 200, "cost": .0123}},)
                before = len(self.ledger())
                res = self.press(VOICE)
                self.assertEqual((res.status, res.body["ok"], res.body.get("stopped")), (502, False, stopped), (service, why))
                self.assertIn(part, res.body["error"])
                self.assertNotIn(b"Half a sen", res.raw)
                self.assertEqual(len(self.ledger()), before + 1)
            self.box.instead = ({"choices": [{"message": {"content": "Fog."}, "finish_reason": "stop"}]},)
            self.assertEqual(self.press(VOICE).body["text"], "Fog.")

    def test_a_key_is_good_although_its_trial_was_cut_short(self):
        for service in ("anthropic", "openai"):
            self.give(service)
            self.box.instead = ({"content": [{"type": "text", "text": "Rain"}], "stop_reason": "max_tokens",
                                 "choices": [{"message": {"content": "Rain"}, "finish_reason": "length"}]},)
            body = {"prompt": "x", "capability": "connector_test", "provider": service}
            self.assertEqual(self.buy("/api/llm", body).status, 200, service)

    def test_a_whole_answer_is_kept(self):
        for stop in ("end_turn", None, ["max_tokens"]):
            self.answer(stop=stop)
            self.assertEqual(self.press(IDEA).body["text"], "Fog.")


class OnTheScreen(Rungs, words.Screens):
    def settings(self, role="dm", token=None):
        page = self.open("settings", role=role, token=token)
        page.wait_for_selector("[data-card='cap'], .keys-why")
        page.wait_for_timeout(300)
        return page

    def test_the_rungs_and_the_limits(self):
        self.give("anthropic")
        self.give("openrouter")
        page = self.settings()
        card = page.locator("[data-card='helpers']")
        self.assertEqual(card.locator(".rung-row strong").all_inner_texts(), ["Here", "Quick", "Steady", "Deep", "Deepest"])
        self.shows(page, "Claude Opus 5.6 and Claude Fable 5.2: the company keeps what is sent for up to 30 days.", "[data-card='helpers']")
        self.shows(page, "Your books stay on this computer.", "[data-card='helpers']")
        self.shows(page, "Automatic takes the first service that has a key: Anthropic first, then OpenAI. The model on this computer comes last", "[data-card='helpers']")
        self.shows(page, "An evening is the last 12 hours, whether or not the table was open.", "[data-card='helpers']")
        quick = "[data-card='rung-quick']"
        page.locator(f"{quick} select").select_option("openrouter")
        page.locator(f"{quick} input[type=search]").fill("quill")
        page.locator(f"{quick} .model-row", has_text="Ink: Quill One").click()
        self.shows(page, "Ink: Quill One, at OpenRouter", quick)
        self.assertEqual(self.on_disk()[connectors.RUNGS]["quick"]["model"], "ink/quill-1")
        self.assertIn("Automatic: Quick, Ink: Quill One", page.locator("[data-card='job-npc_voice'] option").first.inner_text())
        page.locator(f"{quick} select").select_option("auto")
        self.shows(page, "Claude Haiku 5.5, at Anthropic", quick)
        self.assertEqual(self.on_disk()[connectors.RUNGS], {})

        evening = "[data-card='limit-evening']"
        self.shows(page, "$1.00", evening)
        page.locator(f"{evening} input").fill("2.50")
        page.locator(f"{evening} button", has_text="Change").click()
        self.shows(page, "$2.50", evening)
        self.assertEqual(self.on_disk()[spend.EVENING_ENV], 250)
        page.locator(f"{evening} button", has_text="Back to $1.00").click()
        self.until(page, f"() => document.querySelector(\"{evening} .limit-now\").textContent === '$1.00'")
        small = page.evaluate("""() => [...document.querySelectorAll("[data-card='helpers'] *")].filter((n) => n.matches('p, strong, option, h3, span:not(.lvl)')
          && parseFloat(getComputedStyle(n).fontSize) < 13).map((n) => n.textContent)""")
        self.assertEqual(small, [])
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        self.assertEqual(page.crashed, [])

    def test_a_player_sees_no_helpers(self):
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        page = self.settings(role="player", token=kim["token"])
        self.assertEqual(page.locator("[data-card='helpers']").count(), 0)

    def test_without_a_table_they_are_where_the_keys_are(self):
        self.give("anthropic")
        page = self.settings(role="player")
        self.assertEqual([page.locator(f"[data-card='{n}']").count() for n in ("cap", "limit-evening", "rung-quick")], [1, 1, 1])

    def test_a_recap_model_says_how_long_the_words_are_kept(self):
        self.give("anthropic")
        self.keys({"recapAway": True})
        self.box.instead = ({"data": [{"id": "claude-fable-5-1", "display_name": "Old Fable"}]},)
        page = self.settings()
        row = "[data-card='job-session_recap']"
        page.locator(f"{row} select").select_option("anthropic")
        self.shows(page, "The company keeps what is sent for up to 30 days", f"{row} .model-row")
        page.locator(f"{row} .model-row").click()
        page.wait_for_selector(f"{row} .job-model")
        self.shows(page, "The company keeps what is sent for up to 30 days", row)

    def test_a_dear_press_asks_twice_and_a_no_sends_nothing(self):
        self.give("anthropic")
        self.keys({"name": spend.PRESS_ENV, "value": 1})
        page = self.settings()
        ask = """async (answers) => { const m = await import('/core/providers.js'); window.asked = [];
          window.confirm = (t) => { window.asked.push(t); return answers[window.asked.length - 1]; };
          const r = await m.onTerms('dm_scene_idea', (agreed) => m.generateText({ agreed, capability: 'dm_scene_idea', prompt: 'well '.repeat(3000), rung: 'deepest' }),
            { rung: 'deepest', always: true, words: 'well' });
          return [r.ok, r.reason || '', window.asked]; }"""
        ok, why, asked = page.evaluate(ask, [True, False])
        self.assertEqual((ok, why, len(asked), self.models()), (False, "Nothing was sent.", 2, []))
        self.assertIn("Anthropic (Claude Fable 5.2)", asked[0])
        self.assertIn("a service with a key comes before the model on this computer", asked[0])
        self.assertIn("The company keeps what is sent for up to 30 days", asked[0])
        self.assertIn("without asking again", asked[1])
        ok, why, asked = page.evaluate(ask, [True, True])
        self.assertEqual((ok, len(asked), self.models()), (True, 2, ["claude-fable-5-2"]), why)


if __name__ == "__main__":
    unittest.main()
