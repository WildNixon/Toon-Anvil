#!/usr/bin/env python3
"""What the connectors actually cost, recorded rather than guessed.

The catalogue quotes an estimate before you spend anything. This records what
was really spent afterwards, and the two are kept apart on purpose: an
estimate that quietly becomes a fact is how a price table stays wrong for a
year. Every row says which it is.

Every provider already hands back its token counts and the app used to throw
them away, so the measured figures cost nothing extra to collect - OpenAI as
`usage.prompt_tokens`, Anthropic as `usage.input_tokens`, Ollama as
`prompt_eval_count`. Where a provider says nothing, the row falls back to the
catalogue estimate and is marked `measured: false`.

The ledger is append-only and lives in `data/spend.jsonl`, which is
gitignored: it is a record of your own usage and belongs to you.

Stdlib only.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "data" / "spend.jsonl"

# The cap, in US cents. Absent means no cap - which is the default, because a
# tool that silently stops working is worse than one that spends what you told
# it it could.
BUDGET_ENV = "TOON_ANVIL_BUDGET_CENTS"

# Two smaller limits, which are there without being asked for: what one evening
# (the last twelve hours) may cost, and what one press may cost before the DM is asked a second time.
EVENING_ENV = "TOON_ANVIL_EVENING_CENTS"
PRESS_ENV = "TOON_ANVIL_PRESS_CENTS"
EVENING_CENTS = 100.0
PRESS_CENTS = 25.0
EVENING_HOURS = 12


def _amount(name: str) -> float | None:
    raw = os.environ.get(name)
    if not (raw or "").strip():             # set to nothing is not set
        try:
            import connectors                              # noqa: PLC0415
            raw = connectors.setting(name)
        except Exception:                                  # noqa: BLE001
            raw = None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    return val if val > 0 else None


def budget_cents() -> float | None:
    """The cap, from the environment or secrets.json. None means uncapped."""
    return _amount(BUDGET_ENV)


def evening_cents() -> float:
    return _amount(EVENING_ENV) or EVENING_CENTS


def press_cents() -> float:
    return _amount(PRESS_ENV) or PRESS_CENTS


def _this_evening(all_rows: list) -> float:
    """What the last twelve hours cost. Whether a table was open is not asked:
    an evening's preparing counts, and opening one again gives no new limit."""
    start = time.time() - EVENING_HOURS * 3600

    def when(row):
        try:                                               # the ledger writes this computer's own time
            return time.mktime(time.strptime(row["at"], "%Y-%m-%dT%H:%M:%S"))
        except (KeyError, TypeError, ValueError, OverflowError):
            return 0
    return sum(_cents(r) for r in all_rows if _cents(r) and when(r) >= start)


def _dollars(cents: float) -> str:
    if cents >= 100:
        return f"${cents / 100:.2f}"
    n = f"{cents:.1f}".removesuffix(".0") if cents >= 1 else f"{cents:.2g}"
    return f"{n} {'cent' if n == '1' else 'cents'}"


def tokens_cents(price: dict, sent: int, came: int, read: int = 0, written: int = 0) -> float:
    """What so many tokens cost at this price. `sent` is without the two after
    it: words the service had remembered, and words it was told to remember."""
    over = price.get("over")
    if over and sent + read + written > over["tokens"]:
        price = over
    each = price["inPerMTok"]
    # Where no price for them is known they count as the dearer thing they are.
    return (sent * each + came * price["outPerMTok"] + read * price.get("cacheReadPerMTok", each)
            + written * price.get("cacheWritePerMTok", each * 1.25)) / 1e6


def _cost_cents(kind: str, usage: dict, price: dict) -> float | None:
    """Real cost from real token counts. None when it cannot be worked out."""
    if not isinstance(price, dict):
        return None
    if kind == "llm":
        i, o = usage.get("inTokens"), usage.get("outTokens")
        if not isinstance(i, int) or not isinstance(o, int):
            return None
        if "inPerMTok" not in price:
            return None
        return tokens_cents(price, i, o, usage.get("cacheReadTokens", 0), usage.get("cacheWriteTokens", 0))
    if kind == "image" and "perImage" in price:
        return float(price["perImage"])
    if kind == "sfx":
        if "perSecond" in price and isinstance(usage.get("seconds"), (int, float)):
            return usage["seconds"] * price["perSecond"]
        if "perSearch" in price:
            return float(price["perSearch"])
    return None


def record(*, cap_id, provider, model, kind, usage, prices, est_cents=None,
           cost_cents=None, seat="dm", not_known=False, sent=None, order=None) -> dict:
    """Append one row. Returns it, so a caller can show the cost it just paid.

    `cost_cents` is what the service itself says it took: it beats any table.
    `not_known`: the call went out and no answer came. The service may bill it,
    so it counts at its estimate, and the row says that nobody knows.
    `sent`: when it went out, for a work that came back hours later: it belongs
    to that evening. `order` is the name of that work, so it is written down once.

    Never raises: a ledger that can take the app down is worse than one with a
    gap in it, and the thing it is recording already happened.
    """
    usage = usage or {}
    measured = bool(usage.get("measured"))
    price = prices.get(provider, {})
    cents = _cost_cents(kind, usage, price) if measured else None
    if cost_cents is not None:
        cents, measured, price = cost_cents, True, {}
    row = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(sent)),
        "capability": cap_id,
        "provider": provider,
        "model": model,
        "kind": kind,
        "inTokens": usage.get("inTokens"),
        "outTokens": usage.get("outTokens"),
        # measured: these numbers came from the provider. Otherwise the row
        # carries the catalogue's guess, and says so.
        "measured": measured,
        "cents": cents if cents is not None else est_cents,
        # A price we had to guess makes the sum a guess, however good the count.
        "centsAreEstimate": cents is None or bool((price or {}).get("guess")),
        "seat": seat,
    }
    for name in ("cacheReadTokens", "cacheWriteTokens"):
        if usage.get(name):
            row[name] = usage[name]
    if not_known:
        row["notKnown"] = True
    if order:
        row["order"] = order
    with _lock:
        _owed.append((LEDGER, row))
        if not _write_owed():
            row["unrecorded"] = True
    return row


# Calls under way: what each may cost at most, None where nobody gives a price.
# Only in memory, so that a crash
# leaves none behind.
_lock = threading.RLock()
_held: dict = {}
_owed: list = []                     # rows the disk did not take yet: (ledger, row)
# What was sent to be done overnight (tools/overnight.py, which keeps it on disk too):
# (ledger, its name) -> (cents, when it was sent). It counts as spent until it is back. A
# hold it is not: whoever waits for a hold to end would wait until morning.
_aside: dict = {}


def put_aside(name: str, cents: float, sent: float, hold=None) -> None:
    """Count this as spent, in the place of a hold if there was one."""
    with _lock:
        _aside[(LEDGER, name)] = (cents, sent)
        _held.pop(hold, None)


def take_back(name: str, **row) -> dict | None:
    """It is back, or nothing came of it. With a row, that is written down in the same step, and only once."""
    with _lock:
        try:
            if not row or any(r.get("order") == name for r in [*rows(), *(r for _path, r in _owed)]):
                return None
            return record(**row, order=name)
        finally:
            _aside.pop((LEDGER, name), None)


def aside(this_evening: bool = False) -> float:
    start = time.time() - EVENING_HOURS * 3600
    with _lock:
        return sum(cents for (path, _name), (cents, sent) in _aside.items() if path == LEDGER and (sent >= start or not this_evening))


def _out_now() -> str:
    out = aside()
    return f" {_dollars(out)} of it is for work that is out overnight." if out else ""


def _write_owed() -> bool:
    """Write what is waiting. True when nothing waits any more."""
    while _owed:
        path, row = _owed[0]
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("ab+") as f:
                # A cut in the middle of a line must not swallow the next one.
                if f.seek(0, os.SEEK_END) and (f.seek(-1, os.SEEK_END), f.read(1))[1] != b"\n":
                    f.write(b"\n")
                f.write((json.dumps({k: v for k, v in row.items() if k != "unrecorded"}) + "\n").encode("utf-8"))
        except OSError:
            return False
        _owed.pop(0)
    return True


def _cents(row: dict) -> float:
    c = row.get("cents") if isinstance(row, dict) else None
    return c if isinstance(c, (int, float)) and not isinstance(c, bool) and c > 0 else 0


def reserve(est: float | None, most: float | None):
    """Room under the cap and this evening's limit for one paid call: (hold,
    None), or (None, refusal).

    Looked at and taken under one lock, so calls made at once see each other.
    A call goes ahead when the most it may cost still fits beside all that are
    under way. The last bit of a cap would be out of reach that way, so a call
    that is alone needs room only for what it should cost.

    A refusal with `busy` is over as soon as what is under way has ended.
    """
    with _lock:
        cap = budget_cents()
        if cap is not None:
            no = lambda why: (None, {"ok": False, "overBudget": True, "budgetCents": cap, "error": why})
            try:
                if not _write_owed():
                    raise OSError
                LEDGER.parent.mkdir(parents=True, exist_ok=True)
                with LEDGER.open("ab"):          # may it be written, before the money goes
                    pass
                spent = sum(_cents(r) for r in _read()) + aside()
            except OSError:
                return no("The list of what was spent cannot be written or read, so your spending cap "
                          "cannot be kept. Nothing was sent. Look at the file data/spend.jsonl.")
            if spent >= cap:
                return None, check_budget() or no("your spending cap is used up.")[1]
            if est is None or most is None:
                return no("This model gives no price, so your spending cap cannot be kept. "
                          "Choose another model in Settings, or remove the cap.")
            under_way = _under_way()
            if spent + under_way + most > cap:
                if _held:
                    refusal = no("Another paid call is under way, and your spending cap may not have room "
                                 "for both. Try again when it is done.")[1]
                    return None, {**refusal, "busy": True}
                if spent + est > cap:
                    return no(f"This would go over your spending cap.{_out_now()} Raise it in Settings to carry on.")
        refusal = _evening_refusal(est, most)
        if refusal:
            return None, refusal
        hold = object()
        _held[hold] = None if est is None else most
        return hold, None


def _under_way() -> float:
    return sum(most or 0 for most in _held.values())


def _evening_refusal(est: float | None, most: float | None) -> dict | None:
    """Why this evening's limit has no room for one more call, or None. Held
    under the lock of `reserve`, and by the same rule as the cap.

    A model with no price may still go: the DM was asked twice for it. But only
    one at a time, so that what it took is in the ledger before the next one.
    """
    limit = evening_cents()
    # What the disk did not take is not forgotten.
    spent = _this_evening([*rows(), *(row for _path, row in _owed)]) + aside(this_evening=True)
    since = f"in the last {EVENING_HOURS} hours"
    no = lambda why: {"ok": False, "overEvening": True, "eveningCents": limit, "spentCents": round(spent, 4),
                      "error": f"{why} Nothing was sent. You can raise the limit in Settings, under Helpers."}
    if spent >= limit:
        return no(f"Your limit for one evening is {_dollars(limit)}, and {_dollars(spent)} was spent {since}.")
    if est is None or most is None:
        return {**no(""), "busy": True, "error": "Another call to a model that gives no price is under way, and only one such may be. "
                                   "Nothing was sent. Try again when it is done."} if None in _held.values() else None
    if spent + _under_way() + most <= limit:
        return None
    if _held:
        return {**no(""), "busy": True, "error": "Another paid call is under way, and your limit for one evening may not have room "
                                   "for both. Try again when it is done."}
    if spent + est > limit:
        return no(f"This costs about {_dollars(est)}, and {_dollars(spent)} of your {_dollars(limit)} for one evening "
                  f"was spent {since}.")
    return None


def twice(cents: float | None, said) -> dict | None:
    """The question to ask a second time about a dear press, or None when it is
    not dear, or was said yes to at this very price."""
    limit = press_cents()
    if cents is not None and cents <= limit:
        return None
    if isinstance(said, dict) and "cents" in said:
        yes = said["cents"]
        if yes is None or cents is None:
            if yes is cents:
                return None
        elif not isinstance(yes, bool) and isinstance(yes, (int, float)) and cents <= yes + 1e-6:
            return None
    return {"ok": False, "askTwice": True, "cents": cents, "pressCents": limit, "error":
            f"This costs about {_dollars(cents)}. That is more than the {_dollars(limit)} one press may cost without asking again."
            if cents is not None else
            f"This model gives no price, so it may cost more than the {_dollars(limit)} one press may cost without asking again."}


def settle(hold, **row) -> dict | None:
    """The call ended. With a row its cost is written down, without one it cost
    nothing. In one step: nobody may see the room free and the cost missing."""
    with _lock:
        try:
            return record(**row) if row else None
        finally:
            _held.pop(hold, None)


def rows() -> list[dict]:
    """Every paid call there was: a cap that counts only the latest is none."""
    try:
        return _read()
    except OSError:
        return []


def _read() -> list[dict]:
    if not LEDGER.exists():
        return []
    out = []
    for line in LEDGER.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def summary() -> dict:
    """Totals, and how much of the total is guesswork.

    `estimatedShare` is the honest caveat on the headline: if most rows came
    from a provider that reports no usage, "you have spent $2" is a sentence
    with a lot of shrugging in it.
    """
    all_rows = rows()
    known, out = sum(_cents(r) for r in all_rows), aside()
    total = known + out                  # as the cap counts it
    guessed = sum(_cents(r) for r in all_rows if r.get("centsAreEstimate"))
    by_cap: dict[str, dict] = {}
    for r in all_rows:
        c = by_cap.setdefault(r.get("capability") or "(unnamed)",
                              {"calls": 0, "cents": 0.0})
        c["calls"] += 1
        c["cents"] += _cents(r)
    cap = budget_cents()
    outside = lambda name: bool((os.environ.get(name) or "").strip())
    return {
        "calls": len(all_rows),
        "notKnown": sum(bool(r.get("notKnown")) for r in all_rows),
        "cents": round(total, 4),
        "estimatedCents": round(guessed, 4),
        "estimatedShare": round(guessed / known, 3) if known else 0,
        # Part of `cents`: what is out to be done overnight, whenever it was sent.
        "overnight": round(out, 4),
        "byCapability": by_cap,
        "budgetCents": cap,
        # Set outside the app: Settings cannot change that one.
        "budgetOutside": outside(BUDGET_ENV),
        # serve.py keeps this from the players.
        "limits": {
            "eveningCents": evening_cents(), "eveningSpent": round(_this_evening(all_rows) + aside(this_evening=True), 4),
            # Part of it: what went out to be done overnight and is not back.
            "overnight": round(aside(this_evening=True), 4),
            "eveningOwn": _amount(EVENING_ENV) is not None, "eveningOutside": outside(EVENING_ENV),
            "pressCents": press_cents(), "pressOwn": _amount(PRESS_ENV) is not None, "pressOutside": outside(PRESS_ENV),
        },
        "overBudget": bool(cap is not None and total >= cap),
        "ledger": str(LEDGER),
    }


def check_budget() -> dict | None:
    """A refusal to hand back, or None to proceed.

    Checked BEFORE a call, so the cap is a cap rather than a post-mortem.
    """
    cap = budget_cents()
    if cap is None:
        return None
    spent = sum(_cents(r) for r in rows()) + aside()
    if spent < cap:
        return None
    # Formatted to the value rather than to a fixed width: a 0.5c cap printed
    # as "0c" reads like a bug report waiting to happen.
    fmt = (lambda v: f"{v:.0f}c" if v >= 10 else f"{v:.2f}c")
    return {"ok": False, "overBudget": True,
            "budgetCents": cap, "spentCents": round(spent, 4),
            "error": f"your spending cap of {fmt(cap)} is used up ({fmt(spent)} "
                     f"spent).{_out_now()} Raise it in Settings to carry on."}


def selftest() -> int:
    """Assert the two things the browser gym cannot reach.

    The gym runs in a browser, so the clamp and the ledger arithmetic - both
    pure Python - would otherwise be verified once by hand and never again.
    A guard that only ran the day it was written is not a guard.
    """
    import importlib.util                                     # noqa: PLC0415
    import sys                                                # noqa: PLC0415
    fails = []

    def check(cond, label):
        print(("  ok   " if cond else "  FAIL ") + label)
        if not cond:
            fails.append(label)

    # --- the clamp -------------------------------------------------------
    spec = importlib.util.spec_from_file_location("_srv", ROOT / "serve.py")
    srv = importlib.util.module_from_spec(spec)
    sys.modules["_srv"] = srv
    spec.loader.exec_module(srv)
    c = srv._clamp                                            # noqa: SLF001
    check(c(999999, 1, 2000, 400) == 2000, "an absurd maxTokens hits the ceiling")
    check(c(-5, 1, 2000, 400) == 1, "a negative hits the floor")
    check(c("abc", 1, 2000, 400) == 400, "junk falls back to the default")
    check(c(None, 1, 2000, 400) == 400, "absent falls back to the default")
    check(c(float("nan"), 1, 2000, 400) == 400, "NaN falls back to the default")
    check(c(350, 1, 2000, 400) == 350, "a reasonable value is left alone")

    # --- the ledger ------------------------------------------------------
    prices = {"openai": {"inPerMTok": 15, "outPerMTok": 60}}
    measured = _cost_cents("llm", {"inTokens": 1_000_000,
                                   "outTokens": 1_000_000}, prices["openai"])
    check(measured == 75, f"a million each way costs in+out (got {measured})")
    check(_cost_cents("llm", {"measured": False}, prices["openai"]) is None,
          "no token counts means no cost claim, not a zero")
    check(_cost_cents("llm", {"inTokens": 0, "outTokens": 0},
                      prices["openai"]) == 0,
          "but a genuine zero stays zero")
    print()
    print("spend selftest:", "PASS" if not fails else f"{len(fails)} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        raise SystemExit(selftest())
    print(json.dumps(summary(), indent=2))
