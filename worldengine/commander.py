"""A commander's plan for one battle: who stands on the left, in the centre, on the right and behind, and
whether they stand close or loose.

The battle (battle.py) takes no orders while it is fought. What it does take is which band stands where, since
bands are set out in the order they are listed, and close or loose order. So that is all a commander may choose. He is
shown a scout's blurred picture of the enemy, fights each arrangement a few times in his head, and keeps a change only
when it did better on the same made-up days. He goes over the four wings and the order once for each point of skill, 0
to 3, and stops when nothing helps. Skill 0 is the plain plan: the very army that was given, so the same battle to the
last man.

He is no prophet: his trial battles have odd seeds and a real one always has an even seed (`real`, `trials`), so he
can never have seen the day itself. His reason is kept, in words.

What it does not do: it changes no roll and no number of the battle, gives nobody more men, and does not guess what the
enemy's own commander will do. The search is greedy, so a better plan may exist.

What it is worth, on even made-up armies of twelve bands (200 battles a line, so give or take seven in a
hundred): in the open, skill 3 won 61 in 100 of the decided battles and skill 1 won 60, so the later passes add little
or nothing; on hills skill 3 won 50, which is no gain at all. It proves nothing about the DM's peoples.

  python -m worldengine.commander                 skill 3 against 0 on even armies (free, some seconds)
  python -m worldengine.commander --battles 400 --ground hills

Whole numbers only. Its numbers live in config/world_war.json."""
from __future__ import annotations

import argparse
import sys

from . import battle, chance

COMMANDER_DEFAULTS = {"commander_trials": 12, "commander_blur": 200}
COMMANDER_LIMITS = {"commander_trials": (1, 60), "commander_blur": (0, 900)}
MOST_SKILL = 3
WINGS = (*battle.WINGS, "behind")
NONE = ("", "", "", "", "close")                         # a kind for each wing, "" for the plain order, and the order
PLAIN = "kept to the plain plan"
WHERE = {"left": "on the left", "centre": "in the centre", "right": "on the right", "behind": "behind the line"}


def real(draw: int) -> int:
    """The seed of a battle that is truly fought: always even."""
    return 2 * draw


def trials(seed: int, *keys, count: int) -> list[int]:
    """The seeds of a commander's trial battles: always odd, so never a real one."""
    return [2 * chance.draws(seed, "commander", *keys, t)[0] + 1 for t in range(count)]


def scout(army: dict, blur: int, seed: int, *keys, r: dict) -> dict:
    """The enemy as he is thought to be: each kind's bands wrong by up to `blur` thousandths either way, in the plain
    order; his skill, his casters and how he will stand are not seen. Of a rare kind only that there are some."""
    bands = []
    for i, (kind, n) in enumerate(army["bands"]):
        wrong = chance.pick(seed, "scout", *keys, i, of=2 * blur + 1) - blur
        seen = (n * (1000 + wrong) + 500) // 1000 if "rare" not in r["kinds"][kind] else min(n, 1)
        bands.append([kind, seen])
    if not sum(n for _, n in bands):
        bands[0][1] = 1
    return {"name": army["name"], "bands": bands, **({"defends": True} if army.get("defends") else {})}


def front_of(mine: int, foe: int, land: str, r: dict) -> int:
    """How many bands wide the battle will be: the battle's own rule, for a commander who thinks he knows both sides."""
    less = min(mine, foe)
    return max(1, min(max(r["battle"]["front"], less // 2), less) * r["lands"][land]["front"] // 1000)


def arrange(bands: list, plan: tuple, side: int, front: int) -> list:
    """The same bands in the order that puts the kinds a plan names in the wings it names, while they last; every
    other place is filled in the plain order. Nobody is added or lost."""
    if not any(plan[:4]):
        return bands
    left = [[kind, n] for kind, n in bands]
    total = sum(n for _, n in bands)
    wing = [WINGS.index(battle.wing_of(side, i, front)) if i < front else 3 for i in range(total)]
    set_out = [""] * total
    for named in (True, False):                          # the wings that were promised a kind choose first
        for i in range(total):
            if set_out[i]:
                continue
            want = plan[wing[i]]
            row = next((x for x in left if x[1] and (x[0] == want or not named)), None)
            if row is not None:
                row[1] -= 1
                set_out[i] = row[0]
    out = []
    for kind in set_out:
        if out and out[-1][0] == kind:
            out[-1][1] += 1
        else:
            out.append([kind, 1])
    return out


def worth(got: dict, side: int) -> int:
    """How well a trial went for a side: the field held or lost, and the dead of each side in thousandths."""
    held = 0 if got["winner"] is None else 1000 if got["winner"] == side else -1000
    lost = [got["dead"][s] * 1000 // max(1, got["start"][s]) for s in (0, 1)]
    return held + lost[1 - side] - lost[side]


def plan(one: dict, foe: dict, skill: int, seed: int, *keys, r: dict, system: dict, n: dict, side: int = 0,
         land: str = "open", sky=(), year: int = 1) -> tuple:
    """(the army as its commander sets it out, his reason in words). `side` 0 comes on and 1 waits; `keys` name the
    battle. With skill 0 the army comes back as it was given."""
    if isinstance(skill, bool) or not isinstance(skill, int) or not 0 <= skill <= MOST_SKILL:
        raise ValueError(f"a commander's skill is a whole number from 0 to {MOST_SKILL}")
    if not skill:
        return one, PLAIN
    seen = scout(foe, n["commander_blur"], seed, *keys, side, r=r)
    days = trials(seed, *keys, side, count=n["commander_trials"])
    front = front_of(sum(c for _, c in one["bands"]), sum(c for _, c in seen["bands"]), land, r)
    kinds, known = [], {}
    for kind, c in one["bands"]:
        if c and kind not in kinds:
            kinds.append(kind)

    def lay(p: tuple) -> dict:
        return {**one, "bands": arrange(one["bands"], p, side, front), "order": p[4]}

    def score(p: tuple) -> int:
        if p not in known:
            ours = lay(p)
            pair = (ours, seen) if side == 0 else (seen, ours)
            known[p] = sum(worth(battle.fight(*pair, r, system, day, year=year, land=land, sky=sky), side)
                           for day in days)
        return known[p]
    now = (*NONE[:4], one.get("order", "close"))
    first = now
    for _ in range(skill):
        before = now
        for slot in range(5):
            for way in (("", *kinds) if slot < 4 else ("close", "loose")):
                other = (*now[:slot], way, *now[slot + 1:])
                if score(other) > score(now):
                    now = other
        if now == before:
            break
    if now == first:
        return one, PLAIN
    said = [f"set the {r['kinds'][k]['name']} {WHERE[WINGS[i]]}" for i, k in enumerate(now[:4]) if k]
    if now[4] != first[4]:
        said.append(f"had the men stand {now[4]}")
    return lay(now), ", ".join(said[:-1]) + (" and " if said[1:] else "") + said[-1]


def measure(battles: int, skill: int = MOST_SKILL, land: str = "open", n: dict | None = None, bands=None,
            since: int = 0) -> tuple:
    """(won, lost, undecided) for a commander of `skill` against the plain plan, on even armies of one mix, from battle
    `since` on. Each day is fought from both sides of the field, so that neither side's place tells."""
    from . import magic
    r, system, n = battle.rules(), magic.load(), n or COMMANDER_DEFAULTS
    bands, count = bands or [["heavy_foot", 5], ["pikes", 2], ["light_riders", 2], ["archers", 3]], [0, 0, 0]
    for i in range(since, since + battles):
        side, day = i % 2, i // 2
        ours, plain = battle.army("the first army", bands), battle.army("the second army", bands)
        ours, _why = plan(ours, plain, skill, 41, "measure", day, r=r, system=system, n=n, side=side, land=land)
        pair = (ours, plain) if side == 0 else (plain, ours)
        won = battle.fight(*pair, r, system, real(chance.draws(41, "measured", day)[0]), year=1, land=land)["winner"]
        count[2 if won is None else 0 if won == side else 1] += 1
    return tuple(count)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m worldengine.commander", description="What a commander's skill is worth.")
    ap.add_argument("--battles", type=int, default=100, help="how many battles for each skill (100)")
    ap.add_argument("--ground", default="open", help="the battle's kind of ground (open)")
    a = ap.parse_args(argv)
    if a.battles < 2 or a.ground not in battle.rules()["lands"]:
        print("--battles must be 2 or more, and --ground a kind of ground the battle has", file=sys.stderr)
        return 2
    print("Even made-up armies, one with a commander and one with the plain plan. Free: no model is called and nothing "
          "is saved.")
    for skill in range(MOST_SKILL + 1):
        won, lost, none = measure(a.battles, skill, a.ground)
        print(f"  skill {skill}: won {won}, lost {lost}, undecided {none}: {won * 100 // max(1, won + lost)} in 100 of "
              "the decided")
    return 0


if __name__ == "__main__":
    sys.exit(main())
