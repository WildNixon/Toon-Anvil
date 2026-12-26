"""A fixed value in capitals (BOUNCE_MS, COIN_CP) is declared or imported in the file that uses it.

No build step reads the app before a browser does, so a name that is only used
throws when its line is reached: the second quick press of an attack, a button
of the purse. This reads the files as words; it is not a parser, and it only
looks at names of two parts or more in capitals.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+"


def undeclared(text: str) -> list:
    code = re.sub(r"(?m)//.*$", "", re.sub(r"/\*.*?\*/", "", text, flags=re.S))
    code = re.sub(r"'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"", '""', code)
    used = {m.group(1) for m in re.finditer(rf"(?<![.\w$'\"-])({NAME})\b(?!\s*:(?!:))", code)}
    made = set(re.findall(rf"\b(?:const|let|var|function|class)\s+({NAME})", code))
    for m in re.finditer(r"import\s*\{([^}]*)\}", code):
        made |= {x.split(" as ")[-1].strip() for x in m.group(1).split(",")}
    for m in re.finditer(r"\{([^{}]*)\}\s*=|\[([^\[\]]*)\]\s*=", code):
        made |= set(re.findall(NAME, m.group(1) or m.group(2)))
    # The second of "const A = 1, B_C = 2".
    return sorted(n for n in used - made if not re.search(rf"(?:const|let)\b[^;]*\b{n}\s*=", code))


class Names(unittest.TestCase):
    def test_the_reader_finds_one_that_is_missing(self):
        self.assertEqual(undeclared("import { A_B } from './x.js';\nconst C_D = 1;\n// E_F\nf('G_H', A_B, C_D, I_J, x.K_L, { M_N: 1 });"), ["I_J"])

    def test_every_name_in_capitals_is_declared_where_it_is_used(self):
        files = [p for p in sorted((ROOT / "app").rglob("*.js")) if "sim" not in p.parts]
        self.assertGreater(len(files), 150)
        left = [f"{p.relative_to(ROOT).as_posix()}: {n}" for p in files for n in undeclared(p.read_text(encoding="utf-8"))]
        self.assertEqual(left, [])


if __name__ == "__main__":
    unittest.main()
