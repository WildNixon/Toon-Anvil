#!/usr/bin/env python3
"""A pretend game night: one DM, three phones, and things going wrong.

The gym drives one browser. This drives four at once against one server, the
way a table does, because the bugs a table finds live BETWEEN screens: a
phone holding an old number, a save that landed though the phone was told it
failed, loot that undoes a wound.

    python3 tools/session.py                  every scene, one seed
    python3 tools/session.py --scene wifi --seed 12

Scenes:
    clean   three phones hit and heal on a good network
    wifi    requests lost, replies lost, phones reloading mid-play
    reads   the DM hits heroes while the phones lose what they ask for
    race    a wound and a share of the loot land on one hero together
    fight   the DM hits and heals in the runner while phones do the same
    news    what the DM saves shows on screens that are already open
    order   a phone rolls initiative, the DM types one, and both stand
    stage   two Stage tabs, monsters sent from World, a lost answer, a lucky die

How it judges: every tap is predicted first by a model of one line, then the
hero on disk, the number on the phone and the Story must all agree with it.
In a fight the DM's row and the row the phone shows must agree too.
The seed picks the taps, the faults and the gaps. It does not control how
fast the browser is, so a rare failure may need a few runs to come back.
A fault that never fired proves nothing, so a scene without its faults fails.

It is a stand-in, not a substitute: real phones sleep, and real people do
things nobody scripted. Needs Playwright, like tools/gym.py.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gym  # noqa: E402

HEROES = ("kim", "ren", "ash")
HP_MAX = 76
SCENES = ("clean", "wifi", "reads", "race", "fight", "news", "order", "stage")
SCRIPTED = ("news", "order", "stage")     # a list of steps, not taps until time is up
CALL = """async ([method, path, body, token]) => (await fetch(path, {method,
  headers: {'Content-Type': 'application/json', ...(token ? {'X-Toon-Token': token} : {})},
  body: JSON.stringify(body)})).json()"""
# Waits for the button, because a screen can be mid-redraw when a finger lands.
# How long a page may take to come up. Eight nights at once are too much for a small machine, and what is
# asked here is whether a hit is lost, not how fast a page loads.
PATIENCE = 30000
TAP = """async (label) => { for (let i = 0; i < 80; i += 1) {
  const b = [...document.querySelectorAll('.action-sheet button, main button, #rb-hp button')].find((x) => x.textContent === label);
  if (b) { b.click(); return; } await new Promise((r) => setTimeout(r, 20)); }
  throw new Error('no button: ' + label); }"""
# How many gifts the DM's screen has said are done, counted from the first call.
GIFTS = """() => { if (window.gifts === undefined) { window.gifts = 0;
  new MutationObserver((all) => all.forEach((m) => m.addedNodes.forEach((n) => {
    if (n.textContent.includes(' gp of loot to ')) window.gifts += 1; }))).observe(document.body, { childList: true, subtree: true }); }
  return window.gifts; }"""
# A hero's row in the order of a fight, as whoever is looking sees it.
ROW = """(name) => { const row = [...document.querySelectorAll('main .combatant')]
  .find((r) => r.querySelector('strong')?.textContent.replace(' - you', '')
    .replace(' (down)', '') === name);
  if (!row) return null;
  const hp = [...row.querySelectorAll('.mono')].map((s) => s.textContent)
    .find((t) => /^\\d+\\/\\d+/.test(t)) || '';
  const said = [...row.querySelectorAll('.muted')].map((s) => s.textContent)
    .find((t) => t.startsWith('Conditions: ')) || '';
  return { hp: Number(hp.split('/')[0]),
    conditions: said.replace('Conditions: ', '').split(', ').filter(Boolean).sort() }; }"""
IN_ROW = """async ([name, label, amount]) => { for (let i = 0; i < 80; i += 1) {
  const row = [...document.querySelectorAll('main .combatant')]
    .find((r) => r.querySelector('strong')?.textContent.replace(' (down)', '') === name);
  const b = row && [...row.querySelectorAll('button')].find((x) => x.textContent === label);
  if (b) { if (amount) row.querySelector('input').value = String(amount); b.click(); return; }
  await new Promise((r) => setTimeout(r, 20)); }
  throw new Error('no button: ' + label); }"""
# Every die is as high as it goes, until it is called again with false. Dice
# are drawn in blocks, so the block in hand is used up first.
LUCK = """async (on) => { const { defaultRng } = await import('/core/rng.js');
  window.__dice = window.__dice || crypto.getRandomValues.bind(crypto);
  crypto.getRandomValues = on ? (a) => a.fill(4294967295) : window.__dice;
  for (let i = 0; i < 256 || (defaultRng.float() > .9999) !== on; i += 1) if (i < 256) defaultRng.float(); }"""
# What the order of a fight says beside a name, and the order itself.
INIT = """(name) => [...document.querySelectorAll('main .combatant')]
  .find((r) => r.querySelector('strong').textContent.startsWith(name))?.querySelector('.c-init')?.textContent"""
LINE = "[...document.querySelectorAll('main .combatant')].map((r) => r.querySelector('strong').textContent.split(' ')[0])"
# The same on a phone: a hero stands on the scene, and a press on your own opens what is on you.
FIGURE = """(name) => { const one = [...document.querySelectorAll('.scene .room-one')]
  .find((b) => b.getAttribute('aria-label').startsWith(name + ', '));
  if (!one) return null;
  const said = one.getAttribute('aria-label').split(', ');
  return { hp: Number((one.querySelector('.room-word')?.textContent || '').split('/')[0]),
    conditions: said.filter((x) => %s.includes(x)).sort() }; }"""
YOU = "document.querySelector('.scene .room-one.is-me').click()"
MARKED = "[...document.querySelectorAll('.action-sheet button.chip.bad')].map((b) => b.textContent).sort()"
MARK = """(label) => { const b = [...document.querySelectorAll('.action-sheet button.chip')].find((x) => x.textContent === label);
  if (!b) throw new Error('no condition: ' + label); b.click(); }"""
MARKS = ("Prone", "Grappled", "Restrained", "Frightened", "Poisoned", "Stunned")
FIGURE = FIGURE % json.dumps(MARKS)


def hero(hid: str) -> dict:
    return {
        "id": hid, "name": hid.title(), "ruleset": "2024", "species": "human",
        "background": "soldier", "classes": [{"class": "fighter", "level": 9}],
        "abilities": {"str": 16, "dex": 14, "con": 14, "int": 10, "wis": 12, "cha": 8},
        "skills": [], "feats": [], "inventory": [], "currency": {"gp": 0},
        "spells": {"prepared": [], "known": []}, "hp": {"max": HP_MAX, "current": HP_MAX},
    }


class Night:
    def __init__(self, pw, scene: str, seed: int):
        self.scene, self.rng = scene, random.Random(seed)
        self.faults, self.wrong, self.errors = Counter(), [], []
        self.taps = 0
        self.inst = gym.build_instance()
        self.proc, port = gym.serve(self.inst, self.inst / "server.log")
        self.base = f"http://127.0.0.1:{port}"
        self.browser = gym.launch(pw)
        self.phone = {k: v for k, v in pw.devices["iPhone 13"].items()
                      if k != "default_browser_type"}
        self.lossy = False
        self.sit_down()

    def close(self):
        try:
            self.browser.close()
        finally:
            gym.stop_server(self.proc)
            shutil.rmtree(self.inst, ignore_errors=True)

    def sit_down(self):
        host = self.browser.new_page()
        host.goto(self.base + "/icons/forge-32.png")

        def call(*args):
            return host.evaluate(CALL, [*args, None][:4])

        table = call("POST", "/api/table/open",
                     {"name": "DM", "campaignId": "c", "campaignName": "C"})
        dm = table["token"]
        call("PUT", "/api/campaigns/c", {"id": "c", "name": "C", "active": True, "day": 1,
                                         "seed": 1, "regions": [], "factions": [], "lore": []}, dm)
        self.phones = {}
        for hid in HEROES:
            token = call("POST", "/api/table/join", {"code": table["code"], "name": hid.title()})["token"]
            call("PUT", f"/api/characters/{hid}", hero(hid), dm)
            call("POST", "/api/table/claim", {"characterId": hid}, token)
            page = self.open(token, "sheet", **self.phone)
            page.wait_for_selector(".hero-vitals", timeout=PATIENCE)
            page.route(re.compile("/api/characters") if self.scene == "reads"
                       else "**/api/characters/*", self.wifi)
            self.phones[hid] = page
        self.set_forge = lambda is_open: call("POST", "/api/table/forge", {"open": is_open}, dm)
        self.save = lambda kind, rec: call("PUT", f"/api/{kind}/{rec['id']}", rec, dm)
        self.hurt = lambda hid, hp: call("PUT", f"/api/characters/{hid}?changed=hp",
                                         {"id": hid, "hp": {"max": HP_MAX, "current": hp}}, dm)
        self.dm = self.open(dm, "dm-stage" if self.scene in ("fight", "order", "stage") else "dm-world",
                            viewport={"width": 1300, "height": 1000})
        if self.scene in ("fight", "stage"):
            for hid in HEROES:
                self.dm.evaluate(TAP, f"+ {hid.title()}")
            self.dm.evaluate(TAP, "Roll initiative & start")
            self.dm.wait_for_timeout(500)
        if self.scene == "fight":
            # The night starts when every phone shows the fight. Eight nights open
            # their browsers in the same moment, and a first tap in that rush
            # timed the opening of the screens and not the play.
            end = time.time() + 20
            for hid, page in self.phones.items():
                while (page.evaluate(FIGURE, hid.title()) or {}).get("hp") != HP_MAX:
                    if time.time() > end:
                        raise RuntimeError(f"{hid}'s phone never showed the fight")
                    page.wait_for_timeout(50)
            self.dm.wait_for_timeout(1000)

    def open(self, token, mode, **context):
        page = self.browser.new_context(**context).new_page()
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.goto(self.base + "/icons/forge-32.png")
        page.evaluate("(t) => localStorage.setItem('toonanvil.token', t)", token)
        page.goto(f"{self.base}/#{mode}")
        page.wait_for_selector("main button")
        page.set_default_timeout(5000)
        return page

    def wifi(self, route):
        if self.scene == "reads":
            if self.lossy and route.request.method == "GET" and (self.lossy == "all" or self.rng.random() < .4):
                self.faults["read lost"] += 1
                return route.abort()
            return route.continue_()
        roll = self.rng.random() if self.lossy and route.request.method == "PUT" else 1
        if roll < .12:
            # A heal at full asks and changes nothing: with it nothing is lost.
            sent = route.request.post_data_json or {}
            same = "hp" in sent and (sent.get("_was") or {}).get("hp") == sent["hp"]
            self.faults["question lost" if same else "request lost"] += 1
            route.abort()
        elif roll < .24:
            self.faults["reply lost"] += 1
            route.fetch()
            route.abort()
        else:
            route.continue_()

    def disk(self, hid) -> dict:
        return json.loads((self.inst / f"data/characters/{hid}.json").read_text(encoding="utf-8"))

    def hp(self, hid) -> int:
        return self.disk(hid)["hp"]["current"]

    def pack(self, hid) -> tuple:
        now = self.disk(hid)
        return now["currency"], now["inventory"]

    def told(self) -> int:
        """How many hits and heals the Story tells of."""
        log = self.inst / "data/events.jsonl"
        text = log.read_text(encoding="utf-8") if log.exists() else ""
        return text.count('"damage_taken"') + text.count('"healed"')

    def settle(self, page, hid, want, lost, seconds=10.0) -> int:
        """Wait for the answer rather than for the clock: late is not wrong, and eight
        nights at once on a small machine are late. A request that was lost brings
        nothing, so a second after it was, there is no more to wait for."""
        end = time.time() + seconds
        while (got := self.hp(hid)) != want and time.time() < end:
            if lost():
                end = min(end, time.time() + 1)
            page.wait_for_timeout(40)
        return got

    # ---- scenes --------------------------------------------------------
    def hits(self, hid):
        page, now, n = self.phones[hid], self.hp(hid), self.rng.randint(1, 6)
        sign = -1 if now > 30 and self.rng.random() < .7 else 1
        before, said = self.faults.copy(), self.told()
        self.type(page, str(n))
        page.evaluate(TAP, "Heal" if sign > 0 else "Damage")
        self.taps += 1
        page.wait_for_timeout(self.rng.choice((30, 120, 260)))
        if self.lossy and self.rng.random() < .06:
            self.faults["reload"] += 1
            # Once the phone has finished with the hit: what a reload may not do
            # then is bring an old number back. Sooner, and the hit is kept but
            # its line in the Story can be lost (docs/history/ROADMAP.md, after 3.0.0).
            end = time.time() + 2
            while self.told() < self.taps - self.faults["request lost"] and time.time() < end:
                page.wait_for_timeout(40)
            page.reload(timeout=PATIENCE)
            self.back(page, hid)
        landed = max(0, min(HP_MAX, now + sign * n))
        lost = lambda: self.faults["request lost"] > before["request lost"]  # noqa: E731
        # A heal at full changes no number, so the number cannot say that it is through. The Story does.
        # On a slow phone it was still on its way when the DM hit, and healed that.
        end = time.time() + 10
        while landed == now and not lost() and self.faults["question lost"] == before["question lost"] \
                and self.told() == said and time.time() < end:
            page.wait_for_timeout(40)
        got = self.settle(page, hid, landed, lost)
        want = now if lost() else landed
        if got != want:
            self.wrong.append(f"{hid}: {now} {sign * n:+d} should be {want}, is {got}")

    def back(self, page, hid, seconds=PATIENCE / 1000):
        """The sheet after a reload. When every try of the first read is lost,
        the app says that it could not start, and a person presses the button."""
        end = time.time() + seconds
        while not page.locator(".hero-vitals").is_visible():
            if time.time() > end:
                raise AssertionError(f"{hid}'s sheet never came back. The phone shows: "
                                     f"{page.evaluate('document.body.innerText')[:300]!r}")
            again = page.locator("button:text-is('Try again')")
            if again.is_visible():
                self.faults["tried again"] += 1
                again.click()
                page.wait_for_timeout(500)
            page.wait_for_timeout(50)

    def type(self, page, n: str):
        """Typed, and looked at before anything is tapped, as a person does.

        fill() picks the box and types into it in two steps, and a screen that
        redraws between them leaves the number nowhere.
        """
        for _ in range(10):
            try:
                if not page.locator("#hp-amount").is_visible():
                    page.click(".rb-hp", timeout=2000)
                page.fill("#hp-amount", n, timeout=2000)
                if page.input_value("#hp-amount", timeout=2000) == n:
                    return
            except Exception as err:                # noqa: BLE001 - Playwright's own, and it is not imported here
                if type(err).__name__ != "TimeoutError":
                    raise                           # each try met a redraw: a person types it again
            self.faults["typed again"] += 1
        raise AssertionError(f"the box for hit points never took {n}")

    def shown(self, hid) -> list[str]:
        """The hit points at the top of the phone, where a player reads them."""
        return (self.phones[hid].evaluate("document.querySelector('.rb-num')?.innerText") or "").replace("/", " ").split()

    def hits_from_afar(self, hid):
        """The DM's hit is news a phone has to go and read. Its own is not."""
        if self.rng.random() < .25:
            return self.hits(hid)
        now, n = self.hp(hid), self.rng.randint(1, 6)
        self.hurt(hid, now + n if now < 30 else now - n)
        self.faults["hit by the DM"] += 1
        self.phones[hid].wait_for_timeout(self.rng.choice((30, 120, 500)))
        return None

    def loot_and_wound(self, hid):
        page, give = self.phones[hid], f"Give to {hid.title()}"
        if not self.dm.locator(f"main button:text-is('{give}')").count():
            self.dm.click("main button:has-text('Treasure')")
            self.dm.locator("main button:text-is('Roll')").first.click()
        if self.hp(hid) < 25:
            self.type(page, "50")
            page.evaluate(TAP, "Heal")
            self.taps += 1
            page.wait_for_timeout(500)
        gifts = self.dm.evaluate(GIFTS)
        was, n = self.disk(hid), self.rng.randint(1, 6)
        gap = self.rng.choice((0, 30, 60, 75, 600))
        self.type(page, str(n))
        acts = [lambda: self.dm.evaluate(TAP, give), lambda: page.evaluate(TAP, "Damage")]
        self.rng.shuffle(acts)
        acts[0]()
        if gap:
            page.wait_for_timeout(gap)
        acts[1]()
        self.taps += 1
        self.faults["at once"] += 1
        want = was["hp"]["current"] - n
        # Late is not wrong: wait for both, then see that both stay.
        end = time.time() + 10
        while time.time() < end and (self.hp(hid) != want or self.pack(hid) == (was["currency"], was["inventory"])):
            page.wait_for_timeout(40)
        page.wait_for_timeout(350)
        # The next gift is refused, and the DM told so, until this one is all written.
        end = time.time() + 10
        while time.time() < end and self.dm.evaluate("window.gifts") == gifts:
            page.wait_for_timeout(40)
        now, got = self.disk(hid), self.hp(hid)
        if now["hp"]["current"] != want:
            self.wrong.append(f"{hid}: {was['hp']['current']} -{n} should be {want}, is {got} ({gap} ms apart)")
        if self.pack(hid) == (was["currency"], was["inventory"]):
            self.wrong.append(f"{hid}: the loot is gone ({gap} ms apart)")

    def blows(self, hid):
        """One or two hands on one hero. Two of them add up, whoever is first."""
        page, name, now = self.phones[hid], hid.title(), self.disk(hid)
        hp, marks = now["hp"]["current"], set(now.get("conditions") or [])
        kind = self.rng.choice(("dm", "phone", "both", "both", "twice", "mark", "marks"))
        gap = self.rng.choice((0, 0, 0, 15, 40, 120))
        acts, want = [], hp

        def blow(who):
            nonlocal want
            n = self.rng.randint(1, 6)
            sign = 1 if want < 40 else -1 if want > 60 or self.rng.random() < .75 else 1
            want += sign * n
            self.taps += 1
            if who == "dm":
                acts.append(lambda: self.dm.evaluate(IN_ROW, [name, "Heal" if sign > 0 else "Hit", n]))
            else:
                self.type(page, str(n))
                acts.append(lambda: page.evaluate(TAP, "Heal" if sign > 0 else "Damage"))

        if kind in ("dm", "both", "twice"):
            blow("dm")
        if kind == "twice":
            blow("dm")
        if kind in ("phone", "both"):
            blow("phone")
        if kind in ("mark", "marks"):
            pair = self.rng.sample(MARKS, 2)
            acts.append(lambda: self.dm.evaluate(IN_ROW, [name, pair[0], 0]))
            marks ^= {pair[0]}
            if kind == "marks":
                acts.append(lambda: page.evaluate(MARK, pair[1]))
                marks ^= {pair[1]}
        if len(acts) > 1:
            self.faults["at once"] += 1
            if kind != "twice":
                self.rng.shuffle(acts)
        # What is on them is open meanwhile, and says so by itself.
        page.evaluate(YOU)
        page.wait_for_selector(".action-sheet button.chip", state="attached")
        for i, act in enumerate(acts):
            if i and gap:
                page.wait_for_timeout(gap)
            act()

        def look():
            # The Story too: a hit and a heal of 4 look finished before they start.
            told = (self.inst / "data/events.jsonl").read_text(encoding="utf-8")
            told = told.count('"damage_taken"') + told.count('"healed"')
            disk, row = self.disk(hid), self.dm.evaluate(ROW, name)
            return {"disk": (disk["hp"]["current"], sorted(disk.get("conditions") or [])),
                    "DM's row": (row["hp"], row["conditions"]), "Story": told,
                    "phone": page.evaluate(MARKED), "phone's scene": (page.evaluate(FIGURE, name) or {}).get("conditions")}
        # Late is not wrong: a phone with a quarter of the speed takes 4 s for two marks at once.
        due, end = (want, sorted(marks)), time.time() + 10
        right = {"disk": due, "DM's row": due, "Story": self.taps, "phone": due[1], "phone's scene": due[1]}
        while (seen := look()) != right and time.time() < end:
            page.wait_for_timeout(50)
        for where, got in seen.items():
            if got != (due := right[where]):
                self.wrong.append(f"{hid} after {kind} ({gap} ms apart): {where} should say {due}, says {got}")
        self.shut(page)
        page.wait_for_timeout(self.rng.choice((0, 80, 250)))

    def shut(self, page):
        page.evaluate("document.querySelector('.action-sheet .sheet-x').click()")
        page.wait_for_selector(".action-sheet", state="detached")

    def news(self):
        """Each line: a screen already open, half a word typed, something saved."""
        kim, ren, ash, dm = *self.phones.values(), self.dm

        def shows(what, page, seen, field=None, typed="half a w"):
            self.taps += 1
            try:
                page.wait_for_function(seen, timeout=5000)
            except Exception:  # noqa: BLE001 - said below, with the others
                self.wrong.append(f"{what} did not show without a reload")
            if field and page.locator(field).input_value() != typed:
                self.wrong.append(f"{what} wiped what was being typed")

        text = "document.querySelector('main').textContent.includes('%s')"
        # 2. Homebrew, on a hero whose subclass it is.
        self.save("characters", {**hero("kim"), "classes": [
            {"class": "fighter", "level": 9, "subclass": "gym-storm"}]})
        kim.wait_for_timeout(600)
        kim.click("[data-door='features']")
        self.save("homebrew", {"id": "gym-storm", "name": "Storm Guard", "class": "fighter",
                               "features": [{"name": "Gym Thunder", "level": 3, "text": "Loud.",
                                             "effects": []}]})
        shows("2 homebrew", kim, text % "Gym Thunder")
        # 3. Somebody new, while a promise is being written down.
        ren.evaluate("location.hash = '#rp'")
        ren.wait_for_selector("main button:text-is('Made a promise')")
        ren.evaluate(TAP, "Made a promise")
        box = ".action-sheet .beat-form input >> nth=0"
        ren.fill(box, "half a w")
        self.save("npcs", {"id": "npc-gym", "name": "Gym Ilse", "where": "The winch house",
                           "disposition": 0, "notes": ["SECRET PAGE"]})
        shows("3 an NPC", ren, text % "Gym Ilse", box)
        sent = ren.evaluate("async () => (await fetch('/api/npcs', {headers: "
                            "{'X-Toon-Token': localStorage.getItem('toonanvil.token')}})).text()")
        if "SECRET PAGE" in sent:
            self.wrong.append("3 a player is sent the DM's page about an NPC")
        # 4. A monster and an item of the DM's own, in the open bestiary.
        dm.wait_for_selector("main input[placeholder^='Look up a monster']")
        look = "main input[placeholder^='Look up a monster']"
        dm.fill(look, "gym bea")
        if dm.evaluate(text % "Gym Beast"):
            self.wrong.append("4 the custom monster was there before it was saved")
        self.save("custom-monsters", {"id": "gym-beast", "name": "Gym Beast", "cr": 1, "crText": "1",
                                      "ac": 12, "hp": 20, "size": "Large", "type": "Beast"})
        shows("4 a custom monster", dm, text % "Gym Beast", look, "gym bea")
        # 5. An item on the counter. The DM stocks the shop, a random part of
        # what there is: 60 shops without it is one chance in millions.
        ash.evaluate("location.hash = '#pack'")
        found = "main [aria-label='Something you found']"
        ash.fill(found, "half a w")
        self.save("custom-items", {"id": "gym-lamp", "name": "Gym Lamp", "kind": "Wondrous Item",
                                   "rarity": "Rare", "attunement": False, "text": "It glows."})
        ash.wait_for_timeout(900)
        if ash.input_value(found) != "half a w":
            self.wrong.append("5 a custom item wiped what was being typed")
        opened = dm.evaluate("""async () => {
          const [{ db }, { loadCatalog, makeShop }] = await Promise.all([
            import('/core/db.js'), import('/modes/shop/stock.js')]);
          const catalog = await loadCatalog();
          for (let i = 0; i < 60; i += 1) {
            const shop = { ...makeShop(catalog, 'arcane', 'city'), name: 'The Gym Counter', campaignId: 'c', holdBack: false };
            if (!shop.stock.some((r) => r.name === 'Gym Lamp')) continue;
            await db.put('shops', { ...shop, stock: shop.stock.map((r) => ({ ...r, reserve: false })) });
            return true; }
          return false; }""")
        if not opened:
            self.wrong.append("5 a custom item was in none of 60 shops")
        ash.wait_for_timeout(300)
        if ash.input_value(found) != "half a w":
            self.wrong.append("5 a shop of the DM's wiped what was being typed")
        ash.evaluate("location.hash = '#shop'")
        shows("5 the DM's shop", ash, text % "The Gym Counter")
        if ash.locator("main button:text-is('Generate stock')").count():
            self.wrong.append("5 a player can make a shop")
        ash.click("main .p-shop:has-text('The Gym Counter')")
        shows("5 a custom item on the counter", ash, text % "Gym Lamp")
        # Six edits to one hero with no waiting, and the levels are refused:
        # only the DM gives those once the forge is shut.
        self.taps += 1
        self.set_forge(False)
        kim.evaluate("""async () => { const { saveCharacter, adjustHp } = await import('/app.js');
          const pack = (id) => (c) => ({ ...c, inventory: [...(c.inventory || []), { id, name: id, qty: 1 }] });
          await Promise.allSettled([saveCharacter({ appearance: 'tall' }), saveCharacter(pack('rope')),
            saveCharacter((c) => { c.classes[0].level = 20; return c; }),
            saveCharacter(pack('lamp')), adjustHp(-3), adjustHp(-4)]); }""")
        now = self.disk("kim")
        got = (now.get("appearance"), [i["id"] for i in now["inventory"]], now["hp"]["current"],
               now["classes"][0]["level"])
        if got != ("tall", ["rope", "lamp"], HP_MAX - 7, 9):
            self.wrong.append(f"quick edits to one hero: {got}")
        # 6. A secret learned, then used.
        self.shut(ren)
        ren.evaluate(TAP, "Learned a secret")
        ren.fill(box, "The mayor is a lich")
        ren.evaluate(TAP, "Record the secret")
        shows("6 a secret", ren, text % "1 open")
        self.taps += 1
        try:
            ren.wait_for_selector(".action-sheet", state="detached", timeout=5000)
            ren.click("main [data-threads] .f-row:has-text('The mayor is a lich')", timeout=5000)
            ren.evaluate(TAP, "Close it")
            shows("6 a used secret closing", ren, text % "Nothing open")
        except Exception as exc:  # noqa: BLE001
            self.wrong.append(f"6 a secret cannot be used: {str(exc)[:200]}")

    def order(self):
        """Initiative from both hands: rolled on a phone, typed by the DM."""
        dm, kim = self.dm, self.phones["kim"]

        def expect(what, ok, saw=""):
            self.taps += 1
            if not ok:
                self.wrong.append(f"{what}: {saw}")

        def says(name, want, ms=6000):
            end = time.time() + ms / 1000
            while (got := dm.evaluate(INIT, name)) != str(want) and time.time() < end:
                dm.wait_for_timeout(50)
            return got
        for hid in HEROES:
            dm.evaluate(TAP, f"+ {hid.title()}")
        expect("a number before anybody rolled", says("Kim", "--") == "--", dm.evaluate(INIT, "Kim"))
        dm.wait_for_timeout(500)
        kim.click("[data-keep='hero:Initiative']")
        end, rolled = time.time() + 5, []
        while not rolled and time.time() < end:
            kim.wait_for_timeout(50)
            log = self.inst / "data/events.jsonl"
            lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
            rolled = [e["payload"]["total"] for e in map(json.loads, lines) if e["type"] == "initiative"]
        if not rolled:
            self.wrong.append("the phone's roll never reached the Story")
            return
        expect(f"Kim's phone rolled {rolled[-1]}, the DM sees", says("Kim", rolled[-1]) == str(rolled[-1]),
               dm.evaluate(INIT, "Kim"))
        expect("and Ren, who did not roll", dm.evaluate(INIT, "Ren") == "--", dm.evaluate(INIT, "Ren"))
        dm.click("button[aria-label^='Initiative for Ren']")
        dm.keyboard.type("31")
        dm.keyboard.press("Enter")
        expect("the DM typed 31 for Ren", says("Ren", 31) == "31", dm.evaluate(INIT, "Ren"))
        dm.evaluate(TAP, "Roll initiative & start")
        dm.wait_for_selector("main button:text-is('Next turn')")
        dm.wait_for_timeout(500)
        got = {h: dm.evaluate(INIT, h.title()) for h in HEROES}
        expect("starting the fight rolled over them", (got["kim"], got["ren"]) == (str(rolled[-1]), "31"), got)
        expect("nobody rolled for Ash", got["ash"] not in (None, "--"), got)
        line = dm.evaluate(LINE)
        by_number = sorted(got, key=lambda h: -int(got[h] or 0))
        expect("the order", line[0] == "Ren" and [int(got[h.lower()]) for h in line]
               == [int(got[h]) for h in by_number], (line, got))

    def shared(self):
        """The fight the server holds: the turn, and each row's hit points."""
        f = json.loads((self.inst / "data/encounters/current.json").read_text(encoding="utf-8"))
        return (f["round"], f["turn"]), {c["name"]: c["hp"] for c in f["combatants"]}

    def stage(self):
        """What an idle tab, another screen and a lost answer do to a fight."""
        dm, kim, ren, wait = self.dm, self.phones["kim"], self.phones["ren"], self.dm.wait_for_timeout

        def expect(what, ok, saw=""):
            self.taps += 1
            if not ok:
                self.wrong.append(f"{what}{f': {saw}' if saw != '' else ''}")

        def until(ask, ms=4000):
            end = time.time() + ms / 1000
            while not (got := ask()) and time.time() < end:
                wait(50)
            return got

        # From World to a fight that is already shared.
        def world(tab):
            dm.evaluate("location.hash = '#dm-world'")
            dm.wait_for_selector(f"main button:text-is('{tab}')")
            dm.evaluate(TAP, tab)
            dm.wait_for_timeout(300)

        def arrives(what, name):
            try:
                dm.wait_for_function("location.hash === '#dm-stage'", timeout=6000)
            except Exception:  # noqa: BLE001 - the rows below say it
                pass
            wait(900)
            expect(f"{what}: the monster is not on the Stage", dm.evaluate(ROW, name) is not None)
            expect(f"{what}: the monster is not in the shared fight", name in self.shared()[1], self.shared()[1])

        world("Encounter builder")
        dm.fill("main input[placeholder^='Search by name']", "Goblin Warrior")
        wait(400)
        dm.evaluate(TAP, "Add")
        wait(200)
        dm.evaluate(TAP, "Send to the fight")
        said = until(lambda: (t := dm.evaluate("document.querySelector('#toast')?.textContent || ''"))
                     and "added" in t and t)
        expect("one goblin sent", bool(said) and "1 creature added" in said, said)
        arrives("Send to the fight", "Goblin Warrior")
        world("Improvise")
        rows = len(self.shared()[1])
        send = dm.locator("main button:text-is('Send to the fight')")
        for seed in range(1, 40):   # some rolls have nobody in them
            dm.locator("main input[type=number]").first.fill(str(seed))
            dm.evaluate(TAP, "Roll everything")
            if send.count():
                break
        send.click()
        wait(1800)
        expect("Improvise: nobody new in the shared fight", len(self.shared()[1]) > rows)
        if dm.evaluate("location.hash") != "#dm-stage":
            dm.evaluate("location.hash = '#dm-stage'")
        dm.wait_for_selector("main .combatant")
        wait(500)
        if dm.evaluate(ROW, "Goblin Warrior") is None:   # said above: go on with one all the same
            dm.fill("main input[placeholder^='Add a monster']", "Goblin Warrior")
            dm.evaluate("""() => [...document.querySelectorAll('main button')]
              .find((b) => b.textContent.startsWith('Goblin Warrior (CR')).click()""")
            wait(900)

        # A second Stage tab, looked at by nobody.
        idle = dm.context.new_page()
        idle.on("pageerror", lambda e: self.errors.append(str(e)))
        idle.goto(self.base + "/#dm-stage")
        idle.wait_for_selector("main .combatant")
        wait(800)
        unsent = back = healed = 0
        (_, turn), rows = self.shared()
        hp, order = rows["Goblin Warrior"], len(rows)
        for i in range(12):
            dm.evaluate(TAP, "Next turn")
            turn = (turn + 1) % order
            if i % 3 == 2:
                dm.evaluate(IN_ROW, ["Goblin Warrior", "Hit", 1])
                hp -= 1

            def there():
                (_, at), now = self.shared()
                return at == turn, now["Goblin Warrior"] == hp
            wait(self.rng.choice((0, 30, 150, 300)))   # the phone is not waiting for the DM
            self.type(kim, "2")
            kim.evaluate(TAP, "Damage")
            unsent += not until(lambda: all(there()), 2500)
            wait(900)
            turn_ok, hp_ok = there()
            back += not turn_ok
            healed += not hp_ok
            (_, turn), rows = self.shared()   # count each loss once
            hp = rows["Goblin Warrior"]
        expect("a step of the DM's never reached the server", not unsent, f"{unsent} of 12")
        expect("the turn jumped back after a phone was hit", not back, f"{back} of 12")
        expect("the goblin's hit points went back", not healed, f"{healed} of 12")
        expect("the idle tab shows another fight", idle.evaluate(ROW, "Goblin Warrior") == dm.evaluate(ROW, "Goblin Warrior"))
        # The idle tab hears nothing for a while, and then somebody presses there.
        idle.evaluate("""async () => { const live = await import('/core/live.js'); live.stop(); }""")
        dm.evaluate(IN_ROW, ["Goblin Warrior", "Hit", 1])
        dm.evaluate(TAP, "Next turn")
        wait(600)
        was = self.shared()
        idle.evaluate(IN_ROW, ["Goblin Warrior", "Heal", 1])
        wait(900)
        expect("a press in a tab that was behind wrote over the fight", self.shared() == was, self.shared())
        expect("and that tab shows the fight as it is",
               idle.evaluate(ROW, "Goblin Warrior")["hp"] == was[1]["Goblin Warrior"])
        idle.close()
        # Our own write lands and its answer is lost: nothing is lost with it.
        lose = {"n": 1}

        def swallow(route):
            if route.request.method == "PUT" and lose["n"]:
                lose["n"] -= 1
                route.fetch()
                return route.abort()
            return route.continue_()
        dm.route("**/api/encounters/*", swallow)
        dm.evaluate(TAP, "Next turn")
        wait(300)
        dm.evaluate(IN_ROW, ["Goblin Warrior", "Heal", 2])
        want = was[1]["Goblin Warrior"] + 2
        expect("a step made while an answer was lost is gone",
               until(lambda: self.shared()[1]["Goblin Warrior"] == want, 6000), self.shared()[1])
        dm.unroute("**/api/encounters/*")

        # One lost answer about the table, on each side of the screen.
        for who, page in (("the DM", dm), ("ren's phone", ren)):
            lose["n"] = 1

            def drop(route):
                if route.request.method == "GET" and lose["n"]:
                    lose["n"] -= 1
                    return route.abort()
                return route.continue_()
            page.route("**/api/table", drop)
            page.evaluate("""async () => { const s = await import('/core/session.js'); window.__closed = 0;
              window.__watch = setInterval(() => { if (!s.isOpen()) window.__closed += 1; }, 20); }""")
            self.set_forge(who == "the DM")
            wait(3500)
            expect(f"{who}: no answer was lost, so this proved nothing", not lose["n"])
            expect(f"{who} thinks the table closed", not page.evaluate("clearInterval(window.__watch), window.__closed"))
            open_ = page.evaluate("import('/core/session.js').then((s) => s.forgeOpen())")
            expect(f"{who} never asked again", open_ is (who == "the DM"), open_)
            page.unroute("**/api/table")
        expect("the DM has no fight controls", dm.locator("main button:text-is('Next turn')").count() == 1)

        # A natural 20 on the floor, while the DM's heal is on its way.
        def fall(hp):
            self.save("characters", {**hero("ren"), "hp": {"max": HP_MAX, "current": hp}})
            ren.wait_for_selector("main button:text-is('Death save')" if not hp
                                  else ".f-tabs, [data-door='rest']")
            wait(400)

        for heal in (20, 0):
            fall(0)
            held = []

            def hold(route):
                if route.request.method == "PUT" and heal and not held:
                    held.append(1)
                    dm.evaluate(IN_ROW, ["Ren", "Heal", heal])
                    until(lambda: self.hp("ren") == heal)
                return route.continue_()
            ren.route("**/api/characters/*", hold)
            ren.evaluate(LUCK, True)
            ren.evaluate(TAP, "Death save")
            wait(1500)
            ren.evaluate(LUCK, False)
            ren.unroute("**/api/characters/*")
            now = self.disk("ren")
            expect(f"a natural 20 beside a heal of {heal}", now["hp"]["current"] == (heal or 1), now["hp"])
            log = (self.inst / "data/events.jsonl").read_text(encoding="utf-8")
            expect(f"the Story and that save (heal of {heal})",
                   log.count('"death_save"') == (0 if heal else 1), log.count('"death_save"'))

    def play(self, seconds: float):
        if self.scene in SCRIPTED:
            return getattr(self, self.scene)()
        self.lossy = self.scene in ("wifi", "reads")
        act = {"reads": self.hits_from_afar, "race": self.loot_and_wound, "fight": self.blows}.get(self.scene, self.hits)
        end = time.time() + seconds
        while time.time() < end and self.taps < 60:
            act(self.rng.choice(HEROES))
        if self.scene == "reads":
            # And one hit each that no phone hears the end of: nothing after it
            # brings the number by luck, so a phone has to ask again.
            self.lossy = "all"
            for hid in HEROES:
                self.hurt(hid, self.hp(hid) - 7 if self.hp(hid) > 30 else self.hp(hid) + 7)
            self.dm.wait_for_timeout(700)
        self.lossy = False
        self.dm.wait_for_timeout(1200)
        if self.scene == "reads":
            # The last read may have been lost. A phone asks again within 5 s,
            # and nothing else happens here that could tell it.
            end = time.time() + 9
            while time.time() < end and any(str(self.hp(h)) not in self.shown(h) for h in HEROES):
                self.dm.wait_for_timeout(100)

    def verdict(self) -> list[str]:
        out = list(self.wrong)
        if self.scene in SCRIPTED:
            return out + [f"page error: {e}" for e in self.errors]
        for hid in self.phones:
            shown = self.shown(hid)
            if str(self.hp(hid)) not in shown:
                out.append(f"{hid}'s phone shows {shown}, the server has {self.hp(hid)}")
        log = (self.inst / "data/events.jsonl").read_text(encoding="utf-8").splitlines()
        told = self.told()
        landed = self.taps - self.faults["request lost"]
        if told != landed:
            out.append(f"{landed} taps landed and the Story tells of {told}")
        if self.scene == "fight":
            out += self.agree([json.loads(x) for x in log])
        if self.scene == "wifi" and not (self.faults["request lost"] and self.faults["reply lost"]):
            out.append("the wifi never failed, so this proved nothing")
        if self.scene == "reads" and not (self.faults["read lost"] and self.faults["hit by the DM"]):
            out.append("no read was lost, so this proved nothing")
        return out + [f"page error: {e}" for e in self.errors]


    def agree(self, story) -> list[str]:
        """The hero on disk, both screens and the Story, at the end of the night."""
        out = []
        for hid, page in self.phones.items():
            disk = self.disk(hid)
            due = {"hp": disk["hp"]["current"], "conditions": sorted(disk.get("conditions") or [])}
            for who, screen, look in (("the DM", self.dm, ROW), (f"{hid}'s phone", page, FIGURE)):
                row = screen.evaluate(look, hid.title())
                if row != due:
                    out.append(f"{who} sees {hid} in the fight as {row}, the server has {due}")
            page.evaluate(YOU)
            page.wait_for_selector(".action-sheet button.chip", state="attached")
            marked = page.evaluate(MARKED)
            self.shut(page)
            if marked != due["conditions"]:
                out.append(f"{hid}'s sheet marks {marked}, the server has {due['conditions']}")
            told, on = HP_MAX, set()
            for e in story:
                if e.get("characterId") != hid:
                    continue
                n = e["payload"].get("amount")
                told += {"damage_taken": -1, "healed": 1}.get(e["type"], 0) * (n or 0)
                if e["type"] == "condition_gained":
                    on.add(e["payload"]["condition"])
                elif e["type"] == "condition_cleared":
                    on.discard(e["payload"]["condition"])
            if (told, sorted(on)) != (due["hp"], due["conditions"]):
                out.append(f"the Story leaves {hid} on {told} {sorted(on)}, the server has {due}")
        if not self.faults["at once"]:
            out.append("nobody acted in the same moment, so this proved nothing")
        return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scene", choices=SCENES)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--seconds", type=float, default=35)
    a = ap.parse_args()
    if not a.scene:
        # One process each: they share nothing, so they need not queue.
        runs = [subprocess.Popen([sys.executable, __file__, "--scene", s, "--seed", str(a.seed),
                                  "--seconds", str(a.seconds)]) for s in SCENES]
        return max(r.wait() for r in runs)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        night = Night(pw, a.scene, a.seed)
        try:
            night.play(a.seconds)
            bad = night.verdict()
        finally:
            night.close()
    print(f"{'FAIL' if bad else 'ok  '} {a.scene} seed {a.seed}: {night.taps} taps, "
          f"{dict(night.faults)}\n" + "".join(f"       {b}\n" for b in bad), end="", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
