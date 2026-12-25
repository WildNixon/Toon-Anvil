"""The G2 collector (tools/g2_collect.mjs) against foundry-gym/contracts/G2-artifacts.md.

A gym lane judges the market by what this command writes. So a fault of the app
has to reach it as wrong lines: never as a run that did not finish, and never as
right lines. Each test here breaks one thing in a scratch copy of the tree and
looks at what is written. What is right is the lane's to say, and nothing here
says it a second time.

No browser and no server.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests._harness import ROOT

LINES = ("shelf_days", "price_again", "demand", "round_trip", "regard", "haggle", "ripples", "steps")
# What the contract says each word of G2_BREAK spoils. The other files are as in a sound run.
SPOILS = {
    "restock": {"shelf_days", "price_again"}, "demand": {"demand", "round_trip", "regard"},
    "haggle": {"haggle"}, "ripples": {"ripples"}, "steps": {"steps"},
}
MARKET, STOCK, RIPPLES = "app/modes/shop/market.js", "app/modes/shop/stock.js", "app/core/ripples.js"
REGARD, CAMPAIGN = "app/core/regard.js", "app/core/campaign.js"
# Every function of the app the command asks, and where it is.
ASKED = {
    MARKET: ("hereOf", "nextCart", "askingPrice", "purchaseEvent", "regardNow", "setRegard", "setCustom", "followFaction",
             "haggleDoor", "tryHaggle", "haggleEvent"),
    STOCK: ("standing", "wasPricedBefore", "priceAgain", "loadCatalog", "makeShop", "carry"),
    "app/modes/shop/pricing.js": ("offerFor",),
    RIPPLES: ("standAt", "rippling", "ripplesOf", "answering"),
    CAMPAIGN: ("standingEvent",), REGARD: ("standingWords",),
    "app/core/events.js": ("describe",), "app/core/chartdata.js": ("buildMetric",), "app/core/ties.js": ("readWorld",),
}


def scratch(into: Path) -> Path:
    """The parts of the tree the command reads. The books are linked, not copied."""
    for path in (ROOT / "app").rglob("*.js"):
        to = into / path.relative_to(ROOT)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, to)
    (into / "app" / "data").symlink_to(ROOT / "app" / "data")
    (into / "tools").mkdir()
    for path in [*(ROOT / "tools").glob("*.py"), *(ROOT / "tools").glob("*.json"), ROOT / "tools" / "g2_collect.mjs"]:
        shutil.copy(path, into / "tools")
    shutil.copy(ROOT / "VERSION", into)
    return into


def collect(tree: Path, run: Path | None, **env) -> subprocess.CompletedProcess:
    whole = {k: v for k, v in os.environ.items() if k not in ("G2_BREAK", "GYM_RUN_DIR")}
    if run is not None:
        run.mkdir(parents=True, exist_ok=True)
        whole["GYM_RUN_DIR"] = str(run)
    return subprocess.run(["node", str(tree / "tools" / "g2_collect.mjs")], cwd=tree, env={**whole, **env},
                          capture_output=True, text=True, timeout=120)


def read(run: Path) -> dict:
    return {n: [json.loads(line) for line in (run / f"{n}.jsonl").read_text(encoding="utf-8").splitlines()] for n in LINES}


def differs(a: dict, b: dict) -> set:
    return {n for n in LINES if a[n] != b[n]}


class Collector(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="g2-collect-")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.top = Path(cls.tmp.name)
        cls.tree = scratch(cls.top / "tree")
        cls.done = collect(cls.tree, cls.top / "sound")
        if cls.done.returncode:
            raise AssertionError(f"the command does not run on this tree: {cls.done.stderr[-2000:]}")
        cls.sound = read(cls.top / "sound")

    def run_with(self, *changes) -> dict:
        """What is written when the app is another: each change is (file, function, what takes its place)."""
        was = {}
        try:
            for rel, name, body in changes:
                path = self.tree / rel
                text = path.read_text(encoding="utf-8")
                was.setdefault(path, text)
                if rel.endswith(".py"):
                    self.assertIn(f"def {name}(", text)
                    text += f"\n\nreal_{name} = {name}\n\n\n{body}\n"
                else:
                    text, n = re.subn(rf"^export (async function|function|const) {name}\b", rf"\1 real_{name}", text, flags=re.M)
                    self.assertEqual(n, 1, f"{rel} has no {name} of its own")
                    text += f"\nexport {body}\n"
                path.write_text(text, encoding="utf-8")
            run = self.top / "changed"
            shutil.rmtree(run, ignore_errors=True)
            got = collect(self.tree, run)
            self.assertEqual(got.returncode, 0, got.stderr[-1500:])
            rows = read(run)
        finally:
            for path, text in was.items():
                path.write_text(text, encoding="utf-8")
        for name in LINES:
            self.assertEqual([r["id"] for r in rows[name]], [r["id"] for r in self.sound[name]], f"{name}: a line is missing")
        return rows

    # -- a sound run -------------------------------------------------------

    def test_a_sound_run_writes_every_file_and_no_fault(self):
        self.assertEqual({p.name for p in (self.top / "sound").iterdir()}, {f"{n}.jsonl" for n in LINES} | {"g2-manifest.json"})
        said = json.loads((self.top / "sound" / "g2-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((said["contract"], said["break"]), ("G2", None))
        self.assertEqual(said["version"], (ROOT / "VERSION").read_text(encoding="utf-8").strip())
        self.assertEqual(said["rows"], {f"{n}.jsonl": len(self.sound[n]) for n in LINES})
        self.assertEqual([r for n in LINES for r in self.sound[n] if "app_error" in r], [])

    def test_every_line_has_the_fields_the_contract_names(self):
        stands = {"id", "size", "standing"}
        lines = {
            "shelf_days": {"shop", "sales", "looks", "record_same", "log"},
            "price_again": {"shop", "offered", "after", "changed", "unknown", "offered_after", "twice_same"},
            "demand": {"campaign", "shop", "row", "bought", "attitude", "answer", "log"},
            "round_trip": {"shop", "attitude", "row", "buy_at", "n", "sell_at", "paid", "cost", "offers", "log"},
            "regard": {"shop", "steps", "player", "record_fields", "log"},
            "haggle": {"shop", "day", "past", "ask", "door", "result", "event", "after", "log"},
            "ripples": {"factions", "day", "steps", "player_told"},
            "steps": {"value", "words", "story", "chart_dm", "chart_player", "tie"},
        }
        shops = {
            "shelf_days": {"id", "size", "campaignId", "stock"}, "price_again": {"type", "size", "has", "stock"},
            "demand": stands, "round_trip": stands | {"stock"}, "regard": stands | {"made", "stock"},
            "haggle": {"id", "standing", "haggle"},
        }
        for name in LINES:
            for r in self.sound[name]:
                self.assertEqual(({"id"} | lines[name]) - set(r), set(), f"{name} {r['id']}")
                self.assertEqual(shops.get(name, set()) - set(r.get("shop", {})), set(), f"{name} {r['id']}: shop")
        for r in self.sound["round_trip"]:
            (row,) = r["shop"]["stock"]
            self.assertEqual(({k: row[k] for k in r["row"]}, row["qty"]), (r["row"], 12), r["id"])

    def test_two_runs_write_the_same_bytes(self):
        collect(self.tree, self.top / "again")
        for n in LINES:
            self.assertEqual((self.top / "sound" / f"{n}.jsonl").read_bytes(), (self.top / "again" / f"{n}.jsonl").read_bytes(), n)

    def test_it_writes_in_the_run_folder_and_nowhere_else(self):
        def there():
            return {str(p.relative_to(self.tree)) for p in self.tree.rglob("*") if "data" not in p.parts}
        before = there()
        self.assertEqual(collect(self.tree, self.top / "elsewhere").returncode, 0)
        self.assertEqual(there(), before)

    def test_the_story_lines_are_as_the_cases_say(self):
        odd = [s["day"] for r in self.sound["shelf_days"] for s in r["sales"] if not isinstance(s["day"], int)]
        self.assertTrue({None, 2.5, "3"} <= set(odd), odd)
        for r in self.sound["shelf_days"]:
            for sale, line in zip(r["sales"], r["log"], strict=True):
                self.assertEqual((line["payload"]["stockKey"], line["payload"].get("day")), (sale["key"], sale["day"]))
                self.assertEqual("good" in line["payload"], not sale["old"])
        for r in self.sound["haggle"]:
            for past, line in zip(r["past"], r["log"], strict=True):
                self.assertEqual((line["characterId"], line["payload"].get("way"), line["payload"].get("day")), (past["hero"], past["way"], past["day"]))

    def test_it_holds_what_amendment_3_asks(self):
        ids = {re.sub(r"^a?\d+-", "", row["key"]): r for r in self.sound["price_again"] if r["offered"] for row in r["shop"]["stock"]}
        for thing in ("elemental-gem", "manual-of-golems", "candle-of-invocation"):
            self.assertIn(thing, ids)
        self.assertTrue({"necklace-of-fireballs", "bag-of-beans", "deck-of-illusions"} & set(ids))
        # Two things named in another script, bought in the region where the price is asked, and one of them is the one asked for.
        two = [r for r in self.sound["demand"] if not re.search("[a-z]", r["row"]["name"], re.I)
               and {b["region"] for b in r["bought"]} == {r["campaign"]["region"]}
               and len({b["name"].strip().lower() for b in r["bought"]}) == 2]
        self.assertTrue(two)
        for r in two:
            self.assertIn(r["row"]["name"].lower(), {b["name"].strip().lower() for b in r["bought"]})

    # -- broken on purpose -------------------------------------------------

    def test_each_break_spoils_its_own_files_and_no_other(self):
        for word, files in SPOILS.items():
            with self.subTest(word):
                run = self.top / f"break-{word}"
                self.assertEqual(collect(self.tree, run, G2_BREAK=word).returncode, 0)
                self.assertEqual(json.loads((run / "g2-manifest.json").read_text(encoding="utf-8"))["break"], word)
                rows = read(run)
                self.assertEqual(differs(rows, self.sound), files)
                self.assertEqual([len(rows[n]) for n in LINES], [len(self.sound[n]) for n in LINES])

    def test_what_stops_it_writes_nothing(self):
        gone = self.tree / MARKET
        text = gone.read_text(encoding="utf-8")
        cases = [
            ("no folder is named", None, {}, "GYM_RUN_DIR", 2),
            ("a word it does not know", self.top / "stop-1", {"G2_BREAK": "restocking"}, "restocking", 2),
            ("a function that is not there", self.top / "stop-2", {}, "askingPrice() is not exported", 1),
        ]
        for what, run, env, says, code in cases:
            with self.subTest(what):
                if code == 1:
                    gone.write_text(re.sub(r"^export (function|const) askingPrice\b", r"\1 askingPrice", text, flags=re.M), encoding="utf-8")
                try:
                    got = collect(self.tree, run, **env)
                finally:
                    gone.write_text(text, encoding="utf-8")
                self.assertEqual(got.returncode, code, got.stderr)
                self.assertIn(says, got.stderr)
                self.assertEqual([p for p in run.iterdir()] if run else [], [])

    # -- a fault of the app is wrong lines ----------------------------------

    def test_a_fault_of_the_app_shows_in_its_file(self):
        shop, camp = "def redact_shop(record, profile):\n    out = real_redact_shop(record, profile)\n", "def redact_campaign(record, profile):\n    out = real_redact_campaign(record, profile)\n"
        table = "tools/table.py"
        faults = [
            ("no cart ever comes", {"shelf_days"}, MARKET, "leftNow", "const leftNow = (shop, events) => real_leftNow(shop, events, null);"),
            ("the tap changes nothing", {"price_again"}, STOCK, "priceAgain", "const priceAgain = (shop) => ({ shop, changed: 0, unknown: 0 });"),
            ("nothing gets dearer", {"demand", "round_trip"}, MARKET, "demandFor", "const demandFor = (...a) => ({ ...real_demandFor(...a), factor: 1 });"),
            ("names in another script are one good", {"demand"}, MARKET, "goodOf", "function goodOf(row) { return slug(row?.name); }"),
            ("a thing forgets what it cost", {"round_trip"}, STOCK, "carry", "function carry(item) { return real_carry(item); }"),
            ("custom never raises", {"regard"}, MARKET, "regardNow",
             "function regardNow(...a) { const r = real_regardNow(...a); return { ...r, now: r.set, step: repute(r.set).label, raised: false }; }"),
            ("custom raises by two steps", {"regard"}, MARKET, "regardNow",
             "function regardNow(shop, events) { const r = real_regardNow(shop, events);\n"
             "  const { now, step } = r.raised ? real_regardNow({ ...shop, standing: r.now }, events) : r; return { ...r, now, step }; }"),
            ("a player is sent custom", {"regard"}, table, "redact_shop", shop + "    return {**out, 'custom': record.get('custom')}"),
            ("a player is sent what is kept", {"regard"}, table, "redact_shop", shop + "    return {**out, 'stock': record['stock']}"),
            ("a player is not told the regard", {"regard"}, table, "redact_shop", shop + "    return {k: v for k, v in out.items() if k != 'regard'}"),
            ("the server counts no custom", {"regard"}, table, "spent_by", "def spent_by(ev):\n    return None"),
            ("every way is open", {"haggle"}, MARKET, "haggleDoor",
             "function haggleDoor(...a) { const d = real_haggleDoor(...a); const open = { open: true, why: null };\n"
             "  return { ...d, ...open, ways: Object.fromEntries(Object.keys(d.ways).map((w) => [w, open])) }; }"),
            ("an accepted change ripples on", {"ripples"}, RIPPLES, "rippling", "const rippling = (change) => real_rippling((c) => change(c));"),
            ("a player is sent ripples", {"ripples"}, table, "redact_campaign", camp + "    return {**out, **{k: record[k] for k in ('ripples',) if k in record}}"),
            ("a standing is a number alone", {"steps"}, REGARD, "standingWords", "function standingWords(n) { return String(n); }"),
        ]
        for what, files, rel, name, body in faults:
            with self.subTest(what):
                self.assertEqual(differs(self.run_with((rel, name, body)), self.sound), files)

    def test_a_shelf_that_throws_is_said_on_each_line(self):
        rows = self.run_with((MARKET, "leftNow", "function leftNow() { throw new Error('no shelf'); }"))
        self.assertEqual(differs(rows, self.sound), {"shelf_days"})
        for r in rows["shelf_days"]:
            self.assertIn("standing() threw: no shelf", r["app_error"])
            self.assertEqual({look["left"] for look in r["looks"]}, {None})

    def test_no_function_that_throws_or_gives_nothing_stops_the_run(self):
        faults = [(rel, name) for rel, names in ASKED.items() for name in names] + [
            ("tools/table.py", "redact_shop"), ("tools/table.py", "redact_campaign")]
        for rel, name in faults:
            for what, js, py in (("throws", "throw new Error('broken')", "raise ValueError('broken')"), ("gives nothing", "return null", "return None")):
                if (name, what) in (("nextCart", "gives nothing"), ("hereOf", "gives nothing")):
                    continue        # no cart, and nowhere to be, are answers
                with self.subTest(f"{name}() {what}"):
                    rows = self.run_with((rel, name, f"def {name}(*a):\n    {py}" if rel.endswith(".py") else f"function {name}() {{ {js}; }}"))
                    faulty = {n for n in LINES if any("app_error" in r for r in rows[n])}
                    self.assertTrue(faulty, "no line says so")
                    self.assertTrue(faulty <= differs(rows, self.sound))


if __name__ == "__main__":
    unittest.main()
