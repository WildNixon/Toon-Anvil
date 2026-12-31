"""A file of the app that comes with its end missing is asked for again, past the browser's copy."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEAD = """
  const store = { getItem: () => null, setItem() {}, removeItem() {} };
  Object.assign(globalThis, { localStorage: store, sessionStorage: store, location: { hostname: 'localhost', origin: 'http://localhost' } });
  globalThis.window ??= globalThis; globalThis.addEventListener ??= () => {}; globalThis.document ??= { addEventListener() {} };
  const asked = []; let answers = [];
  globalThis.fetch = async (url, how) => { asked.push(how.cache || 'plain'); return new Response(answers.shift(), { status: 200 }); };
  const { compendium } = await import('./app/core/db.js');
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class CutOff(unittest.TestCase):
    def ask(self, code):
        done = subprocess.run(["node", "--input-type=module", "-e", HEAD + code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_it_is_asked_for_again(self):
        got = self.ask("""answers = ['', '[{"id":', '[{"id":"rat"}]'];
          const read = await compendium('monsters'); console.log(JSON.stringify({ read, asked })); process.exit(0);""")
        self.assertEqual(got, {"read": [{"id": "rat"}], "asked": ["plain", "reload", "reload"]})

    def test_one_that_never_comes_whole_says_so(self):
        got = self.ask("""answers = ['', '', '', ''];
          const said = await compendium('monsters').catch((err) => err.message); console.log(JSON.stringify([said, asked.length])); process.exit(0);""")
        self.assertEqual(got, ["compendium monsters came incomplete", 4])


if __name__ == "__main__":
    unittest.main()
