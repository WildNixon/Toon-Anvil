"""What is made to be heard in one campaign: its own words, said and recorded, and
the sounds of its scenes. And the plan, which is what a model wrote for all of it.

    data/studio/<campaign>/plan.json      the words: what to draw, to say and to hear
                           sounds.json    what each recording is
                           <id>.mp3       the recordings

They stay on this computer, because their maker does not let them be passed on
as single files (docs/SFX-HANDOFF.md), and go to the DM alone (serve.py): a box
of a scene that was not read out yet is nothing for a player's phone. What is
replaced or taken out goes to old/ beside them: it cost money. The pictures are
kept in the records they belong to, and not here.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import threading
import time
from pathlib import Path

import connectors
import soundpack
import voicelines
from voicelines import Refused

MOST_PLAN = 4 * 1024 * 1024                 # letters of it
MOST_TEXT = 2400                            # in one recording: the newer voices take no more at once
MOST_SOUND = 3 * 1024 * 1024
# What the page tells of a recording, and how long it may be.
TOLD = {"text": MOST_TEXT, "name": 120, "person": 200, "page": 200, "speaker": 40}
KINDS = ("aloud", "line", "sound")
_lock = threading.Lock()


def folder(data: Path, campaign) -> Path:
    """Where it lies. An id is a name, and never a way to another folder."""
    if not isinstance(campaign, str) or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,119}", campaign):
        raise Refused("There is no campaign of that name.")
    return data / "studio" / campaign


def _id(sid) -> str:
    if not isinstance(sid, str) or not re.fullmatch(r"(?:aloud|line|sound)-[a-z0-9]{4,40}", sid):
        raise Refused("That is no name for a recording.")
    return sid


def _told(row: dict) -> dict:
    out = {k: row[k][:n] for k, n in TOLD.items() if isinstance(row.get(k), str)}
    return {**out, **({"loop": True} if row.get("loop") is True else {})}


def _set_aside(where: Path, name: str) -> None:
    """A file that cannot be read is no empty one: it goes to old/ before another takes its place."""
    try:
        good = isinstance(json.loads((where / name).read_text(encoding="utf-8-sig")), dict)
    except FileNotFoundError:
        return
    except (OSError, ValueError, RecursionError):
        good = False
    if not good:
        soundpack._put_away(where, name)


def find(where: Path, sid) -> Path | None:
    try:
        path = where / f"{_id(sid)}.mp3"
        return path if path.is_file() and not path.is_symlink() and path.resolve().parent == where.resolve() else None
    except (Refused, OSError):
        return None


def listing(where: Path) -> dict:
    """{id: {v, kind, text, name, person, page, speaker, loop, voice}}"""
    out = {}
    for sid, row in voicelines._read(where, "sounds.json").items():
        path = find(where, sid)
        if path is None:
            continue
        try:
            at = path.stat()
        except OSError:              # taken out between the look and this
            continue
        out[sid] = {"v": f"{at.st_mtime_ns:x}-{at.st_size:x}", "kind": sid.split("-")[0], **_told(row),
                    **{k: row[k] for k in ("voice", "made") if isinstance(row.get(k), str)}}
    return out


def plan(where: Path) -> dict:
    try:
        said = json.loads((where / "plan.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return {}
    return said if isinstance(said, dict) else {}


def keep_plan(where: Path, said, was=None) -> dict:
    """Save it. `was` is the stamp of the one it was made from: one that another window saved since is not written over."""
    if not isinstance(said, dict):
        raise Refused("That is no plan.")
    with _lock:
        now = plan(where).get("stamp")
        if now != was:
            raise Refused("The words were changed in another window. Open this part again.")
        _set_aside(where, "plan.json")
        kept = {**said, "stamp": f"{time.time_ns():x}"}
        body = json.dumps(kept, ensure_ascii=False)
        if len(body) > MOST_PLAN:
            raise Refused("There are too many words in it to keep.")
        voicelines._write(where, "plan.json", body.encode("utf-8"))
    return kept


def _keep(where: Path, sid: str, body: bytes, row: dict) -> None:
    with _lock:
        # The recording first: a list that names one that is not there is a fault, the other way round is none.
        part = where / f".{sid}.{os.getpid()}.part"
        where.mkdir(parents=True, exist_ok=True)
        try:
            part.write_bytes(body)
            soundpack._put_away(where, f"{sid}.mp3")
            os.replace(part, where / f"{sid}.mp3")
        finally:
            part.unlink(missing_ok=True)
        _set_aside(where, "sounds.json")
        voicelines._write_json(where, "sounds.json", {**voicelines._read(where, "sounds.json"), sid: {**row, "made": time.strftime("%Y-%m-%d")}})


def say(where: Path, sid, row, *, model, voice, credits) -> dict:
    """Have one text of the campaign said. {credits, left}.

    The words are the DM's, or their book's. So the switch for books lets them
    out, as it does everywhere else, and it is asked here and not on the page.
    """
    sid = _id(sid)
    if sid.startswith("sound-") or not isinstance(row, dict) or not isinstance(row.get("text"), str) or not voicelines.shown(row["text"]):
        raise Refused("There are no words to say.")
    if len(row["text"]) > MOST_TEXT:
        raise Refused("That is too long for one recording.")
    if type(credits) is not int or credits < 1 or not isinstance(model, str):
        raise Refused("The page did not say what it agreed to. Nothing was sent. Load it again.")
    if not connectors.books_away():
        raise Refused("These words are your book's or your own, and they stay on this computer. Settings, under Helpers, can let a service read parts of them.")
    who = voicelines.book()["speakers"].get(row.get("speaker"))
    if not who:
        raise Refused("There is no speaker of that name.")
    has = next((v for v in voicelines.voices() if v["id"] == voice), None)
    if not has:
        raise Refused("That voice is not in your ElevenLabs account.")
    now = voicelines.model(model)
    body, need, left = voicelines.record(row["text"], who, now, has, most=credits, what="text")
    _keep(where, sid, body, {**_told(row), "text": voicelines.shown(row["text"]), "voice": has["name"], "voice_id": has["id"], "model": now["id"], "credits": need})
    return {"credits": need, "left": left}


def keep(where: Path, sid, row, audio) -> None:
    """Save a sound that the page had made (/api/sfx/generate)."""
    sid = _id(sid)
    head = "data:audio/mpeg;base64,"
    if not sid.startswith("sound-") or not isinstance(row, dict):
        raise Refused("That is no name for a sound.")
    if not isinstance(audio, str) or not audio.startswith(head) or len(audio) > MOST_SOUND * 4 // 3 + 100:
        raise Refused("That is not an MP3 the app can keep.")
    try:
        body = base64.b64decode(audio[len(head):], validate=True)
    except (ValueError, binascii.Error):
        body = b""
    if not soundpack.is_mp3(body):
        raise Refused("That is not an MP3 the app can keep.")
    _keep(where, sid, body, _told(row))


def drop(where: Path, sid) -> None:
    sid = _id(sid)
    with _lock:
        told = voicelines._read(where, "sounds.json")
        if told.pop(sid, None) is not None:
            voicelines._write_json(where, "sounds.json", told)
        soundpack._put_away(where, f"{sid}.mp3")
