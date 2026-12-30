"""A press on a talk whose answer is lost does nothing twice.

The screens' own code (app/core/scenes.js with the rules of core/social.js)
runs in node against a real server in a sandbox. `lose()` takes the answer of
the next request that fits, or the request itself, and the press is made again
as a DM makes it: with the same mark, from the same window or from one that
holds nothing but the talk as it is stored.

Run: python3 -m unittest tests.test_scene_twice
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest

from tests._harness import ROOT, table
from tests.test_private import Seated
import shape  # noqa: E402

AT = "2026-12-24T10:00:00.000Z"

SETUP = r"""
  import { readFileSync } from 'node:fs';
  const given = JSON.parse(readFileSync(0, 'utf8'));
  const kept = new Map();
  const drawer = { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, String(v)), removeItem: (k) => kept.delete(k) };
  globalThis.localStorage = drawer;
  globalThis.sessionStorage = { getItem: () => null, setItem() {}, removeItem() {} };
  globalThis.location = new URL(given.base);
  const really = globalThis.fetch;
  const rules = Object.assign({}, ...['social', 'social-dm'].map((n) => JSON.parse(readFileSync(new URL(`${given.app}/data/${n}.json`), 'utf8'))));
  // What is lost: [a word in "METHOD path", 'answer' or 'request', how many times].
  let losing = [];
  const lose = (...rows) => { losing = rows.map(([word, how = 'answer', times = 1]) => ({ word, how, times })); };
  const sent = [];
  globalThis.fetch = async (url, opts = {}) => {
    const what = `${opts.method || 'GET'} ${String(url).replace(given.base, '')} ${typeof opts.body === 'string' ? opts.body : ''}`;
    if (String(url).startsWith('file:')) return { ok: true, status: 200, json: async () => JSON.parse(readFileSync(new URL(url), 'utf8')) };
    sent.push(what);
    const row = losing.find((r) => r.times > 0 && what.includes(r.word));
    if (row) { row.times -= 1; if (row.how === 'request') throw new TypeError('fetch failed'); }
    const res = await really(url, opts);
    if (row) { await res.arrayBuffer(); throw new TypeError('fetch failed'); }
    return res;
  };
  const { db, initDb, MemoryAdapter, TOKEN_KEY } = await import(`${given.app}/core/db.js`);
  const t = await import(`${given.app}/core/scenes.js`);
  const social = await import(`${given.app}/core/social.js`);
  const as = (token) => drawer.setItem(TOKEN_KEY, token);
  const memory = async () => { await initDb({ inject: new MemoryAdapter() }); };
  if (given.token) { as(given.token); await initDb({ prefer: 'server' }); } else await memory();
  const say = (x) => { console.log(JSON.stringify(x)); process.exit(0); };
  /** A press that may fail: what it gave, or the words the DM reads. */
  const press = async (fn) => { try { const out = await fn(); return out; } catch (err) { return { failed: err.message, stored: err.stored }; } };
  const scene = async (id = 'scn-a') => db.get('scenes', id);
  const lines = async (type) => (await db.queryEvents({ type, limit: 0 })).map((e) => ({ id: e.id, hero: e.characterId || null, for: e.for, ...e.payload }));
  const roll = (n, more = {}) => ({ id: null, heroId: 'ann', approach: 'appeal', stance: 'sincere', find: null, token: null, help: false, claim: null, lean: null, attitude: null, ...more, n });
  const play = (now, move = roll(1), total = 30) => social.playTurn(now, move, { total }, rules).scene;
"""


def person(rid="npc-maren", **more):
    return {"id": rid, "name": rid[4:].title(), "shown": True, "campaignId": "camp-x", "disposition": 1, **more}


def ready(rid="scn-a", **more):
    return {"id": rid, "campaignId": "camp-x", "title": "The mill", "state": "ready", "cast": ["npc-maren", "npc-odo"], "speaker": "npc-maren",
            "after": "", "interest": 2, "patience": 3, "objections": [], "people": {}, "facts": [], "claims": [], "tokens": [], "heard": [],
            "turns": [], "rev": 0, "acts": [], "leans": {}, **more}


def move(i=1, hero="ann", scene="scn-a", **said):
    return {"id": f"mv-{hero}-{i}", "ts": f"2026-12-24T10:01:{i:02d}.000Z", "type": "social_move", "characterId": hero, "payload": {
        "sceneId": scene, "approach": "appeal", "stance": "sincere", "find": None, "help": False, "skill": "persuasion", "bonus": 5,
        "dice": [12, 7], "total": None, "claim": None, "say": None, "token": None, "lean": None, "added": None, "from": None,
        "throw": f"roll-{hero}-{i}", **said}}


FEEL = {"archetype": "keeper", "int": 10, "respect": 0, "fear": 0, "suspicion": 1, "motivations": [], "pitfalls": [], "gates": [], "reply": None}
PREP = {"approach": "prepare", "stance": None, "find": None, "skill": None, "bonus": None, "dice": None, "help": None, "throw": None,
        "token": {"kind": "prep", "text": "I read the ledger"}}


@unittest.skipUnless(shutil.which("node"), "node is not here")
@unittest.skipUnless((ROOT / "app/core/social.js").exists(), "the rules of a talk are not here")
class Node(Seated):
    CAMPAIGN = {"id": "camp-x", "name": "The Marsh", "active": True, "factions": [{"id": "f1", "name": "The Mill", "standing": 0, "public": True}]}

    def open(self):
        self.sandbox.write_record("campaigns", "camp-x", self.CAMPAIGN)
        for hero in ("ann", "bo"):
            self.sandbox.write_record("characters", hero, {"id": hero, "name": hero.title(), "campaignId": "camp-x"})
        got = table.open_table("DM", "camp-x")
        self.code, self.dm = got["code"], got["token"]
        self.ann, self.bo = self.sit("Ann", "ann"), self.sit("Bo", "bo")
        self.keep("npcs", person(), person("npc-odo", disposition=0))
        self.keep("scenes", ready())

    def keep(self, kind, *records):
        for rec in records:
            self.sandbox.write_record(kind, rec["id"], {"updatedAt": AT, **rec})

    def disk(self, kind, rid):
        return json.loads((self.sandbox.data / kind / f"{rid}.json").read_text(encoding="utf-8"))

    def send(self, *events, token=None):
        res = self.post("/api/events", list(events), token=token or self.ann)
        self.assertEqual(res.status, 200, res.raw)

    def node(self, body, token="dm", **given):
        """What `body` says, from a window of the DM's. `token` None: a browser's own store, with no server."""
        held = {"base": f"http://127.0.0.1:{self.port}", "app": (ROOT / "app").as_uri(),
                "token": getattr(self, token) if token else None, **given}
        done = subprocess.run(["node", "--input-type=module", "-e", SETUP + body], capture_output=True, text=True, encoding="utf-8",
                              timeout=60, input=json.dumps(held))
        self.assertEqual(done.returncode, 0, done.stderr[-3000:])
        self.assertTrue(done.stdout.strip(), done.stderr[-3000:])
        return json.loads(done.stdout.strip().splitlines()[-1])


class OneStep(Node):
    # Each step as a press: made with its mark, its answer lost, made again.
    STEPS = {
        "a turn": "(now) => play(now)",
        "a hand": "(now) => social.byHand(now, { interest: 1 }).scene",
        "a step back": "(now) => (now.turns.length ? social.takeBack(now).scene : now)",
        "a token": "(now) => ({ ...now, tokens: [...now.tokens, { id: `t${now.tokens.length}`, heroId: 'ann', kind: 'prep', text: 'x' }] })",
    }

    def test_each_step_once_whatever_is_lost(self):
        """'Not saved' is never said of what is in, and a press made again is not a second step."""
        got = self.node("""
          const steps = { 'a turn': (now) => play(now), 'a hand': (now) => social.byHand(now, { interest: 1 }).scene,
            'a step back': (now) => social.takeBack(now).scene,
            'a token': (now) => ({ ...now, tokens: [...now.tokens, { id: `t${now.tokens.length}`, heroId: 'ann', kind: 'prep', text: 'x' }] }) };
          const count = (s) => [s.turns.length, s.interest, s.tokens.length, s.rev];
          const out = {};
          const first = await t.goLive(await scene(), { rules });
          let now = await t.changeScene(first.scene, (s) => play(play(s)), { act: 'start' });
          for (const [name, fn] of Object.entries(steps)) for (const other of [false, true]) for (const [how, row] of Object.entries({
            nothing: [], 'the answer': [['PUT /api/scenes']], 'the answer, and no look': [['PUT /api/scenes'], ['GET /api/scenes', 'request', 2]],
            'the request': [['PUT /api/scenes', 'request']] })) {
            now = t.soundScene({ ...now, ...(await scene()) });
            const fresh = await t.changeScene(now, (s) => ({ ...s, tokens: [], interest: 2, patience: 3, turns: s.turns.length ? s.turns : [], before: s.before }));
            const was = count(await t.changeScene(fresh, (s) => (s.before ? s : play(s))));
            const from = await scene();
            const act = `${name}-${how}-${other}`;
            lose(...row);
            const a = await press(() => t.changeScene(from, fn, { act }));
            lose();
            // Another window saves something in between: the store's own look can then say nothing.
            if (other) await t.changeScene(await scene(), (s) => ({ ...s, title: `${act} seen` }));
            const b = await press(() => t.changeScene(from, fn, { act }));
            const after = await scene();
            now = after;
            const once = count(t.soundScene(fn(t.soundScene(from))));
            out[act] = [a.failed || null, b.failed || null, after.rev - from.rev, JSON.stringify(count(after).slice(0, 3)) === JSON.stringify(once.slice(0, 3)),
              after.acts.filter((x) => x === act).length];
          }
          say(out);""")
        self.assertEqual(len(got), 32)
        for name, (first, second, revs, once, marks) in got.items():
            what, how, other = name.split("-")
            with self.subTest(name):
                self.assertIsNone(second)
                self.assertEqual((once, marks, revs), (True, 1, 2 if other == "true" else 1))
                if how in ("nothing", "the answer"):
                    self.assertIsNone(first, "it is in, so nobody says that it is not")
                else:
                    self.assertIn("Not saved", first)

    def test_an_answer_lost_while_another_window_saves(self):
        """The save landed, another one after it, and then this window looks: the store shows neither as it was sent."""
        got = self.node("""
          let now = (await t.goLive(await scene(), { rules })).scene;
          const plain = globalThis.fetch;
          let once = true;
          globalThis.fetch = async (url, opts = {}) => {
            const res = await plain(url, opts);
            if (once && opts.method === 'PUT' && String(url).includes('/api/scenes/')) {
              once = false;
              const there = await (await really(String(url).split('?')[0], { headers: opts.headers })).json();
              await really(String(url).split('?')[0], { ...opts, body: JSON.stringify({ ...there, title: 'Another window', patience: 5, rev: there.rev + 1 }) });
              throw new TypeError('fetch failed');
            }
            return res;
          };
          const a = await press(() => t.changeScene(now, (s) => play(s), { act: 'one' }));
          const s = await scene();
          say([a.failed || null, s.turns.length, s.title, s.acts.filter((x) => x === 'one').length]);""")
        self.assertEqual(got, [None, 1, "Another window", 1])

    def test_two_windows_at_once_are_two_steps_in_a_row(self):
        got = self.node("""
          const now = (await t.goLive(await scene(), { rules })).scene;
          const old = structuredClone(now);
          const a = await t.changeScene(now, (s) => social.byHand(s, { patience: -1 }).scene);
          // From the copy that this window still has.
          const b = await t.changeScene(old, (s) => social.byHand(s, { interest: 1 }).scene);
          say([a.rev, b.rev, b.patience, b.interest, b.turns.length]);""")
        self.assertEqual(got, [2, 3, 2, 3, 2])

    def test_no_change_is_no_save(self):
        got = self.node("""
          const now = (await t.goLive(await scene(), { rules })).scene;
          sent.length = 0;
          const same = await t.changeScene(now, (s) => s);
          const none = await t.changeScene(now, () => null);
          const equal = await t.changeScene(now, (s) => structuredClone(s));
          say([same.rev, none.rev, equal.rev, sent.filter((w) => w.startsWith('PUT')).length, (await scene()).acts.length]);""")
        self.assertEqual(got, [1, 1, 1, 0, 1])

    def test_fifty_marks_and_the_last_ones(self):
        self.keep("scenes", ready(acts=[f"a{i}" for i in range(50)]))
        got = self.node("""
          await t.changeScene(await scene(), (s) => ({ ...s, title: 'x' }), { act: 'last' });
          const s = await scene();
          say([s.acts.length, s.acts[0], s.acts.at(-1)]);""")
        self.assertEqual(got, [50, "a1", "last"])

    def test_one_that_is_gone(self):
        got = self.node("""
          const now = await scene();
          await db.del('scenes', 'scn-a');
          const out = [];
          for (const fn of [() => t.useMove(now, { id: 'x', characterId: 'ann', payload: {} }, (s) => s), () => t.finish(now)]) {
            try { await fn(); out.push('fine'); } catch (err) { out.push([err.status, err.message]); }
          }
          say(out);""")
        self.assertEqual(got, [[404, "That talk is not here any more."]] * 2)

    def test_a_browsers_own_store(self):
        got = self.node("""
          await db.put('npcs', given.npc); await db.put('scenes', given.scene);
          const now = (await t.goLive(await scene(), { rules })).scene;
          const old = structuredClone(now);
          await t.changeScene(old, (s) => play(s), { act: 'one' });
          await t.changeScene(old, (s) => play(s), { act: 'one' });
          await t.changeScene(old, (s) => social.byHand(s, { patience: 1 }).scene, { act: 'two' });
          const s = await scene();
          say([s.turns.length, s.rev, s.acts.slice(-2)]);""", token=None, npc=person(), scene=ready(cast=["npc-maren"]))
        self.assertEqual(got, [2, 3, ["one", "two"]])


class Opening(Node):
    def test_opened_twice_is_opened_once(self):
        got = self.node("""
          const now = await scene();
          lose(['PUT /api/scenes'], ['GET /api/scenes/', 'request', 2]);
          const a = await press(() => t.goLive(now, { act: 'open', rules }));
          lose();
          const b = await t.goLive(now, { act: 'open', rules });
          const c = await t.goLive(now, { act: 'other', rules });
          const s = await scene();
          say([a.failed ? 'lost' : 'in', b.refused, b.scene.state, c.refused, s.rev, s.liveAt === b.scene.liveAt, typeof s.liveAt, Object.keys(s.people), s.objections.length > 0]);""")
        self.assertEqual(got, ["lost", None, "live", "not_ready", 1, True, "string", ["npc-maren", "npc-odo"], True])

    def test_the_people_are_as_they_are_now(self):
        self.keep("npcs", person(social={"archetype": "zealot", "int": 14, "respect": 3, "motivations": [
            {"id": "m1", "text": "The mill", "approach": "appeal", "found": True}]}))
        got = self.node("""const s = (await t.goLive(await scene(), { rules })).scene;
          say([s.people['npc-maren'].respect, s.people['npc-maren'].int, s.people['npc-maren'].motivations[0].found, s.people['npc-odo'].trust]);""")
        self.assertEqual(got, [3, 14, True, 0])

    def test_one_at_a_time_and_not_before_the_last_is_written_down(self):
        self.keep("scenes", ready("scn-b", cast=["npc-maren"]), ready("scn-c", campaignId="camp-other"), ready("scn-d", cast=["npc-gone"]))
        got = self.node("""
          const open = async (id) => (await t.goLive(await scene(id), { rules })).refused;
          const out = [await open('scn-a'), await open('scn-b'), await open('scn-c')];
          const a = await scene();
          await t.changeScene(a, (s) => ({ ...s, state: 'done', due: { people: [], end: true } }));
          out.push(await open('scn-b'));
          await t.changeScene(await scene(), ({ due, ...s }) => s);
          out.push(await open('scn-d'), await open('scn-b'));
          say(out);""")
        self.assertEqual(got, [None, "other_live", None, "due", "nobody", None])


class Moves(Node):
    USE = "(now) => play(now, t.moveFor(now, { ...line.payload, heroId: line.characterId, id: line.id }))"

    def test_use_it_once(self):
        self.keep("scenes", ready(state="live", people={"npc-maren": {"name": "Maren", **FEEL, "trust": 0, "affection": 0, "start": 0}}, liveAt=AT, cast=["npc-maren"],
                                  objections=[{"id": "o1", "text": "Who pays?", "tags": [], "shown": True, "answered": False}]))
        self.send(move(1), move(2), move(3, **PREP))
        self.send(move(1, "bo"), token=self.bo)
        got = self.node("""
          const all = await db.queryEvents({ type: 'social_move', limit: 0 });
          const now = await scene();
          const wait = t.waiting(all, t.soundScene(now)).map((e) => e.id);
          const line = all.find((e) => e.id === 'mv-ann-2');
          const old = all.find((e) => e.id === 'mv-ann-1');
          const fn = """ + self.USE + """;
          const newer = await t.useMove(now, old, fn, { act: 'old' });
          lose(['PUT /api/scenes']);
          const a = await press(() => t.useMove(now, line, fn, { act: 'use' }));
          lose();
          const b = await t.useMove(now, line, fn, { act: 'use' });
          const c = await t.useMove(now, line, fn, { act: 'another window' });
          const d = await t.passMove(now, line);
          const s = await scene();
          say([wait, [newer.refused, newer.line.id], a.failed || null, b.refused, c.refused, d.refused, s.turns.map((x) => [x.heroId, x.moveId]),
            s.heard, t.waiting(all, s).map((e) => e.id)]);""")
        self.assertEqual(got[0], ["mv-ann-2", "mv-ann-3", "mv-bo-1"], "of each hero the newest roll and the newest thing prepared")
        self.assertEqual(got[1:6], [["newer", "mv-ann-2"], None, None, "used", "used"])
        self.assertEqual(got[6], [["ann", "mv-ann-2"]])
        self.assertEqual(got[7], [{"id": "mv-ann-1", "heroId": "ann", "what": "passed", "throw": "roll-ann-1"},
                                  {"id": "mv-ann-2", "heroId": "ann", "what": "done", "throw": "roll-ann-2"}])
        self.assertEqual(got[8], ["mv-ann-3", "mv-bo-1"])

    def test_two_windows_and_one_move(self):
        self.send_live()
        got = self.node("""
          const all = await db.queryEvents({ type: 'social_move', limit: 0 });
          const now = await scene(); const line = all[0];
          const both = await Promise.all(['one', 'two'].map((act) => t.useMove(now, line, """ + self.USE + """, { act })));
          const s = await scene();
          say([both.map((x) => x.refused).sort(), s.turns.length, s.heard.length]);""")
        self.assertEqual(got, [[None, "used"], 1, 1], "whichever was first")

    def send_live(self, *lines):
        self.keep("scenes", ready(state="live", people={"npc-maren": {"name": "Maren", **FEEL, "trust": 0, "affection": 0, "start": 0}}, liveAt=AT, cast=["npc-maren"],
                                  objections=[{"id": "o1", "text": "Who pays?", "tags": [], "shown": True, "answered": False}]))
        self.send(*(lines or [move(1)]))

    def test_the_same_throw_sent_anew(self):
        """Before the DM looks, the newer one stands for both. After it, the dice are played."""
        self.send_live(move(1), move(2, throw="roll-ann-1", stance="pressing"))
        got = self.node("""
          const all = await db.queryEvents({ type: 'social_move', limit: 0 });
          const now = t.soundScene(await scene());
          const line = all[1];
          const wait = t.waiting(all, now).map((e) => e.id);
          await t.useMove(now, line, """ + self.USE + """);
          const s = await scene();
          // One that was on its way when the DM pressed.
          const late = { ...all[0], id: 'mv-ann-9' };
          const other = { ...late, characterId: 'bo' };
          const played = (await t.useMove(s, late, (x) => play(x))).refused;
          const back = await t.changeScene(s, (x) => social.takeBack(x).scene);
          say([wait, t.waiting([...all, late], s).map((e) => e.id), played,
            t.waiting([...all, other], s).map((e) => e.characterId), t.waiting(all, back).map((e) => e.id)]);""")
        self.assertEqual(got, [["mv-ann-2"], [], "used", ["bo"], ["mv-ann-2"]], "a turn that is taken back is a move that waits")

    def test_one_the_rules_refuse_waits_on(self):
        self.send_live()
        got = self.node("""
          const [line] = await db.queryEvents({ type: 'social_move', limit: 0 });
          const out = await t.useMove(await scene(), line, (s) => s);
          say([out.scene.heard, out.scene.rev]);""")
        self.assertEqual(got, [[], 0])

    def test_put_aside(self):
        self.send_live(move(1), move(2), move(3, **PREP))
        got = self.node("""
          const all = await db.queryEvents({ type: 'social_move', limit: 0 });
          const now = t.soundScene(await scene());
          const out = await t.passMove(now, all[1], { act: 'no' });
          await t.passMove(now, all[1], { act: 'no' });
          say([out.refused, (await scene()).heard.map((h) => [h.id, h.what]), t.waiting(all, out.scene).map((e) => e.id)]);""")
        self.assertEqual(got, [None, [["mv-ann-1", "passed"], ["mv-ann-2", "passed"]], ["mv-ann-3"]])

    def test_a_phone_sends_it_twice(self):
        self.keep("scenes", ready(state="live", liveAt=AT))
        got = self.node("""
          const mine = { id: 'mv-1', approach: 'appeal', stance: 'sincere', skill: 'persuasion', bonus: 3, dice: [4, 9], throw: 'r1', token: { kind: 'prep', text: 'x', tags: ['law'] } };
          lose(['POST /api/events'], ['GET /api/events', 'request', 9]);
          const a = await press(() => t.sendMove({ id: 'scn-a' }, mine, 'ann'));
          lose();
          await t.sendMove({ id: 'scn-a' }, mine, 'ann');
          const no = await press(() => t.sendMove({ id: 'scn-a' }, { ...mine, id: 'mv-2', dice: null }, 'ann'));
          say([a.failed, no.failed, (await db.queryEvents({ type: 'social_move', limit: 0 })).map((e) => [e.id, e.payload.token])]);""", token="ann")
        self.assertIn("server is not answering", got[0])
        self.assertEqual(got[1:], ["That is not a roll.", [["mv-1", {"kind": "prep", "text": "x"}]]])


class TheEnd(Node):
    """finish(), with each of its saves lost in turn."""

    def setUp(self):
        super().setUp()
        self.send({"id": "s1", "ts": AT, "type": "secret_learned", "characterId": "ann", "campaignId": "camp-x", "v": 2, "for": "party",
                   "payload": {"what": "Her brother owes", "threadKey": "k1"}})
        self.send({"id": "s2", "ts": AT, "type": "secret_learned", "characterId": "ann", "campaignId": "camp-x", "v": 2, "for": "me",
                   "payload": {"what": "MINEALONE"}})
        self.learned = [json.loads(x) for x in (self.sandbox.data / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.keep("scenes", ready(state="live", liveAt=AT, interest=5, people={
            "npc-maren": {"name": "Maren", **FEEL, "trust": 3, "affection": 1, "start": 0},
            "npc-odo": {"name": "Odo", **FEEL, "trust": -3, "affection": 0, "start": 0}}, turns=[
                {"n": 1, "heroId": "ann", "token": {"id": "s1", "kind": "secret", "text": "Her brother owes"}, "moveId": "mv-1", "replies": {}},
                {"n": 2, "heroId": "ann", "token": {"id": "s2", "kind": "secret", "text": "MINEALONE"}, "moveId": "mv-2", "replies": {}},
                {"n": 3, "heroId": "bo", "token": {"id": "t9", "kind": "secret", "text": "made up"}, "moveId": None, "replies": {}}]))

    END = "{ how: 'party', deal: 4, faction: 'f1', rumour: 'Word is out', tell: true, people: {} }"

    def left(self):
        """All that a talk leaves behind."""
        rows = [e for e in self.get("/api/events?limit=0&own=*", token=self.dm).body if e["type"] != "secret_learned"]
        camp = self.disk("campaigns", "camp-x")
        scene = self.disk("scenes", "scn-a")
        return {"regard": [self.disk("npcs", i)["disposition"] for i in ("npc-maren", "npc-odo")],
                "talks": [[t["id"] for t in self.disk("npcs", i).get("social", {}).get("talks", [])] for i in ("npc-maren", "npc-odo")],
                "standing": camp["factions"][0]["standing"], "of": camp.get("talks"), "lines": sorted(e["id"] for e in rows),
                "due": scene.get("due"), "state": scene["state"], "end": scene["end"]["deal"]}

    ALL = {"regard": [2, -1], "talks": [["scn-a"], ["scn-a"]], "of": {"f1": ["scn-a"]}, "due": None, "state": "done", "end": 4,
           "lines": ["scn-a:end", "scn-a:faction", "scn-a:r0", "scn-a:r1", "scn-a:rumour", "scn-a:s1", "scn-a:s2"], "standing": 1}

    def test_all_of_it(self):
        got = self.node(f"""const out = await t.finish(await scene(), {self.END}, {{ rules }});
          say([out.refused, out.gone, out.scene.due ?? null, await lines('secret_used'), await lines('npc_relationship'), await lines('social_end'), await lines('rumour_heard')]);""")
        self.assertEqual(self.left(), self.ALL)
        self.assertEqual(got[:3], [None, [], None])
        self.assertEqual([(e["hero"], e["for"], e["what"], e["threadKey"]) for e in got[3]],
                         [("ann", "party", "Her brother owes", "k1"), ("ann", "dm", "MINEALONE", "MINEALONE")])
        self.assertEqual([(e["name"], e["delta"], e["disposition"]) for e in got[4]], [("Maren", 1, 2), ("Odo", -1, -1)])
        self.assertEqual([(e["title"], e["npcIds"], e["deal"], e["how"], e["turns"]) for e in got[5]], [("The mill", ["npc-maren", "npc-odo"], 4, "party", 3)])
        self.assertEqual([e["threadKey"] for e in got[6]], ["rumour:scn-a"])
        # What the other player is sent of it.
        self.assertNotIn(b"MINEALONE", self.get("/api/events?limit=0", token=self.bo).raw)
        self.assertNotIn("talks", self.get("/api/campaigns/camp-x", token=self.bo).body)

    def test_the_secrets_are_those_of_the_talk_as_it_is_stored(self):
        """Another window played one, or took it back, and this one had not heard of it."""
        whole = self.disk("scenes", "scn-a")
        for name, held, stored, want in (("played since", [], whole["turns"], ["scn-a:s1", "scn-a:s2"]), ("taken back since", whole["turns"], [], [])):
            with self.subTest(name):
                self.keep("scenes", {**whole, "turns": held, "rev": 1})
                old = self.disk("scenes", "scn-a")
                self.keep("scenes", {**whole, "turns": stored, "rev": 2, "acts": ["elsewhere"]})
                (self.sandbox.data / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in self.learned), encoding="utf-8")
                got = self.node(f"""const out = await t.finish(given.old, {self.END}, {{ rules }});
                  const hand = t.handOf({{ events: await db.queryEvents({{ limit: 0, own: '*' }}), heroId: 'ann' }}).map((x) => x.id);
                  say([out.refused, out.scene.turns.length, (await lines('secret_used')).map((e) => e.id).sort(), hand.includes('s1')]);""", old=old)
                self.assertEqual(got, [None, len(stored), want, not want])

    def test_nobody_uses_up_another_heros_secret(self):
        # Bo's secret under an id of its own, and another under the id that one of Ann's has.
        for rid, key in (("s7", "k7"), ("s1", "k8")):
            self.send({"id": rid, "ts": AT, "type": "secret_learned", "characterId": "bo", "campaignId": "camp-x", "v": 2, "for": "party",
                       "payload": {"what": "The abbot is dead", "threadKey": key}}, token=self.bo)
        turns = [{"n": n, "heroId": "ann", "token": {"id": rid, "kind": "secret", "text": "I have seen the ledger"}, "moveId": f"mv-{n}", "replies": {}}
                 for n, rid in ((1, "s7"), (2, "s1"))]
        self.keep("scenes", {**self.disk("scenes", "scn-a"), "turns": turns})
        got = self.node(f"await t.finish(await scene(), {self.END}, {{ rules }}); say(await lines('secret_used'));")
        self.assertEqual([(e["id"], e["hero"], e["what"], e["threadKey"]) for e in got], [("scn-a:s2", "ann", "Her brother owes", "k1")])

    def test_each_save_lost_and_pressed_again(self):
        """The answer lost, or the request, at every one of them; gone on in the same window, or in one that has only the talk."""
        saves = [w for w in self.node(f"""await t.finish(await scene(), {self.END}, {{ rules }});
          say(sent.filter((w) => !w.startsWith('GET')).map((w) => w.slice(0, 400)));""")]
        self.assertEqual(self.left(), self.ALL)
        self.assertGreater(len(saves), 12)
        for n in range(len(saves)):
            for how in ("answer", "request"):
                with self.subTest(saves[n][:60], n=n, how=how):
                    self.tearDown()
                    self.setUp()
                    got = self.node(f"""
                      let left = given.n; let broken = true;
                      const plain = globalThis.fetch;
                      globalThis.fetch = async (url, opts = {{}}) => {{
                        const saves = opts.method && opts.method !== 'GET';
                        // Once it is lost nobody answers at all, until the DM presses again.
                        if (broken && left < 0) throw new TypeError('fetch failed');
                        if (saves && broken && left-- === 0) {{
                          if (given.how === 'answer') await plain(url, opts);
                          throw new TypeError('fetch failed');
                        }}
                        return plain(url, opts);
                      }};
                      const from = await scene();
                      const a = await press(() => t.finish(from, {self.END}, {{ act: 'end', rules }}));
                      broken = false;
                      say([Boolean(a.failed), (await scene()).state]);""", n=n, how=how)
                    self.assertEqual(got[0], True)
                    if got[1] == "live":
                        self.node(f"say((await t.finish(await scene(), {self.END}, {{ act: 'end', rules }})).refused);")
                    else:
                        self.node("say((await t.finish({ id: 'scn-a' })).refused);")
                    self.assertEqual(self.left(), self.ALL)
        # And once more, when all is written: nothing.
        self.node("await t.finish({ id: 'scn-a' }); say((await t.finish(await scene(), { how: 'party' }, { rules })).refused);")
        self.assertEqual(self.left(), self.ALL)

    def test_pressed_again_in_the_window_that_lost_it(self):
        for word in ("PUT /api/scenes", "PUT /api/npcs", "PUT /api/campaigns", "POST /api/events"):
            with self.subTest(word):
                self.tearDown()
                self.setUp()
                got = self.node(f"""const from = await scene();
                  lose([given.word]);
                  const a = await press(() => t.finish(from, {self.END}, {{ act: 'end', rules }}));
                  const b = await press(() => t.finish(from, {self.END}, {{ act: 'end', rules }}));
                  say([a.failed || null, b.failed || null]);""", word=word)
                self.assertEqual(got, [None, None], "it was in, and nobody said that it was not")
                self.assertEqual(self.left(), self.ALL)

    def test_the_ticks_go_with_it(self):
        """One regard left as it was and no rumour, gone on from another window: the ticks are in the talk."""
        self.node("""
          lose(['PUT /api/npcs', 'request', 9]);
          await press(() => t.finish(t.soundScene({ ...given.s, id: 'scn-a' }), { how: 'party', deal: 4, faction: null, rumour: 'Word', tell: false,
            people: { 'npc-odo': false } }, { rules }));
          say(1);""", s=self.disk("scenes", "scn-a"))
        due = self.disk("scenes", "scn-a")["due"]
        self.assertEqual((due["people"], due["faction"], due["rumour"]), ([{"id": "npc-maren", "by": 1}, {"id": "npc-odo", "by": 0}], None, None))
        self.node("say((await t.finish({ id: 'scn-a' })).refused);")
        left = self.left()
        self.assertEqual((left["regard"], left["talks"], left["standing"], left["lines"]),
                         ([2, 0], [["scn-a"], ["scn-a"]], 0, ["scn-a:end", "scn-a:r0", "scn-a:s1", "scn-a:s2"]))
        self.assertEqual(self.disk("npcs", "npc-odo")["social"]["trust"], -3, "how they feel is written down all the same")

    def test_an_end_and_a_turn_at_once(self):
        got = self.node(f"""
          const from = await scene(); const old = structuredClone(from);
          await t.finish(from, {self.END}, {{ rules }});
          let why = null;
          const s = await t.changeScene(old, (now) => {{ const out = social.playTurn(now, roll(1), {{ total: 20 }}, rules); why = out.refused; return out.refused ? now : out.scene; }});
          say([why, s.state, s.turns.length]);""")
        self.assertEqual(got, ["not_live", "done", 3])

    def test_somebody_who_is_gone_or_back(self):
        got = self.node(f"""
          const maren = await db.get('npcs', 'npc-maren');
          await db.del('npcs', 'npc-odo');
          const out = await t.finish(await scene(), {self.END}, {{ rules }});
          say([out.gone, out.scene.due ?? null, (await lines('npc_relationship')).map((e) => e.name)]);""")
        self.assertEqual(got, [["Odo"], None, ["Maren"]])

    def test_a_faction_or_a_campaign_that_is_gone(self):
        self.keep("campaigns", {**self.CAMPAIGN, "factions": []})
        self.assertIsNone(self.node(f"say((await t.finish(await scene(), {self.END}, {{ rules }})).scene.due ?? null);"))
        self.assertNotIn("scn-a:faction", [e["id"] for e in self.get("/api/events?limit=0", token=self.dm).body])

    def test_a_regard_that_is_at_its_end_is_not_said_to_move(self):
        self.keep("npcs", person(disposition=5), person("npc-odo", disposition=-5))
        self.node(f"say((await t.finish(await scene(), {self.END}, {{ rules }})).refused);")
        left = self.left()
        self.assertEqual((left["regard"], [i for i in left["lines"] if ":r" in i and "rumour" not in i]), ([5, -5], []))

    def test_somebody_they_have_not_met_is_in_no_line(self):
        self.keep("npcs", person("npc-odo", shown=False, disposition=0))
        self.node(f"say((await t.finish(await scene(), {self.END}, {{ rules }})).refused);")
        self.assertEqual(self.disk("npcs", "npc-odo")["disposition"], -1)
        self.assertNotIn(b"Odo", self.get("/api/events?limit=0", token=self.bo).raw)
        self.assertNotIn("scn-a:r1", [e["id"] for e in self.get("/api/events?limit=0", token=self.dm).body])

    def test_an_older_talk_written_after_a_newer_one(self):
        """A was cut off, B went ahead by a copy, A goes on: its regard once, and how they feel is B's."""
        later = {**self.disk("scenes", "scn-a"), "id": "scn-b", "liveAt": "2026-12-24T12:00:00.000Z", "turns": []}
        for p in later["people"].values():
            p.update(trust=5, affection=0)
        self.node("""lose(['PUT /api/npcs', 'request', 9]);
          await press(() => t.finish(t.soundScene(given.s), """ + self.END + """, { rules })); say(1);""", s=self.disk("scenes", "scn-a"))
        self.keep("scenes", ready("scn-c"), later)
        got = self.node(f"""const c = await t.goLive(await scene('scn-c'), {{ rules }});
          await t.finish(await scene('scn-b'), {self.END}, {{ rules }});
          await t.finish({{ id: 'scn-a' }}); await t.finish({{ id: 'scn-a' }});
          say(c.refused);""")
        self.assertIn(got, ("due", "other_live"))
        maren = self.disk("npcs", "npc-maren")
        self.assertEqual((maren["disposition"], maren["social"]["trust"], [t["id"] for t in maren["social"]["talks"]]), (3, 5, ["scn-b", "scn-a"]))
        camp = self.disk("campaigns", "camp-x")
        self.assertEqual((camp["factions"][0]["standing"], camp["talks"]), (2, {"f1": ["scn-b", "scn-a"]}))
        ids = [e["id"] for e in self.get("/api/events?limit=0", token=self.dm).body]
        self.assertEqual((len(ids), len(set(ids))), (len(set(ids)), len(ids)))

    # Another window that gets there just before this one's save of `word`.
    BEFORE = """
      const plain = globalThis.fetch; let first = true;
      globalThis.fetch = async (url, opts = {}) => {
        if (first && opts.method === given.on[0] && String(url).includes(given.on[1])) { first = false; await other((path, more = {}) => really(`${given.base}${path}`, { headers: opts.headers, ...more }).then((r) => r.json())); }
        return plain(url, opts);
      };
    """

    def test_two_presses_at_once(self):
        got = self.node(f"""const from = await scene();
          const out = await Promise.all([t.finish(from, {self.END}, {{ act: 'end', rules }}), t.finish(structuredClone(from), {self.END}, {{ act: 'end', rules }}), ]);
          say(out.map((x) => [x.refused, x.scene.due ?? null]));""")
        self.assertEqual(got, [[None, None]] * 2)
        self.assertEqual(self.left(), self.ALL)

    def test_another_window_wrote_the_standing_first(self):
        self.node(self.BEFORE + f"""async function other(api) {{ const c = await api('/api/campaigns/camp-x');
          c.factions[0].standing = 1; c.talks = {{ f1: ['scn-a'] }}; await api('/api/campaigns/camp-x', {{ method: 'PUT', body: JSON.stringify(c) }}); }}
          say((await t.finish(await scene(), {self.END}, {{ rules }})).refused);""", on=["PUT", "/api/campaigns/"])
        self.assertEqual(self.left(), self.ALL)

    def test_somebody_is_removed_just_before(self):
        got = self.node(self.BEFORE + f"""async function other(api) {{ await api('/api/npcs/npc-odo', {{ method: 'DELETE' }}); }}
          const out = await t.finish(await scene(), {self.END}, {{ rules }}); say([out.gone, out.scene.due ?? null]);""", on=["PUT", "/api/npcs/npc-odo"])
        self.assertEqual(got, [["Odo"], None])
        self.assertFalse((self.sandbox.data / "npcs/npc-odo.json").exists(), "and they do not come back by it")

    def test_left_as_it_is_while_it_is_written(self):
        got = self.node(self.BEFORE + f"""async function other(api) {{ const {{ due, ...s }} = await api('/api/scenes/scn-a');
          await api('/api/scenes/scn-a', {{ method: 'PUT', body: JSON.stringify({{ ...s, rev: s.rev + 1 }}) }}); }}
          const out = await t.finish(await scene(), {self.END}, {{ rules }}); say(out.scene.due ?? null);""", on=["PUT", "/api/npcs/npc-maren"])
        self.assertIsNone(got)
        left = self.left()
        self.assertEqual((left["due"], left["standing"], [i for i in left["lines"] if i != "scn-a:r0"]), (None, 0, []))

    def test_left_as_it_is(self):
        """The DM leaves it in one window while another writes on: what was left is not taken up again."""
        got = self.node("""
          lose(['PUT /api/campaigns', 'request', 9]);
          await press(() => t.finish(t.soundScene(given.s), """ + self.END + """, { rules }));
          lose();
          await t.changeScene(await scene(), ({ due, ...s }) => s);
          const out = await t.finish({ id: 'scn-a' });
          say([out.refused, out.scene.due ?? null, (await lines('social_end')).length]);""", s=self.disk("scenes", "scn-a"))
        self.assertEqual(got, [None, None, 0])


class ARecordThatIsBroken(Node):
    WRONG = (5, "x", True, None, [], {}, [5], [None], {"a": 1}, [[1]], [{"id": 5, "text": {}, "tags": "x"}], {"npc-maren": 3}, {"npc-maren": {"motivations": "x", "name": []}})

    def broken(self):
        good = {**ready(state="live"), "people": {"npc-maren": {"name": "Maren", "trust": 1}}, "end": {"how": "x", "deal": 1, "id": "no"}, "due": {"end": True},
                "before": {"interest": 1}, "flat": False, "simple": False, "showInterest": True, "helped": False, "liveAt": AT, "sessionId": "s"}
        return [(k, v, {**good, k: v}) for k in good if k != "id" for v in self.WRONG]

    def test_every_field_of_the_wrong_kind(self):
        """The talk opens, plays a turn and ends, whatever is in it."""
        rows = self.broken()
        got = self.node("""
          const lists = ['cast', 'objections', 'facts', 'claims', 'tokens', 'heard', 'turns', 'acts'];
          say(given.rows.map((r) => {
            try {
              const was = JSON.stringify(r);
              const s = t.soundScene(r);
              if (JSON.stringify(r) !== was) return 'changed the one it was given';
              if (!lists.every((k) => Array.isArray(s[k]))) return 'a list is missing';
              for (const o of s.objections) o.tags.length;
              t.waiting([], s); t.moveFor(s, { heroId: 'ann' }); t.mayPrepare([s], ['ann'], 's'); t.scenesOf([r, null, 5], s.campaignId);
              if (s.state === 'live' && s.speaker) { const out = play(s); social.endOf(out, { how: 'party' }, rules); social.takeBack(out); }
              return null;
            } catch (err) { return err.stack; }
          }));""", rows=[r for _, _, r in rows])
        self.assertEqual([(k, v, why) for (k, v, _), why in zip(rows, got) if why], [])

    def test_the_server_and_the_app_judge_alike(self):
        """What the server saves is read whole; of what it refuses the app reads the rest."""
        rows = self.broken()
        got = self.node("""
          const { soundAs } = await import(`${given.app}/core/db.js`);
          say(given.rows.map((r) => { const s = t.soundScene(r); return Object.keys(r).filter((k) => JSON.stringify(soundOnly(s, k)) !== JSON.stringify(soundOnly(r, k))); }));
          function soundOnly(x, k) { return x[k] ?? null; }""", rows=[r for _, _, r in rows])
        for (key, value, rec), dropped in zip(rows, got):
            wrong = shape.wrong_in(rec, shape.SCENE)
            if wrong:
                self.assertIn(key, dropped, f"{key}={value!r}: the server refuses it and the app keeps it")

    def test_a_person(self):
        rows = [person(social=v) for v in (5, "x", [], {"trust": {}, "archetype": "keeper"}, {"motivations": "x", "talks": 3}, None)]
        got = self.node("""say(given.rows.map((r) => {
          const p = t.soundPerson(r);
          const s = social.openScene(t.soundScene(given.scene), { 'npc-maren': p }, rules);
          return [s.refused, s.scene.people['npc-maren'].trust]; }));""", rows=rows, scene=ready())
        kept = self.node("say(given.rows.map((r) => t.soundPerson(r).social ?? null));", rows=rows)
        self.assertEqual(got, [[None, 1]] * len(rows), "as warm as their regard says, and nothing else is known")
        self.assertEqual(kept[3], {"archetype": "keeper"})


if __name__ == "__main__":
    unittest.main()
