#!/usr/bin/env python3
"""Spoken lines for the DM: the words of app/data/dm-lines.json, in ElevenLabs voices.

    python tools/voicelines.py              what there is, what it would cost, what is left
    python tools/voicelines.py --first      one line of each speaker, to hear the voices
    python tools/voicelines.py --make       all that are missing, breadth first
        --most 20000    no more credits than this        --leave 5000   keep so many
        --only hag,dragon      these speakers alone      --model eleven_v3
    python tools/voicelines.py --voices     the voices of the account
    python tools/voicelines.py --cast hag=VOICE_ID

It uses credits the plan has left and never goes past them: what is left is read
before each line, and where it cannot be read nothing is sent. Stopped halfway,
the next run goes on where this one ended.

The recordings lie in data/lines on this computer, which git leaves out. They go
to the DM alone (serve.py), and are not to be passed on as single files.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connectors                                          # noqa: E402
import soundpack                                           # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / "app" / "data" / "dm-lines.json"
FOLDER = ROOT / "data" / "lines"
# The first of these the account has. A newer one says the directions in brackets as they are meant.
MODELS = ("eleven_v4", "eleven_v3", "eleven_multilingual_v2")
ACTS = ("eleven_v4", "eleven_v3")
BIGGEST = 4 * 1024 * 1024
OURS = ("premade", "generated")                            # what a speaker is given by itself
_making = threading.Lock()
_after = (0.0, 0)                                         # when the last line was made, and what was left then


class Refused(Exception):
    """Why not, in words for the DM."""


# ---- the words ---------------------------------------------------------------

def book() -> dict:
    return json.loads(LIST.read_text(encoding="utf-8"))


def lines() -> dict:
    """{id: {speaker, kind, text}}, in the order they are made: one of each
    speaker, then one of each kind, then the seconds. Credits that run out
    then leave everybody with something to say."""
    out = []
    for s, (name, who) in enumerate(book()["speakers"].items()):
        for k, (kind, texts) in enumerate(who["lines"].items()):
            for n, text in enumerate(texts):
                out.append(((n, k > 0, k, s), f"{name}-{kind}-{n + 1}", {"speaker": name, "kind": kind, "text": text}))
    return {lid: row for _, lid, row in sorted(out, key=lambda r: r[0])}


def book_names() -> list:
    return list(book()["speakers"])


def shown(text: str) -> str:
    """The words without the directions to the voice."""
    return re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", " ", text)).strip()


# ---- the folder --------------------------------------------------------------

def _read(folder: Path, name: str) -> dict:
    try:
        said = json.loads((folder / name).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return {}
    return {k: v for k, v in said.items() if isinstance(v, dict)} if isinstance(said, dict) else {}


def _write(folder: Path, name: str, body: bytes) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / f".{name}.{os.getpid()}.part"
    try:
        part.write_bytes(body)
        os.replace(part, folder / name)
    finally:
        part.unlink(missing_ok=True)


def _write_json(folder: Path, name: str, data: dict) -> None:
    _write(folder, name, json.dumps(data, indent=1, ensure_ascii=False).encode("utf-8"))


def find(folder: Path, lid: str, known: dict | None = None) -> Path | None:
    """The recording of a line, if it is one of ours and lies here itself."""
    if not isinstance(lid, str) or lid not in (known if known is not None else lines()):
        return None
    path = folder / f"{lid}.mp3"
    try:
        return path if path.is_file() and not path.is_symlink() and path.resolve().parent == folder.resolve() else None
    except OSError:
        return None


def listing(folder: Path) -> dict:
    """{id: {v, text, voice}}: `text` is what the recording says, where the list has changed since."""
    told, known, out = _read(folder, "lines.json"), lines(), {}
    for lid in known:
        path = find(folder, lid, known)
        if path is None:
            continue
        try:
            at, row = path.stat(), told.get(lid, {})
        except OSError:              # taken out between the look and this
            continue
        out[lid] = {"v": f"{at.st_mtime_ns:x}-{at.st_size:x}", **{k: row[k] for k in ("text", "voice") if isinstance(row.get(k), str)}}
    return out


# ---- the service -------------------------------------------------------------

def _ask(path: str, body: dict | None = None, timeout: float = 30):
    key = connectors.key_for("ELEVENLABS_API_KEY")
    if not key:
        raise Refused("There is no ElevenLabs key. Add yours in Settings, under Sound.")
    req = urllib.request.Request(f"{connectors.ELEVENLABS_URL.rsplit('/v1', 1)[0]}{path}",
                                 data=None if body is None else json.dumps(body).encode("utf-8"),
                                 method="GET" if body is None else "POST",
                                 headers={"xi-api-key": key, **({} if body is None else {"Content-Type": "application/json"})})
    with connectors._open(req, timeout=timeout) as resp:
        raw = resp.read(BIGGEST + 1)
    if len(raw) > BIGGEST:
        raise connectors.Unusable("too big")
    return raw


def _asked(path: str, what: str):
    try:
        return json.loads(_ask(path).decode("utf-8"))
    except Refused:
        raise
    except Exception as exc:                               # noqa: BLE001
        raise Refused(f"{what} could not be read. {connectors._why('elevenlabs', exc)}") from None


def credits_left() -> dict:
    """{left, resets}. A key can be made that may not read this: then nothing is spent on a guess."""
    said = _asked("/v1/user/subscription", "What credits are left")
    used, most = (said.get(k) if isinstance(said, dict) else None for k in ("character_count", "character_limit"))
    if not all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in (used, most)):
        raise Refused("ElevenLabs did not say how many credits are left. The key needs the right to read the user.")
    at = said.get("next_character_count_reset_unix")
    return {"left": max(0, int(most - used)), "resets": int(at) if isinstance(at, (int, float)) else None}


def model(wanted: str | None = None) -> dict:
    """{id, rate, longest}: `rate` is credits for one letter."""
    said = _asked("/v1/models", "The list of models")
    has = {m["model_id"]: m for m in said if isinstance(m, dict) and isinstance(m.get("model_id"), str)
           and m.get("can_do_text_to_speech") and not m.get("requires_alpha_access")} if isinstance(said, list) else {}
    mid = wanted if wanted else next((m for m in MODELS if m in has), None)
    if mid not in has:
        raise Refused(f"This ElevenLabs account has no model called {mid}." if mid else "This ElevenLabs account has none of the models the app knows.")
    rate = (has[mid].get("model_rates") or {}).get("character_cost_multiplier")
    return {"id": mid, "rate": rate if isinstance(rate, (int, float)) and rate > 0 else 1}


def voices() -> list:
    """[{id, name, category, labels}] of the account."""
    out, page = [], ""
    for _ in range(5):
        said = _asked("/v2/voices?page_size=100" + (f"&next_page_token={urllib.parse.quote(page, safe='')}" if page else ""), "The list of voices")
        for v in (said.get("voices") or []) if isinstance(said, dict) else []:
            if isinstance(v, dict) and re.fullmatch(r"[A-Za-z0-9]{8,64}", str(v.get("voice_id"))):
                labels = v.get("labels") if isinstance(v.get("labels"), dict) else {}
                out.append({"id": v["voice_id"], "name": str(v.get("name") or v["voice_id"])[:80], "category": str(v.get("category") or ""),
                            "labels": {k: str(x).lower() for k, x in labels.items() if isinstance(x, str)}, "about": str(v.get("description") or "").lower()})
        page = said.get("next_page_token") if isinstance(said, dict) and said.get("has_more") else None
        if not page:
            break
    return out


def _fits(want: dict, voice: dict) -> float:
    """How well a voice suits a speaker."""
    has = voice["labels"]
    words = " ".join([voice["name"].lower(), voice["about"], *has.values()])
    gender = has.get("gender", "")
    score = 40 if gender == want["gender"] else 10 if gender not in ("male", "female") else -100
    score += 12 if has.get("age", "").replace("-", "_").replace(" ", "_") == want["age"] else 0
    score += 8 if want["accent"] in has.get("accent", "") else 0
    score += 4 if "character" in words else 0
    return score + 5 * sum(w in words for w in want["words"])


def cast(folder: Path, has: list) -> dict:
    """{speaker: {id, name}}: whom the DM chose, then who has spoken for them so far, and for the rest the best that nobody has yet."""
    chosen, known = _read(folder, "cast.json"), {v["id"]: v for v in has}
    speakers = book()["speakers"]
    out = {s: {"id": c["id"], "name": known[c["id"]]["name"]} for s, c in chosen.items() if s in speakers and c.get("id") in known}
    for lid, row in sorted(_read(folder, "lines.json").items(), key=lambda x: str(x[1].get("made")) if isinstance(x[1], dict) else "", reverse=True):
        # New speakers in the list, or new voices in the account, do not change a voice halfway.
        s = lid.split("-")[0]
        if s in speakers and s not in out and isinstance(row, dict) and row.get("voice_id") in known:
            out[s] = {"id": row["voice_id"], "name": known[row["voice_id"]]["name"]}
    usable = [v for v in has if v["category"] in OURS] or has
    taken = {c["id"] for c in out.values()}
    pairs = sorted(((_fits(speakers[s]["voice"], v), s, v["id"]) for s in speakers if s not in out for v in usable), key=lambda p: (-p[0], p[1], p[2]))
    for score, s, vid in pairs:
        if s not in out and vid not in taken and score > 0:
            out[s] = {"id": vid, "name": known[vid]["name"]}
            taken.add(vid)
    shared = Counter(c["id"] for c in out.values())
    for s in speakers:                                     # more speakers than voices: some share one, and not all the same
        if s not in out and usable:
            v = max(usable, key=lambda v: (_fits(speakers[s]["voice"], v) - 12 * shared[v["id"]], v["id"]))
            out[s] = {"id": v["id"], "name": v["name"]}
            shared[v["id"]] += 1
    return out


def choose(folder: Path, speaker, voice, has: list | None = None) -> None:
    if speaker not in book_names():
        raise Refused("There is no speaker of that name.")
    found = next((v for v in (voices() if has is None else has) if v["id"] == voice), None)
    if not found:
        raise Refused("That voice is not in your ElevenLabs account.")
    with _making:
        _write_json(folder, "cast.json", {**_read(folder, "cast.json"), speaker: {"id": found["id"], "name": found["name"]}})


def cost(text: str, now: dict) -> int:
    return math.ceil(len(text if now["id"] in ACTS else shown(text)) * now["rate"])


def desk(folder: Path, wanted: str | None = None) -> dict:
    """All the DM needs before the first press."""
    now, has = model(wanted), voices()
    if not has:
        raise Refused("This ElevenLabs account has no voices.")
    made = listing(folder)
    return {**credits_left(), "model": now["id"], "rate": now["rate"], "acts": now["id"] in ACTS, "cast": cast(folder, has), "voices": [{k: v[k] for k in ("id", "name", "category")} for v in has],
            "missing": [{"id": lid, "speaker": r["speaker"], "credits": cost(r["text"], now)} for lid, r in lines().items() if lid not in made]}


def _wanted(now: dict, row: dict, who: dict) -> dict:
    acts = now["id"] in ACTS
    steady = who["stability"]
    return {"text": row["text"] if acts else shown(row["text"]), "model_id": now["id"],
            # The models that act know three grades of it.
            "voice_settings": {"stability": (0.0 if steady < 0.25 else 0.5 if steady < 0.75 else 1.0) if acts else steady,
                               "similarity_boost": 0.75, "speed": who["speed"]}}


def record(text: str, who: dict, now: dict, voice: dict, *, most: int, leave: int = 0, what: str = "line") -> tuple:
    """(MP3, credits, left): one text said by a voice, for `most` credits at the outside."""
    need = cost(text, now)
    if need > most:
        raise Refused(f"That {what} is {need} credits now, and not {most}. Nothing was sent.")
    global _after
    with _making:                                          # two at once would both see the same credits
        left = credits_left()["left"]
        if time.monotonic() - _after[0] < 60:              # their count may come a little late
            left = min(left, _after[1])
        if left - leave < need:
            raise Refused(f"{left} credits are left{f', and {leave} are to stay' if leave else ''}: too few for this {what}. Nothing was sent.")
        try:
            body = _ask(f"/v1/text-to-speech/{voice['id']}?output_format=mp3_44100_64", _wanted(now, {"text": text}, who), timeout=120)
        except Refused:
            raise
        except Exception as exc:                           # noqa: BLE001
            if connectors._may_be_billed(exc):
                _after = (time.monotonic(), left - need)
            raise Refused(connectors._why("elevenlabs", exc, now["id"])) from None
        _after = (time.monotonic(), left - need)
    if not soundpack.is_mp3(body):
        raise Refused("What came back is no recording, so it was not kept.")
    return body, need, left - need


_keeping = threading.Lock()


def make(folder: Path, lid, now: dict, voice: dict, *, most: int, leave: int = 0) -> dict:
    """One line, for `most` credits at the outside. {credits, left}."""
    row = lines().get(lid) if isinstance(lid, str) else None
    if not row:
        raise Refused("The app has no line of that name.")
    body, need, left = record(row["text"], book()["speakers"][row["speaker"]], now, voice, most=most, leave=leave)
    with _keeping:
        if (folder / f"{lid}.mp3").is_file():              # it was paid for
            (folder / "old").mkdir(parents=True, exist_ok=True)
            os.replace(folder / f"{lid}.mp3", folder / "old" / f"{lid}-{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 10**6:06d}.mp3")
        _write(folder, f"{lid}.mp3", body)
        _write_json(folder, "lines.json", {**_read(folder, "lines.json"), lid: {
            "text": shown(row["text"]), "voice": voice["name"], "voice_id": voice["id"], "model": now["id"], "credits": need, "made": time.strftime("%Y-%m-%d")}})
    return {"credits": need, "left": left}


# ---- by hand -----------------------------------------------------------------

def _whole(text: str) -> int:
    n = int(text)
    if n < 0:
        raise ValueError(text)
    return n


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--first", action="store_true")
    ap.add_argument("--make", action="store_true")
    ap.add_argument("--voices", action="store_true")
    ap.add_argument("--cast", metavar="SPEAKER=VOICE", action="append", default=[])
    ap.add_argument("--only", default="")
    ap.add_argument("--most", type=_whole)
    ap.add_argument("--leave", type=_whole, default=0)
    ap.add_argument("--model")
    a = ap.parse_args(argv)
    try:
        for pair in a.cast:
            choose(FOLDER, *(pair.split("=", 1) if "=" in pair else (pair, "")))
        if a.voices:
            for v in voices():
                print(f"{v['id']}  {v['name']}  ({v['category']}; {', '.join(v['labels'].values())})")
            return 0
        now, at = model(a.model), desk(FOLDER, a.model)
        only = {s.strip() for s in a.only.split(",") if s.strip()}
        if only - set(book_names()):
            raise Refused(f"No such speaker: {', '.join(sorted(only - set(book_names())))}. There are: {', '.join(book_names())}.")
        todo = [r for r in at["missing"] if not only or r["speaker"] in only]
        if a.first:
            done = {lid.split("-")[0] for lid in listing(FOLDER)}
            todo = list({r["speaker"]: r for r in reversed(todo) if r["speaker"] not in done}.values())[::-1]
        print(f"{at['left']} credits left{', until ' + time.strftime('%d %B, %H:%M', time.localtime(at['resets'])) if at['resets'] else ''}. "
              f"{len(todo)} lines to make, {sum(r['credits'] for r in todo)} credits, with {now['id']}.")
        for s, v in at["cast"].items():
            print(f"  {s:<12} {v['name']}")
        if not (a.make or a.first):
            print("Nothing was sent. --first makes one line of each speaker, --make makes them all.")
            return 0
        spent, wrong = 0, 0
        for i, r in enumerate(todo, 1):
            if a.most is not None and spent + r["credits"] > a.most:
                print(f"Stopped at {spent} credits: the next line would go past {a.most}.")
                break
            try:
                out = make(FOLDER, r["id"], now, at["cast"][r["speaker"]], most=r["credits"], leave=a.leave)
            except Refused as why:
                wrong += 1
                print(f"  {r['id']}: {why}")
                if wrong == 3 or "too few" in str(why):    # it is not this line
                    break
                continue
            spent, wrong = spent + out["credits"], 0
            print(f"  {i}/{len(todo)}  {r['id']}  {out['left']} left", flush=True)
        print(f"{spent} credits used. {len(listing(FOLDER))} of {len(lines())} lines are here, in {FOLDER}.")
        return 1 if wrong else 0
    except Refused as why:
        print(why)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. The next run goes on from here.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
