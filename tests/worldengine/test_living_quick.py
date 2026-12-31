"""The living map's quicker step (speed note S1a, docs/research/2026-12-23-world-behind/speed.md): with `press` at 0
every realm scores a hex alike, so the step works each hex's pulls once and not once a realm. The rule as first built
is kept here, and the step must give its fingerprint year by year."""
import unittest
from unittest import mock

from . import helpers  # noqa: F401
from worldengine import hexes, living


def first_move(r, own, carry, everyone, ground, numbers, keep, shut, *more):
    """ living.py's _move as it stood before the quicker form, kept as the reference."""
    near, room, ease = ground["near"], ground["room"], ground["ease"]
    top, press, rate = numbers["top"], numbers["press"], numbers["rate"]
    score = [0] * len(room)
    for h, feeds in enumerate(room):
        if not feeds:
            continue
        score[h] = top - min(top, everyone[h] * 1000 // feeds)
        if press:
            round_here = [j for j in (h, *near[h]) if room[j]]
            foes = sum(everyone[j] - own[j] for j in round_here) * 1000 // sum(room[j] for j in round_here)
            score[h] -= press * foes // 1000
    after, left, moved, pressed = list(own), list(carry), 0, 0
    for i, lives in enumerate(own):
        free = lives - keep.get((r, i), 0)
        if free <= 0 or not room[i]:
            continue
        pulls = [min(score[j] - score[i], 1000) * ease[j] * min(room[j], room[i]) // room[i]
                 if room[j] and score[j] > score[i] else 0 for j in near[i]]
        whole = sum(pulls)
        if not whole:
            left[i] = 0
            continue
        leave, left[i] = divmod(free * rate * whole + carry[i], living.FULL)
        for j, n in zip(near[i], hexes.share(min(leave, free), pulls)):
            if (r, j) in shut:
                pressed += n
                continue
            after[i] -= n
            after[j] += n
            moved += n
    return after, left, moved, pressed


def chain(press: int, pins, years: int = 300) -> list:
    ground, state = living.made_up()
    numbers = living.numbers(over={"press": press})
    out = []
    for _ in range(years):
        state, _report = living.step(state, ground, numbers, pins)
        out.append(living.mark(state, numbers))
    return out


class LivingQuick(unittest.TestCase):
    def pins(self):
        ground, state = living.made_up()
        land = [h for h, feeds in enumerate(ground["room"]) if feeds]
        a, b = state["realms"][0], state["realms"][1]
        lives = next(h for h in land if state["people"][0][h])
        return [{"kind": "keep", "realm": a, "hexes": [lives], "count": 5},
                {"kind": "shut", "realm": b, "hexes": land[:6]},
                {"kind": "set", "realm": b, "hexes": [land[-1]], "count": 40},
                {"kind": "holder", "realm": a, "hexes": [land[7]]},
                {"kind": "never", "realm": b, "hexes": [land[8]]}]

    def test_the_same_fingerprint_as_the_rule_first_built_year_by_year(self):
        for press in (0, 1000):
            for pins in ((), self.pins()):
                got = chain(press, pins)
                with mock.patch.object(living, "_move", first_move):
                    want = chain(press, pins)
                self.assertEqual(got, want, (press, len(pins)))
                self.assertEqual(len(set(got[:50])), 50)                  # and the map did move

    def test_with_no_press_the_scores_are_worked_once_a_step_and_with_press_once_a_realm(self):
        ground, state = living.made_up()
        for press, want in ((0, 1), (1000, len(state["realms"]))):
            with mock.patch.object(living, "_score", wraps=living._score) as score:
                living.step(state, ground, living.numbers(over={"press": press}))
            self.assertEqual(score.call_count, want, press)


if __name__ == "__main__":
    unittest.main()
