"""Look over a folder of PDFs and say what kinds of book they are.

    python tools/pdf_survey.py D:\\downloads
    python tools/pdf_survey.py D:\\downloads --out survey.json --pages 30

For each PDF: its size, pages, what made it, whether it has letters or is only
pictures, how many columns, and how often the marks of each kind of content
show up (spells, monsters, items, subclasses, feats, species, rules of its own).
It reads a sample of pages, not the whole book, so a big folder takes minutes.

Nothing is sent anywhere and no page text is kept: the report holds counts, the
book's file name and a few of its largest headings. It is a small file a person
can read through and hand on.
"""
from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

MARKS = {
    "spell": r"casting time\b",
    "monster": r"\barmor class\b.{0,200}?\bhit points\b",
    "monster2024": r"\bAC \d+.{0,80}?\bHP \d+",
    "item": r"requires attunement|\b(?:wondrous item|weapon|armor|ring|rod|staff|wand|potion),? ?\(?[^.\n]{0,40}\b(?:common|uncommon|rare|very rare|legendary|artifact)\b",
    "subclass": r"\b(?:at|starting at|beginning at) \d{1,2}(?:st|nd|rd|th) level\b|\blevel \d{1,2}: ",
    "class": r"\bhit (?:point )?dic?e:? ?(?:1)?d\d+ per\b",
    "feat": r"^prerequisite:",
    "species": r"ability score increase|\bcreature type:",
    "background": r"skill proficiencies:|\bequipment:.{0,200}\bfeat(?:ure)?:",
    "rule": r"\b(?:optional|variant) rule\b|\bnew rule\b|\bhouse rule\b",
    "table": r"^d(?:4|6|8|10|12|20|100)\b",
    "adventure": r"read (?:or paraphrase )?(?:the following )?aloud|\bboxed text\b|^area \d|^[a-z]?\d{1,2}[a-z]?\. [a-z]",
    "points": r"\b(?:psi|spell|ki|focus|hero|sanity|stress|honor|renown|piety) points?\b",
    "vehicle": r"\b(?:crew|cargo capacity|travel pace|hull|helm)\b",
}
FLAGS = re.I | re.M | re.S


def _sample(n: int, most: int) -> list[int]:
    if n <= most:
        return list(range(n))
    step = n / most
    return sorted({min(n - 1, int(i * step)) for i in range(most)})


def _columns(words, width) -> int:
    """How many columns the body is set in, by where lines begin."""
    if len(words) < 80:
        return 1
    starts = Counter(round(w["x0"] / width * 20) for w in words)
    lefts = [b for b, c in starts.items() if c > len(words) * 0.06]
    lefts.sort()
    groups = 1
    for a, b in zip(lefts, lefts[1:]):
        if b - a >= 4:
            groups += 1
    return min(groups, 4)


def _is_picture(page, letters: int) -> bool:
    """A page whose body is a picture. A web site's stamp can put a line of real
    letters on every page of a scan, so a few letters do not make it readable."""
    if letters >= 250:
        return False
    if letters < 40:
        return bool(page.images)
    whole = float(page.width) * float(page.height) or 1
    seen = 0.0
    for im in page.images:
        wide = min(im["x1"], page.width) - max(im["x0"], 0)
        high = min(im["bottom"], page.height) - max(im["top"], 0)
        seen = max(seen, max(0, wide) * max(0, high) / whole)
    return seen > 0.7


def look(path: Path, most: int) -> dict:
    import pdfplumber

    out = {"file": path.name, "mb": round(path.stat().st_size / 1e6, 1)}
    began = time.monotonic()
    try:
        pdf = pdfplumber.open(str(path))
    except Exception as exc:  # noqa: BLE001  the report says why, whatever it was
        return {**out, "error": f"{type(exc).__name__}: {exc}"[:160]}
    with pdf:
        meta = pdf.metadata or {}
        n = len(pdf.pages)
        out.update(pages=n, madeBy=str(meta.get("Creator") or "")[:60], producer=str(meta.get("Producer") or "")[:60])
        hits, cols, sizes, heads = Counter(), Counter(), Counter(), Counter()
        letters = pictures = unread = odd = 0
        for at in _sample(n, most):
            try:
                page = pdf.pages[at]
                text = page.extract_text() or ""
                words = page.extract_words(extra_attrs=["size"])
            except Exception:  # noqa: BLE001
                unread += 1
                continue
            letters += len(text)
            pictures += _is_picture(page, len(text))
            odd += sum(1 for ch in text if "\ue000" <= ch <= "\uf8ff" or ch == "\ufffd")
            cols[_columns(words, float(page.width) or 1)] += 1
            for kind, mark in MARKS.items():
                hits[kind] += len(re.findall(mark, text, FLAGS))
            for w in words:
                sizes[round(w["size"])] += 1
            body = sizes.most_common(1)[0][0] if sizes else 0
            line: list[str] = []
            for w in words:
                if w["size"] >= body * 1.6 and len(w["text"]) > 1:
                    line.append(w["text"])
                elif line:
                    heads[" ".join(line)[:48]] += 1
                    line = []
        seen = len(_sample(n, most))
        out.update(
            sampled=seen,
            lettersPerPage=round(letters / max(1, seen)),
            picturePages=pictures,
            unreadPages=unread,
            oddLetters=odd,
            columns=cols.most_common(1)[0][0] if cols else 0,
            marks={k: v for k, v in hits.items() if v},
            headings=[h for h, _ in heads.most_common(8)],
            seconds=round(time.monotonic() - began, 1),
        )
    kinds = sorted(out["marks"], key=lambda k: -out["marks"][k])[:3]
    out["looksLike"] = ("pictures only, no letters" if out["lettersPerPage"] < 60 or pictures > seen * 0.8 else ", ".join(kinds) or "words with no marks we know")
    return out


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 1
    opt = dict(zip(sys.argv, sys.argv[1:]))
    most = int(opt.get("--pages", 24))
    root = Path(args[0])
    books = sorted(root.rglob("*.pdf")) if root.is_dir() else [root]
    rows = []
    for i, path in enumerate(books, 1):
        row = look(path, most)
        rows.append(row)
        print(f"{i}/{len(books)}  {row.get('pages', '?'):>4} p  {row['mb']:>7} MB  "
              f"{row.get('looksLike', row.get('error', ''))[:44]:<44}  {path.name[:50]}", flush=True)
    tally = Counter(r.get("looksLike", "could not be opened").split(",")[0] for r in rows)
    report = {"books": len(rows), "byKind": dict(tally.most_common()), "rows": rows}
    out = Path(opt.get("--out", "pdf-survey.json"))
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"\n{len(rows)} books. The report is in {out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
