"""app/data/effects.json against the rules it is taken from: every level,
duration, target, condition and number is looked up in app/data/compendium.

    python3 -m unittest tests.test_v37_list
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIST = json.loads((ROOT / "app/data/effects.json").read_text(encoding="utf-8"))["effects"]
SPELLS = {s["id"]: s for s in json.loads((ROOT / "app/data/compendium/spells.json").read_text(encoding="utf-8"))}
GLOSSARY = {g["id"]: re.sub(r"\s+", " ", g["text"].replace("_", "")) for g in json.loads((ROOT / "app/data/compendium/glossary.json").read_text(encoding="utf-8"))}
MINUTES = {"round": 0.1, "minute": 1, "hour": 60, "day": 1440}
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "eight": 8, "ten": 10, "twelve": 12}
TURNS = {("start", "giver"): r"start of (?:your|the caster's) next turn", ("end", "giver"): r"end of your next turn",
         ("start", "bearer"): r"start of its next turn", ("end", "bearer"): r"(?:end of its|on (?:its|their)) next turn",
         ("end", "this"): r"end of the current turn"}
# On a place, a thing, a summoned creature or the caster's own hands, with
# nothing that stays on a creature: nobody gets these from anybody.
LAYS_NOTHING = set("""alarm animal-messenger animate-dead animate-objects antilife-shell arcane-eye arcane-hand arcane-lock
 arcane-sword arcanist-s-magic-aura astral-projection blade-barrier call-lightning clairvoyance cloudkill cone-of-cold
 conjure-animals conjure-celestial conjure-elemental conjure-minor-elementals conjure-woodland-beings control-water
 control-weather create-undead dancing-lights delayed-blast-fireball demiplane detect-thoughts dream earthquake faithful-hound
 find-familiar find-steed flame-blade flaming-sphere floating-disk fog-cloud forbiddance forcecage freezing-sphere gate
 glyph-of-warding goodberry grease greater-restoration guardian-of-faith guards-and-wards gust-of-wind hallow ice-storm
 illusory-script incendiary-cloud insect-plague lesser-restoration light mage-hand magic-circle magic-jar magic-mouth
 magnificent-mansion major-image minor-illusion moonbeam move-earth passwall phantom-steed power-word-heal prayer-of-healing
 prestidigitation private-sanctum produce-flame programmed-illusion project-image raise-dead resurrection reverse-gravity
 rope-trick scrying silent-image simulacrum sleet-storm speak-with-dead spike-growth spiritual-weapon teleportation-circle
 thaumaturgy tiny-hut tsunami unseen-servant vampiric-touch wall-of-fire wall-of-force wall-of-ice wall-of-stone
 wall-of-thorns wind-wall wish""".split())


def flat(text):
    return re.sub(r"\s+", " ", (text or "").replace("’", "'").replace("_", ""))


def features():
    out = {}
    def walk(o, cls):
        if isinstance(o, dict):
            if o.get("name") and o.get("text"):
                out.setdefault((cls, o["name"]), flat(o["text"]))
            for v in o.values():
                walk(v, cls)
        elif isinstance(o, list):
            for v in o:
                walk(v, cls)
    for c in json.loads((ROOT / "app/data/compendium/classes.json").read_text(encoding="utf-8")):
        walk(c, c["id"])
    return out


FEATURES = features()


def variants(spec):
    """The entry itself and each thing to choose, as (label, time, rules, says)."""
    for c in spec.get("choices") or [{}]:
        yield c.get("label", ""), c.get("time", spec.get("time") or {}), (spec.get("rules") or []) + (c.get("rules") or []), c.get("says") or spec["says"]


class TheList(unittest.TestCase):
    def each(self, look):
        for key, spec in LIST.items():
            if spec.get("hidden"):
                continue
            with self.subTest(key):
                if spec.get("spell"):
                    s = SPELLS[spec["spell"]]
                    look(spec, s, flat(s["text"]) + " " + flat(s.get("higherLevel")))
                elif spec.get("glossary"):          # Help: anybody can, so it is in no class
                    look(spec, None, GLOSSARY[spec["glossary"]])
                else:
                    look(spec, None, FEATURES[spec["class"], spec["feature"]])

    def test_level_and_concentration(self):
        def look(spec, s, text):
            if not s:
                return
            self.assertEqual((spec["name"], spec.get("level", 0)), (s["name"], s["level"]))
            if spec.get("concentration"):
                self.assertTrue(s["concentration"])
            elif s["concentration"]:
                # It outlasts the spell, or is over sooner than it: a turn is named.
                self.assertIn("turn", spec["time"])
        self.each(look)

    def test_how_long(self):
        def look(spec, s, text):
            for label, time, _rules, _says in variants(spec):
                if time.get("turn"):
                    self.assertRegex(text, TURNS[time["turn"], time["of"]], label)
                    continue
                if time.get("rest"):
                    self.assertRegex(text, r"(?i)until (?:you|they|it) finish(?:es)? a Long Rest|Long Rest", label)
                    continue
                n = time.get("minutes") or time.get("rounds", 0) / 10
                said = {int(a) * MINUTES[u] for a, u in re.findall(r"(\d+) (round|minute|hour|day)", text.replace("within the next hour", "within 1 hour") + " " + flat((s or {}).get("duration", "")))}
                if s and s["duration"] != "Instantaneous" and n and "time" not in str(spec.get("choices")) and spec["spell"] not in ("sunburst", "symbol", "prismatic-wall"):
                    a, u = re.search(r"(\d+) (round|minute|hour|day)", s["duration"]).groups()
                    said = {int(a) * MINUTES[u]}
                if n:
                    self.assertIn(n, said, label)
                elif s:
                    self.assertRegex(s["duration"] + text, r"(?i)until dispelled|Instantaneous", label)
            for level, time in spec.get("longer") or []:
                n = time.get("minutes")
                self.assertRegex(text, rf"level[s]? (?:\d[-+ or]*)*{level}|{level}[-+ ]|{level} \(", str(level))
                if n:
                    self.assertIn(n, {int(a.replace(",", "")) * MINUTES[u] for a, u in re.findall(r"(\d+) (minute|hour|day)", text)}, str(level))
                else:
                    self.assertRegex(text, r"until (?:it is |it's )?(?:dispelled|ended)")
        self.each(look)

    def test_how_many(self):
        def look(spec, s, text):
            n = spec.get("targets", 1)
            self.assertEqual(spec.get("perSlot"), 1 if re.search(r"(?:target|affect) one additional \w+ for each", text) else None)
            if isinstance(n, list):
                self.assertIn("up to three willing creatures (including yourself) for each spell slot level above 7", text)
                self.assertEqual(n, [[7, 1], [8, 3], [9, 6]])
                return
            if 1 < n < 20:
                self.assertTrue(any(re.search(rf"(?i)\b(?:up to )?{w}\b", text) for w in [str(n)] + [w for w, x in WORDS.items() if x == n])
                                or (n == 11 and "ten willing" in text) or n == 10 and "Charisma modifier" in text, n)
            elif n == 20:
                self.assertRegex(text, r"(?i)each|any number|creatures|creature of the chosen kind|area|aura")
        self.each(look)

    def test_every_number_and_name_is_in_the_text(self):
        def look(spec, s, text):
            low = text.lower()
            for label, _time, rules, says in variants(spec):
                for r in rules:
                    kind, v = r["type"], r.get("value")
                    if kind in ("condition", "condition_immunity"):
                        for c in r.get("conditions") or [r["condition"]]:
                            self.assertIn(c.lower(), low, label)
                    elif kind in ("resistance", "immunity"):
                        self.assertIn(kind[:6], low)
                        if len(r["types"]) == 13:
                            self.assertIn("resistance to all damage", low)
                        else:
                            for t in r["types"]:
                                self.assertIn(t, low, label)
                    elif kind == "advantage_rule":
                        self.assertIn(r["mode"], low, label)
                        for w in ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"):
                            if w in r["on"].lower():
                                self.assertTrue(w in low or re.search("one ability|chosen ability|choose (?:one|an) ability|ability of your choice", low), (label, w))
                    elif kind == "speed_times":
                        self.assertRegex(low, {2: "speed is doubled", 0.5: "speed is halved|half", 0: r"speed of 0|speed is 0"}[v], label)
                    elif kind == "hp_max":
                        self.assertIn("hit point maximum", low)
                    if kind == "roll_die" or kind == "damage_rider":
                        if "dice" in r and "amount" not in r["dice"]:
                            self.assertIn(r["dice"], low, label)
                    if kind == "hp_max" and isinstance(v, list):    # Aid
                        self.assertIn("increase by 5 for each spell slot level above 2", low)
                        self.assertEqual(v, [[n, 5 * (n - 1)] for n in range(2, 10)])
                        continue
                    for n in [x[1] for x in v] if isinstance(v, list) else [v] if isinstance(v, int) and kind != "speed_times" else []:
                        if "half cover" in low:
                            self.assertEqual(n, 2)      # what Half Cover is, by the glossary
                        elif not (kind == "speed_grant" and n == 0):
                            self.assertRegex(low, rf"(?<!\d){abs(n)}(?!\d)", label)
                for n in re.findall(r"\d+d\d+|\d+", says):
                    if "half cover" not in low:
                        self.assertTrue(re.search(rf"(?<!\d){n}(?!\d)", low) or [w for w, x in WORDS.items() if str(x) == n and w in low],
                                        f"{label}: {n} is not in the text")
        self.each(look)

    def test_no_spell_is_forgotten(self):
        have = {e["spell"] for e in LIST.values() if e.get("spell")}
        lasting = {i for i, s in SPELLS.items() if re.search(
            r"\bcondition\b|Advantage|bonus to|Speed|Resistance|for the duration|Until the spell ends|until", s["text"])}
        self.assertEqual(sorted(lasting - have - LAYS_NOTHING), [])
        self.assertEqual(sorted(have & LAYS_NOTHING), [])

    def test_the_app_counts_each_of_them(self):
        """Every rule moves something on a hero's sheet, and none is a word nobody reads."""
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        js = """
          const { readFile } = await import('node:fs/promises');
          const at = process.argv[1];
          globalThis.fetch = async (u) => ({ ok: true, json: async () => JSON.parse(await readFile(new URL(u), 'utf8')) });
          globalThis.location = { origin: '', hostname: 'localhost' };
          const json = async (p) => JSON.parse(await readFile(new URL(`${at}/app/data/${p}`), 'utf8'));
          const { derive } = await import(`${at}/app/core/derive.js`);
          const { catalogue, fromList } = await import(`${at}/app/core/giving.js`);
          const { keysOf } = await import(`${at}/app/core/tilts.js`);
          const { extrasFor } = await import(`${at}/app/core/heroacts.js`);
          const list = await catalogue();
          const of = {};
          for (const n of ['classes', 'species', 'backgrounds', 'feats']) of[n] = await json(`compendium/${n}.json`);
          const sources = { ...of, srdEffects: await json('srd-effects.json') };
          const hero = { id: 'x', name: 'X', classes: [{ class: 'cleric', level: 5 }], abilities: { str: 14, dex: 14, con: 14, int: 14, wis: 14, cha: 14 },
            inventory: [{ name: 'Mace', kind: 'weapon', category: 'Simple', equipped: true, damage: '1d6 bludgeoning' }], hp: {}, effects: [] };
          // A rule for one tool (Help with a tool) is on no sheet until that tool is
          // tried: there it is asked as the phone asks it, with a tool this hero
          // is not proficient with.
          const look = (effects, tool) => { const d = derive({ ...hero, effects }, sources);
            // The list of rules by itself proves nothing: that is only what went in.
            const { features, advantages, disadvantages, ...rest } = d;
            return JSON.stringify([rest, extrasFor(d), tool ? d.checkFor({ ability: 'int', tried: tool }) : null]); };
          const dead = [];
          for (const [key, s] of Object.entries(list)) for (const c of s.choices || [{}]) {
            const e = fromList(key, s, { level: s.level || 0, choice: c.key });
            for (const r of e.rules) {
              if (r.on && !keysOf(r)) dead.push([key, 'words', r.on]);
              if (look([{ ...e, id: 'e', from: { name: 'Ann' }, rules: [r] }], r.tool) === look([], r.tool)) dead.push([key, c.key, r]);
            }
          }
          process.stdout.write(JSON.stringify(dead));"""
        done = subprocess.run(["node", "--input-type=module", "-e", js, ROOT.as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        self.assertEqual(json.loads(done.stdout), [])


if __name__ == "__main__":
    unittest.main()
