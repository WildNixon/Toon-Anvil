"""A character handed in as a PDF: who may see it, who may answer it, and what a yes makes of it.

The reading itself is in ReadsAPdf at the end, and needs pypdf. Everything else
runs without any package. Every sheet here is invented.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests._harness import LiveServer
from tests._sheets import SHEET, sheet_pdf
import handin
import pdf_guard
import serve

HERO = {"name": "Ilse Varrow", "ruleset": "2024", "species": "elf", "background": "sage", "classes": [{"class": "wizard", "subclass": None, "level": 3}],
        "abilities": {"str": 8, "dex": 14, "con": 13, "int": 15, "wis": 12, "cha": 10}, "skills": ["investigation"], "expertise": [], "feats": [],
        "choices": {}, "spells": {"known": [], "prepared": []}, "hp": {"max": 20}, "inventory": [{"name": "Dagger", "qty": 2}], "currency": {"gp": 42}}
READ = {"boxes": SHEET, "text": "", "pages": 1}


class AtATable(LiveServer):
    def setUp(self):
        super().setUp()
        self.sandbox.write_record("characters", "bob", {**HERO, "id": "bob", "name": "Bob", "notes": "mine", "hp": {"max": 30, "current": 11, "temp": 2}, "inventory": [{"id": "r", "name": "Rope"}], "currency": {"gp": 3}})
        said = self.post("/api/table/open", {"name": "Dee"}).body
        self.dm, self.seat = said["token"], {}
        for who in ("ann", "bob"):
            self.seat[who] = self.post("/api/table/join", {"code": said["code"], "name": who.title()}).body["token"]
        self.post("/api/table/claim", {"characterId": "bob"}, token=self.seat["bob"])
        run = mock.patch.object(pdf_guard, "run", return_value=READ)
        self.run_it = run.start()
        self.addCleanup(run.stop)
        serve._sheets_read.clear()

    def send_pdf(self, token, raw=None, name="ilse.pdf"):
        return self.request("POST", "/api/handin/pdf", raw=raw if raw is not None else sheet_pdf({}), token=token, headers={"Content-Type": "application/pdf", "X-Filename": name})

    def handed(self, who="ann", **more):
        ident = self.send_pdf(self.seat[who]).body["id"]
        out = self.do(self.seat[who], ident, "send", hero=HERO, **more)
        self.assertEqual((out.status, out.body.get("state")), (200, "sent"), out.body)
        return ident

    def do(self, token, ident, what, **more):
        return self.post("/api/handin", {"id": ident, "do": what, **more}, token=token)

    def rows(self, token):
        return self.get("/api/handins", token=token).body

    def at(self, ident):
        return next(r["sentAt"] for r in self.rows(self.dm) if r["id"] == ident)

    def disk(self, kind, rid):
        return json.loads((self.sandbox.data / kind / f"{rid}.json").read_text(encoding="utf-8"))


class WhoMaySee(AtATable):
    def test_only_its_player_knows_of_one_that_was_not_handed_in(self):
        got = self.send_pdf(self.seat["ann"])
        self.assertEqual((got.status, got.body["boxes"], got.body["file"]), (200, SHEET, "ilse.pdf"))
        self.assertEqual([len(self.rows(t)) for t in (self.seat["ann"], self.seat["bob"], self.dm)], [1, 0, 0])
        for token in (self.seat["bob"], self.dm):
            self.assertEqual(self.get(f"/api/handins/{got.body['id']}/pdf", token=token).status, 404)
            self.assertEqual(self.do(token, got.body["id"], "drop").status, 404)

    def test_the_dm_sees_it_once_it_is_handed_in_and_another_player_never(self):
        ident = self.handed(say="She is my first.")
        [row] = self.rows(self.dm)
        self.assertEqual((row["by"], row["say"], row["hero"]["name"], row["mine"]), ("Ann", "She is my first.", "Ilse Varrow", False))
        self.assertEqual(self.rows(self.seat["bob"]), [])
        pdf = self.get(f"/api/handins/{ident}/pdf", token=self.dm)
        self.assertEqual((pdf.status, pdf.raw[:5]), (200, b"%PDF-"))
        self.assertIn("attachment", pdf.headers["Content-Disposition"])
        self.assertEqual(self.get(f"/api/handins/{ident}/pdf", token=self.seat["bob"]).status, 404)

    def test_nobody_without_a_seat(self):
        ident = self.handed()
        for out in (self.send_pdf(None), self.get("/api/handins"), self.get(f"/api/handins/{ident}/pdf"), self.do(None, ident, "approve")):
            self.assertIn(out.status, (401, 403))

    def test_an_odd_name_reaches_no_other_file(self):
        self.handed()
        for ident in ("../characters/bob", "bob", "hand-0", None, 5, {"a": 1}, "hand-" + "a" * 16):
            self.assertEqual(self.do(self.dm, ident, "drop").status, 404, ident)
        self.assertEqual(self.disk("characters", "bob")["name"], "Bob")


class TheStory(AtATable):
    def test_a_story_goes_with_the_hero_and_only_its_player_and_the_dm_read_it(self):
        ident = self.send_pdf(self.seat["ann"]).body["id"]
        self.assertEqual(self.do(self.seat["ann"], ident, "send", hero={**HERO, "story": 7}).status, 400)
        self.assertEqual(self.do(self.seat["ann"], ident, "send", hero={**HERO, "story": "She burned the letter."}).status, 200)
        hid = self.do(self.dm, ident, "approve", sentAt=self.at(ident)).body["heroId"]
        for path in (f"/api/characters/{hid}", "/api/characters"):
            seen = {who: b"burned the letter" in self.get(path, token=t).raw for who, t in (("ann", self.seat["ann"]), ("bob", self.seat["bob"]), ("dm", self.dm))}
            self.assertEqual(seen, {"ann": True, "bob": False, "dm": True}, path)
        # What is saved of the hero later leaves it where it is.
        hero = self.get(f"/api/characters/{hid}", token=self.seat["ann"]).body
        self.assertEqual(self.put(f"/api/characters/{hid}", {**hero, "blurb": "Quiet."}, token=self.seat["ann"]).status, 200)
        self.assertEqual((self.disk("characters", hid)["story"], self.disk("characters", hid)["blurb"]), ("She burned the letter.", "Quiet."))


class TheAnswer(AtATable):
    def test_only_the_dm_answers(self):
        ident = self.handed()
        for who in ("ann", "bob"):
            self.assertIn(self.do(self.seat[who], ident, "approve", sentAt=self.at(ident)).status, (403, 404))
        self.assertFalse((self.sandbox.data / "characters" / f"ch-{ident[5:]}.json").exists())

    def test_a_yes_makes_the_hero_the_dm_looked_at_and_it_is_the_players(self):
        ident = self.handed()
        fitted = {**HERO, "abilities": {**HERO["abilities"], "int": 14}, "id": "bob", "notes": "x", "createdAt": "never"}
        out = self.do(self.dm, ident, "approve", sentAt=self.at(ident), hero=fitted, notes={"all": " Welcome. ", "gear": "One dagger is lost.", "odd": "no"}, changes=["Intelligence 15 is now 14.", 7])
        self.assertEqual(out.status, 200, out.body)
        hero = self.disk("characters", out.body["heroId"])
        self.assertEqual((hero["abilities"]["int"], hero["hp"]["current"], hero["currency"], hero["inventory"][0]["name"]), (14, 20, {"gp": 42}, "Dagger"))
        self.assertNotIn("notes", hero)
        self.assertNotEqual(hero["id"], "bob")
        self.assertIn(hero["id"], self.get("/api/table", token=self.seat["ann"]).body["me"]["characterIds"])
        [row] = self.rows(self.seat["ann"])
        self.assertEqual((row["state"], row["notes"], row["changes"], row["heroId"]), ("approved", {"all": "Welcome.", "gear": "One dagger is lost."}, ["Intelligence 15 is now 14."], hero["id"]))
        self.assertEqual(self.do(self.dm, ident, "approve", sentAt=row["sentAt"]).status, 409)

    def test_one_who_is_played_keeps_what_they_carry_and_their_wounds(self):
        ident = self.handed("bob", base="bob")
        self.assertEqual(self.do(self.dm, ident, "approve", sentAt=self.at(ident), hp=33).status, 200)
        hero = self.disk("characters", "bob")
        self.assertEqual((hero["name"], hero["species"], hero["inventory"], hero["currency"], hero["notes"]), ("Ilse Varrow", "elf", [{"id": "r", "name": "Rope"}], {"gp": 3}, "mine"))
        self.assertEqual((hero["hp"]["current"], hero["hp"]["temp"], hero["hp"]["override"]), (11, 2, 33))

    def test_nobody_hands_in_a_change_to_somebody_elses_hero(self):
        ident = self.send_pdf(self.seat["ann"]).body["id"]
        self.assertEqual(self.do(self.seat["ann"], ident, "send", hero=HERO, base="bob").status, 403)

    def test_back_needs_a_word_and_it_can_come_again(self):
        ident = self.handed()
        self.assertEqual(self.do(self.dm, ident, "back", sentAt=self.at(ident), notes={"all": "  "}).status, 400)
        self.assertEqual(self.do(self.dm, ident, "back", sentAt=self.at(ident), notes={"spells": "Pick others."}).body["state"], "back")
        self.assertEqual(self.rows(self.seat["ann"])[0]["notes"], {"spells": "Pick others."})
        self.assertEqual(self.do(self.seat["ann"], ident, "send", hero=HERO).body["state"], "sent")

    def test_what_changed_since_the_dm_looked_is_not_approved(self):
        ident = self.handed()
        was = "2000-01-01T00:00:00Z"
        self.assertEqual(self.do(self.dm, ident, "approve", sentAt=was).status, 409)
        self.assertFalse((self.sandbox.data / "characters" / f"ch-{ident[5:]}.json").exists())

    def test_what_a_hero_cannot_be_is_refused(self):
        ident = self.send_pdf(self.seat["ann"]).body["id"]
        for bad in (None, [], {}, {**HERO, "name": " "}, {**HERO, "classes": []}, {**HERO, "classes": "wizard"}, {**HERO, "abilities": {"str": "strong"}}, {**HERO, "inventory": 4}):
            self.assertEqual(self.do(self.seat["ann"], ident, "send", hero=bad).status, 400, bad)
        self.assertEqual(self.rows(self.dm), [])

    def test_the_player_takes_it_back_and_the_dm_does_not_throw_it_away(self):
        ident = self.handed()
        self.assertEqual(self.do(self.dm, ident, "drop").status, 403)
        self.assertEqual(self.do(self.seat["ann"], ident, "drop").status, 200)
        self.assertEqual(list((self.sandbox.data / "handins").iterdir()), [])


class WhatIsTaken(AtATable):
    def test_not_a_pdf_too_long_and_nothing(self):
        self.assertGreaterEqual(self.send_pdf(self.seat["ann"], raw=b"<html>hello</html>" * 40).status, 400)
        self.assertGreaterEqual(self.send_pdf(self.seat["ann"], raw=b"").status, 400)
        with mock.patch.object(handin, "MOST_BYTES", 100):
            self.assertIn(self.send_pdf(self.seat["ann"]).status, (413, None))
        self.assertEqual(self.run_it.call_count, 0)
        self.assertEqual([p.name for p in (self.sandbox.data / "handins").glob("*")], [])

    def test_a_locked_one_and_no_packages_are_told_in_plain_words(self):
        self.run_it.side_effect = pdf_guard.Unread("ValueError", "locked")
        out = self.send_pdf(self.seat["ann"])
        self.assertEqual(out.status, 422)
        self.assertIn("password", out.body["error"])
        self.run_it.side_effect = ImportError("Reading a character PDF needs pypdf. More.")
        self.assertEqual((self.send_pdf(self.seat["ann"]).status, self.send_pdf(self.seat["ann"]).body["why"]), (501, "packages"))
        self.assertEqual(list((self.sandbox.data / "handins").iterdir()), [])

    def test_one_player_cannot_fill_the_disk(self):
        for _ in range(handin.OF_ONE):
            self.handed()
        self.assertEqual(self.send_pdf(self.seat["ann"]).status, 429)
        self.assertEqual(self.send_pdf(self.seat["bob"]).status, 200)
        # One that was looked at and never handed in makes room for the next.
        self.send_pdf(self.seat["bob"])
        self.assertEqual(len(self.rows(self.seat["bob"])), 1)


@unittest.skipUnless(importlib.util.find_spec("pypdf"), "needs pypdf")
class ReadsAPdf(unittest.TestCase):
    def read(self, raw):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.pdf"
            path.write_bytes(raw)
            return handin.read_pdf(path, lambda n: None)

    def test_boxes_with_a_list_of_them_and_without(self):
        """The best known export draws its boxes on the pages and lists none of them in the file."""
        for listed in (True, False):
            with self.subTest(listed=listed):
                self.assertEqual(self.read(sheet_pdf(SHEET, listed=listed))["boxes"], SHEET)

    def test_a_sheet_with_no_boxes_has_its_words(self):
        out = self.read(sheet_pdf({}, words="Mira Dunn"))
        self.assertEqual((out["boxes"], out["text"].strip()), ({}, "Mira Dunn"))


if __name__ == "__main__":
    sys.exit(unittest.main())
