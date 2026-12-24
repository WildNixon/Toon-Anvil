"""Two promises of the README about what is yours: your data and your money."""

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import spend

ROOT = Path(__file__).resolve().parent.parent


class Promises(unittest.TestCase):
    def test_nothing_the_app_saves_can_be_committed(self):
        paths = [f"data/{p}" for p in ("characters/a.json", "pages/a.json", "preps/a.json", "custom-monsters/a.json",
                                       "table.json", "table.json.bak", "events.jsonl", "a-kind-of-next-year/a.json")] \
            + ["secrets.json", "library/shelf/a.pdf", "library/extracted/a.txt", "inbox/a.pdf"]
        try:
            got = subprocess.run(["git", "check-ignore", "--no-index", *paths], cwd=ROOT, capture_output=True, text=True, timeout=30)
        except OSError:
            self.skipTest("no git here")
        if got.returncode == 128:
            self.skipTest("not a git checkout")
        self.assertEqual(got.stdout.split(), paths)

    def test_a_new_file_of_the_rules_is_not_left_out(self):
        try:
            got = subprocess.run(["git", "check-ignore", "--no-index", "app/data/new.json", "app/data/compendium/new.json"],
                                 cwd=ROOT, capture_output=True, text=True, timeout=30)
        except OSError:
            self.skipTest("no git here")
        self.assertEqual(got.stdout, "")

    def test_the_cap_counts_every_call(self):
        with tempfile.TemporaryDirectory() as d:
            ledger = Path(d) / "spend.jsonl"
            ledger.write_text((json.dumps({"capability": "text", "cents": 0.1}) + "\n") * 2600, encoding="utf-8")
            with mock.patch.object(spend, "LEDGER", ledger), mock.patch.dict("os.environ", {spend.BUDGET_ENV: "250"}):
                self.assertEqual(spend.summary()["calls"], 2600)
                self.assertTrue(spend.check_budget()["overBudget"])

    def test_what_a_call_costs(self):
        with contextlib.redirect_stdout(io.StringIO()) as said:
            code = spend.selftest()
        self.assertEqual(code, 0, said.getvalue())
        self.assertGreaterEqual(said.getvalue().count("  ok "), 9)


if __name__ == "__main__":
    unittest.main()
