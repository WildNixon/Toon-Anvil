"""A place for keys: they go in, they work, and they never come out again.

Every service is a stand-in on this computer. Its address is set in the module,
which is the one way there is: no request can point a key somewhere else. The
stand-in is rude on purpose, and says the key back whenever it refuses one.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
import re
import socket
import stat
import struct
import threading
import unittest
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from tests._harness import LiveServer, serve     # first: it puts tools/ on the path
import connectors
import spend
import tests.test_words as words

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

NAMES = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "openrouter": "OPENROUTER_API_KEY",
         "elevenlabs": "ELEVENLABS_API_KEY", "freesound": "FREESOUND_API_KEY",
         "retrodiffusion": "RETRODIFFUSION_API_KEY"}
# No word in them: a piece of a key is blotted out wherever it stands.
GOOD = {s: "k-" + hashlib.sha256(s.encode()).hexdigest()[:26] for s in NAMES}
WRONG = "Hj4Tn8Pb2Rc6Xk1Vd9QwZs3"
FAR = {"X-Test-Far": "1"}


def png(side=300):
    row = b"\0" + b"\x90\x60\x30" * side
    part = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0)) \
        + part(b"IDAT", zlib.compress(row * side)) + part(b"IEND", b"")


def wav(seconds=3):
    data = b"\x80" * (8000 * seconds)
    return b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 8000, 1, 8) \
        + b"data" + struct.pack("<I", len(data)) + data


def model(mid, name, i, o):
    return {"id": mid, "name": name, "pricing": {"prompt": i, "completion": o},
            "architecture": {"output_modalities": ["text"]}}


MODELS = [model("ink/quill-1", "Ink: Quill One", "0.000002", "0.00001"), model("ink/free:free", "Ink: Free", "0", "0"),
          model("ink/auto", "Ink: Whatever fits", "-1", "-1")] \
    + [model(f"mass/m-{n}", f"Mass: Number {n}", "0.000001", "0.000001") for n in range(300)]


class StandIn(BaseHTTPRequestHandler):
    """Every service at once, told apart by the first part of the path."""

    def log_message(self, *_):
        pass

    def key(self):
        h = self.headers
        return (h.get("x-api-key") or h.get("xi-api-key") or h.get("X-RD-Token") or (h.get("Authorization") or "").removeprefix("Bearer ")
                or (re.search(r"token=([^&]+)", self.path) or [None, ""])[1])

    def say(self, body, status=200, ctype="application/json"):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.answer({})

    def do_POST(self):
        self.answer(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

    def answer(self, body):
        who, _, path = self.path.lstrip("/").partition("/")
        path = path.partition("?")[0]
        box, key = self.server, self.key()
        box.asked.append((who, path, key, body))
        if who == "router" and path == "models":
            return self.say({"data": MODELS}) if box.lists else self.say({"error": {"code": 500}}, 500)
        if who == "router" and path == "images/models":
            return self.say({"data": [{"id": "paint/brush", "name": "Paint: Brush"}, {"id": "paint/odd", "name": "Paint: Odd"}]})
        if who == "router" and path.endswith("/endpoints"):
            unit = "image" if "brush" in path else "token"
            return self.say({"data": {"endpoints": [{"pricing": [{"billable": "output_image", "unit": unit, "cost_usd": 0.04}]}]}})
        if box.hangs:                        # takes it, and is never heard of again
            self.close_connection = True
            return None
        if box.gate:
            box.gate.wait(10)
        if box.instead:
            return self.say(*box.instead)
        if key != GOOD.get({"router": "openrouter"}.get(who, who)):
            return self.say({"error": {"code": 401, "message": f"Incorrect API key provided: {key}"}}, 401)
        if path == "messages":
            return self.say({"content": [{"type": "text", "text": box.text}], "usage": {"input_tokens": 100, "output_tokens": 200}})
        if path == "chat/completions":
            return self.say({"choices": [{"message": {"content": box.text}}],
                             "usage": {"prompt_tokens": 100, "completion_tokens": 200, "cost": 0.0123}})
        if path == "images":
            return self.say({"data": [{"b64_json": base64.b64encode(png()).decode(), "media_type": "image/png"}],
                             "usage": {"cost": 0.0456}})
        if path == "images/generations":
            return self.say({"data": [{"b64_json": base64.b64encode(png()).decode()}], "usage": {"input_tokens": 100, "output_tokens": 200}})
        if path == "inferences":
            return self.say({"status": "accepted", "task_id": "t-1"}, 202)
        if path == "inferences/tasks/t-1":
            box.looks = getattr(box, "looks", 0) + 1
            return self.say(box.task if box.looks > 1 else {"status": "queued"})
        if path == "inferences/credits":
            return self.say({"credits": 0, "balance": 7.5})
        if path == "key":
            return self.say({"data": {"label": f"{key[:6]}...{key[-4:]}", "limit": 5, "limit_remaining": 4.2, "usage": 0.8}})
        if path == "sound-generation":
            return self.say(wav(), 200, "audio/mpeg")
        if path == "search/text/":
            return self.say({"results": []})
        if who == "anthropic" and path == "models":
            return self.say({"data": [{"id": "claude-haiku-5-5", "display_name": "Claude Haiku 5.5"}]})
        if who == "openai" and path == "models":
            return self.say({"data": [{"id": i} for i in ("gpt-4o-mini", "gpt-6-luna", "gpt-image-2.5-flare", "whisper-1", "sora-9")]})
        self.say({"error": {"code": 404, "message": "no such thing"}}, 404)


class Kept:
    """The stand-in, no key from this computer's own environment, and an app nobody is far from unless said."""

    def setUp(self):
        super().setUp()
        self.box = ThreadingHTTPServer(("127.0.0.1", 0), StandIn)
        self.box.asked, self.box.text, self.box.instead, self.box.lists = [], "Rain on the quay.", None, True
        self.box.hangs, self.box.gate = False, None
        self.box.task = {"status": "succeeded", "result": {"base64_images": [base64.b64encode(png(64)).decode()], "balance_cost": 0.05, "model": "rd_lite"}}
        threading.Thread(target=self.box.serve_forever, kwargs={"poll_interval": .05}, daemon=True).start()
        self.addCleanup(self.box.server_close)
        self.addCleanup(self.box.shutdown)
        at = f"http://127.0.0.1:{self.box.server_address[1]}"
        for name, path in (("ANTHROPIC_URL", "anthropic"), ("OPENAI_URL", "openai"), ("OPENROUTER_URL", "router"),
                           ("ELEVENLABS_URL", "elevenlabs"), ("FREESOUND_URL", "freesound"), ("RETRO_URL", "retrodiffusion")):
            self.patch(mock.patch.object(connectors, name, f"{at}/{path}"))
        self.patch(mock.patch.object(connectors, "_reachable", lambda *_a, **_k: False))
        gone = {n: "" for n in (*NAMES.values(), connectors.CAP, "OPENAI_URL", "OPENAI_MODEL", "ANTHROPIC_MODEL")}
        self.patch(mock.patch.dict(os.environ, gone))
        self.patch(mock.patch.object(connectors, "RETRO_PAUSE", .01))
        connectors._lists.clear()
        local = serve.Handler._is_local
        self.patch(mock.patch.object(serve.Handler, "_is_local",
                                     lambda h: not h.headers.get("X-Test-Far") and local(h)))
        self.here = {"Origin": f"http://127.0.0.1:{self.port}"}

    def patch(self, p):
        p.start()
        self.addCleanup(p.stop)

    @property
    def file(self) -> Path:
        return connectors.SECRETS

    def on_disk(self):
        return json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}

    def keys(self, body, **kw):
        kw["headers"] = {**self.here, **kw.get("headers", {})}
        return self.post("/api/keys", body, **kw)

    def give(self, service, key=None):
        res = self.keys({"name": NAMES[service], "value": key or GOOD[service]})
        self.assertEqual((res.status, res.body), (200, {"ok": True}))

    def choose(self, job, service, mid=None):
        res = self.keys({"job": job, "service": service, "model": mid})
        self.assertEqual((res.status, res.body), (200, {"ok": True}))

    def terms(self, path, body, token=None):
        """What the page would show for this, and send along."""
        said = self.get("/api/providers", token=token).body
        job = body.get("capability")
        deal = said["tries"].get(body.get("provider") or ("freesound" if path.endswith("search") else "elevenlabs")) \
            if job in ("connector_test", "sound_test") else said["willDo"].get(job) or {}
        deal = deal.get({"/api/sfx/search": "find", "/api/sfx/generate": "make"}.get(path)) or deal
        return {k: deal[k] for k in ("service", "model", "cents")} if "service" in deal else None

    def buy(self, path, body):
        return self.post(path, {**body, "agreed": self.terms(path, body)})

    def ledger(self):
        return spend.rows()


class WhoMay(Kept, LiveServer):
    """Every road to somebody else's key is shut."""

    BODY = {"name": "OPENAI_API_KEY", "value": GOOD["openai"]}

    def refused(self, res, status=403):
        self.assertEqual(res.status, status, res.raw)
        self.assertNotIn(GOOD["openai"].encode(), res.raw)
        self.assertEqual(self.on_disk(), {})

    def test_this_computer_may(self):
        self.give("openai")
        self.assertEqual(self.on_disk(), {"OPENAI_API_KEY": GOOD["openai"]})
        for name in (f"localhost:{self.port}", f"127.0.0.1:{self.port}"):
            self.assertEqual(self.keys(self.BODY, headers={"Host": name, "Origin": f"http://{name}"}).status, 200)
        self.assertIs(self.get("/api/providers").body["keys"]["mayChange"], True)

    def test_another_website_may_not(self):
        port = self.port
        for origin in ("https://evil.example", "http://evil.example", "null", f"http://127.0.0.1:{port + 1}", f"http://localhost:{port}",
                       "chrome-extension://abcdefghijklmnop", f"https://127.0.0.1:{port}"):
            with self.subTest(origin):
                self.refused(self.keys(self.BODY, headers={"Origin": origin}))
        self.refused(self.post("/api/keys", self.BODY))           # says nothing of where it comes from
        self.refused(self.post("/api/keys", raw=json.dumps(self.BODY).encode(),
                               headers={"Origin": "http://evil.example", "Content-Type": "text/plain"}))

    def test_a_name_pointed_at_this_computer_may_not(self):
        for name in ("evil.example", "dm-laptop", "laptop.local", "router.lan", "x.localhost", "192.168.1.77"):
            with self.subTest(name):
                host = f"{name}:{self.port}"
                self.refused(self.keys(self.BODY, headers={"Host": host, "Origin": f"http://{host}"}))
                self.assertIsNot((self.get("/api/providers", headers={"Host": host}).body.get("keys") or {}).get("mayChange"), True)

    def test_a_phone_may_not_even_with_the_dms_token(self):
        self.refused(self.keys(self.BODY, headers=FAR))
        with mock.patch.object(serve, "SOLO_LAN", True):
            self.refused(self.keys(self.BODY, headers=FAR))
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        for token in (dm["token"], kim["token"], None):
            res = self.keys(self.BODY, headers=FAR, token=token)
            self.refused(res)
            self.assertEqual(res.body["error"], "Keys are added on the computer that runs Toon Anvil.")
            said = self.get("/api/providers", headers=FAR, token=token).body
            self.assertEqual(said["keys"], {"mayChange": False, "why": "Keys are added on the computer that runs Toon Anvil."})
            self.assertEqual("jobs" in said, token == dm["token"], "only the DM is told who does which job")
            self.assertEqual(self.get("/api/models?job=npc_voice&service=openrouter", headers=FAR, token=token).status, 403)

    def test_a_tunnel_on_this_computer_may_not(self):
        for name in serve.Handler.PASSED_ON:
            self.refused(self.keys(self.BODY, headers={name: "203.0.113.9"}))

    def test_at_a_table_only_the_dm_may(self):
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        for token in (None, "made-up", kim["token"]):
            self.refused(self.keys(self.BODY, token=token))
        self.assertEqual(self.keys(self.BODY, token=dm["token"]).status, 200)

    def test_looking_as_somebody_may_not(self):
        self.refused(self.post("/api/keys?as=kim", self.BODY, headers=self.here))
        self.sandbox.write_record("characters", "kim", {"id": "kim", "name": "Kim"})
        said = self.get("/api/providers?as=kim").body
        self.assertIs(said["keys"]["mayChange"], False)
        self.assertNotIn("jobs", said)

    def test_there_is_nothing_to_read(self):
        self.give("openai")
        self.assertEqual(self.get("/api/keys").status, 404)
        self.assertEqual(self.request("PUT", "/api/keys", self.BODY, headers=self.here).status, 404)
        self.assertEqual(self.delete("/api/keys", headers=self.here).status, 404)

    def test_no_request_can_send_a_key_elsewhere(self):
        for name in ("OPENAI_URL", "OLLAMA_URL", "SD_URL", "ANTHROPIC_URL", "OPENROUTER_URL", "TOON_ANVIL_JOBS", "PATH", None, 3, ["a"], {"a": 1}):
            res = self.keys({"name": name, "value": "http://evil.example/aaaaaaaaaaaaaaaa"})
            self.refused(res, 400)
        self.give("openai")
        res = self.buy("/api/llm", {"prompt": "x", "provider": "openai", "capability": "connector_test", "url": "http://evil.example", "base": "http://evil.example",
                                     "OPENAI_URL": "http://evil.example"})
        self.assertEqual(res.status, 200)
        self.assertEqual(self.box.asked[-1][0], "openai")

    def test_a_service_that_sends_us_elsewhere_is_not_followed(self):
        self.give("openai")
        other = ThreadingHTTPServer(("127.0.0.1", 0), StandIn)
        self.addCleanup(other.server_close)
        with mock.patch.object(StandIn, "answer", lambda h, _b: (h.send_response(302), h.send_header(
                "Location", f"http://127.0.0.1:{other.server_address[1]}/x"), h.send_header("Content-Length", "0"), h.end_headers())):
            self.assertEqual(self.buy("/api/llm", {"prompt": "x", "provider": "openai", "capability": "connector_test"}).status, 502)
        other.socket.settimeout(.2)
        with self.assertRaises((socket.timeout, TimeoutError)):
            other.socket.accept()


class TheFile(Kept, LiveServer):
    def test_the_rest_of_it_is_kept(self):
        self.file.write_text('\ufeff{"OLLAMA_MODEL": "llama", "mine": {"a": [1, "ü"]}, "OPENAI_API_KEY": "old"}', encoding="utf-8")
        self.give("openai")
        self.assertEqual(self.on_disk(), {"OLLAMA_MODEL": "llama", "mine": {"a": [1, "ü"]}, "OPENAI_API_KEY": GOOD["openai"]})
        self.assertEqual(self.keys({"name": "OPENAI_API_KEY", "remove": True}).status, 200)
        self.assertEqual(self.on_disk(), {"OLLAMA_MODEL": "llama", "mine": {"a": [1, "ü"]}})
        self.assertEqual([p.name for p in self.file.parent.iterdir() if "secrets" in p.name], ["secrets.json"])

    @unittest.skipIf(os.name == "nt", "Windows has no such rights")
    def test_only_its_owner_reads_it(self):
        self.file.write_text("{}", encoding="utf-8")
        self.file.chmod(0o644)
        self.give("openai")
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)

    def test_a_damaged_one_is_not_written_over(self):
        for bad in (b'{"OPENAI_API_KEY": "sk', b"[1]", b"", b"\xff\xfe{\0}\0"):
            self.file.write_bytes(bad)
            for body in ({"name": "OPENAI_API_KEY", "value": GOOD["openai"]}, {"name": "OPENAI_API_KEY", "remove": True},
                         {"job": "npc_voice", "service": None}):
                res = self.keys(body)
                self.assertEqual(res.status, 400)
                self.assertIn("damaged", res.body["error"])
            self.assertEqual(self.file.read_bytes(), bad)
            self.assertIs(self.get("/api/providers").body["secretsDamaged"], True)
        # The cap is in there as well, so nothing is bought meanwhile.
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": GOOD["openai"]}):
            self.assertIn("damaged", self.buy("/api/llm", {"prompt": "x", "capability": "npc_voice"}).body["error"])
        self.assertEqual(self.box.asked, [])

    def test_a_full_disk_says_so_and_keeps_the_old_one(self):
        self.give("openai")
        before = self.file.read_bytes()
        with mock.patch.object(connectors.os, "fsync", side_effect=OSError(28, "No space left on device")):
            res = self.keys({"name": "OPENAI_API_KEY", "value": WRONG})
        self.assertEqual(res.status, 500)
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual([p.name for p in self.file.parent.iterdir() if "secrets" in p.name], ["secrets.json"])

    def test_two_at_once_are_both_kept(self):
        jobs = [threading.Thread(target=self.give, args=(s,)) for s in NAMES]
        for t in jobs:
            t.start()
        for t in jobs:
            t.join()
        self.assertEqual(self.on_disk(), {NAMES[s]: GOOD[s] for s in NAMES})

    def test_what_is_not_a_key(self):
        for value, word in (("", "Nothing"), ("   ", "Nothing"), (None, "Nothing"), (5, "Nothing"), ("short", "short"),
                            ("a" * 401, "long"), ("aaaaaaaaaaaa\nbbbbbbbbbbbb", "one piece"), ("aaaaaaaaaaaa bbbbbbbbbbbb", "one piece"),
                            ('"' + "a" * 20 + '"', "quotes"), ("a" * 20 + "\u2026", "quotes"), ("a" * 20 + "\0", "quotes")):
            res = self.keys({"name": "OPENAI_API_KEY", "value": value})
            self.assertEqual(res.status, 400, repr(value))
            self.assertIn(word, res.body["error"])
            if isinstance(value, str) and value.strip() and value != "short":
                self.assertNotIn(value.strip()[:12], res.body["error"])
        self.assertEqual(self.on_disk(), {})
        self.give("openai", f"  {GOOD['openai']}\r\n")
        self.assertEqual(self.on_disk()["OPENAI_API_KEY"], GOOD["openai"])

    def test_one_from_outside_wins_and_stays(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": GOOD["openai"]}):
            self.assertEqual(self.get("/api/providers").body["providers"]["openai"]["keyState"], "outside")
            for body in ({"value": WRONG}, {"remove": True}):
                res = self.keys({"name": "OPENAI_API_KEY", **body})
                self.assertEqual(res.status, 400)
                self.assertIn("outside the app", res.body["error"])

    def test_the_cap(self):
        for bad in (0, -1, "5", True, None, 1e9, [5]):
            self.assertEqual(self.keys({"name": connectors.CAP, "value": bad}).status, 400, bad)
        self.assertEqual(self.post("/api/keys", raw=b'{"name": "TOON_ANVIL_BUDGET_CENTS", "value": NaN}', headers=self.here).status, 400)
        self.give("openrouter")
        self.choose("npc_voice", "openrouter", "ink/quill-1")
        self.assertEqual(self.keys({"name": connectors.CAP, "value": 1}).status, 200)
        self.assertEqual(self.get("/api/spend").body["budgetCents"], 1)
        ask = {"prompt": "x", "capability": "npc_voice"}
        self.assertEqual(self.buy("/api/llm", ask).status, 200)
        res = self.buy("/api/llm", ask)
        self.assertEqual((res.status, "cap" in res.body["error"]), (402, True))


class NothingLeaks(Kept, LiveServer):
    def test_no_answer_file_or_log_holds_a_key(self):
        answers, log = [], io.StringIO()
        real = self.request

        def keeping(*a, **kw):
            res = real(*a, **kw)
            answers.append(res.raw + repr(res.headers).encode())
            return res
        self.request = keeping
        self.srv.RequestHandlerClass = serve.Handler             # the one that writes a log
        with contextlib.redirect_stderr(log), contextlib.redirect_stdout(log):
            for value in (WRONG, None):
                for s in NAMES:
                    self.give(s, value)
                for say in (None, ("echo", 200), ("echo", 500), ("echo", 404), ("echo", 429), ("text", 200)):
                    every = [value or GOOD[s] for s in NAMES]
                    self.box.instead = None if say is None else (
                        {"error": {"code": say[1], "message": " ".join(every)}} if say[0] == "echo" else b"not json " + " ".join(every).encode(), say[1])
                    self.box.text = f"Your key is {' and '.join(every)}."
                    for s in ("anthropic", "openai", "openrouter"):
                        self.buy("/api/llm", {"prompt": "x", "provider": s, "capability": "connector_test"})
                        connectors._lists.clear()
                        for job in ("npc_voice", "npc_portrait"):
                            self.get(f"/api/models?job={job}&service={s}")
                    self.buy("/api/sfx/search", {"query": "x", "capability": "table_sfx"})
                    self.buy("/api/sfx/generate", {"prompt": "x", "capability": "table_sfx"})
                    self.box.instead = None
                    self.choose("npc_voice", "openrouter", "ink/quill-1")
                    self.choose("npc_portrait", "openrouter", "paint/brush")
                    self.buy("/api/llm", {"prompt": "x", "capability": "npc_voice"})
                    self.buy("/api/image", {"prompt": "x", "capability": "npc_portrait"})
                self.keys({"name": "OPENAI_API_KEY", "value": f"{value or GOOD['openai']} {'b' * 20}"})
            for path in ("/api/providers", "/api/providers?fresh=1", "/api/spend", "/api/health", "/api/changes?since=0", "/api/events?limit=0",
                         "/api/copies", "/api/table", "/secrets.json", "/../secrets.json", "/%2e%2e/secrets.json", "/samples/../secrets.json",
                         "/library/../secrets.json", "/examples/%2e%2e/secrets.json", "/.tmp.secrets.json"):
                self.get(path)
        self.assertGreater(len(answers), 100)
        self.assertGreater(len(self.box.asked), 50)
        self.assertIn("/api/keys", log.getvalue())
        kept = b"".join(p.read_bytes() for p in self.sandbox.dir.rglob("*") if p.is_file() and p != self.file)
        self.assertIn(b"npc_voice", kept)
        for where, blob in (("an answer", b"".join(answers)), ("the log", log.getvalue().encode()), ("a file", kept)):
            for key in (WRONG, *GOOD.values()):
                self.assertNotIn(key.encode(), blob, where)
                self.assertNotIn(key[-8:].encode(), blob, f"the end of one in {where}")

    def test_a_key_said_back_another_way(self):
        self.give("openrouter")
        self.choose("npc_voice", "openrouter", "ink/quill-1")
        key = GOOD["openrouter"]
        ways = [key, key.upper(), key[::-1], key[3:14], key[-8:], key.encode().hex(), f"{key[:12]}...{key[-9:]}",
                *(base64.b64encode(b"abc"[:n] + key.encode()).decode() for n in range(4))]
        for way in ways:
            self.box.text = f"Rain. {way} On the quay."
            text = self.buy("/api/llm", {"prompt": "x", "capability": "npc_voice"}).body["text"]
            self.assertIn("(key hidden)", text)
            self.assertTrue(text.startswith("Rain. ") and text.endswith(" On the quay."), text)
            for i in range(len(way) - 7):
                self.assertNotIn(way[i:i + 8], text)
        self.box.text = "Rain on the quay, and an openrouter."
        self.assertEqual(self.buy("/api/llm", {"prompt": "x", "capability": "npc_voice"}).body["text"], self.box.text)

    def test_a_key_no_header_can_carry_is_not_quoted(self):
        # From the environment, which nobody checks: the library's own words hold it.
        for bad in ("abcdefgh12345678\nX-Evil: 1", "abcdefgh12345678\u2026"):
            with mock.patch.dict(os.environ, {n: bad for n in NAMES.values()}):
                for s in ("anthropic", "openai", "openrouter"):
                    res = self.buy("/api/llm", {"prompt": "x", "provider": s, "capability": "connector_test"})
                    self.assertEqual((res.status, b"12345678" in res.raw), (502, False), res.raw)
                self.assertNotIn(b"12345678", self.buy("/api/sfx/generate", {"prompt": "x", "capability": "table_sfx"}).raw)

    def test_a_password_in_a_local_address_is_not_shown(self):
        with mock.patch.dict(os.environ, {"OLLAMA_URL": "http://me:hunter2@127.0.0.1:1", "SD_URL": "http://me:hunter2@127.0.0.1:2"}):
            self.assertNotIn(b"hunter2", self.get("/api/providers?fresh=1").raw)
            self.assertNotIn(b"hunter2", self.buy("/api/image", {"prompt": "x"}).raw)


class WhoDoesWhat(Kept, LiveServer):
    def voice(self, **kw):
        return self.buy("/api/llm", {"prompt": "A ferryman.", "capability": "npc_voice", **kw})

    def test_each_job_goes_to_its_own_model_at_its_true_cost(self):
        self.give("openrouter")
        self.choose("npc_voice", "openrouter", "ink/quill-1")
        self.choose("npc_portrait", "openrouter", "paint/brush")
        self.assertTrue(self.voice().body["ok"])
        self.assertTrue(self.buy("/api/image", {"prompt": "A ferryman.", "capability": "npc_portrait"}).body["image"].startswith("data:image/png;base64,"))
        sent = [(p, b) for w, p, _k, b in self.box.asked if p in ("chat/completions", "images")]
        self.assertEqual([(p, b["model"]) for p, b in sent], [("chat/completions", "ink/quill-1"), ("images", "paint/brush")])
        for _p, b in sent:
            self.assertEqual(b["provider"], {"data_collection": "deny"})
        self.assertEqual([(r["capability"], r["model"], round(r["cents"], 4), r["centsAreEstimate"]) for r in self.ledger()],
                         [("npc_voice", "ink/quill-1", 1.23, False), ("npc_portrait", "paint/brush", 4.56, False)])
        jobs = self.get("/api/providers").body["jobs"]
        self.assertEqual(jobs["npc_portrait"], {"service": "openrouter", "model": "paint/brush", "name": "Paint: Brush", "cents": 4.0})
        self.assertAlmostEqual(jobs["npc_voice"]["cents"], 0.35)       # 850 in at 2, 180 out at 10 dollars a million

    def test_automatic_never_buys_a_picture_and_no_request_can(self):
        for s in NAMES:
            self.give(s)
        for ask in ({}, {"provider": "openai"}, {"provider": "openrouter", "model": "paint/brush"}, {"capability": None}):
            res = self.buy("/api/image", {"prompt": "x", "capability": "npc_portrait", **ask})
            self.assertFalse(res.body["ok"])
        self.assertEqual(self.box.asked, [])

    def test_a_choice_that_fails_goes_to_nobody_else(self):
        for s in NAMES:
            self.give(s)
        self.choose("npc_voice", "openrouter", "ink/quill-1")
        self.box.asked.clear()
        self.box.instead = ({"error": {"code": 404, "message": "SECRET WORDS"}}, 404)
        res = self.voice()
        self.assertIn("has no model called ink/quill-1", res.body["error"])
        self.keys({"name": "OPENROUTER_API_KEY", "remove": True})
        self.assertIn("its key is gone", self.voice(provider="openai").body["error"])
        self.assertEqual({w for w, *_ in self.box.asked}, {"router"})
        self.box.instead = None
        self.choose("npc_voice", None)
        self.assertEqual(self.voice().body["provider"], "anthropic", "Automatic is as it was")

    def test_a_plain_sentence_for_each_way_it_fails(self):
        self.give("openrouter")
        self.choose("npc_voice", "openrouter", "ink/quill-1")
        for code, words_, said in ((401, "", "The key was refused by OpenRouter."), (402, "", "no credit left"), (429, "", "busy"),
                                   (502, "", "not running"), (503, "", "not running"), (500, "", "problem of its own"),
                                   (404, "No endpoints found matching your data policy", "without training")):
            for status in (code, 200):
                self.box.instead = ({"error": {"code": code, "message": f"RAW {words_}"}}, status)
                res = self.voice()
                self.assertEqual(res.status, 502)
                self.assertIn(said, res.body["error"], (code, status))
                self.assertNotIn("RAW", res.body["error"])
        self.assertEqual(self.ledger(), [])

    def test_an_empty_answer_was_paid_for(self):
        self.give("openrouter")
        self.choose("npc_voice", "openrouter", "ink/quill-1")
        self.box.text = ""
        self.assertIn("no words", self.voice().body["error"])
        self.assertAlmostEqual(self.ledger()[0]["cents"], 1.23)

    def test_the_recap_stays_on_this_computer(self):
        for s in NAMES:
            self.give(s)
        self.assertEqual(self.keys({"job": "session_recap", "service": "openrouter", "model": "ink/quill-1"}).status, 400)
        # Not even when somebody writes it into the file by hand.
        self.file.write_text(json.dumps({**self.on_disk(), "TOON_ANVIL_JOBS": {
            "session_recap": {"service": "openrouter", "model": "ink/quill-1"}}}), encoding="utf-8")
        self.assertFalse(self.buy("/api/llm", {"prompt": "my own words", "capability": "session_recap"}).body["ok"])
        self.assertEqual(self.box.asked, [])

    def test_only_what_costs_nothing_is_called_free(self):
        said = self.get("/api/providers").body["providers"]
        self.assertEqual({k for k, v in said.items() if v["free"]}, {"ollama", "sd-local", "freesound"})

    def test_what_cannot_be_chosen(self):
        self.give("openrouter")
        for job, service, mid in (("connector_test", "openrouter", "ink/quill-1"), ("deeper_tables", "openrouter", "ink/quill-1"), ("nope", None, None),
                                  (None, None, None), (["a"], "openrouter", None), ("npc_voice", "elevenlabs", None), ("npc_voice", ["x"], None),
                                  ("npc_voice", "openai", "gpt-4o-mini"), ("npc_voice", "openrouter", None), ("npc_voice", "openrouter", "no/such"),
                                  ("npc_voice", "openrouter", "../key"), ("npc_voice", "openrouter", {"a": 1})):
            self.assertEqual(self.keys({"job": job, "service": service, "model": mid}).status, 400, (job, service, mid))
        self.assertNotIn("TOON_ANVIL_JOBS", self.on_disk())

    def test_the_fuzzer_finds_nothing_and_saves_nothing(self):
        import fuzz
        for label, body in (*fuzz.KEYS, *fuzz.HOSTILE):
            res = self.post("/api/keys", raw=body.encode("utf-8", "surrogatepass"), headers=self.here)
            self.assertTrue(400 <= (res.status or 0) < 500, (label, res.status, res.raw[:200]))
        self.assertEqual(self.on_disk(), {})

    def test_the_lists(self):
        for s in ("openrouter", "openai", "anthropic"):
            self.give(s)
        ask = lambda job, s: self.get(f"/api/models?job={job}&service={s}").body["models"]
        rows = ask("npc_voice", "openrouter")
        self.assertEqual(len(rows), 303)
        self.assertEqual([r["cents"] for r in rows[1:3]], [0, None], "free, and not known")
        ask("npc_voice", "openrouter")
        self.assertEqual(sum(p == "models" for w, p, *_ in self.box.asked if w == "router"), 1, "kept for a day")
        self.assertEqual([r["id"] for r in ask("npc_voice", "openai")], ["gpt-4o-mini", "gpt-6-luna"])
        self.assertEqual([r["id"] for r in ask("npc_portrait", "openai")], ["gpt-image-2.5-flare"])
        self.assertEqual([r["name"] for r in ask("npc_voice", "anthropic")], ["Claude Haiku 5.5"])
        self.assertAlmostEqual(ask("npc_voice", "anthropic")[0]["cents"], 0.0175)

    def test_claude_and_openai_are_asked_as_they_want_it(self):
        self.give("anthropic")
        self.give("openai")
        self.assertTrue(self.voice(maxTokens=220).body["ok"])
        _w, _p, _k, body = self.box.asked[-1]
        self.assertEqual((body["model"], "temperature" in body, body["output_config"]), ("claude-haiku-5-5", False, {"effort": "low"}))
        self.assertAlmostEqual(self.ledger()[-1]["cents"], 0.011)      # 100 in, 200 out, on the rung Quick
        self.choose("npc_voice", "openai", "gpt-6-luna")
        self.assertTrue(self.voice().body["ok"])
        self.assertNotIn("max_tokens", self.box.asked[-1][3])
        self.choose("npc_portrait", "openai", "gpt-image-2.5-flare")
        self.assertTrue(self.buy("/api/image", {"prompt": "x", "capability": "npc_portrait"}).body["ok"])
        self.assertAlmostEqual(self.ledger()[-1]["cents"], 0.65)

    def test_trying_openrouter_costs_nothing(self):
        self.give("openrouter")
        res = self.buy("/api/llm", {"prompt": "x", "provider": "openrouter", "capability": "connector_test"}).body
        self.assertEqual((res["ok"], res["leftCents"]), (True, 420))
        self.assertEqual([p for _w, p, *_ in self.box.asked], ["key"])
        self.assertEqual(self.ledger(), [])

    MAP = {"prompt": "Map of a cellar.", "capability": "dm_scene_map"}

    def pixels(self, style="rd_lite__dungeon_map"):
        self.give("retrodiffusion")
        self.choose("dm_scene_map", "retrodiffusion", style)
        return self.buy("/api/image", self.MAP)

    def test_pixel_art_is_ordered_once_and_fetched(self):
        res = self.pixels()
        self.assertEqual((res.status, res.body["ok"], res.body["image"][:31]), (200, True, "data:image/png;base64,iVBORw0KG"))
        orders = [b for _w, p, _k, b in self.box.asked if p == "inferences"]
        self.assertEqual(orders, [{"prompt": "Map of a cellar.", "prompt_style": "rd_lite__dungeon_map", "width": 256, "height": 256, "num_images": 1}])
        self.assertEqual({k for _w, _p, k, _b in self.box.asked}, {GOOD["retrodiffusion"]})
        self.assertEqual([(r["capability"], r["cents"], r["centsAreEstimate"]) for r in self.ledger()], [("dm_scene_map", 5.0, False)])

    def test_the_answer_may_have_no_result_around_it(self):
        self.box.task = {"base64_images": [base64.b64encode(png(64)).decode()], "balance_cost": 0.06, "model": "rd_plus"}
        self.assertTrue(self.pixels().body["ok"])
        self.assertEqual(self.ledger()[0]["cents"], 6.0)

    def test_pixel_art_they_could_not_draw_costs_nothing(self):
        self.box.task = {"status": "failed", "error": {"code": "inference_failed", "message": GOOD["retrodiffusion"]}}
        res = self.pixels()
        self.assertIn("gives the money back", res.body["error"])
        self.assertNotIn(GOOD["retrodiffusion"].encode(), res.raw)
        self.assertEqual(self.ledger(), [])

    def test_pixel_art_that_never_comes_is_counted_as_paid(self):
        self.box.task = {"status": "running"}
        with mock.patch.object(connectors, "RETRO_WAIT", .3):
            self.assertIn("did not answer in time", self.pixels().body["error"])
        self.assertEqual([r["centsAreEstimate"] for r in self.ledger()], [True])

    def test_a_silent_service_is_told_so_on_an_old_python_too(self):
        """Up to Python 3.9 a socket that waited too long raises a class of its own, and not TimeoutError."""
        class Old(OSError):
            pass
        with mock.patch.object(connectors.socket, "timeout", Old):
            for exc in (Old("timed out"), OSError(), TimeoutError()):
                said = connectors._why("openai", exc)
                self.assertEqual("did not answer in time" in said, type(exc) is not OSError, said)

    def test_an_error_while_it_draws_is_no_money_back(self):
        self.box.task = {"status": "running", "error": {"code": 429}}
        with mock.patch.object(connectors, "RETRO_WAIT", .3):
            self.assertNotIn("money back", self.pixels().body["error"])
        self.assertEqual(len(self.ledger()), 1)

    def test_a_price_beyond_all_numbers_is_no_price(self):
        self.box.task = {"status": "succeeded", "result": {"base64_images": [base64.b64encode(png(64)).decode()], "balance_cost": 10 ** 400}}
        self.assertTrue(self.pixels().body["ok"])
        self.assertEqual([r["centsAreEstimate"] for r in self.ledger()], [True])

    def test_trying_a_key_is_never_a_free_picture(self):
        for s in ("retrodiffusion", "openrouter"):
            self.give(s)
            self.assertNotEqual(connectors.plan("connector_test", "image", s).get("cents"), 0, s)

    def test_something_else_than_a_picture_is_not_passed_on(self):
        self.box.task = {"status": "succeeded", "result": {"base64_images": ["PHN2Zz4="], "balance_cost": 0.05}}
        self.assertIn("sent no picture", self.pixels().body["error"])
        self.assertEqual(self.ledger()[0]["cents"], 5.0)

    def test_trying_the_pixel_key_costs_nothing(self):
        self.give("retrodiffusion")
        res = self.buy("/api/llm", {"prompt": "x", "provider": "retrodiffusion", "capability": "connector_test"}).body
        self.assertEqual((res["ok"], res["leftCents"]), (True, 750))
        self.assertEqual([p for _w, p, *_ in self.box.asked], ["inferences/credits"])
        self.assertEqual(self.ledger(), [])
        self.box.instead = ({"error": {"code": "invalid_token"}}, 401)
        res = self.buy("/api/llm", {"prompt": "x", "provider": "retrodiffusion", "capability": "connector_test"}).body
        self.assertIn("refused by Retro Diffusion", res["error"])

    def test_the_pages_of_a_book_go_to_no_key(self):
        for s in NAMES:
            self.give(s)
        res = self.buy("/api/llm", {"prompt": "x", "capability": "dm_screen_draft"})
        self.assertFalse(res.body["ok"])
        self.assertEqual(self.keys({"job": "dm_screen_draft", "service": "openrouter", "model": "ink/quill-1"}).status, 400)
        self.assertEqual([p for _w, p, *_ in self.box.asked], [])

    def test_trying_one_key_never_spends_another(self):
        self.give("anthropic")
        res = self.buy("/api/llm", {"prompt": "x", "provider": "openai", "capability": "connector_test"})
        self.assertIn("OpenAI is not set up", res.body["error"])
        self.assertEqual(self.box.asked, [])

    def test_sounds_are_made_by_whoever_was_chosen(self):
        self.give("elevenlabs")
        self.give("freesound")
        self.choose("table_sfx", "elevenlabs", "eleven_text_to_sound_v3")
        self.assertTrue(self.buy("/api/sfx/generate", {"prompt": "x", "capability": "table_sfx"}).body["ok"])
        self.assertEqual(self.box.asked[-1][3]["model_id"], "eleven_text_to_sound_v3")
        self.assertIn("You chose ElevenLabs", self.buy("/api/sfx/search", {"query": "x", "capability": "table_sfx"}).body["error"])


class OnlyWhatWasAgreed(Kept, LiveServer):
    """The server decides, whatever an old page thinks."""

    VOICE = {"prompt": "A ferryman.", "capability": "npc_voice"}
    FACE = {"prompt": "A ferryman.", "capability": "npc_portrait"}

    def spent(self):
        return [a for a in self.box.asked if a[1] in ("chat/completions", "images", "messages", "sound-generation", "images/generations", "search/text/")]

    def refused(self, path, body, **agreed):
        res = self.post(path, {**body, **agreed})
        self.assertEqual((res.status, res.body["askAgain"]), (409, True), res.raw[:200])
        self.assertIn("Nothing was sent", res.body["error"])
        self.assertEqual((self.spent(), self.ledger()), ([], []))

    def test_no_paid_call_without_an_agreement(self):
        for s in NAMES:
            self.give(s)
        for path, body in (("/api/llm", self.VOICE), ("/api/llm", {"prompt": "x"}), ("/api/llm", {"prompt": "x", "provider": "openai", "capability": "connector_test"}),
                           ("/api/sfx/generate", {"prompt": "x", "capability": "table_sfx"}), ("/api/sfx/search", {"query": "x", "capability": "table_sfx"}),
                           ("/api/sfx/generate", {"prompt": "x", "capability": "sound_test"})):
            for agreed in ({}, {"agreed": None}, {"agreed": True}, {"agreed": {}}, {"agreed": ["anthropic"]}):
                self.refused(path, body, **agreed)
        self.choose("npc_portrait", "openrouter", "paint/brush")
        self.refused("/api/image", self.FACE)
        self.refused("/api/image", self.FACE, agreed={"service": "sd-local", "model": None, "cents": 0})

    def test_service_model_and_price_must_all_be_the_ones_of_now(self):
        self.give("openrouter")
        self.choose("npc_portrait", "openrouter", "paint/brush")
        good = self.terms("/api/image", self.FACE)
        self.assertEqual(good, {"service": "openrouter", "model": "paint/brush", "cents": 4.0})
        for wrong in ({"service": "openai"}, {"model": "paint/odd"}, {"model": None}, {"cents": 3.9}, {"cents": None}, {"cents": "4"}, {"cents": True}):
            self.refused("/api/image", self.FACE, agreed={**good, **wrong})
        self.choose("npc_portrait", "openrouter", "paint/odd")
        self.refused("/api/image", self.FACE, agreed=good)
        self.choose("npc_portrait", None)
        self.refused("/api/image", self.FACE, agreed=good)

    def test_a_longer_sound_than_was_priced_is_refused(self):
        self.give("elevenlabs")
        body = {"prompt": "x", "capability": "table_sfx"}
        self.refused("/api/sfx/generate", {**body, "seconds": 22}, agreed=self.terms("/api/sfx/generate", body))

    def test_automatic_that_moved_to_a_paid_service_is_refused(self):
        self.give("anthropic")
        self.refused("/api/llm", self.VOICE, agreed={"service": "ollama", "model": "llama3.2", "cents": 0})

    def test_players_are_not_told_who_does_what(self):
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        for name in ("jobs", "willDo", "tries"):
            self.assertIn(name, self.get("/api/providers", token=dm["token"]).body)
            self.assertNotIn(name, self.get("/api/providers", token=kim["token"]).body)

    def test_players_are_not_told_who_draws_the_pictures(self):
        self.give("openai")
        self.give("openrouter")
        self.choose("npc_portrait", "openrouter", "paint/brush")
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        ready = {c["id"]: c["readyProviders"] for c in self.get("/api/providers", token=dm["token"]).body["capabilities"]}
        self.assertEqual([p for p in ready["npc_portrait"] if p in ("openai", "openrouter")], ["openrouter"])
        for token in (kim["token"], None):
            said = self.get("/api/providers", token=token)
            self.assertTrue(said.body["capabilities"])
            self.assertNotIn(b"readyProviders", said.raw)


class TheCapHolds(Kept, LiveServer):
    VOICE = {"prompt": "A ferryman.", "capability": "npc_voice"}

    def setUp(self):
        super().setUp()
        self.addCleanup(spend._owed.clear)
        self.give("openrouter")
        self.choose("npc_voice", "openrouter", "ink/quill-1")

    def cap(self, cents):
        self.assertEqual(self.keys({"name": connectors.CAP, "value": cents}).status, 200)

    def together(self, n, path="/api/llm", body=None):
        body = {**(body or self.VOICE)}
        body["agreed"] = self.terms(path, body)
        got, all_in = [], threading.Barrier(n)

        def one():
            all_in.wait()
            got.append(self.post(path, body))
        jobs = [threading.Thread(target=one) for _ in range(n)]
        for t in jobs:
            t.start()
        for t in jobs:
            t.join()
        return got

    def test_eight_at_once(self):
        self.cap(1.3)
        got = self.together(8)
        self.assertEqual(sorted(r.status for r in got), [200] + [402] * 7)
        self.assertAlmostEqual(spend.summary()["cents"], 1.23)
        self.assertEqual(self.buy("/api/llm", self.VOICE).status, 402)
        self.assertEqual(spend._held, {})

    def test_as_many_as_there_is_room_for(self):
        self.cap(20)
        self.choose("npc_portrait", "openrouter", "paint/brush")
        got = self.together(8, "/api/image", {"prompt": "x", "capability": "npc_portrait"})
        self.assertGreaterEqual(sum(r.status == 200 for r in got), 1)
        self.assertLessEqual(spend.summary()["cents"], 20)
        self.assertEqual(spend._held, {})

    def test_two_that_fit_run_side_by_side(self):
        self.cap(100)
        self.box.gate = threading.Event()
        threading.Timer(1, self.box.gate.set).start()
        self.assertEqual([r.status for r in self.together(2)], [200, 200])

    def test_a_refused_call_gives_its_room_back(self):
        self.cap(1.3)
        self.box.instead = ({"error": {"code": 429}}, 429)
        for _ in range(3):
            self.assertEqual(self.buy("/api/llm", self.VOICE).status, 502)
        with mock.patch.object(connectors, "generate_text", side_effect=RuntimeError("SECRET")):
            res = self.buy("/api/llm", self.VOICE)
            self.assertEqual((res.status, b"SECRET" in res.raw), (502, False))
        self.box.instead = None
        self.assertEqual((spend._held, self.ledger()), ({}, []))
        self.assertEqual(self.buy("/api/llm", self.VOICE).status, 200)

    def test_what_is_under_way_is_on_no_disk(self):
        hold, refusal = spend.reserve(1, 1)
        self.assertIsNone(refusal)
        kept = b"".join(p.read_bytes() for p in self.sandbox.dir.rglob("*") if p.is_file())
        self.assertNotIn(b"held", kept)
        self.assertEqual(self.ledger(), [])
        spend.settle(hold)

    def test_no_price_and_a_cap_is_a_no(self):
        self.choose("npc_portrait", "openrouter", "paint/odd")
        face = {"prompt": "x", "capability": "npc_portrait"}
        self.cap(500)
        self.box.asked.clear()
        res = self.buy("/api/image", face)
        self.assertEqual((res.status, "gives no price" in res.body["error"], self.box.asked), (402, True, []))
        self.assertEqual(self.keys({"name": connectors.CAP, "remove": True}).status, 200)
        # Without a cap it goes, once the DM has said yes a second time: it may cost more than a press is meant to.
        res = self.buy("/api/image", face)
        self.assertEqual((res.status, res.body["askTwice"], res.body["cents"], len(self.box.asked)), (409, True, None, 0))
        agreed = {**self.terms("/api/image", face), "twice": {"cents": None}}
        self.assertEqual(self.post("/api/image", {**face, "agreed": agreed}).status, 200)

    def test_a_call_nobody_answered_is_written_down_as_not_known(self):
        self.choose("npc_portrait", "openrouter", "paint/brush")
        self.box.hangs = True
        self.assertEqual(self.buy("/api/image", {"prompt": "x", "capability": "npc_portrait"}).status, 502)
        row, = self.ledger()
        self.assertEqual((row["notKnown"], row["cents"], row["centsAreEstimate"], row["model"]), (True, 4.0, True, "paint/brush"))
        self.assertEqual(spend.summary()["notKnown"], 1)

    def test_a_timeout_too_but_not_a_service_that_is_not_there(self):
        import urllib.error
        for exc, lines in ((TimeoutError(), 1), (urllib.error.URLError(TimeoutError()), 1),
                           (urllib.error.URLError(ConnectionRefusedError()), 0), (ValueError("Invalid header value"), 0)):
            with mock.patch.object(connectors, "_open", side_effect=exc):
                before = len(self.ledger())
                self.assertEqual(self.buy("/api/llm", self.VOICE).status, 502)
                self.assertEqual(len(self.ledger()) - before, lines, repr(exc))

    def test_a_ledger_that_cannot_be_written(self):
        self.box.asked.clear()
        spend.LEDGER.mkdir(parents=True)              # in its place stands something else
        self.assertEqual(self.buy("/api/llm", self.VOICE).status, 200, "without a cap it goes on")
        self.cap(100)
        asked = len(self.box.asked)
        res = self.buy("/api/llm", self.VOICE)
        self.assertEqual((res.status, len(self.box.asked) - asked), (402, 0))
        self.assertIn("cannot be written", res.body["error"])
        spend.LEDGER.rmdir()
        self.assertEqual(self.buy("/api/llm", self.VOICE).status, 200)
        self.assertEqual(len(self.ledger()), 2, "and what was owed to it is written then")

    def test_a_line_cut_short_does_not_swallow_the_next(self):
        self.buy("/api/llm", self.VOICE)
        with spend.LEDGER.open("ab") as f:
            f.write(b'{"cents": 5, "capab')
        self.buy("/api/llm", self.VOICE)
        self.assertAlmostEqual(spend.summary()["cents"], 2.46)


class OnTheScreen(Kept, words.Screens):
    """In a real browser, on a phone's width, at the DM's own computer."""

    def card(self, page, name):
        return page.locator(f"[data-card='{name}']")

    def settings(self, role="dm", token=None):
        page = self.open("settings", role=role, token=token)
        page.wait_for_selector("[data-card='cap'], .keys-why")
        page.wait_for_timeout(300)
        return page

    def paste(self, page, service, key):
        card = self.card(page, service)
        card.locator("input").fill(key)
        card.get_by_role("button", name="Save").click()

    def nowhere(self, page, *keys):
        held = page.evaluate("""() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }, document.documentElement.outerHTML,
          [...document.querySelectorAll('input, textarea')].map((n) => n.value), window.said, history.state, location.href])""")
        for key in keys:
            self.assertNotIn(key, held)
            self.assertNotIn(key[-8:], held)

    def test_paste_try_reload_replace_remove(self):
        page = self.settings()
        field = self.card(page, "openai").locator("input")
        self.assertEqual([field.get_attribute(a) for a in ("type", "name", "data-keep", "autocomplete")], ["password", None, None, "one-time-code"])
        self.paste(page, "openai", WRONG)
        self.shows(page, "A key is saved.", "[data-card='openai']")
        self.nowhere(page, WRONG)
        self.press(page, "Try it", "[data-card='openai']")
        self.shows(page, "The key was refused by OpenAI.", "[data-card='openai']")
        self.press(page, "Replace", "[data-card='openai']")
        self.card(page, "openai").locator("input").fill(GOOD["openai"])
        page.keyboard.press("Enter")
        self.until(page, "() => !document.querySelector(\"[data-card='openai'] input\")")
        self.assertEqual(self.on_disk()["OPENAI_API_KEY"], GOOD["openai"])
        self.press(page, "Try it", "[data-card='openai']")
        self.shows(page, "The key works.", "[data-card='openai']")
        self.assertEqual(self.box.asked[-1][2], GOOD["openai"])
        page.reload()
        self.shows(page, "A key is saved.", "[data-card='openai']")
        self.nowhere(page, WRONG, GOOD["openai"])
        self.press(page, "Remove", "[data-card='openai']")
        self.until(page, "() => document.querySelector(\"[data-card='openai'] input\")")
        self.assertNotIn("OPENAI_API_KEY", self.on_disk())
        self.assertEqual(page.crashed, [])

    def test_a_key_half_typed_outlives_a_redraw_but_not_the_visit(self):
        page = self.settings()
        field = self.card(page, "anthropic").locator("input")
        field.fill("half-of-a-key")
        page.evaluate("() => [...document.querySelectorAll('button')].find((b) => b.textContent === 'Candlelight').click()")
        self.assertEqual(field.input_value(), "half-of-a-key")
        page.evaluate("() => { location.hash = '#lobby'; }")
        page.wait_for_selector("main [data-rendered='lobby'] button:visible")
        page.evaluate("() => { location.hash = '#settings'; }")
        page.wait_for_selector("[data-card='anthropic'] input")
        page.wait_for_timeout(300)
        self.assertEqual(field.input_value(), "")

    def test_a_lost_save_says_so_and_loses_nothing(self):
        page = self.settings()
        lost = self.drop(page, "/api/keys")
        self.paste(page, "openai", GOOD["openai"])
        self.shows(page, "Not saved.", "[data-card='openai']")
        self.assertEqual(len(lost), 1)
        self.assertEqual(self.card(page, "openai").locator("input").input_value(), GOOD["openai"])
        self.card(page, "openai").get_by_role("button", name="Save").click()
        self.shows(page, "A key is saved.", "[data-card='openai']")
        self.assertEqual(self.on_disk()["OPENAI_API_KEY"], GOOD["openai"])

    def test_a_saved_key_leaves_the_field_even_when_nothing_answers_after(self):
        page = self.settings()
        page.route("**/api/providers*", lambda r: r.abort())
        self.paste(page, "openai", GOOD["openai"])
        self.shows(page, "Saved.", "[data-card='openai']")
        self.assertEqual(self.on_disk()["OPENAI_API_KEY"], GOOD["openai"])
        self.nowhere(page, GOOD["openai"])

    def test_a_second_quick_tap_does_nothing_twice(self):
        page = self.settings()
        sent = []
        page.on("request", lambda r: sent.append(r.url) if r.method == "POST" else None)
        self.card(page, "openai").locator("input").fill(GOOD["openai"])
        page.evaluate("() => { const b = document.querySelector(\"[data-act='save:openai']\"); b.click(); b.click(); document.querySelector(\"[data-act='save:openai']\")?.click(); }")
        self.shows(page, "A key is saved.", "[data-card='openai']")
        self.assertEqual(sum("/api/keys" in u for u in sent), 1)

    def test_where_there_is_no_field(self):
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        page = self.page(role="player", token=kim["token"])
        page.goto(f"{self.base}/#settings")
        self.shows(page, "While a table is open, only the DM adds keys.")
        self.assertEqual(page.locator(".key-card input").count(), 0)
        far = self.page(role="dm", token=dm["token"])
        far.set_extra_http_headers(FAR)
        far.goto(f"{self.base}/#settings")
        self.shows(far, "Keys are added on the computer that runs Toon Anvil.")
        self.assertEqual(far.locator(".key-card input, .job-row select").count(), 0)
        box = self.page(role="dm", token=dm["token"])
        box.goto(f"{self.base}/?storage=memory#settings")
        self.shows(box, "This is a sandbox")
        self.assertEqual(box.locator(".key-card input").count(), 0)

    def test_one_from_outside_has_no_remove(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": GOOD["openai"]}):
            page = self.settings()
            self.shows(page, "set on this computer outside the app", "[data-card='openai']")
            self.assertEqual(self.card(page, "openai").locator("button").all_inner_texts(), ["Try it"])

    def test_the_cap_is_beside_the_keys(self):
        page = self.settings()
        self.card(page, "cap").locator("input").fill("2.50")
        self.press(page, "Set a cap", "[data-card='cap']")
        self.shows(page, "Your cap is $2.50", "[data-card='cap']")
        self.assertEqual(self.on_disk()[connectors.CAP], 250)
        self.press(page, "Remove the cap", "[data-card='cap']")
        self.shows(page, "You have set no cap", "[data-card='cap']")

    def pick(self, page, job, service, typed, name):
        row = self.card(page, f"job-{job}")
        row.locator("select").select_option(service)
        row.locator("input[type=search]").wait_for()
        self.assertLessEqual(row.locator(".model-row").count(), 8)
        row.locator("input[type=search]").fill("m")
        self.assertLessEqual(row.locator(".model-row").count(), 20)
        row.locator("input[type=search]").fill(typed)
        row.locator(".model-row", has_text=name).click()
        self.shows(page, name, f"[data-card='job-{job}'] .job-model")

    def test_one_model_for_the_voice_and_another_for_the_face(self):
        page = self.settings()
        self.paste(page, "openrouter", GOOD["openrouter"])
        self.shows(page, "A key is saved.", "[data-card='openrouter']")
        self.press(page, "Try it", "[data-card='openrouter']")
        self.shows(page, "$4.20 is left on it.", "[data-card='openrouter']")
        self.pick(page, "npc_voice", "openrouter", "quill", "Ink: Quill One")
        self.shows(page, "about 0.3 cents a use", "[data-card='job-npc_voice']")
        self.pick(page, "npc_portrait", "openrouter", "brush", "Paint: Brush")
        self.shows(page, "about 4 cents a picture", "[data-card='job-npc_portrait']")
        self.box.asked.clear()
        page.evaluate("() => { location.hash = '#dm-world'; }")
        page.wait_for_selector("main [data-rendered='dm-world'] button:visible")
        page.locator("main button", has_text="Improvise").first.click()
        page.locator("button", has_text="Roll everything").first.click()
        self.shows(page, "and nothing else")
        page.evaluate("() => { const b = [...document.querySelectorAll('button')].find((n) => n.textContent === 'Give them a voice'); b.click(); b.click(); }")
        self.shows(page, "Rain on the quay.")
        page.evaluate("() => { const b = [...document.querySelectorAll('button')].find((n) => n.textContent === 'Draw a portrait (about 4 cents)'); b.click(); b.click(); }")
        page.wait_for_selector("img[alt^='Portrait of']")
        self.assertEqual([(p, b["model"]) for _w, p, _k, b in self.box.asked], [("chat/completions", "ink/quill-1"), ("images", "paint/brush")])
        self.assertEqual([round(r["cents"], 2) for r in self.ledger()], [1.23, 4.56])
        self.assertLess(len(page.get_attribute("img[alt^='Portrait of']", "src")), 60000, "made small before it is kept")
        self.nowhere(page, GOOD["openrouter"])
        self.assertEqual(page.crashed, [])

    def test_the_dm_reads_their_own_words_before_they_leave(self):
        self.give("openrouter")
        self.choose("npc_portrait", "openrouter", "paint/brush")
        self.box.asked.clear()
        page = self.page(role="dm")
        page.goto(self.base)
        page.wait_for_selector("main [data-rendered] button:visible")
        page.evaluate("() => { location.hash = '#dm-stage'; }")
        draw = "async (yes) => { window.confirm = (t) => { window.read = t; return yes; }; const m = await import('/core/portraits.js');" \
               "const both = await Promise.all([m.drawPortrait('Ilse', ['Seen at my secret mill']), m.drawPortrait('Ilse', ['Seen at my secret mill'])]);" \
               "return [both[0] === both[1], both[0].ok, window.read]; }"
        same, ok, read = page.evaluate(draw, False)
        self.assertEqual((same, ok, self.box.asked), (True, False, []))
        for part in ("OpenRouter", "Ilse. Seen at my secret mill", "about 4 cents"):
            self.assertIn(part, read)
        self.assertEqual(page.evaluate(draw, True)[1], True)
        self.assertEqual([p for _w, p, *_ in self.box.asked], ["images"], "asked twice at once is one picture")
        self.assertIn(self.box.asked[0][3]["prompt"], read)

    def two_devices(self):
        """One where the app has been open since before, and another where the choice is made."""
        old = self.page(role="dm")
        old.goto(self.base)
        old.wait_for_selector("main [data-rendered] button:visible")
        old.evaluate("""async () => { window.asked = []; window.confirm = (t) => { window.asked.push(t); return window.yes !== false; };
          const m = await import('/core/providers.js'); await m.capabilities(); }""")
        return old, self.settings()

    DRAW = "async () => { const m = await import('/core/portraits.js');" \
           "const r = await m.drawPortrait('Ilse the traitor', ['Seen at my secret mill']); return [r.ok, r.reason || '', window.asked]; }"

    def test_an_old_page_asks_before_the_dms_words_go_to_a_painter_chosen_elsewhere(self):
        self.give("openrouter")
        old, other = self.two_devices()
        self.pick(other, "npc_portrait", "openrouter", "brush", "Paint: Brush")
        self.box.asked.clear()
        old.evaluate("() => { window.yes = false; }")
        ok, why, asked = old.evaluate(self.DRAW)
        self.assertEqual((ok, why, len(asked)), (False, "Nothing was sent.", 1))
        for part in ("OpenRouter (Paint: Brush)", "Ilse the traitor. Seen at my secret mill", "about 4 cents"):
            self.assertIn(part, asked[0])
        self.assertEqual((self.box.asked, self.ledger()), ([], []))

    def test_an_old_page_names_the_model_of_now_and_asks_anew_when_it_changes_under_the_question(self):
        self.give("openrouter")
        self.choose("npc_portrait", "openrouter", "paint/brush")
        old, other = self.two_devices()
        self.pick(other, "npc_portrait", "openrouter", "odd", "Paint: Odd")
        self.box.asked.clear()
        # While the DM reads the question, the other device goes back to Brush.
        self.assertTrue(old.evaluate("""async () => { const m = await import('/core/providers.js'); let first = true; const real = window.fetch;
          window.fetch = async (u, o) => { if (first && String(u).includes('/api/image')) { first = false;
            await real('/api/keys', { method: 'POST', headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ job: 'npc_portrait', service: 'openrouter', model: 'paint/brush' }) }); } return real(u, o); }; return true; }"""))
        ok, _why, asked = old.evaluate(self.DRAW)
        self.assertEqual((ok, len(asked)), (True, 2))
        self.assertIn("(Paint: Odd)", asked[0])
        self.assertIn("price not given", asked[0])
        self.assertIn("(Paint: Brush)", asked[1])
        self.assertIn("about 4 cents", asked[1])
        self.assertEqual([b["model"] for _w, p, _k, b in self.box.asked if p == "images"], ["paint/brush"])

    def test_an_old_button_for_a_voice_asks_when_its_words_are_not_true_any_more(self):
        self.give("openrouter")
        self.choose("npc_voice", "openrouter", "ink/quill-1")
        old, _other = self.two_devices()
        old.evaluate("() => { location.hash = '#dm-world'; }")
        old.wait_for_selector("main [data-rendered='dm-world'] button:visible")
        old.locator("main button", has_text="Improvise").first.click()
        old.locator("button", has_text="Roll everything").first.click()
        self.shows(old, "above to OpenRouter (Ink: Quill One)")
        self.choose("npc_voice", "openrouter", "mass/m-7")
        old.locator("button", has_text="Give them a voice").click()
        self.shows(old, "Rain on the quay.")
        asked = old.evaluate("() => window.asked")
        self.assertEqual(len(asked), 1)
        self.assertIn("(Mass: Number 7)", asked[0])
        old.locator("button", has_text="Try again").click()
        self.until(old, "() => [...document.querySelectorAll('button')].some((b) => b.textContent === 'Try again' && !b.disabled)")
        self.assertEqual(old.evaluate("() => window.asked.length"), 1, "the screen says it now, so nothing is asked")
        self.assertEqual({b["model"] for _w, p, _k, b in self.box.asked if p == "chat/completions"}, {"mass/m-7"})

    def test_a_model_by_hand_when_the_list_is_away(self):
        self.give("openrouter")
        self.box.lists = False
        page = self.settings()
        row = self.card(page, "job-npc_voice")
        row.locator("select").select_option("openrouter")
        self.shows(page, "The list cannot be read.", "[data-card='job-npc_voice']")
        row.locator("input").fill("ink/by-hand")
        self.press(page, "Use it", "[data-card='job-npc_voice']")
        self.shows(page, "ink/by-hand, price not given", "[data-card='job-npc_voice']")
        self.assertEqual(self.on_disk()["TOON_ANVIL_JOBS"]["npc_voice"]["model"], "ink/by-hand")

    def test_the_recap_offers_this_computer_only(self):
        self.give("openrouter")
        page = self.settings()
        self.shows(page, "only a model on this computer may do it", "[data-card='job-session_recap']")
        self.assertEqual(page.locator("[data-card='job-session_recap'] option").count(), 2)

    def test_the_list_of_what_a_key_adds_is_shut_and_in_plain_words(self):
        for s in ("openrouter", "openai", "anthropic"):
            self.give(s)
        page = self.settings()
        self.shows(page, "do not train on what you send. They may still keep a copy for a while.")
        more = page.locator("details.key-menu")
        self.assertIsNone(more.get_attribute("open"))
        more.locator("summary").first.click()
        text = more.inner_text()
        for word in (".js", "campaign.", "token", "regex", "control", "Automatic1111"):
            self.assertNotIn(word, text)
        for word in ("2026-12", "What is deliberately not offered"):
            self.assertIn(word, text)
        rows = more.locator(".menu-row")
        self.assertEqual(rows.filter(has_text="not built yet").count(), 3)
        self.assertEqual(rows.filter(has_text="not built yet").locator(".chip.ok").count(), 0)
        self.assertGreater(rows.locator(".chip.ok").count(), 0)

    def test_a_sound_from_a_key_pasted_on_the_page(self):
        page = self.settings()
        page.evaluate("() => { location.hash = '#dm-stage'; }")            # seen first without a key
        page.wait_for_selector("main [data-rendered='dm-stage'] button:visible")
        page.evaluate("() => document.querySelectorAll('main details').forEach((d) => { d.open = true; })")
        page.locator("button", has_text="Find or make a sound").first.click()
        self.shows(page, "Add a key in Settings, under Sound.")
        page.evaluate("() => { location.hash = '#settings'; }")
        page.wait_for_selector("[data-card='elevenlabs'] input")
        self.paste(page, "elevenlabs", GOOD["elevenlabs"])
        self.shows(page, "A key is saved.", "[data-card='elevenlabs']")
        page.evaluate("() => { location.hash = '#dm-stage'; }")
        page.wait_for_selector("main [data-rendered='dm-stage'] button:visible")
        page.evaluate("() => document.querySelectorAll('main details').forEach((d) => { d.open = true; })")
        page.fill("[data-keep='sound-words']", "a portcullis dropping")
        page.locator("button", has_text="Make one").first.click()
        page.locator("button[aria-label='Play a portcullis dropping']").click()
        page.wait_for_selector("button[aria-label='Stop a portcullis dropping'][aria-pressed='true']")
        self.assertEqual(self.box.asked[-1][2], GOOD["elevenlabs"])
        page.wait_for_timeout(300)
        self.assertNotIn("That sound would not play", page.evaluate("() => window.said"))


class PretendOllama(BaseHTTPRequestHandler):
    """An Ollama on a port of its own. What it answers is in the server's `answer`."""

    log_message = StandIn.log_message
    say = StandIn.say

    def do_GET(self):
        self.say({"models": [{"name": "small:1b"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.asked.append((self.path, body))
        self.say(*self.server.answer)


class Ollama(Kept, LiveServer):
    """The model on this computer, told apart from one that said nothing."""

    NOTHING = "The model sent no words back. Try again, or choose another in Settings."

    def setUp(self):
        super().setUp()
        self.local = ThreadingHTTPServer(("127.0.0.1", 0), PretendOllama)
        self.local.asked, self.local.answer = [], ({"response": ""},)
        threading.Thread(target=self.local.serve_forever, kwargs={"poll_interval": .05}, daemon=True).start()
        self.addCleanup(self.local.server_close)
        self.addCleanup(self.local.shutdown)
        self.at = f"http://127.0.0.1:{self.local.server_address[1]}"
        self.patch(mock.patch.dict(os.environ, {"OLLAMA_URL": self.at, "OLLAMA_MODEL": "small:1b"}))
        self.patch(mock.patch.object(connectors, "_reachable_all", lambda urls, **_k: {u: u.startswith(self.at) for u in urls}))

    def ask(self, job="social_cue"):
        res = self.post("/api/llm", {"prompt": "x", "capability": job, "provider": "ollama"})
        return res.status, res.body

    def jobs(self):
        got = [c["id"] for c in connectors.catalogue()["capabilities"] if "ollama" in (c.get("providers") or [])]
        self.assertGreaterEqual(set(got), {"social_cue", "session_recap", "npc_voice", "connector_test"})
        # Those that read a chapter, a book or many powers go by /api/lot (test_helper_books, test_ask_rules).
        return [j for j in got if j not in ("dm_chapter_draft", "dm_book_holes", "campaign_check", "homebrew_effects")]

    def test_ollama_with_no_words_is_no_answer(self):
        for said in ({"response": ""}, {"response": " \n "}, {}, {"response": None}, {"response": 7}):
            self.local.answer = (said,)
            status, body = self.ask()
            self.assertEqual((status, body["ok"], body["error"], body["provider"]), (502, False, self.NOTHING, "ollama"), said)
            self.assertNotIn("text", body)

    def test_no_words_is_no_answer_for_every_ollama_job(self):
        for job in self.jobs():
            status, body = self.ask(job)
            self.assertEqual((status, body["ok"], body.get("error")), (502, False, self.NOTHING), job)

    def test_ollama_with_words_is_as_before(self):
        self.local.answer = ({"response": " words ", "prompt_eval_count": 3, "eval_count": 2},)
        for job in self.jobs():
            status, body = self.ask(job)
            self.assertEqual((status, body["ok"], body["text"], body["model"]), (200, True, "words", "small:1b"), job)
            self.assertEqual(body["usage"], {"inTokens": 3, "outTokens": 2, "measured": True}, job)
            self.assertNotIn("cut", body)

    def test_ollama_cut_short_says_so(self):
        self.local.answer = ({"response": "words", "done_reason": "length"},)
        self.assertIs(self.ask()[1]["cut"], True)

    def test_room_used_up_before_a_word_is_said_as_that(self):
        """A model that thinks can spend it all on that. "Try again" would not help."""
        self.local.answer = ({"response": "", "thinking": "Let me think", "done_reason": "length", "eval_count": 120},)
        for job in self.jobs():
            status, body = self.ask(job)
            self.assertEqual((status, body["ok"], body.get("cut")), (502, False, True), job)
            self.assertEqual(body["error"], "The model used up its room before it wrote a word. Choose another in Settings.", job)
        self.assertNotIn("cut", connectors._told({"provider": "ollama"}, ""))

    def test_the_answer_says_whether_ollama_is_here(self):
        for said in ({"response": "words"}, {"response": ""}):
            self.local.answer = (said,)
            self.assertIs(self.ask()[1].get("here"), True)
        for url, here in (("http://127.0.0.1:1", True), ("http://localhost:1", True), ("http://LOCALHOST", True), ("http://[::1]:1", True),
                          ("http://192.168.1.4:11434", False), ("http://127.0.0.1.example.com", False), ("http://localhost@far.example", False),
                          ("http://[", False), ("nothing", False)):
            with mock.patch.dict(os.environ, {"OLLAMA_URL": url}):
                self.assertIs(connectors._ollama_here(), here, url)


if __name__ == "__main__":
    unittest.main()
