"""What the server says of talks, for the G5 collector.

tools/g5_collect.mjs hands this one JSON object on standard input:

    {"break": null, "campaign": "...", "heroes": {...}, "wake": {...},
     "routes": [a case, ...], "posts": {"before": [...], "asks": [...]}}

and reads back {"routes": [...], "posts": [...]}, an answer for each thing
asked, in order. Where the server gave none, the answer has `error` with its
words, and null where the answer should stand.

EACH CASE HAS A DATA FOLDER OF ITS OWN and one run of the shipped server on a
free port of 127.0.0.1; the folder is removed at the end. What stands is saved
first, the table is opened, `since` is read, the case writes what it has to and
no more, and only then are its requests asked. No rule is held here: what is
written, what is asked and which words are a secret comes from the collector.

`break` is "leak": the rule for scenes gives the Suspicion and every objection
as well, and people have no rule at all.
"""
from __future__ import annotations

import contextlib
import http.client
import json
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
for folder in (HERE, HERE.parent):
    sys.path.insert(0, str(folder))

import connectors   # noqa: E402
import serve        # noqa: E402
import spend        # noqa: E402
import table        # noqa: E402


class Quiet(serve.Handler):
    _quiet = True


def broken(word: str | None) -> None:
    """Take two locks off, for a run that is meant to be seen to fail."""
    if word != "leak":
        return
    rule = table.PLAYER_SEES["scenes"]

    def leaky(record, profile):
        out = rule(record, profile)
        if not isinstance(out, dict) or out is record:
            return out
        who = (record.get("people") or {}).get(record.get("speaker")) or {}
        return {**out, "suspicion": who.get("suspicion"), "objections": record.get("objections")}

    table.PLAYER_SEES["scenes"] = leaky
    table.PLAYER_SEES["npcs"] = table.OPEN
    table.HIDES_WHOLE = table.HIDES_WHOLE - {"npcs"}


@contextlib.contextmanager
def running():
    """The shipped server on a folder of its own. Gives the port and the folder."""
    top = Path(tempfile.mkdtemp(prefix="toon-anvil-g5-test-"))
    data = top / "data"
    data.mkdir()
    # The first copy of a new day starts a tidying in the background. This day is begun already.
    (data / "copies" / serve.day_of(time.time())).mkdir(parents=True)
    serve.DATA, serve.EVENT_LOG = data, data / "events.jsonl"
    table.TABLE, table.ROOT = data / "table.json", top
    connectors.SECRETS, spend.LEDGER = top / "secrets.json", data / "spend.jsonl"
    serve._rev = 0
    serve._changes.clear()
    srv = serve.Server(("127.0.0.1", 0), Quiet)
    thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    try:
        yield srv.server_address[1], data
    finally:
        # The streams that were read to their end sit and wait: one more change, and each finds nobody there.
        serve.bump("characters")
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5)
        shutil.rmtree(top, ignore_errors=True)


def ask(port: int, method: str, path: str, body=None, token: str | None = None) -> tuple[int, str]:
    head = {"Content-Type": "application/json", **({"X-Toon-Token": token} if token else {})}
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        conn.request(method, path, body=None if body is None else json.dumps(body).encode("utf-8"), headers=head)
        res = conn.getresponse()
        return res.status, res.read().decode("utf-8", "replace")
    finally:
        conn.close()


def must(port: int, method: str, path: str, body=None, token: str | None = None) -> dict:
    status, raw = ask(port, method, path, body, token)
    if status != 200:
        raise RuntimeError(f"{method} {path} gave {status}: {raw[:200]}")
    return json.loads(raw)


def set_out(port: int, plan: dict, before: list) -> dict:
    """What stands before a case, and a table with a DM and two players. The tokens."""
    for kind, rec in before:
        must(port, "PUT", f"/api/{kind}/{rec['id']}", rec)
    for rec in (*plan["heroes"].values(), plan["wake"]):
        must(port, "PUT", f"/api/characters/{rec['id']}", rec)
    dm = must(port, "POST", "/api/table/open", {"name": "DM", "campaignId": plan["campaign"], "campaignName": "The Long Road"})
    out = {"dm": dm["token"], "everybody": dm["token"], "unseated": None}
    for who, rec in plan["heroes"].items():
        out[who] = must(port, "POST", "/api/table/join", {"code": dm["code"], "name": f"Seat {who}"})["token"]
        must(port, "POST", "/api/table/claim", {"characterId": rec["id"]}, out[who])
    # The evening has its name already. One of the server's own making is another in every run.
    held = json.loads(table.TABLE.read_text(encoding="utf-8"))
    table.TABLE.write_text(json.dumps({**held, "sessionId": "s-g5"}), encoding="utf-8")
    return out


# --------------------------------------------------------------------------
# what is read
# --------------------------------------------------------------------------

def stream(port: int, path: str, token: str | None, wake) -> tuple[int, str]:
    """Every frame up to and with the first about the change made by `wake`, or what came in 4 seconds."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
    got = b""
    try:
        conn.request("GET", path, headers={"X-Toon-Token": token} if token else {})
        res = conn.getresponse()
        if res.status != 200:
            return res.status, res.read().decode("utf-8", "replace")
        frames = 0
        with contextlib.suppress(TimeoutError, OSError):
            while frames < 6:
                line = res.readline()
                if not line:
                    break
                got += line
                if not line.startswith(b"data: "):
                    continue
                frames += 1
                if frames == 1:
                    wake()
                elif b'"characters"' in line:
                    break
        return res.status, got.decode("utf-8", "replace")
    finally:
        conn.close()


def one_case(plan: dict, case: dict) -> dict:
    out = {"since": None, "opened": None, "closed": None, "told": None, "answers": []}
    with running() as (port, data):
        token = set_out(port, plan, case["before"])
        out["since"] = must(port, "GET", "/api/changes?since=0", None, token["dm"])["rev"]
        for w in case["writes"]:
            if w.get("told"):
                status, raw = ask(port, w["method"], w["path"], w["body"], token[w.get("by", "dm")])
                if status != 200:
                    out["told"] = f"the server took no {w['body']['type']}: {status} {raw[:200]}"
                continue
            answer = must(port, w["method"], w["path"], w["body"], token["dm"])
            if w.get("mark"):
                out[w["mark"]] = answer["rev"]
        if case["damage"]:
            path = data / "scenes" / f"{case['damage']}.json"
            path.write_text(path.read_text(encoding="utf-8")[:-40], encoding="utf-8")
        turn = 0

        def wake():
            nonlocal turn
            turn += 1
            rec = plan["wake"]
            must(port, "PUT", f"/api/characters/{rec['id']}", {**rec, "hp": {"current": turn, "temp": 0}}, token["dm"])

        for q in case["asks"]:
            path = q["path"].replace("{since}", str(out["since"]))
            try:
                if path.startswith("/api/stream"):
                    status, raw = stream(port, path, token[q["reader"]], wake)
                else:
                    status, raw = ask(port, "GET", path, None, token[q["reader"]])
                twin = None
                if q["twin"]:
                    got = ask(port, "GET", path.replace(q["twin"]["from"], q["twin"]["to"]), None, token[q["reader"]])
                    twin = {"status": got[0], "raw": got[1]}
                out["answers"].append({"path": path, "status": status, "raw": raw, "twin": twin})
            except Exception as err:  # noqa: BLE001 - whatever it is, the row says it
                out["answers"].append({"path": path, "error": f"the server gave no answer: {type(err).__name__}: {err}"})
    return out


def routes(plan: dict) -> list:
    out = []
    for case in plan["routes"]:
        try:
            out.append(one_case(plan, case))
        except Exception as err:  # noqa: BLE001 - the case could not be set out: every line of it says so
            out.append({"error": f"the server would not have the case: {type(err).__name__}: {err}"})
    return out


# --------------------------------------------------------------------------
# what is sent
# --------------------------------------------------------------------------

def bytes_of(path: Path) -> bytes | None:
    return path.read_bytes() if path.exists() else None


def posts(plan: dict) -> list:
    asks, out = plan["posts"]["asks"], []
    try:
        with running() as (port, data):
            token = set_out(port, plan, plan["posts"]["before"])
            for q in asks:
                try:
                    file = data / "scenes" / f"{q['path'].rsplit('/', 1)[-1]}.json"
                    line = q["method"] == "POST"
                    before = None if line else bytes_of(file)
                    status, raw = ask(port, q["method"], q["path"], q["body"], token[q["reader"]])
                    row = {"status": status, "raw": raw, "stored": None, "same": None if line else bytes_of(file) == before, "twin": None}
                    if line and serve.EVENT_LOG.exists():
                        held = [json.loads(x) for x in serve.EVENT_LOG.read_text(encoding="utf-8").splitlines() if x.strip()]
                        row["stored"] = next((ev for ev in held if ev.get("id") == q["body"]["id"]), None)
                    if q["twin"]:
                        got = ask(port, q["method"], q["twin"]["path"], q["twin"]["body"], token[q["reader"]])
                        row["twin"] = {"path": q["twin"]["path"], "status": got[0], "raw": got[1]}
                    out.append(row)
                except Exception as err:  # noqa: BLE001 - whatever it is, the row says it
                    out.append({"error": f"the server gave no answer: {type(err).__name__}: {err}"})
    except Exception as err:  # noqa: BLE001 - the talks could not be saved at all
        out += [{"error": f"the server would not have the case: {type(err).__name__}: {err}"}] * (len(asks) - len(out))
    return out


def main() -> int:
    plan = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    said = sys.stdout
    sys.stdout = sys.stderr         # the server may print; the answer is all that goes out
    broken(plan["break"])
    out = {"routes": routes(plan), "posts": posts(plan)}
    said.buffer.write(json.dumps(out).encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
