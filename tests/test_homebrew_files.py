"""The files in tests/homebrew: what the readers make of each, against expected.json.

Every file has the shape a real tool gives it, and words of our own.
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from tests.test_words import Screens, setUpModule, tearDownModule  # noqa: F401

HERE = Path(__file__).parent / "homebrew"
READ = """async (files) => {
  const { readBrought } = await import('/homebrew/read-file.js');
  const { levelGaps } = await import('/homebrew/reader.js');
  const out = {};
  for (const [name, b64] of files) {
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const start = performance.now();
    out[name] = { ...await readBrought(name, bytes.buffer), ms: performance.now() - start };
    out[name].gaps = out[name].results.flatMap((r) => (r.brew ? levelGaps(r.brew).map((g) => g.level) : []));
  }
  return out;
}"""


def wrong(want, got):
    """What is not as it should be, in words; empty when all of it is."""
    out = []
    if [r["kind"] for r in got["results"]] != [r["kind"] for r in want["results"]]:
        return [f"found {[(r['kind'], r.get('name') or r.get('brew', {}).get('name')) for r in got['results']]}, why: {got['why']}"]
    for w, r in zip(want["results"], got["results"]):
        b = r.get("brew") or r
        if b["name"] != w["name"]:
            out.append(f"name {b['name']!r}")
        if w["kind"] != "subclass":
            continue
        for key in ("class", "ruleset"):
            if b[key] != w[key]:
                out.append(f"{key} {b[key]!r}")
        feats = [[f["name"], f["level"]] for f in b["features"]]
        if sorted(feats) != sorted(w["features"]):
            out.append(f"features {feats}")
        if sum(1 for f in b["features"] if f.get("_guess")) != w.get("guessed", 0):
            out.append(f"guessed {[f['name'] for f in b['features'] if f.get('_guess')]}")
        table = {k: len(v) for k, v in ((b.get("spellTable") or {}).get("byLevel") or {}).items()}
        if table != w.get("spells", {}):
            out.append(f"spells {table}")
    left = [x for r in got["results"] for x in (r.get("brew") or {}).get("_left") or []]
    if "left" in want and len(left) != want["left"]:
        out.append(f"left over {left}")
    if got["gaps"] != want.get("gaps", []):
        out.append(f"gaps {got['gaps']}")
    if want.get("contains") and want["contains"] not in json.dumps(got["results"]):
        out.append(f"nowhere {want['contains']!r}")
    if want.get("why") and want["why"] not in (got["why"] or ""):
        out.append(f"why {got['why']!r}")
    return out


class Files(Screens):
    def read(self, files):
        import base64
        page = self.open("dm-setup", role="dm")
        got = page.evaluate(READ, [[n, base64.b64encode(b).decode()] for n, b in files])
        page.crashed.clear()    # the pages' own scripts, refused in the sandbox
        return got

    def test_every_shape(self):
        want = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(want), 24)
        got = self.read([(n, (HERE / n).read_bytes()) for n in want])
        bad = {n: wrong(w, got[n]) for n, w in want.items()}
        bad = {n: b for n, b in bad.items() if b}
        print(f"\nhomebrew files: {len(want) - len(bad)} of {len(want)} wholly right", *(f"\n  {n}: {'; '.join(b)}" for n, b in bad.items()))
        self.assertFalse(bad)

    def test_nothing_is_dropped_without_a_word(self):
        """Every sentence of a file is in a feature, in the introduction, or among what is left over."""
        want = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
        names = [n for n in want if n.endswith((".md", ".txt")) and [r["kind"] for r in want[n]["results"]] == ["subclass"]]
        got = self.read([(n, (HERE / n).read_bytes()) for n in names])
        letters = lambda t: re.sub(r"[\W_]+", "", t).lower()  # noqa: E731
        lost = []
        for n in names:
            b = got[n]["results"][0]["brew"]
            have = letters(json.dumps([[f["name"], f["text"]] for f in b["features"]] + [[x["name"], x["text"]] for x in b.get("_left") or []] + [b["flavor"]], ensure_ascii=False).replace("\\n", " "))
            for line in (HERE / n).read_text(encoding="utf-8").replace("leveL", "level,").replace("O hit", "0 hit").replace("1Oth", "10th").splitlines():
                if len(line) > 40 and re.search(r"\byou\b", line, re.I) and "|" not in line:
                    said = letters(re.sub(r"^.*?(?:level[^().]{0,20}\)|\(\d+(?:st|nd|rd|th)\)|feature|level)[*:.) -]*", "", line) or line)
                    if said not in have and letters(line) not in have:
                        lost.append((n, line))
        self.assertEqual(lost, [])

    def test_a_page_a_thousand_deep(self):
        page = "<h1>Oath of Depth</h1><p>Paladin subclass</p>" + "<div>" * 60000 + "<h3>Low</h3><p>At 3rd level, you dig 5 feet.</p>"
        script = "<h1>Oath of Depth</h1><p>Paladin subclass</p><script>let n = document.body; for (let i = 0; i < 20000; i += 1) { const d = document.createElement('div'); n.append(d); n = d; } n.innerHTML = '<h3>Low</h3><p>At 3rd level, you dig 5 feet.</p>';</script>"
        for name, html in (("deep.html", page), ("bold.html", page.replace("<div>", "<b>")), ("built.html", script)):
            with self.subTest(name):
                got = self.read([(name, html.encode())])[name]
                self.assertLess(got["ms"], 6000)
                self.assertTrue(got["why"] or got["results"][0]["brew"]["features"][0]["name"] == "Low")
        # Drawn, this one ends the browser's process. It is read, and never drawn.
        got = self.read([("built.html", script.replace("20000", "3000").encode())])["built.html"]
        self.assertEqual([f["name"] for r in got["results"] for f in r["brew"]["features"]], ["Low"])

    def test_five_megabytes(self):
        page = (HERE / "gmbinder.html").read_text(encoding="utf-8")
        big = page.replace("</body>", "<p>" + "Rain falls on the harbour, and the bell is quiet. " * 105000 + "</p></body>")
        self.assertGreater(len(big), 5_000_000)
        got = self.read([("big.html", big.encode())])["big.html"]
        self.assertEqual([len(r["brew"]["features"]) for r in got["results"]], [4])
        self.assertLess(got["ms"], 8000)


if __name__ == "__main__":
    unittest.main()
