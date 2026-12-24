"""A link pasted by hand into a hero, a shop or homebrew: no player reads the
name of somebody hidden there, and no player's save loses the DM's link."""
from __future__ import annotations

import json
import unittest

from tests.test_link import hero
from tests.test_private import Seated

VEX = "[Baron Vex](people/npc-baron-vex)"
ILSE = "[Old name](people/npc-ilse)"
LEAKS = (b"Vex", b"baron", b"](", b"Old name")


class Pasted(Seated):
    def setUp(self):
        super().setUp()
        self.sandbox.write_record("npcs", "npc-baron-vex", {"id": "npc-baron-vex", "name": "Baron Vex", "shown": False})
        self.sandbox.write_record("npcs", "npc-ilse", {"id": "npc-ilse", "name": "Ilse", "shown": True})
        self.hero = {**hero("ann", "Ann"), "notes": f"Owes {VEX} money, not {ILSE}.",
                     "inventory": [{"id": "i1", "name": "Ring", "note": f"From {VEX}"}, {"id": "i2", "name": "Rope"}],
                     "traits": [f"Hates {VEX}", "Brave"]}
        self.sandbox.write_record("characters", "ann", self.hero)

    def on_disk(self, kind="characters", rid="ann"):
        return json.loads((self.sandbox.data / kind / f"{rid}.json").read_text(encoding="utf-8"))

    def clean(self, res, status=200):
        self.assertEqual(res.status, status, res.raw[:300])
        for leak in LEAKS:
            self.assertNotIn(leak, res.raw)
        return res.body

    def test_nobody_but_the_dm_is_sent_one(self):
        kinds = ("characters", "shops", "homebrew", "custom-monsters", "custom-items", "custom-spells", "profiles")
        for kind in kinds:
            self.sandbox.write_record(kind, "ann", {**self.hero, "deep": [{"a": [VEX]}]})
            for token in (self.ann, self.bo, None):
                for path in (f"/api/{kind}", f"/api/{kind}/ann"):
                    with self.subTest(path, seat=token):
                        got = self.clean(self.get(path, token=token))
                        got = next(r for r in got if r["id"] == "ann") if isinstance(got, list) else got
                        self.assertEqual(got["notes"], "Owes ... money, not Ilse.")
            self.assertIn(VEX.encode(), self.get(f"/api/{kind}/ann", token=self.dm).raw)

    def test_a_players_save_keeps_the_links(self):
        mine = self.clean(self.get("/api/characters/ann", token=self.ann))
        mine["hp"]["current"] = 3
        self.clean(self.put("/api/characters/ann", mine, token=self.ann))
        got = self.on_disk()
        self.assertEqual(got.pop("hp")["current"], 3)
        got.pop("updatedAt")
        self.assertEqual(got, {k: v for k, v in self.hero.items() if k != "hp"})

    def test_a_player_writes_around_a_link(self):
        mine = self.clean(self.get("/api/characters/ann", token=self.ann))
        was = {k: mine[k] for k in ("notes", "inventory", "traits")}
        now = {"notes": mine["notes"].replace("money", "a lot") + " Pay soon.",
               "inventory": [{"id": "i3", "name": "New"}, mine["inventory"][1], {**mine["inventory"][0], "worn": True}],
               "traits": ["Shy", mine["traits"][0]]}
        url = "/api/characters/ann?changed=notes,inventory,traits"
        out = self.clean(self.put(url, {"id": "ann", **now, "_was": was}, token=self.ann))
        self.assertEqual(out["record"]["notes"], "Owes ... a lot, not Ilse. Pay soon.")
        got = self.on_disk()
        self.assertEqual(got["notes"], f"Owes {VEX} a lot, not {ILSE}. Pay soon.")
        self.assertEqual(got["inventory"], [{"id": "i3", "name": "New"}, {"id": "i2", "name": "Rope"},
                                            {"id": "i1", "name": "Ring", "note": f"From {VEX}", "worn": True}])
        self.assertEqual(got["traits"], ["Shy", f"Hates {VEX}"])
        # What it was is not so any more: refused, with the hero as it is now, and no name in that either.
        self.clean(self.put(url, {"id": "ann", **now, "_was": was}, token=self.ann), 409)
        # A player may take a line out, the link with it.
        self.clean(self.put("/api/characters/ann?changed=notes", {"id": "ann", "notes": "Owes nobody."}, token=self.ann))
        self.assertEqual(self.on_disk()["notes"], "Owes nobody.")

    def test_guessing_an_id_says_nothing(self):
        for guess in ("npc-baron-vex", "npc-nobody"):
            out = self.put("/api/characters/ann?changed=notes", {"id": "ann", "notes": f"[x](people/{guess})"}, token=self.ann)
            self.assertEqual(out.body["record"]["notes"], "...")

    def test_the_seats_have_no_link_in_a_name(self):
        me = self.get("/api/table", token=self.ann).body["me"]["id"]
        self.put(f"/api/profiles/{me}", {"name": f"Ann {VEX}", "colour": "#123456"}, token=self.dm)
        self.clean(self.get("/api/table", token=self.bo))


if __name__ == "__main__":
    unittest.main()
