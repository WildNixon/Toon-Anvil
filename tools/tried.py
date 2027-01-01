#!/usr/bin/env python3
"""What an evening at the table tried, counted from what the app wrote that night.

    python3 tools/tried.py                    the last night
    python3 tools/tried.py --nights           which nights there are
    python3 tools/tried.py --night s-1a2b3c   another one of them

Part of the play-test kit: docs/PLAYTEST.md. It reads the log of the Story, the
talks and the drawer on this computer, prints what it can count, and writes the
same to data/tried/<date>.md. It changes nothing it reads, opens no connection
and starts no server.

NUMBERS, TIMES AND THE WORDS OF THIS FILE. as_text() copies no text out of a
record: no title, name, note or id. So the page can be handed on whole, and
tests/test_tried.py holds it to that. What a kind of line does not tell apart
is said under UNSEEN and not guessed at.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from statistics import median

DATA = Path(__file__).resolve().parent.parent / "data"
UNSEEN = "The app saw nothing of"
NO_NIGHT = "No night is marked in the log. Open a table and play first."
STEPS = 6          # the ends of a talk, from "A no that costs you" to the best: `deals` in the words for talks


# --------------------------------------------------------------------------
# reading
# --------------------------------------------------------------------------

def log_files(data: Path) -> list[Path]:
    """The whole log, oldest file first: the same files in the same order as event_files() in serve.py."""
    live = data / "events.jsonl"
    return sorted(data.glob("events-*.jsonl")) + ([live] if live.exists() else [])


def read_lines(data: Path) -> tuple[list[dict], int]:
    """Every line of the log, once each, and how many could not be read."""
    out, bad, seen = [], 0, set()
    for path in log_files(data):
        with path.open("rb") as fh:
            for raw in fh:
                if not raw.strip():
                    continue
                try:
                    line = json.loads(raw)
                except ValueError:
                    line = None
                if not isinstance(line, dict):
                    bad += 1
                    continue
                # A line that was sent again because its answer was lost.
                key = json.dumps([line.get(k) for k in ("id", "ts", "type", "characterId")])
                if line.get("id") and key in seen:
                    continue
                seen.add(key)
                out.append(line)
    return out, bad


def read_kind(folder: Path) -> tuple[list[dict], int]:
    """The records of one kind, and how many files could not be read."""
    out, bad = [], 0
    for path in sorted(folder.glob("*.json")):
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rec = None
        if isinstance(rec, dict):
            out.append(rec)
        else:
            bad += 1
    return out, bad


def _time(ts) -> datetime | None:
    try:
        got = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return got if got.tzinfo else None
    except (AttributeError, ValueError):
        return None


def _word(x) -> str | None:
    return x if isinstance(x, str) and x else None


def _whole(x) -> int | None:
    return x if isinstance(x, int) and not isinstance(x, bool) else None


def _list(x) -> list:
    return x if isinstance(x, list) else []


def _said(line: dict) -> dict:
    return line["payload"] if isinstance(line.get("payload"), dict) else {}


def _of(lines, session_id, *kinds) -> list[dict]:
    return [ln for ln in lines if ln.get("sessionId") == session_id and (not kinds or ln.get("type") in kinds)]


def nights(lines: list[dict]) -> list[dict]:
    """[{ sessionId, first, last, lines }], oldest first. A night is what the
    server marked as one sitting (stamp_events in tools/table.py), nothing else."""
    out = {}
    for ln in lines:
        sid, when = _word(ln.get("sessionId")), _time(ln.get("ts"))
        if not sid:
            continue
        one = out.setdefault(sid, {"sessionId": sid, "first": None, "last": None, "lines": []})
        one["lines"].append(ln)
        if when:
            one["first"] = min(one["first"] or when, when)
            one["last"] = max(one["last"] or when, when)
    return list(out.values())


# --------------------------------------------------------------------------
# counting
# --------------------------------------------------------------------------

def _waits(pairs) -> dict:
    """The middle and the longest of [(asked, answered)], in seconds. The two are
    often the clocks of two devices, so one below nothing is "could not be told"."""
    told = [(b - a).total_seconds() for a, b in pairs if a and b]
    good = sorted(round(s) for s in told if s >= 0)
    return {"wait_mid": round(median(good)) if good else None, "wait_long": good[-1] if good else None,
            "wait_untold": len(pairs) - len(good)}


def talks_of(lines, scenes, session_id) -> list[dict]:
    """Each talk of this night, in the order they were played. `deal` is 0 to 5 or None, `how` is 'over', 'stopped' or None."""
    told = _of(lines, session_id, "social_turn", "social_end")
    moves = {ln["id"]: ln for ln in lines if ln.get("type") == "social_move" and _word(ln.get("id"))}
    out = []
    for rec in scenes:
        rid = _word(rec.get("id"))
        mine = [ln for ln in told if rid and _said(ln).get("sceneId") == rid]
        if not mine and rec.get("sessionId") != session_id:
            continue
        every = [t for t in _list(rec.get("turns")) if isinstance(t, dict)]
        turns = [t for t in every if "approach" in t]        # the others are a clock the DM pushed
        from_phone = [t for t in turns if t.get("moveId")]
        got = [moves.get(t["moveId"]) if _word(t["moveId"]) else None for t in from_phone]
        pairs = []
        for t, move in zip(from_phone, got):
            # Taken back and played again, a turn has two lines. The last one stands.
            stood = [ln for ln in mine if ln["type"] == "social_turn" and _said(ln).get("n") == t.get("n") and not _said(ln).get("back")]
            pairs.append((_time(move.get("ts")) if move else None, _time(stood[-1].get("ts")) if stood else None))
        end = rec.get("end") if isinstance(rec.get("end"), dict) else {}
        deal, how = _whole(end.get("deal")), end.get("how")
        begun, over = _time(rec.get("liveAt")), [_time(ln.get("ts")) for ln in mine if ln["type"] == "social_end"]
        spent = (over[-1] - begun).total_seconds() if begun and over and over[-1] else None
        # When tonight came to it: one from another night was opened long before.
        came = [t for t in (_time(ln.get("ts")) for ln in mine) if t]
        when = (begun if rec.get("sessionId") == session_id else None) or min(came, default=None)
        out.append((when is None, when.timestamp() if when else 0, {
            "turns": len(turns), "back": sum(_said(ln).get("back") is True for ln in mine), "by_hand": len(every) - len(turns),
            "from_phone": len(from_phone), "typed_by_dm": len(turns) - len(from_phone),
            "rolled_there": sum(bool(m) and _said(m).get("total") is None and bool(_list(_said(m).get("dice"))) for m in got),
            "real_dice": sum(bool(m) and _whole(_said(m).get("total")) is not None for m in got),
            "not_used": sum(isinstance(h, dict) and h.get("what") == "passed" for h in _list(rec.get("heard"))),
            **_waits(pairs),
            "deal": deal if deal is not None and 0 <= deal < STEPS else None, "how": how if how in ("over", "stopped") else None,
            "one_roll": rec.get("simple") is True, "minutes": round(spent / 60) if spent is not None and spent >= 0 else None}))
    return [t for *_, t in sorted(out, key=lambda x: x[:2])]


def _not_back(lines):
    """Says of a cast whether it stands: takenBack() in app/core/fight.js."""
    back = {(_word(ln.get("characterId")), _said(ln)["back"]) for ln in lines
            if ln.get("type") == "journal" and _word(_said(ln).get("back"))}
    return lambda ln: not _word(_said(ln).get("act")) or (_word(ln.get("characterId")), _said(ln)["act"]) not in back


def fights_of(lines, session_id) -> list[dict]:
    """Each fight of this night, in the order they began."""
    tonight = _of(lines, session_id)
    stands = _not_back(tonight)
    out = []
    fights = dict.fromkeys(ln["fightId"] for ln in tonight if _word(ln.get("fightId")))
    for fid in fights:
        mine = [ln for ln in tonight if ln.get("fightId") == fid]
        of = lambda *kinds, mine=mine: [ln for ln in mine if ln.get("type") in kinds]           # noqa: E731
        ended = of("encounter_end")
        start, stop = of("encounter_start"), _said(ended[-1]) if ended else {}
        a, b = _time(start[0].get("ts")) if start else None, _time(ended[-1].get("ts")) if ended else None
        # One answer for each hero of a save, however often its line was sent.
        saves = {json.dumps([_said(ln).get("call"), ln.get("characterId")]): ln for ln in of("save_rolled")}
        casts = [ln for ln in of("spell_cast") if stands(ln)]
        # The damage of a hit may come in a line of its own (app/core/twostep.js).
        dealt = {_said(ln).get("of") for ln in of("attack_damage") if _list(_said(ln).get("parts"))}
        landed = [ln for ln in of("damage_dealt") if _said(ln).get("via") == "stage"]
        out.append({
            "rounds": _whole(stop.get("rounds")), "minutes": round((b - a).total_seconds() / 60) if a and b and b >= a else None,
            "outcome": stop.get("outcome") if stop.get("outcome") in ("won", "lost", "ended") else None,
            "asked": len({json.dumps(_said(ln).get("call")) for ln in saves.values()}), "saves": len(saves),
            "rolled_there": sum(_said(ln).get("by") == "player" for ln in saves.values()),
            "real_dice": sum(_said(ln).get("by") == "hand" for ln in saves.values()),
            "reactions": len(of("reaction_called")), "casts": len(casts),
            # As openHits() in app/core/fight.js: no target yet, not a miss, and dice of damage in it.
            "hits": sum(not _said(ln).get("target") and _said(ln).get("hit") is not False and (bool(_list(_said(ln).get("parts"))) or ln.get("id") in dealt)
                        for ln in of("attack")),
            "spell_hits": sum(len(_list(_said(ln).get("hits"))) for ln in casts),
            "landed": len(landed), "landed_for": sum(bool(_word(ln.get("characterId"))) for ln in landed)})
    return out


def healing_of(lines, session_id) -> dict | None:
    """Hit points that came back to heroes, in a fight or out of one, without a rest.
    `others` counts what the DM gave to a foe, or to anybody else with no sheet."""
    every = [ln for ln in _of(lines, session_id, "healed") if _whole(_said(ln).get("amount"))]
    got = [_said(ln) for ln in every if _word(ln.get("characterId"))]
    if not every:
        return None
    return {"times": len(got), "points": sum(p["amount"] for p in got), "for_another": sum(bool(p.get("from")) for p in got),
            "by_dm": sum(p.get("via") in ("dm", "stage") for p in got), "others": len(every) - len(got)}


def loot_of(lines, drawer, session_id) -> dict:
    """`said` counts things: two heroes who held one thing have a line each."""
    things = {json.dumps([_said(ln).get("was"), _said(ln).get("item")]) for ln in _of(lines, session_id, "item_known")}
    return {"said": len(things), "still_veiled": sum(r.get("state") == "veiled" for r in drawer)}


def checks_of(lines, session_id) -> dict | None:
    """The checks sent to the phones, by their call and not by their lines: one
    call has a line for each hero. None when there was none."""
    called, answers = {}, {}
    for ln in _of(lines, session_id, "check_called", "check_answered"):
        p, hero = _said(ln), _word(ln.get("characterId"))
        call = _word(p.get("call"))
        if not call or not hero:
            continue
        if ln["type"] == "check_called":
            called.setdefault((call, hero), ln)
        elif (call, hero) in called:
            answers.setdefault((call, hero), []).append(ln)
    if not called:
        return None
    one = {call: _said(ln) for (call, _), ln in called.items()}
    last = [_said(a[-1]).get("by") for a in answers.values()]
    return {"checks": len(one), "told": sum(p.get("said") is True for p in one.values()), "group": sum(p.get("group") is True for p in one.values()),
            "asked": len(called), "answered": len(answers), "rolled_there": last.count("player"), "real_dice": last.count("hand"),
            "typed_by_dm": last.count("dm"), "again": sum((_whole(_said(ln).get("n")) or 0) > 0 for a in answers.values() for ln in a),
            **_waits([(_time(called[k].get("ts")), _time(a[0].get("ts"))) for k, a in answers.items() if _said(a[0]).get("by") != "dm"])}


def tried(lines, scenes, drawer, session_id, unread=(0, 0)) -> dict:
    night = next((n for n in nights(lines) if n["sessionId"] == session_id), {})
    return {"first": night.get("first"), "last": night.get("last"), "talks": talks_of(lines, scenes, session_id),
            "fights": fights_of(lines, session_id), "healing": healing_of(lines, session_id), "loot": loot_of(lines, drawer, session_id),
            "checks": checks_of(lines, session_id), "unread": unread, "not_seen": NOT_SEEN}


# --------------------------------------------------------------------------
# saying
# --------------------------------------------------------------------------

NOT_SEEN = [
    "a total you changed before you used a move;",
    "whether a move that was not used was put aside by you or sent anew by its player;",
    "a save no phone answered, one you rolled or decided, and what became of a save;",
    "what you said to a reaction;",
    'whether a hit that waited was put on somebody, missed or was put away. "Landed" counts what you typed yourself too;',
    'a check you asked for aloud ("Watch for it"), and whether a check was made;',
    "anything a phone showed. Ask the players.",
]
ENDS = {"won": "The foes were beaten.", "lost": "The heroes went down.", "ended": "It was ended with foes still up."}


def _n(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


def _long(seconds: float) -> str:
    if seconds < 90:
        return _n(round(seconds), "second")
    minutes = round(seconds / 60)
    if minutes < 60:
        return _n(minutes, "minute")
    return " ".join([_n(minutes // 60, "hour"), *([_n(minutes % 60, "minute")] if minutes % 60 else [])])


def _was(n: int, words: str) -> str:
    return f"{n} {'was' if n == 1 else 'were'} {words}"


def _waited(x: dict, what: str) -> list[str]:
    out = []
    if x["wait_mid"] is not None:
        out.append(f"- {what}: in the middle about {_long(x['wait_mid'])}, at the longest about {_long(x['wait_long'])}.")
    if x["wait_untold"]:
        out.append(f"- Of the waits, {x['wait_untold']} could not be told.")
    return out


def _talk(i: int, t: dict) -> list[str]:
    how = {"over": "It ran its course", "stopped": "You ended it"}.get(t["how"])
    out = [f"### Talk {i}", "", f"- {_n(t['turns'], 'turn')}, {t['back']} taken back" + (f", in {_n(t['minutes'], 'minute')}." if t["minutes"] is not None else ".")]
    if t["by_hand"]:
        out.append(f"- You changed a clock or a feeling by hand {_n(t['by_hand'], 'time')}.")
    out.append(f"- {t['from_phone']} came from a phone: {t['rolled_there']} rolled there, {t['real_dice']} with real dice. {_was(t['typed_by_dm'], 'typed or rolled by you')}.")
    out += _waited(t, "A move waited for you")
    if t["not_used"]:
        out.append(f"- {_n(t['not_used'], 'move was', 'moves were')} not used.")
    if t["one_roll"]:
        out.append("- One roll decided it.")
    out.append(f"- {how}, at step {t['deal'] + 1} of {STEPS}." if how and t["deal"] is not None else "- How it ended could not be told.")
    return [*out, ""]


def _fight(i: int, f: dict) -> list[str]:
    took = [_n(f["rounds"], "round") if f["rounds"] is not None else "", _n(f["minutes"], "minute") if f["minutes"] is not None else ""]
    out = [f"### Fight {i}", "", f"- {', '.join(x for x in took if x) or 'How long it took could not be told'}. {ENDS.get(f['outcome'], 'How it ended could not be told.')}",
           f"- Saves answered on a phone: {f['saves']}, for {_n(f['asked'], 'call')}. {f['rolled_there']} rolled there, {f['real_dice']} with real dice.",
           f"- Reactions called: {f['reactions']}. Spells cast: {f['casts']}.",
           f"- Hits rolled on a sheet: {f['hits']}, and {f['spell_hits']} from spells that need no save.",
           f"- Landed on a foe: {_n(f['landed'], 'time')}, {f['landed_for']} of them counted for a hero."]
    return [*out, ""]


def _checks(c: dict | None) -> list[str]:
    if not c:
        return ["- The app saw no check asked: none went to a phone.", ""]
    out = [f"- Checks asked of the phones: {c['checks']}. The DC was told in {c['told']}. As a group: {c['group']}.",
           f"- {c['answered']} of {_n(c['asked'], 'answer')} came: {c['rolled_there']} rolled there, {c['real_dice']} with real dice, {c['typed_by_dm']} typed by you.",
           *_waited(c, "An answer took")]
    if c["again"]:
        out.append(f"- A total corrected by a second try: {c['again']}.")
    return [*out, ""]


def _healing(h: dict | None) -> list[str]:
    out = [f"- Healing: {_n(h['times'], 'time')}, {_n(h['points'], 'hit point')}. {h['for_another']} from one hero to another, {h['by_dm']} by your own Heal button."
           if h and h["times"] else "- The app saw no hero healed, but for a rest."]
    if h and h["others"]:
        out.append(f"- Hit points you gave to a foe or somebody without a sheet: {_n(h['others'], 'time')}.")
    return [*out, ""]


def as_text(found: dict) -> str:
    """The page. Every word in it stands in this file."""
    a, b = (t.astimezone() if t else None for t in (found["first"], found["last"]))
    when = "a night whose time could not be told"
    if a and b:
        when = f"{a.day} {MONTHS[a.month - 1]} {a.year}, {a:%H:%M} to {b:%H:%M} ({_long((b - a).total_seconds())})"
    loot, (lines, files) = found["loot"], found["unread"]
    out = [f"# What was tried on {when}", "", "This page has numbers and times only, and no name. The waits are rough: two devices have two clocks.", "",
           "## Talks", ""]
    out += [x for i, t in enumerate(found["talks"], 1) for x in _talk(i, t)] or ["- The app saw no talk.", ""]
    out += ["## Things not named yet", "",
            f"- {_was(loot['said'], 'said to be what it is')}.",
            f"- Handed over and not yet said: {loot['still_veiled']} (all nights).", "", "## Checks", "", *_checks(found["checks"]), "## Fights", ""]
    out += [x for i, f in enumerate(found["fights"], 1) for x in _fight(i, f)] or ["- The app saw no fight.", ""]
    out += ["## Healing", "", *_healing(found["healing"])]
    if lines or files:
        out += ["## What could not be read", "", *([f"- {_n(lines, 'line')} of the log could not be read."] if lines else []),
                *([f"- {_n(files, 'file')} could not be read."] if files else []), ""]
    return "\n".join([*out, f"## {UNSEEN}", "", *(f"- {x}" for x in found["not_seen"]), ""])


MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


# --------------------------------------------------------------------------
# the command
# --------------------------------------------------------------------------

def _file_of(night: dict, every: list[dict]) -> str:
    """Its date, and a number behind it from the second night of that date on."""
    date = lambda n: f"{n['first'].astimezone():%Y-%m-%d}" if n["first"] else "no-date"          # noqa: E731
    before = [n for n in every[:every.index(night)] if date(n) == date(night)]
    return f"{date(night)}{f'-{len(before) + 1}' if before else ''}.md"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--night", metavar="ID", help="another night than the last, as --nights names it")
    ap.add_argument("--nights", action="store_true", help="list the nights and stop")
    ap.add_argument("--data", type=Path, default=DATA, help="the folder the app saves in")
    ap.add_argument("--out", type=Path, help="write the page here instead")
    args = ap.parse_args(argv)

    lines, bad = read_lines(args.data)
    every = nights(lines)
    if not every:
        print(NO_NIGHT, file=sys.stderr)
        return 1
    if args.nights:
        for n in every:
            a, b = (t.astimezone() if t else None for t in (n["first"], n["last"]))
            print(f"{n['sessionId']}  {f'{a:%Y-%m-%d %H:%M} to {b:%H:%M}' if a else 'no time'}, {_n(len(n['lines']), 'line')}")
        return 0
    night = every[-1] if not args.night else next((n for n in every if n["sessionId"] == args.night), None)
    if night is None:
        print("There is no such night. --nights lists them.", file=sys.stderr)
        return 1
    (scenes, bad_scenes), (drawer, bad_things) = read_kind(args.data / "scenes"), read_kind(args.data / "drawer")
    page = as_text(tried(lines, scenes, drawer, night["sessionId"], (bad, bad_scenes + bad_things)))
    file = args.out or args.data / "tried" / _file_of(night, every)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(page.encode("utf-8"))
    print(page)
    print(f"Written to {file}")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
