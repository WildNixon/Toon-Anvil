"""leftovers_train.py - learn the numbers of tools/leftovers.json, and grade them.

    python3 tools/leftovers_train.py             the grade by parts held back, writes nothing
    python3 tools/leftovers_train.py --write     learn from all of it and write leftovers.json
    python3 tools/leftovers_train.py --exam      grade the written file on tests/leftovers_exam.json

It learns from the free rules in app/data/compendium and the invented texts of
tests/leftovers_texts.json. The exam is never learned from. Learning needs numpy
(requirements-reports.txt); the app and the exam need nothing.
"""
from __future__ import annotations

import json
import random
import re
import sys
import zlib
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import leftovers  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TEXTS, EXAM = ROOT / "tests" / "leftovers_texts.json", ROOT / "tests" / "leftovers_exam.json"
KINDS = ["spell", "item", "creature", "feature", "rule", "other"]
SURE = 0.65                    # chosen by the parts held back, before the exam was opened
SURER = 0.85                   # to speak against the reader; chosen the same way
UNIT = 0.02
# The free rules are worded as in 2024, and most books as in 2014.
OLDER = [(r"(Melee|Ranged) Attack Roll:_? ([+]\d+)", r"\1 Weapon Attack:_ \2 to hit"), (r"\bMagic action\b", "action"), (r"\bas a Bonus Action\b", "as a bonus action"),
         (r"_Failure:_", "On a failed save,"), (r"_Success:_ Half damage", "or half as much damage on a successful one"), (r"\bhas the (\w+) condition\b", r"is \1"),
         (r"\btake a Magic action to\b", "use an action to")]


def heads(kind: str, x: dict) -> str:
    """The printed lines over a thing, as a part that is filed has them."""
    if kind == "spell":
        return f"Level {x['level']} {x['school']}\nCasting Time: {x['castingTime']}\nRange: {x['range']}\nComponents: {x['components']}\nDuration: {x['duration']}\n"
    if kind == "item":
        return f"{x['kind']}, {x['rarity']}{' (requires attunement)' if x['attunement'] else ''}\n"
    if kind == "creature":
        return f"{x['size']} {x['type']}, {x['alignment']}\nArmor Class {x['ac']}\nHit Points {x['hp']} ({x['hitDice']})\nSpeed {x['speed']}\nSTR DEX CON INT WIS CHA\nSenses {x['senses']}\nLanguages {x['languages']}\nChallenge {x['crText']} ({x['xp']} XP)\n"
    return f"Prerequisite: {x['prerequisite']}\n" if x.get("prerequisite") else ""


def free_rules() -> list[tuple[str, str, str]]:
    """(kind, what must not be parted, text)"""
    out = []

    def add(kind, name, text, x=None):
        over = heads(kind, x) if x else ""
        if over:
            add(kind, name, over + (text or ""))
        family = re.sub(r"\W", "", re.sub(r"\(.*?\)|,.*", "", name).split()[-1].lower())      # an "Adult" and a "Young" one are of a family
        out.append((kind, kind + family, re.sub(re.escape(name), "thing", re.sub(r"\*\*", "", text or ""), flags=re.I)))

    def book(name):
        return json.loads((ROOT / "app" / "data" / "compendium" / f"{name}.json").read_text(encoding="utf-8"))

    for s in book("spells"):
        add("spell", s["name"], s["text"], s)
    for s in book("magic-items"):
        add("item", s["name"], s["text"], s)
    for m in book("monsters"):
        add("creature", m["name"], "\n".join(f"{a['name']}. {a['text']}" for k in ("traits", "actions", "bonusActions", "reactions", "legendaryActions") for a in m[k] or []), m)
    for c in book("classes"):
        lists = [f for v in (c["options"] or {}).values() if isinstance(v, list) for f in v]
        for f in [*c["features"], *(f for s in c["subclasses"] for f in s["features"]), *lists]:
            add("feature", f["name"], f["text"])
    for f in [*book("feats"), *(t for s in book("species") for t in s["traits"])]:
        add("feature", f["name"], f["text"], f)
    for s in [*book("glossary"), *book("conditions")]:
        add("rule", s["name"], s["text"])
    return out


def all_texts() -> list[tuple[str, str, str]]:
    ours = [(k, f"own{i}", t) for i, (k, t) in enumerate(json.loads(TEXTS.read_text(encoding="utf-8")))]
    return [x for x in free_rules() + ours if len(leftovers.words_of(x[2])) >= leftovers.FEWEST]


def also(text: str, r: random.Random) -> list[str]:
    """The text, the text in the older wording, and a piece of it: a leftover is often a piece."""
    out = [text]
    older = text
    for a, b in OLDER:
        older = re.sub(a, b, older)
    if older != text:
        out.append(older)
    parts = re.split(r"(?<=[.!?])\s+", text)
    if len(parts) > 3:
        at = r.randrange(len(parts) - 1)
        out.append(" ".join(parts[at:at + r.randint(2, 4)]))
    return [t for t in out if len(leftovers.words_of(t)) >= leftovers.FEWEST]


def learn(texts, keep=10000, rounds=10, rate=0.5, shrink=2e-5) -> dict:
    import numpy as np                         # noqa: PLC0415
    r = random.Random(7)
    rows = [(KINDS.index(k), leftovers.marks_of(leftovers.words_of(t))) for k, group, text in texts for t in also(text, r) for _ in range(3 if group.startswith("own") else 1)]
    count = Counter(m for _, marks in rows for m in marks)
    vocabulary = sorted(sorted((m for m, n in count.items() if n > 1), key=lambda m: (-count[m], m))[:4 * keep])

    def fit(vocabulary):
        at = {m: i for i, m in enumerate(vocabulary)}
        ready = [(y, np.array(sorted(at[m] for m in marks if m in at), int), 1 / max(1, len(marks)) ** 0.5) for y, marks in rows]
        many = Counter(y for y, _ in rows)
        weigh = [(len(rows) / (len(KINDS) * many[i])) ** 0.5 if many[i] else 0 for i in range(len(KINDS))]
        w, g, base = np.zeros((len(at), len(KINDS))), np.full((len(at), 1), 0.01), np.zeros(len(KINDS))
        order = list(range(len(ready)))
        for _ in range(rounds):
            r.shuffle(order)
            for i in order:
                y, x, v = ready[i]
                z = w[x].sum(0) * v + base
                p = np.exp(z - z.max())
                p /= p.sum()
                p[y] -= 1
                p *= weigh[y]
                g[x] += v * v
                w[x] -= rate * (p * v / np.sqrt(g[x]) + shrink * w[x])
                base -= 0.02 * p
        return w, base

    w, base = fit(vocabulary)                  # first with many words, then again with those that say most
    says = np.abs(w - w.mean(1, keepdims=True)).max(1)
    vocabulary = sorted(vocabulary[i] for i in np.argsort(-says, kind="stable")[:keep])
    w, base = fit(vocabulary)
    whole = np.rint((w - w.mean(1, keepdims=True)) / UNIT).astype(int)
    return {"about": "Learned by tools/leftovers_train.py from the free rules (SRD 5.2.1, CC BY 4.0) and invented text. See tools/leftovers.py.",
            "kinds": KINDS, "sure": SURE, "surer": SURER, "unit": UNIT, "base": [round(float(b), 3) for b in base],
            "marks": {m: row for m, row in zip(vocabulary, whole.tolist()) if any(row)}}


def grade(answers) -> dict:
    """`answers` are (what it is, how likely each kind is)."""
    out = {}
    for sure in sorted({0.5, 0.8, SURE}):
        told = [(k, max(c, key=c.get)) for k, c in answers if max(c.values()) >= sure]
        told = [(k, g) for k, g in told if g != "other"]
        things, others = sum(k != "other" for k, _ in answers), sum(k == "other" for k, _ in answers)
        out[sure] = {"told": sum(k != "other" for k, _ in told) / max(1, things), "right": sum(k == g for k, g in told) / max(1, len(told)),
                     "wrongly": sum(k == "other" for k, _ in told), "others": others, "wrong": Counter((k, g) for k, g in told if k != g)}
    return out


def second(answers) -> dict:
    """Each thing filed rightly, and filed as each of the other kinds."""
    lists = {"spell": "spell", "item": "magic_item", "creature": "monster", "feature": "feat", "rule": "rule"}
    out = {}
    for sure in sorted({0.7, SURER}):
        things = [(k, max(c, key=c.get), max(c.values()) >= sure) for k, c in answers if k != "other"]
        flags = [(k, g) for k, g, s in things for filed in lists if filed != k and s and g not in leftovers.FILED[lists[filed]]]
        out[sure] = {"things": len(things), "alarms": sum(s and g not in leftovers.FILED[lists[k]] for k, g, s in things),
                     "flagged": len(flags) / max(1, 4 * len(things)), "named": sum(k == g for k, g in flags) / max(1, len(flags))}
    return out


def show(answers) -> None:
    for sure, g in grade(answers).items():
        print(f"  {sure}{' *' if sure == SURE else '  '} says something of {g['told']:.0%} of the things, {g['right']:.1%} of what it says is right, "
              f"{g['wrongly']} of {g['others']} other texts called a thing")
    print("  wrong at the one used:", dict(grade(answers)[SURE]["wrong"]))
    for sure, g in second(answers).items():
        print(f"  filed parts, {sure}{' *' if sure == SURER else '  '} {g['alarms']} wrong alarms on {g['things']} filed rightly; of those filed wrongly {g['flagged']:.0%} flagged, "
              f"{g['named']:.1%} of the flags name the right kind")


def main(argv) -> int:
    if "--exam" in argv:
        show([(k, leftovers.chances(leftovers.words_of(t))) for k, t in json.loads(EXAM.read_text(encoding="utf-8"))])
        return 0
    texts = all_texts()
    print(len(texts), "texts:", dict(Counter(k for k, _, _ in texts)))
    if "--write" in argv:
        model = learn(texts)
        leftovers.NUMBERS.write_text(json.dumps(model, ensure_ascii=True, separators=(",", ":")).replace('],"', '],\n"') + "\n", encoding="utf-8", newline="\n")
        print("wrote", leftovers.NUMBERS.name, leftovers.NUMBERS.stat().st_size, "bytes,", len(model["marks"]), "marks")
        return 0
    answers = []
    for part in range(5):
        held = [x for x in texts if zlib.crc32(x[1].encode()) % 5 == part]
        model = learn([x for x in texts if zlib.crc32(x[1].encode()) % 5 != part])
        answers += [(k, group, leftovers.chances(leftovers.words_of(t), model)) for k, group, t in held]
    print("all of it, held back in five parts")
    show([(k, c) for k, _, c in answers])
    print("the invented texts alone")
    show([(k, c) for k, group, c in answers if group.startswith("own")])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
