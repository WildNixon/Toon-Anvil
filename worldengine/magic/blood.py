"""Magical bloodlines for the world engine's yearly turn: how a
trait spreads through the people of the map under the ground's magic and its blight, how a house that chooses who has
children moves its traits, how a mark of great workings is handed down and fades, and what a house pays for marrying its
own. It stands on magic/field.py: the same whole numbers (1,000 is "one"), no chance, no model.

No trait and no house is named here: `traits` in config/world_magic.json is empty, and who descends from whom is the
DM's to say."""
from __future__ import annotations

from pathlib import Path

from . import ROOT
from . import field as F

UNIT = F.UNIT
SAY = {"apart": "The people here have grown apart from their kin.", "alike": "The people here are again like their kin."}


def rules(root: Path = ROOT) -> dict:
    r = F.rules(root)
    check(r)
    return r


def check(r: dict) -> None:
    faults = []
    F.whole(faults, "blood", r.get("blood"), ("keep", "rite", "wander"), 0, UNIT)
    F.whole(faults, "blood", r.get("blood"), ("change", "by_magic", "by_blight", "load", "pure", "vigour", "clash"))
    F.whole(faults, "blood", r.get("blood"), ("far",), 1)
    for name, t in F.named(faults, r, "traits").items():
        F.whole(faults, f"trait {name}", t, ("inherit", "apart_at"), 0, UNIT)
        F.whole(faults, f"trait {name}", t, ("select",))
        F.strands_of(faults, f"trait {name}: favoured_by", t.get("favoured_by") if isinstance(t, dict) else None)
        ties = t.get("ties", {}) if isinstance(t, dict) else {}
        if not isinstance(ties, dict) or any(other not in r["traits"] or type(v) is not int for other, v in ties.items()):
            faults.append(f"trait {name}: each tie a whole number, to a trait that is written")
    if faults:
        raise ValueError(F.FILE + ": " + "; ".join(faults))


def part(x: int, d: int) -> int:
    """x over d, rounded toward nothing: a small pull down is lost as a small pull up is, so neither wins by rounding."""
    return x // d if x >= 0 else -(-x // d)


# ---- a trait among the people of the map --------------------------------------------------------------------------------
# A trait: {"favoured_by": {strand: 0 to 1000}, "select": how strongly, "inherit": the thousandths handed down,
#           "ties": {another trait: what a step in this one moves that one, + or -}, "apart_at": the share that makes a people apart}

def spread(share: list[int], state: dict, r: dict, name: str) -> tuple[list[int], list[dict]]:
    """One year of the share of the people holding a trait, place by place (0 to 1000), from the shares as they stood.
    Wandering moves a place toward the mean of those beside it. The ground's magic favours the trait where its strands
    are strong, most where the people are divided. Magic and, far more, blight make the trait appear and vanish of
    themselves, which pulls every place toward half and half. Returns the new shares and the year's events."""
    b, t, out, events = r["blood"], r["traits"][name], [], []
    for i, p in enumerate(share):
        around = [share[j] for j in state["near"][i]]
        spec = F.spectrum(state, i)
        favour = t["select"] * sum(n * spec.get(a, 0) for a, n in t["favoured_by"].items()) // UNIT ** 2
        change = b["change"] + b["by_magic"] * sum(spec.values()) // UNIT + b["by_blight"] * state["blight"][i] ** 2 // UNIT ** 2
        now = p + (part(b["wander"] * (sum(around) - p * len(around)), UNIT * len(around)) if around else 0)
        now += favour * p * (UNIT - p) // UNIT ** 2 + part(min(change, UNIT // 2) * (UNIT - 2 * p), UNIT)  # at most to half, never past it
        out.append(max(0, min(UNIT, now)))
        if (p >= t["apart_at"]) != (out[-1] >= t["apart_at"]):
            events.append(F.event("apart" if out[-1] >= t["apart_at"] else "alike", state, i, name))
    return out, events


# ---- a house ------------------------------------------------------------------------------------------------------------

def breed(mean: dict, chosen: dict, r: dict) -> dict:
    """A house's traits a generation on. mean: each trait's mean in the house; chosen: its mean among those who had
    children; each from 0 to 1000. A trait moves by the thousandths of the gap it hands down, and drags each trait it is
    tied to with it: breed hard for one gift and what it is tied against falls, never below nothing."""
    traits, gap = r["traits"], {k: chosen.get(k, v) - v for k, v in mean.items()}
    if set(mean) - set(traits):
        raise ValueError("no such trait in " + F.FILE + ": " + ", ".join(sorted(set(mean) - set(traits))))
    return {k: max(0, min(UNIT, v + part(traits[k]["inherit"] * gap[k], UNIT)
                          + sum(part(traits[j].get("ties", {}).get(k, 0) * gap[j], UNIT) for j in sorted(gap) if j != k))) for k, v in mean.items()}


def mark(held: int, worked: int, r: dict) -> int:
    """A mark a line carries from great workings (a blessing, a curse), 0 to 1000, a generation on. worked: how much of a
    life was given to them, 0 to 1000. A life adds to the mark, less the more there is; `keep` thousandths are handed down."""
    return r["blood"]["keep"] * (held + r["blood"]["rite"] * worked // UNIT * (UNIT - held) // UNIT) // UNIT


def kinship(tree: dict, a: str, b: str, memo: dict | None = None) -> int:
    """How closely two people are kin, in parts of 2 to the power 40 (halvings stay exact). tree: {person: (father, mother)},
    None for a parent not known, each person written after their parents (a tree out of that order is refused). A
    child's inbreeding is its parents' kinship. memo: hand the same one to every call on a tree and nothing is worked twice."""
    memo = {} if memo is None else memo
    if "" not in memo:
        memo[""] = at = {name: i for i, name in enumerate(tree)}
        late = [name for name, parents in tree.items() for p in parents if p in at and at[p] >= at[name]]
        if late:
            raise ValueError(f"the family tree must name parents before their children: {late[0]} is written before a parent")
    at = memo[""]
    if a is None or b is None or a not in tree or b not in tree:
        return 0
    if at[a] > at[b]:
        a, b = b, a
    if (a, b) not in memo:
        memo[(a, b)] = (2 ** 40 + kinship(tree, *tree[a], memo)) // 2 if a == b else (kinship(tree, a, tree[b][0], memo) + kinship(tree, a, tree[b][1], memo)) // 2
    return memo[(a, b)]


def inbred(tree: dict, child: str, memo: dict | None = None) -> int:
    """A child's inbreeding, 0 to 1000: 0 for parents who are no kin, 250 for a brother's and sister's child."""
    return kinship(tree, *tree[child], memo) * UNIT // 2 ** 40


def cost_of_blood(inbreeding: int, r: dict) -> tuple[int, int]:
    """(health, gift) of a child by its inbreeding, each in thousandths. Health is (1 - inbreeding) to the power blood.load;
    the gift that runs in the blood grows by blood.pure for a child wholly inbred."""
    load = r["blood"]["load"]
    return (UNIT - inbreeding) ** load // UNIT ** (load - 1) if load else UNIT, UNIT + r["blood"]["pure"] * inbreeding // UNIT


def cross(one: dict, two: dict, r: dict) -> tuple[int, int]:
    """A child of two lines far apart ({strand: affinity}): (vigour, clash). Vigour grows with how far apart the lines
    are (feed it to field.mix). Past blood.far, clash grows as the square of what is past it: such a child is frail."""
    b, apart = r["blood"], sum(abs(one.get(a, 0) - two.get(a, 0)) for a in sorted(set(one) | set(two)))
    return b["vigour"] * min(apart, b["far"]) // UNIT, b["clash"] * max(0, apart - b["far"]) ** 2 // UNIT ** 2
