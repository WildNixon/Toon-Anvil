"""The end of a campaign: winding it down, putting it away, its file, and deleting it.

Two campaigns stand beside each other in all of it, with something of every kind
in each, and whatever happens to one, the other is byte for byte as it was. All
names here are invented.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import unittest
from pathlib import Path
from unittest import mock

import tests.test_words as words
from tests._harness import LiveServer, serve, table
from tests.test_screen import Bell
from tests.test_words import CAMPAIGN

ending, together = serve.ending, serve.together
setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
APP = Path(__file__).resolve().parent.parent / "app"
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="


def world(cid, name, tag):
    """One campaign with something of every kind that can be its own: {(kind, id): record}."""
    mine = {"campaignId": cid}
    return {
        ("campaigns", cid): {"id": cid, "name": name, "day": 12, "seed": 7, "active": False, "regions": [{"id": f"{tag}-r", "name": "Salt March", "terrain": "swamp"}],
                             "currentRegionId": f"{tag}-r", "mapId": f"{tag}-old", "lore": [], "clocks": [],
                             "factions": [{"id": f"{tag}-f", "name": "The Ropewalk", "public": True, "agenda": "They sell the bell.", "standing": 2}]},
        ("npcs", f"{tag}-orla"): {**mine, "id": f"{tag}-orla", "name": "Orla Venn", "shown": True, "firstMet": "x"},
        ("pages", f"{tag}-page"): {**mine, "id": f"{tag}-page", "kind": "lore", "name": "The Bell Tower", "shown": True, "picture": PNG,
                                   "parts": [{"id": "p", "who": "all", "text": f"[Orla](people/{tag}-orla) rings."}]},
        ("pages", f"{tag}-recap"): {**mine, "id": f"{tag}-recap", "kind": "recap", "name": "The first night", "shown": True, "day": 2,
                                    "parts": [{"id": "p", "who": "party", "text": "The bell rang twice."}]},
        ("preps", f"{tag}-prep"): {**mine, "id": f"{tag}-prep", "title": "Next time", "lines": []},
        ("shops", f"{tag}-shop"): {**mine, "id": f"{tag}-shop", "name": "Wick's", "type": "general", "size": "town", "stock": []},
        ("maps", f"{tag}-map"): {**mine, "id": f"{tag}-map", "name": "The March", "image": PNG, "pins": [{"id": "x", "x": 1, "y": 1, "pageId": f"{tag}-page"}]},
        ("maps", f"map-{cid}"): {"id": f"map-{cid}", "name": "An old map", "image": PNG},
        ("maps", f"{tag}-old"): {"id": f"{tag}-old", "name": "An older map", "image": PNG},
        ("drawer", f"{tag}-thing"): {**mine, "id": f"{tag}-thing", "thing": {"name": "A lamp", "kind": "gear"}},
        ("scenes", f"{tag}-talk"): {**mine, "id": f"{tag}-talk", "title": "By the fire", "cast": [], "turns": [], "state": "live"},
        ("trades", f"trade-{tag}-1"): {**mine, "id": f"trade-{tag}-1", "state": "done", "sides": [], "log": []},
        ("chests", cid): {"id": cid, "items": [], "currency": {"gp": 3}},
        ("rules-dm", cid): {"id": cid, "notes": {}},
        ("rule-counts", cid): {"id": cid, "counts": {}},
    }


def line(cid, i, kind="roll", **more):
    return {"id": f"e{i}", "ts": f"2026-01-0{i % 9 + 1}T20:00:00Z", "type": kind, "cat": "play", "v": 2, "payload": {"n": i}, **({"campaignId": cid} if cid else {}), **more}


ELSE = {
    ("characters", "kim"): {"id": "kim", "name": "Kim Ironhand", "classes": [{"class": "fighter", "level": 3}], "campaignId": "c", "ownerId": "p-kim-secret", "abilities": dict.fromkeys(("str", "dex", "con", "int", "wis", "cha"), 12),
                            "making": {"id": "m", "tool": "x", "name": "Rope", "campaignId": "c", "days": 2}},
    ("characters", "bo"): {"id": "bo", "name": "Bo Reed", "classes": [{"class": "wizard", "level": 3}], "campaignId": "d"},
    ("characters", "wes"): {"id": "wes", "name": "Wes Nowhere", "classes": [{"class": "rogue", "level": 1}]},
    ("npcs", "everywhere"): {"id": "everywhere", "name": "Tam of the Road"},
    ("homebrew", "salt-blade"): {"id": "salt-blade", "name": "Salt Blade", "type": "item"},
    ("custom-items", "bell-rope"): {"id": "bell-rope", "name": "Bell Rope"},
}


class Two(LiveServer):
    """Two campaigns beside each other, and what belongs to neither."""

    def setUp(self):
        super().setUp()
        for (kind, rid), rec in {**world("c", "The Drowned Bell", "a"), **world("d", "Ash on the Water", "b"), **ELSE}.items():
            self.sandbox.write_record(kind, rid, rec)
        lines = [line("c", 1), line("d", 2), line(None, 3), line("c", 4, characterId="kim"), line("d", 5, characterId="kim")]
        self.log = self.sandbox.data / "events.jsonl"
        self.log.write_text("".join(json.dumps(e) + "\n" for e in lines) + "{torn c\n", encoding="utf-8")
        self.old = self.sandbox.data / "events-20250101-000000.jsonl"
        self.old.write_text("".join(json.dumps(e) + "\n" for e in (line("c", 6), line("d", 7))), encoding="utf-8")

    def disk(self, kind, rid):
        return json.loads((self.sandbox.data / kind / f"{rid}.json").read_text(encoding="utf-8"))

    def files(self):
        """Every record there is, as it is on the disk, but for the copies."""
        data = self.sandbox.data
        return {str(p.relative_to(data)).replace("\\", "/"): p.read_bytes() for kind in serve.KINDS for p in (data / kind).glob("*") if p.is_file()}

    def act(self, do, cid="c", token=None, **more):
        return self.post("/api/campaign", {"do": do, "id": cid, **more}, token=token)

    def held(self, cid="c", token=None):
        return self.get(f"/api/campaign?id={cid}", token=token)

    def ready(self, cid="c"):
        """Put away, and a file of it saved."""
        self.assertEqual(self.act("away", cid).status, 200)
        self.assertEqual(self.act("filed", cid, mark=self.held(cid).body["mark"]).status, 200)


class Beside(Two):
    """The server alone, asked by hand."""

    # ---- what is its own --------------------------------------------------

    def test_all_that_is_its_own_and_nothing_of_the_other(self):
        for cid, name, tag in (("c", "", "a"), ("d", "", "b")):
            got = self.held(cid).body
            self.assertEqual(sorted(map(tuple, got["records"])), sorted(world(cid, name, tag)))
            self.assertEqual((got["events"], got["heroes"]), (3, 1))
            self.assertEqual(sum(got["counts"].values()), len(world(cid, name, tag)))
        self.assertEqual(self.held("nobody").status, 404)

    def test_every_kind_there_is_was_thought_of(self):
        """A new kind of record has to be put on one side or the other here."""
        of_no_campaign = {"characters", "homebrew", "custom-monsters", "custom-items", "custom-spells", "realms", "profiles"}
        self.assertEqual(set(serve.KINDS), {*ending.OWNED, *of_no_campaign})

    # ---- put away -----------------------------------------------------------

    def test_what_is_put_away_is_read_and_not_changed(self):
        self.assertEqual(self.act("away").status, 200)
        self.assertTrue(self.disk("campaigns", "c")["life"]["putAwayAt"])
        was = self.files()
        for (kind, rid), rec in world("c", "The Drowned Bell", "a").items():
            self.assertEqual(self.get(f"/api/{kind}/{rid}").status, 200, kind)
            for path in (f"/api/{kind}/{rid}", f"/api/{kind}/{rid}?changed=name"):
                got = self.put(path, {**rec, "name": "Something else"})
                self.assertEqual((got.status, got.body["error"]), (403, "The Drowned Bell is put away. Take it out again to change it."), path)
            self.assertEqual(self.delete(f"/api/{kind}/{rid}").status, 403, kind)
        self.assertEqual(self.put("/api/npcs/brand-new?new=1", {"id": "brand-new", "campaignId": "c"}).status, 403)
        self.assertEqual(self.put("/api/npcs/b-orla?changed=campaignId", {"id": "b-orla", "campaignId": "c"}).status, 403, "nor is anything moved into it")
        self.assertEqual(self.put("/api/npcs/a-orla?changed=campaignId", {"id": "a-orla", "campaignId": "d"}).status, 403, "nor out of it")
        log = self.log.read_bytes()
        self.assertEqual(self.post("/api/events", [line("d", 8), line("c", 9)]).status, 403)
        self.assertEqual(self.log.read_bytes(), log, "all of a batch or none of it")
        self.assertEqual(self.files(), was)
        self.assertEqual(self.post("/api/table/open", {"name": "DM", "campaignId": "c"}).status, 409)
        # The one beside it, and the hero, are as free as before.
        self.assertEqual(self.put("/api/npcs/b-orla?changed=name", {"id": "b-orla", "name": "Orla"}).status, 200)
        self.assertEqual(self.put("/api/characters/kim?changed=name", {"id": "kim", "name": "Kim"}).status, 200)
        self.assertEqual(self.post("/api/events", [line("d", 8)]).status, 200)

    def test_out_again_and_everything_can_be_changed(self):
        rec = self.disk("campaigns", "c")
        rec["life"] = {"finishedAt": "2026-01-02", "lastWord": "It rang.", "kept": True}
        self.sandbox.write_record("campaigns", "c", rec)
        self.act("away")
        self.assertEqual(self.act("back").status, 200)
        self.assertEqual(self.disk("campaigns", "c")["life"], {"lastWord": "It rang.", "kept": True}, "back to Play, and the words stay")
        self.assertEqual(self.put("/api/npcs/a-orla?changed=name", {"id": "a-orla", "name": "Orla"}).status, 200)

    def test_only_the_server_says_that_it_is_away_or_saved(self):
        camp = self.disk("campaigns", "c")
        mine = {"putAwayAt": "x", "fileAt": "x", "fileMark": self.held().body["mark"], "lastWord": "Salt."}
        self.assertEqual(self.put("/api/campaigns/c", {**camp, "life": mine}).status, 200)
        self.assertEqual(self.disk("campaigns", "c")["life"], {"lastWord": "Salt."})
        self.act("filed", mark=self.held().body["mark"])
        had = self.disk("campaigns", "c")["life"]
        self.put("/api/campaigns/c?changed=life", {"id": "c", "life": {"lastWord": "Reeds."}})
        self.assertEqual(self.disk("campaigns", "c")["life"], {**had, "lastWord": "Reeds."})

    def test_a_daily_copy_does_not_get_round_it(self):
        self.put("/api/npcs/a-orla", {**self.disk("npcs", "a-orla"), "name": "Orla of the Reeds"})
        day = next((self.sandbox.data / "copies").iterdir()).name
        self.act("away")
        ask = {"kind": "npcs", "id": "a-orla", "day": day}
        self.assertEqual(self.post("/api/copies/restore", ask).status, 403)
        self.act("back")
        self.assertEqual(self.post("/api/copies/restore", ask).status, 200)
        # The campaign as it was while it was away does not put it away again.
        self.assertEqual(self.post("/api/copies/restore", {"kind": "campaigns", "id": "c", "day": day}).status, 200)
        self.assertNotIn("putAwayAt", self.disk("campaigns", "c")["life"])

    def test_a_backup_brings_back_what_was_put_away(self):
        self.act("away")
        rec = self.disk("npcs", "a-orla")
        self.assertEqual(self.put("/api/npcs/a-orla?restore=1", rec).status, 200)
        self.assertEqual(self.put("/api/campaigns/c?restore=1", self.disk("campaigns", "c")).status, 200)
        self.assertTrue(self.disk("campaigns", "c")["life"]["putAwayAt"])

    # ---- players ------------------------------------------------------------

    def test_a_player_may_do_none_of_it(self):
        for (kind, rid), rec in world("c", "The Drowned Bell", "a").items():
            if kind == "campaigns":
                self.sandbox.write_record(kind, rid, {**rec, "life": {"finishedAt": "x"}})
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        was = self.files()
        for token, status in ((kim["token"], 403), (None, 401), ("made-up", 401)):
            self.assertEqual(self.held(token=token).status, status)
            for do in ("away", "back", "filed", "delete"):
                got = self.act(do, token=token, name="The Drowned Bell", mark="x")
                self.assertEqual(got.status, status, do)
            self.assertEqual(self.delete("/api/campaigns/c", token=token).status, status)
            self.assertEqual(self.put("/api/campaigns/c?restore=1", {"id": "c", "life": {"putAwayAt": "x"}}, token=token).status, status)
        self.assertEqual(self.files(), was)
        self.assertEqual(self.act("away", token=dm["token"]).status, 200)
        # As a player the DM looks, and changes nothing either.
        self.assertEqual(self.post("/api/campaign?as=p-everybody", {"do": "back", "id": "c"}, token=dm["token"]).status, 403)
        for do in ("back", "delete"):
            self.assertEqual(self.act(do, token=kim["token"], name="The Drowned Bell").status, 403)
        got = self.put("/api/npcs/a-orla", {"id": "a-orla"}, token=kim["token"])
        self.assertEqual(got.status, 403)
        self.assertNotIn("put away", got.body["error"], "to a player it is what it always was")

    def test_a_player_reads_the_end_when_it_is_over_and_given(self):
        fates = [{"id": "SECRET-1", "to": {"kind": "npc", "id": "SECRET-2"}, "name": "Orla Venn", "words": "She sings.", "shown": True, "note": "SECRET-3"},
                 {"name": "The Ropewalk", "words": "SECRET-4", "shown": False}, {"name": "SECRET-5", "words": "", "shown": True},
                 {"name": "Tam", "words": "SECRET-6", "shown": "yes"}, {"name": ["SECRET-7"], "words": "x", "shown": True}, "SECRET-8"]
        life = {"finishedAt": "2026-SECRET", "fates": fates, "lastWord": "The bell is still.", "kept": True, "fileAt": "SECRET-9", "fileMark": "SECRET-10", "skip": ["SECRET-11"]}
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")

        def sent(life):
            self.sandbox.write_record("campaigns", "c", {**self.disk("campaigns", "c"), "life": life})
            one, both = self.get("/api/campaigns/c", token=kim["token"]), self.get("/api/campaigns", token=kim["token"])
            self.assertNotIn(b"SECRET", one.raw + both.raw)
            self.assertEqual(one.body.get("life"), next(c for c in both.body if c["id"] == "c").get("life"))
            return one.body.get("life")
        self.assertEqual(sent(life), {"over": True, "lastWord": "The bell is still.", "fates": [{"name": "Orla Venn", "words": "She sings."}]})
        self.assertEqual(sent({**life, "putAwayAt": "SECRET"})["lastWord"], "The bell is still.", "put away they still have it")
        for less in ({"finishedAt": None}, {"finishedAt": 3}, {"kept": False}, {"kept": "yes"}):
            self.assertIsNone(sent({**life, **less}), less)
        self.assertIsNone(sent("SECRET"))
        self.sandbox.write_record("campaigns", "c", {**self.disk("campaigns", "c"), "life": life})
        self.assertEqual(self.get("/api/campaigns/c", token=dm["token"]).body["life"], life, "the DM has all of it")

    def test_a_table_of_no_campaign_plays_on_beside_one_that_is_put_away(self):
        """No phone is told that it is, so it goes on naming it: the line is kept, and in none."""
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        said = lambda i, cid="c": {"id": f"k{i}", "type": "journal", "cat": "journal", "payload": {"text": "x"}, "campaignId": cid}
        self.assertEqual(self.post("/api/events", [said(1)], token=kim["token"]).status, 200)
        self.assertEqual(self.act("away", token=dm["token"]).status, 200)
        held = self.held(token=dm["token"]).body["mark"]
        self.assertEqual(self.post("/api/events", [said(2), said(3, "d")], token=kim["token"]).status, 200)
        self.assertEqual(self.post("/api/events", [said(4)], token=dm["token"]).status, 403, "the DM knows")
        kept = {e["id"]: e.get("campaignId") for e in map(json.loads, self.log.read_text(encoding="utf-8").splitlines()[-3:])}
        self.assertEqual(kept, {"k1": "c", "k2": None, "k3": "d"})
        self.assertEqual(self.held(token=dm["token"]).body["mark"], held, "and nothing came into it")

    # ---- deleted ------------------------------------------------------------

    def test_each_step_before_it_is_asked_for(self):
        name = "The Drowned Bell"
        was = self.files()
        self.assertEqual(self.act("delete", name=name).status, 409, "not put away")
        self.act("away")
        self.assertIn("Save a file", self.act("delete", name=name).body["error"])
        self.assertEqual(self.act("filed", mark="made up").status, 409)
        self.act("filed", mark=self.held().body["mark"])
        for typed in ("", "the drowned bell", "Ash on the Water", None, 7):
            self.assertIn("not the name", self.act("delete", name=typed).body["error"])
        # Something of it changed since the file: a hand in the folder is enough.
        rec = self.disk("npcs", "a-orla")
        self.sandbox.write_record("npcs", "a-orla", {**rec, "name": "Orla"})
        self.assertIn("Something changed", self.act("delete", name=name).body["error"])
        self.sandbox.write_record("npcs", "a-orla", rec)
        with self.log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(line("c", 9)) + "\n")
        self.assertIn("Something changed", self.act("delete", name=name).body["error"])
        self.assertEqual({k: v for k, v in self.files().items() if k != "campaigns/c.json"}, {k: v for k, v in was.items() if k != "campaigns/c.json"})

    def test_another_campaign_changed_and_the_file_is_still_good(self):
        self.ready()
        self.put("/api/npcs/b-orla", {**self.disk("npcs", "b-orla"), "name": "Orla"})
        self.post("/api/events", [line("d", 9), line(None, 10)])
        self.put("/api/characters/kim?changed=name", {"id": "kim", "name": "Kim"})
        self.assertTrue(self.held().body["saved"])

    def gone(self, was):
        """All of c is away, and nothing else changed by a byte, but for its hero."""
        own = {f"{k}/{r}.json" for k, r in world("c", "", "a")}
        now = self.files()
        self.assertEqual(set(was) - set(now), own)
        self.assertEqual({k: v for k, v in now.items() if k != "characters/kim.json"},
                         {k: v for k, v in was.items() if k not in own and k != "characters/kim.json"})
        kim = self.disk("characters", "kim")
        self.assertNotIn("campaignId", kim)
        self.assertEqual((kim["name"], kim["ownerId"], kim["making"]["campaignId"]), ("Kim Ironhand", "p-kim-secret", None))
        texts = self.log.read_text(encoding="utf-8").splitlines(), self.old.read_text(encoding="utf-8").splitlines()
        self.assertEqual([json.loads(x)["id"] for x in texts[0][:-1]], ["e2", "e3", "e5"])
        self.assertEqual((texts[0][-1], [json.loads(x)["id"] for x in texts[1]]), ("{torn c", ["e7"]), "a line nobody can read stays")
        self.assertEqual([p.name for p in (self.sandbox.data / "acts").glob("sweep-*")], [])

    def test_all_of_it_goes_and_nothing_else(self):
        cursor = self.get("/api/events?cursor=").body["cursor"]
        self.ready()
        was = self.files()
        got = self.act("delete", name="  The Drowned Bell ")
        self.assertEqual((got.status, got.body["events"], got.body["heroes"]), (200, 3, 1))
        self.gone(was)
        # Whoever had read the Story begins it anew, and the next lines land in it.
        news = self.get(f"/api/events?cursor={cursor}").body
        self.assertTrue(news["reset"])
        self.assertNotIn("c", [e.get("campaignId") for e in news["events"]])
        self.assertEqual(self.post("/api/events", [line("d", 11)]).status, 200)
        self.assertEqual(self.get("/api/events").body[-1]["id"], "e11")
        # The daily copies stay, and one of them can be put back.
        kept = {(c["kind"], c["id"]) for c in self.get("/api/copies").body["copies"] if c["now"] == "gone"}
        self.assertLessEqual(set(world("c", "", "a")), kept)
        self.assertEqual(self.act("delete", name="The Drowned Bell").status, 404)

    def test_the_next_table_is_a_new_session(self):
        dm = self.post("/api/table/open", {"name": "DM", "campaignId": "c", "campaignName": "The Drowned Bell"}).body
        self.assertEqual(self.act("away", token=dm["token"]).status, 409, "not while it is being played")
        self.post("/api/events", [{"type": "session_start", "payload": {}}], token=dm["token"])
        self.post("/api/table/close", {}, token=dm["token"])
        self.assertEqual(table.read()["evening"]["campaignId"], "c")
        self.ready()
        self.assertEqual(self.act("delete", name="The Drowned Bell").status, 200)
        self.assertNotIn("evening", table.read())

    def test_a_full_disk_before_it_begins_changes_nothing(self):
        self.ready()
        was, log = self.files(), self.log.read_bytes()
        for broken in (mock.patch.object(ending, "without", side_effect=OSError(28, "No space left")),
                       mock.patch.object(together, "_flush", side_effect=OSError(28, "No space left")),
                       mock.patch.object(together, "write_whole", side_effect=OSError(28, "No space left"))):
            with broken:
                self.assertEqual(self.act("delete", name="The Drowned Bell").status, 500)
            self.assertEqual((self.files(), self.log.read_bytes()), (was, log))
            self.assertEqual([p.name for p in (self.sandbox.data / "acts").glob("sweep-*")], [])
        self.assertEqual(self.act("delete", name="The Drowned Bell").status, 200)

    def test_a_break_at_every_single_step(self):
        """The server dies at the n-th thing it does to a file, for every n. After the
        next start either all of the campaign is there, or none of it, and nothing else is touched."""
        class Died(BaseException):
            pass
        self.ready()
        folder, spare = self.sandbox.data, self.sandbox.dir / "spare"
        shutil.copytree(folder, spare)
        was, ends, me = self.files(), [], threading.get_ident()
        tidy = mock.patch.object(serve, "tidy_copies")
        tidy.start()
        self.addCleanup(tidy.stop)
        for n in range(200):
            left = [n]

            def dies(act, *args, real=together.patiently):
                if threading.get_ident() != me:      # the copies are tidied beside it, in their own time
                    return real(act, *args)
                if not left[0]:
                    raise Died()
                left[0] -= 1
                return real(act, *args)
            try:
                with mock.patch.object(together, "patiently", dies), mock.patch.object(table, "patiently", dies), serve._write_lock:
                    handler = mock.Mock(_send_json=lambda body, status=200: (status, body))
                    handler._campaign_held = serve.Handler._campaign_held
                    said = serve.Handler._campaign_gone(handler, table, "c", self.disk("campaigns", "c"), {"name": "The Drowned Bell"})
                self.assertEqual(said[0], 200, said)
                finished = True
            except Died:
                finished = False
            together._left.clear()               # another run of the server knows nothing of this one
            ending._known.clear()                # or one step less, when the disk gives a file its old number again
            serve.finish_acts()
            if (folder / "campaigns" / "c.json").exists():
                self.assertEqual(self.files(), was, f"step {n}")
                self.assertEqual([p.name for p in (folder / "acts").glob("sweep-*")], [], f"step {n}")
                ends.append("all there")
            else:
                self.gone(was)
                ends.append("all gone")
            shutil.rmtree(folder)
            shutil.copytree(spare, folder)
            if finished:
                break
        self.assertTrue(finished, "the end was never reached")
        self.assertEqual(ends, sorted(ends, reverse=True), "once it is decided it is always finished")
        self.assertGreater(ends.count("all there"), 0)
        self.assertGreater(ends.count("all gone"), 5)

    def test_a_file_in_use_is_done_before_the_next_save(self):
        self.ready()
        was, real = self.files(), together._remove
        with mock.patch.object(together, "_remove", side_effect=OSError(13, "in use")):
            self.assertEqual(self.act("delete", name="The Drowned Bell").status, 200)
            self.assertEqual(self.put("/api/npcs/new-one", {"id": "new-one", "campaignId": "d"}).status, 500, "nobody writes beside half of it")
            self.assertEqual(self.post("/api/events", [line("d", 12)]).status, 500)
        self.assertIs(together._remove, real)
        self.assertEqual(self.held("d").status, 200)
        self.gone(was)

    def test_a_damaged_file_stops_it(self):
        self.act("away")
        (self.sandbox.data / "pages" / "who-knows.json").write_text("{", encoding="utf-8")
        got = self.held()
        self.assertEqual(got.status, 409)
        self.assertIn("pages/who-knows.json", got.body["error"])
        self.assertEqual(self.act("filed", mark="x").status, 409)
        self.assertEqual(self.act("delete", name="The Drowned Bell").status, 409)

    def test_no_short_way_round(self):
        """DELETE on the record alone left everything else behind."""
        got = self.delete("/api/campaigns/c")
        self.assertEqual(got.status, 403)
        self.assertIn("Put it away first", got.body["error"])
        self.sandbox.write_record("campaigns", "empty", {"id": "empty", "name": "Nothing in it"})
        self.assertEqual(self.delete("/api/campaigns/empty").status, 200)

    def test_what_nobody_sends(self):
        for body in ({}, {"id": 7}, {"id": "../c"}, {"id": ["c"]}, {"id": "nobody"}):
            for do in ("away", "back", "filed", "delete"):
                self.assertEqual(self.post("/api/campaign", {**body, "do": do}).status, 404, (do, body))
        for do in ("other", None, ["away"], {}):
            self.assertEqual(self.post("/api/campaign", {"id": "c", "do": do}).status, 400)
        self.assertEqual(self.post("/api/campaign", raw=b"[]").status, 400)
        self.assertEqual(self.held("..%2Fc").status, 404)

FILES = r"""
  import { readFileSync } from 'node:fs';
  const given = JSON.parse(readFileSync(0, 'utf8'));
  const kept = new Map();
  globalThis.localStorage = { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, String(v)), removeItem: (k) => kept.delete(k) };
  globalThis.sessionStorage = { getItem: () => null, setItem() {}, removeItem() {} };
  globalThis.document = { addEventListener() {}, createElement: () => ({}), querySelector: () => null };
  globalThis.addEventListener = () => {}; globalThis.window = globalThis; globalThis.location = new URL(given.base);
  const { db, initDb, MemoryAdapter } = await import(`${given.app}/core/db.js`);
  const f = await import(`${given.app}/core/campaign-file.js`);
  await initDb({ prefer: 'server' });
  const say = (x) => { console.log(JSON.stringify(x)); process.exit(0); };
  /** Read a file as it lies on the disk, and open it. */
  const open = async (text, how) => {
    const file = f.readCampaignFile(text, ['fighter', 'wizard', 'rogue']);
    if (file.error) return { error: file.error };
    const plan = await f.planOpen(db, file, how);
    try { const c = await f.openCampaignFile(db, plan); return { id: c.id, name: c.name, here: Boolean(plan.here), stay: plan.stay.map((h) => h.id), web: file.web, odd: file.odd }; } catch (err) { return { error: err.message }; }
  };
"""


@unittest.skipUnless(shutil.which("node"), "node is not here")
class InAFile(Two):
    """One campaign as a file, and back out of it."""

    def node(self, body, **given):
        held = {"base": f"http://127.0.0.1:{self.port}", "app": APP.as_uri(), **given}
        done = subprocess.run(["node", "--input-type=module", "-e", FILES + body], capture_output=True, encoding="utf-8", timeout=90, input=json.dumps(held))
        self.assertEqual(done.returncode, 0, done.stderr[-3000:])
        return json.loads(done.stdout.strip().splitlines()[-1])

    def saved(self, cid="c"):
        return self.node("say(await f.makeCampaignFile(db, given.cid, '1'));", cid=cid)

    def open_file(self, file, copy=False, **more):
        return self.node("say(await open(given.text, { copy: given.copy }));", text=file if isinstance(file, str) else json.dumps(file), copy=copy, **more)

    def records(self):
        """What there is, without the marks a save makes."""
        data, out = self.sandbox.data, {}
        for kind in serve.KINDS:
            for p in (data / kind).glob("*.json"):
                rec = json.loads(p.read_text(encoding="utf-8"))
                out[kind, p.stem] = {k: v for k, v in rec.items() if k not in ("updatedAt", "rev")}
        return out

    def story(self):
        return [json.loads(x) for p in sorted(self.sandbox.data.glob("events*.jsonl")) for x in p.read_text(encoding="utf-8").splitlines() if x.endswith("}")]

    def wiped(self):
        for kind in serve.KINDS:
            shutil.rmtree(self.sandbox.data / kind, ignore_errors=True)
        for p in self.sandbox.data.glob("events*.jsonl"):
            p.unlink()

    def test_both_sides_ask_the_same(self):
        """What belongs to a campaign is written down on the server and in the browser."""
        got = self.node("say(f.OWN);")
        self.assertEqual((set(got["field"]), set(got["id"])), (set(ending.BY_FIELD), set(ending.BY_ID)))

    def test_the_file_is_this_campaign_alone(self):
        self.put("/api/pages/a-page?changed=parts", {"id": "a-page", "parts": [{"id": "p", "who": "all", "text": "A [Bell Rope](items/bell-rope)."}]})
        self.sandbox.write_record("campaigns", "c", {**self.disk("campaigns", "c"), "active": True, "life": {"finishedAt": "x", "lastWord": "It rang.", "putAwayAt": "x", "fileAt": "x", "fileMark": "x"}})
        file = self.saved()
        self.assertEqual({(k, r["id"]) for k, rows in file["records"].items() for r in rows},
                         {*world("c", "", "a"), ("characters", "kim"), ("custom-items", "bell-rope"), ("npcs", "everywhere")})
        self.assertEqual([e["id"] for e in file["events"]], ["e6", "e1", "e4"])
        text = json.dumps(file)
        for not_in_it in ("p-kim-secret", "ownerId", "Bo Reed", "Ash on the Water", "b-orla", "Salt Blade", '"active"', "putAwayAt", "fileMark"):
            self.assertNotIn(not_in_it, text)
        self.assertEqual(file["records"]["campaigns"][0]["life"], {"finishedAt": "x", "lastWord": "It rang."})

    def test_nothing_of_the_table_is_in_it(self):
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        file = json.dumps(self.node("""localStorage.setItem('toonanvil.token', given.token); await initDb({ prefer: 'server' }); say(await f.makeCampaignFile(db, 'c', '1'));""", token=dm["token"]))
        for secret in (dm["token"], dm["code"], kim["token"], kim["profile"]["id"]):
            self.assertNotIn(secret, file)

    def test_a_damaged_record_stops_the_file(self):
        (self.sandbox.data / "pages" / "torn.json").write_text("{", encoding="utf-8")
        got = self.node("say(await f.makeCampaignFile(db, 'c', '1').catch((err) => ({ error: err.message })));")
        self.assertIn('"torn"', got["error"])

    def test_into_an_empty_database_and_all_of_it_is_there(self):
        was = self.records()
        file = self.saved()
        self.wiped()
        got = self.open_file(file)
        self.assertEqual((got["id"], got["name"], got["here"], got["stay"]), ("c", "The Drowned Bell", False, []))
        want = {k: was[k] for k in [*world("c", "", "a"), ("characters", "kim")]}
        want["characters", "kim"] = {k: v for k, v in want["characters", "kim"].items() if k != "ownerId"}
        want["npcs", "everywhere"] = {**was["npcs", "everywhere"], "campaignId": "c"}
        want["maps", "map-c"] = {**want["maps", "map-c"], "campaignId": "c"}
        want["maps", "a-old"] = {**want["maps", "a-old"], "campaignId": "c"}
        want["scenes", "a-talk"] = {**want["scenes", "a-talk"], "state": "ready"}
        self.assertEqual(self.records(), want)
        self.assertEqual(sorted(e["id"] for e in self.story()), ["e1", "e4", "e6"])
        # And a file of what came back is the same file.
        again = self.saved()
        for one in (file, again):
            for rows in one["records"].values():
                rows.sort(key=lambda r: r["id"])
                for r in rows:
                    r.pop("updatedAt", None), r.pop("rev", None)
            one["events"].sort(key=lambda e: e["id"])
        file["records"]["scenes"][0]["state"] = "ready"
        for r in (*file["records"]["maps"], *file["records"]["npcs"]):
            r["campaignId"] = "c"
        self.assertEqual((again["records"], again["events"]), (file["records"], file["events"]))

    def test_a_browser_without_a_server_opens_it_too(self):
        got = self.node("""const text = JSON.stringify(await f.makeCampaignFile(db, 'c', '1')); const mine = new MemoryAdapter();
          const plan = await f.planOpen(mine, f.readCampaignFile(text)); const c = await f.openCampaignFile(mine, plan);
          const back = await f.makeCampaignFile(mine, c.id, '1'); say({ n: f.ownIn(back).length, lines: back.events.length });""")
        self.assertEqual(got, {"n": len(world("c", "", "a")) + 1, "lines": 3})

    def test_where_it_is_already_it_is_a_copy_or_nothing(self):
        file = self.saved()
        was, log = self.records(), self.story()
        got = self.open_file(file)
        self.assertIn("here already", got["error"])
        self.assertEqual((self.records(), self.story()), (was, log), "nothing happens unless the DM says so")
        got = self.open_file(file, copy=True)
        now = self.records()
        self.assertEqual({k: now[k] for k in was}, was, "all that was here is as it was")
        self.assertEqual(self.story()[-len(log):] if len(self.story()) < len(log) else [e for e in self.story() if e.get("campaignId") != got["id"]], log)
        new = {k: v for k, v in now.items() if k not in was}
        cid = got["id"]
        self.assertNotEqual(cid, "c")
        self.assertEqual(got["name"], "The Drowned Bell (copy)")
        self.assertEqual(len(new), len(world("c", "", "a")) + 1)
        for (kind, rid), rec in new.items():
            self.assertEqual(rec["id"], rid)
            if kind in ending.BY_FIELD:
                self.assertEqual(rec["campaignId"], cid)
        self.assertEqual({k for k, _ in new}, {k for k, _ in world("c", "", "a")} | {"characters"})
        # What pointed at one another still does, inside the copy.
        camp = new["campaigns", cid]
        self.assertIn(("maps", camp["mapId"]), new)
        orla = next(rid for k, rid in new if k == "npcs")
        page = next(r for (k, _), r in new.items() if k == "pages" and r["name"] == "The Bell Tower")
        self.assertEqual(page["parts"][0]["text"], f"[Orla](people/{orla}) rings.")
        self.assertEqual(next(r for (k, _), r in new.items() if k == "maps" and r.get("pins"))["pins"][0]["pageId"], page["id"])
        kim = next(r for (k, _), r in new.items() if k == "characters")
        self.assertEqual((kim["campaignId"], kim["making"]["campaignId"], kim["name"]), (cid, cid, "Kim Ironhand (copy)"))
        lines = [e for e in self.story() if e.get("campaignId") == cid]
        self.assertEqual((len(lines), [e["characterId"] for e in lines if e.get("characterId")]), (3, [kim["id"]]))
        # The two are two: one is deleted, and the other has lost nothing.
        for do in ("away", "back"):
            self.assertEqual(self.act(do, cid).status, 200)
        self.ready(cid)
        self.assertEqual(self.act("delete", cid, name="The Drowned Bell (copy)").status, 200)
        now = self.records()
        self.assertEqual({k: now[k] for k in was}, was)

    def test_a_copy_keeps_what_was_filled_left_out_and_drafted(self):
        """What is open on a page goes by an id made of the page's, and a copy has pages with other ids."""
        got = self.node("""
          const s = await import(given.app + '/core/screen.js');
          let page = { id: 'a-mill', campaignId: 'c', kind: 'lore', name: 'The Mill', parts: [
            { id: 'p1', who: 'dm', text: 'A DC 15 Dexterity (Stealth) check gets you past [Orla](people/a-orla). The [sluice](pages/a-page) is locked. A DC 12 Wisdom (Survival) check finds the ford.' },
            { id: 'p2', who: 'dm', as: 'read', text: 'The wheel turns slowly.' }] };
          page = s.putNoticed(page, [{ kind: 'hole-who', text: 'Nobody says who [Orla](people/a-orla) works for.' }, { kind: 'hole-door', text: 'The hatch leads nowhere.' }]);
          page = s.keepNoticed(page, page.noticed[0].id);
          const [one, two, three, ...rest] = s.openGaps(page);
          page = s.keepLine(page, { ...one, text: 'It works, and somebody hears it.' });
          page = s.keepLine(page, { id: 'own-1', tab: 'out', when: 'it rains', text: 'The ford is gone.' });
          page = s.skipGap(page, two.id);
          page = s.keepLine(page, { ...rest.at(-1), text: 'She works for the Ropewalk.' });
          page = s.putDrafts(page, [{ id: three.id, text: 'They come out a day late.' }]);
          await db.add('pages', page);
          const made = await open(JSON.stringify(await f.makeCampaignFile(db, 'c', '1')), { copy: true });
          const copy = (await db.list('pages')).find((p) => p.campaignId === made.id && p.name === 'The Mill');
          const tell = (p) => { const n = (id) => s.gapsOf(p).findIndex((g) => g.id === id);
            return { open: s.openGaps(p).map((g) => [g.kind, n(g.id)]), lines: s.linesOf(p).map((l) => [n(l.id), l.text]), skip: p.run.skip.map(n), drafts: s.draftsOf(p).map((d) => [n(d.id), d.text]),
              // Read for holes again, it finds the same ones and not two more.
              holes: s.putNoticed(p, p.noticed).noticed.map((x) => Boolean(x.kept)) }; };
          say({ ids: [page.id, copy.id], was: tell(page), copy: tell(copy), run: Object.keys(copy.run).sort(), none: (await db.list('pages')).filter((p) => p.name !== 'The Mill' && 'run' in p).length });""")
        self.assertNotEqual(*got["ids"])
        self.assertEqual(got["copy"], got["was"])
        self.assertEqual((got["was"]["lines"][1][0], got["was"]["holes"], got["none"]), (-1, [True, False], 0))
        self.assertNotIn(-1, got["was"]["skip"] + [n for n, _ in got["was"]["drafts"]])

    def test_an_older_app_refuses_a_backup_it_would_hand_to_a_phone(self):
        """All before 3.18 read up to 6, and send a player each field of a campaign or a fight that they do not know."""
        camp = {"id": "x", "name": "Salt", "regions": [{"id": "r", "name": "March"}], "voice": None, "life": {}, "filed": [], "time": 700}
        fight = {"id": "current", "combatants": [{"id": "f1", "name": "Gull"}], "near": {}, "odds": {"rows": {}, "sheets": []}}
        new = {"voice": {"passages": [{"id": "z", "text": "The bell rang."}]}, "life": {"fates": [{"name": "Orla", "words": "She sold it.", "shown": False}]}, "filed": [{"book": "k", "id": "h", "as": "lore"}],
               "fromWorlds": {"w": {"name": "Hidden Town"}}, "timeBack": {"id": "x", "clocks": []}, "regions": [{"id": "r", "name": "March", "heldBy": "ropewalk"}]}
        fights = {"near": {"f1": ["f2"]}, "odds": {"rows": {"f1": 0}, "sheets": [{"hit 5 1 0": {"p": .5}}]}, "combatants": [{"id": "f1", "name": "Gull", "dmNote": "It is a spy."}]}
        cases = [{"campaigns": [camp], "encounters": [fight]}, *({"campaigns": [{**camp, k: v}]} for k, v in new.items()), *({"encounters": [{**fight, k: v}]} for k, v in fights.items())]
        got = self.node("""
          const t = await import(given.app + '/core/transfer.js');
          say(await Promise.all(given.cases.map(async (records) => { const file = await t.makeBackup({ list: async (kind) => records[kind] || [], queryEvents: async () => [] });
            return [file.version, t.readFile(JSON.stringify(file)).error ?? null]; })));""", cases=cases)
        self.assertEqual(got[0], [1, None], "with none of it an older app may have it")
        self.assertEqual(got[1:], [[7, None]] * (len(new) + len(fights)))
        # And each of these is really kept from a player here.
        kim = {"role": "player", "characterIds": ["kim"]}
        for key in new:
            self.assertNotIn(json.dumps(new[key])[1:-1], json.dumps(table.redact_campaign({**camp, **new}, kim)))

    def test_deleted_and_out_of_its_file_again(self):
        was = self.records()
        self.act("away")
        file = self.saved()
        self.act("filed", mark=self.held().body["mark"])
        # Wes was in it when the file was made, and is in another one by then.
        file["records"]["characters"].append({**self.disk("characters", "kim"), "id": "wes", "name": "Wes Nowhere", "making": None, "campaignId": "c"})
        self.sandbox.write_record("characters", "wes", {**self.disk("characters", "wes"), "campaignId": "d"})
        self.assertEqual(self.act("delete", name="The Drowned Bell").status, 200)
        self.assertEqual(self.put("/api/characters/kim?changed=name", {"id": "kim", "name": "Kim the Elder"}).status, 200)
        got = self.open_file(file)
        self.assertEqual((got.get("id"), got.get("stay")), ("c", ["kim", "wes"]), got)
        now = self.records()
        self.assertEqual((now["characters", "kim"]["campaignId"], now["characters", "kim"]["making"]), ("c", was["characters", "kim"]["making"]), "the hero is back in it")
        self.assertEqual(now["characters", "wes"]["campaignId"], "d", "nobody is taken out of another one")
        self.assertEqual(now["npcs", "everywhere"], was["npcs", "everywhere"], "who is in every campaign is so still")
        self.assertEqual(now["characters", "kim"]["name"], "Kim the Elder", "the hero went on without it")
        self.assertEqual({k: now[k] for k in world("d", "", "b")}, {k: was[k] for k in world("d", "", "b")})
        self.assertEqual(self.held().body["records"].sort(), sorted(map(list, world("c", "", "a"))).sort())
        self.assertNotIn("putAwayAt", now["campaigns", "c"].get("life", {}), "it can be changed")

    def test_what_lies_there_under_an_id_of_the_file_stays(self):
        file = self.saved()
        self.wiped()
        stray = {("npcs", "a-orla"): {"id": "a-orla", "name": "Another Orla", "campaignId": "d"}, ("chests", "c"): {"id": "c", "items": ["old"]},
                 ("campaigns", "d"): {"id": "d", "name": "Ash on the Water"}}
        for (kind, rid), rec in stray.items():
            self.sandbox.write_record(kind, rid, rec)
        got = self.open_file(file)
        self.assertNotIn("error", got)
        now = self.records()
        self.assertEqual({k: now[k] for k in stray}, stray)
        self.assertNotEqual(got["id"], "c", "the old chest is not its chest")
        self.assertEqual(now["chests", got["id"]]["currency"], {"gp": 3})
        orla = next(rid for (k, rid), r in now.items() if k == "npcs" and r["name"] == "Orla Venn")
        self.assertIn(f"people/{orla})", now["pages", "a-page"]["parts"][0]["text"])

    def test_a_break_while_it_is_opened_leaves_nothing(self):
        file = self.saved()
        self.wiped()
        self.sandbox.write_record("campaigns", "d", {"id": "d", "name": "Ash on the Water"})
        was = self.records()
        for at in (3, 9):
            got = self.node("""let n = 0; const store2 = new Proxy({}, { get: (_, k) => (k === 'add' ? async (...a) => { n += 1; if (n === given.at) throw new Error('the disk is full'); return db.add(...a); } : typeof db[k] === 'function' ? db[k].bind(db) : db[k]) });
              const plan = await f.planOpen(store2, f.readCampaignFile(given.text)); say(await f.openCampaignFile(store2, plan).catch((err) => ({ error: err.message })));""", text=json.dumps(file), at=at)
            self.assertEqual(got["error"], "The campaign was not opened: the disk is full. Nothing was changed.")
            self.assertEqual(self.records(), was)
        self.assertEqual(self.story(), [])

    BREAKS = """const real = db; const store2 = new Proxy({}, { get: (_, k) => given.breaks[k] ? (...a) => (given.breaks[k] === 'after' ? real[k](...a).then(() => { throw new Error('the connection broke'); }) : (a[0] === given.only || !given.only) ? Promise.reject(new Error('the connection broke')) : real[k](...a)) : typeof db[k] === 'function' ? db[k].bind(db) : db[k] });
      const plan = await f.planOpen(store2, f.readCampaignFile(given.text)); say(await f.openCampaignFile(store2, plan).catch((err) => ({ error: err.message })));"""

    def test_a_break_after_the_story_is_said_and_can_be_cleared_away(self):
        """Lines cannot be taken out one by one. So the campaign stays as well, or they would be of none for good."""
        file = json.dumps(self.saved())
        for how in ({"put": "yes"}, {"restoreEvents": "after"}):
            self.wiped()
            got = self.node(self.BREAKS, text=file, breaks=how, only="campaigns" if "put" in how else None)
            self.assertNotIn("Nothing was changed", got["error"])
            self.assertIn('Its name says "(being opened)". Put it away and delete it', got["error"])
            name = self.disk("campaigns", "c")["name"]
            self.assertEqual((name, len(self.story())), ("The Drowned Bell (being opened)", 3))
            self.ready()
            self.assertEqual(self.act("delete", name=name).status, 200)
            self.assertEqual(self.story(), [])
            self.assertEqual({k for k, _ in self.records()}, {"characters"})

    def test_a_break_before_the_story_puts_the_hero_back_out(self):
        file = json.dumps(self.saved())
        self.ready()
        self.assertEqual(self.act("delete", name="The Drowned Bell").status, 200)
        was, log = self.records(), self.story()
        got = self.node(self.BREAKS, text=file, breaks={"restoreEvents": "yes"}, only=None)
        self.assertEqual(got["error"], "The campaign was not opened: the connection broke. Nothing was changed.")
        self.assertEqual((self.records(), self.story()), (was, log))

    def test_people_of_no_campaign_come_along(self):
        """The app shows them in every campaign, so one that goes elsewhere would miss them."""
        self.sandbox.write_record("npcs", "left", {"id": "left", "name": "Left Behind", "campaignId": "long-gone"})
        self.assertEqual(self.held().body["counts"]["npcs"], 1, "they are not deleted with it")
        file = self.saved()
        self.assertEqual({r["id"]: r["campaignId"] for r in file["records"]["npcs"]}, {"a-orla": "c", "everywhere": None, "left": None})
        # Here they are already, so a copy has them as it is. Another by that id is somebody else.
        n = len(list((self.sandbox.data / "npcs").glob("*.json")))
        got = self.open_file(file, copy=True)
        self.assertEqual(len(list((self.sandbox.data / "npcs").glob("*.json"))), n + 1, got)
        self.wiped()
        self.sandbox.write_record("campaigns", "d", {"id": "d", "name": "Ash on the Water"})
        self.sandbox.write_record("npcs", "everywhere", {"id": "everywhere", "name": "Another Tam", "campaignId": "d"})
        self.open_file(file)
        got = {r["name"]: r["campaignId"] for (k, _), r in self.records().items() if k == "npcs"}
        self.assertEqual(got, {"Another Tam": "d", "Orla Venn": "c", "Tam of the Road": "c", "Left Behind": "c"})

    def test_a_file_from_outside_is_not_trusted(self):
        file = self.saved()
        was, log = self.records(), self.story()
        def broken(change):
            one = json.loads(json.dumps(file))
            change(one)
            return one
        def first(kind, **more):
            return lambda x: x["records"][kind][0].update(more)
        deep = []
        for _ in range(100):
            deep = [deep]
        wrong = {
            "a path for an id": first("npcs", id="../../etc/passwd"),
            "html for an id": first("npcs", id="<img src=x onerror=alert(1)>"),
            "an id that is a list": first("npcs", id=["x"]),
            "html for a pointer": first("pages", regionId='"><script>'),
            "of another campaign": first("npcs", campaignId="d"),
            "of no campaign": first("pages", campaignId=None),
            "a chest of another": first("chests", id="d"),
            "a hero of another": first("characters", campaignId="d"),
            "a hero that is none": first("characters", classes="all"),
            "a line of another": lambda x: x["events"][0].update(campaignId="d"),
            "a line that is none": lambda x: x["events"].append("e"),
            "a kind there is not": lambda x: x["records"].update({"profiles": [{"id": "p", "token": "x"}]}),
            "a list that is none": lambda x: x["records"].update({"npcs": {"id": "x"}}),
            "two campaigns": lambda x: x["records"]["campaigns"].append({"id": "d", "name": "Mine"}),
            "no campaign": lambda x: x["records"].pop("campaigns"),
            "the same twice": lambda x: x["records"]["npcs"].append(x["records"]["npcs"][0]),
            "nested without end": first("npcs", notes=deep),
            "words where a list is": first("pages", parts="all of them"),
            "a name that is a list": first("campaigns", name=["x"]),
            "too much of it": lambda x: x["records"].update({"npcs": [{"id": f"n{i}", "campaignId": "c"} for i in range(20001)]}),
            "of a newer one": lambda x: x.update(version=99),
            "of another kind": lambda x: x.update(format="something"),
            "everything": lambda x: x.update(format="toon-anvil-backup"),
        }
        for why, change in wrong.items():
            with self.subTest(why):
                for copy in (False, True):
                    got = self.open_file(broken(change), copy=copy)
                    self.assertIn("error", got)
                    self.assertNotIn("here already", got["error"])
        for text in ("", "{", "null", "[]", "7", '{"format":"toon-anvil-campaign","version":1}'):
            self.assertIn("error", self.open_file(text), text)
        self.assertEqual((self.records(), self.story()), (was, log))

    def test_what_a_file_says_of_itself_does_not_count(self):
        file = self.saved()
        camp = file["records"]["campaigns"][0]
        camp.update(active=True, life={"finishedAt": "x", "putAwayAt": "x", "fileAt": "x", "fileMark": "x", "kept": True})
        file["records"]["characters"][0]["ownerId"] = "p-somebody"
        file["records"]["maps"][0]["image"] = "https://tracker.invalid/x.png"
        file["records"]["pages"][0]["toString"] = "x"
        text = json.dumps(file).replace('"toString": "x"', '"__proto__": {"shown": true}')
        self.wiped()
        got = self.open_file(text)
        self.assertEqual(got["web"], 1)
        camp = self.disk("campaigns", "c")
        self.assertEqual((camp["active"], camp["life"]), (False, {"finishedAt": "x", "kept": True}))
        everything = b"".join(self.files().values())
        for word in (b"p-somebody", b"tracker.invalid", b"__proto__"):
            self.assertNotIn(word, everything)

    def test_a_player_opens_none(self):
        file = self.saved()
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        was = self.records()
        got = self.node("localStorage.setItem('toonanvil.token', given.token); await initDb({ prefer: 'server' }); say(await open(given.text, { copy: true }));", token=kim["token"], text=json.dumps(file))
        self.assertIn("error", got)
        self.assertEqual({k: v for k, v in self.records().items() if k[0] != "profiles"}, {k: v for k, v in was.items() if k[0] != "profiles"})

GO = "[data-keep='life:go']"
NAME = "The Drowned Bell"


class Boards(Bell):
    """The two boards of the end, in the DM's window, beside a second campaign."""

    def setUp(self):
        super().setUp()
        self.keep("campaigns", {**CAMPAIGN, "factions": [{"id": "rope", "name": "The Ropewalk", "public": True, "standing": -2}]})
        for i in range(12):
            self.keep("npcs", {"id": f"n{i}", "name": f"Fisher {i}", "campaignId": "c", "shown": i == 0, **({"firstMet": "x"} if i == 0 else {})})
        self.keep("campaigns", {"id": "d", "name": "Ash on the Water", "day": 3, "active": False, "regions": [], "factions": []})
        self.keep("npcs", {"id": "ash", "name": "Ash Warden", "campaignId": "d", "shown": True, "firstMet": "x"})
        with (self.sandbox.data / "events.jsonl").open("a", encoding="utf-8") as f:
            for i, kind in enumerate(("session_start", "encounter_end", "deed_awarded")):
                f.write(json.dumps({"id": f"s{i}", "ts": f"2026-01-01T20:0{i}:00Z", "type": kind, "cat": "session", "v": 2, "campaignId": "c", "sessionId": "s-1", "characterId": "kim" if i else None,
                                    "payload": {"deed": "first_blood", "title": "First blood", "tier": "easy"} if kind == "deed_awarded" else {}}) + "\n")

    def life(self, **life):
        self.keep("campaigns", {**self.disk("campaigns", "c"), "life": life})

    def desk(self, token=None):
        page = self.open("dm-screen", role="dm", token=token)
        page.set_viewport_size({"width": 1366, "height": 768})
        page.wait_for_selector("#life:not([data-waits]) .life-go")
        return page

    def says(self, page, words):
        self.until(page, "(w) => document.querySelector('.life-next').textContent.includes(w)", words)

    def camp(self):
        return self.disk("campaigns", "c").get("life") or {}

    def menu(self, page, words):
        page.click(".life-camp")
        page.locator(".life-list button").filter(has_text=re.compile(f"^{re.escape(words)}$")).first.click()

    def away(self):
        self.assertEqual(self.post("/api/campaign", {"do": "away", "id": "c"}).status, 200)

    def test_the_five_in_order_from_play_to_the_shelf(self):
        page = self.desk()
        self.says(page, "begin session 2")
        page.click(".life-steps button:text-is('Wind down')")
        page.wait_for_selector(".board-wind :text('Is The Drowned Bell finished?')")
        self.assertEqual(self.camp(), {}, "looking is not saying so")
        page.click("[data-keep='end:not-yet']")
        page.wait_for_selector(".board-wind", state="detached")
        self.menu(page, "Wind it down")
        page.click("[data-keep='end:finish']")
        page.wait_for_selector(".board-wind .end-list")
        self.assertTrue(self.camp()["finishedAt"])
        self.until(page, "() => [...document.querySelectorAll('.board-wind .stat')].map((t) => t.querySelector('.v').textContent).join() === '1,12,1,1'")
        self.assertIn("Session 1, day 12.", page.inner_text(".board-wind .checks"))
        self.says(page, "write what became of them")
        # Those who mattered stand first, the others are folded, and nobody is of another campaign.
        names = page.locator(".board-wind .end-who strong").all_inner_texts()
        self.assertEqual(set(names[:2]), {"The Ropewalk", "Fisher 0"})
        self.assertEqual(len(page.locator(".board-wind .end-who strong").all_text_contents()), 14)
        self.assertNotIn("Ash Warden", page.text_content(".board-wind"))
        # The row's button goes to the field that is meant.
        page.click(GO)
        self.until(page, "() => document.activeElement?.closest('[data-end-part]')?.dataset.endPart === 'fates'")
        fate = page.locator("[data-fate='people/n0']")
        self.assertTrue(fate.locator("input").is_disabled(), "there is nothing to show yet")
        self.assertIn("their hero as they are now", page.inner_text(".board-wind .checks"), "no copy of the hero is kept")
        fate.locator("textarea").fill("He keeps the light.")
        page.keyboard.press("Tab")
        self.came(lambda: self.camp().get("fates"), [{"to": {"kind": "people", "id": "n0"}, "name": "Fisher 0", "words": "He keeps the light.", "shown": False}])
        self.until(page, "() => !document.querySelector(\"[data-fate='people/n0'] input\").disabled")
        page.locator("[data-fate='people/n0'] input").check()
        self.came(lambda: self.camp()["fates"][0]["shown"], True)
        self.says(page, "write the last word")
        page.fill("[data-keep='end:word']", "The bell is still.")
        page.keyboard.press("Tab")
        self.came(lambda: self.camp().get("lastWord"), "The bell is still.")
        self.says(page, "give the players what they keep")
        page.click("[data-keep='end:kept']")
        self.came(lambda: self.camp().get("kept"), True)
        self.says(page, "save a file of this campaign")
        with page.expect_download() as got:
            page.click(GO)
        file = json.loads(Path(got.value.path()).read_text(encoding="utf-8"))
        self.assertEqual((got.value.suggested_filename[:27], file["name"]), ("the-drowned-bell-campaign-2", NAME))
        self.assertNotIn("Ash", json.dumps(file))
        self.says(page, "Put the campaign away")
        self.assertTrue(self.camp()["fileAt"])
        page.click(GO)
        page.wait_for_selector(".board-away")
        self.assertTrue(self.camp()["putAwayAt"])
        self.assertEqual(page.inner_text(".life-steps [aria-current='step']"), "Put away")
        self.assertEqual(page.crashed, [])

    def test_each_can_be_left_out_and_play_on_puts_it_back(self):
        self.life(finishedAt="x", lastWord="It rang.")
        page = self.desk()
        page.wait_for_selector(".board-wind .checks")
        self.assertEqual(page.locator("[data-keep='end:skip:word']").count(), 0, "it is written already")
        for i, one in enumerate(("fates", "kept", "file")):
            page.click(f"[data-keep='end:skip:{one}']")
            self.came(lambda n=i: len(self.camp().get("skip") or []), i + 1)
            page.wait_for_selector(f"[data-keep='end:skip:{one}']", state="detached")
        self.says(page, "Put the campaign away")
        page.click("[data-keep='end:play-on']")
        page.wait_for_selector(".board-wind", state="detached")
        self.says(page, "begin session 2")
        self.assertEqual({k: v for k, v in self.camp().items() if k != "skip"}, {"lastWord": "It rang."})
        self.assertEqual(page.crashed, [])

    def met(self, **more):
        """Everybody was met, so there are more to write about than stand in front."""
        for i in range(12):
            self.keep("npcs", {**self.disk("npcs", f"n{i}"), "firstMet": "x", **more})
        self.life(finishedAt="x")
        page = self.desk()
        page.wait_for_selector(".board-wind .end-list")
        return page

    ORDER = "() => [...document.querySelectorAll('.end-who')].map((x) => x.dataset.fate)"

    def test_nothing_moves_while_the_dm_writes(self):
        page = self.met()
        was = page.evaluate(self.ORDER)
        self.assertEqual(len(was), 14)
        sixth = was[5]
        field = page.locator(f"[data-fate='{sixth}'] textarea")
        page.evaluate("(k) => document.querySelector(`[data-fate='${k}']`).scrollIntoView({ block: 'center' })", sixth)
        at = "(k) => Math.round(document.querySelector(`[data-fate='${k}']`).getBoundingClientRect().top)"
        top = page.evaluate(at, sixth)
        field.fill("Went home.")
        page.keyboard.press("Tab")
        self.came(lambda: len(self.camp().get("fates") or []), 1)
        self.until(page, "(k) => document.querySelector(`[data-fate='${k}'] textarea`).defaultValue === 'Went home.'", sixth)
        self.assertEqual(page.evaluate(self.ORDER), was)
        self.assertLessEqual(abs(page.evaluate(at, sixth) - top), 4)
        # One in the fold stays there, and the fold says that there is something in it.
        page.evaluate("() => { document.querySelector(\"[data-keep='scr:fold:end-more']\").open = true; }")
        page.fill(f"[data-fate='{was[-1]}'] textarea", "Sailed.")
        page.keyboard.press("Tab")
        self.shows(page, "6 more, 1 with a line", ".board-wind")
        self.assertEqual(page.evaluate(self.ORDER), was)
        self.assertEqual(page.crashed, [])

    def test_a_tick_is_not_lost_when_the_screen_is_drawn_under_the_mouse(self):
        page = self.met()
        row = "[data-fate='people/n4']"
        page.evaluate("(r) => document.querySelector(r).scrollIntoView({ block: 'center' })", row)
        page.click(f"{row} textarea")
        page.keyboard.type("She stays.")

        def onto(part):
            page.locator(f"{row} .talk-tick {part}").wait_for()
            page.evaluate("() => new Promise((done) => { requestAnimationFrame(() => requestAnimationFrame(done)); })")
            box = page.locator(f"{row} .talk-tick {part}").bounding_box()
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)

        def shown():
            return [(f["words"], f["shown"]) for f in self.camp().get("fates") or []]
        # On the box itself, then on the words beside it.
        for part, width, want in (("input", 900, True), ("span", 1500, False)):
            onto(part)
            page.mouse.down()
            page.evaluate("(r) => { window.was = document.querySelector(`${r} input`); }", row)
            page.set_viewport_size({"width": width, "height": 800})         # another kind of window is drawn anew
            self.until(page, "() => !window.was.isConnected")
            onto(part)
            page.mouse.up()
            self.came(shown, [("She stays.", want)])
            page.wait_for_timeout(300)
            self.assertEqual(shown(), [("She stays.", want)], "once, and not twice")
        self.assertEqual(page.crashed, [])

    def test_a_line_and_its_tick_in_one_go(self):
        page = self.met()
        for n, held in (("n4", 0), ("n1", 400)):            # a quick hand, and one slower than the save
            page.evaluate("(k) => document.querySelector(`[data-fate='people/${k}']`).scrollIntoView({ block: 'center' })", n)
            page.click(f"[data-fate='people/{n}'] textarea")
            page.keyboard.type("She stays.")
            box = page.locator(f"[data-fate='people/{n}'] .talk-tick input").bounding_box()
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            page.mouse.down()
            page.wait_for_timeout(held)
            page.mouse.up()
            self.came(lambda n=n: [(f["words"], f["shown"]) for f in self.camp().get("fates") or [] if f["to"]["id"] == n], [("She stays.", True)])
            self.until(page, "(k) => document.querySelector(`[data-fate='people/${k}'] input`).checked", n)
        # Leaving the field afterwards saves no other words, and takes no tick away.
        page.fill("[data-keep='end:word']", "Still.")
        page.keyboard.press("Tab")
        self.came(lambda: self.camp().get("lastWord"), "Still.")
        self.assertEqual([f["shown"] for f in self.camp()["fates"]], [True, True])
        self.assertEqual(page.crashed, [])

    def test_people_of_no_campaign_have_an_end_too(self):
        page = self.met(campaignId=None)
        self.assertEqual(len(page.evaluate(self.ORDER)), 14)
        self.away()
        self.shows(page, "12 NPCs of no campaign", ".board-away")

    def test_a_picture_on_the_web_is_said_before_the_file_is_there(self):
        """That file is what lets the campaign be deleted."""
        self.keep("maps", {"id": "far", "campaignId": "c", "name": "The Far Shore", "image": "https://pictures.invalid/x.png", "pins": []})
        self.away()
        page = self.desk()
        self.menu(page, NAME)
        page.click("[data-keep='end:file']")
        self.shows(page, "The Far Shore", ".sheet-backdrop")
        page.get_by_role("button", name="Not yet").click()
        page.wait_for_selector(".sheet-backdrop", state="detached")
        self.assertNotIn("fileAt", self.camp())
        page.click("[data-keep='end:file']")
        with page.expect_download():
            page.get_by_role("button", name="Save the file all the same").click()
        page.wait_for_selector("[data-keep='end:name']")
        self.assertEqual(page.crashed, [])

    def test_an_open_table_is_closed_first(self):
        self.life(finishedAt="x")
        got = self.post("/api/table/open", {"name": "DM", "campaignId": "c", "campaignName": NAME}).body
        self.post("/api/table/start", {}, token=got["token"])
        page = self.desk(token=got["token"])
        self.says(page, "the table is still open")
        page.click(".life-steps button:has-text('Wind down')")
        self.shows(page, "The table is open.", ".board-wind")
        page.click("[data-keep='end:close']")
        self.says(page, "write down how it went")
        self.shows(page, "its recap is not written", ".board-wind")
        self.assertIsNone(self.get("/api/table").body.get("code"))
        self.assertEqual(page.crashed, [])

    def test_two_windows_and_one_word(self):
        """One puts it away, the other hears why nothing is saved any more, and both see the way back."""
        self.life(finishedAt="x")
        one, two = self.desk(), self.desk()
        two.wait_for_selector(".board-wind .end-list")
        # The second has words in a field while the first puts it away.
        two.fill("[data-keep='end:word']", "Written too late.")
        one.click("[data-keep='end:away']")
        one.wait_for_selector(".board-away")
        two.keyboard.press("Tab")
        self.told(two, "The Drowned Bell is put away. Take it out again to change it.")
        self.assertNotIn("lastWord", self.camp())
        # It stays open there, to be read, and the words that came too late are not lost.
        two.wait_for_selector(".board-away")
        self.shows(two, "Written too late.", ".board-away")
        for tab in ("Combat", "Out of combat", "Talk", "Campaign", "Main"):
            self.tab(two, tab)
            self.shows(two, "is put away. You can read it, and nothing in it can be changed.", ".desk-notices")
        self.assertFalse(self.disk("campaigns", "c")["active"])
        two.click("[data-keep='away:back']")
        two.wait_for_selector(".away-notice", state="detached")
        self.came(lambda: (self.camp(), self.disk("campaigns", "c")["active"], self.disk("campaigns", "d")["active"]), ({}, True, False))
        one.wait_for_selector(".board-away", state="detached")
        self.says(one, "begin session 2")
        self.assertEqual((one.crashed, two.crashed), ([], []))

    def test_it_is_out_of_the_lists_and_starts_no_session(self):
        self.away()
        page = self.desk()
        self.until(page, "() => document.querySelector('.life-camp').textContent === 'Ash on the Water'")
        for mode in ("lobby", "dm-deck"):
            page.evaluate("(m) => { location.hash = m; }", mode)
            page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
            self.shows(page, "Ash on the Water", "main")
            self.assertNotIn(NAME, page.inner_text("main"))
        page.evaluate("() => { location.hash = 'dm-screen/main'; }")
        page.wait_for_selector("main [data-rendered='dm-screen'] button:visible")
        self.menu(page, NAME)
        page.wait_for_selector(".board-away")
        page.evaluate("async () => { await (await import('/modes/lobby/begin.js')).startSession('screen'); }")
        self.told(page, "is put away. Take it out again, or go to another campaign first.")
        self.assertFalse(self.get("/api/table").body.get("open"))

    def test_one_that_is_put_away_is_read_scene_by_scene(self):
        self.away()
        page = self.desk()
        self.menu(page, NAME)
        page.wait_for_selector(".board-away")
        was = self.disk("campaigns", "c")
        # The side offers what can be done, and not a session that would be refused.
        self.assertEqual(page.locator("[data-keep='scr:start']").count(), 0)
        self.assertEqual(page.inner_text(".desk-tonight button"), "Take it out again")
        at = lambda: page.input_value("[data-keep='scr:scene']")      # noqa: E731
        first = at()
        page.click("#modes [data-place='campaign']")
        page.wait_for_selector(".heights-host:not([aria-busy]) .heights")
        page.click("[data-keep='height:place']")
        page.wait_for_selector(".heights-way [aria-current]:text-is('The Bell Tower')")
        page.select_option("[data-keep='scr:scene']", label="The Salt Cellar")
        page.wait_for_selector(".heights-way [aria-current]:text-is('The Salt Cellar')")
        second = at()
        self.assertNotEqual(first, second)
        page.click("#modes [data-place='combat']")
        page.wait_for_selector(".scr-body[aria-label='Combat']")
        self.assertEqual(at(), second)
        page.evaluate("() => document.activeElement.blur()")
        page.keyboard.press("]")
        self.until(page, "(was) => document.querySelector(\"[data-keep='scr:scene']\").value !== was", second)
        page.keyboard.press("[")
        self.until(page, "(id) => document.querySelector(\"[data-keep='scr:scene']\").value === id", second)
        # News from elsewhere does not turn the page back.
        page.evaluate("async () => (await import('/core/live.js')).wake('campaigns')")
        page.wait_for_timeout(500)
        self.assertEqual(at(), second)
        self.assertEqual(self.disk("campaigns", "c"), was, "nothing was saved")
        self.assertFalse(page.evaluate("() => window.said.some((w) => w.includes('is put away.'))"))
        page.click("#modes [data-place='main']")
        page.click("[data-keep='scr:back']")
        page.wait_for_selector("[data-keep='scr:start']")
        self.assertNotIn("putAwayAt", self.camp())
        self.assertEqual(page.crashed, [])

    def test_deleted_for_good_after_a_file_and_the_name(self):
        self.away()
        page = self.desk()
        self.menu(page, NAME)
        page.wait_for_selector(".board-away")
        self.shows(page, "Save a file of it first.", ".board-away")
        self.assertTrue(page.locator("[data-keep='end:delete']").count() == 0 or page.locator("[data-keep='end:delete']").is_disabled())
        with page.expect_download():
            page.click("[data-keep='end:file']")
        page.wait_for_selector("[data-keep='end:name']")
        box = page.inner_text(".board-away")
        self.assertRegex(box, r"What goes: the campaign, 13 NPCs, 5 pages, 1 shop, and 3 Story entries\.")
        self.assertIn("What stays:", box)
        delete = page.locator("[data-keep='end:delete']")
        for typed, off in (("", True), ("the drowned bell", True), ("Ash on the Water", True), (NAME, False)):
            page.fill("[data-keep='end:name']", typed)
            self.assertEqual(delete.is_disabled(), off, typed)
        # Somebody at the server changes something of it meanwhile: the file is not whole any more.
        self.keep("npcs", {**self.disk("npcs", "n3"), "name": "Fisher the Third"})
        delete.click()
        self.told(page, "Something changed")
        self.assertTrue((self.sandbox.data / "campaigns" / "c.json").exists())
        with page.expect_download():
            page.click("[data-keep='end:file']")
        self.until(page, "() => document.querySelector(\"[data-keep='end:file']\") && window.said.filter((s) => s.startsWith('The file is')).length > 1")
        page.wait_for_selector("[data-keep='end:name']")
        page.fill("[data-keep='end:name']", NAME)
        page.click("[data-keep='end:delete']")
        self.until(page, "() => document.querySelector('.life-camp').textContent === 'Ash on the Water'")
        self.assertFalse((self.sandbox.data / "campaigns" / "c.json").exists())
        self.assertEqual([p.stem for p in (self.sandbox.data / "npcs").glob("*.json")], ["ash"])
        self.assertTrue((self.sandbox.data / "characters" / "kim.json").exists())
        self.assertEqual(page.crashed, [])

    def file_of(self, change=lambda x: None):
        got = {k: [json.loads(p.read_text(encoding="utf-8")) for p in (self.sandbox.data / k).glob("*.json")] for k in ("npcs", "pages", "shops")}
        file = {"format": "toon-anvil-campaign", "version": 1, "exportedAt": "2026-01-01T00:00:00Z",
                "records": {"campaigns": [self.disk("campaigns", "c")], **{k: [r for r in rows if r["campaignId"] == "c"] for k, rows in got.items()}}, "events": []}
        change(file)
        return file

    def choose(self, page, file):
        page.click(".life-camp")
        with page.expect_file_chooser() as chooser:
            page.click("[data-keep='life:open-file']")
        chooser.value.set_files({"name": "x.json", "mimeType": "application/json", "buffer": json.dumps(file).encode()})

    def test_a_file_that_is_here_is_a_copy_or_nothing_and_its_html_is_words(self):
        bad = "<img src=x onerror='window.owned=1'><script>window.owned=1</script>"

        def evil(file):
            camp = file["records"]["campaigns"][0]
            camp.update(name=f"Bell {bad}", life={"finishedAt": "x", "lastWord": bad, "fates": [{"to": {"kind": "people", "id": "n0"}, "name": bad, "words": bad, "shown": True}], "kept": True})
            camp["factions"][0]["name"] = bad
            for rows in ("npcs", "pages", "shops"):
                for r in file["records"][rows]:
                    r["name"] = bad
            file["records"]["pages"][0]["parts"][0]["text"] = f"{bad} [x](javascript:window.owned=1)"
        page = self.desk()
        # The page notes the voice of the book once, soon after it opened. That is no doing of the file.
        self.came(lambda: "voice" in self.disk("campaigns", "c"), True)
        was = {p: p.read_bytes() for p in self.sandbox.data.glob("*/*.json")}
        self.choose(page, self.file_of(evil))
        self.shows(page, "is here already", ".sheet-backdrop")
        page.get_by_role("button", name="Stop. Leave it as it is").click()
        page.wait_for_selector(".sheet-backdrop", state="detached")
        self.assertEqual({p: p.read_bytes() for p in self.sandbox.data.glob("*/*.json")}, was)
        self.choose(page, self.file_of(evil))
        page.get_by_role("button", name="Open it as a copy").click()
        self.until(page, "() => document.querySelector('.life-camp').textContent.startsWith('Bell <img')")
        self.assertEqual(len(list((self.sandbox.data / "campaigns").glob("*.json"))), 3)
        page.wait_for_selector(".board-wind .end-list")
        for tab in ("Combat", "Out of combat", "Talk", "Campaign", "Main"):
            self.tab(page, tab)
            page.wait_for_timeout(200)
        story = self.open("chronicle")
        story.set_viewport_size({"width": 1366, "height": 768})
        story.wait_for_selector("main .kept")
        self.shows(story, "window.owned=1", "main .kept")
        for one in (page, story):
            self.assertIsNone(one.evaluate("() => window.owned ?? null"))
            self.assertEqual(one.crashed, [])

    def test_a_damaged_file_is_told_and_nothing_happens(self):
        page = self.desk()
        n = len(list(self.sandbox.data.glob("*/*.json")))
        self.choose(page, self.file_of(lambda x: x["records"]["npcs"][0].update(id="../../x")))
        self.told(page, "That campaign file is damaged: an id in it is damaged. Nothing was changed.")
        self.choose(page, {"format": "toon-anvil-backup"})
        self.told(page, "That is a backup of everything")
        self.assertEqual(len(list(self.sandbox.data.glob("*/*.json"))), n)


from tests.test_fight_room import Room  # noqa: E402


class Kept(Room):
    """What a player keeps, on the phone and on a wide screen, asked by their own seat."""

    LIFE = {"finishedAt": "2026-01-01", "lastWord": "The bell is still.\n\nThe tide went out.", "kept": True,
            "fates": [{"to": {"kind": "people", "id": "n0"}, "name": "Orla Venn", "words": "She sings again.", "shown": True},
                      {"to": {"kind": "people", "id": "n1"}, "name": "The Tall Man", "words": "SECRET he was the bell.", "shown": False}]}

    def setUp(self):
        super().setUp()
        for rid, shown, words_ in (("r1", True, "We went down the stair."), ("r2", False, "SECRET recap")):
            self.keep("pages", {"id": rid, "kind": "recap", "campaignId": "c", "name": f"Night {rid}", "shown": shown, "day": 1, "createdAt": "2026-01-01T00:00:00Z", "parts": [{"id": "p", "who": "party", "text": words_}]})

    def life(self, life):
        now = self.disk("campaigns", "c")
        res = self.request("PUT", "/api/campaigns/c?changed=life", {"id": "c", "life": life}, token=self.dm)
        self.assertEqual(res.status, 200, res.body)
        return now

    def test_on_the_phone_it_comes_when_the_dm_gives_it_and_goes_when_not(self):
        page = self.phone("chronicle")
        page.wait_for_selector("main .frame")
        self.assertEqual(page.locator("[data-door='kept']").count(), 0)
        self.life({**self.LIFE, "kept": False})
        self.life(self.LIFE)
        page.wait_for_selector("[data-door='kept']")
        if page.locator(".handout").count():              # what was shown lately comes up by itself
            page.keyboard.press("Escape")
        page.click("[data-door='kept']")
        self.shows(page, "The bell is still.", "main .kept")
        text = page.text_content("main .kept")
        for words_ in ("The tide went out.", "Orla Venn", "She sings again.", "Kim Ironhand", "We went down the stair."):
            self.assertIn(words_, text)
        self.assertNotIn("SECRET", page.content())
        self.assertNotIn("The Tall Man", page.content())
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        self.life({**self.LIFE, "kept": False})
        page.wait_for_selector("main .kept", state="detached")
        self.assertEqual(page.crashed, [])

    def test_wide_it_stands_on_top_also_when_it_is_put_away(self):
        self.life(self.LIFE)
        self.post("/api/table/close", {}, token=self.dm)
        self.assertEqual(self.post("/api/campaign", {"do": "away", "id": "c"}).status, 200)
        got = self.post("/api/table/open", {"name": "DM"}).body
        kim = self.post("/api/table/join", {"code": got["code"], "name": "Kim"}).body["token"]
        page = self.open("chronicle", token=kim)
        page.set_viewport_size({"width": 1366, "height": 768})
        page.wait_for_selector("main .kept")
        self.assertIn("She sings again.", page.inner_text("main .kept"))
        self.assertNotIn("SECRET", page.content())
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
