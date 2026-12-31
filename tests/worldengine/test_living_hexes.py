"""The living map, step L1: the hex toolkit hexes.py. Its
neighbours are the real sheet's, hex for hex and in the same order; its share-out adds up to the last unit; its
fingerprint is the bytes the spec writes down; and the file holds no decimal, no clock and no chance. Every sheet here
is made up in the test: no map file is read and no model is asked."""
import ast
import hashlib
import itertools
import struct
import types
import unittest

from .helpers import ROOT

from worldengine import hexes

BARRED_NAMES = {"float", "random", "hash", "round", "pow", "id", "complex", "__import__"}
BARRED_IMPORTS = {"random", "time", "datetime", "math", "secrets", "os", "locale", "statistics", "fractions",
                  "decimal", "operator", "uuid", "threading", "platform", "importlib"}
BARRED_PARTS = {"__truediv__", "__rtruediv__", "environ", "float_info", "urandom", "getrandom"}
IN_ORDER = {"LIMITS"}                                    # dictionaries written out in the source, walked as written


def unordered(walked):
    """Is this, the thing a loop walks, a set, or a dictionary's keys, values or items not put in order first?"""
    if isinstance(walked, (ast.Set, ast.SetComp)):
        return True
    if not isinstance(walked, ast.Call):
        return False
    if isinstance(walked.func, ast.Name):
        return walked.func.id in ("set", "frozenset")
    return (isinstance(walked.func, ast.Attribute) and walked.func.attr in ("keys", "values", "items")
            and not (isinstance(walked.func.value, ast.Name) and walked.func.value.id in IN_ORDER))


def clean(path):
    """What in a source file would let a decimal, a clock or chance in: a list of plain lines, empty when it is clean.
    The later living-map tests hold living.py to the same. It is a list of what is barred, so it cannot see
    everything: each test that uses it also holds the file to a short list of imports."""
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow) and not (
                isinstance(node.right, ast.Constant) and type(node.right.value) is int and node.right.value >= 0):
            found.append(f"line {line}: a power that may not be a whole number")
        elif isinstance(node, ast.Attribute) and node.attr in BARRED_PARTS:
            found.append(f"line {line}: the name .{node.attr}")
        elif isinstance(node, ast.For) and unordered(node.iter):
            found.append(f"line {line}: walks a set, or a dictionary not put in order")
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            found += [f"line {line}: walks a set, or a dictionary not put in order"
                      for part in node.generators if unordered(part.iter)]
        if isinstance(node, (ast.BinOp, ast.AugAssign)) and isinstance(node.op, ast.Div):   # the only homes of ast.Div
            found.append(f"line {line}: divides with /")
        elif isinstance(node, ast.Constant) and isinstance(node.value, (float, complex)):
            found.append(f"line {line}: the decimal {node.value!r}")
        elif isinstance(node, ast.Name) and node.id in BARRED_NAMES:
            found.append(f"line {line}: the name {node.id}")
        elif isinstance(node, ast.Import):
            found += [f"line {line}: imports {a.name}" for a in node.names if a.name.split(".")[0] in BARRED_IMPORTS]
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in BARRED_IMPORTS:
            found.append(f"line {line}: imports from {node.module}")
    return found


class LivingHexes(unittest.TestCase):
    def test_the_order_by_hand(self):
        near = hexes.near(4, 3)
        self.assertEqual(near[5], (6, 10, 9, 4, 1, 2))               # east, SE, SW, west, NW, NE, from an odd row
        self.assertEqual(near[0], (1, 4))
        self.assertEqual(near[4], (5, 9, 8, 0, 1))
        self.assertEqual(near[11], (10, 6, 7))
        self.assertEqual(hexes.near(3, 1), [(1,), (2, 0), (1,)])

    def test_beside_is_mutual_and_an_inland_hex_has_six(self):
        near = hexes.near(6, 5)
        for i, beside in enumerate(near):
            self.assertEqual(len(set(beside)), len(beside), i)
            self.assertNotIn(i, beside)
            for j in range(30):
                self.assertEqual(j in beside, i in near[j], (i, j))
        self.assertEqual(len(near[7]), 6)
        self.assertEqual(len(near[0]), 2)

    def test_the_share_out_by_hand(self):
        for amount, weights, shares in (
                (100, [3, 3, 3], [34, 33, 33]),
                (7, [1] * 6, [2, 1, 1, 1, 1, 1]),
                (10, [5, 3, 2], [5, 3, 2]),
                (10, [1, 0, 2], [3, 0, 7]),                          # 3 and 6 by division; the unit left goes to the third
                (375, [250000, 1000000], [75, 300]),
                (12, [250000, 1000000], [2, 10]),
                (5, [0, 0], [0, 0])):
            self.assertEqual(hexes.share(amount, weights), shares, (amount, weights))

    def test_the_shares_always_add_up(self):
        cases = [list(t) for t in itertools.product((0, 1, 2, 7), repeat=3)] + [[10 ** 6, 1, 999999]]
        for weights in cases:
            total = sum(weights)
            for amount in range(200):
                shares = hexes.share(amount, weights)
                self.assertEqual(len(shares), 3)
                if total == 0:
                    self.assertEqual(shares, [0, 0, 0])
                    continue
                self.assertEqual(sum(shares), amount, (amount, weights))
                for got, w in zip(shares, weights):
                    self.assertGreaterEqual(got, 0)
                    self.assertIn(got - amount * w // total, (0, 1), (amount, weights))
                    self.assertIs(type(got), int)

    def test_a_tie_goes_to_the_earlier_place(self):
        self.assertEqual(hexes.share(1, [1, 1, 1]), [1, 0, 0])
        self.assertEqual(hexes.share(2, [1, 1, 1]), [1, 1, 0])

    def test_a_number_under_nought_is_refused(self):
        with self.assertRaises(ValueError):
            hexes.share(-1, [1])
        with self.assertRaises(ValueError):
            hexes.share(1, [1, -1])

    def test_the_fingerprint_by_hand(self):
        def q(n):
            return struct.pack("<q", n)
        by_hand = hashlib.sha256(b"s" + q(1) + b"a" + b"i" + q(1) + b"l" + q(2) + q(1) + q(-2)).hexdigest()
        self.assertEqual(by_hand, "7de0c5555a8a6daabfb223897428ed80780c2c71e98819a532272bf641076d25")
        self.assertEqual(hexes.mark("a", 1, [1, -2]), by_hand)
        self.assertEqual(hexes.mark("a", 1, (1, -2)), by_hand)       # a tuple is written as a list is
        self.assertNotEqual(hexes.mark("ab"), hexes.mark("a", "b"))  # the length is what keeps two names apart
        self.assertNotEqual(hexes.mark([1], [2]), hexes.mark([1, 2]))
        self.assertNotEqual(hexes.mark(1), hexes.mark([1]))
        for bad in (1.0, True, None, [1, 2.0], [True], ["a"]):
            with self.assertRaises(TypeError, msg=repr(bad)):
                hexes.mark(bad)
        for wide in (2 ** 63, -2 ** 63 - 1, [0, 2 ** 63]):           # past eight bytes: refused in plain words too
            with self.assertRaisesRegex(ValueError, "whole numbers that fit in eight bytes", msg=repr(wide)):
                hexes.mark(wide)
        self.assertNotEqual(hexes.mark(2 ** 63 - 1), hexes.mark(-2 ** 63))    # and both ends do fit

    def test_the_picture_sets_odd_rows_half_a_hex_right(self):
        self.assertEqual(hexes.picture(3, 2, list("abcdef")), "a b c\n d e f")
        self.assertEqual(hexes.picture(2, 3, "abcdef"), "a b\n c d\ne f")
        self.assertEqual(hexes.picture(1, 1, ["~"]), "~")

    def test_no_float_no_clock_no_dice(self):
        self.assertEqual(clean(ROOT / "hexes.py"), [])
        self.assertEqual(sorted(n.names[0].name for n in ast.walk(ast.parse(
            (ROOT / "hexes.py").read_text(encoding="utf-8"))) if isinstance(n, ast.Import)),
            ["hashlib", "struct"])

    def test_the_cleaner_does_catch_what_it_is_for(self):
        import tempfile
        from pathlib import Path
        for bad in ("x = 1 / 2\n", "x = 0.5\n", "x = float(1)\n", "x = hash('a')\n", "import random\n",
                    "from time import time\n", "import math\n", "import datetime as d\n", "from secrets import choice\n",
                    "x = 4\nx /= 2\n",
                    # The ways round that four reviewers found (2026-12-22), each on a line of its own.
                    "a = 10 ** -3\n", "n = -1\nb = 2 ** n\n", "b = pow(2, -1)\n", "c = round(5)\n",
                    "import operator\nd = operator.truediv(1, 3)\n", "e = (7).__truediv__(2)\n",
                    "import statistics\n", "import os\n", "from os import urandom\n",
                    "import sys\ng = sys.float_info\n",
                    "h = id(object())\n", "import locale\n", "import uuid\n", "from fractions import Fraction\n",
                    "from decimal import Decimal\n", "import threading\n", "import platform\n", "x = complex(1)\n",
                    "x = __import__('random')\n", "import importlib\n", "g = d.environ\n",
                    "for k in {'x', 'y'}:\n    pass\n", "x = [n for n in {'a', 'b'}]\n", "for k in set(q):\n    pass\n",
                    "x = {k: 1 for k in frozenset(q)}\n", "for k, v in d.items():\n    pass\n",
                    "x = [k for k in d.keys()]\n", "x = sum(v for v in d.values())\n"):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "bad.py"
                path.write_text(bad, encoding="utf-8")
                self.assertEqual(len(clean(path)), 1, bad)           # named, and named once
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "good.py"
            path.write_text("import hashlib\nx = 7 // 2\ny = 10 ** 9\nfor k, v in sorted(d.items()):\n    pass\n"
                            "for k in LIMITS.items():\n    pass\nround_here = [n for n in sorted(set(q))]\n",
                            encoding="utf-8")
            self.assertEqual(clean(path), [])


if __name__ == "__main__":
    unittest.main()
