"""What comes out of a PDF: names, classes, titles, levels and whole texts."""
from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from tests._harness import ROOT   # noqa: F401  (puts tools/ on the path)
import extras

if not extras.missing(extras.WRITE_PDF):
    from tests import pdfs


def flat(text):
    return re.sub(r"\s+", " ", text).strip()


def wrong_with(got: list[dict], want: list[dict]) -> list[str]:
    """Everything that is not as it was drawn."""
    out = []
    if [s["name"] for s in got] != [s["name"] for s in want]:
        return [f"names {[s['name'] for s in got]}, not {[s['name'] for s in want]}"]
    for g, w in zip(got, want):
        if g["class"] != w["class"]:
            out.append(f"{w['name']}: class {g['class']}")
        feats = [(f["name"], f["level"]) for f in g["features"]]
        if feats != [(t, n) for t, n, _ in w["features"]]:
            out.append(f"{w['name']}: features {feats}")
            continue
        for f, (t, _, text) in zip(g["features"], w["features"]):
            if f["text"].split("\n\n") != [flat(x) for x in text]:
                out.append(f"{w['name']}, {t}: {f['text']!r}\n   not {text}")
            if f.get("levelGuessed"):
                out.append(f"{t}: level guessed")
        if [flat(x) for x in g["flavor"]["lede"]] != [flat(x) for x in w["lede"]]:
            out.append(f"{w['name']}: lede {g['flavor']['lede']}")
        if bool(g.get("ocr")) != bool(w.get("ocr")) or g["source"].get("version") != w.get("version"):
            out.append(f"{w['name']}: ocr {g.get('ocr')}, version {g['source'].get('version')}")
    return out


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Shapes(unittest.TestCase):
    def read(self, name, data):
        import json                                            # noqa: PLC0415
        import split_pdf                                       # noqa: PLC0415
        with tempfile.TemporaryDirectory() as td:
            pdf = Path(td) / name
            pdf.write_bytes(data)
            report = split_pdf.split(pdf, Path(td) / "out")
            fp = Path(td) / "out" / "subclasses.json"
            return report, json.loads(fp.read_text(encoding="utf-8")) if fp.exists() else []

    def test_each_shape_is_wholly_right(self):
        right = 0
        for name, make in pdfs.CASES.items():
            with self.subTest(name):
                data, want = make()
                report, got = self.read(f"{name}.pdf", data)
                self.assertEqual("\n".join(wrong_with(got, want)), "")
                self.assertIsNone(report["why"])
                right += 1
        print(f"\nPDFs wholly right: {right} of {len(pdfs.CASES)}")


if __name__ == "__main__":
    unittest.main()
