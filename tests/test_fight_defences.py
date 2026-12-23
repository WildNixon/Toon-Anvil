"""What a foe shrugs off, or is weak to, is for the players to find out."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import table  # noqa: E402

DEFENCES = ("resistances", "immunities", "vulnerabilities")


def fight(show):
    row = {"hp": 13, "hpMax": 13, "resistances": ["cold"], "immunities": ["poison"],
           "vulnerabilities": ["bludgeoning"]}
    return {"showMonsterHp": show, "combatants": [
        {"id": "c1", "kind": "monster", "name": "Skeleton", **row},
        {"id": "c2", "kind": "pc", "name": "Kim", **row}]}


class Defences(unittest.TestCase):
    def test_a_player_is_not_sent_a_foes(self):
        for show in (False, True):
            foe, hero = table.redact_encounter(fight(show), {"role": "player"})["combatants"]
            self.assertEqual([k for k in DEFENCES if k in foe], [])
            self.assertEqual([k for k in DEFENCES if k in hero], list(DEFENCES))

    def test_the_dm_is(self):
        self.assertEqual(table.redact_encounter(fight(False), {"role": "dm"}), fight(False))


if __name__ == "__main__":
    unittest.main()
