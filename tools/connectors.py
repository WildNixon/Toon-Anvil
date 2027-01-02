"""Optional outbound connectors: LLM, images, sound.

    Nothing here is required. Toon Anvil is an offline tool that can phone out
    if you give it somewhere to phone.

KEYS
----
No key ships with this project. A key is read from ONE of:

    1. an environment variable, or
    2. secrets.json in the project root, which .gitignore excludes. Settings
       writes it there (`save_secret`, called by /api/keys in serve.py), and
       only for somebody at the computer that runs the server.

A key goes in and never comes out. The page calls the local server, the server
calls the provider. That removes two standard failure modes at once: a key
sitting in localStorage where any injected script can read it, and provider
CORS refusing a request that originates from a browser.

`describe()` reports only WHETHER a key is present and where it was set, never
any part of it. What a provider answers is told in our own words (`_why`), and
`without_keys` goes over every answer once more before it leaves.

PROVIDERS
---------
    llm     ollama (local, no key) | anthropic | openai | openrouter
    image   local Stable Diffusion (Automatic1111) | openrouter | openai | retrodiffusion
    sfx     elevenlabs (generate) | freesound (search, CC-licensed)

Which of them does a job is the DM's to choose, job by job (`save_job`). With
no choice it is Automatic. For text that is the job's RUNG in the catalogue: a
list of services and models in order, of which the first that is set up does it,
with the model on this computer last. The DM may put another model behind a rung
(`save_rung`), and a page may ask for another rung for one press. The DM's own
words stay on this computer whatever the rung, but for two switches the DM may
turn on: one for recaps (`RECAP_JOBS`), and one for the works that read a book
or the text of the DM's homebrew (`BOOK_JOBS`).
A picture is never bought on Automatic.

A local provider costs nothing, needs no key, and works on a train - which is
the rest of this project's posture too.
"""
from __future__ import annotations

import base64
import concurrent.futures
import http.client
import json
import math
import os
import re
import secrets
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlsplit

import spend

try:
    import truststore

    truststore.inject_into_ssl()
except ImportError:                                        # pragma: no cover
    pass

ROOT = Path(__file__).resolve().parent.parent
SECRETS = ROOT / "secrets.json"
# What a key actually unlocks, and roughly what it costs. Under app/
# because the browser has to fetch the same file this module reads -
# two copies of "what is on offer" would drift, and the one the user
# reads is the one that matters.
CAPABILITIES = ROOT / "app" / "data" / "connector-capabilities.json"

TIMEOUT = 120

# The hosted services. Names, so that a test can put a stand-in there.
ANTHROPIC_URL = "https://api.anthropic.com/v1"
ELEVENLABS_URL = "https://api.elevenlabs.io/v1"
FREESOUND_URL = "https://freesound.org/apiv2"
OPENROUTER_URL = "https://openrouter.ai/api/v1"
OPENAI_URL = "https://api.openai.com/v1"
RETRO_URL = "https://api.retrodiffusion.ai/v2"

# provider id -> the name its key goes by. With the cap, all that Settings may
# write into secrets.json.
KEYS = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY",
        "openrouter": "OPENROUTER_API_KEY",
        "elevenlabs": "ELEVENLABS_API_KEY", "freesound": "FREESOUND_API_KEY",
        "retrodiffusion": "RETRODIFFUSION_API_KEY"}
CAP = spend.BUDGET_ENV
AMOUNTS = {CAP: "cap", spend.EVENING_ENV: "limit for one evening", spend.PRESS_ENV: "limit for one press"}
RUNGS = "TOON_ANVIL_RUNGS"          # rung id -> the model the DM put behind it, in secrets.json
JOBS = "TOON_ANVIL_JOBS"            # capability id -> who does it, in secrets.json
SERVICE = {"anthropic": "Anthropic", "openai": "OpenAI", "openrouter": "OpenRouter",
           "elevenlabs": "ElevenLabs", "retrodiffusion": "Retro Diffusion",
           "freesound": "Freesound", "ollama": "Ollama", "sd-local": "Stable Diffusion"}


# --------------------------------------------------------------------------
# secrets
# --------------------------------------------------------------------------

def _secrets() -> dict:
    """Read secrets.json, if the user made one. Never cached: editing it should
    take effect without restarting the server."""
    try:
        return _read_secrets()
    except (NotSaved, OSError):
        return {}


class NotSaved(ValueError):
    """A key or a cap that was not taken, in words for the person who typed it."""


def _read_secrets() -> dict:
    """secrets.json as it stands. NotSaved when it is there and makes no sense."""
    try:
        # -sig: Notepad puts a mark in front, and the whole file read as broken.
        data = json.loads(SECRETS.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise NotSaved("The file secrets.json in the app's folder is damaged, so nothing was "
                       "written to it. Mend it or move it away, then try again.") from None
    return data


def secrets_damaged() -> bool:
    try:
        _read_secrets()
    except NotSaved:
        return True
    except OSError:
        pass
    return False


_secrets_lock = threading.Lock()


def _clean_key(value) -> str:
    value = value.strip() if isinstance(value, str) else ""
    if not value:
        raise NotSaved("Nothing was pasted.")
    if re.search(r"\s", value):
        raise NotSaved("A key is one piece, with no spaces or line breaks. Copy only the key.")
    if not re.fullmatch(r"[!#-&(-~]+", value):       # printable ASCII, no quotes
        raise NotSaved("There are signs in it that no key has. Copy only the key, without quotes.")
    if len(value) < 16:
        raise NotSaved("That is too short to be a key. Copy all of it.")
    if len(value) > 400:
        raise NotSaved("That is too long to be a key. Copy only the key.")
    return value


def _clean_cap(value, what: str = "cap") -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not 1 <= value <= 1_000_000:
        raise NotSaved(f"The {what} is an amount from 0.01 to 10,000 dollars.")
    return round(value, 2)


def save_secret(name, value=None, *, remove: bool = False) -> None:
    """Save or remove one key, the cap or a limit. Raises NotSaved, with words to show.

    The file is read, changed and swapped in whole under a lock, so nothing
    else in it is touched and a cut leaves the old one.
    """
    if name not in (*KEYS.values(), *AMOUNTS):
        raise NotSaved("That is not something Settings can save.")
    if (os.environ.get(name) or "").strip():
        raise NotSaved("This is set on this computer outside the app, and that one is used.")
    if not remove:
        value = _clean_cap(value, AMOUNTS[name]) if name in AMOUNTS else _clean_key(value)
    with _secrets_lock:
        data = _read_secrets()
        if remove:
            if name not in data:
                return
            del data[name]
        else:
            data[name] = value
        _write_secrets(data)
    _lists.clear()                       # another key may see other models


def save_job(job, service=None, model=None) -> None:
    """Who does one job. No service, or "auto", is Automatic again."""
    cap = capability(job) if isinstance(job, str) and job else None
    if not cap or cap.get("internal") or cap.get("status") != "built":
        raise NotSaved("That is not a job the app has.")
    choice = None
    if service not in (None, "auto"):
        if not _may_do(cap, service):
            raise NotSaved("That service cannot do this job." if service not in cap["providers"] or service not in KEYS
                           else "Recaps stay on this computer. Turn on the switch for them first." if _reads_evening(cap)
                           else "Your books stay on this computer. Turn on the switch for them first." if _reads_books(cap)
                           else "This reads your book and the record of your evenings, so they stay on this computer. Turn on both switches first." if _reads_both(cap)
                           else "That service cannot do this job.")
        if service in KEYS and not key_for(KEYS[service]):
            raise NotSaved(f"{SERVICE[service]} has no key yet.")
        choice = {"service": service}
        if service not in NO_MODELS:
            choice.update(_checked_model(cap, service, model))
    with _secrets_lock:
        data = _read_secrets()
        jobs = data.get(JOBS) if isinstance(data.get(JOBS), dict) else {}
        if choice:
            jobs[job] = choice
        else:
            jobs.pop(job, None)
        data[JOBS] = jobs
        _write_secrets(data)


def save_rung(rung, service=None, model=None) -> None:
    """Which model stands behind a rung. No service, or "auto", is as it came."""
    row = rung_row(rung)
    if not row:
        raise NotSaved("That is not a rung the app has.")
    choice = None
    if service not in (None, "auto"):
        if service not in rung_services(rung):
            raise NotSaved("Only a model on this computer can stand there." if rung == HERE
                           else "That service cannot stand there.")
        if service in KEYS and not key_for(KEYS[service]):
            raise NotSaved(f"{SERVICE[service]} has no key yet.")
        got = _checked_model(_typical(row), service, model)
        choice = {"service": service, "model": got["model"], "name": got["name"]}
        if service == "openrouter":
            # The one service whose prices are not in the catalogue.
            choice["price"] = next((m["price"] for m in _known_list(service) if m["id"] == model), None)
    with _secrets_lock:
        data = _read_secrets()
        rungs = data.get(RUNGS) if isinstance(data.get(RUNGS), dict) else {}
        if choice:
            rungs[rung] = choice
        else:
            rungs.pop(rung, None)
        data[RUNGS] = rungs
        _write_secrets(data)


def rung_choice(rung) -> dict | None:
    """The model the DM put behind a rung, or None for the one it came with."""
    rungs = _secrets().get(RUNGS)
    got = rungs.get(rung) if isinstance(rungs, dict) and isinstance(rung, str) else None
    return got if isinstance(got, dict) and got.get("service") in rung_services(rung) \
        and isinstance(got.get("model"), str) else None


def save_recap_away(on) -> None:
    """May a service outside this computer smooth recaps? Turning it on sends
    nothing and chooses nobody. Turning it off lets a chosen service go."""
    _save_switch(AWAY, RECAP_JOBS + WHOLE_JOBS, on)


def save_books_away(on) -> None:
    """May a service outside this computer read parts of the DM's books? The same
    way: on sends nothing, and off lets go of every service that was chosen for it."""
    _save_switch(BOOKS_AWAY, BOOK_JOBS + WHOLE_JOBS, on)


def _save_switch(name: str, over: tuple, on) -> None:
    if not isinstance(on, bool):
        raise NotSaved("That is neither on nor off.")
    with _secrets_lock:
        data = _read_secrets()
        jobs = data.get(JOBS) if isinstance(data.get(JOBS), dict) else {}
        jobs.pop(name, None)
        if on:
            jobs[name] = True
        else:
            for job in over:
                choice = jobs.get(job)
                if not (isinstance(choice, dict) and choice.get("service") in LOCAL):
                    jobs.pop(job, None)
        data[JOBS] = jobs
        _write_secrets(data)


def job_choice(job) -> dict | None:
    """What the DM chose for a job, or None for Automatic."""
    jobs = _secrets().get(JOBS)
    got = jobs.get(job) if isinstance(jobs, dict) and isinstance(job, str) else None
    return got if isinstance(got, dict) and isinstance(got.get("service"), str) else None


def _write_secrets(data: dict) -> None:
    from table import patiently                            # noqa: PLC0415
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    raw = text.encode("utf-8", "surrogatepass")
    path = Path(os.path.realpath(SECRETS))                 # somebody may keep a link there
    # The name ends as .gitignore expects: this holds the keys too.
    tmp = path.with_name(".tmp.secrets.json")
    try:
        tmp.unlink(missing_ok=True)                        # left by a cut, with who knows what rights
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        patiently(tmp.replace, path)
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


PIECE = 8                            # signs of a key in a row that count as the key


def _pieces() -> set:
    """Every run of PIECE signs of every key of ours, as it is and the ways it
    may come back: url-encoded, backwards, in base64 or hex. In small letters."""
    out = set()
    for key in {k for n in KEYS.values() for k in (key_for(n),) if k and len(k) >= PIECE}:
        raw = key.encode("utf-8")
        ways = [key, key[::-1], quote(key, safe=""), raw.hex()]
        # base64 looks different for each place in the text the key can start at.
        ways += [base64.b64encode(raw[skip:]).decode("ascii").rstrip("=") for skip in range(3)]
        for way in ways:
            way = way.lower()
            out |= {way[i:i + PIECE] for i in range(len(way) - PIECE + 1)}
    return out


def without_keys(out):
    """An answer with every piece of a key of ours blotted out. The errors in it
    are our own words already; this is for what a model or a search says."""
    pieces = _pieces()

    def blot(text: str) -> str:
        low = text.lower()
        if len(low) != len(text):            # a few letters change length: then all of it goes by the small ones
            text = low
        done, at, i = [], 0, 0
        while i <= len(low) - PIECE:
            if low[i:i + PIECE] in pieces:
                end = i + PIECE
                while end < len(low) and low[end - PIECE + 1:end + 1] in pieces:
                    end += 1
                done += [text[at:i], "(key hidden)"]
                at = i = end
            else:
                i += 1
        return "".join([*done, text[at:]]) if done else text

    def clean(v, name=""):
        if isinstance(v, str):
            # A picture or a sound: megabytes, and nobody reads them as text.
            return v if name in ("image", "audio") and v.startswith("data:") else blot(v)
        if isinstance(v, dict):
            return {blot(str(k)): clean(x, k) for k, x in v.items()}
        return [clean(x) for x in v] if isinstance(v, list) else v
    return clean(out) if pieces else out


class ServiceSaid(Exception):
    """An error a service put inside an answer that calls itself fine."""

    status = None                            # of a task, where the answer had one
    began = False                            # it had begun to answer, so it may count it

    def __init__(self, code, words=""):
        super().__init__()
        self.code, self.words = code if isinstance(code, int) else 0, str(words or "")


def _why(provider: str, exc: Exception, model: str | None = None) -> str:
    """What went wrong, in our words. Never the service's and never the
    exception's: a service can say the key back, and a library quotes the
    header or the address it choked on."""
    who = SERVICE.get(provider, provider)
    code, words = None, ""
    if isinstance(exc, ServiceSaid):
        code, words = exc.code, exc.words
    elif isinstance(exc, urllib.error.HTTPError):
        code = exc.code
        try:
            words = exc.read(65536).decode("utf-8", "replace")
        except Exception:                                  # noqa: BLE001
            pass
    if code == 0:
        return f"{who} could not do this. Try again later."
    if code is not None:
        # The words are only looked at, to tell two meanings of one number apart.
        if provider == "openrouter" and code in (404, 503) \
                and re.search(r"data policy|privacy|routing requirement|no (allowed|available) provider",
                              words, re.I):
            return ("No service at OpenRouter offers this model without training on what is sent. "
                    "Choose another model in Settings.")
        if provider == "openrouter" and code == 403:
            return "OpenRouter would not take these words, or this key may not use this model."
        if code in (401, 403) and provider in KEYS:
            return f"The key was refused by {who}."
        if code == 402:
            return f"There is no credit left at {who}."
        if code == 404 and model:
            return f"{who} has no model called {model}. Choose another in Settings."
        if code == 429:
            return f"{who} is busy, or your limit there is used up. Try again in a while."
        if code in (502, 503) and provider == "openrouter":
            return "The model is not running at the moment. Try again, or choose another in Settings."
        if code >= 500:
            return f"{who} has a problem of its own ({code}). Try again later."
        return f"{who} refused the request ({code}). The account there may have no credit."
    late = (TimeoutError, socket.timeout)                    # two names up to Python 3.9
    if isinstance(exc, late) or isinstance(getattr(exc, "reason", None), late):
        return f"{who} did not answer in time."
    if isinstance(exc, OSError):
        return f"{who} could not be reached. Is this computer online?" if provider in KEYS \
            else f"{who} could not be reached. Is it started?"
    return f"{who} gave an answer the app cannot use ({type(exc).__name__})."


class Unusable(ValueError):
    """An answer came, and it is not one."""


def _may_be_billed(exc: Exception) -> bool:
    """Did the request perhaps reach the service, with no word on how it ended?"""
    if isinstance(exc, ServiceSaid):
        return exc.began
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in (408, 504, 524)       # somebody in between gave up waiting
    if isinstance(exc, http.client.InvalidURL) or isinstance(exc, UnicodeEncodeError) \
            or type(exc) is ValueError:          # the key does not fit in a header
        return False
    return not isinstance(getattr(exc, "reason", None),
                          (ConnectionRefusedError, socket.gaierror, ssl.SSLCertVerificationError))


def _failed(service: str, exc: Exception, model: str | None = None, **more) -> dict:
    return {"ok": False, "provider": service, "model": model, "error": _why(service, exc, model),
            **({"notKnown": True} if _may_be_billed(exc) else {}), **more}


HERE = "here"                               # the rung for all that may not leave this computer
WRITERS = ("ollama", "anthropic", "openai", "openrouter")


def rung_row(rung) -> dict | None:
    return next((r for r in catalogue().get("rungs") or [] if isinstance(rung, str) and r.get("id") == rung), None)


def rung_services(rung) -> tuple:
    return LOCAL_LLM if rung == HERE else WRITERS


def _rung_of(cap: dict) -> str:
    """The rung of a job when nobody says another. The DM's own words stay here,
    and a book does until the DM turns its switch on."""
    return HERE if cap.get("contentClass") == "user" and not _goes_by_rung(cap) else cap.get("rung") or "steady"


def _typical(row: dict) -> dict:
    """A rung as if it were a job: one typical press, for its price."""
    return {"kind": "llm", "est": row.get("est") or {}, "providers": list(rung_services(row.get("id")))}


def _behind(row: dict, service: str) -> tuple[str | None, str | None]:
    """(model, its name) of a service on a rung. What the DM put there wins,
    then a model set for that service outside the app, then the catalogue's."""
    choice = rung_choice(HERE if service in LOCAL_LLM and row["id"] != HERE else row["id"])
    mine = rung_choice(row["id"])
    for got in (mine, choice):
        if got and got["service"] == service:
            return got["model"], got.get("name") or got["model"]
    entry = next((e for e in row.get("try") or [] if e.get("service") == service), {})
    model, name = entry.get("model"), entry.get("name")
    if service == "ollama":
        return setting("OLLAMA_MODEL", "llama3.2"), None
    if service == "openai" and _openai_base() != OPENAI_URL:
        model, name = "gpt-4o-mini", None                  # somebody's own server, with its own names
    said = setting({"anthropic": "ANTHROPIC_MODEL", "openai": "OPENAI_MODEL"}.get(service, ""))
    return (said, None) if said and said != model else (model, name)


def _on_rung(rung: str, cap: dict, preferred: str | None = None) -> tuple[str | None, str | None, str | None, str | None]:
    """(service, model, name, refusal): who does this job on this rung now. No
    service and no refusal: nobody on it is set up."""
    row = rung_row(rung)
    if not row:
        return None, None, None, None
    ready = _providers()
    may = [e["service"] for e in row.get("try") or [] if ready.get(e.get("service"), {}).get("configured")
           and (not cap or _may_do(cap, e["service"]))]
    choice = rung_choice(rung)
    if preferred in may:
        service = preferred
    elif choice:
        # Kept or refused, like the choice for a job: never handed to another.
        service, who = choice["service"], SERVICE[choice["service"]]
        if cap and not _may_do(cap, service):
            return None, None, None, f"You chose {who} for {row['name']}, and it cannot do this job. Choose another for it in Settings."
        if service in KEYS and not key_for(KEYS[service]):
            return None, None, None, (f"You chose {who} for {row['name']}, and its key is gone. "
                                      "Add it again or choose another in Settings.")
        if service in LOCAL and not ready[service]["configured"]:
            return None, None, None, None if rung == HERE else (
                f"You chose a model on this computer for {row['name']}, and Ollama does not answer. "
                "Start it or choose another in Settings.")
    elif may:
        service = may[0]
    else:
        return None, None, None, None
    return (service, *_behind(row, service), None)


def _priced(service: str, model: str | None, prices: dict, rung: str | None = None) -> dict | None:
    """The price of a model on a rung. None: nobody gives one."""
    choice = rung_choice(rung) if rung else None
    if service == "openrouter":
        return choice.get("price") if choice and isinstance(choice.get("price"), dict) else None
    return price_of(service, model, prices)


def describe_rungs() -> list[dict]:
    """The rungs as Settings shows them: who stands behind each at this moment."""
    prices, out = catalogue().get("prices", {}), []
    for row in catalogue().get("rungs") or []:
        service, model, name, refusal = _on_rung(row["id"], _typical(row))
        price = _priced(service, model, prices, row["id"]) if service else None
        # The model it came with, for the line that puts it back.
        first = next(iter(row.get("try") or []), {})
        out.append({"id": row["id"], "name": row["name"], "for": row.get("for"), "services": list(rung_services(row["id"])),
                    "choice": {k: v for k, v in (rung_choice(row["id"]) or {}).items() if k != "price"} or None,
                    "first": first.get("name") or first.get("model"),
                    "service": service, "label": SERVICE.get(service, service), "model": model, "modelName": name or model,
                    "refusal": refusal, "cents": _use_cents(_typical(row), price),
                    "keptDays": (price or {}).get("keptDays") if service == "anthropic" else None})
    return out


def catalogue() -> dict:
    """The capability map. Never cached, for the same reason secrets are
    not: editing the file should take effect without a restart."""
    try:
        data = json.loads(CAPABILITIES.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        # A missing or broken catalogue must not take the app down - it
        # is a menu, not a dependency. The UI shows providers alone.
        return {}


def estimate_cents(cap: dict, provider: str, prices: dict) -> float | None:
    """Roughly what one use of this capability costs on this provider.

    None means "we cannot say", which is a real answer and must never be
    rendered as 0. A zero here is a CLAIM that something is free, and
    only a local provider gets to make it.
    """
    p = prices.get(provider)
    if not isinstance(p, dict):
        return None
    est = cap.get("est") or {}
    if cap.get("kind") == "llm":
        if "inPerMTok" not in p:
            return None
        return spend.tokens_cents(p, est.get("inTokens", 0), est.get("outTokens", 0))
    if cap.get("kind") == "image" and "perImage" in p:
        return est.get("images", 1) * p["perImage"]
    if cap.get("kind") == "sfx":
        if "perSecond" in p:
            return est.get("seconds", 0) * p["perSecond"]
        if "perSearch" in p:
            return p["perSearch"]
    return None


def price_of(provider: str, model: str | None, prices: dict) -> dict:
    """What a model costs, for the ledger. A model with no known price counts
    as the dearest of its service: the cap must not be passed by not knowing."""
    p = prices.get(provider)
    if not isinstance(p, dict):
        return {}
    known = p.get("models") or {}
    if provider == "openai" and _openai_base() != OPENAI_URL:
        return p                             # somebody's own server, with its own names
    if model in known:                       # first: it knows what remembered words cost
        return known[model]
    if not model or model == p.get("model") or not known:
        return p
    dearest = max(known.values(), key=lambda m: m.get("outPerMTok", 0))
    return {**{k: v for k, v in dearest.items() if k != "keptDays"}, "guess": True}


def key_for(name: str) -> str | None:
    """A key by name, from the environment first, then secrets.json."""
    env = os.environ.get(name)
    if env and env.strip():
        return env.strip()
    val = _secrets().get(name)
    return val.strip() if isinstance(val, str) and val.strip() else None


def setting(name: str, default: str | None = None) -> str | None:
    """A non-secret setting - a base URL, a model name."""
    return os.environ.get(name) or _secrets().get(name) or default


# --------------------------------------------------------------------------
# discovery
# --------------------------------------------------------------------------

def _ollama_base() -> str:
    return setting("OLLAMA_URL", "http://127.0.0.1:11434")


def _at_home(url: str) -> bool:
    """Is that address this computer?"""
    try:
        return urlsplit(url).hostname in ("127.0.0.1", "localhost", "::1")
    except ValueError:
        return False


_ollama_kept: dict = {}              # address -> (when, its models as it lists them, or None)


def _ollama_rows(fresh: bool = False) -> list | None:
    """The models of that Ollama, as it lists them. None when it does not say."""
    at = _ollama_base()
    had = _ollama_kept.get(at)
    if fresh or not had or time.monotonic() - had[0] > _PROBE_TTL:
        try:
            rows = _get_json(f"{at}/api/tags", timeout=5).get("models")
            rows = [m for m in rows if isinstance(m, dict) and isinstance(m.get("name"), str)] if isinstance(rows, list) else None
        except Exception:                                  # noqa: BLE001
            rows = None
        had = _ollama_kept[at] = (time.monotonic(), rows)
    return had[1]


def _ollama_row(model, rows: list | None) -> dict | None:
    """A model with no tag is the one called "latest"."""
    names = (model, f"{model}:latest")
    return next((m for m in rows or [] if m["name"] in names), None)


def _runs_elsewhere(row: dict | None, model) -> bool:
    """Newer Ollamas list models that run at the company beside those that run here."""
    return bool((row or {}).get("remote_host") or (row or {}).get("remote_model")) or str(model or "").lower().endswith("cloud")


def _ollama_here(model: str | None = None) -> bool:
    """Is that Ollama on this computer? The address is the DM's own to set. With
    a model, also: does the model itself run here? One that is not in the list
    is not here. Nobody can see from here whether a tunnel stands behind the address."""
    if not _at_home(_ollama_base()):
        return False
    if model is None:
        return True
    row = _ollama_row(model, _ollama_rows())
    return bool(row) and not _runs_elsewhere(row, model)


def _goes_away(service, model) -> bool:
    """Does this free model run somewhere else, as far as is known?"""
    return service == "ollama" and (not _ollama_here() or _runs_elsewhere(_ollama_row(model, _ollama_rows()), model))


def _must_stay(cap: dict, service, model, sure: bool = False) -> str | None:
    """Why the DM's own words may not go to that Ollama, or None. `sure`: it is
    asked anew which models it has, and one it does not name is refused."""
    if cap.get("contentClass") != "user" or service != "ollama" or _let_out(cap):
        return None
    switch = " The switches for books and for recaps in Settings count for it too." if _reads_both(cap) \
        else " The switch for books in Settings, under Helpers, counts for it too." if _reads_books(cap) \
        else " The switch for recaps in Settings counts for it too." if _reads_evening(cap) else " This one sends your own writing, so it may not go there."
    if not _ollama_here():
        return f"Your Ollama runs on another computer ({_shown(_ollama_base())}). Nothing was sent.{switch}"
    rows = _ollama_rows(fresh=sure)
    row = _ollama_row(model, rows)
    if _runs_elsewhere(row, model):
        return f"This model runs at Ollama's own service and not on this computer. Nothing was sent.{switch}"
    if sure and not row:
        return "Ollama did not say which models it has, so nothing was sent. Is it started?" if rows is None \
            else f"Ollama has no model called {model}. Choose another in Settings. Nothing was sent."
    return None


def _sd_base() -> str:
    return setting("SD_URL", "http://127.0.0.1:7860")


def _shown(url: str) -> str:
    """An address as a page may show it: a name and password can stand in one."""
    try:
        at = urlsplit(url)
        return f"{at.scheme}://{at.hostname}{f':{at.port}' if at.port else ''}"
    except ValueError:
        return "an address that is not one"


def _reachable(url: str, timeout: float = 1.5) -> bool:
    """Is a LOCAL service up?

    A service that IS up answers in a millisecond or two, so the timeout only
    ever costs anything when the service is down - and then it costs all of
    it. This used to be documented as "a fast negative", which assumed the
    operating system refuses a connection to a closed local port immediately.
    That assumption does not survive consumer antivirus: measured on the
    development machine, a TCP connect to a closed 127.0.0.1 port is DROPPED
    rather than refused, and takes the full timeout. Hence the caching and the
    concurrency below - the timeout is not the bug, paying it twice in a row
    on every call was.
    """
    try:
        req = urllib.request.Request(url, method="GET")
        with (_open_here if _at_home(url) else urllib.request.urlopen)(req, timeout=timeout):
            return True
    except Exception:                                      # noqa: BLE001
        return False


# How long a probe's answer is trusted. Long enough that clicking around the
# app never pays for one twice, short enough that starting Ollama and coming
# back is noticed without being told. "Check again" on the Settings screen
# passes fresh=True, which is the one path that must always really look.
_PROBE_TTL = 60.0
_probe_cache: dict[str, tuple[float, bool]] = {}
_probe_lock = threading.Lock()


def _reachable_all(urls: list[str], *, fresh: bool = False) -> dict[str, bool]:
    """Probe several local endpoints at once, remembering the answers.

    Serial probing was the whole cost of /api/providers: two down services at
    1.5 s each is three seconds, paid by the Settings screen on every visit
    AND by _pick_llm before every single model call.

    The lock covers the cache, never the probing - holding it across the
    network wait would just move the queue. Two callers that miss at the same
    moment both probe, which is harmless: the probe has no side effects and
    they write the same answer.
    """
    now = time.monotonic()
    out: dict[str, bool] = {}
    todo: list[str] = []
    with _probe_lock:
        for url in urls:
            hit = _probe_cache.get(url)
            if not fresh and hit and now - hit[0] < _PROBE_TTL:
                out[url] = hit[1]
            else:
                todo.append(url)
    if todo:
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(todo)) as pool:
            fresh_answers = dict(zip(todo, pool.map(_reachable, todo)))
        stamped = time.monotonic()
        with _probe_lock:
            for url, ok in fresh_answers.items():
                _probe_cache[url] = (stamped, ok)
        out.update(fresh_answers)
    return out


def _providers(fresh: bool = False) -> dict:
    """The services, and which are set up. `fresh`: see describe."""
    up = _reachable_all(
        [f"{_ollama_base()}/api/tags", f"{_sd_base()}/sdapi/v1/sd-models"],
        fresh=fresh,
    )
    providers = {
        "ollama": {
            "label": "Local model (Ollama)",
            "kind": "llm",
            "configured": up[f"{_ollama_base()}/api/tags"],
            "note": "Runs on your own computer, with no key and no cost. Install Ollama, "
                    f"start it and pull a model. The app looks for it at {_shown(_ollama_base())}.",
        },
        "anthropic": {
            "label": "Anthropic (Claude)",
            "kind": "llm",
            "configured": bool(key_for("ANTHROPIC_API_KEY")),
            "note": "Writes for you: a voice for a person you made up, for example.",
        },
        "openai": {
            "label": "OpenAI",
            "kind": "llm",
            "configured": bool(key_for("OPENAI_API_KEY")),
            "note": "Writes for you: a voice for a person you made up, for example.",
        },
        "sd-local": {
            "label": "Local Stable Diffusion",
            "kind": "image",
            "configured": up[f"{_sd_base()}/sdapi/v1/sd-models"],
            "note": "Draws on your own computer, with no key and no cost. Start "
                    f"Automatic1111 with --api. The app looks for it at {_shown(_sd_base())}.",
        },
        "openrouter": {
            "label": "OpenRouter",
            "kind": "llm",
            "configured": bool(key_for("OPENROUTER_API_KEY")),
            "note": "One key for many companies' models, for Writing and for "
                    "Pictures. You choose a model for each job.",
        },
        "retrodiffusion": {
            "label": "Retro Diffusion (pixel art)",
            "kind": "image",
            "configured": bool(key_for("RETRODIFFUSION_API_KEY")),
            "note": "Draws pixel art: people, monsters, items and dungeon maps. "
                    "You choose a style for each job.",
        },
        "elevenlabs": {
            "label": "ElevenLabs (sound effects)",
            "kind": "sfx",
            "configured": bool(key_for("ELEVENLABS_API_KEY")),
            "note": "Makes a sound from a few words, on the Stage.",
        },
        "freesound": {
            "label": "Freesound (search)",
            "kind": "sfx",
            "configured": bool(key_for("FREESOUND_API_KEY")),
            "note": "Finds sounds other people share, on the Stage. Who made "
                    "each one is shown with it.",
        },
    }
    for pid, name in KEYS.items():
        providers[pid]["keyName"] = name
        providers[pid]["keyState"] = (
            "outside" if (os.environ.get(name) or "").strip()
            else "saved" if providers[pid]["configured"] else "none")
    return providers


def describe(*, fresh: bool = False, letters: int = 0, seconds: float = 4.0, rung: str | None = None) -> dict:
    """What is configured. Reports presence only - never a key's value.

    `fresh` forces the two local probes to actually run instead of reading a
    recent answer. The Settings screen's "Check again" button is the only
    caller that sets it: everywhere else, a sixty-second-old answer about
    whether Ollama is running is a better trade than a stall.

    `letters` is how long the DM's own words are that are to be sent (in UTF-8),
    so that `willDo` can give the price of those; `seconds` is how long a sound is.
    `rung` is another rung for one press: `willDo` of the written jobs is for that one.
    """
    providers = _providers(fresh)
    # The catalogue rides along, with every cost worked out per provider, so
    # the screen can answer "what would this key give me, and what would it
    # cost" in one fetch and without a second opinion about either.
    cat = catalogue()
    prices = cat.get("prices", {})
    caps = []
    for cap in cat.get("capabilities", []):
        usable = [p for p in cap.get("providers", []) if p in providers and _may_do(cap, p)]
        caps.append({
            **cap,
            "providers": usable,
            # Only providers that are actually set up right now. This is what
            # turns the catalogue from a brochure into a status board.
            # A paid picture service counts once the DM has chosen it.
            "readyProviders": [p for p in usable if providers[p]["configured"] and (
                cap.get("kind") != "image" or p in LOCAL
                or (job_choice(cap.get("id")) or {}).get("service") == p)],
            "estCents": {p: _est_at(cap, p, prices) for p in usable},
        })

    # What each key would unlock, counted from the catalogue rather than
    # asserted in prose - so adding a capability updates the sales pitch.
    for pid, prov in providers.items():
        # `internal` rows spend real money and belong in the catalogue, but
        # counting them here would pad the pitch: nobody adds a key in order
        # to unlock the button that checks the key.
        mine = [c for c in caps
                if pid in c["providers"] and not c.get("internal")]
        prov["unlocks"] = [c["id"] for c in mine]
        prov["unlocksBuilt"] = [c["id"] for c in mine if c.get("status") == "built"]
        costs = [v for k, v in (prices.get(pid) or {}).items()
                 if k in ("inPerMTok", "perImage", "perSearch", "perSecond")]
        prov["free"] = bool(costs) and not any(costs)     # no price is not a price of nothing

    return {
        "available": True,
        "secretsDamaged": secrets_damaged(),
        # serve.py keeps these from the players.
        "jobs": {c["id"]: job_choice(c["id"]) for c in caps
                 if c.get("status") == "built" and not c.get("internal")},
        # Who would do each job this moment, Automatic worked out, and at what
        # price. A page shows this, and hands it back as what was agreed to.
        "willDo": {c["id"]: {how: plan(c["id"], how, seconds=seconds) for how in ("find", "make")} if c.get("kind") == "sfx"
                   else plan(c["id"], "image" if c.get("kind") == "image" else "text", letters=letters,
                             rung=rung if c.get("kind") == "llm" else None)
                   for c in caps if c.get("status") == "built" and not c.get("internal")},
        "rungs": describe_rungs(),
        "recapAway": recap_away(),
        "booksAway": books_away(),
        "ollamaElsewhere": None if _ollama_here() else _shown(_ollama_base()),
        "tries": {**{p: plan("connector_test", "text", p) for p in ("anthropic", "openai", *FREE_TRY)},
                  "freesound": plan("sound_test", "find"), "elevenlabs": plan("sound_test", "make", seconds=0.5)},
        "providers": providers,
        "anyConfigured": any(p["configured"] for p in providers.values()),
        "capabilities": caps,
        "prices": prices,
        "pricesAsOf": cat.get("pricesAsOf"),
        "priceNote": cat.get("priceNote"),
        "notOffered": cat.get("notOffered") or cat.get("_notOffered"),
    }


# Their key is tried by asking about the key itself, which costs nothing.
FREE_TRY = ("openrouter", "retrodiffusion")
LOCAL_LLM = ("ollama",)
LOCAL = ("ollama", "sd-local")

# The jobs that read the record of an evening, the DM's own words, and may
# leave this computer when the DM has turned that on. Named here and not in the
# catalogue: no other job can be let out by a line in a file.
RECAP = "session_recap"
RECAP_JOBS = (RECAP, "what_changed", "campaign_fates")
AWAY = "recapAway"                          # among the choices of JOBS; only a true `true` is on

# The works that read a book, which has a switch of its own. Each is marked
# `book` in the catalogue as well, and it takes both.
# A foe that is not of the free rules is the DM's own words, or a book's. So is homebrew.
BOOK_JOBS = ("dm_screen_draft", "dm_chapter_draft", "dm_book_holes", "dm_fit_fight", "foe_turn_own", "three_ways_book", "dm_ask_book", "homebrew_effects", "campaign_studio", "dm_scene_lay")
BOOKS_AWAY = "booksAway"                    # beside the other one, and as strict
# What reads the book and the record of the evenings together. It is in neither list
# above, because one switch is not enough for it: it takes both.
WHOLE_JOBS = ("campaign_check",)


# The works that write in the manner of the campaign's book (MANNER in app/core/book-voice.js). The
# page may send a few short passages of that book beside each, in a field of their own.
MANNER = ("dm_screen_draft", "dm_chapter_draft", "dm_scene_idea", "npc_voice", "small_things", "three_ways",
          "three_ways_book", "session_recap", "dm_ask", "dm_ask_book", "social_cue", "campaign_fates", "campaign_check")
MOST_SAMPLES = 8000                         # letters of them


def samples_wrong(cap_id, samples) -> str | None:
    """Why this is nothing that may be sent as passages, or None."""
    if not isinstance(samples, str) or len(samples.encode("utf-8", "replace")) > MOST_SAMPLES:
        return "The passages of your book are too long to send. Nothing was sent."
    if cap_id not in MANNER:
        return "This work takes no passages of a book. Nothing was sent."
    return None


def samples_go(now: dict) -> bool:
    """May passages of the DM's book go with a request to this service and model?
    Only the switch for books lets them out, whatever the job: the one for recaps
    does not. A model on this computer may have them, and it is asked anew
    whether it is one, for a model can be exchanged for one that runs elsewhere."""
    if books_away():
        return True
    return now.get("service") == "ollama" and _at_home(_ollama_base()) \
        and (row := _ollama_row(now.get("model"), _ollama_rows(fresh=True))) is not None and not _runs_elsewhere(row, now.get("model"))


def with_samples(system: str | None, samples: str) -> str:
    """The same as joinSystem() of the page, or the two do not agree on the price."""
    return "\n\n".join(x for x in (system, samples) if x)


def recap_away() -> bool:
    return _switch_on(AWAY)


def stays_here(now: dict) -> bool:
    """Does what is sent to this service stay on the DM's computer?"""
    return now.get("service") in LOCAL and not now.get("away")


def books_away() -> bool:
    return _switch_on(BOOKS_AWAY)


def _switch_on(name: str) -> bool:
    jobs = _secrets().get(JOBS)
    return isinstance(jobs, dict) and jobs.get(name) is True


def _reads_books(cap: dict) -> bool:
    return cap.get("id") in BOOK_JOBS and cap.get("book") is True


def _reads_evening(cap: dict) -> bool:
    return cap.get("id") in RECAP_JOBS


def _reads_both(cap: dict) -> bool:
    return cap.get("id") in WHOLE_JOBS


def _let_out(cap: dict) -> bool:
    """Has the DM said that the words of this job may leave this computer?"""
    return (_reads_evening(cap) and recap_away()) or _goes_by_rung(cap)


def _goes_by_rung(cap: dict) -> bool:
    """Is it let out, and done on its own rung then without anybody being chosen for it? A book is.
    The record of an evening alone is not: for that the DM chooses somebody."""
    return (_reads_books(cap) and books_away()) or (_reads_both(cap) and cap.get("book") is True and books_away() and recap_away())


def _may_do(cap: dict, service) -> bool:
    """May this service have this job at all? The DM's own words stay here."""
    if service not in cap.get("providers", []):
        return False
    return cap.get("contentClass") != "user" or service in LOCAL or _let_out(cap)


NO_MODELS = ("sd-local", "freesound")       # nothing to choose there


def _usage(in_tok, out_tok, cache_read=0, cache_write=0) -> dict:
    """What a call actually used.

    Every provider already tells us this and the code used to throw it away -
    OpenAI as prompt_tokens, Anthropic as input_tokens, Ollama as
    prompt_eval_count. `measured` says whether these are real numbers or a
    blank, so an estimate is never quietly promoted to a fact.

    Words the service had remembered, or was told to, have a price of their own
    and are not in `inTokens`. They are named only where there are any.
    """
    ok = isinstance(in_tok, int) and isinstance(out_tok, int)
    kept = {"cacheReadTokens": cache_read, "cacheWriteTokens": cache_write}
    return {"inTokens": in_tok if ok else None,
            "outTokens": out_tok if ok else None,
            "measured": ok,
            **{k: n for k, n in kept.items() if ok and type(n) is int and n > 0}}


def _est_at(cap: dict, service: str, prices: dict) -> float | None:
    """Roughly what one use costs at this service, with the model its rung has there."""
    if cap.get("kind") != "llm" or service == "openrouter":
        return estimate_cents(cap, service, prices)
    row = rung_row(cap.get("rung"))
    model = _behind(row, service)[0] if row else None
    return estimate_cents(cap, service, {service: price_of(service, model, prices)})


def capability(cap_id: str | None) -> dict | None:
    """One catalogue row.

    Three distinct answers, and keeping them apart is the whole point:

      `{}`   the call named no capability - a bare transport probe, which
             carries nothing of yours by construction.
      row    the call named one, and here is what the catalogue says about it.
      None   the call named one that does not exist.

    That last case used to return `{}` as well, which quietly made a typo the
    MOST permissive path in the file: an unknown id has no `contentClass`, so
    a misspelt `session_recap` would have sent the user's own writing to a
    hosted provider. A safety rule that a spelling mistake can switch off is
    not a safety rule.
    """
    if not cap_id:
        return {}
    for c in catalogue().get("capabilities", []):
        if c.get("id") == cap_id:
            return c
    return None


# --------------------------------------------------------------------------
# http
# --------------------------------------------------------------------------

class _StayHere(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the key to another address."""

    def redirect_request(self, *_):
        return None


_open_out = urllib.request.build_opener(_StayHere).open
# What is for this computer never goes by a proxy: that is another computer.
_open_here = urllib.request.build_opener(_StayHere, urllib.request.ProxyHandler({})).open


def _open(req, timeout: float):
    return (_open_here if _at_home(req.full_url) else _open_out)(req, timeout=timeout)


BIGGEST = 48 * 1024 * 1024


def _json(req, timeout: int) -> dict:
    with _open(req, timeout=timeout) as resp:
        raw = resp.read(BIGGEST + 1)
    if len(raw) > BIGGEST:
        raise Unusable("too big")
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError as err:
        raise Unusable("not json") from err
    if not isinstance(data, dict):
        raise Unusable("not an object")
    err = data.get("error")
    if err:                                  # OpenRouter does this with a 200
        said = ServiceSaid(err.get("code"), err.get("message")) if isinstance(err, dict) else ServiceSaid(0)
        said.status = data.get("status")
        raise said
    return data


def _post_json(url: str, payload: dict, headers: dict, timeout: int = TIMEOUT) -> dict:
    return _json(urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", **headers}), timeout)


def _get_json(url: str, headers: dict | None = None, timeout: int = 20) -> dict:
    return _json(urllib.request.Request(url, headers=headers or {}), timeout)


class Ended(Exception):
    """The DM pressed Stop."""


class Line:
    """One call that is under way, so that another thread can end it."""

    def __init__(self):
        self.ended, self.sock, self._lock = False, None, threading.Lock()

    def _keep(self, sock) -> None:
        with self._lock:
            self.sock = sock
        if self.ended:
            raise Ended

    def end(self) -> None:
        self.ended = True
        with self._lock:
            sock = self.sock
        if sock is not None:
            try:
                socket.socket.shutdown(sock, socket.SHUT_RDWR)     # whoever waits at it wakes up
            except (OSError, ValueError):
                pass                                               # it was over already

    def _held(self, http_class):
        def make(host, **kw):
            conn = http_class(host, **kw)
            was = conn.connect

            def connect():
                was()
                self._keep(conn.sock)
            conn.connect = connect
            return conn
        return make

    def open(self, req, timeout: float):
        line = self

        class Http(urllib.request.HTTPHandler):
            def do_open(self, http_class, req, **kw):
                return super().do_open(line._held(http_class), req, **kw)

        class Https(urllib.request.HTTPSHandler):
            def do_open(self, http_class, req, **kw):
                return super().do_open(line._held(http_class), req, **kw)
        more = [urllib.request.ProxyHandler({})] if _at_home(req.full_url) else []
        return urllib.request.build_opener(_StayHere, Http, Https, *more).open(req, timeout=timeout)


# How long nothing at all may come before it counts as gone. A service sends a
# sign of life while it thinks. A model on this computer reads a long text in silence.
SILENCE, SILENCE_HERE = 300, 1800


def _as_it_comes(url: str, payload: dict, headers: dict, line: Line, timeout: float):
    """The pieces of a long answer, one after the other."""
    req = urllib.request.Request(url, data=json.dumps({**payload, "stream": True}).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    size = 0
    try:
        line._keep(None)                                   # the socket of the question before says nothing of this one
        with line.open(req, timeout) as resp:
            while raw := resp.readline(BIGGEST + 1):
                if line.ended:
                    raise Ended
                size += len(raw)
                if size > BIGGEST:
                    raise Unusable("too big")
                text = raw.strip()
                if text.startswith(b"data:"):
                    text = text[5:].strip()
                elif not text.startswith(b"{"):
                    continue                               # its name, or a sign of life
                if text == b"[DONE]":
                    return
                try:
                    piece = json.loads(text)
                except ValueError as err:
                    raise Unusable("not json") from err
                if not isinstance(piece, dict):
                    raise Unusable("not an object")
                err = piece.get("error")
                if err:
                    code = err.get("code") if isinstance(err, dict) else 0
                    said = ServiceSaid(code if isinstance(code, int) else KINDS.get(err.get("type"), 0) if isinstance(err, dict) else 0,
                                       err.get("message") if isinstance(err, dict) else "")
                    said.began = size > len(raw)
                    raise said
                yield piece
        if line.ended:                                     # a closed line can look like the end of the answer
            raise Ended
    except Exception:
        if line.ended:                                     # whatever the closed line looked like from here
            raise Ended from None
        raise


# What Anthropic calls an error in the middle of an answer, as the number it is outside one.
KINDS = {"overloaded_error": 529, "api_error": 500, "timeout_error": 504, "rate_limit_error": 429,
         "authentication_error": 401, "permission_error": 403, "billing_error": 402, "not_found_error": 404, "invalid_request_error": 400}


def _whole(service: str, url: str, payload: dict, headers: dict, line: Line | None, timeout: float = TIMEOUT) -> dict:
    """Ask, and give the answer in the form it has when it comes at once. With a
    `line` it is read as it comes, so that minutes are no matter and Stop works."""
    if line is None:
        return _post_json(url, payload, headers, timeout)
    words, usage, why, over, refused = [], {}, None, False, None
    pieces = _as_it_comes(url, payload, headers, line, timeout)
    if service == "ollama":
        for p in pieces:
            words.append(p.get("response") or "")
            if p.get("done"):
                return {**p, "response": "".join(words)}
    elif service == "anthropic":
        for p in pieces:
            kind = p.get("type")
            if kind == "message_start":
                usage.update((p.get("message") or {}).get("usage") or {})
            elif kind == "content_block_delta":
                words.append((p.get("delta") or {}).get("text") or "")
            elif kind == "message_delta":
                why = (p.get("delta") or {}).get("stop_reason") or why
                usage.update({k: v for k, v in (p.get("usage") or {}).items() if v is not None})
            elif kind == "message_stop":
                return {"content": [{"type": "text", "text": "".join(words)}], "usage": usage, "stop_reason": why}
    else:
        for p in pieces:
            usage = p.get("usage") or usage
            for c in (p.get("choices") or [])[:1]:
                if isinstance(c.get("error"), dict):
                    raise ServiceSaid(c["error"].get("code"), c["error"].get("message"))
                delta = c.get("delta") or {}
                words.append(delta.get("content") or "")
                refused = delta.get("refusal") or refused
                why = c.get("finish_reason") or why
                over = over or bool(why)
        if over:
            return {"choices": [{"message": {"content": "".join(words), "refusal": refused}, "finish_reason": why}], "usage": usage}
    raise Unusable("it broke off")


def _bearer(name: str) -> dict:
    return {"Authorization": f"Bearer {key_for(name) or ''}"}


def _anthropic_headers() -> dict:
    return {"x-api-key": key_for("ANTHROPIC_API_KEY") or "", "anthropic-version": "2026-10-21"}


def _openai_base() -> str:
    return setting("OPENAI_URL", OPENAI_URL)


# --------------------------------------------------------------------------
# which models there are
# --------------------------------------------------------------------------

LIST_KEPT = 24 * 3600.0
_lists: dict = {}                    # (service, kind) -> (when, rows)


def _number(raw) -> float | None:
    try:
        n = float(raw)
    except (TypeError, ValueError, OverflowError):
        return None
    return n if 0 <= n < 1e6 else None       # OpenRouter writes -1 for "it depends"


def _ask_models(service: str, kind: str) -> list[dict]:
    """[{id, name, price}], price as the catalogue writes one, or None."""
    if service == "elevenlabs":
        return [{"id": "eleven_text_to_sound_v2", "name": "Sound effects v2", "price": None},
                {"id": "eleven_text_to_sound_v3", "name": "Sound effects v3", "price": None}]
    if service == "retrodiffusion":          # a style is the model, at a flat price
        return [{"id": mid, "name": m.get("name") or mid, "price": m}
                for mid, m in (((catalogue().get("prices") or {}).get(service) or {}).get("models") or {}).items()]
    if service == "ollama":
        got = _get_json(f"{_ollama_base()}/api/tags", timeout=5).get("models") or []
        return [{"id": m["name"], "name": m["name"], "price": {"inPerMTok": 0, "outPerMTok": 0}}
                for m in got if isinstance(m.get("name"), str)]
    if service == "openrouter":
        if kind == "image":              # the list gives no prices: see _picture_cents
            got = _get_json(f"{OPENROUTER_URL}/images/models").get("data") or []
            return [{"id": m["id"], "name": m.get("name") or m["id"], "price": None}
                    for m in got if isinstance(m.get("id"), str)]
        rows = []
        for m in _get_json(f"{OPENROUTER_URL}/models").get("data") or []:
            makes = (m.get("architecture") or {}).get("output_modalities") or ["text"]
            if not isinstance(m.get("id"), str) or "text" not in makes:
                continue
            p = m.get("pricing") or {}
            i, o, each = (_number(p.get(k, d)) for k, d in
                          (("prompt", None), ("completion", None), ("request", 0)))
            rows.append({"id": m["id"], "name": m.get("name") or m["id"],
                         "price": None if None in (i, o, each) else
                         {"inPerMTok": i * 1e8, "outPerMTok": o * 1e8, "perCall": each * 100}})
        return rows
    known = ((catalogue().get("prices") or {}).get(service) or {})
    if service == "anthropic":
        got = _get_json(f"{ANTHROPIC_URL}/models?limit=1000", _anthropic_headers()).get("data") or []
        return [{"id": m["id"], "name": m.get("display_name") or m["id"],
                 "price": (known.get("models") or {}).get(m["id"])}
                for m in got if isinstance(m.get("id"), str)]
    got = [m["id"] for m in _get_json(f"{_openai_base()}/models", _bearer("OPENAI_API_KEY")).get("data") or []
           if isinstance(m.get("id"), str)]
    if kind == "image":
        # Only those whose price we know: a picture is the easy way to overspend.
        per = known.get("images") or {}
        return [{"id": i, "name": i, "price": {"perImage": per[i]}} for i in sorted(got) if i in per]
    if _openai_base() == OPENAI_URL:         # its list says nothing of what a model can do
        got = [i for i in got if re.match(r"gpt-|o\d|chatgpt", i) and not re.search(
            r"image|audio|realtime|transcribe|tts|search|instruct|codex|-pro", i)]
    return [{"id": i, "name": i, "price": (known.get("models") or {}).get(i)} for i in sorted(got)]


def _models(service: str, kind: str) -> list[dict]:
    """The list, asked for once a day. An old one is better than none."""
    kept = _lists.get((service, kind))
    if service in ("ollama", "elevenlabs") or not kept or time.monotonic() - kept[0] > LIST_KEPT:
        try:
            kept = _lists[(service, kind)] = (time.monotonic(), _ask_models(service, kind))
        except Exception:                                  # noqa: BLE001
            if not kept:
                raise
    return kept[1]


def _use_cents(cap: dict, price: dict | None) -> float | None:
    cents = estimate_cents(cap, "it", {"it": price}) if price else None
    return None if cents is None else cents + price.get("perCall", 0)


def _kept_for(price: dict | None) -> dict:
    """How long the company keeps what is sent to a model, where that is known."""
    days = (price or {}).get("keptDays")
    return {"keptDays": days} if days else {}


def models_for(job, service) -> dict:
    """What can do this job at that service, with about what one use costs."""
    cap = capability(job) if isinstance(job, str) and job else None
    if not cap or not _may_do(cap, service) or service in NO_MODELS:
        return {"ok": False, "error": "There is no list for that."}
    try:
        rows = _models(service, cap.get("kind"))
    except Exception as exc:                               # noqa: BLE001
        return {"ok": False, "error": _why(service, exc)}
    prices = catalogue().get("prices", {})
    return {"ok": True, "models": [
        {"id": m["id"], "name": m["name"],
         "cents": estimate_cents(cap, service, prices) if service == "elevenlabs"
         else _use_cents(cap, m["price"]), **_kept_for(m["price"])} for m in rows]}


def models_on_rung(rung, service) -> dict:
    """What can stand behind a rung at that service, each with about what one press costs."""
    row = rung_row(rung)
    if not row or service not in rung_services(rung):
        return {"ok": False, "error": "There is no list for that."}
    try:
        rows = _models(service, "llm")
    except Exception as exc:                               # noqa: BLE001
        return {"ok": False, "error": _why(service, exc)}
    return {"ok": True, "models": [
        {"id": m["id"], "name": m["name"], "cents": _use_cents(_typical(row), m["price"]), **_kept_for(m["price"])} for m in rows]}


def _known_list(service: str) -> list[dict]:
    try:
        return _models(service, "llm")
    except Exception:                                      # noqa: BLE001
        return []


def _picture_cents(model: str) -> float | None:
    """About what one picture costs at OpenRouter: the dearest place it may be
    drawn, at its smallest size. None when it is not priced by the picture."""
    try:
        got = _get_json(f"{OPENROUTER_URL}/images/models/{quote(model, safe='/')}/endpoints")
        data = got.get("data", got)
        ends = data.get("endpoints") if isinstance(data, dict) else data
        each = []
        for e in ends or []:
            costs = [_number(p.get("cost_usd")) for p in e.get("pricing") or []
                     if p.get("billable") == "output_image" and p.get("unit") in ("image", "megapixel")]
            costs = [c for c in costs if c is not None]
            if costs:
                each.append(min(costs))
        return max(each) * 100 if each else None
    except Exception:                                      # noqa: BLE001
        return None


def _checked_model(cap: dict, service: str, model) -> dict:
    if not isinstance(model, str) or ".." in model \
            or not re.fullmatch(r"[A-Za-z0-9~][A-Za-z0-9._:/@~+-]{0,199}", model):
        raise NotSaved("Choose a model first.")
    try:
        rows = _models(service, cap.get("kind"))
    except Exception:                                      # noqa: BLE001
        return {"model": model, "name": model, "cents": None}     # typed by hand
    row = next((m for m in rows if m["id"] == model), None)
    if not row:
        raise NotSaved(f"{SERVICE[service]} has no model called {model} for this job.")
    if service == "openrouter" and cap.get("kind") == "image":
        cents = _picture_cents(model)
    elif service == "elevenlabs":
        cents = estimate_cents(cap, service, catalogue().get("prices", {}))
    else:
        cents = _use_cents(cap, row["price"])
    return {"model": model, "name": str(row["name"])[:200], "cents": cents}


def _done_by(cap_id: str | None, cap: dict) -> tuple[str | None, str | None, str | None]:
    """(service, model, refusal) for a job the DM chose somebody for.

    All three empty means Automatic. A choice that cannot be kept is refused,
    never handed to another service: that one may cost more, or be read by
    somebody the DM did not pick.
    """
    if secrets_damaged():
        # The choices and the cap are in there, so nothing is bought unseen.
        return None, None, ("The file secrets.json in the app's folder is damaged, and your choices "
                            "and spending cap are in it. Mend it or move it away.")
    choice = job_choice(cap_id)
    if not choice:
        return None, None, None
    service, model = choice["service"], choice.get("model")
    who = SERVICE.get(service, service)
    if not _may_do(cap, service):
        switch = _reads_evening(cap) or _reads_books(cap) or _reads_both(cap)
        return None, None, (f"{'Your book and your evenings' if _reads_both(cap) else 'Recaps' if _reads_evening(cap) else 'Your books'} stay on this computer, so {who} is not used. Settings can change that."
                            if switch and service in KEYS and service in cap["providers"]
                            else f"{who} cannot do this job. Choose another in Settings.")
    if service in KEYS and not key_for(KEYS[service]):
        return None, None, (f"You chose {who} for this, and its key is gone. "
                            "Add it again or choose another in Settings.")
    return service, model if isinstance(model, str) else None, None


def plan(cap_id: str | None, how: str, provider: str | None = None, seconds: float = 4.0,
         letters: int = 0, rung: str | None = None) -> dict:
    """Who does this at this moment, or why nobody can. Asks nobody anything.

    `how` is text, image, find or make. Answers {"refusal": words}, or
    {"service", "label", "model", "name", "cents", "paid", "rung"}; `cents` None is a
    price nobody gives. `automatic`: a paid service does it because it is the
    first with a key, and not because the DM chose it. `keptDays`: see the
    catalogue. `letters`: see describe. `rung` is another rung for this
    one press, and beats the choice for the job. This is the one place that decides it: the page shows
    it, the call is held against it, and the call is made from it.
    """
    cap = capability(cap_id)
    if cap is None:
        return {"refusal": "That is not a job the app has."}
    service, model, name, refusal = None, None, None, None
    if rung is not None:
        row = rung_row(rung)
        if how != "text" or not cap_id or cap.get("internal") or not row:
            refusal = "That is not a rung for this job. Nothing was sent."
        elif cap.get("contentClass") == "user" and rung != HERE and not _goes_by_rung(cap):
            refusal = _stays(cap) if _reads_books(cap) else STAYS_BOTH if _reads_both(cap) else "This one sends your own writing, so only a model on this computer may do it."
        elif secrets_damaged():
            refusal = _done_by(cap_id, cap)[2]
        else:
            service, model, name, refusal = _on_rung(rung, cap)
            if not service and not refusal:
                refusal = "No model answers on this computer. Start Ollama and pull a model." if rung == HERE \
                    else f"No model is set up for {row['name']}. Start Ollama, or add a key in Settings."
    elif cap_id == "connector_test":
        # Trying one key must not quietly spend another.
        service = provider if isinstance(provider, str) and provider in SERVICE else None
        if not service or not _providers().get(service, {}).get("configured"):
            refusal = f"{SERVICE.get(service, 'That service')} is not set up."
    elif cap_id != "sound_test":
        service, model, refusal = _done_by(cap_id, cap)
    if refusal:
        return {"refusal": refusal}
    chosen = service if cap_id != "connector_test" and rung is None else None

    if how == "text":
        local_only = cap.get("contentClass") == "user"
        if not service:
            rung = _rung_of(cap)
            service, model, name, refusal = _on_rung(rung, cap, provider)
            if refusal:
                return {"refusal": refusal}
        elif not model:
            # The trial of one key, or a choice from before models were chosen.
            row = rung_row(_rung_of(cap))
            model, name = _behind(row, service) if row else (None, None)
        if not service and _reads_books(cap):
            return {"refusal": _stays(cap) if not books_away() else "No model is set up for this. Start Ollama, or add a key in Settings."}
        if not service and _reads_both(cap):
            return {"refusal": STAYS_BOTH if not _goes_by_rung(cap) else "No model is set up for this. Start Ollama, or add a key in Settings."}
        if not service and local_only:
            # Deliberately NOT falling back to a hosted model. This capability
            # carries the user's own writing, and the whole point of the rule is
            # that it is a refusal rather than a silent upload.
            return {"refusal": "this one sends your own writing, so it only runs on "
                               "a local model. Start Ollama and pull a model - or "
                               "pick a capability that does not carry your content."}
        if not service and key_for("OPENROUTER_API_KEY"):
            return {"refusal": "Choose a model at OpenRouter for this job first: Settings, under Writing."}
        if not service:
            return {"refusal": "no language model is configured. Start Ollama for a "
                               "free local one, or add a key in Settings."}
        stays = _must_stay(cap, service, model)
        if stays:
            return {"refusal": stays}
    elif how == "image":
        if not service and provider and provider != "sd-local":
            return {"refusal": "A paid picture service has to be chosen for the job in Settings first."}
        service = service or "sd-local"
    else:
        mine = "freesound" if how == "find" else "elevenlabs"
        if service and service != mine:
            return {"refusal": f"You chose {SERVICE.get(service, service)} for sounds. Settings can change that."}
        service = mine
        if not key_for(KEYS[mine]):
            return {"refusal": "no Freesound key. Get a free one at freesound.org and add it in Settings."
                    if how == "find" else "no ElevenLabs key. This project ships without one - "
                                          "add your own in Settings."}

    prices = catalogue().get("prices", {})
    choice = (job_choice(cap_id) or {}) if chosen else {}
    if service in LOCAL or service == "freesound" or (cap_id == "connector_test" and how == "text" and service in FREE_TRY):
        cents = 0
    elif how == "make":
        per = _number((prices.get("elevenlabs") or {}).get("perSecond"))
        cents = None if per is None else per * seconds
    elif chosen:
        cents = _number(choice.get("cents"))
    else:
        cents = _use_cents(cap, _priced(service, model, prices, rung)) if cap else None
    # The DM's own words are as long as they are: a long recap costs more than
    # the estimate. What comes back is about as long as what goes.
    longer = 1.0
    if cap.get("contentClass") == "user":
        longer = max(1.0, letters / LETTERS / max(1, (cap.get("est") or {}).get("inTokens") or 1))
        longer *= _dearer(service, model, prices, letters / LETTERS)
    return {"service": service, "label": SERVICE.get(service, service), "model": model,
            "name": choice.get("name") or name or model, "rung": None if chosen or how != "text" else rung, "cents": None if cents is None else cents * longer,
            "longer": longer, "paid": service in KEYS,
            # Free, and not here all the same: the page must not say that nothing leaves.
            **({"away": True} if (how == "text" and _goes_away(service, model)) or (service == "sd-local" and not _at_home(_sd_base())) else {}),
            "automatic": bool(how == "text" and service in KEYS and not chosen and cap_id != "connector_test" and not rung_choice(rung)),
            **_kept_for(price_of(service, model, prices) if how == "text" else None)}


STAYS = ("This reads your book, so only a model on this computer may do it. Start Ollama and pull a model, "
         "or let a service read parts of your books: Settings, under Helpers.")
STAYS_BREW = ("This reads the text of your homebrew, so only a model on this computer may do it. Start Ollama and pull a model, "
              "or let a service read your books and homebrew: Settings, under Helpers.")
STAYS_BOTH = ("This reads your book and the record of your evenings, so only a model on this computer may do it. Start Ollama and pull "
              "a model, or turn on two switches in Settings: the one for books, under Helpers, and the one for recaps.")


def _stays(cap: dict) -> str:
    return STAYS_BREW if cap.get("id") == "homebrew_effects" else STAYS


def _dearer(service: str, model: str | None, prices: dict, tokens: float) -> float:
    """How many times dearer a call this long is, where long ones have their own price."""
    price = price_of(service, model, prices)
    over = price.get("over")
    return max(1.0, over["inPerMTok"] / price["inPerMTok"], over["outPerMTok"] / price["outPerMTok"]) \
        if over and tokens > over["tokens"] else 1.0


def about_cents(cap: dict, now: dict, prompt: str) -> float | None:
    """What this very press costs, near enough: the price shown is for words of
    the usual length, and these may be longer. Held against the limit for one."""
    if now["cents"] is None or cap.get("kind") != "llm" or cap.get("contentClass") == "user":
        return now["cents"]                                # the plan has counted the DM's own words
    tokens = len(prompt.encode("utf-8", "replace")) / LETTERS
    return now["cents"] * max(1.0, tokens / max(1, (cap.get("est") or {}).get("inTokens") or 1)) \
        * _dearer(now["service"], now["model"], catalogue().get("prices", {}), tokens)


LETTERS = 3                                 # signs to a token: fewer than most text has, so dearer


def agreed(said, now: dict) -> bool:
    """Is what the page showed what would happen now: service, model and price?"""
    if not isinstance(said, dict) or said.get("service") != now["service"] \
            or said.get("model") != now["model"]:
        return False
    was, cents = said.get("cents"), now["cents"]
    if was is None or cents is None:
        return was is cents
    return not isinstance(was, bool) and isinstance(was, (int, float)) and math.isclose(was, cents, abs_tol=1e-9)


def most_cents(cap: dict, now: dict, prompt: str = "", max_tokens: int = 0) -> float | None:
    """The most one call can cost, near enough, to hold against the cap while
    it runs: every token it may write, and three pictures' worth for a picture,
    whose size and with it the price is the service's to pick."""
    if now["cents"] is None:
        return None
    est, times = cap.get("est") or {}, 1.0
    if cap.get("kind") == "llm":
        longer = now.get("longer", 1.0)
        times = max(1.0, (max_tokens + ROOM_BY_EFFORT[_effort(cap)]) / max(1, est.get("outTokens") or 1) / longer,
                    len(prompt.encode("utf-8", "replace")) / 2 / max(1, est.get("inTokens") or 1) / longer)
        if cap.get("contentClass") != "user":
            times *= _dearer(now["service"], now["model"], catalogue().get("prices", {}), len(prompt.encode("utf-8", "replace")) / 2)
    elif cap.get("kind") == "image":
        times = 3.0
    return now["cents"] * times


# --------------------------------------------------------------------------
# text
# --------------------------------------------------------------------------

# A model that thinks spends tokens on it before the first word, out of the same
# limit. Without room for that the answer came back empty and was still paid for.
THINKING_ROOM = 1500
# The harder it is told to think, the more room.
ROOM_BY_EFFORT = {"low": THINKING_ROOM, "medium": 5000, "high": 15000}


def _effort(cap: dict | None) -> str:
    """How hard a model is to think about this job. The least, unless the catalogue says more."""
    said = (cap or {}).get("effort")
    return said if isinstance(said, str) and said in ROOM_BY_EFFORT else "low"


# Asked of OpenRouter with everything sent: only services that do not train on
# it. By its docs they may still keep a copy for a while.
NO_TRAINING = {"data_collection": "deny"}


def _cost(usage: dict) -> float | None:
    """What OpenRouter says it took, in cents. One credit is one dollar."""
    n = _number((usage or {}).get("cost"))
    return None if n is None else n * 100


# An answer that stopped for one of these is not one: half a line, or a form
# half filled in, is worse than none. The words are thrown away here.
STOPPED = {
    "refusal": "The model at {who} did not want to write this. Try again, or choose another in Settings.",
    "max_tokens": "The answer was cut short, so it was thrown away. Ask for less at once, or choose another model in Settings.",
    "schema_enforcement_failed": "The answer was not in the form that was asked for, so it was thrown away. Try again.",
}


def _stopped(out: dict, why: str, wrote: bool) -> dict:
    if why == "max_tokens" and not wrote:
        return _told(out, "", cut=True)
    return {"ok": False, **out, "stopped": why, **({"cut": True} if why == "max_tokens" else {}),
            "error": STOPPED[why].format(who=SERVICE.get(out["provider"], out["provider"]))
            + (" The service counts it all the same." if (out.get("usage") or {}).get("measured") else "")}


# What the services that talk like OpenAI call the same two ends.
ENDED = {"length": "max_tokens", "content_filter": "refusal"}


def _said(out: dict, text, refused, why) -> dict:
    """The answer of a service that talks like OpenAI."""
    why = ENDED.get(why) if isinstance(why, str) and not refused else None
    # The trial of a key is good however short the answer was.
    if not why or (why == "max_tokens" and out["capability"] == "connector_test"):
        return _told(out, text, refused)
    return _stopped(out, why, isinstance(text, str) and bool(text.strip()))


def _told(out: dict, text, refused=False, cut=False) -> dict:
    """An answer in words, or why there is none. Paid for either way, so the
    usage stays in it and the ledger counts it."""
    text = (text if isinstance(text, str) else "").strip()
    if text and not refused:
        return {"ok": True, **out, "text": text, **({"cut": True} if cut else {})}
    who = SERVICE.get(out["provider"], out["provider"])
    return {"ok": False, **out, **({"cut": True} if cut else {}), "error":
            f"The model at {who} did not want to write this. Try again, or choose another in Settings." if refused
            # It thought its room away. The same room would do the same again.
            else "The model used up its room before it wrote a word. Choose another in Settings." if cut
            else "The model sent no words back. Try again, or choose another in Settings."}


def _try_openrouter() -> dict:
    """Is the key good? Asking about the key itself costs nothing."""
    if not key_for("OPENROUTER_API_KEY"):
        return {"ok": False, "error": "OpenRouter is not set up."}
    try:
        data = _get_json(f"{OPENROUTER_URL}/key", _bearer("OPENROUTER_API_KEY")).get("data")
    except Exception as exc:                               # noqa: BLE001
        return {"ok": False, "provider": "openrouter", "error": _why("openrouter", exc)}      # free: nothing to bill
    left = _number((data or {}).get("limit_remaining"))
    return {"ok": True, "provider": "openrouter", "text": "", "free": True,
            "leftCents": None if left is None else left * 100}


def _retro_headers() -> dict:
    return {"X-RD-Token": key_for("RETRODIFFUSION_API_KEY") or ""}


def _try_retro() -> dict:
    """Is the key good? Asking what is left on the account draws nothing."""
    try:
        data = _get_json(f"{RETRO_URL}/inferences/credits", _retro_headers())
    except Exception as exc:                               # noqa: BLE001
        return {"ok": False, "provider": "retrodiffusion", "error": _why("retrodiffusion", exc)}
    left = _number(data.get("balance"))
    return {"ok": True, "provider": "retrodiffusion", "text": "", "free": True,
            "leftCents": None if left is None else left * 100}


def anthropic_ask(model: str, prompt: str, *, max_tokens: int, effort: str, system: str | None = None, book: str | None = None,
                  schema: dict | None = None, remember: bool = True) -> dict:
    """What Anthropic is sent for one question, at once or overnight. `remember`:
    a book is to be found again by the next question. Room to think comes on top of `max_tokens`."""
    # No temperature: this version of the API refuses one.
    payload = {
        "model": model, "max_tokens": max_tokens + ROOM_BY_EFFORT[effort],
        "messages": [{"role": "user", "content": prompt if not book else [
            {"type": "text", "text": book, **({"cache_control": {"type": "ephemeral"}} if remember else {})},
            {"type": "text", "text": prompt}]}],
    }
    how = {} if re.search(r"claude-3|(haiku|sonnet)-4-5|(opus|sonnet)-4-(0|1|2025)", model) else {"effort": effort}
    if schema:
        how["format"] = {"type": "json_schema", "schema": schema}
    if how:
        payload["output_config"] = how
    if system:
        payload["system"] = system
    return payload


def anthropic_said(data: dict, model: str, cap_id: str | None) -> dict:
    """An answer of theirs, whichever way it came: as generate_text() gives it back."""
    u = data.get("usage") or {}
    text = "".join(b.get("text", "") for b in data.get("content") or [] if b.get("type") == "text")
    out = {"provider": "anthropic", "model": model, "capability": cap_id,
           "usage": _usage(u.get("input_tokens"), u.get("output_tokens"),
                           u.get("cache_read_input_tokens"), u.get("cache_creation_input_tokens"))}
    why = data.get("stop_reason")
    if not isinstance(why, str) or why not in STOPPED or (why == "max_tokens" and cap_id == "connector_test"):
        return _told(out, text)
    return _stopped(out, why, bool(text.strip()))


def generate_text(prompt: str, now: dict, system: str | None = None, max_tokens: int = 400,
                  temperature: float = 0.9, cap_id: str | None = None, *, book: str | None = None,
                  schema: dict | None = None, line: Line | None = None) -> dict:
    """Ask a model for prose. Returns {ok, text, usage} or {ok: False, error}.

    `now` is the plan above, as agreed to. Nothing is looked up again here: a
    choice changed in between must not send this somewhere else.

    `book` is a long text that more than one question is about. It goes first
    and is marked to be remembered, so nothing that changes may stand before it
    or in `system`; and what is asked for in another form (`schema`) or thought
    about harder is not found again either. `schema` is the form the answer has
    to have: a help to the model, and whoever asked checks it. `line`: read it as
    it comes, and Stop ends it.
    """
    chosen, model = now["service"], now["model"]
    cap = capability(cap_id) or {}
    stays = _must_stay(cap, chosen, model, sure=True)
    if stays:
        return {"ok": False, "provider": chosen, "model": model, "error": stays}
    effort = _effort(cap)
    thinking = ROOM_BY_EFFORT[effort]
    if chosen == "openrouter" and cap_id == "connector_test":
        return _try_openrouter()
    if chosen == "retrodiffusion":
        return _try_retro()
    try:
        if chosen == "ollama":
            whole = "\n\n".join(x for x in (system, book, prompt) if x)
            room = len(whole.encode("utf-8", "replace")) // LETTERS + max_tokens + 200
            if book or line:                 # another size for each question would load the model anew each time
                room = -(-room // 8192) * 8192
            data = _whole(chosen, f"{_ollama_base()}/api/generate", {
                "model": model,
                "prompt": whole,
                "stream": False,
                **({"format": schema} if schema else {}),
                "options": {"temperature": temperature, "num_predict": max_tokens,
                            # Past its window Ollama drops the beginning without a word.
                            **({"num_ctx": room} if room > 4000 else {})},
            }, {}, line, SILENCE_HERE if line else TIMEOUT)
            return _told({"provider": chosen, "model": model, "capability": cap_id, "here": not _goes_away(chosen, model),
                          # Ollama counts too, and it costs nothing - recording it
                          # keeps the ledger's arithmetic honest across providers
                          # instead of only where money changed hands.
                          "usage": _usage(data.get("prompt_eval_count"),
                                          data.get("eval_count"))},
                         data.get("response"), cut=data.get("done_reason") == "length")

        if chosen == "anthropic":
            payload = anthropic_ask(model, prompt, max_tokens=max_tokens, effort=effort, system=system, book=book, schema=schema)
            return anthropic_said(_whole(chosen, f"{ANTHROPIC_URL}/messages", payload, _anthropic_headers(), line, SILENCE if line else TIMEOUT), model, cap_id)

        messages = ([{"role": "system", "content": system}] if system else []) + [
            {"role": "user", "content": f"{book}\n\n{prompt}" if book else prompt}]
        form = {"response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}}} if schema else {}
        if chosen == "openrouter":
            data = _whole(chosen, f"{OPENROUTER_URL}/chat/completions", {**form,
                "model": model, "messages": messages, "temperature": temperature,
                "max_tokens": max_tokens + thinking, "reasoning": {"effort": effort},
                "provider": NO_TRAINING}, _bearer("OPENROUTER_API_KEY"), line, SILENCE if line else TIMEOUT)
            u = data.get("usage") or {}
            first = data["choices"][0]
            if isinstance(first.get("error"), dict):
                raise ServiceSaid(first["error"].get("code"), first["error"].get("message"))
            return _said({"provider": chosen, "model": model, "capability": cap_id,
                          "usage": _usage(u.get("prompt_tokens"), u.get("completion_tokens")),
                          "costCents": _cost(u)},
                         first["message"].get("content"), first["message"].get("refusal"),
                         first.get("finish_reason"))

        payload = {"model": model, "messages": messages, **form, **({"stream_options": {"include_usage": True}} if line else {})}
        if _openai_base() == OPENAI_URL and not re.match(r"gpt-[34]|chatgpt-4", model):
            # The ones that think: no temperature, and another name for the limit.
            payload.update(max_completion_tokens=max_tokens + thinking, reasoning_effort=effort)
        else:
            payload.update(max_tokens=max_tokens, temperature=temperature)
        data = _whole(chosen, f"{_openai_base()}/chat/completions", payload, _bearer("OPENAI_API_KEY"), line, SILENCE if line else TIMEOUT)
        u = data.get("usage") or {}
        said = data["choices"][0]["message"]
        return _said({"provider": chosen, "model": model, "capability": cap_id,
                      "usage": _usage(u.get("prompt_tokens"), u.get("completion_tokens"))},
                     said.get("content"), said.get("refusal"),
                     data["choices"][0].get("finish_reason"))

    except Ended:
        sent = line.sock is not None and chosen in KEYS
        return {"ok": False, "provider": chosen, "model": model, "ended": True, **({"notKnown": True} if sent else {}),
                "error": "Stopped. The last question was already sent and may be paid for." if sent else "Stopped."}
    except Exception as exc:                               # noqa: BLE001
        return _failed(chosen, exc, model)


# --------------------------------------------------------------------------
# images
# --------------------------------------------------------------------------

def generate_image(prompt: str, now: dict, size: str = "512x512") -> dict:
    """The DM's own Stable Diffusion, or the paid service of the plan above.
    Buying pictures is the easiest way to spend real money by accident."""
    if now["service"] in KEYS:
        return _paid_image(now["service"], now["model"], prompt)
    if not _reachable(f"{_sd_base()}/sdapi/v1/sd-models"):
        return {"ok": False,
                "error": f"no Stable Diffusion API at {_shown(_sd_base())}. Start "
                         "Automatic1111 with --api, or choose another service "
                         "for pictures in Settings."}
    try:
        w, _, h = size.partition("x")
        data = _post_json(f"{_sd_base()}/sdapi/v1/txt2img", {
            "prompt": prompt, "steps": 20,
            "width": int(w or 512), "height": int(h or 512),
        }, {}, timeout=300)
        images = data.get("images") or []
        if not images:
            return {"ok": False, "error": "the endpoint returned no image"}
        return {"ok": True, "provider": "sd-local",
                "image": f"data:image/png;base64,{images[0]}"}
    except Exception as exc:                               # noqa: BLE001
        return {"ok": False, "error": _why("sd-local", exc)}


RETRO_WAIT = 140                            # seconds, shorter than the page waits
RETRO_PAUSE = 2.0                           # between two looks, as they ask
RETRO_SIDE = 256                            # a size every style here can draw


def _retro_image(model: str | None, prompt: str) -> dict:
    """Pixel art. The order is taken first, and the picture fetched when done.

    From the moment the order is taken it may be paid for, so whatever goes
    wrong after that says so. Only their own "failed" is given back by them.
    """
    out = {"provider": "retrodiffusion", "model": model}
    until = time.monotonic() + RETRO_WAIT
    try:
        task = _post_json(f"{RETRO_URL}/inferences", {
            "prompt": prompt, "prompt_style": model, "width": RETRO_SIDE, "height": RETRO_SIDE, "num_images": 1},
            {**_retro_headers(), "Idempotency-Key": secrets.token_hex(16)}, 60).get("task_id")
    except Exception as exc:                               # noqa: BLE001
        return {**_failed("retrodiffusion", exc, model), **out}
    lost = {"ok": False, **out, "notKnown": True}
    if not isinstance(task, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", task):
        return {**lost, "error": "Retro Diffusion gave an answer the app cannot use."}
    why = "Retro Diffusion did not answer in time."
    while time.monotonic() < until:
        time.sleep(RETRO_PAUSE)
        try:
            got = _get_json(f"{RETRO_URL}/inferences/tasks/{task}", _retro_headers())
        except ServiceSaid as said:                        # a failed task has its error beside it
            got = {"status": said.status}
        except Exception as exc:                           # noqa: BLE001
            why = _why("retrodiffusion", exc)              # one lost look is not a lost picture
            if isinstance(exc, urllib.error.HTTPError) and exc.code in (401, 403, 404):
                break
            continue
        if got.get("status") == "failed":
            return {"ok": False, **out, "error": "Retro Diffusion could not draw this, and gives the money back. "
                                                 "Try again, or choose another style in Settings."}
        inside = got.get("result") if isinstance(got.get("result"), dict) else got
        pictures = inside.get("base64_images")
        if not pictures and got.get("status") != "succeeded":
            continue
        cost = _number(inside.get("balance_cost"))
        if cost is not None:
            out["costCents"] = cost * 100                  # they count in dollars
        raw = pictures[0] if isinstance(pictures, list) and pictures else None
        # What a PNG starts with, as base64 writes it.
        if not isinstance(raw, str) or not raw.startswith("iVBORw0KGgo") or not re.fullmatch(r"[A-Za-z0-9+/\s]+={0,2}\s*", raw):
            return {**lost, **out, "error": "Retro Diffusion sent no picture back. Try again, or choose another style in Settings."}
        return {"ok": True, **out, "image": f"data:image/png;base64,{raw}"}
    return {**lost, "error": why}


def _paid_image(service: str, model: str | None, prompt: str) -> dict:
    # Shorter than the page waits, so that it hears how this ended.
    wait = 170
    if service == "retrodiffusion":
        return _retro_image(model, prompt)
    out = {"provider": service, "model": model}
    try:
        if service == "openrouter":
            data = _post_json(f"{OPENROUTER_URL}/images", {
                "model": model, "prompt": prompt, "n": 1, "aspect_ratio": "1:1",
                "response_format": "b64_json", "provider": NO_TRAINING},
                _bearer("OPENROUTER_API_KEY"), wait)
            out["costCents"] = _cost(data.get("usage"))
        else:
            # Kept at 256 pixels, so the cheapest quality is plenty.
            data = _post_json(f"{_openai_base()}/images/generations", {
                "model": model, "prompt": prompt, "n": 1, "size": "1024x1024",
                "quality": "low", "output_format": "jpeg"}, _bearer("OPENAI_API_KEY"), wait)
            u = data.get("usage") or {}
            i, o = u.get("input_tokens"), u.get("output_tokens")
            if isinstance(i, int) and isinstance(o, int):
                per = (catalogue().get("prices") or {}).get("openai", {}).get("imageTokens") or {}
                if per:
                    out["costCents"] = (i * per["inPerMTok"] + o * per["outPerMTok"]) / 1e6
        first = (data.get("data") or [{}])[0]
        raw = first.get("b64_json")
        kind = first.get("media_type") or ("image/jpeg" if service == "openai" else "image/png")
        if not isinstance(raw, str) or not re.fullmatch(r"[A-Za-z0-9+/\s]+={0,2}\s*", raw) \
                or kind not in ("image/png", "image/jpeg", "image/webp"):
            return {"ok": False, **out, "notKnown": True,
                    "error": f"{SERVICE[service]} sent no picture back. "
                             "Try again, or choose another model in Settings."}
        return {"ok": True, **out, "image": f"data:{kind};base64,{raw}"}
    except Exception as exc:                               # noqa: BLE001
        return {**_failed(service, exc, model), **out}


# --------------------------------------------------------------------------
# sound
# --------------------------------------------------------------------------

def search_sounds(query: str, limit: int = 8) -> dict:
    """Freesound search. Attribution travels WITH the result - a CC-BY sound
    used without credit is a licence breach, and the app should not make that
    easy to do by accident."""
    key = key_for("FREESOUND_API_KEY") or ""
    try:
        url = (f"{FREESOUND_URL}/search/text/?query={quote(query)}"
               f"&page_size={int(limit)}"
               "&fields=id,name,license,username,previews,duration"
               f"&token={quote(key)}")
        data = _get_json(url, timeout=25)
        return {"ok": True, "provider": "freesound", "results": [
            {"id": r.get("id"), "name": r.get("name"),
             "seconds": round(r.get("duration") or 0, 1),
             "licence": r.get("license"),
             "by": r.get("username"),
             "attribution": f"\"{r.get('name')}\" by {r.get('username')} "
                            f"({r.get('license')})",
             "preview": (r.get("previews") or {}).get("preview-hq-mp3")}
            for r in data.get("results", [])
        ]}
    except Exception as exc:                               # noqa: BLE001
        return {"ok": False, "error": _why("freesound", exc)}


def generate_sound(prompt: str, now: dict, seconds: float = 4.0, influence: float | None = None,
                   loop: bool = False) -> dict:
    """ElevenLabs sound-effect generation, behind the user's own key."""
    key, model = key_for("ELEVENLABS_API_KEY") or "", now["model"]
    try:
        body = json.dumps({"text": prompt,
                           "duration_seconds": max(0.5, min(30.0, float(seconds))),
                           **({"prompt_influence": max(0.0, min(1.0, influence))} if influence is not None else {}),
                           **({"loop": True} if loop else {}),
                           **({"model_id": model} if model else {})}
                          ).encode("utf-8")
        req = urllib.request.Request(
            f"{ELEVENLABS_URL}/sound-generation",
            data=body, method="POST",
            headers={"Content-Type": "application/json", "xi-api-key": key})
        with _open(req, timeout=120) as resp:
            audio = resp.read(BIGGEST)
        return {"ok": True, "provider": "elevenlabs", "model": model,
                "audio": "data:audio/mpeg;base64,"
                         + base64.b64encode(audio).decode("ascii")}
    except Exception as exc:                               # noqa: BLE001
        return _failed("elevenlabs", exc, model)
