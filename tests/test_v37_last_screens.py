"""The time of a held spell on the screens: taken back, extended, and as the DM said."""
from __future__ import annotations

import unittest

from tests import doors
from tests import test_v37_effects as fx

setUpModule, tearDownModule = fx.setUpModule, fx.tearDownModule


class HeldSpells(doors.Doors, fx.Effects):
    def test_over_taken_back_and_extended(self):
        self.table()
        ann, dm = self.phone("ann", self.ann), self.desk()
        self.cast(ann, level=1)
        self.pick(ann, "Bob")
        self.came(lambda: self.has("bob"), ["Bless"])
        ann.click("#modes [data-place='now']")
        self.next(dm, 50)
        self.shows(ann, "The time of Bless is over", "main .focus-note")
        self.press(ann, "OK")
        self.came(lambda: self.disk("characters", "ann")["concentrationLast"], None)
        ann.wait_for_selector("main .focus-note", state="detached")
        dm.click("button[data-keep='fight:back']")
        doors.you(ann)
        self.shows(ann, "Concentrating on Bless", ".action-sheet .focus-note")
        self.came(lambda: self.has("bob"), ["Bless"])
        ann.click(".action-sheet .sheet-act:text-is('Back')")
        self.next(dm)
        self.shows(ann, "The time of Bless is over", "main .focus-note")
        self.shoot(ann, "over", "main .focus-note")
        ann.wait_for_timeout(500)
        self.press(ann, "It was extended")
        ann.wait_for_selector("main .focus-note", state="detached")
        doors.you(ann)
        self.shows(ann, "Concentrating on Bless", ".action-sheet .focus-note")
        self.came(lambda: (self.has("bob"), self.disk("characters", "bob")["effects"][0]["ends"]["round"]), (["Bless"], 21))

    def test_on_this_device_the_giver_holds_it_as_long(self):
        page = self.page(role="player")
        page.goto(f"{self.base}/?storage=memory#combat")
        page.wait_for_selector("main button:text-is('New encounter')")
        ann = {**self.disk("characters", "ann"), "concentration": "Bless", "concentrationId": "b-1"}
        out = page.evaluate("""async (heroes) => {
          const { db } = await import('/core/db.js');
          for (const h of heroes) await db.put('characters', h);
          (await import('/core/store.js')).setState({ characters: await db.list('characters') });
          const { hand } = await import('/core/hand.js');
          const fight = { fightId: 'f', started: true, round: 1, turn: 0, combatants: [{ id: 'c1', name: 'Goblin' }, { id: 'c2', characterId: 'bob' }] };
          const got = [];
          for (const [n, to] of [[20, { hero: 'bob' }], [30, { row: 'c1' }]]) {
            await hand({ do: 'give', key: 'bless', by: 'ann', level: 1, to: [to], time: { rounds: n } }, { fight, keep() {} });
            const { time, ends } = (await db.get('characters', 'ann')).concentrationClock; got.push([time.rounds, ends.round]);
          }
          return got;
        }""", [ann, self.disk("characters", "bob")])
        self.assertEqual(out, [[20, 21], [30, 31]])


if __name__ == "__main__":
    unittest.main()
