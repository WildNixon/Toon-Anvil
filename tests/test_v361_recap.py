"""A recap may leave this computer, once the DM has turned that on. Nothing else may.

The services are the stand-in of test_v36_keys: no real key, no real service.
"""
from __future__ import annotations

import json
import unittest

from tests._harness import LiveServer
import connectors
import spend
import tests.test_v36_keys as keys
import tests.test_words as words

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

MINE = "Kim met Ilse. SECRETTRAITOR waits under the bell."
ASK = {"prompt": MINE, "capability": "session_recap"}
CHOICE = {"service": "openrouter", "model": "ink/quill-1", "name": "Ink: Quill One", "cents": 0.6}
MET = {"id": "e1", "ts": "2026-12-20T10:00:00.000Z", "type": "npc_met", "characterId": "kim", "campaignId": "c", "v": 2, "cat": "rp",
       "summary": "met", "payload": {"name": "Ilse"}}


class Recaps(keys.Kept):
    def setUp(self):
        super().setUp()
        for s in ("openrouter", "anthropic", "openai"):
            self.give(s)

    def switch(self, on):
        res = self.keys({"recapAway": on})
        self.assertEqual((res.status, res.body), (200, {"ok": True}))

    def by_hand(self, jobs):
        self.file.write_text(json.dumps({**self.on_disk(), "TOON_ANVIL_JOBS": jobs}), encoding="utf-8")

    def sent(self):
        return [b for _w, p, _k, b in self.box.asked if p in ("chat/completions", "messages")]

    def terms(self, path, body, token=None):
        """As the page does it: the price is for words as long as these."""
        size = len(((body.get("system") or "") + (body.get("prompt") or "")).encode())
        deal = self.get(f"/api/providers?letters={size}", token=token).body["willDo"][body["capability"]]
        return {k: deal[k] for k in ("service", "model", "cents")} if "service" in deal else None


class TheServerHoldsIt(Recaps, LiveServer):
    def assert_stays(self, **more):
        good = {k: CHOICE[k] for k in ("service", "model", "cents")}
        for extra in ({}, {"agreed": good}, {"provider": "openrouter", "agreed": good}, {"provider": "anthropic", "agreed": {"service": "anthropic", "model": "claude-sonnet-5-6", "cents": 0.6}},
                      {"recapAway": True, "agreed": good}):
            res = self.post("/api/llm", {**ASK, **more, **extra})
            self.assertFalse(res.body["ok"], res.raw)
        self.assertEqual((self.sent(), self.ledger()), ([], []))

    def test_off_for_everybody_who_never_touched_it(self):
        said = self.get("/api/providers").body
        self.assertIs(said["recapAway"], False)
        self.assertEqual([c["providers"] for c in said["capabilities"] if c["id"] == "session_recap"], [["ollama"]])
        self.assert_stays()
        self.assertEqual(self.keys({"job": "session_recap", **CHOICE}).status, 400)
        self.assertEqual(self.get("/api/models?job=session_recap&service=openrouter").status, 502)

    def test_off_with_a_choice_written_by_hand_and_with_an_odd_switch(self):
        for odd in (None, False, 0, 1, "true", "on", [True], {"on": True}):
            self.by_hand({"session_recap": CHOICE, "recapAway": odd})
            self.assertIs(self.get("/api/providers").body["recapAway"], False, odd)
            self.assert_stays()
        self.assertIn("Recaps stay on this computer", self.post("/api/llm", ASK).body["error"])
        for jobs in ([True], "recapAway", 5):
            self.by_hand(jobs)
            self.assert_stays()
        self.file.write_text('{"TOON_ANVIL_JOBS": {"recapAway": true', encoding="utf-8")
        self.assert_stays()

    def test_the_switch_goes_through_the_guarded_door(self):
        for bad in (None, 1, "true", [], {}):
            self.assertEqual(self.keys({"recapAway": bad}).status, 400)
        self.assertEqual(self.post("/api/keys", {"recapAway": True}).status, 403)
        self.assertEqual(self.keys({"recapAway": True}, headers={"Origin": "http://evil.example"}).status, 403)
        self.assertEqual(self.keys({"recapAway": True}, headers=keys.FAR).status, 403)
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        self.assertEqual(self.keys({"recapAway": True}, token=kim["token"]).status, 403)
        self.assertNotIn("TOON_ANVIL_JOBS", self.on_disk())
        self.assertNotIn("recapAway", self.get("/api/providers", token=kim["token"]).body)

    def test_turning_it_on_sends_nothing_and_chooses_nobody(self):
        self.choose("npc_voice", "openrouter", "ink/quill-1")
        self.switch(True)
        self.assertEqual(self.on_disk()["TOON_ANVIL_JOBS"]["recapAway"], True)
        self.assertIn("npc_voice", self.on_disk()["TOON_ANVIL_JOBS"])
        self.assertIn("refusal", self.get("/api/providers").body["willDo"]["session_recap"])
        self.assert_stays()

    def test_on_and_chosen_it_goes_there_as_agreed(self):
        self.switch(True)
        self.choose("session_recap", "openrouter", "ink/quill-1")
        self.assertEqual(self.post("/api/llm", ASK).status, 409, "and not without an agreement")
        res = self.buy("/api/llm", {**ASK, "maxTokens": 500})
        self.assertEqual((res.status, res.body["provider"]), (200, "openrouter"))
        body, = self.sent()
        self.assertEqual((body["model"], body["messages"], body["provider"]),
                         ("ink/quill-1", [{"role": "user", "content": MINE}], {"data_collection": "deny"}))
        self.assertAlmostEqual(self.ledger()[0]["cents"], 1.23)

    def test_every_other_job_with_your_own_words_stays_whatever_it_says(self):
        self.switch(True)
        theirs = [c["id"] for c in connectors.catalogue()["capabilities"] if c.get("contentClass") == "user" and c["id"] not in connectors.RECAP_JOBS]
        self.assertLessEqual({"social_cue"}, set(theirs))
        self.assertGreaterEqual(len(theirs), 2)
        real = connectors.catalogue()
        for c in real["capabilities"]:
            if c["id"] in theirs:
                c.update(status="built", providers=["ollama", "openrouter", "anthropic", "openai"])
        with keys.mock.patch.object(connectors, "catalogue", lambda: real):
            for job in theirs:
                self.assertEqual(self.keys({"job": job, "service": "openrouter", "model": "ink/quill-1"}).status, 400)
                self.by_hand({"recapAway": True, job: CHOICE})
                self.assert_stays(capability=job)

    def test_off_again_lets_the_chosen_service_go(self):
        self.switch(True)
        self.choose("session_recap", "openrouter", "ink/quill-1")
        agreed = self.terms("/api/llm", ASK)
        self.switch(False)
        self.assertEqual(self.on_disk()["TOON_ANVIL_JOBS"], {})
        self.assertFalse(self.post("/api/llm", {**ASK, "agreed": agreed}).body["ok"], "agreed to before it was turned off")
        self.assert_stays()

    def test_a_long_one_costs_what_its_length_costs(self):
        self.switch(True)
        self.choose("session_recap", "openrouter", "ink/quill-1")
        long = {"prompt": "x" * 15000, "capability": "session_recap", "maxTokens": 5000}
        short, dear = self.terms("/api/llm", ASK), self.terms("/api/llm", long)
        self.assertAlmostEqual(short["cents"], 0.6)            # 500 in at 2, 500 out at 10 dollars a million
        self.assertAlmostEqual(dear["cents"], 6.0)
        self.assertEqual(self.post("/api/llm", {**long, "agreed": short}).status, 409)
        self.assertEqual(self.keys({"name": connectors.CAP, "value": 5}).status, 200)
        self.assertEqual(self.buy("/api/llm", long).status, 402)
        self.assertEqual(self.sent(), [])
        self.assertEqual(self.keys({"name": connectors.CAP, "value": 100}).status, 200)
        self.assertEqual(self.buy("/api/llm", long).status, 200)
        self.assertEqual(self.sent()[0]["max_tokens"], 5000 + connectors.THINKING_ROOM)
        self.assertEqual(spend._held, {})
        # No other job may ask for that much.
        self.choose("npc_voice", "openrouter", "ink/quill-1")
        self.post("/api/llm", {"prompt": "x", "capability": "npc_voice", "maxTokens": 99999, "agreed": keys.Kept.terms(self, "/api/llm", {"capability": "npc_voice"})})
        self.assertEqual(self.sent()[-1]["max_tokens"], 2000 + connectors.THINKING_ROOM)


class OnTheScreen(Recaps, words.Screens):
    settings, card, pick = keys.OnTheScreen.settings, keys.OnTheScreen.card, keys.OnTheScreen.pick

    def setUp(self):
        super().setUp()
        self.post("/api/events", [{**MET, "id": "e0", "ts": "2026-12-20T09:59:00.000Z", "type": "session_start", "payload": {}}, MET])

    def chosen(self):
        self.switch(True)
        self.choose("session_recap", "openrouter", "ink/quill-1")
        self.box.asked.clear()

    def prep(self, text=MINE):
        page = self.open("dm-prep", role="dm")
        page.get_by_role("button", name="Write a recap").click()
        box = page.get_by_label("The recap", exact=True)
        box.wait_for()
        box.fill(text)
        box.blur()
        page.wait_for_timeout(400)
        return page

    def smooth(self, page):
        page.get_by_role("button", name="Smooth the words").click()
        page.locator(".recap-ask").wait_for()
        return page.locator(".recap-ask")

    def test_the_switch_and_the_choice(self):
        page = self.settings()
        row = self.card(page, "job-session_recap")
        flip = row.get_by_role("switch")
        self.assertEqual((flip.get_attribute("aria-checked"), row.locator("option").count()), ("false", 2))
        for part in ("can hold what the players have not found out", "may keep a copy for a while", "not to use services that train on them"):
            self.assertIn(part, row.inner_text())
        flip.click()
        self.until(page, "() => document.querySelector(\"[data-act='recap-away']\").getAttribute('aria-checked') === 'true'")
        self.assertEqual((row.locator("option").count(), row.locator("select").input_value()), (5, "auto"))
        self.assertEqual(self.sent(), [])
        self.pick(page, "session_recap", "openrouter", "quill", "Ink: Quill One")
        flip.click()
        self.until(page, "() => window.said.some((s) => s.includes('OpenRouter is not used for them any more'))")
        self.assertEqual((row.locator("option").count(), row.locator("select").input_value()), (2, "auto"))
        self.assertEqual(page.crashed, [])

    def test_no_button_without_anybody_to_do_it(self):
        self.switch(True)
        self.assertEqual(self.prep().get_by_role("button", name="Smooth the words").count(), 0)

    def test_the_dm_reads_the_exact_words_and_sends_them(self):
        self.chosen()
        page = self.prep()
        box = page.get_by_label("The recap", exact=True)
        long = MINE + "\n\n" + "And it rained on the quay. " * 150 + "THE END"
        box.fill(long)
        ask = self.smooth(page)
        self.assertEqual(ask.locator(".recap-words").evaluate("(n) => n.textContent"), long)
        for part in ("OpenRouter (Ink: Quill One)", "It costs: about 1.7 cents"):
            self.assertIn(part, ask.inner_text())
        self.assertEqual(self.sent(), [], "nothing before the yes")
        ask.get_by_role("button", name="Send them").evaluate("(b) => { b.click(); b.click(); }")
        self.shows(page, "Written by OpenRouter (Ink: Quill One), for about 1.2 cents.", ".recap-offer")
        body, = self.sent()
        self.assertEqual(body["messages"][1]["content"], long)
        self.assertNotIn("model on this computer", page.locator(".recap-offer").inner_text())
        page.get_by_role("button", name="Use this").click()
        self.until(page, "() => document.querySelector('.recap-write textarea').value === 'Rain on the quay.'")
        self.assertEqual(page.crashed, [])

    def test_no_sends_nothing_and_neither_does_walking_away(self):
        self.chosen()
        page = self.prep()
        self.smooth(page).get_by_role("button", name="Do not send").click()
        self.until(page, "() => window.said.some((s) => s.includes('Nothing was sent.'))")
        self.assertEqual(page.locator(".recap-ask").count(), 0)
        self.smooth(page)
        page.evaluate("() => { location.hash = '#lobby'; }")
        page.wait_for_selector("main [data-rendered='lobby'] button:visible")
        page.evaluate("() => { location.hash = '#dm-prep'; }")
        page.get_by_label("The recap", exact=True).wait_for()
        page.wait_for_timeout(500)
        self.assertEqual((page.locator(".recap-ask").count(), self.sent()), (0, []))
        self.assertTrue(page.get_by_role("button", name="Smooth the words").is_enabled())

    def test_turned_off_between_the_question_and_the_yes(self):
        self.chosen()
        page = self.prep()
        ask = self.smooth(page)
        self.switch(False)
        ask.get_by_role("button", name="Send them").click()
        self.until(page, "() => window.said.some((s) => /your own writing/.test(s))")
        self.assertEqual((self.sent(), self.ledger()), ([], []))
        self.assertEqual(page.get_by_label("The recap", exact=True).input_value(), MINE)

    def test_another_model_chosen_meanwhile_is_asked_about_anew(self):
        self.chosen()
        page = self.prep()
        ask = self.smooth(page)
        self.choose("session_recap", "openrouter", "mass/m-7")
        ask.get_by_role("button", name="Send them").click()
        self.shows(page, "OpenRouter (Mass: Number 7)", ".recap-ask")
        self.assertEqual(self.sent(), [])
        ask.get_by_role("button", name="Send them").click()
        self.shows(page, "Written by OpenRouter (Mass: Number 7)", ".recap-offer")
        self.assertEqual([b["model"] for b in self.sent()], ["mass/m-7"])

    def test_the_model_on_this_computer_is_not_asked_about(self):
        def ollama(url, payload, headers, timeout=0):
            self.assertIn("/api/generate", url)
            self.box.asked.append(("ollama", "api/generate", "", payload))
            return {"response": "Smooth.", "prompt_eval_count": 1, "eval_count": 1, "done_reason": "length"}
        self.patch(keys.mock.patch.object(connectors, "_reachable_all", lambda urls, **_k: {u: "11434" in u for u in urls}))
        self.patch(keys.mock.patch.object(connectors, "_post_json", ollama))
        self.switch(True)
        page = self.prep()
        page.get_by_role("button", name="Smooth the words").click()
        self.shows(page, "Written by the model on this computer. Read it before you use it. It stopped before the end", ".recap-offer")
        self.assertEqual(page.locator(".recap-ask").count(), 0)
        self.assertEqual(self.sent(), [])

    def test_an_ollama_on_another_computer_is_read_first_and_named(self):
        """It is free, and the words leave all the same."""
        def ollama(url, payload, headers, timeout=0):
            self.box.asked.append(("ollama", "api/generate", "", payload))
            return {"response": "Smooth.", "prompt_eval_count": 1, "eval_count": 1, "done_reason": "stop"}
        self.patch(keys.mock.patch.dict("os.environ", {"OLLAMA_URL": "http://192.0.2.7:11434", "OLLAMA_MODEL": "small:1b"}))
        self.patch(keys.mock.patch.object(connectors, "_reachable_all", lambda urls, **_k: {u: "11434" in u for u in urls}))
        self.patch(keys.mock.patch.object(connectors, "_ollama_rows", lambda fresh=False: [{"name": "small:1b"}]))
        self.patch(keys.mock.patch.object(connectors, "_post_json", ollama))
        self.switch(True)
        self.choose("session_recap", "ollama", "small:1b")
        away = lambda: [p for w, _p, _k, p in self.box.asked if w == "ollama"]
        page = self.prep()
        ask = self.smooth(page)
        self.assertIn("SECRETTRAITOR", ask.locator(".recap-words").inner_text())
        for part in ("These words go to Ollama", "on another computer", "It is free."):
            self.assertIn(part, ask.inner_text())
        self.assertNotIn("The company", ask.inner_text())
        self.assertEqual(away(), [], "nothing before the yes")
        ask.get_by_role("button", name="Send them").click()
        self.shows(page, "on another computer. Read it before you use it.", ".recap-offer")
        self.assertNotIn("model on this computer", page.locator(".recap-offer").inner_text())
        self.assertEqual(len(away()), 1)


if __name__ == "__main__":
    unittest.main()
