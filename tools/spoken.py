"""The DM's own spoken note, written down by whisper.cpp on this computer.

whisper.cpp comes with a small server of its own. When the DM has it running, the
app hands it the sound of one note and gives the words back. The address is
WHISPER_URL, or the one that program takes by itself.

THE SOUND STAYS HERE. Only an address of this computer is asked, whatever is set,
nothing is followed to another one, and no proxy is gone through. The sound is in
memory while it is written down and in no file. Neither the sound nor the words
are in the log.

IS IT WHISPER? Other programs take port 8080 as well, and a sound is sent to none
of them: whisper.cpp says its name in the head of every answer, and is asked for
it again before each note.

It is no connector: it has no key, no price and no model to choose, and it is
asked for one thing by one button. Whether Ollama is there is asked the same way,
in connectors.py.
"""
from __future__ import annotations

import base64
import binascii
import io
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
import wave

import connectors

MOST_SECONDS = 120
RATE = 16000                         # what whisper hears: 16 kHz, one voice, 16 bits
MOST_SOUND = MOST_SECONDS * RATE * 2 + 2 * RATE     # and a second over, for a button let go late
MOST_WORDS = 8000                    # letters: two minutes of the fastest talker are 3,000
ASK_FOR = 1.5                        # seconds, as connectors._reachable waits
WRITE_FOR = 180                      # a slow computer with a large model
KEPT_FOR = 20                        # how long an answer to "is it there" is good

_kept: dict = {}                     # address -> (when, is it there)
_one = threading.Lock()              # whisper writes one thing at a time


class Refused(Exception):
    """What the DM reads, and the status it goes with."""

    def __init__(self, words: str, status: int = 400):
        super().__init__(words)
        self.words, self.status = words, status


def _base() -> str:
    return str(connectors.setting("WHISPER_URL", "http://127.0.0.1:8080") or "").rstrip("/")


def _is_whisper(at: str) -> bool:
    try:
        with connectors._open_here(urllib.request.Request(f"{at}/health"), timeout=ASK_FOR) as res:
            return "whisper.cpp" in (res.headers.get("Server") or "").lower()
    except urllib.error.HTTPError as err:
        # An older one has no such page, or is still reading its model. It has its name in the head all the same.
        with err:
            return "whisper.cpp" in (err.headers.get("Server") or "").lower()
    except Exception:                                      # noqa: BLE001
        return False


def found(fresh: bool = False) -> dict:
    """{ found, at, elsewhere }: is it running, and where is it looked for?"""
    at = _base()
    if not connectors._at_home(at):
        return {"found": False, "at": connectors._shown(at), "elsewhere": True}
    had = _kept.get(at)
    if fresh or not had or time.monotonic() - had[0] > KEPT_FOR:
        had = _kept[at] = (time.monotonic(), _is_whisper(at))
    return {"found": had[1], "at": connectors._shown(at), "elsewhere": False}


def _sound(said) -> bytes:
    """The note as a sound whisper reads, made anew out of what was sent: nothing else that came along goes on."""
    if not isinstance(said, str) or not said:
        raise Refused("There was no sound in that.")
    if len(said) > MOST_SOUND * 4 // 3 + 200:
        raise Refused("A note is two minutes at most. Nothing was written down.", 413)
    try:
        with wave.open(io.BytesIO(base64.b64decode(said, validate=True))) as made:
            shape = made.getnchannels(), made.getsampwidth(), made.getframerate()
            # The number of frames in the head is only what the file says of itself.
            frames = made.readframes(min(made.getnframes(), MOST_SOUND // 2 + 1))
    except (binascii.Error, ValueError, wave.Error, EOFError, RuntimeError):
        raise Refused("That is not a sound the app can use.") from None
    if shape != (1, 2, RATE):
        raise Refused("That is not a sound the app can use.")
    if len(frames) > MOST_SOUND:
        raise Refused("A note is two minutes at most. Nothing was written down.", 413)
    if len(frames) < RATE // 5:                            # a tenth of a second
        raise Refused("That was too short. Hold the button while you speak.")
    out = io.BytesIO()
    with wave.open(out, "wb") as clean:
        clean.setnchannels(1)
        clean.setsampwidth(2)
        clean.setframerate(RATE)
        clean.writeframes(frames)
    return out.getvalue()


# What it writes for no words at all: [BLANK_AUDIO], (wind blowing), *music*.
_NO_WORDS = re.compile(r"\[[^\]\n]{0,60}\]|\((?:[a-z ]{0,40})\)|\*[^*\n]{0,40}\*|\u266a")


def _words(text) -> str:
    text = _NO_WORDS.sub(" ", str(text or ""))
    text = "".join(c if c.isprintable() else " " for c in text)
    return re.sub(r"\s+", " ", text).strip()[:MOST_WORDS]


def _form(sound: bytes) -> tuple[bytes, str]:
    mark = f"note{secrets.token_hex(16)}"
    fields = (("response_format", "json"), ("temperature", "0.0"), ("language", "auto"))
    body = b"".join(f'--{mark}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields)
    body += (f'--{mark}\r\nContent-Disposition: form-data; name="file"; filename="note.wav"\r\n'
             "Content-Type: audio/wav\r\n\r\n").encode() + sound + f"\r\n--{mark}--\r\n".encode()
    return body, f"multipart/form-data; boundary={mark}"


def write_down(said) -> str:
    """The words of one note: `said` is a WAV in base64. Raises Refused."""
    sound = _sound(said)
    at = _base()
    now = found(fresh=True)
    if not now["found"]:
        raise Refused(f"whisper.cpp is not answering at {now['at']}. Your note was not written down, and the sound is gone." if not now["elsewhere"]
                      else "WHISPER_URL names another computer. Your voice stays on this one, so nothing was sent.", 503)
    if not _one.acquire(timeout=WRITE_FOR):
        raise Refused("Another note is still being written down. Try again in a moment.", 503)
    try:
        body, kind = _form(sound)
        req = urllib.request.Request(f"{at}/inference", data=body, method="POST", headers={"Content-Type": kind})
        with connectors._open_here(req, timeout=WRITE_FOR) as res:
            raw = res.read(1 << 20)
        got = json.loads(raw.decode("utf-8", "replace"))
        text = got.get("text") if isinstance(got, dict) else None
        if not isinstance(text, str):
            raise ValueError("no text")
    except Refused:
        raise
    except Exception:                                      # noqa: BLE001
        raise Refused("whisper.cpp could not write that down. The sound is gone, so say it again.", 502) from None
    finally:
        _one.release()
    words = _words(text)
    if not words:
        raise Refused("No words were heard. Speak closer to the microphone, and hold the button until you are done.", 422)
    return words
