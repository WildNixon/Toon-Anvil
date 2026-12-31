"""The living map, step 6: the text picture, the small made-up land and
the free command python -m worldengine.living. The command calls no model, saves nothing and runs whatever the switch says.
No map file is read."""
import contextlib
import io
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

from .helpers import ROOT, TmpCase, captured, REPO
from .test_living_board import SIX, spec_mark

from worldengine import living

# A scratch copy gave the first two before this was built, on the spec's first layout (spec_mark). The
# review then added `offered` to what is stored and marked: the second two are the same runs as the command prints.
NO_FLAGS = "82a4b93825460e0187b21d8c1b565897db9206f56e7bfac7dd260fa944daa5c1"
SHORT = "1ec5411b4d78cb2b55faeb6e14f16bcde82d0cdc1930a2e6d012b99382867e73"
NO_FLAGS_NOW = "99a3bf0438a602974a17eea2e0616698448cb4d9f2972e3cdb5ca9b76b1a32ae"
SHORT_NOW = "d43eadf8f1537b040b0d711d983333b67cf9b05a95c8be6b34b1db70268b821c"
# The six numbers as shipped, given as flags: flags are laid over config/world_living.json, so a pinned run does not
# turn red when the DM changes that file (LivingSwitch.test_the_numbers_as_shipped holds the file itself).
SHIPPED = [part for key, value in SIX.items() for part in ("--" + key, str(value))]


def said(*flags):
    """The command run in this process: (what it returned, what it printed, what it said went wrong)."""
    return captured(living.main, list(flags))


def child(flags, seed, cwd):
    """The command as a fresh Python of its own, with the hash seed given: its output as bytes."""
    env = dict(os.environ, PYTHONHASHSEED=str(seed), PYTHONPATH=str(REPO), PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run([sys.executable, "-m", "worldengine.living", *flags], cwd=str(cwd), env=env, capture_output=True,
                          timeout=120)
    assert done.returncode == 0, done.stderr
    return done.stdout


class LivingCommand(TmpCase):
    def test_the_picture_by_hand(self):
        """One of each sign. The spec asks for a sheet 3 by 2, which has six hexes for seven signs; this one is 4 by 2
        and shows a capital B as well."""
        ground = living.ground(4, 2, [0] + [4000] * 7)
        state = living.new(ground, ["Amber", "Birch"], [[0, 0, 5, 1000, 3999, 4000, 0, 1000],
                                                        [0, 0, 5, 1300, 0, 0, 10, 3000]])
        self.assertEqual(state["holder"], [-1, -1, -1, 1, 0, 0, 1, 1])
        state["holder"][3], state["rival"][3], state["lead"][3] = 0, 1, 1        # Amber holds it; Birch leads there
        self.assertEqual(living.show(state, ground), "~ . + *\n a A b B")
        # The first sign that fits: water stays water whatever is written on it, and land nobody holds shows no lead.
        state["holder"][0], state["lead"][0], state["lead"][2] = 0, 2, 2
        self.assertEqual(living.show(state, ground), "~ . + *\n a A b B")
        # Everyone on the hex is counted against what it feeds, not the holder's people alone (hex 7: 1000 and 3000).
        state["people"][0][7] = 999
        self.assertEqual(living.show(state, ground)[-1], "b")
        state["holder"][4], state["holder"][5], state["holder"][7] = 25, 26, 27  # past z there is no letter: ?
        self.assertEqual(living.show(state, ground), "~ . + *\n z ? b ?")
        ground = living.ground(27, 1, [10] * 27)                                 # so two states never draw alike
        names = ["Realm " + a + b for a in "ab" for b in "abcdefghijklmnopqrstuvwxyz"][:27]
        state = living.new(ground, names, [[5 * (h == r) for h in range(27)] for r in range(27)])
        self.assertEqual(living.show(state, ground), " ".join("abcdefghijklmnopqrstuvwxyz?"))

    def test_the_made_up_land(self):
        ground, state = living.made_up()
        wide, tall, room, ease = ground["wide"], ground["tall"], ground["room"], ground["ease"]
        self.assertEqual((wide, tall, len(room), len(ease)), (24, 12, 288, 288))
        at = lambda r, c: r * 24 + c
        none = [h for h in range(288) if not room[h]]
        self.assertEqual([h for h in none if h % 24 >= 22], [at(r, c) for r in range(12) for c in (22, 23)])
        self.assertEqual([h for h in none if h % 24 < 22], [at(r, 12) for r in range(12) if r != 6])
        self.assertEqual((len(none), room[at(6, 12)], ease[at(6, 12)]), (35, 2000, 300))
        self.assertEqual((room[at(6, 3)], ease[at(6, 3)]), (9000, 1000))
        self.assertEqual([room[at(6, c)] for c in range(22)], [9000] * 12 + [2000] + [9000] * 9)
        # Elsewhere 3000 + 500 * ((2c + 3r) % 5): (0, 0) 0; (1, 1) 5 % 5 = 0; (2, 3) 12 % 5 = 2; (5, 4) 23 % 5 = 3.
        self.assertEqual([room[at(r, c)] for r, c in ((0, 0), (1, 1), (2, 3), (5, 4), (0, 2))],
                         [3000, 3000, 4000, 4500, 5000])
        self.assertEqual((ease[at(0, 0)], ease[at(5, 12)], ease[at(11, 23)]), (600, 300, 600))
        self.assertEqual(state["realms"], ["Amber", "Birch", "Cedar"])
        # Each seat and the six hexes beside it, worked by hand from the neighbour rule (row 2 and row 6 are even rows,
        # row 9 is odd and sits half a hex right).
        homes = [[at(1, 2), at(1, 3), at(2, 2), at(2, 3), at(2, 4), at(3, 2), at(3, 3)],
                 [at(5, 17), at(5, 18), at(6, 17), at(6, 18), at(6, 19), at(7, 17), at(7, 18)],
                 [at(8, 3), at(8, 4), at(9, 2), at(9, 3), at(9, 4), at(10, 3), at(10, 4)]]
        for row, home in zip(state["people"], homes):
            self.assertEqual([h for h in range(288) if row[h]], home)
            self.assertEqual((sum(row), {row[h] for h in home}), (140000, {20000}))
            self.assertTrue(all(room[h] for h in home))
        self.assertEqual((state["step"], [state["holder"].count(r) for r in range(3)]), (0, [7, 7, 7]))
        self.assertEqual(living.made_up(), (ground, state))                      # no chance in it
        for wide, tall in ((13, 12), (24, 7), (24.0, 12), (True, 12)):
            with self.assertRaisesRegex(ValueError, "at least 14 hexes wide and 8 tall"):
                living.made_up(wide, tall)
        # The smallest sheet: Birch's seat touches the wall, where nobody can stand, so two of its seven hexes are
        # left empty and the state is still one that living.new allows.
        ground, state = living.made_up(14, 8)
        self.assertEqual([sum(row) for row in state["people"]], [140000, 100000, 140000])
        self.assertFalse([h for row in state["people"] for h, n in enumerate(row) if n and not ground["room"][h]])

    def test_the_command_says_what_it_is_and_that_nobody_was_lost(self):
        code, out, err = said("--steps", "40", "--every", "20", *SHIPPED)
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertSays(lines[0], "Free: no model is called and nothing is saved", "world_living is on")
        self.assertEqual([line for line in lines if line.startswith("Step ")], ["Step 0", "Step 20", "Step 40"])
        self.assertEqual(lines[1:3], ["", "Step 0"])
        self.assertEqual("\n".join(lines[3:15]), living.show(living.made_up()[1], living.made_up()[0]))
        self.assertEqual(lines[15:18],
                         [f"  {name}: 140,000 people; holds 7 hexes" for name in ("Amber", "Birch", "Cedar")])
        self.assertEqual(lines[-3], "People at the start 420,000, at the end 420,000: nobody was made or lost.")
        self.assertRegex(lines[-1], r"^Fingerprint [0-9a-f]{64}$")
        self.assertTrue(out.isascii())
        # What it prints is what the step gives: the same 40 steps taken here end on the same fingerprint and counts.
        ground, state = living.made_up()
        for _ in range(40):
            state, report = living.step(state, ground, SIX)
            self.assertEqual([sum(row) for row in state["people"]], [140000] * 3)
        self.assertEqual(lines[-1], "Fingerprint " + living.mark(state, SIX))
        self.assertEqual(lines[-2], f"Not settled: {report['moving']:,} in a million moved in the last step.")
        self.assertEqual(lines[-7:-4], [f"  {name}: 140,000 people; holds {state['holder'].count(r)} hexes"
                                        for r, name in enumerate(state["realms"])])

    def test_the_command_gives_the_same_bytes_in_two_processes(self):
        one, two = (child(["--steps", "120", "--every", "60", *SHIPPED], seed, ROOT) for seed in (1, 4242))
        self.assertEqual(one, two)
        self.assertTrue(one.rstrip().endswith(b"Fingerprint " + SHORT_NOW.encode()))
        self.assertNotIn(b"\r\r", one)
        ground, state = living.made_up()
        for _ in range(120):
            state, _ = living.step(state, ground, SIX)
        self.assertEqual((spec_mark(state, SIX), living.mark(state, SIX)), (SHORT, SHORT_NOW))

    def test_the_whole_run_is_the_one_the_plan_foresaw(self):
        """The numbers as shipped: one front in 300 steps, Cedar on a hex of Amber's at step 190, and the fingerprint
        worked from the plan's own scratch copy before this was built. A flag is laid over the numbers and changes
        the run."""
        code, out, _ = said(*SHIPPED)
        lines = out.splitlines()
        self.assertEqual(code, 0)
        offer = ("  step 190: People of Cedar now outnumber those of Amber on land that Amber holds, and have for "
                 "some time. Cedar could claim it; nothing changes hands unless the DM rules so.")
        self.assertEqual([line for line in lines if line.startswith("  step ")], [offer])
        self.assertLess(lines.index("Step 100"), lines.index(offer))             # printed as it is offered
        self.assertLess(lines.index(offer), lines.index("Step 200"))
        self.assertEqual(lines[-2:],
                         ["Not settled: 2,750 in a million moved in the last step.", "Fingerprint " + NO_FLAGS_NOW])
        ground, state = living.made_up()
        for n in range(1, 191):
            state, report = living.step(state, ground, SIX)
        self.assertEqual([(e["kind"], e["subject"], e["other"], e["place"]) for e in report["events"]
                          if e["kind"] == "front"], [("front", "Cedar", "Amber", [129])])
        self.assertEqual((state["holder"][129], state["offered"][129]), (0, 1))  # offered, and still Amber's
        for n in range(191, 301):
            state, report = living.step(state, ground, SIX)
        self.assertEqual((spec_mark(state, SIX), living.mark(state, SIX)), (NO_FLAGS, NO_FLAGS_NOW))
        pressed = said(*SHIPPED, "--press", "1000")[1].splitlines()
        self.assertNotEqual(pressed[-1], lines[-1])
        self.assertEqual(pressed[-3], lines[-3])
        self.assertEqual(said(*SHIPPED, "--calm", "2750")[1].splitlines()[-2],
                         "Settled: 2,750 in a million moved in the last step.")
        self.assertEqual(said(*SHIPPED, "--calm", "2749")[1].splitlines()[-2],
                         "Not settled: 2,750 in a million moved in the last step.")
        if living.numbers() == SIX:                                              # and with no flag at all, the file's
            self.assertEqual(said()[1], out)

    def test_numbers_that_would_slosh_are_refused_in_one_sentence(self):
        code, out, err = said("--rate", "900")
        self.assertEqual((code, out), (1, ""))
        # A number refused as a flag is said to be one that was asked for, not blamed on a file nobody touched.
        self.assertSays(err, "never settle", "the numbers asked for (the flags laid over config/world_living.json): "
                        "rate, top and press", never=("Traceback",))
        self.assertFalse(err.startswith("world_living.json"))
        self.assertEqual(len(err.strip().splitlines()), 1)
        for flags, words in ((("--stand", "0"), "the numbers asked for (the flags laid over config/world_living.json): "
                                                "stand must be a whole number from 1 to 1000"),
                             (("--wide", "13"), "at least 14 hexes wide"), (("--every", "0"), "--every 1 or more"),
                             (("--steps", "-1"), "--steps must be 0 or more"),
                             # A flag given a decimal, a word or nothing, and a flag there is not: one sentence and
                             # exit code 1 as well, where the flag reader's own usage block and code 2 used to come.
                             (("--wide", "2.5"), "--wide must be given one whole number"),
                             (("--rate", "fast"), "--rate must be given one whole number"),
                             (("--steps",), "--steps must be given one whole number"),
                             (("--speed", "3"), "the command has no such flag: --speed 3")):
            code, out, err = said(*flags)
            self.assertEqual((code, out, len(err.strip().splitlines())), (1, "", 1), flags)
            self.assertSays(err, words, never=("Traceback", "usage"))

    def test_it_says_when_it_has_not_settled(self):
        code, out, _ = said("--steps", "5", "--every", "5", *SHIPPED)
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[-2], "Not settled: 65,480 in a million moved in the last step.")
        self.assertFalse([line for line in out.splitlines() if line.startswith("Settled")])
        # With no step taken the first picture is also the last, drawn once, and the command does not call a land
        # settled that has not moved yet.
        code, out, _ = said("--steps", "0")
        self.assertEqual((code, out.count("Step 0")), (0, 1))
        self.assertEqual(out.splitlines()[-2], "No step was run.")
        self.assertNotIn("ettled", out)

    def test_the_last_step_is_always_drawn(self):
        code, out, _ = said("--steps", "7", "--every", "5")
        self.assertEqual(code, 0)
        self.assertEqual([line for line in out.splitlines() if line.startswith("Step ")],
                         ["Step 0", "Step 5", "Step 7"])
        self.assertSays(out, "\nStep 7\n")

    def test_one_hex_and_no_hexes(self):
        ground = living.ground(4, 1, [100] * 4)
        state = living.new(ground, ["Amber", "Birch", "Cedar"], [[5, 0, 0, 0], [0, 0, 0, 0], [0, 0, 7, 7]])
        with mock.patch.object(living, "made_up", lambda wide, tall: (ground, state)):
            code, out, _ = said("--steps", "0")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[4:7], ["  Amber: 5 people; holds 1 hex", "  Birch: 0 people; holds 0 hexes",
                                                 "  Cedar: 14 people; holds 2 hexes"])

    def test_the_command_says_so_when_the_count_changes(self):
        """The command's own check of the law, shown to bite: a step that loses one person a time is named."""
        real = living.step

        def leaky(state, land, rules, pins=()):
            after, report = real(state, land, rules, pins)
            row = after["people"][0]
            row[row.index(max(row))] -= 1
            return after, report

        with mock.patch.object(living, "step", leaky):
            code, out, _ = said("--steps", "3", "--every", "3")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[-3], "People at the start 420,000, at the end 419,997: THE COUNT CHANGED.")
        self.assertNotIn("nobody was made or lost", out)

    def test_the_command_writes_no_file(self):
        out = child(["--steps", "30", "--every", "10"], 7, self.tmp)
        self.assertIn(b"nobody was made or lost.", out)
        self.assertEqual(list(self.tmp.iterdir()), [])
        source = (ROOT / "living.py").read_text(encoding="utf-8")
        self.assertFalse(re.search(r"write_text|write_bytes|\.write\(|open\(|mkdir", source))

    def test_the_help_is_the_module_s_own_words(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            living.main(["--help"])
        self.assertEqual(stop.exception.code, 0)
        self.assertSays(out.getvalue(), "python -m worldengine.living --press 1000", "no births, no deaths and no war",
                        "no model is called and nothing is saved", *("--" + key for key in living.DEFAULTS))
        self.assertTrue(out.getvalue().isascii())

    def test_the_two_new_files_are_inside_their_sizes(self):
        for name, most in (("hexes.py", 80), ("living.py", 480)):
            self.assertLessEqual(len((ROOT / name).read_text(encoding="utf-8").splitlines()), most, name)


if __name__ == "__main__":
    unittest.main()
