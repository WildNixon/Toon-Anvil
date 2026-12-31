"""What the server says of the DM's drawer, for the G4 collector.

tools/g4_collect.mjs hands this one JSON object on standard input:

    {"break": null, "shelf": [...], "routes": {...}, "kept": [...]}

and reads back {"shelf": [...], "routes": [...], "kept": [...]}, an answer for
each thing asked, in order. Where a function of the server threw, the answer
has `error` with its words, and null where the answer should stand.

`shelf` is asked of redact_shop and refuse_counter in tools/table.py. `routes`
and `kept` are asked over HTTP: the shipped server runs on a free port of
127.0.0.1, with a throwaway folder for all it saves, which is removed at the
end. No rule is held here: which words are a secret, and what each case holds,
comes from the collector.

`break` is "drawer" (the drawer's rule is "open to all", and it is no hidden
kind) or "veil" (the step that takes keys off a veiled thing is passed over).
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
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
for folder in (HERE, HERE.parent):
    sys.path.insert(0, str(folder))

import connectors   # noqa: E402
import serve        # noqa: E402
import spend        # noqa: E402
import table        # noqa: E402

NOBODYS = "mk-00000000deadbeef"


class Quiet(serve.Handler):
    _quiet = True


def broken(word: str | None) -> None:
    """Take one lock off, for a run that is meant to be seen to fail."""
    if word == "drawer":
        table.PLAYER_SEES["drawer"] = table.OPEN
        table.HIDES_WHOLE = table.HIDES_WHOLE - {"drawer"}
        table.DMS_OWN = table.DMS_OWN - {"drawer"}
    if word == "veil":
        table.plain_veils = lambda record: record


@contextlib.contextmanager
def running():
    """The shipped server on a folder of its own. Gives the port."""
    top = Path(tempfile.mkdtemp(prefix="toon-anvil-g4-test-"))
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
    thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield srv.server_address[1], data
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5)
        shutil.rmtree(top, ignore_errors=True)


def ask(port: int, method: str, path: str, body: str | None = None, token: str | None = None) -> tuple[int, str]:
    head = {"Content-Type": "application/json", **({"X-Toon-Token": token} if token else {})}
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        conn.request(method, path, body=body.encode("utf-8") if body is not None else None, headers=head)
        res = conn.getresponse()
        return res.status, res.read().decode("utf-8", "replace")
    finally:
        conn.close()


def must(port: int, method: str, path: str, body=None, token: str | None = None) -> dict:
    """Setting the table, which is no case: when that fails there is nothing to ask."""
    status, raw = ask(port, method, path, None if body is None else json.dumps(body), token)
    if status != 200:
        raise RuntimeError(f"{method} {path} gave {status}: {raw[:200]}")
    return json.loads(raw)


def seats(port: int, heroes: dict) -> dict:
    """Open a table with a DM and two players, each with a hero. The tokens."""
    dm = must(port, "POST", "/api/table/open", {"name": "DM"})
    out = {"dm": dm["token"], "unseated": None}
    for who, hid in heroes.items():
        out[who] = must(port, "POST", "/api/table/join", {"code": dm["code"], "name": f"Seat {who}"})["token"]
        must(port, "POST", "/api/table/claim", {"characterId": hid}, out[who])
    return out


# --------------------------------------------------------------------------
# the shelf
# --------------------------------------------------------------------------

STRANGER = {"id": "p-one", "role": "player", "characterIds": ["own"]}


def shelf(cases: list) -> list:
    out = []
    with tempfile.TemporaryDirectory(prefix="toon-anvil-g4-test-") as top:
        table.ROOT = Path(top)
        shops = Path(top) / "data" / "shops"
        shops.mkdir(parents=True)
        for case in cases:
            shop = case["shop"]
            (shops / f"{shop['id']}.json").write_text(json.dumps(shop), encoding="utf-8")
            try:
                out.append({"stranger": [row.get("key") for row in table.redact_shop(shop, STRANGER).get("stock", [])],
                            "ok": [table.refuse_counter([buy["event"]], STRANGER) is None for buy in case["buys"]]})
            except Exception as err:  # noqa: BLE001 - whatever it is, the row says it
                out.append({"stranger": None, "ok": None, "error": f"the server's shop rule: {type(err).__name__}: {err}"})
    return out


# --------------------------------------------------------------------------
# the routes
# --------------------------------------------------------------------------

def stream(port: int, path: str, token: str | None, wake) -> tuple[int, str]:
    """Every frame up to and with the first about a change made by `wake`, or what came in 4 seconds."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
    got = b""
    try:
        conn.request("GET", path, headers={"X-Toon-Token": token} if token else {})
        res = conn.getresponse()
        if res.status != 200:
            return res.status, res.read().decode("utf-8", "replace")
        frames, line = 0, b""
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
                elif b'"shops"' in line:
                    break
        return res.status, got.decode("utf-8", "replace")
    finally:
        conn.close()


def routes(plan: dict) -> list:
    rows = []
    with running() as (port, data):
        for kind, rec in plan["before"]:
            must(port, "PUT", f"/api/{kind}/{rec['id']}", rec)
        token = seats(port, plan["seats"])
        must(port, "POST", "/api/events", plan["events"], token["dm"])
        kept = data / "copies" / plan["day"] / "drawer"
        kept.mkdir(parents=True)
        for path in (data / "drawer").glob("*.json"):
            shutil.copy(path, kept / path.name)
        shop = next(rec for kind, rec in plan["before"] if kind == "shops")
        woken = next(rec for kind, rec in plan["before"] if kind == "drawer")

        def wake():
            """The DM saves something in the drawer, and then something the party may hear of."""
            now = json.loads((data / "drawer" / f"{woken['id']}.json").read_text(encoding="utf-8"))
            must(port, "PUT", f"/api/drawer/{now['id']}", now, token["dm"])
            must(port, "PUT", f"/api/shops/{shop['id']}", shop, token["dm"])

        case = None
        for q in plan["asks"]:
            if q["case"] != case:
                case = q["case"]
                for method, path, body in plan["turns"].get(case, []):
                    must(port, method, path, body, token["dm"])
                if case == "damaged":
                    path = data / "drawer" / f"{plan['damaged']}.json"
                    path.write_text(path.read_text(encoding="utf-8")[:-40], encoding="utf-8")
                elif (data / "drawer" / f"{plan['damaged']}.json").exists() and case == "after":
                    (data / "drawer" / f"{plan['damaged']}.json").write_text(json.dumps(plan["mended"]), encoding="utf-8")
            reader, who = q["reader"], "dm" if q["reader"] == "as_player" else q["reader"]
            try:
                if q["path"].startswith("/api/stream"):
                    status, raw = stream(port, q["path"], token[who], wake)
                else:
                    status, raw = ask(port, q["method"], q["path"], q["sent"], token[who])
                twin = None
                if q["names"]:
                    def other(text):
                        return None if text is None else text.replace(q["names"], NOBODYS)
                    sent = other(q["sent"])
                    got = ask(port, q["method"], other(q["path"]), sent, token[who])
                    twin = {"status": got[0], "raw": got[1], "sent": sent}
                rows.append({"status": status, "raw": raw, "twin": twin})
            except Exception as err:  # noqa: BLE001 - whatever it is, the row says it
                rows.append({"status": None, "raw": None, "twin": None, "error": f"the server gave no answer: {type(err).__name__}: {err}"})
    return rows


# --------------------------------------------------------------------------
# what the server keeps of a pack
# --------------------------------------------------------------------------

def kept(cases: list, hero: dict) -> list:
    out: list = [None] * len(cases)
    heroes = {"dm": "g4-dm", "player": "g4-player", "other": "g4-other", "solo": "g4-solo"}
    with running() as (port, _):
        for hid in heroes.values():
            must(port, "PUT", f"/api/characters/{hid}", {**hero, "id": hid, "name": hid})
        token = seats(port, {"player": heroes["player"], "other": heroes["other"]})
        order = sorted(range(len(cases)), key=lambda i: cases[i]["by"] == "solo")
        for i in order:
            c = cases[i]
            if c["by"] == "solo" and token:
                must(port, "POST", "/api/table/close", {}, token["dm"])
                token = {}
            hid = heroes[c["by"]]
            whole = {**hero, "id": hid, "name": hid, "inventory": c["sent"]}
            body = whole if c["how"] == "whole" else {"id": hid, "inventory": c["sent"]}
            try:
                status, _raw = ask(port, "PUT", f"/api/characters/{quote(hid)}{'' if c['how'] == 'whole' else '?changed=inventory'}",
                                   json.dumps(body), token.get(c["by"]))
                read = json.loads(ask(port, "GET", f"/api/characters/{hid}", token=token.get("other"))[1]).get("inventory")
                everyone = json.loads(ask(port, "GET", "/api/characters", token=token.get("other"))[1])
                out[i] = {"status": status, "read": read, "listed": next(h for h in everyone if h["id"] == hid).get("inventory")}
            except Exception as err:  # noqa: BLE001 - whatever it is, the row says it
                out[i] = {"status": None, "read": None, "listed": None, "error": f"the server gave no answer: {type(err).__name__}: {err}"}
    return out


def main() -> int:
    asked = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    said = sys.stdout
    sys.stdout = sys.stderr         # the server may print; the answer is all that goes out
    broken(asked["break"])
    out = {"shelf": shelf(asked["shelf"]), "routes": routes(asked["routes"]), "kept": kept(asked["kept"], asked["hero"])}
    said.buffer.write(json.dumps(out).encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
