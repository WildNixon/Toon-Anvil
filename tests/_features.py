"""Goes to a feature by its way, as a person would: an address, then what is pressed, then what has to be there.

docs/features.json holds the ways. One way is `{"state", "at", "press", "see"}`:

- `state`: which table stands ready (Ways.STATES).
- `at`: the address of the screen.
- `press`: names of controls, one after another. A name is the start of what the control
  is called, or a part of it. `name=2` takes the second choice of a list, `name:words`
  after `type ` writes words, `key:x` is a key.
- `see`: the name of a control that has to be there and can be used, or `=words` for words on the page.
"""

import contextlib
import json
import os
import re
import shutil
import time

from tests import test_words as words
from tests.test_campaign_heights import BRIDGE, MAP, QUEST, WORLD
from tests.test_evening import FOE
from tests.test_screen import BELL, ORLA

DESK, PHONE = {"width": 1366, "height": 680}, {"width": 360, "height": 740}
SHOP = {**words.SHOP, "open": True, "stock": [
    {"key": "k1", "name": "Rope", "kind": "gear", "priceCp": 100, "qty": 3},
    {"key": "k2", "name": "Shield", "kind": "armor", "priceCp": 1000, "qty": 1}]}
PAGES = [*BELL, BRIDGE, QUEST,
         {**QUEST, "id": "q2", "name": "Find the baker", "shown": True, "parts": [{"id": "x", "who": "all", "text": "The baker is gone."}]},
         {"id": "l1", "kind": "lore", "campaignId": "c", "name": "The old tide", "shown": True,
          "parts": [{"id": "y", "who": "all", "text": "It took the town."}]}]
FORGE = """async () => {
  const { forgeParty } = await import('/core/pregen.js'); const { sources } = await import('/core/store.js'); const { compendium } = await import('/core/db.js');
  const c = {}; for (const k of ['classes', 'subclasses', 'species', 'backgrounds', 'feats', 'spells', 'equipment']) c[k] = await compendium(k).catch(() => []);
  const all = forgeParty(8, { ...sources(), ...c }, 1);
  return ['wizard', 'fighter'].map((k) => all.find((x) => x.classes[0].class === k)); }"""
# A control by its name: what starts with it goes before what only holds it. Marked, so that it is pressed as a person presses it.
FIND = r"""(want) => {
  const plain = (s) => (s || '').replace(/\s+/g, ' ').trim(), low = plain(want).toLowerCase();
  const names = (n) => [n.getAttribute('aria-label'), n.labels?.[0]?.innerText, n.innerText, n.title, n.placeholder].map((x) => plain(x).toLowerCase()).filter(Boolean);
  const shown = [...document.querySelectorAll("button, a[href], summary, select, input, textarea, label, [role='button'], [role='tab'], [role='slider']")]
    .filter((n) => n.checkVisibility({ visibilityProperty: true }) && !n.closest('#toast') && !n.closest('[inert]') && !n.disabled);
  shown.sort((a, b) => (a.tagName === 'LABEL') - (b.tagName === 'LABEL'));       // what a label names goes before the label
  const top = [...document.querySelectorAll('dialog[open], [role=dialog], .sheet')].filter((n) => n.checkVisibility()).at(-1);
  const near = top ? [...shown.filter((n) => top.contains(n)), ...shown.filter((n) => !top.contains(n))] : shown;
  const hit = near.find((n) => names(n).some((x) => x.startsWith(low))) || near.find((n) => names(n).some((x) => x.includes(low)));
  if (!hit) return null;
  document.querySelector('[data-way]')?.removeAttribute('data-way');
  hit.setAttribute('data-way', '1'); return hit.tagName.toLowerCase(); }"""
SEEN = r"""(w) => { const low = w.toLowerCase(); const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const on = (n) => n && n.checkVisibility({ visibilityProperty: true }) && !n.closest('#toast, script, style, option');
  for (let n = walk.nextNode(); n; n = walk.nextNode()) if (n.data.toLowerCase().includes(low) && on(n.parentElement)) return true;
  return [...document.querySelectorAll('[aria-label]')].some((n) => n.getAttribute('aria-label').toLowerCase().includes(low) && on(n)); }"""
WIDE = "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"

heroes = []


class Ways(words.Screens):
    STATES = ("run", "fight", "alone", "empty", "player", "pfight", "solo", "new", "tv")
    UNFOLDED = []
    BUILD_WAY = SETTINGS = None      # as a new device has them

    def stand(self, state):
        """The table of a state, and a copy of it, so that each way begins where the one before it began."""
        self.bare()
        self.lay(state)
        self.clean = self.sandbox.dir / "clean"
        shutil.rmtree(self.clean, ignore_errors=True)
        shutil.copytree(self.sandbox.data, self.clean)

    def bare(self):
        # The page that was just closed may have sent a last save, and the server writes it
        # while this takes the folder away: a file goes or comes under our hands. So again.
        for left in range(40, -1, -1):
            try:
                for p in list(self.sandbox.data.iterdir()):
                    shutil.rmtree(p) if p.is_dir() else p.unlink()
                return
            except OSError:
                if not left:
                    raise
                time.sleep(0.05)

    def afresh(self):
        """As it stood before the last way was gone."""
        while self.contexts:
            self.contexts.pop().close()
        self.bare()
        shutil.copytree(self.clean, self.sandbox.data, dirs_exist_ok=True)
        for p in self.sandbox.data.rglob("*"):
            os.utime(p)                     # the server looks at the time of a file to know that it is another

    def lay(self, state):
        self.dm = self.kim = None
        if state == "empty":
            return
        if state == "new":
            self.host()
            self.kim = self.seat("Kim")
            return
        camp = {**WORLD, "houseRules": []}
        if state in ("run", "fight"):
            camp["screen"] = {"scene": "ch1" if state == "run" else "cellar", "mode": "run"}
            # Parts that stand there only while a rule of this table is on.
            camp["tableRules"] = {"v": 1, "seen": 8, "set": {"diseases": {"on": True}, "hazards": {"on": True}}, "own": []}
        self.keep("campaigns", camp)
        self.keep("maps", MAP)
        for p in PAGES:
            self.keep("pages", p)
        self.keep("npcs", {**ORLA, "shown": True})
        self.keep("shops", SHOP)
        if not heroes:
            page = self.open("build")
            heroes.extend(page.evaluate(FORGE))
            self.contexts.pop().close()
        for hid, name, h in zip(("kim", "bo"), ("Kim Ironhand", "Bo Reed"), heroes):
            self.keep("characters", {**h, "id": hid, "name": name, "campaignId": "c", "currency": {"gp": 200}})
        if state in ("solo", "alone"):
            return
        self.host()
        self.kim, _ = self.seat("Kim", "kim"), self.seat("Bo", "bo")
        if state in ("fight", "pfight"):
            pcs = [{"id": f"p{i}", "name": n, "side": "ally", "kind": "pc", "characterId": c, "ac": 15, "hp": 12, "hpMax": 12,
                    "init": 18 - i, "conditions": []} for i, (c, n) in enumerate((("kim", "Kim Ironhand"), ("bo", "Bo Reed")))]
            foes = [{**FOE, "id": f"g{n}", "name": f"Goblin {n}", "monsterId": "goblin-warrior", "ac": 13, "init": 9 - n} for n in (1, 2)]
            res = self.request("PUT", "/api/encounters/current", {"id": "current", "name": "F", "started": True, "round": 1, "turn": 0,
                                                                 "edit": 3, "by": "x", "fightId": "f-1", "combatants": [*pcs, *foes]}, token=self.dm)
            self.assertEqual(res.status, 200, res.raw)

    def device(self, state):
        seat = state in ("run", "fight", "alone", "empty")
        page = self.page(role="dm" if seat else "player", last=None if state == "new" else "kim", token=self.dm if seat else self.kim)
        page.set_viewport_size(DESK if seat or state == "tv" else PHONE)
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.saves = []
        page.on("response", lambda r: page.saves.append(f"{r.request.method} {r.url.split('/api/')[-1][:60]} {r.status}") if r.request.method != "GET" and "/api/" in r.url else None)
        return page

    def find(self, page, name, wait=6000):
        for _ in range(wait // 100):
            tag = page.evaluate(FIND, name)
            if tag:
                return tag
            page.wait_for_timeout(100)
        return None

    def press(self, page, name, do):
        """Found and pressed. A screen that draws itself anew in between is found again, as a person would."""
        for _ in range(4):
            if not self.find(page, name):
                return f"nothing that can be used is called {name!r}"
            try:
                do(page.locator("[data-way]"))
                return None
            except Exception as err:  # noqa: BLE001  what stood in front of it is the answer
                why = str(err)
        over = re.search(r"<[^\n]*intercepts pointer events", why)
        said = page.evaluate("() => document.querySelector('#toast')?.textContent || ''")
        return (f"{name!r} cannot be pressed: {over[0] if over else ' / '.join(why.split(chr(10))[-4:])}"
                f" The app said {said[:200]!r}, and of what was saved the server answered {page.saves[-6:]}")

    def go(self, page, way):
        """None when the feature is there and can be used, and else what stood in the way."""
        page.goto(f"{self.base}/{'tv.html' if way['at'] == 'tv' else ''}#{'' if way['at'] == 'tv' else way['at']}")
        page.wait_for_selector("button:visible, a:visible, .tv-word", timeout=15000)
        # On a slow computer the frame is there before the screen, and something in it has the word as well.
        with contextlib.suppress(Exception):          # a gate or the television draws no screen
            page.wait_for_selector("main [data-rendered] button:visible", timeout=4000 if way["at"] != "tv" else 1)
        want, steps = way["see"], way.get("press", [])
        there = lambda: page.evaluate(SEEN, want[1:]) if want.startswith("=") else page.evaluate(FIND, want)  # noqa: E731
        for n, step in enumerate(steps, 1):
            if step.startswith("key:"):
                page.wait_for_selector(".desk-side")          # the keys are heard once the desk stands
                page.wait_for_timeout(900)
                page.keyboard.press(step[4:])
                continue
            name, _, value = step[5:].partition(":") if step.startswith("type ") else (step, "", "")
            pick = re.search(r"^(.*)=(\d+)$", name)
            name = pick[1] if pick else name
            if n == len(steps) and self.find(page, name) and there():
                return f"{want!r} is there before {name!r} is pressed, so it proves nothing"
            if why := self.press(page, name, lambda at: at.select_option(index=int(pick[2]), timeout=1500) if pick
                                 else (at.fill(value, timeout=1500), at.press("Tab")) if value else at.click(timeout=1500)):
                return why
            page.wait_for_timeout(60)
        if want.startswith("="):
            for _ in range(60):
                if page.evaluate(SEEN, want[1:]):
                    break
                page.wait_for_timeout(100)
            else:
                return f"{want[1:]!r} is not on the page"
        else:
            if why := self.press(page, want, lambda at: at.click(trial=True, timeout=1500)):
                return why
        if page.crashed:
            return f"it crashed: {page.crashed[0][:200]}"
        if (over := page.evaluate(WIDE)) > 1:
            return f"the page is {over} px wider than the screen"
        return None
