"""Reads what each magic item says of its charges, and writes it down as numbers.

    python3 tools/item_charges.py           writes app/data/compendium/item-charges.json
    python3 tools/item_charges.py --check   says whether the file is what the text gives
    python3 tools/item_charges.py --left    names what says "charges" and was left out, and why

The text is the one in app/data/compendium/magic-items.json. A thing is written
down only when its text says all three in the regular way: how many charges it
has, how many come back, and when. A thing that says less (a ring whose three
wishes never come back, a blade that starts with 1d3) is left out, and the
sheet then gives it no Use button, rather than a count that was guessed.
One thing counts in stars and not in charges: the Robe of Stars has six, and
its text says how many come back at dusk.
Every Potion is something used once; a healing one also says its dice, and one
that harms who drinks it says the words for that.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOOK = ROOT / "app/data/compendium/magic-items.json"
OUT = ROOT / "app/data/compendium/item-charges.json"

ABOUT = ("Made by tools/item_charges.py from the text of magic-items.json: do not edit by hand. "
         "charges: how many a thing holds (max), what comes back (regain: dice, a number, or all), when "
         "(dawn or dusk: once each time the campaign's day turns), the most one use may spend (most, null for 1), "
         "and the book's words for spending the last one (last, where it has any). "
         "consumables: what is used up by one use, with the dice it heals (heal) or null, and the book's words "
         "for what it does to who drinks it (harm, where it harms).")

HAS = re.compile(r"\b(?:has|have|starts with) (\d+) charges\b")
BACK = re.compile(r"\bregains? (all|\d+d\d+(?: \+ \d+)?|\d+) expended charges? daily at (dawn|dusk)\b")
LAST = re.compile(r"((?:If|When) you expend the (?:\w+'s )?last charge,[^\n]*)")
STARS = re.compile(r"^(Six) stars, .*?\bDaily at (dawn|dusk), (\d+d\d+) removed stars reappear\b", re.M)
HARMS = re.compile(r"^If you drink this potion, (you take \d+d\d+ [^\n]*?)\s*$", re.M)
HEALS = re.compile(r"^HP Regained: (\d+d\d+(?: \+ \d+)?)\s*$", re.M)

# Every way the text names a number of charges one use spends.
SPENDS = (
    re.compile(r"\bexpends? (?:no more than |up to |\d+ to )?(\d+) (?:of [\w' ]+? )?charges?\b"),
    re.compile(r"\((?:expends )?(\d+) charges?\)"),
    re.compile(r"\(maximum (\d+)\b"),
)
TABLE = re.compile(r"Charge Cost\n(.*?)(?:\n_|\n\*\*|\Z)", re.S)
ALONE = re.compile(r"^(\d+)$", re.M)


def most_of(text: str, full: int) -> int | None:
    """The most charges one use may spend, or None when the text never says more than one."""
    found = [int(n) for rule in SPENDS for n in rule.findall(text)]
    for table in TABLE.findall(text):
        found += [int(n) for n in ALONE.findall(table)]
    if re.search(r"\bexpend 1 or more charges\b", text):
        found.append(full)
    top = min(full, max(found, default=1))
    return top if top > 1 else None


def read_one(item: dict) -> tuple[dict | None, str]:
    """What one item's text gives, or None and the reason it is left out."""
    text = item.get("text") or ""
    if stars := STARS.search(text):
        return {"max": 6, "regain": stars.group(3), "when": stars.group(2), "most": None}, ""
    has, back = HAS.findall(text), BACK.findall(text)
    if len(set(has)) != 1:
        return None, "it does not say once how many charges it has"
    if len(set(back)) != 1:
        return None, "it does not say once what comes back, and when"
    full = int(has[0])
    regain, when = back[0]
    out = {"max": full, "regain": regain.replace(" ", ""), "when": when, "most": most_of(text, full)}
    last = LAST.search(text)
    if last:
        out["last"] = last.group(1).strip()
    return out, ""


def build(book: list[dict]) -> tuple[dict, dict]:
    charges, left_out, used_once = {}, {}, {}
    for item in book:
        text = item.get("text") or ""
        if item.get("kind") == "Potion":
            heal = HEALS.search(text)
            used_once[item["id"]] = {"heal": heal.group(1).replace(" ", "") if heal else None}
            if harm := HARMS.search(text):
                used_once[item["id"]]["harm"] = harm.group(1)
        if not re.search(r"\bcharges?\b", text, re.I) and not STARS.search(text):
            continue
        row, why = read_one(item)
        if row:
            charges[item["id"]] = row
        else:
            left_out[item["id"]] = why
    return {"_about": ABOUT, "charges": charges, "consumables": used_once}, left_out


def as_text(data: dict) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    data, left_out = build(json.loads(BOOK.read_text(encoding="utf-8")))
    if "--left" in argv:
        for name, why in sorted(left_out.items()):
            print(f"{name}: {why}")
        return 0
    if "--check" in argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == as_text(data)
        print(f"item-charges.json {'is what the text gives' if same else 'is NOT what the text gives: run tools/item_charges.py'}: "
              f"{len(data['charges'])} with charges, {len(data['consumables'])} used once, {len(left_out)} left out")
        return 0 if same else 1
    OUT.write_bytes(as_text(data).encode("utf-8"))
    print(f"wrote {OUT.relative_to(ROOT)}: {len(data['charges'])} with charges, "
          f"{len(data['consumables'])} used once, {len(left_out)} left out")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
