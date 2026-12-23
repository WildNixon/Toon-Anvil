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
    race    a wound and a share of the loot land on one hero together

How it judges: every tap is predicted first by a model of one line, then the
hero on disk, the number on the phone and the Story must all agree with it.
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
CALL = """async ([method, path, body, token]) => (await fetch(path, {method,
  headers: {'Content-Type': 'application/json', ...(token ? {'X-Toon-Token': token} : {})},
  body: JSON.stringify(body)})).json()"""
# Waits for the button, because a screen can be mid-redraw when a finger lands.
TAP = """async (label) => { for (let i = 0; i < 80; i += 1) {
  const b = [...document.querySelectorAll('main button')].find((x) => x.textContent === label);
  if (b) { b.click(); return; } await new Promise((r) => setTimeout(r, 20)); }
  throw new Error('no button: ' + label); }"""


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
        port = gym.free_port()
        self.base = f"http://127.0.0.1:{port}"
        self.proc = gym.start_server(self.inst, port, self.inst / "server.log")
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
        host.goto(self.base + "/icons/icon.svg")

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
            page.wait_for_selector("#hp-amount")
            page.route("**/api/characters/*", self.wifi)
            self.phones[hid] = page
        self.dm = self.open(dm, "dm-world", viewport={"width": 1300, "height": 1000})

    def open(self, token, mode, **context):
        page = self.browser.new_context(**context).new_page()
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.goto(self.base + "/icons/icon.svg")
        page.evaluate("(t) => localStorage.setItem('toonanvil.token', t)", token)
        page.goto(f"{self.base}/#{mode}")
        page.wait_for_selector("main button")
        page.set_default_timeout(5000)
        return page

    def wifi(self, route):
        roll = self.rng.random() if self.lossy and route.request.method == "PUT" else 1
        if roll < .12:
            self.faults["request lost"] += 1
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

    def settle(self, page, hid, want, seconds=2.0) -> int:
        """Wait for the answer rather than for the clock."""
        end = time.time() + seconds
        while (got := self.hp(hid)) not in want and time.time() < end:
            page.wait_for_timeout(40)
        return got

    # ---- scenes --------------------------------------------------------
    def hits(self, hid):
        page, now, n = self.phones[hid], self.hp(hid), self.rng.randint(1, 6)
        sign = -1 if now > 30 and self.rng.random() < .7 else 1
        before = self.faults.copy()
        page.fill("#hp-amount", str(n))
        page.evaluate(TAP, "Heal" if sign > 0 else "Damage")
        self.taps += 1
        page.wait_for_timeout(self.rng.choice((30, 120, 260)))
        if self.lossy and self.rng.random() < .06:
            self.faults["reload"] += 1
            page.wait_for_timeout(300)
            page.reload()
            page.wait_for_selector("#hp-amount")
        landed = max(0, min(HP_MAX, now + sign * n))
        got = self.settle(page, hid, {landed}, 1.0 if self.lossy else 2.0)
        lost = self.faults["request lost"] > before["request lost"]
        want = now if lost else landed
        if got != want:
            self.wrong.append(f"{hid}: {now} {sign * n:+d} should be {want}, is {got}")

    def loot_and_wound(self, hid):
        page, give = self.phones[hid], f"Give to {hid.title()}"
        if not self.dm.locator(f"main button:text-is('{give}')").count():
            self.dm.click("main button:has-text('Treasure')")
            self.dm.locator("main button:text-is('Roll')").first.click()
        if self.hp(hid) < 25:
            page.fill("#hp-amount", "50")
            page.evaluate(TAP, "Heal")
            self.taps += 1
            page.wait_for_timeout(500)
        was, n = self.disk(hid), self.rng.randint(1, 6)
        gap = self.rng.choice((0, 30, 60, 75, 600))
        page.fill("#hp-amount", str(n))
        acts = [lambda: self.dm.evaluate(TAP, give), lambda: page.evaluate(TAP, "Damage")]
        self.rng.shuffle(acts)
        acts[0]()
        if gap:
            page.wait_for_timeout(gap)
        acts[1]()
        self.taps += 1
        self.faults["at once"] += 1
        want = was["hp"]["current"] - n
        got = self.settle(page, hid, {want})
        page.wait_for_timeout(350)
        now = self.disk(hid)
        if now["hp"]["current"] != want:
            self.wrong.append(f"{hid}: {was['hp']['current']} -{n} should be {want}, is {got} ({gap} ms apart)")
        if (now["currency"], now["inventory"]) == (was["currency"], was["inventory"]):
            self.wrong.append(f"{hid}: the loot is gone ({gap} ms apart)")

    def play(self, seconds: float):
        self.lossy = self.scene == "wifi"
        act = self.loot_and_wound if self.scene == "race" else self.hits
        end = time.time() + seconds
        while time.time() < end and self.taps < 60:
            act(self.rng.choice(HEROES))
        self.lossy = False
        self.dm.wait_for_timeout(1200)

    def verdict(self) -> list[str]:
        out = list(self.wrong)
        for hid, page in self.phones.items():
            shown = page.evaluate("[...document.querySelectorAll('main .stat')]"
                                  ".map((s) => s.innerText).find((t) => /^HP/i.test(t))") or ""
            if str(self.hp(hid)) not in shown.split():
                out.append(f"{hid}'s phone shows {shown.split()}, the server has {self.hp(hid)}")
        log = (self.inst / "data/events.jsonl").read_text(encoding="utf-8").splitlines()
        told = sum(json.loads(x)["type"] in ("damage_taken", "healed") for x in log)
        landed = self.taps - self.faults["request lost"]
        if told != landed:
            out.append(f"{landed} taps landed and the Story tells of {told}")
        if self.scene == "wifi" and not (self.faults["request lost"] and self.faults["reply lost"]):
            out.append("the wifi never failed, so this proved nothing")
        return out + [f"page error: {e}" for e in self.errors]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scene", choices=("clean", "wifi", "race"))
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--seconds", type=float, default=35)
    a = ap.parse_args()
    if not a.scene:
        # One process each: they share nothing, so they need not queue.
        runs = [subprocess.Popen([sys.executable, __file__, "--scene", s, "--seed", str(a.seed),
                                  "--seconds", str(a.seconds)]) for s in ("clean", "wifi", "race")]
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
