"""The helper at the side of the DM's desk, and what it has cost (modes/dm/helper.js, ui/meter.js).

With a stand-in for the services: what is offered when, what leaves this
computer, that one press sends once, that a draft waits until the DM keeps it,
and its keys. And that a player gets none of it.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import unittest
from unittest import mock

import tests.test_scene_screens as scenes
import tests.test_words as words
from tests._harness import connectors
from tests.test_handouts import suggestion
from tests.test_helpers_rungs import Rungs
from tests.test_screen import APP, BELL, Bell
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

ASK = "[data-keep='helper:ask']"
DRAFT = ".helper-draft"
FOLD = "[data-keep='helper:fold']"
HERE = {"service": "ollama", "label": "Ollama", "model": "m", "name": "m", "cents": 0, "paid": False, "rung": "here"}


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Numbers(unittest.TestCase):
    def js(self, file, body):
        fake = ("globalThis.localStorage = { getItem: () => null, setItem() {} }; globalThis.document = { addEventListener() {}, createElement: () => ({}), querySelector: () => null };"
                "globalThis.addEventListener = () => {}; globalThis.window = globalThis; globalThis.location = { hash: '', origin: 'http://x' };")
        code = f"{fake} const m = await import({json.dumps((APP / file).as_uri())}); const pages = {json.dumps(BELL)}; console.log(JSON.stringify((() => {{ {body} }})()));"
        # Not on the command line: Windows has room there for 32,000 letters.
        got = subprocess.run(["node", "--input-type=module", "-"], input=code, capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-1500:])
        return json.loads(got.stdout.splitlines()[-1])

    def test_a_number_of_the_models_own_is_seen(self):
        got = self.js("core/screen.js", """const odd = (a, b) => m.oddNumber(a, b)?.kind || null;
          return [odd('A DC 19 check.', 'DC 14'), odd('A Difficulty Class of 14.', 'DC 14'), odd('It has 40 hit points.'), odd('Hit points: 40'), odd('It costs 25 gp.', '5 gp'), odd('It costs 1,500 gp', '1500 gold'),
            odd('Three guards at 9 in the evening.'), m.oddNumber('It has 44 HP left').words];""")
        self.assertEqual(got, ["a DC", None, "hit points", "hit points", "a price", None, None, "44 HP"])

    def test_a_number_said_with_a_verb_is_seen_too(self):
        got = self.js("core/screen.js", """return ['The DC is 19.', 'The Difficulty Class is 19', 'DC to climb is 19', 'The save DC becomes 25', 'raise its hit points by 30', 'It has 30 more hit points',
            'The DC is 14.', 'Beat the DC and run to 3 boats', 'Roll against the DC. 3 guards come', 'When its hit points drop to 0 it falls'].map((x) => m.oddNumber(x, 'DC 14')?.kind || null);""")
        self.assertEqual(got, ["a DC"] * 4 + ["hit points"] * 2 + [None] * 4)

    def test_every_free_rule_may_say_its_own_numbers(self):
        rules = json.loads((APP / "data/compendium/glossary.json").read_text(encoding="utf-8"))
        rules = {g["name"]: g["text"] for g in (rules if isinstance(rules, list) else rules["entries"])}
        got = self.js("core/screen.js", f"""const r = {json.dumps(rules)};
          return [m.oddNumber('Make a Constitution save, DC 10 or half the damage.', r.Concentration), m.oddNumber('The usual DC is 15.', r.Influence), m.oddNumber('DC 12', r.Concentration)?.words,
            Object.entries(r).filter(([, t]) => m.oddNumber(m.bare(t), m.bare(t))).length];""")
        self.assertEqual(got, [None, None, "DC 12", 0])

    def test_the_scene_gives_its_numbers(self):
        got = self.js("core/screen.js", "const t = m.numbersOf(pages.find((p) => p.id === 'ch1'), 1); return [m.oddNumber('DC 14', t), m.oddNumber('DC 27', t).words, m.madeOf(null), Object.keys(m.madeOf({ rung: 'Quick', bad: 1 }).made)];")
        self.assertEqual(got, [None, "DC 27", {}, ["rung", "from"]])


class Card(Rungs, Bell):
    """With a key for a service, on the real server, and a stand-in behind it."""

    def helper(self, scene="ch1", tab="Out", run=False, key=True):
        if key:
            self.give("anthropic")
        page = self.desk()
        page.set_viewport_size({"width": 1366, "height": 768})
        page.evaluate("() => { window.asks = []; window.confirm = (t) => { window.asks.push(t); return true; }; }")
        page.wait_for_selector(".helper-do:enabled" if key else ".helper")
        page.select_option("[data-keep='scr:scene']", scene)
        self.until(page, "(s) => document.querySelector(\"[data-keep='scr:scene']\").value === s", scene)
        if run:
            page.click("[data-keep='scr:run']")
        self.tab(page, tab)
        return page

    def local(self, page, answer="A gull sits on the bell.", mixed=False):
        """A model on this computer. `mixed`: only for what may not leave it."""
        self.asked = []
        def llm(r):
            self.asked.append(r.request.post_data_json)
            r.fulfill(json={"ok": True, "provider": "ollama", "text": answer})
        def said(r):
            got = self.get(r.request.url.split(str(self.port))[1]).body
            got["providers"]["ollama"]["configured"] = True
            here = "rung=here" in r.request.url
            for c in got["capabilities"]:
                if c["kind"] == "llm" and (here or not mixed or c.get("contentClass") == "user"):
                    got["willDo"][c["id"]] = HERE
            r.fulfill(json=got)
        page.route("**/api/llm", llm)
        page.route("**/api/providers*", said)
        page.reload()
        page.wait_for_selector(".helper-do:enabled")

    def sent(self):
        return [b for _w, p, _k, b in self.box.asked if p == "messages"]

    def offers(self, page):
        return page.eval_on_selector_all(".helper-offer", "(all) => all.filter((n) => n.offsetParent).map((n) => n.dataset.offer)")

    def ask(self, page, text):
        page.fill(ASK, text)
        page.press(ASK, "Enter")

    def hand(self, page):
        self.until(page, "() => document.activeElement?.matches?.('.is-draft')")

    def log_line(self, line):
        with (self.sandbox.data / "events.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")

    # ---- what it offers, and what it says of it

    def test_at_most_three_and_each_says_its_terms(self):
        page = self.helper()
        for tab in ("Main", "Combat", "Out", "Talk", "Campaign"):
            self.tab(page, tab)
            page.wait_for_selector(".helper-do")
            offers = page.locator(".helper-do")
            self.assertTrue(1 <= offers.count() <= 3, tab)
            for words_ in offers.all_inner_texts():
                self.assertRegex(words_, r"(Quick|Steady), (about [\d.]+|less than 0\.01) cents?\. Sends only ")
        self.assertIn("Sends only what you type", page.inner_text(".helper-terms"))
        self.assertIn("Anthropic", page.inner_text(".helper"))
        self.assertIn("chosen by itself", page.inner_text(".helper"))
        self.assertEqual(self.sent(), [], "looking sends nothing")
        self.assertEqual(page.crashed, [])

    def test_in_a_session_only_the_quick_ones(self):
        page = self.helper(tab="Main")
        page.set_viewport_size({"width": 1920, "height": 1080})
        self.until(page, "() => [...document.querySelectorAll('.helper-offer')].filter((n) => n.offsetParent).some((n) => n.dataset.offer.startsWith('idea-'))")
        page.click("[data-keep='scr:start']")
        self.until(page, "() => document.querySelector(\"[data-keep='scr:close']\")")
        page.click("[data-keep='scr:setup']")
        self.tab(page, "Combat")
        self.assertEqual([o for o in self.offers(page) if o.startswith("idea-")], [])
        page.click("[data-keep='helper:more']")
        self.until(page, "() => [...document.querySelectorAll('.helper-offer')].filter((n) => n.offsetParent).some((n) => n.dataset.offer === 'idea-foe')")
        self.assertIn("It takes longer", page.inner_text("[data-offer='idea-foe']"))
        before = page.inner_text("[data-offer='rule']")
        page.click("[data-keep='helper:rung:deep']")
        self.until(page, "() => /Deep, about/.test(document.querySelector(\"[data-offer='rule']\").textContent)")
        self.assertNotEqual(before, page.inner_text("[data-offer='rule']"))
        self.assertIn("the table waits", page.inner_text(".helper-rungs"))
        self.assertEqual(page.crashed, [])

    def test_set_up_pressed_while_the_session_begins_stays(self):
        page = self.helper(tab="Main")
        held = []
        page.route("**/api/events", lambda r: held.append(r) if r.request.method == "POST" and "session_start" in (r.request.post_data or "") else r.continue_())
        page.click("[data-keep='scr:start']")
        page.wait_for_selector("[data-keep='scr:close']")
        self.until(page, "() => document.querySelector(\"[data-keep='scr:run']\").getAttribute('aria-pressed') === 'true'")
        for _ in range(100):
            if held:
                break
            page.wait_for_timeout(50)
        page.click("[data-keep='scr:setup']")
        for r in held:
            r.continue_()
        page.wait_for_timeout(500)
        self.assertEqual((len(held), page.get_attribute("[data-keep='scr:setup']", "aria-pressed")), (1, "true"))
        self.assertEqual(page.crashed, [])

    def test_without_a_model_it_says_how_to_get_one_once(self):
        page = self.helper(key=False)
        page.wait_for_selector(".helper-missing")
        self.assertIn("No model is set up", page.inner_text(".helper"))
        self.assertEqual((page.locator(".helper-do").count(), page.locator(ASK).count()), (0, 0))
        page.click("[data-keep='helper:quiet']")
        page.reload()
        page.wait_for_selector(".helper")
        page.wait_for_timeout(800)
        self.assertEqual(page.locator(".helper-missing").count(), 0)
        page.click("[data-keep='helper:own']")
        self.came(lambda: bool(self.disk("pages", "ch1").get("run", {}).get("lines")), True)
        self.assertEqual({x["by"] for x in self.disk("pages", "ch1")["run"]["lines"]}, {"app"})

    # ---- what leaves this computer

    def test_only_the_question_goes_and_once(self):
        page = self.helper()
        self.box.text = "A gull sits on the bell and will not move."
        page.fill(ASK, "What sits on the roof?")
        page.evaluate("""() => { const n = document.querySelector("[data-keep='helper:ask']"), b = document.querySelector("[data-keep='helper:send:ask']");
          n.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })); n.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })); b.click(); }""")
        page.wait_for_selector(DRAFT)
        page.wait_for_timeout(400)
        body, = self.sent()
        self.assertEqual(body["messages"][-1]["content"], "What sits on the roof?")
        for word in ("Salt Bell", "Bell Tower", "cracked bell", "Orla", "rope hangs"):
            self.assertNotIn(word, json.dumps(body))
        self.assertEqual(page.evaluate("window.asks"), [], "the terms stood beside the box")
        said = page.inner_text(DRAFT)
        for word in ("A model wrote this", "You asked: What sits on the roof?", "A gull sits", "Quick", "second", "cents", "Made from your question"):
            self.assertIn(word, said)
        self.assertEqual([r["capability"] for r in self.ledger()], ["dm_ask"])

    def test_the_field_of_the_tab_sends_the_scene_once_a_service_may_read_the_books(self):
        field = "[data-keep='helper:scene']"
        page = self.helper()
        page.fill(field, "What sits on the roof?")
        page.press(field, "Enter")
        page.wait_for_selector(DRAFT)
        body, = self.sent()
        self.assertNotIn("cracked bell", json.dumps(body))
        self.assertIn("Not the scene", page.inner_text(".helper-here-terms"))
        # The DM's own switch in Settings lets the scene go, and the server holds the job to it.
        self.assertEqual(self.keys({"booksAway": True}).status, 200)
        page.reload()
        page.wait_for_selector(field)
        self.until(page, "() => /sent the scene too/.test(document.querySelector('.helper-here-terms').textContent)")
        page.fill(field, "Who rang it last?")
        page.press(field, "Enter")
        self.came(lambda: len(self.sent()), 2)
        self.assertIn("cracked bell", json.dumps(self.sent()[-1]))
        self.assertIn("Who rang it last?", self.sent()[-1]["messages"][-1]["content"])
        # What it cost is written down once the answer is back, a moment after the service heard the question.
        self.came(lambda: [r["capability"] for r in self.ledger()], ["dm_ask", "dm_ask_book"])
        self.assertEqual(self.keys({"booksAway": False}).status, 200)
        self.assertIsNone(self.will("dm_ask_book").get("service"), "without the switch it stays on this computer")

    def test_a_model_here_reads_the_scene_too(self):
        page = self.helper()
        self.local(page)
        self.assertIn("It reads the scene too", page.inner_text(".helper-terms"))
        self.ask(page, "What sits on the roof?")
        page.wait_for_selector(DRAFT)
        body, = self.asked
        self.assertIn("cracked bell", body["prompt"])
        self.assertIn("What sits on the roof?", body["prompt"])
        self.assertIn("Made from your question and The Bell Tower", page.inner_text(DRAFT))
        self.assertEqual(self.sent(), [])

    def test_this_computer_by_one_press(self):
        page = self.helper()
        self.local(page, mixed=True)
        self.assertIn("Quick, ", page.inner_text(".helper-terms"))
        page.click("[data-keep='helper:here']")
        self.until(page, "() => /Here, free/.test(document.querySelector('.helper-terms').textContent)")
        self.ask(page, "Who rings it?")
        page.wait_for_selector(DRAFT)
        self.assertEqual((self.asked[0]["rung"], "cracked bell" in self.asked[0]["prompt"]), ("here", True))
        page.reload()
        page.wait_for_selector("[data-keep='helper:here'][aria-pressed='true']")

    def test_an_idea_waits_for_words_and_sends_those(self):
        page = self.helper()
        self.box.text = "NAME: The Low Vault\n1. Gate | mud | 2\n2. Well | rope |"
        page.click("[data-keep='helper:do:idea-map']")
        page.wait_for_selector("[data-keep='helper:idea-map']")
        self.assertEqual(self.sent(), [])
        page.fill("[data-keep='helper:idea-map']", "a flooded vault")
        page.press("[data-keep='helper:idea-map']", "Enter")
        page.wait_for_selector("[data-idea='map']")
        sent = json.dumps(self.sent())
        self.assertIn("a flooded vault", sent)
        for word in ("Salt Bell", "Bell Tower", "cracked bell", "Orla"):
            self.assertNotIn(word, sent)
        self.assertIn("Made from your few words", page.inner_text("[data-idea='map']"))
        self.assertEqual(self.disk("pages", "ch1")["ideas"][0]["made"]["rung"], "Steady")

    def test_a_dearer_price_than_was_shown_is_asked_about(self):
        page = self.helper()
        self.give("openrouter")
        self.rung("quick", "openrouter", "ink/quill-1")
        page.evaluate("() => { window.confirm = (t) => { window.asks.push(t); return false; }; }")
        self.ask(page, "What sits on the roof?")
        page.wait_for_selector(".helper .is-trouble")
        self.assertIn("Nothing was sent", page.inner_text(".helper"))
        self.assertIn("What sits on the roof?", page.evaluate("window.asks")[0])
        self.assertEqual(self.sent(), [])

    def test_the_limit_of_the_evening_holds(self):
        page = self.helper()
        self.spent_before(5000)
        self.ask(page, "What sits on the roof?")
        page.wait_for_selector(".helper .is-trouble")
        self.assertEqual(self.sent(), [])
        self.assertEqual(page.locator(DRAFT).count(), 0)

    def test_at_the_limit_there_is_no_press(self):
        self.spent_before(5000)
        self.give("anthropic")
        page = self.helper(key=False)
        self.until(page, "() => /has no room for this/.test(document.querySelector('.helper-terms')?.textContent)")
        self.assertIn("Tonight's limit of $1.00", page.inner_text(".helper-terms"))
        self.assertEqual(page.locator(".helper-do").count(), 0)
        page.fill(ASK, "What sits on the roof?")
        self.assertTrue(page.is_disabled("[data-keep='helper:send:ask']"))
        page.press(ASK, "Enter")
        page.click("[data-keep='helper:more']")
        page.wait_for_timeout(300)
        self.assertEqual((page.locator(".helper-do").count(), self.sent(), page.input_value(ASK)), (0, [], "What sits on the roof?"))
        self.assertEqual(page.crashed, [])

    def test_a_draft_at_the_limit_has_no_other_one(self):
        page = self.helper()
        self.box.text = "A gull sits on the bell."
        self.ask(page, "What sits on the roof?")
        page.wait_for_selector(DRAFT)
        self.assertEqual(page.locator(f"{DRAFT} button", has_text="Another").count(), 1)
        self.spent_before(5000)
        page.reload()
        self.until(page, "() => document.querySelector('.helper-draft') && ![...document.querySelectorAll('.helper-draft button')].some((b) => /Another/.test(b.textContent))")

    def test_this_computers_model_is_off(self):
        """Nothing goes to a service instead, it says why, and the way back is there."""
        page = self.helper()
        page.evaluate("() => localStorage.setItem('toonanvil.helper', JSON.stringify({ here: true }))")
        page.reload()
        self.until(page, "() => /it does not run now/.test(document.querySelector('.helper-terms')?.textContent)")
        self.assertTrue(page.is_disabled("[data-keep='helper:send:ask']"))
        page.click("[data-keep='helper:here'][aria-pressed='true']")
        page.wait_for_selector(".helper-do:enabled")
        self.assertIn("Quick", page.inner_text(".helper-terms"))
        self.ask(page, "What sits on the roof?")
        page.wait_for_selector(DRAFT)

    # ---- another one

    def test_another_is_on_the_terms_of_the_draft(self):
        page = self.helper(tab="Talk")
        self.box.text = "A tall woman with ink on her hands."
        page.click("[data-keep='helper:do:npc']")
        self.hand(page)
        page.click("[data-keep='helper:more']")
        page.click("[data-keep='helper:rung:deep']")
        self.until(page, "() => /Deep, about/.test(document.querySelector(\"[data-offer='npc']\").textContent)")
        self.box.text = "A short man with a lamp."
        page.focus(DRAFT)
        page.keyboard.press("r")
        self.until(page, "() => /lamp/.test(document.querySelector('.helper-draft')?.textContent)")
        self.assertEqual(self.models(), ["claude-haiku-5-5"] * 2)
        self.assertEqual(page.evaluate("window.asks"), [])
        self.assertEqual(page.get_attribute("[data-keep='helper:rung:deep']", "aria-pressed"), "true", "the next press of the card is still the one picked")
        # Another model stands behind that rung now: its price was never seen.
        self.give("openrouter")
        self.rung("quick", "openrouter", "ink/quill-1")
        page.reload()                # the card knows the new price, the draft still says the old one
        page.wait_for_selector(".helper-do:enabled")
        page.evaluate("() => { window.asks = []; window.confirm = (t) => { window.asks.push(t); return false; }; }")
        page.focus(DRAFT)
        page.keyboard.press("r")
        page.wait_for_selector(".helper .is-trouble")
        self.assertEqual((len(page.evaluate("window.asks")), len(self.models())), (1, 2))

    def test_another_idea_is_on_the_terms_of_the_idea(self):
        page = self.helper()
        self.box.text = "NAME: The Low Vault\n1. Gate | mud | 2\n2. Well | rope |"
        page.click("[data-keep='helper:do:idea-map']")
        page.fill("[data-keep='helper:idea-map']", "a flooded vault")
        page.press("[data-keep='helper:idea-map']", "Enter")
        page.wait_for_selector("[data-idea='map']")
        page.click("[data-keep='helper:more']")
        page.click("[data-keep='helper:rung:deep']")
        self.until(page, "() => /Deep, about/.test(document.querySelector(\"[data-offer='rule']\").textContent)")
        self.box.text = "NAME: The High Vault\n1. Gate | mud | 2\n2. Well | rope |"
        page.focus("[data-idea='map']")
        page.keyboard.press("r")
        self.until(page, "() => /High Vault/.test(document.querySelector(\"[data-idea='map']\")?.textContent)")
        self.assertEqual((self.models(), page.evaluate("window.asks")), (["claude-sonnet-5-6"] * 2, []))

    def test_another_rule_is_the_same_rule(self):
        page = self.helper(tab="Combat")
        fight = lambda js: page.evaluate("async () => { const r = await import('/modes/dm/runner.js'); %s }" % js)
        fight("r.addCustom({ name: 'Aa', initMod: 40 }); r.addCustom({ name: 'Bb', initMod: 0 }); await r.startFight();"
              "const [a, b] = r.state.combatants; r.toggleCondition(a.id, 'Grappled'); r.toggleCondition(b.id, 'Poisoned');")
        self.tab(page, "Out")
        self.tab(page, "Combat")
        self.until(page, "() => /What Grappled means/.test(document.querySelector(\"[data-offer='rule']\")?.textContent)")
        self.box.text = "They cannot move."
        page.click("[data-keep='helper:do:rule']")
        self.hand(page)
        fight("const [a, b] = r.state.combatants; r.toggleCondition(a.id, 'Grappled'); r.nextTurn();")
        self.box.text = "They are stuck."
        page.focus(DRAFT)
        page.keyboard.press("r")
        self.until(page, "() => /stuck/.test(document.querySelector('.helper-draft')?.textContent)")
        self.assertIn("What Grappled means", page.inner_text(DRAFT))
        self.assertTrue(all("THE RULE: Grappled" in json.dumps(b) for b in self.sent()))
        fight("r.toggleCondition(r.state.combatants[1].id, 'Poisoned');")
        self.box.text = "They stay."
        page.focus(DRAFT)
        page.keyboard.press("r")
        self.until(page, "() => /They stay/.test(document.querySelector('.helper-draft')?.textContent)")
        self.assertEqual(len(self.sent()), 3)

    # ---- while the model writes

    def slow(self):
        """The service answers when the test lets it."""
        self.box.gate = threading.Event()
        self.addCleanup(self.box.gate.set)
        return self.box.gate.set

    def test_what_is_typed_meanwhile_stays(self):
        page = self.helper()
        go = self.slow()
        self.ask(page, "What sits on the roof?")
        page.fill(ASK, "What does the ferryman want")
        go()
        page.wait_for_selector(DRAFT)
        self.assertEqual(page.input_value(ASK), "What does the ferryman want")
        page.press(ASK, "Enter")
        self.until(page, "() => document.querySelectorAll('.helper-draft').length === 2")
        self.assertEqual(page.input_value(ASK), "", "what was answered leaves the field")

    def test_a_question_without_an_answer_stays(self):
        page = self.helper()
        self.box.text = "A DC 27 check."
        self.ask(page, "How hard is the climb?")
        page.wait_for_selector(".helper .is-trouble")
        self.assertEqual(page.input_value(ASK), "How hard is the climb?")

    def test_the_hand_stays_on_another_button(self):
        page = self.helper()
        go = self.slow()
        self.box.text = "A gull sits on the bell."
        self.ask(page, "What sits on the roof?")
        page.focus("[data-keep='scr:run']")
        go()
        page.wait_for_selector(DRAFT)
        page.wait_for_timeout(200)
        self.assertEqual(page.evaluate("document.activeElement.dataset.keep"), "scr:run")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        self.assertEqual(page.locator(DRAFT).count(), 1)

    def test_an_answer_goes_to_the_campaign_it_was_asked_in(self):
        self.keep("campaigns", {**words.CAMPAIGN, "id": "zz", "name": "Other Tale", "active": False})
        page = self.helper()
        go = self.slow()
        self.box.text = "A gull sits on the bell."
        self.ask(page, "What sits on the roof?")
        page.click("[data-keep='life:campaign']")
        page.locator(".life-list button", has_text="Other Tale").click()
        self.until(page, "() => /Other Tale/.test(document.querySelector('.life-camp').textContent) && !document.querySelector(\"[data-keep='scr:scene']\")")
        go()
        self.until(page, "() => window.said.some((s) => s.includes('The answer waits in The Drowned Bell'))")
        self.assertEqual(page.locator(DRAFT).count(), 0)
        self.assertEqual([d["campaign"] for d in page.evaluate("JSON.parse(sessionStorage.getItem('toonanvil.helper.drafts'))")], ["c"])
        page.click("[data-keep='life:campaign']")
        page.locator(".life-list button", has_text="The Drowned Bell").click()
        page.wait_for_selector(DRAFT)
        self.assertEqual(page.crashed, [])

    # ---- what comes back

    def test_a_rule_has_the_words_of_the_free_rules(self):
        page = self.helper(tab="Combat")
        self.box.text = "Grappled means your Speed is 0."
        page.click("[data-keep='helper:do:rule']")
        page.fill("[data-keep='helper:rule']", "the moon")
        page.press("[data-keep='helper:rule']", "Enter")
        page.wait_for_selector(".helper .is-trouble")
        self.assertIn("know no rule by that name", page.inner_text(".helper"))
        self.assertEqual(self.sent(), [])
        page.fill("[data-keep='helper:rule']", "what is grappled")
        page.press("[data-keep='helper:rule']", "Enter")
        page.wait_for_selector(DRAFT)
        self.assertIn("THE RULE: Grappled", json.dumps(self.sent()))
        self.assertIn("in the free rules", page.inner_text(DRAFT))
        self.hand(page)
        page.keyboard.press("Enter")
        self.came(lambda: [(x["tab"], x["by"], x["text"][:10]) for x in self.disk("pages", "ch1").get("run", {}).get("lines", [])], [("combat", "ai", "Grappled: ")])
        self.until(page, "() => !document.querySelector('.helper-draft')")

    def test_a_draft_that_sets_a_number_is_thrown_away(self):
        page = self.helper()
        self.box.text = "A DC 27 check, and it has 90 hit points."
        self.ask(page, "How hard is the climb?")
        page.wait_for_selector(".helper .is-trouble")
        said = page.inner_text(".helper .is-trouble")
        self.assertIn("DC 27", said)
        self.assertIn("It cost", said)
        self.assertEqual(page.locator(DRAFT).count(), 0)

    def test_a_draft_stays_until_it_is_kept(self):
        page = self.helper()
        self.box.text = "A gull sits on the bell."
        self.ask(page, "What sits on the roof?")
        self.hand(page)
        self.tab(page, "Talk")
        page.wait_for_selector("[data-keep='helper:there']")
        self.assertEqual(page.locator(DRAFT).count(), 0)
        page.click("[data-keep='helper:there']")
        page.wait_for_selector(DRAFT)
        page.click("[data-keep='scr:run']")
        self.assertEqual(page.locator(DRAFT).count(), 1)
        page.reload()
        page.wait_for_selector(DRAFT)
        self.assertNotIn("gull", json.dumps(self.disk("pages", "ch1")), "it is nowhere until it is kept")
        page.get_by_role("button", name="Keep").first.click()
        self.came(lambda: [x["text"] for x in self.disk("pages", "ch1").get("run", {}).get("lines", [])], ["A gull sits on the bell."])
        self.until(page, "() => !document.querySelector('.helper-draft')")
        self.assertIn("A gull sits", page.inner_text(".scr-body"))
        self.assertEqual(page.crashed, [])

    def test_the_keys_of_a_draft(self):
        page = self.helper()
        self.box.text = "A gull sits on the bell."
        self.ask(page, "What sits on the roof?")
        self.hand(page)
        self.box.text = "An owl sits on the bell."
        page.keyboard.press("r")
        self.until(page, "() => /owl/.test(document.querySelector('.helper-draft')?.textContent)")
        self.assertEqual((page.locator(DRAFT).count(), len(self.sent())), (1, 2))
        # While somebody types, a letter is a letter and Esc leaves the field.
        page.fill(ASK, "")
        page.focus(ASK)
        page.keyboard.type("river")
        page.keyboard.press("Escape")
        self.assertEqual((page.input_value(ASK), len(self.sent()), page.locator(DRAFT).count()), ("river", 2, 1))
        # Without the hand the keys are not the draft's.
        page.keyboard.press("r")
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)
        self.assertEqual((len(self.sent()), page.locator(DRAFT).count()), (2, 1))
        page.focus(DRAFT)
        page.keyboard.press("Escape")
        self.until(page, "() => !document.querySelector('.helper-draft')")
        self.assertFalse(self.disk("pages", "ch1").get("run"))

    def test_the_lines_of_a_gap_come_with_the_same_three(self):
        page = self.helper()
        self.local(page, "1. The rope is wet.\n2. The rope frays.\n3. A gull cries.")
        page.click("[data-keep='helper:do:fill']")
        draft = page.locator(".scr-gap.is-draft").first
        draft.wait_for()
        self.hand(page)
        self.assertIn("cracked bell", self.asked[0]["prompt"])
        for name in ("Keep", "Another", "Throw away"):
            self.assertEqual(draft.get_by_role("button", name=name).count(), 1, name)
        self.assertIn("Made from The Bell Tower", draft.inner_text())
        page.keyboard.press("Enter")
        self.came(lambda: [x["by"] for x in self.disk("pages", "ch1").get("run", {}).get("lines", [])], ["ai"])

    def test_somebody_new_is_hidden_and_without_the_secret(self):
        page = self.helper(tab="Talk")
        self.box.text = "A tall woman with ink on her hands.\n\"You are late.\""
        page.click("[data-keep='helper:do:npc']")
        page.wait_for_selector(DRAFT)
        self.hand(page)
        page.keyboard.press("Enter")
        self.until(page, "() => !document.querySelector('.helper-draft')")
        new, = [json.loads(f.read_text(encoding="utf-8")) for f in (self.sandbox.data / "npcs").glob("*.json") if f.stem != "orla"]
        self.assertIs(new["shown"], False)
        self.assertIn("ink on her hands", new["notes"][0])
        self.assertNotIn("secret", json.dumps(new).lower())

    def test_a_recap_is_read_before_it_goes_and_kept_with_a_press(self):
        self.keep("pages", {"id": "rc1", "kind": "recap", "campaignId": "c", "name": "Session 1", "shown": False, "night": 1, "createdAt": "2026-02-01T00:00:00Z",
                            "parts": [{"id": "rcp", "who": "party", "text": "They met Orla. They rang the bell."}]})
        self.give("openrouter")
        self.assertEqual(self.keys({"recapAway": True}).status, 200)
        self.choose("session_recap", "openrouter", "ink/quill-1")
        self.box.text = "Last time you met Orla, and you rang the bell."
        page = self.helper(tab="Main")
        page.wait_for_selector("[data-offer='recap']")
        page.click("[data-keep='helper:do:recap']")
        page.wait_for_selector(".helper-read")
        self.assertIn("They rang the bell.", page.inner_text(".helper-read"))
        page.get_by_role("button", name="Do not send").click()
        page.wait_for_selector(".helper .is-trouble")
        posts = lambda: [p for _w, p, *_ in self.box.asked if p == "chat/completions"]
        self.assertEqual(posts(), [])
        page.click("[data-keep='helper:do:recap']")
        page.get_by_role("button", name="Send them").click()
        page.wait_for_selector(DRAFT)
        self.assertEqual(len(posts()), 1)
        self.hand(page)
        page.keyboard.press("Enter")
        self.came(lambda: self.disk("pages", "rc1")["parts"][0]["text"], "Last time you met Orla, and you rang the bell.")
        self.assertIs(self.disk("pages", "rc1")["shown"], False)
        self.assertEqual(page.crashed, [])

    RECAP = {"id": "rc1", "kind": "recap", "campaignId": "c", "name": "Session 1", "shown": False, "night": 1, "createdAt": "2026-02-01T00:00:00Z",
             "parts": [{"id": "rcp", "who": "party", "text": "They met Orla. They rang the bell."}]}

    def test_a_recap_that_is_shown_does_not_shut_the_screen(self):
        self.keep("pages", {**self.RECAP, "shown": True})
        page = self.helper(tab="Main")
        page.wait_for_selector(".helper-do:enabled")
        self.assertNotIn("recap", self.offers(page))
        self.assertEqual(page.crashed, [])

    def test_a_recap_shown_meanwhile_is_asked_about(self):
        self.keep("pages", self.RECAP)
        page = self.helper(tab="Main")
        self.local(page, "Last time you met Orla.")
        page.click("[data-keep='helper:do:recap']")
        self.hand(page)
        # On another device, so that nothing here has heard of it.
        self.keep("pages", {**self.disk("pages", "rc1"), "shown": True})
        page.evaluate("() => { window.asks = []; window.said = []; window.yes = false; window.confirm = (t) => { window.asks.push(t); return window.yes; }; }")
        page.focus(DRAFT)
        page.keyboard.press("Enter")
        self.until(page, "() => window.asks.length === 1")
        self.assertIn("The players can read this recap now", page.evaluate("window.asks")[0])
        page.wait_for_timeout(300)
        self.assertEqual((self.disk("pages", "rc1")["parts"][0]["text"], page.locator(DRAFT).count()), ("They met Orla. They rang the bell.", 1))
        page.evaluate("() => { window.yes = true; }")
        page.focus(DRAFT)
        page.keyboard.press("Enter")
        self.came(lambda: self.disk("pages", "rc1")["parts"][0]["text"], "Last time you met Orla.")
        self.until(page, "() => /the players can read it/.test(document.querySelector('#toast').textContent)")
        self.assertEqual(page.crashed, [])

    # ---- the card on the page

    def test_a_puts_the_hand_in_it_and_the_fold_is_remembered(self):
        page = self.helper()
        page.locator("body").click(position={"x": 2, "y": 400})
        page.keyboard.press("a")
        self.assertEqual(page.evaluate("document.activeElement.dataset.keep"), "helper:ask")
        page.keyboard.press("a")
        self.assertEqual(page.input_value(ASK), "a", "in a field it is a letter")
        page.click(FOLD)
        self.assertEqual(page.locator(ASK).count(), 0)
        page.reload()
        page.wait_for_selector(f"{FOLD}[aria-expanded='false']")
        page.keyboard.press("a")
        self.until(page, "() => document.activeElement.dataset.keep === 'helper:ask'")
        self.assertEqual(page.crashed, [])

    def test_a_pressed_before_the_models_are_known(self):
        """The hand is on the card until there is a field, and then in it, unless it went elsewhere."""
        page = self.helper()
        page.click(FOLD)
        held, waits = [], []
        page.route("**/api/providers*", lambda r: held.append(r) if waits else r.continue_())
        for elsewhere in (False, True):
            waits.append(True)
            page.reload()
            page.wait_for_selector(FOLD)
            page.wait_for_timeout(500)
            page.keyboard.press("a")
            self.assertEqual((page.locator(ASK).count(), page.evaluate("document.activeElement.dataset.keep")), (0, "helper:fold"))
            if elsewhere:
                page.focus("[data-keep='scr:scene']")
            waits.clear()
            while held:
                held.pop().continue_()
            page.wait_for_selector(ASK)
            self.until(page, "(k) => document.activeElement.dataset.keep === k", "scr:scene" if elsewhere else "helper:ask")
        self.assertEqual(page.crashed, [])

    def test_what_waits_and_the_party_stay_in_sight(self):
        page = self.helper(tab="Main")
        page.wait_for_timeout(500)
        def top(sel):
            return page.evaluate("(s) => document.querySelector(s).getBoundingClientRect().top", sel)
        self.assertLess(top(".helper"), top(".desk-tonight"))
        self.assertLess(top(".helper"), top(".desk-waits"), "nobody waits, so it is first")
        self.assertLess(top(".desk-party"), 700)
        said = suggestion(1, hero="kim", text="I think the ferryman lies")
        self.log_line(said)
        page.reload()
        page.wait_for_selector(".desk-waits[data-waits]")
        page.wait_for_selector(ASK)
        self.assertLess(top(".desk-waits"), top(".helper"))
        self.assertTrue(page.locator(ASK).is_visible())
        self.assertEqual(self.offers(page), [], "short while somebody waits on a low screen")
        self.assertLess(top(".desk-party"), 700)

    def test_the_meter(self):
        page = self.helper(key=False)
        page.wait_for_timeout(500)
        self.assertEqual(page.inner_text("#meter"), "")
        self.spent_before(14)
        page.reload()
        self.until(page, "() => /^Helper: 14 cents of \\$[\\d.]+ tonight$/.test(document.querySelector('#meter')?.textContent)")
        page.click("#meter button")
        self.until(page, "() => location.hash.includes('settings')")

    def test_it_counts_after_a_press(self):
        page = self.helper()
        self.until(page, "() => /^Helper: 0 cents/.test(document.querySelector('#meter')?.textContent)")
        self.ask(page, "What sits on the roof?")
        page.wait_for_selector(DRAFT)
        self.until(page, "() => !/^Helper: 0 cents/.test(document.querySelector('#meter').textContent)")

    def test_a_player_gets_none_of_it(self):
        self.give("anthropic")
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        for job in ("dm_ask", "rule_words"):
            res = self.post("/api/llm", {"prompt": "x", "capability": job}, token=kim["token"])
            self.assertIn(res.status, (401, 403))
        self.assertNotIn("limits", self.get("/api/spend", token=kim["token"]).body)
        self.assertNotIn("willDo", self.get("/api/providers", token=kim["token"]).body)
        page = self.open("sheet", role="player")
        page.wait_for_timeout(600)
        self.assertEqual((page.locator("#meter").count(), page.locator(".helper").count()), (0, 0))
        loaded = page.evaluate("performance.getEntriesByType('resource').map((r) => r.name)")
        self.assertEqual([x for x in loaded if "helper" in x or "meter" in x], [])


class InATalk(scenes.Evening):
    """What the person on the stage says next, from the card. What stands in a talk stays on this computer."""

    def setUp(self):
        super().setUp()
        up = mock.patch.object(connectors, "_reachable_all", lambda urls, **_k: {u: "11434" in u for u in urls})
        up.start()
        self.addCleanup(up.stop)

    def test_the_line_goes_into_the_talk(self):
        dm = self.opened()
        asked = []
        def model(route):
            asked.append(route.request.post_data_json)
            route.fulfill(json={"ok": True, "text": "Tom looks at the door.", "provider": "ollama"})
        dm.route("**/api/llm", model)
        self.total(dm, 18)
        dm.wait_for_selector("[data-talk-cue]")
        dm.evaluate("() => { location.hash = 'dm-screen/talk'; }")
        dm.wait_for_selector("[data-offer='cue'] button:enabled")
        self.assertIn("Here, free", dm.inner_text("[data-offer='cue']"))
        dm.click("[data-keep='helper:do:cue']")
        dm.wait_for_selector(DRAFT)
        self.assertEqual(asked[0]["capability"], "social_cue")
        dm.get_by_role("button", name=re.compile("^Keep What .* says next")).click()
        self.came(lambda: self.scene()["turns"][-1]["replies"]["npc-old-tom"]["cue"], "Tom looks at the door.")
        self.until(dm, "() => !document.querySelector('.helper-draft')")
        self.assertEqual(dm.crashed, [])


if __name__ == "__main__":
    unittest.main()
