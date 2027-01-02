"""What is free and needs no service: the screen kept awake, the folder for the
campaign's file, the map maker's file, and the note the DM speaks.

Each is tried against a stand-in: a whisper server of our own on 127.0.0.1, map
files made up here in both forms, and a folder inside the browser. All names are
invented.
"""
from __future__ import annotations

import base64
import gzip
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import threading
import unittest
import wave
from pathlib import Path
from unittest import mock

import serve
import tests.test_words as words
from tests._harness import LiveServer, table
from tests.test_screen import Bell
from tests.test_words import CAMPAIGN

serve.tools_on_path()
import spoken                                                    # noqa: E402

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
APP = Path(__file__).resolve().parent.parent / "app"
PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
SAID = "The tide mill is haunted."


# ---------------------------------------------------------------------------
# a whisper server of our own
# ---------------------------------------------------------------------------

class Whisper:
    """Answers as whisper.cpp's own server does. `name` is what it says it is in the head."""

    def __init__(self, name="whisper.cpp", say=SAID, status=200):
        self.got, self.asked, self.say, self.status = [], [], say, status
        it = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def version_string(self):
                return name

            def log_message(self, *_):
                pass

            def answer(self, body, status=200):
                raw = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                it.asked.append(self.path)
                self.answer({"status": "ok"})

            def do_POST(self):
                it.got.append((self.path, self.rfile.read(int(self.headers["Content-Length"]))))
                self.answer({"text": it.say}, it.status)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


def sound(seconds=1.0, rate=16000, voices=1):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(voices)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x01\x02" * int(seconds * rate * voices))
    return base64.b64encode(out.getvalue()).decode()


class Heard:
    """For a test that has a server of the app: whisper beside it."""

    def whisper(self, url=None, **kw):
        at = Whisper(**kw)
        self.addCleanup(at.stop)
        patch = mock.patch.dict(os.environ, {"WHISPER_URL": url or at.url})
        patch.start()
        self.addCleanup(patch.stop)
        spoken._kept.clear()
        self.addCleanup(spoken._kept.clear)
        return at


class WrittenDown(Heard, LiveServer):
    def test_the_words_come_back_and_the_sound_is_nowhere(self):
        at = self.whisper(say=" [BLANK_AUDIO] The tide mill\nis haunted. ")
        self.assertEqual(self.get("/api/spoken").body, {"found": True, "at": at.url, "elsewhere": False})
        out = self.post("/api/spoken", {"sound": sound()})
        self.assertEqual((out.status, out.body), (200, {"ok": True, "text": SAID}))
        (path, body), = at.got
        self.assertEqual(path, "/inference")
        self.assertIn(b'name="file"; filename="note.wav"', body)
        self.assertIn(b"RIFF", body)
        self.assertEqual([p for p in self.sandbox.data.rglob("*") if p.is_file() and (b"RIFF" in p.read_bytes() or b"tide mill" in p.read_bytes())], [])

    def test_another_program_on_that_port_hears_nothing(self):
        at = self.whisper(name="SomethingElse/1.0")
        self.assertFalse(self.get("/api/spoken").body["found"])
        self.assertEqual(self.post("/api/spoken", {"sound": sound()}).status, 503)
        self.assertEqual(at.got, [])

    def test_another_computer_is_never_asked(self):
        for url in ("http://192.0.2.7:8080", "https://whisper.example", "http://127.0.0.1.example:8080", "nonsense"):
            with self.subTest(url), mock.patch.object(spoken.connectors, "_open_here", side_effect=AssertionError("asked")):
                at = self.whisper(url=url)
                said = self.get("/api/spoken").body
                self.assertEqual((said["found"], said["elsewhere"]), (False, True))
                out = self.post("/api/spoken", {"sound": sound()})
                self.assertEqual(out.status, 503)
                self.assertIn("another computer", out.body["error"])
                self.assertEqual(at.got + at.asked, [])

    def test_what_is_no_note_is_refused_before_anybody_hears_it(self):
        at = self.whisper()
        for bad, status in ((None, 400), (7, 400), ("", 400), ("!!", 400), (base64.b64encode(b"MZ" * 900).decode(), 400), (sound(rate=8000), 400), (sound(voices=2), 400),
                            (sound(0.05), 400), (sound(122), 413)):
            self.assertEqual(self.post("/api/spoken", {"sound": bad}).status, status, str(bad)[:20])
        self.assertEqual(self.post("/api/spoken", raw=b"[]").status, 400)
        self.assertEqual(at.got, [])
        self.assertEqual(self.post("/api/spoken", {"sound": sound(120)}).status, 200)

    def test_no_words_and_a_program_that_fails_are_said_plainly(self):
        self.whisper(say="[BLANK_AUDIO] (wind blowing) \u266a")
        out = self.post("/api/spoken", {"sound": sound()})
        self.assertEqual(out.status, 422)
        self.assertIn("No words were heard", out.body["error"])
        self.whisper(status=500)
        out = self.post("/api/spoken", {"sound": sound()})
        self.assertEqual(out.status, 502)
        self.assertIn("say it again", out.body["error"])

    def test_players_are_refused_and_not_told(self):
        at = self.whisper()
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        for token, status in ((kim["token"], 403), (None, 401), ("no-such", 401)):
            self.assertEqual(self.get("/api/spoken", token=token).status, status)
            self.assertEqual(self.post("/api/spoken", {"sound": sound()}, token=token).status, status)
        self.assertEqual(at.got + at.asked, [])
        self.assertEqual(self.post("/api/spoken", {"sound": sound()}, token=dm["token"]).status, 200)


# ---------------------------------------------------------------------------
# map files, made up in both forms
# ---------------------------------------------------------------------------

def parts(**more):
    """Three states, four towns: Aldmark at war with Brinefell, whose vassal Corrow is."""
    states = [{"i": 0, "name": "Neutrals", "diplomacy": [["an old chronicle"]]},
              {"i": 1, "name": "Aldmark", "fullName": "Kingdom of Aldmark", "capital": 1, "area": 90, "pole": [200, 100], "diplomacy": ["x", "x", "Enemy", "Neutral"]},
              {"i": 2, "name": "Brinefell", "fullName": "Brinefell League", "capital": 2, "area": 60, "pole": [600, 300], "diplomacy": ["x", "Enemy", "x", "Suzerain"], "note": "<b>x</b>"},
              {"i": 3, "name": "Corrow", "fullName": "Duchy of Corrow", "capital": 3, "area": 30, "diplomacy": ["x", "Neutral", "Vassal", "x"]},
              {"i": 4, "name": "Goneland", "removed": True}]
    burgs = [0, {"i": 1, "name": "Hartwick", "x": 210, "y": 110, "state": 1, "population": 12.5, "capital": 1, "port": 0, "walls": 1, "citadel": 1},
             {"i": 2, "name": "Saltmere", "x": 610, "y": 310, "state": 2, "population": 8, "capital": 1, "port": 3, "temple": 1},
             {"i": 3, "name": "Corrowgate", "x": 400, "y": 200, "state": 3, "population": 3, "capital": 1},
             {"i": 4, "name": "Low Fen", "x": 100, "y": 50, "state": 1, "population": 0.5},
             {"i": 5, "name": "Oldruin", "removed": True}]
    return {"states": states, "burgs": burgs, **more}


def as_json(p=None, **info):
    p = p or parts()
    return json.dumps({"info": {"version": "1.108.0", "description": "Azgaar's Fantasy Map Generator output: azgaar.github.io/Fantasy-map-generator", "mapName": "Veld", "width": 800, "height": 400, "seed": "77", "mapId": 1234, **info},
                       "settings": {"populationRate": 1000, "urbanization": 1}, "pack": {**p, "provinces": [0]}})


def as_map(p=None, end="\r\n", header="1.108.0", svg="<svg>\n<script>alert(1)</script>\n</svg>"):
    p = p or parts()
    old = [""] * 26
    old[12], old[13], old[20] = "1000", "1", "Veld"
    rows = [f"{header}|File can be loaded in azgaar.github.io/Fantasy-Map-Generator|2026-1-1|77|800|400|1234", "|".join(old), "{}", "#111,#222|10,20|Marine,Hot desert,Grassland", "[]", svg,
            '{"spacing": 10}', "", "", "", "", "", "", "[]", json.dumps(p["states"]), json.dumps(p["burgs"]), "1,1,1,2,2", *[""] * 8, "1,1,1,2,2", *[""] * 6]
    return end.join(rows)


NODE = r"""
  import { readFileSync } from 'node:fs';
  const given = JSON.parse(readFileSync(0, 'utf8'));
  const kept = new Map();
  globalThis.localStorage = { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, String(v)), removeItem: (k) => kept.delete(k) };
  globalThis.sessionStorage = { getItem: () => null, setItem() {}, removeItem() {} };
  globalThis.document = { addEventListener() {}, createElement: () => ({}), querySelector: () => null };
  globalThis.addEventListener = () => {}; globalThis.window = globalThis; globalThis.location = new URL('http://127.0.0.1/?storage=memory');
  const w = await import(`${given.app}/core/world-file.js`);
  const { db, initDb } = await import(`${given.app}/core/db.js`);
  const say = (x) => process.stdout.write(`${JSON.stringify(x)}\n`, () => process.exit(0));
  const blob = (b64) => new Blob([Buffer.from(b64, 'base64')]);
  const read = (b64) => w.readWorldFile(blob(b64));
"""


@unittest.skipUnless(shutil.which("node"), "node is not here")
class AMapMakersFile(unittest.TestCase):
    maxDiff = None

    def node(self, body, files=(), **given):
        held = {"app": APP.as_uri(), "files": [base64.b64encode(f if isinstance(f, bytes) else f.encode()).decode() for f in files], **given}
        done = subprocess.run(["node", "--input-type=module", "-e", NODE + body], capture_output=True, encoding="utf-8", timeout=120, input=json.dumps(held))
        self.assertEqual(done.returncode, 0, done.stderr[-3000:])
        return json.loads(done.stdout.strip().splitlines()[-1])

    def read(self, *files):
        return self.node("const out = []; for (const f of given.files) out.push(await read(f)); say(out);", files)

    def test_both_forms_are_one_world(self):
        packed = gzip.compress(as_map().encode())
        plain, unix, zipped, full = self.read(as_map(), as_map(end="\n"), packed, as_json())
        self.assertNotIn("error", plain)
        for other in (unix, zipped):
            self.assertEqual(other, plain)
        a, b = plain["world"], full["world"]
        self.assertEqual({**b, "states": None}, {**a, "states": None})
        self.assertEqual((a["key"], a["name"], a["w"], a["h"]), ("azgaar-1234", "Veld", 800, 400))
        self.assertEqual([(s["name"], s["full"], s["terrain"]) for s in a["states"]], [("Aldmark", "Kingdom of Aldmark", "desert"), ("Brinefell", "Brinefell League", None), ("Corrow", "Duchy of Corrow", None)])
        self.assertEqual([(s["x"], s["y"]) for s in b["states"]], [(.25, .25), (.75, .75), (.5, .5)], "one that says no middle stands at its capital")
        self.assertEqual([(t["words"], t["a"], t["b"], t["way"], t["feeling"]) for t in a["ties"]], [("at war with", 1, 2, "both", -2), ("vassal of", 2, 3, "in", 0)])
        self.assertEqual([(t["name"], t["people"], t["capital"], t["port"]) for t in a["towns"]],
                         [("Hartwick", 12500, True, False), ("Saltmere", 8000, True, True), ("Corrowgate", 3000, True, False), ("Low Fen", 500, False, False)])

    def test_the_newer_settings_are_read_too(self):
        rows = as_map(header="1.164.0").split("\r\n")
        rows[1] = json.dumps({"lore": {"name": "Veld"}, "units": {"population": {"scale": 500, "urbanization": {"rate": 2}}}, "biomes": [{"name": "Marine"}, {"name": "Glacier"}, {"name": "Grassland"}]})
        rows[3] = ""
        got, = self.read("\r\n".join(rows))
        self.assertEqual((got["world"]["name"], got["world"]["towns"][0]["people"], got["world"]["states"][0]["terrain"]), ("Veld", 12500, "arctic"))

    def test_what_is_no_map_is_refused_in_words(self):
        cells = json.dumps({"info": {"description": "Azgaar's Fantasy Map Generator output"}, "cells": {}})
        bomb = gzip.compress(b"0" * (193 * 1024 * 1024))
        bad = self.read("", "hello", "{", "[]", "{}", '{"info":{},"pack":{"states":[]}}', cells, as_json(width=0), as_json(width="x"), gzip.compress(as_map().encode())[:300], bomb, "1.1|x\r\n" * 3, as_json({"states": [], "burgs": []}))
        for i, got in enumerate(bad):
            self.assertIn("error", got, i)
        self.assertIn("Full or Minimal", bad[6]["error"])
        self.assertIn("damaged", bad[9]["error"])
        self.assertIn("bigger than", bad[10]["error"])

    def told(self):
        """The three states with what a history needs of them: who they touch, and how many live there."""
        p = parts()
        for i, near, rural, urban in ((1, [0, 2], 40, 13), (2, [1, 1, 2, "x", -1, 99, 4, 3.5, None], 10, 8), (3, [], 1.5, 3)):
            p["states"][i].update(neighbors=near, rural=rural, urban=urban)
        return p

    def test_borders_people_and_harbours(self):
        one, two = self.read(as_json(self.told()), as_map(self.told()))
        for got in (one, two):
            self.assertEqual([(s["near"], s["people"], s["port"]) for s in got["world"]["states"]], [([2], 53000, False), ([1], 18000, True), ([], 4500, False)])

    def test_the_files_own_rates_count(self):
        rows = as_map(self.told()).split("\r\n")
        old = rows[1].split("|")
        old[12], old[13] = "500", "2"
        rows[1] = "|".join(old)
        got, = self.read("\r\n".join(rows))
        self.assertEqual(got["world"]["states"][0]["people"], 40 * 500 + 13 * 500 * 2)

    def test_what_a_file_does_not_say_or_says_wrongly_is_not_made_up(self):
        bad = self.told()
        for s, near in zip(bad["states"][1:4], ({"2": 1}, "2", [[2], {"i": 1}, 1e99])):
            s.update(neighbors=near, rural="many", urban=-4)
        flood = self.told()
        flood["states"][1].update(neighbors=list(range(5000)), rural=1e9, urban=1e9)
        plain, wrong, much = self.read(as_json(), as_json(bad), as_json(flood))
        for got in (plain, wrong):
            self.assertFalse(any("near" in s or "people" in s for s in got["world"]["states"]))
        first = much["world"]["states"][0]
        self.assertEqual((first["near"], first["people"]), ([2, 3], 10 ** 12))
        self.assertEqual(much["world"]["states"][2]["near"], [1], "a border has two sides, also where the file gives one")

    def test_a_harbour_among_the_towns_that_are_too_many_counts(self):
        p = self.told()
        p["burgs"] += [{"i": i, "name": f"T{i}", "x": 1, "y": 1, "state": 1, "population": 5} for i in range(6, 500)] + [{"i": 600, "name": "Cove", "x": 1, "y": 1, "state": 3, "population": .01, "port": 7}]
        got, = self.read(as_json(p))
        self.assertNotIn("Cove", [t["name"] for t in got["world"]["towns"]])
        self.assertEqual([s["port"] for s in got["world"]["states"]], [False, True, True])

    def test_it_is_kept_for_the_dm_and_an_older_campaign_gets_it_with_the_same_file(self):
        got = self.node("""
          await initDb({ prefer: 'memory' }); const worlds = []; for (const f of given.files) worlds.push((await read(f)).world);
          await db.put('campaigns', { id: 'c', name: 'Salt', regions: [], factions: [] });
          const want = { states: true, ties: false, towns: 'none', picture: null }; const out = [];
          for (const x of worlds) { await w.bringIn(await db.get('campaigns', 'c'), x, want, { pages: [] }); const c = await db.get('campaigns', 'c'); out.push({ regions: c.regions, made: c.fromWorlds['azgaar-1234'].made }); }
          const l = await import(`${given.app}/core/world-land.js`); const c = await db.get('campaigns', 'c'); out.push(l.landOf(c).land, c.regions.map((r) => r.id)); say(out);""", (as_json(), as_json(self.told())))
        before, after, land, ids = got
        self.assertNotIn("near", before["made"]["s1"])
        s1 = after["made"]["s1"]
        self.assertEqual((s1["near"], s1["people"], s1["port"], s1["id"]), (["s2"], 53000, False, before["made"]["s1"]["id"]))
        self.assertEqual(after["regions"], before["regions"], "nothing of it is written on a region, which a player reads")
        self.assertIn([*sorted(ids[:2]), "land"], land["touch"])

    def test_names_are_only_words_and_the_lists_have_an_end(self):
        p = parts()
        p["states"][1].update(name="<img src=x onerror=alert(1)>Ald[mark](people/x)", fullName="**Big**\u202e `x`\n# y", diplomacy=["x", "x", "constructor", "Enemy"], capital="__proto__")
        p["states"] += [{"i": i, "name": f"S{i}", "area": i} for i in range(5, 400)]
        p["burgs"] += [{"i": i, "name": "N" * 9000, "x": 1e99, "y": "a", "state": 1, "population": -5} for i in range(6, 900)] + [None, 7, "x", {"i": -1, "name": "q"}, {"i": 1, "name": "Twice"}]
        got, = self.read(as_json(p, mapId="../../x", mapName="<script>Veld</script>"))
        w = got["world"]
        text = json.dumps(w, ensure_ascii=False)
        self.assertNotRegex(text.replace('": {', "").replace("[", "", 0), r"<|onerror|\u202e|`|\*|#|\.\./")
        self.assertEqual((len(w["states"]), len(w["towns"]), w["left"]), (150, 400, {"states": 248, "towns": 498}))
        self.assertLessEqual(max(len(t["name"]) for t in w["towns"]), 80)
        self.assertEqual(w["key"], "azgaar-x")

    BRING = r"""
      await initDb({ prefer: 'memory' });
      const read1 = async (i) => { const got = await read(given.files[i]); if (got.error) throw new Error(got.error); return got.world; };
      const camp = { id: 'c', name: 'Bell', regions: [{ id: 'r1', name: 'Corrow', terrain: 'swamp', priceMod: 1.5, note: 'mine' }], factions: [], currentRegionId: 'r1', lore: [], clocks: [], ...(given.camp || {}) };
      await db.put('campaigns', camp);
      const pages = () => db.list('pages');
      const bring = async (i, want = {}) => { const { campaign, map } = await w.bringIn(await db.get('campaigns', 'c'), await read1(i), { states: true, ties: true, towns: 'all', picture: null, ...want }, { pages: await pages() }); return { campaign, map }; };
      const plain = async () => { const c = await db.get('campaigns', 'c'); return structuredClone({ regions: c.regions, factions: c.factions, pages: (await pages()).sort((a, b) => a.name.localeCompare(b.name)), maps: await db.list('maps'), made: c.fromWorlds }); };
      const picture = { image: 'data:image/png;base64,AAAA', w: 800, h: 400 };
    """

    def test_it_becomes_regions_holders_ties_towns_and_pins(self):
        got = self.node(self.BRING + "await bring(0, { picture }); say(await plain());", [as_json()])
        regions = {r["name"]: r for r in got["regions"]}
        factions = {f["id"]: f for f in got["factions"]}
        self.assertEqual(sorted(regions), ["Aldmark", "Brinefell", "Corrow"])
        self.assertEqual(factions[regions["Aldmark"]["heldBy"]]["name"], "Kingdom of Aldmark")
        self.assertEqual({k: regions["Corrow"][k] for k in ("id", "terrain", "priceMod", "note")}, {"id": "r1", "terrain": "swamp", "priceMod": 1.5, "note": "mine"}, "the DM's own region of that name is used")
        self.assertFalse(any(f["public"] for f in factions.values()))
        ties = [(f["name"], t["words"], t["way"], factions[t["to"]["id"]]["name"], t["shown"]) for f in factions.values() for t in f.get("ties", [])]
        self.assertEqual(ties, [("Kingdom of Aldmark", "at war with", "both", "Brinefell League", False), ("Brinefell League", "vassal of", "in", "Duchy of Corrow", False)])
        self.assertEqual([(p["name"], p["kind"], p["shown"], p["parts"][0]["who"]) for p in got["pages"]], [(n, "place", False, "dm") for n in ("Corrowgate", "Hartwick", "Low Fen", "Saltmere")])
        self.assertEqual(got["pages"][1]["parts"][0]["text"], "The capital of Kingdom of Aldmark. About 12500 people. It has a citadel and walls.")
        self.assertEqual(got["pages"][1]["regionId"], regions["Aldmark"]["id"])
        map_, = got["maps"]
        self.assertFalse(map_["shown"])
        self.assertEqual(sorted((p["label"], p["linkKind"], p["revealed"]) for p in map_["pins"]),
                         sorted([(n, "region", False) for n in regions] + [(p["name"], "page", False) for p in got["pages"]]))

    def test_dropped_twice_it_is_the_same_world(self):
        got = self.node(self.BRING + """await bring(0, { picture }); const one = await plain(); await bring(0, { picture }); const two = await plain();
          const bare = (x) => JSON.parse(JSON.stringify(x, (k, v) => (['updatedAt', 'at'].includes(k) ? undefined : v))); say([bare(one), bare(two)]);""", [as_json()])
        self.assertEqual(got[1], got[0])

    def test_the_file_moves_what_it_made_and_leaves_what_the_dm_did(self):
        p = parts()
        p["states"][1].update(name="Aldreach", fullName="Empire of Aldreach", diplomacy=["x", "x", "Ally", "Neutral"])
        p["states"][2]["diplomacy"] = ["x", "Ally", "x", "Neutral"]
        p["states"][3]["diplomacy"] = ["x", "Neutral", "Neutral", "x"]
        p["states"][3]["name"] = "Corrowe"
        p["burgs"][1].update(name="Hartwick Regis", population=20)
        p["burgs"][2].update(name="Saltmouth", x=620)
        got = self.node(self.BRING + """
          await bring(0, { picture });
          const c = await db.get('campaigns', 'c'); c.regions.find((r) => r.name === 'Brinefell').name = 'The Brine'; await db.put('campaigns', c);
          const all = await pages(); const salt = all.find((x) => x.name === 'Saltmere'); salt.name = 'Saltmere by the Sea'; salt.parts[0].text = 'My own words.'; await db.put('pages', salt);
          await db.del('pages', all.find((x) => x.name === 'Low Fen').id);
          const [map] = await db.list('maps'); map.pins.find((x) => x.label === 'Corrowgate').x = 0.9; map.pins = map.pins.filter((x) => x.label !== 'Brinefell'); await db.put('maps', map);
          await bring(1); say(await plain());""", [as_json(), as_json(p)])
        self.assertEqual(sorted(r["name"] for r in got["regions"]), ["Aldreach", "Corrow", "The Brine"])
        self.assertEqual(sorted(f["name"] for f in got["factions"]), ["Brinefell League", "Duchy of Corrow", "Empire of Aldreach"])
        self.assertEqual([t["words"] for f in got["factions"] for t in f.get("ties", [])], ["allied with"], "a pact that is over is over")
        self.assertEqual({p["name"]: p["parts"][0]["text"] for p in got["pages"]}, {
            "Corrowgate": "The capital of Duchy of Corrow. About 3000 people.", "Hartwick Regis": "The capital of Empire of Aldreach. About 20000 people. It has a citadel and walls.",
            "Saltmere by the Sea": "My own words."}, "and what was removed stays away")
        pins = {p["label"]: p for p in got["maps"][0]["pins"]}
        self.assertEqual(sorted(pins), ["Aldreach", "Corrow", "Corrowgate", "Hartwick Regis", "Low Fen", "Saltmere by the Sea"], "a pin the DM took off stays off, one they left stays, and each says what its region or page is called")
        self.assertEqual((pins["Corrowgate"]["x"], pins["Saltmere by the Sea"]["x"]), (.9, .775))

    def test_a_pin_is_called_what_the_dm_calls_it(self):
        got = self.node(self.BRING + """
          await bring(0, { picture });
          const c = await db.get('campaigns', 'c'); c.regions.find((r) => r.name === 'Brinefell').name = 'The Brine'; await db.put('campaigns', c);
          const salt = (await pages()).find((x) => x.name === 'Saltmere'); await db.put('pages', { ...salt, name: 'Saltmere by the Sea' });
          const [map] = await db.list('maps'); map.pins.find((x) => x.label === 'Hartwick').label = 'Start here'; await db.put('maps', map);
          const labels = async () => (await db.list('maps'))[0].pins.map((x) => x.label).sort();
          await bring(0, { picture }); const one = await labels(); await bring(0); say([one, await labels()]);""", [as_json()])
        want = ["Aldmark", "Corrow", "Corrowgate", "Low Fen", "Saltmere by the Sea", "Start here", "The Brine"]
        self.assertEqual(got, [want, want])

    def test_two_windows_at_once_make_one_map(self):
        got = self.node(self.BRING + "await Promise.all([bring(0, { picture }), bring(0, { picture })]); say(await plain());", [as_json()])
        self.assertEqual((len(got["regions"]), len(got["pages"]), len(got["maps"])), (3, 4, 1))
        self.assertEqual(got["made"]["azgaar-1234"]["map"], got["maps"][0]["id"])
        self.assertEqual(len(got["maps"][0]["pins"]), 7)

    def test_a_land_is_only_ever_a_land_the_app_knows(self):
        for biome in ("map", "constructor", "length", None, 1.5, -1, {"a": 1}, [1]):
            p = parts(cells=[{"biome": biome, "state": 1}] * 3 + [{"biome": 1, "state": 2}])
            whole = json.loads(as_json(p))
            whole["biomesData"] = {"name": ["Marine", "Hot desert"]}
            got, = self.read(json.dumps(whole))
            self.assertEqual([s["terrain"] for s in got["world"]["states"]], [None, "desert", None], biome)

    def test_two_states_of_one_name_are_two(self):
        p = parts()
        p["states"][2].update(name="Aldmark", fullName="Kingdom of Aldmark")
        got = self.node(self.BRING + "await bring(0); await bring(0); say(await plain());", [as_json(p)])
        self.assertEqual((len(got["regions"]), len(got["factions"])), (3, 3))
        self.assertEqual(len({r["id"] for r in got["regions"]}), 3)

    def test_the_names_of_the_files_in_the_folder(self):
        got = self.node("""const f = await import(`${given.app}/core/campaign-folder.js`); const c = { id: 'c1', name: 'The Drowned Bell!' }; const n = f.nameOf(c, new Date(2026, 0, 2, 3, 4, 5));
          say([n, f.writtenAt(c, n), f.writtenAt({ id: 'c2', name: c.name }, n), f.writtenAt({ ...c, name: 'Renamed' }, n), f.writtenAt(c, `x${n}.bak`), f.writtenAt(c, `../${n}`), f.nameOf({ id: 'c1', name: '\\u0416' }, new Date(0))]);""")
        self.assertRegex(got[0], r"^the-drowned-bell-[a-z0-9]{8}-campaign-2026-01-02-030405\.json$")
        self.assertEqual(got[1:6], ["2026-01-02-030405", None, "2026-01-02-030405", None, None])
        self.assertTrue(got[6].startswith("campaign-"))


class PlayersHearNothing(unittest.TestCase):
    def test_a_player_is_not_sent_what_the_file_was_made_into(self):
        camp = {**CAMPAIGN, "fromWorlds": {"azgaar-1": {"name": "Veld", "made": {"b1": {"id": "pg-secret"}}}}}
        self.assertNotIn("fromWorlds", table.redact_campaign(camp, {"role": "player", "characterIds": ["kim"]}))
        self.assertIn("fromWorlds", table.redact_campaign(camp, {"role": "dm"}))
        page = {"id": "p", "campaignId": "c", "kind": "place", "name": "Mill", "shown": True, "mapId": "map-secret", "parts": []}
        self.assertNotIn("mapId", table.redact_page(page, {"role": "player", "characterIds": ["kim"]}))


# ---------------------------------------------------------------------------
# in the browser
# ---------------------------------------------------------------------------

DROP = """(files) => { const data = new DataTransfer();
  for (const [name, type, b64] of files) data.items.add(new File([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], name, { type }));
  (document.querySelector('.desk-middle') || document.body).dispatchEvent(new DragEvent('drop', { dataTransfer: data, bubbles: true, cancelable: true })); }"""
b64 = lambda text: base64.b64encode(text.encode()).decode()                          # noqa: E731
SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="400"><script>window.top.hacked = 1; window.hacked = 1</script><rect width="800" height="400" fill="#8ab"/></svg>'

LOCK = """window.locks = []; Object.defineProperty(navigator, 'wakeLock', { configurable: true, value: window.noLock ? undefined : { request: async (kind) => {
  const l = new EventTarget(); l.kind = kind; l.on = true; l.release = async () => { l.on = false; l.dispatchEvent(new Event('release')); }; window.locks.push(l); return l; } } });"""
HELD = "() => window.locks.filter((l) => l.on).length"
FOLDER = """window.pickedTimes = 0; window.showDirectoryPicker = async () => { window.pickedTimes += 1; const root = await navigator.storage.getDirectory(); return root.getDirectoryHandle('My saves', { create: true }); };
  FileSystemHandle.prototype.queryPermission = async () => localStorage.getItem('leave') || 'granted';
  FileSystemHandle.prototype.requestPermission = async () => { window.askedLeave = (window.askedLeave || 0) + 1; const say = localStorage.getItem('answer') || 'granted'; if (say === 'granted') localStorage.setItem('leave', 'granted'); return say; };"""
FILES = """async () => { const root = await navigator.storage.getDirectory(); const at = await root.getDirectoryHandle('My saves', { create: true }); const out = {};
  for await (const [name, h] of at.entries()) out[name] = await (await h.getFile()).text(); return out; }"""
MIC = """window.micAsked = 0; window.tracks = []; navigator.mediaDevices.getUserMedia = async (ask) => { window.micAsked += 1; window.micAsk = ask; if (window.noMic) throw new DOMException('no', 'NotAllowedError');
  const ctx = new AudioContext(); await ctx.resume(); const o = ctx.createOscillator(); const to = ctx.createMediaStreamDestination(); o.connect(to); o.start(); window.tracks.push(...to.stream.getTracks()); return to.stream; };"""


class Desk(Heard, Bell):
    def start(self, *scripts, place="dm-screen", ready=None):
        page = self.page(role="dm", last="kim")
        page.set_viewport_size({"width": 1366, "height": 768})
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        for s in scripts:
            page.add_init_script(s)
        page.goto(f"{self.base}/#{place}")
        page.wait_for_selector(f"main [data-rendered='{place.split('/')[0]}'] button:visible")
        return page

    def other_opens(self, page):
        """Another window opens another campaign, and this one hears of it."""
        self.keep("campaigns", {**CAMPAIGN, "id": "c2", "name": "The Other One", "regions": []})
        page.evaluate("async () => { const { setActive } = await import('/core/campaign.js'); await setActive('c2'); (await import('/core/live.js')).wake('campaigns'); }")
        self.shows(page, "The Other One", "[data-keep='life:campaign']")

    def back_again(self, page):
        page.evaluate("async () => { const { setActive } = await import('/core/campaign.js'); await setActive('c'); (await import('/core/live.js')).wake('campaigns'); }")
        self.shows(page, "The Drowned Bell", "[data-keep='life:campaign']")

    def evening(self, page):
        page.click("[data-keep='scr:start']")
        page.wait_for_selector("[data-keep='scr:close']")


class TheScreenStaysAwake(Desk):
    def test_while_a_session_runs_and_not_after(self):
        page = self.start(LOCK)
        self.assertEqual(page.evaluate("() => window.locks.length"), 0, "nothing is played yet")
        self.evening(page)
        self.until(page, f"() => ({HELD})() === 1")
        # Out of sight the browser takes it back, and it is asked for when the page is seen again.
        see = """(yes) => { Object.defineProperty(document, 'hidden', { configurable: true, value: !yes }); document.dispatchEvent(new Event('visibilitychange')); }"""
        page.evaluate(see, False)
        self.until(page, f"() => ({HELD})() === 0")
        page.evaluate(see, True)
        self.until(page, f"() => ({HELD})() === 1")
        page.click("[data-keep='scr:close']")
        self.shows(page, "That was tonight", "main")
        self.until(page, f"() => ({HELD})() === 0")
        self.assertEqual(page.crashed, [])

    def test_the_switch(self):
        page = self.start(LOCK)
        self.evening(page)
        self.until(page, f"() => ({HELD})() === 1")
        page.evaluate("() => { location.hash = '#settings'; }")
        switch = page.locator("[data-act='awake']")
        self.assertEqual(switch.get_attribute("aria-checked"), "true")
        switch.click()
        self.until(page, f"() => ({HELD})() === 0")
        self.assertEqual(page.locator("[data-act='awake']").get_attribute("aria-checked"), "false")
        page.locator("[data-act='awake']").click()
        self.until(page, f"() => ({HELD})() === 1")
        self.assertEqual(page.crashed, [])

    def test_a_browser_without_it(self):
        other = self.start("window.noLock = true;", LOCK, place="settings")
        self.shows(other, "does not let the app keep the screen awake", "#evening")
        self.assertEqual(other.locator("[data-act='awake']").count(), 0)
        self.evening(self.start("window.noLock = true;", LOCK))
        self.assertEqual(other.crashed, [])

    def test_a_player_has_none_of_it(self):
        self.host()
        page = self.page(token=self.seat("Kim", "kim"), last="kim")
        page.add_init_script(LOCK)
        page.goto(f"{self.base}/#settings")
        page.wait_for_selector("main [data-rendered='settings'] button:visible")
        self.assertEqual(page.evaluate("() => window.locks.length"), 0)
        self.assertEqual(page.locator("#evening, [data-program]").count(), 0)


class AFolder(Desk):
    def files(self, page):
        return page.evaluate(FILES)

    def test_never_without_the_dm_having_picked_it(self):
        page = self.start(FOLDER)
        self.evening(page)
        page.click("[data-keep='scr:close']")
        self.shows(page, "That was tonight", "main")
        self.assertEqual((self.files(page), page.evaluate("() => window.pickedTimes")), ({}, 0))
        with page.expect_download() as got:
            page.click("[data-keep='ended:file']")
        self.assertRegex(got.value.suggested_filename, r"^the-drowned-bell-campaign-.*\.json$")
        self.assertEqual(page.crashed, [])

    def test_at_the_close_of_the_table_the_last_ten(self):
        page = self.start(FOLDER, place="settings")
        page.click("[data-act='folder:pick']")
        self.shows(page, "It goes into the folder My saves.", "#evening")
        # Eleven of ours, one the app did not write that is spelled like ours, and somebody's own.
        page.evaluate("""async () => { const f = await import('/core/campaign-folder.js'); const at = await f.folder(); const c = { id: 'c', name: 'The Drowned Bell' };
          for (let i = 1; i <= 11; i += 1) await f.writeThere(at, c, '{}', { now: new Date(2025, 0, i) });
          for (const name of [f.nameOf(c, new Date(2020, 0, 1)), 'my own notes.json']) { const h = await at.handle.getFileHandle(name, { create: true }); const w = await h.createWritable(); await w.write('mine'); await w.close(); } }""")
        page.evaluate("() => { location.hash = '#dm-screen/main'; }")
        page.wait_for_selector("[data-keep='scr:start']")
        self.evening(page)
        page.click("[data-keep='scr:close']")
        self.shows(page, "The campaign's file is saved in My saves", "[data-file-line]")
        files = self.files(page)
        ours = sorted(n for n, text in files.items() if text != "mine")
        self.assertEqual(len(ours), 10)
        self.assertFalse(any("2025-01-01" in n or "2025-01-02" in n for n in ours))
        self.assertEqual(sorted(re.sub(r"-[a-z0-9]{8}-campaign", "", n) for n, text in files.items() if text == "mine"), ["my own notes.json", "the-drowned-bell-2020-01-01-000000.json"])
        saved = json.loads(files[ours[-1]])
        self.assertEqual((saved["format"], saved["records"]["campaigns"][0]["name"]), ("toon-anvil-campaign", "The Drowned Bell"))
        self.assertIn(ours[-1], page.inner_text("[data-file-line]"))
        self.assertTrue(self.disk("campaigns", "c")["life"]["fileAt"], "it counts as a file of the campaign")
        self.assertEqual(page.evaluate("() => window.askedLeave || 0"), 0)
        self.assertEqual(page.crashed, [])

    def test_leave_is_asked_only_by_a_press_and_a_failure_is_said(self):
        page = self.start(FOLDER, place="settings")
        page.click("[data-act='folder:pick']")
        self.shows(page, "My saves", "#evening")
        page.evaluate("() => { localStorage.setItem('leave', 'prompt'); localStorage.setItem('answer', 'denied'); location.hash = '#dm-screen/main'; }")
        page.wait_for_selector("[data-keep='scr:start']")
        self.evening(page)
        page.click("[data-keep='scr:close']")
        self.shows(page, "is not saved yet", "[data-file-line]")
        self.assertEqual(page.inner_text("[data-keep='ended:folder']"), "Allow it and save")
        self.assertEqual((page.evaluate("() => window.askedLeave || 0"), self.files(page)), (0, {}))
        page.click("[data-keep='ended:folder']")
        self.shows(page, "did not let the app write", "[data-file-line]")
        # Now it may, and the disk is full: that is said, and nothing half done is left.
        page.evaluate("""() => { localStorage.setItem('answer', 'granted'); const own = FileSystemFileHandle.prototype.createWritable; window.mend = () => { FileSystemFileHandle.prototype.createWritable = own; };
          FileSystemFileHandle.prototype.createWritable = async () => { throw new DOMException('full', 'QuotaExceededError'); }; }""")
        page.click("[data-keep='ended:folder']")
        self.shows(page, "There is no room left on that disk", "[data-file-line]")
        self.assertEqual(self.files(page), {})
        self.assertEqual(page.inner_text("[data-keep='ended:folder']"), "Try again", "it had leave all the time")
        page.evaluate("() => window.mend()")
        page.click("[data-keep='ended:folder']")
        self.shows(page, "is saved in My saves", "[data-file-line]")
        self.assertEqual(len(self.files(page)), 1)
        self.assertEqual(page.crashed, [])

    def picked(self, *more):
        page = self.start(FOLDER, *more, place="settings")
        page.click("[data-act='folder:pick']")
        self.shows(page, "My saves", "#evening")
        return page

    def test_a_table_that_did_not_close_is_saved_as_it_is_at_the_real_close(self):
        page = self.picked()
        page.evaluate("() => { location.hash = '#dm-screen/main'; }")
        page.wait_for_selector("[data-keep='scr:start']")
        self.evening(page)
        page.route("**/api/table/close", lambda route: route.abort())
        with page.expect_event("requestfailed"):
            page.click("[data-keep='scr:close']")
        self.assertEqual(len(self.files(page)), 1)
        self.assertEqual(page.locator("[data-file-line]").count(), 0, "it is open yet")
        page.evaluate("async () => { const m = await import('/core/campaign.js'); const { db } = await import('/core/db.js'); await m.changeCampaign(await db.get('campaigns', 'c'), (c) => { c.regions.push(m.newRegion('Found Later')); }); }")
        page.unroute("**/api/table/close")
        page.click("[data-keep='scr:close']")
        self.shows(page, "is saved in My saves", "[data-file-line]")
        files = self.files(page)
        said = page.inner_text("[data-file-line]")
        name, = [n for n in files if n in said]
        self.assertIn("Found Later", files[name])
        self.assertEqual(page.crashed, [])

    def test_two_in_one_second_are_two_files(self):
        page = self.picked()
        page.evaluate("""async () => { const f = await import('/core/campaign-folder.js'); const at = await f.folder(); const now = new Date(2026, 0, 2, 3, 4, 59);
          for (const text of ['one', 'two']) await f.writeThere(at, { id: 'c', name: 'Bell' }, text, { now }); }""")
        self.assertEqual({n[-11:]: text for n, text in self.files(page).items()}, {"030459.json": "one", "030500.json": "two"})

    def test_what_was_said_not_to_be_saved_is_not_there(self):
        page = self.picked()
        said = page.evaluate("""async () => { const own = FileSystemFileHandle.prototype.createWritable; const gate = new Promise((go) => { window.goOn = go; });
          FileSystemFileHandle.prototype.createWritable = async function (...a) { const out = await own.apply(this, a); const close = out.close.bind(out);
            out.close = async () => { await gate; await close(); window.wrote = true; }; return out; };
          const { db } = await import('/core/db.js'); const m = await import('/modes/dm/campaign-acts.js');
          return m.saveInFolder(await db.get('campaigns', 'c'), { most: 3000 }); }""")
        self.assertFalse(said["ok"])
        self.assertIn("It took too long", said["words"])
        page.evaluate("() => window.goOn()")
        self.until(page, "() => window.wrote")
        self.came(lambda: self.files(page), {})
        self.assertFalse((self.disk("campaigns", "c").get("life") or {}).get("fileAt"), "and it does not count as a file")

    def test_slow_to_clear_away_the_old_ones_is_still_saved(self):
        page = self.picked()
        said = page.evaluate("""async () => { const f = await import('/core/campaign-folder.js'); const at = await f.folder();
          for (let i = 1; i <= 10; i += 1) await f.writeThere(at, { id: 'c', name: 'Bell' }, '{}', { now: new Date(2025, 0, i) });
          FileSystemDirectoryHandle.prototype.removeEntry = () => new Promise(() => {});
          const { db } = await import('/core/db.js'); const m = await import('/modes/dm/campaign-acts.js');
          return m.saveInFolder(await db.get('campaigns', 'c'), { most: 3000 }); }""")
        self.assertTrue(said["ok"], said)

    def test_where_the_browser_has_no_such_thing(self):
        page = self.start("delete window.showDirectoryPicker;", place="settings")
        self.shows(page, "This browser cannot write into a folder", "#evening")
        self.assertEqual(page.locator("[data-act^='folder:']").count(), 0)


class TheWorldDropped(Desk):
    def drop(self, page, *files):
        page.evaluate(DROP, list(files))

    def world(self, **kw):
        page = self.start(place="dm-screen/campaign/world", **kw)
        page.wait_for_selector(".heights-host button:visible")
        return page

    def world_kept(self):
        """All a dropped file could write on the campaign. The app keeps how the book is written there by itself."""
        return {k: v for k, v in self.disk("campaigns", "c").items() if k not in ("voice", "updatedAt")}

    def pages(self):
        return {p["name"]: p for p in (json.loads(f.read_text(encoding="utf-8")) for f in (self.sandbox.data / "pages").glob("*.json")) if p["kind"] == "place"}

    def test_a_look_first_then_written_and_a_script_in_the_picture_runs_nowhere(self):
        page = self.world()
        before = self.world_kept()
        self.drop(page, ("veld.map", "", b64(as_map())), ("veld.svg", "image/svg+xml", b64(SVG)))
        look = page.locator(".action-sheet")
        look.wait_for()
        text = look.inner_text()
        for words_ in ("Bring in Veld?", "3 regions", "2 wars and pacts", "Of 4 towns", "4 new"):
            self.assertIn(words_, text)
        self.assertNotIn("another shape", text)
        self.assertEqual((self.world_kept(), list((self.sandbox.data / "maps").glob("*.json"))), (before, []))
        look.get_by_role("button", name="Leave it").click()
        self.assertEqual(self.world_kept(), before)
        self.drop(page, ("veld.map", "", b64(as_map())), ("veld.svg", "image/svg+xml", b64(SVG)))
        page.locator("[data-want='towns']").select_option("capitals")
        page.click("[data-keep='world:go']")
        page.wait_for_selector(".world-map .region-card:has-text('Aldmark')")
        page.wait_for_selector(".world-map line.is-bad", state="attached")
        self.until(page, "() => document.querySelector('.world-map img')?.naturalWidth === 800")
        self.assertIsNone(page.evaluate("() => window.hacked ?? null"))
        self.assertEqual(sorted(self.pages()), ["Corrowgate", "Hartwick", "Saltmere"])
        # The same again: it knows them, and nothing is doubled.
        self.drop(page, ("veld.json", "application/json", b64(as_json())))
        self.shows(page, "3 here already", ".action-sheet")
        page.click("[data-keep='world:go']")
        self.came(lambda: sorted(self.pages()), ["Corrowgate", "Hartwick", "Low Fen", "Saltmere"])
        self.assertEqual(len(self.disk("campaigns", "c")["regions"]), 4)
        self.assertEqual(len(list((self.sandbox.data / "maps").glob("*.json"))), 1)
        self.assertEqual(page.crashed, [])

    def test_another_campaign_in_between_gets_nothing(self):
        for name, kind, body, press in (("veld.json", "application/json", b64(as_json()), "Bring it in"), ("veld.png", "image/png", PNG, "The world")):
            with self.subTest(name):
                page = self.world()
                self.drop(page, (name, kind, body))
                page.locator(".action-sheet").wait_for()
                self.other_opens(page)
                before = [self.disk("campaigns", c).get("regions") for c in ("c", "c2")]
                page.locator(".action-sheet").get_by_role("button", name=press, exact=True).click()
                self.shows(page, "Nothing was brought in", "#toast")
                self.assertEqual([self.disk("campaigns", c).get("regions") for c in ("c", "c2")], before)
                self.assertEqual((self.pages(), list((self.sandbox.data / "maps").glob("*.json"))), ({}, []))
                self.back_again(page)

    def test_the_picture_may_come_later_and_a_wrong_shape_is_said(self):
        page = self.world()
        self.drop(page, ("veld.json", "application/json", b64(as_json())))
        self.shows(page, "The pins need a picture", ".action-sheet")
        page.click("[data-keep='world:go']")
        self.came(lambda: len(self.disk("campaigns", "c")["regions"]), 4)
        page.wait_for_selector(".region-card:has-text('Aldmark')")
        self.until(page, "() => !document.querySelector('.action-sheet')")
        self.drop(page, ("veld.png", "image/png", PNG))
        page.get_by_role("button", name="The map of Veld, with its pins").click()
        page.wait_for_selector(".world-map .region-card:has-text('Brinefell')")
        map_, = (json.loads(f.read_text(encoding="utf-8")) for f in (self.sandbox.data / "maps").glob("*.json"))
        self.assertEqual((map_["shown"], len(map_["pins"])), (False, 7))
        self.drop(page, ("veld.map", "", b64(as_map())), ("veld.png", "image/png", PNG))
        self.shows(page, "another shape", ".action-sheet")
        page.click("[data-keep='world:go']")
        self.came(lambda: [json.loads(f.read_text(encoding="utf-8"))["w"] for f in (self.sandbox.data / "maps").glob("*.json")], [1])
        self.assertEqual(page.crashed, [])

    def test_a_picture_on_a_place_is_its_map(self):
        page = self.start(place="dm-screen/campaign/place/cellar")
        page.wait_for_selector("[data-keep='heights:place'], .heights")
        self.drop(page, ("vault.png", "image/png", PNG))
        page.wait_for_selector("[data-own-map]")
        at = self.disk("pages", "cellar")["mapId"]
        map_ = self.disk("maps", at)
        self.assertEqual((map_["campaignId"], map_["shown"]), ("c", False))
        page.click("[data-keep='place:map']")
        page.wait_for_selector(".map-frame")
        self.assertEqual(page.crashed, [])

    def test_what_is_neither_is_said_and_writes_nothing(self):
        page = self.world()
        before = self.world_kept()
        for name, kind, body, says in (("notes.map", "", b64("hello"), "not a map the app can read"), ("x.json", "application/json", b64('{"a":1}'), "not a map the app can read"),
                                       ("bad.png", "image/png", b64("nonsense"), "does not load as a picture"), ("x.exe", "", b64("MZ"), "Only a PDF")):
            self.drop(page, (name, kind, body))
            self.shows(page, says, "#toast")
        self.assertEqual(page.locator(".action-sheet").count(), 0)
        self.assertEqual((self.world_kept(), list((self.sandbox.data / "maps").glob("*.json"))), (before, []))


class ASpokenNote(Desk):
    HOLD = "[data-keep='spoken:hold']"

    def speak(self, page, seconds=900):
        page.locator(self.HOLD).hover()        # scrolls to it, and looks again when it was drawn anew meanwhile
        page.mouse.down()
        page.wait_for_selector(".spoken-mark")
        page.wait_for_timeout(seconds)
        page.mouse.up()

    def test_held_corrected_and_kept(self):
        at = self.whisper()
        page = self.start(MIC)
        page.wait_for_selector(self.HOLD)
        self.assertEqual(page.evaluate("() => window.micAsked"), 0)
        self.speak(page)
        draft = page.locator("[data-keep^='spoken:draft']")
        draft.wait_for()
        self.assertEqual((draft.input_value(), page.locator(".spoken-mark").count()), (SAID, 0))
        self.assertEqual(page.evaluate("() => window.tracks.map((t) => t.readyState)"), ["ended"], "the microphone is shut")
        body = at.got[0][1]
        with wave.open(io.BytesIO(body[body.index(b"RIFF"):])) as heard:
            self.assertEqual((heard.getnchannels(), heard.getframerate()), (1, 16000))
            self.assertGreater(heard.getnframes(), 3000)
            self.assertGreater(len(set(heard.readframes(3000))), 20, "and it is no silence")
        self.assertNotIn("tide mill", " ".join(p.read_text(encoding="utf-8", errors="replace") for p in self.sandbox.data.rglob("*.json*")))
        draft.fill("The tide mill is empty.")
        page.click("[data-keep='spoken:keep']")
        page.wait_for_selector("[data-keep='spoken:read']")
        note, = [p for p in (json.loads(f.read_text(encoding="utf-8")) for f in (self.sandbox.data / "pages").glob("*.json")) if p["name"].startswith("Notes of the evening")]
        self.assertEqual((note["shown"], [(p["text"], p["who"]) for p in note["parts"]]), (False, [("The tide mill is empty.", "dm")]))
        self.assertIsNone(table.redact_page(note, {"role": "player", "characterIds": ["kim"]}))
        page.click("[data-keep='spoken:read']")
        self.until(page, "() => [...document.querySelectorAll('main textarea, main input')].some((n) => n.value.includes('The tide mill is empty.')) || document.querySelector('main').innerText.includes('The tide mill is empty.')")
        self.assertEqual(page.crashed, [])

    def test_with_the_key_and_thrown_away(self):
        at = self.whisper()
        page = self.start(MIC)
        page.wait_for_selector(self.HOLD)
        page.locator("body").click(position={"x": 2, "y": 2})
        page.keyboard.down("v")
        page.wait_for_selector(".spoken-mark")
        page.keyboard.down("v")                       # as it repeats while it is held
        page.wait_for_timeout(700)
        page.keyboard.up("v")
        page.wait_for_selector("[data-keep^='spoken:draft']")
        self.assertEqual((page.evaluate("() => window.micAsked"), len(at.got)), (1, 1))
        # While somebody types it is a letter.
        page.locator("[data-keep^='spoken:draft']").press("End")
        page.keyboard.press("v")
        self.assertEqual((page.evaluate("() => window.micAsked"), page.locator("[data-keep^='spoken:draft']").input_value()), (1, SAID + "v"))
        page.click("[data-keep='spoken:drop']")
        self.until(page, "() => !document.querySelector(\"[data-keep^='spoken:draft']\")")
        self.assertFalse([f for f in (self.sandbox.data / "pages").glob("*.json") if "Notes of the evening" in f.read_text(encoding="utf-8")])
        self.assertEqual(page.crashed, [])

    def test_the_microphone_is_refused(self):
        at = self.whisper()
        page = self.start("window.noMic = true;", MIC)
        page.locator(self.HOLD).hover()
        page.mouse.down()
        self.shows(page, "The microphone was refused", ".desk-spoken")
        page.mouse.up()
        self.assertEqual((page.locator(".spoken-mark").count(), at.got), (0, []))

    def notes(self):
        return {p["campaignId"]: [x["text"] for x in p["parts"]] for p in (json.loads(f.read_text(encoding="utf-8")) for f in (self.sandbox.data / "pages").glob("*.json")) if p["name"].startswith("Notes of the evening")}

    def test_what_is_said_while_a_note_is_kept_is_not_lost(self):
        at = self.whisper()
        page = self.start(MIC)
        page.wait_for_selector(self.HOLD)
        self.speak(page)
        draft = page.locator("[data-keep^='spoken:draft']")
        draft.wait_for()
        held, waits = [], [True]
        page.route("**/api/pages/**", lambda route: held.append(route) if waits[0] and route.request.method == "PUT" else route.continue_())
        page.click("[data-keep='spoken:keep']")
        self.until(page, "() => document.querySelector(\"[data-keep^='spoken:draft']\").readOnly")
        at.say = "Ring it twice."
        self.speak(page)
        self.until(page, "(want) => document.querySelector(\"[data-keep^='spoken:draft']\").value === want", f"{SAID}\nRing it twice.")
        waits[0] = False
        for route in held:
            route.continue_()
        self.until(page, "() => document.querySelector(\"[data-keep^='spoken:draft']\")?.value === 'Ring it twice.'")
        self.assertEqual(self.notes(), {"c": [SAID]})
        page.click("[data-keep='spoken:keep']")
        self.came(self.notes, {"c": [SAID, "Ring it twice."]})
        self.until(page, "() => !document.querySelector(\"[data-keep^='spoken:draft']\")")
        self.assertEqual(page.crashed, [])

    def test_a_failure_is_said_with_the_side_folded(self):
        self.whisper(say="[BLANK_AUDIO]")
        page = self.start(MIC)
        page.wait_for_selector(self.HOLD)
        page.locator("body").click(position={"x": 2, "y": 2})
        page.keyboard.press("b")
        self.until(page, "() => !document.querySelector(\"[data-keep='spoken:hold']\")?.offsetParent")
        page.keyboard.down("v")
        page.wait_for_selector(".spoken-mark")
        page.wait_for_timeout(700)
        page.keyboard.up("v")
        self.shows(page, "No words were heard", "#toast")

    def test_a_note_belongs_to_the_campaign_it_was_begun_in(self):
        at = self.whisper()
        page = self.start(MIC)
        page.wait_for_selector(self.HOLD)
        page.locator("body").click(position={"x": 2, "y": 2})
        page.keyboard.down("v")
        page.wait_for_selector(".spoken-mark")
        self.other_opens(page)
        page.wait_for_timeout(700)
        page.keyboard.up("v")
        self.shows(page, "Your note waits in The Drowned Bell", "#toast")
        self.assertEqual(page.locator("[data-keep^='spoken:draft']").count(), 0)
        # One spoken here does not take the place of the one that waits there.
        at.say = "Of the other one."
        self.speak(page)
        self.until(page, "() => document.querySelector(\"[data-keep^='spoken:draft']\")?.value === 'Of the other one.'")
        self.back_again(page)
        self.until(page, "(want) => document.querySelector(\"[data-keep^='spoken:draft']\")?.value === want", SAID)
        page.click("[data-keep='spoken:keep']")
        self.came(self.notes, {"c": [SAID]})
        self.assertEqual(page.crashed, [])

    def test_two_minutes_is_the_most(self):
        self.whisper()
        # The clock of the two minutes is made short, and no other.
        page = self.start("const slow = window.setTimeout; window.setTimeout = (fn, ms, ...a) => slow(fn, ms === 120000 ? 3000 : ms, ...a);", MIC)
        page.locator(self.HOLD).hover()
        page.mouse.down()
        page.wait_for_selector(".spoken-mark")
        page.wait_for_selector("[data-keep^='spoken:draft']")
        self.assertEqual(page.evaluate("() => window.tracks.map((t) => t.readyState)"), ["ended"])
        page.mouse.up()

    def test_without_the_program_there_is_nothing_and_settings_says_how(self):
        self.whisper(name="other")
        page = self.start(MIC)
        self.assertEqual(page.locator(self.HOLD).count(), 0)
        page.evaluate("() => { location.hash = '#settings'; }")
        row = page.locator("[data-program='whisper.cpp']")
        row.wait_for()
        self.assertIn("Not found", row.inner_text())
        self.assertIn("Start its program whisper-server", row.inner_text())
        self.assertEqual(page.locator("[data-program]").count(), 3)
        self.whisper()
        page.click("[data-act='programs:look']")
        self.until(page, "() => /\\bFound\\b/.test(document.querySelector(\"[data-program='whisper.cpp']\").innerText)")
        self.assertEqual(page.crashed, [])

    def test_a_browsers_own_speech_recognition_is_never_used(self):
        for f in APP.rglob("*.js"):
            self.assertNotRegex(f.read_text(encoding="utf-8"), r"(?:new|window\.|webkit)\s*SpeechRecognition", f.name)


if __name__ == "__main__":
    unittest.main()
