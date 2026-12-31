"""War magic as the world engine counts it: how strong a caster is, and what a working costs the one who works it.

It reads config/magic.json and nothing else. The schools and the prices there are plain stand-ins, PROVISIONAL like
every number of the engine: change the file to suit a setting of your own."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = "config/magic.json"


def load(root: Path = ROOT) -> dict:
    return json.loads((Path(root) / FILE).read_text(encoding="utf-8"))


def sheet(system: dict, who: dict) -> dict:
    """What is measured about one caster: {"name", "temper"}. Temper is 0 to 20. Reach is the strongest working (its
    Heat, 1 to 9) the caster can work without overreaching, Embers how many workings of each Heat they have in a day,
    and Force how hard a working of theirs is to turn aside."""
    temper = int(who.get("temper", 0))
    draw = int(who.get("draw", max(-1, min(5, temper // 4))))
    reach = min(9, (temper + 1) // 2) if temper else 0
    caps = {1: 4, 2: 4, 3: 4, 4: 3, 5: 3, 6: 3, 7: 2, 8: 2, 9: 1}
    embers = {h: max(0, min(caps[h], 1 + temper - (2 * h - 1))) for h in range(1, reach + 1)}
    return {"name": who.get("label") or who["name"], "temper": temper, "draw": draw, "reach": reach,
            "embers": embers, "force": 10 + draw + temper // 3}


def toll_for(system: dict, heat: int) -> dict:
    """The price of a working of this Heat."""
    return next(t for t in system["tolls"] if t["heats"][0] <= heat <= t["heats"][1])
