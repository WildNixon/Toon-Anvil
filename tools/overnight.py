"""A long work that nobody waits for, sent to be done overnight at a lower price.

    send(payload)    the work of lots.py, held against what the DM agreed to, and off it goes.
    look()           what became of those that are out. It costs nothing.
    state()          all of them, with the answers that no page took yet.
    taken(id, n, ..) the page has the first n of them safe, and what that came to.
    stop(id)         call it back. What was done until then still comes, and is paid for.
    close(id)        the DM has read how it ended.

Only Anthropic does this for the app (its Message Batches: half the price, done
within a day and mostly within an hour). What a work asks, and what it costs, is
worked out in lots.py (Overnight), and serve.py lets only the DM ask any of this.

IT IS FOUND AGAIN after the app was closed. data/overnight.json has the name the
service gave it, what it was for and its price: no key, and no word of the book,
of the record or of an answer. It is written before anything is sent, so that a
work cannot be out and paid for with nobody knowing. The answers are kept in
memory until a page took them, and are fetched again when the app was closed in
between. The service has them for 29 days.

THE SWITCHES COUNT WHEN IT IS SENT. Turned off later nothing new goes, and what
comes back is the DM's all the same.

ITS PRICE counts as spent from the moment it is sent (spend.put_aside), and what
it really took is written down when it is back, once.
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.request

import connectors
import lots
import spend
from lots import Refused
from table import patiently, set_aside, write_whole

EVERY = 120.0                        # seconds between two looks, while something is out
MOST_OUT = 5
ARRIVES = 15 * 60                    # seconds: one the service does not have by then never came there
ENDS = 2 * 86400                     # the service ends each within a day: what is still at work after two is another's
KEPT = 28 * 86400                    # the service keeps an answer for 29 days
READ = 3 * 86400                     # how it ended is there so long, for a DM who does not close it
NAME = re.compile(r"[A-Za-z0-9_-]{1,100}")
# What is kept of one: `est` is what it should cost, `asks` what each question was about, `good` how many answers
# can be laid down, and `gone` how many of them a page has.
FIELDS = {"id", "batch", "how", "sent", "job", "title", "about", "deal", "price", "est", "parts", "asks", "called", "settled", "ended", "cents", "guess",
          "trouble", "done", "lost", "good", "gone", "laid"}

_lock = threading.RLock()
_looking = threading.Lock()
_bell = threading.Event()
_thread: threading.Thread | None = None
# `whose`: the first question of works at the service that no name here belongs to.
_here: dict = {"path": None, "works": [], "answers": {}, "whose": {}}


class NotAllHere(Exception):
    """Less came over the line than was sent. It is fetched again."""


def _file():
    return spend.LEDGER.with_name("overnight.json")


def _works() -> list:
    """Those of this data folder. Read once, and what is out counts as spent from then on. Call it with the lock."""
    path = _file()
    if _here["path"] != path:
        works = []
        if path.exists():
            try:
                got = json.loads(patiently(path.read_text, "utf-8"))["works"]
                works = [w for w in got if isinstance(w, dict) and FIELDS <= set(w)]
            except (ValueError, KeyError, TypeError, RecursionError):
                set_aside(path, path.parent / "copies" / "damaged")
        _here.update(path=path, works=works, answers={}, whose={})
        for w in works:
            if not w["settled"]:
                spend.put_aside(w["id"], w["est"], w["sent"])
    return _here["works"]


def _save() -> None:
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    write_whole(path, json.dumps({"works": _here["works"]}, ensure_ascii=False, indent=1))


def _keep() -> None:
    """The same where a full disk must not stop what goes on: it is written with the next change."""
    try:
        _save()
    except OSError:
        pass


def _find(work_id) -> dict | None:
    return next((w for w in _works() if w["id"] == work_id), None)


# --------------------------------------------------------------------------
# what goes over the line
# --------------------------------------------------------------------------

def _at(batch: str = "", more: str = "") -> str:
    # The address of the answers is put together here. The one the service names
    # would get the DM's key, wherever it is.
    return f"{connectors.ANTHROPIC_URL}/messages/batches{f'/{batch}' if batch else ''}{more}"


def _get(url: str) -> dict:
    return connectors._get_json(url, connectors._anthropic_headers(), 60)           # noqa: SLF001


def _results(batch: str):
    return connectors._open(urllib.request.Request(_at(batch, "/results"), headers=connectors._anthropic_headers()), 120)      # noqa: SLF001


def _whose(batch: str) -> str:
    """The name of the first question of one that is over: it says whose work that is. The rest is not fetched."""
    with _results(batch) as res:
        line = res.readline(connectors.BIGGEST)
    try:
        return str(json.loads(line.decode("utf-8", "replace"))["custom_id"])
    except (ValueError, KeyError, TypeError, RecursionError):
        raise NotAllHere from None


def _answers_of(batch: str) -> dict:
    """The answers by the names the app gave the questions: they come in any order."""
    with _results(batch) as res:
        raw = res.read(connectors.BIGGEST + 1)
    if len(raw) > connectors.BIGGEST:
        raise connectors.Unusable("too big")
    out = {}
    for line in raw.decode("utf-8", "replace").splitlines():
        try:
            row = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(row, dict) and isinstance(row.get("custom_id"), str) and isinstance(row.get("result"), dict):
            out.setdefault(row["custom_id"], row["result"])
    return out


# --------------------------------------------------------------------------
# sending
# --------------------------------------------------------------------------

def _plain(about):
    """What the page wants back, as it may lie on the disk: names of pages and
    numbers, and no passage of a book. The page has those from the campaign."""
    if isinstance(about, dict):
        return {k: _plain(v) for k, v in about.items() if k != "passages"}
    if isinstance(about, list):
        return [_plain(v) for v in about]
    return about[:120] if isinstance(about, str) else about


def send(payload: dict) -> dict:
    """Off it goes. Raises Refused, and then nothing was sent, or it says that nobody knows."""
    plan = lots.Plan(lots.Work(payload))
    now, night, said = plan.now, plan.night, payload.get("agreed")
    if not night or not night.is_cheaper:
        raise Refused("This cannot be done overnight for less, as things are now. Nothing was sent.", 409, askAgain=True, terms=plan.terms())
    if not connectors.agreed(said, {**now, "cents": night.cents}) or (plan.samples and said.get("samples") is not True):
        raise Refused("Who does this, or its price, has changed since this page asked. Nothing was sent.", 409, askAgain=True, terms=plan.terms())
    about = _plain(plan.work.about)
    with _lock:
        out = [w for w in _works() if w["how"] == "sent"]
        if any(w["job"] == plan.work.job and w["title"] == plan.work.title and w["about"] == about for w in out):
            raise Refused("This very work is out already. It was not sent a second time.", 409)
        if len(out) >= MOST_OUT:
            raise Refused(f"{MOST_OUT} works are out already. Wait until one of them is back.", 409)
        hold, no = spend.reserve(night.cents, night.cents)
        if no:
            raise Refused(no["error"], 402, **{k: v for k, v in no.items() if k not in ("ok", "error")})
        again = spend.twice(night.cents, said.get("twice"))
        if again:
            spend.settle(hold)
            raise Refused(again["error"], 409, **{k: v for k, v in again.items() if k not in ("ok", "error")})
        terms = plan.terms()
        terms.pop("overnight", None)
        mine = {"id": f"night-{time.time_ns():x}", "batch": None, "how": "sent", "sent": time.time(), "job": plan.work.job, "title": plan.work.title, "about": about,
                "deal": {**terms, "cents": night.cents, "againCents": None, "questions": len(night.asks)}, "price": night.price, "est": night.cents, "parts": len(plan.parts),
                "asks": [{"part": a["part"] + 1, "form": a["form"], **({"joins": _plain(a["joins"])} if "joins" in a else {"about": _plain(a["about"])})} for a in night.asks],
                "called": False, "settled": False, "ended": None, "cents": 0.0, "guess": False, "trouble": "", "done": 0, "lost": 0, "good": 0, "gone": 0,
                "laid": {"things": 0, "unused": 0, "copied": 0, "pages": []}}
        # Written down first: from here on it may be paid for.
        _works().append(mine)
        try:
            _save()
        except OSError:
            _here["works"].remove(mine)
            spend.settle(hold)
            raise Refused("It could not be written down what is sent, so nothing was sent. Is the disk full?", 507) from None
        spend.put_aside(mine["id"], night.cents, mine["sent"], hold)
    try:
        got = connectors._post_json(_at(), {"requests": [{"custom_id": f"{mine['id']}-{n}", "params": night.params(a)} for n, a in enumerate(night.asks)]},      # noqa: SLF001
                                    connectors._anthropic_headers())                # noqa: SLF001
        batch = got.get("id")
        if not isinstance(batch, str) or not NAME.fullmatch(batch):
            raise connectors.Unusable("no name")
    except Exception as err:                               # noqa: BLE001
        why = connectors._why("anthropic", err, now["model"])                       # noqa: SLF001
        # A clear no is one. Anything else may have reached them all the same.
        unsure = connectors._may_be_billed(err) or getattr(err, "code", 0) >= 500   # noqa: SLF001
        with _lock:
            if unsure:
                mine["trouble"] = f"{why} Nobody knows yet whether it arrived. The app looks for it."
            else:
                _here["works"].remove(mine)
                spend.take_back(mine["id"])
            _keep()
        if not unsure:
            raise Refused(f"{why} Nothing was sent.", 502) from None
    else:
        with _lock:
            mine["batch"] = batch
            _keep()
    _watch()
    return state()


# --------------------------------------------------------------------------
# looking
# --------------------------------------------------------------------------

def _needs_a_look(w: dict) -> bool:
    return w["how"] == "sent" or (w["gone"] < w["good"] and w["id"] not in _here["answers"])


def wake() -> None:
    """The app was started: what is out counts as spent again, and is looked for at once."""
    try:
        with _lock:
            any_ = any(_needs_a_look(w) for w in _works())
    except OSError:                                        # the app opens all the same
        return
    if any_:
        _watch(at_once=True)


def _watch(at_once: bool = False) -> None:
    """Look now and then, in the background, until nothing is out."""
    global _thread

    def go(first):
        global _thread
        while True:
            if not first:
                _bell.wait(EVERY)
                _bell.clear()
            first = False
            try:
                look()
            except Exception:                              # noqa: BLE001, S110
                pass                                       # it is looked again, whatever that was
            with _lock:
                if not any(_needs_a_look(w) for w in _works()):
                    _thread = None
                    return
    with _lock:
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=go, args=(at_once,), daemon=True)
            _thread.start()


def look() -> dict:
    """See what became of all that is out."""
    with _looking:
        with _lock:
            old = [w for w in _works() if w["ended"] and w["gone"] >= w["good"] and time.time() - w["ended"] > READ]
            for w in old:
                _here["works"].remove(w)
            if old:
                _keep()
            mine = [w for w in _works() if _needs_a_look(w)]
        for w in mine:
            try:
                if connectors.key_for("ANTHROPIC_API_KEY"):
                    _look_at(w)
                else:
                    _say(w, "The key for Anthropic is gone. Add it again in Settings, and the app fetches it.")
            except NotAllHere:
                _say(w, "Not all of its answers came through. The app fetches them again.")
            except urllib.error.HTTPError as err:
                _say(w, "Anthropic does not know this work under the key you have now. Put back the key it was sent with."
                     if err.code == 404 else connectors._why("anthropic", err))     # noqa: SLF001
            except Exception as err:                       # noqa: BLE001
                _say(w, connectors._why("anthropic", err))                          # noqa: SLF001
            if time.time() - w["sent"] > KEPT and _needs_a_look(w):
                _end(w, "failed", "The service keeps an answer for 29 days, and this one is gone.", not_known=True)
    return state()


def _say(w: dict, words: str) -> None:
    with _lock:
        if w["trouble"] != words:
            w["trouble"] = words
            _keep()


def _look_at(w: dict) -> None:
    if not w["batch"]:
        batch = _lost_one(w)
        if batch is None:
            return
        with _lock:
            w["batch"] = batch
            _keep()
    elif w["how"] == "sent" and _get(_at(w["batch"])).get("processing_status") != "ended":
        _say(w, "")
        return
    answers = _answers_of(w["batch"])
    # The service says of each question what became of it. One it says nothing of was lost on the way here.
    if any(f"{w['id']}-{n}" not in answers for n in range(len(w["asks"]))):
        raise NotAllHere
    good, done, lost, trouble, row = _read(w, answers)
    with _lock:
        if w not in _works():
            return
        _here["answers"][w["id"]] = good
        if w["how"] != "sent":                             # fetched again after the app was closed
            w["good"] = len(good)
            w["gone"] = min(w["gone"], len(good))
            _say(w, trouble)
            return
        w.update(good=len(good), done=done, lost=lost)
        _end(w, "stopped" if w["called"] else "done" if good else "failed", trouble, row)


def _end(w: dict, how: str, trouble: str, row: dict | None = None, not_known: bool = False) -> None:
    with _lock:
        if not_known:
            w["gone"] = w["good"]
            row = {"cost_cents": None, "est_cents": w["est"], "usage": None, "not_known": True} if not w["settled"] else None
        if not w["settled"]:
            if row:
                spend.take_back(w["id"], cap_id=w["job"], provider="anthropic", model=w["deal"]["model"], kind="llm", prices={}, sent=w["sent"], **row)
                w["cents"], w["guess"] = (row["cost_cents"] if row["cost_cents"] is not None else row["est_cents"]) or 0, row["cost_cents"] is None
            else:
                spend.take_back(w["id"])
            w["settled"] = True
        w.update(how=how, trouble=trouble, ended=w["ended"] or time.time())
        _keep()


def _lost_one(w: dict) -> str | None:
    """It was sent, and no name came back: the line broke, or the app was closed
    in that moment. It is known there by the names of its questions, and never by
    the time: this computer's clock may be wrong. Its name there, or None."""
    with _lock:
        known = {x["batch"] for x in _works() if x["batch"]}
    waits = False
    for b in (_get(f"{_at()}?limit=100").get("data") or []):
        name = b.get("id") if isinstance(b, dict) else None
        if not isinstance(name, str) or not NAME.fullmatch(name) or name in known:
            continue
        if b.get("processing_status") != "ended":
            waits = True
            continue
        if not b.get("results_url"):                       # so old that its answers are gone
            continue
        whose = _here["whose"]
        if name not in whose:
            whose[name] = _whose(name)
        if whose[name].startswith(f"{w['id']}-"):
            return name
    if time.time() - w["sent"] > (ENDS if waits else ARRIVES):
        _end(w, "failed", "It never arrived at the service, so it cost nothing. Send it again if you like.")
    return None


# --------------------------------------------------------------------------
# reading
# --------------------------------------------------------------------------

def _read(w: dict, answers: dict) -> tuple:
    """(the good answers in the order of the questions, how many questions that was, how many came to nothing, why, the row for the ledger).
    Held to the same rules as an answer that came at once."""
    good, done, lost, trouble, cents, guess = [], 0, 0, "", 0.0, bool(w["price"].get("guess"))
    sum_, paid = {"inTokens": 0, "outTokens": 0}, False
    for n, ask in enumerate(w["asks"]):
        got = answers.get(f"{w['id']}-{n}") or {}
        kind, why, said = got.get("type"), "", None
        if kind == "succeeded" and isinstance(got.get("message"), dict):
            out = connectors.anthropic_said(got["message"], w["deal"]["model"], w["job"])
            used = out["usage"]
            paid = True
            cost = spend._cost_cents("llm", used, w["price"]) if used["measured"] else None      # noqa: SLF001
            if cost is None:
                cost, guess = w["est"] / len(w["asks"]), True
            cents += cost
            for k in sum_:
                sum_[k] += used[k] or 0
            said = lots.read(out["text"], lots.FORMS[ask["form"]]) if out.get("ok") else None
            why = out.get("error") or "An answer was not in the form that was asked for, so it was thrown away."
        elif kind == "canceled":
            continue                                       # the DM called it back
        elif kind == "expired":
            why = "The service did not get to it within a day. That costs nothing."
        else:
            why = "The service could not do one of the questions. That costs nothing."
        if said is None:
            lost, trouble = lost + 1, why
            continue
        done += 1
        said = connectors.without_keys(said)
        good += [{"about": a, "part": ask["part"], "said": s} for a, s in (lots.apart(said, ask["joins"]) if "joins" in ask else [(ask["about"], said)])]
    row = {"usage": {**sum_, "measured": not guess}, "cost_cents": None if guess else cents, "est_cents": cents} if paid else None
    return good, done, lost, trouble, row


# --------------------------------------------------------------------------
# for the page
# --------------------------------------------------------------------------

def _told(w: dict) -> dict:
    """In the shape of a lot, so that the page lays both down the same way."""
    answers = _here["answers"].get(w["id"])
    fetched = answers is not None or w["gone"] >= w["good"]
    return {"id": w["id"], "night": True, "job": w["job"], "title": w["title"], "about": w["about"], "sent": w["sent"], "called": w["called"],
            "how": w["how"] if fetched else "sent", "done": w["done"] + w["lost"], "of": len(w["asks"]), "part": 1, "parts": w["parts"], "deal": w["deal"],
            "cents": w["cents"], "centsAreEstimate": w["guess"], "mayBePaid": False, "trouble": w["trouble"], "lost": w["lost"],
            "laid": {**w["laid"], "pages": len(w["laid"]["pages"])}, "from": w["gone"], "answers": (answers or [])[w["gone"]:]}


def state() -> dict:
    with _lock:
        return {"nights": [_told(w) for w in _works()]}


def taken(work_id, n, came: dict | None = None) -> dict:
    """As lots.taken(). Of two windows that laid the same, the first counts."""
    came, count = came or {}, lambda v: v if type(v) is int and 0 < v < 1000 else 0
    with _lock:
        w = _find(work_id)
        if w and w["how"] != "sent" and type(n) is int and min(n, w["good"]) > w["gone"]:
            w["gone"] = min(n, w["good"])
            for k in ("things", "unused", "copied"):
                w["laid"][k] += count(came.get(k))
            pages = came.get("pages") if isinstance(came.get("pages"), list) else []
            w["laid"]["pages"] = list(dict.fromkeys([*w["laid"]["pages"], *(p[:120] for p in pages[:100] if isinstance(p, str))]))
            if w["gone"] >= w["good"]:
                _here["answers"].pop(w["id"], None)
            _keep()
    return state()


def stop(work_id) -> dict:
    """Call it back. It is over when the service says so: what was done by then comes, and is paid for."""
    with _lock:
        w = _find(work_id)
        if not w or w["how"] != "sent" or w["called"]:
            return state()
        batch = w["batch"]
    if not batch:
        raise Refused("Nobody knows yet whether it arrived, so it cannot be called back. Try again in a few minutes.", 409)
    if not connectors.key_for("ANTHROPIC_API_KEY"):
        raise Refused("The key for Anthropic is gone, so it cannot be called back. Add it again in Settings.", 409)
    try:
        connectors._post_json(_at(batch, "/cancel"), {}, connectors._anthropic_headers(), 60)      # noqa: SLF001
    except Exception as err:                               # noqa: BLE001
        raise Refused(f"It was not called back. {connectors._why('anthropic', err)}", 502) from None      # noqa: SLF001
    with _lock:
        w["called"] = True
        _keep()
    _watch()
    _bell.set()
    return state()


def close(work_id) -> dict:
    with _lock:
        w = _find(work_id)
        if w and w["how"] != "sent" and w["gone"] >= w["good"]:
            _here["works"].remove(w)
            _keep()
    return state()
