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
no choice it is Automatic: local first, then a hosted model for text whose key
is there. A picture is never bought on Automatic.

Local providers are listed first everywhere because they cost nothing, need no
key, and work on a train - which is the rest of this project's posture too.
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
CAP = "TOON_ANVIL_BUDGET_CENTS"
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


def _clean_cap(value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not 1 <= value <= 1_000_000:
        raise NotSaved("The cap is an amount from 0.01 to 10,000 dollars.")
    return round(value, 2)


def save_secret(name, value=None, *, remove: bool = False) -> None:
    """Save or remove one key, or the cap. Raises NotSaved, with words to show.

    The file is read, changed and swapped in whole under a lock, so nothing
    else in it is touched and a cut leaves the old one.
    """
    if name not in (*KEYS.values(), CAP):
        raise NotSaved("That is not something Settings can save.")
    if (os.environ.get(name) or "").strip():
        raise NotSaved("This is set on this computer outside the app, and that one is used.")
    if not remove:
        value = _clean_cap(value) if name == CAP else _clean_key(value)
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
            raise NotSaved("Recaps stay on this computer. Turn on the switch for them first."
                           if job == RECAP and service in KEYS and service in cap["providers"]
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


def save_recap_away(on) -> None:
    """May a service outside this computer smooth recaps? Turning it on sends
    nothing and chooses nobody. Turning it off lets a chosen service go."""
    if not isinstance(on, bool):
        raise NotSaved("That is neither on nor off.")
    with _secrets_lock:
        data = _read_secrets()
        jobs = data.get(JOBS) if isinstance(data.get(JOBS), dict) else {}
        jobs.pop(AWAY, None)
        if on:
            jobs[AWAY] = True
        else:
            choice = jobs.get(RECAP)
            if not (isinstance(choice, dict) and choice.get("service") in LOCAL):
                jobs.pop(RECAP, None)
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
        return False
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
        return ((est.get("inTokens", 0) / 1e6) * p["inPerMTok"]
                + (est.get("outTokens", 0) / 1e6) * p["outPerMTok"])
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
    if not model or model == p.get("model") or not known:
        return p
    if model in known:
        return known[model]
    return {**max(known.values(), key=lambda m: m.get("outPerMTok", 0)), "guess": True}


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


def _ollama_here() -> bool:
    """Is that Ollama on this computer? The address is the DM's own to set."""
    try:
        return urlsplit(_ollama_base()).hostname in ("127.0.0.1", "localhost", "::1")
    except ValueError:
        return False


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
        with urllib.request.urlopen(req, timeout=timeout):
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


def describe(*, fresh: bool = False, letters: int = 0, seconds: float = 4.0) -> dict:
    """What is configured. Reports presence only - never a key's value.

    `fresh` forces the two local probes to actually run instead of reading a
    recent answer. The Settings screen's "Check again" button is the only
    caller that sets it: everywhere else, a sixty-second-old answer about
    whether Ollama is running is a better trade than a stall.

    `letters` is how long the DM's own words are that are to be sent (in UTF-8),
    so that `willDo` can give the price of those; `seconds` is how long a sound is.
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
            "estCents": {p: estimate_cents(cap, p, prices) for p in usable},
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
                   else plan(c["id"], "image" if c.get("kind") == "image" else "text", letters=letters)
                   for c in caps if c.get("status") == "built" and not c.get("internal")},
        "recapAway": recap_away(),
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

# The one job with the DM's own words in it that may leave this computer, when
# the DM has turned that on. Named here and not in the catalogue: no other job
# can be let out by a line in a file.
RECAP = "session_recap"
AWAY = "recapAway"                          # among the choices of JOBS; only a true `true` is on


def recap_away() -> bool:
    jobs = _secrets().get(JOBS)
    return isinstance(jobs, dict) and jobs.get(AWAY) is True


def _may_do(cap: dict, service) -> bool:
    """May this service have this job at all? The DM's own words stay here."""
    if service not in cap.get("providers", []):
        return False
    return cap.get("contentClass") != "user" or service in LOCAL \
        or (cap.get("id") == RECAP and recap_away())
NO_MODELS = ("sd-local", "freesound")       # nothing to choose there


def _usage(in_tok, out_tok) -> dict:
    """What a call actually used.

    Every provider already tells us this and the code used to throw it away -
    OpenAI as prompt_tokens, Anthropic as input_tokens, Ollama as
    prompt_eval_count. `measured` says whether these are real numbers or a
    blank, so an estimate is never quietly promoted to a fact.
    """
    ok = isinstance(in_tok, int) and isinstance(out_tok, int)
    return {"inTokens": in_tok if ok else None,
            "outTokens": out_tok if ok else None,
            "measured": ok}


def _pick_llm(preferred: str | None, local_only: bool = False) -> str | None:
    """Local first: it costs nothing and needs no key.

    `local_only` is the privacy rule with teeth. The README promises your
    homebrew "is never uploaded anywhere", and a capability carrying your own
    prose - lore, book extracts, chronicle text - would break that the moment
    it reached a hosted model. Those capabilities pass local_only=True, and if
    no local model is running the call is REFUSED rather than quietly sent
    somewhere else. A promise enforced in code beats one kept in a docstring.
    """
    caps = _providers()
    allowed = LOCAL_LLM if local_only else ("ollama", "anthropic", "openai")
    if preferred and preferred in allowed and caps.get(preferred, {}).get("configured"):
        return preferred
    for name in allowed:
        if caps.get(name, {}).get("configured"):
            return name
    return None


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


_open = urllib.request.build_opener(_StayHere).open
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
         else _use_cents(cap, m["price"])} for m in rows]}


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
        return None, None, (f"Recaps stay on this computer, so {who} is not used. Settings can change that."
                            if cap_id == RECAP and service in KEYS and service in cap["providers"]
                            else f"{who} cannot do this job. Choose another in Settings.")
    if service in KEYS and not key_for(KEYS[service]):
        return None, None, (f"You chose {who} for this, and its key is gone. "
                            "Add it again or choose another in Settings.")
    return service, model if isinstance(model, str) else None, None


def plan(cap_id: str | None, how: str, provider: str | None = None, seconds: float = 4.0,
         letters: int = 0) -> dict:
    """Who does this at this moment, or why nobody can. Asks nobody anything.

    `how` is text, image, find or make. Answers {"refusal": words}, or
    {"service", "label", "model", "name", "cents", "paid"}; `cents` None is a
    price nobody gives. `letters`: see describe. This is the one place that decides it: the page shows
    it, the call is held against it, and the call is made from it.
    """
    cap = capability(cap_id)
    if cap is None:
        return {"refusal": "That is not a job the app has."}
    service, model, refusal = None, None, None
    if cap_id == "connector_test":
        # Trying one key must not quietly spend another.
        service = provider if isinstance(provider, str) and provider in SERVICE else None
        if not service or not _providers().get(service, {}).get("configured"):
            refusal = f"{SERVICE.get(service, 'That service')} is not set up."
    elif cap_id != "sound_test":
        service, model, refusal = _done_by(cap_id, cap)
    if refusal:
        return {"refusal": refusal}
    chosen = service if cap_id != "connector_test" else None

    if how == "text":
        local_only = cap.get("contentClass") == "user"
        service = service or _pick_llm(provider, local_only=local_only)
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
        model = model or {"ollama": setting("OLLAMA_MODEL", "llama3.2"),
                          "anthropic": setting("ANTHROPIC_MODEL", "claude-sonnet-5-6"),
                          "openai": setting("OPENAI_MODEL", "gpt-4o-mini")}.get(service)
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
        cents = estimate_cents(cap, service, {service: price_of(service, model, prices)}) if cap else None
    # The DM's own words are as long as they are: a long recap costs more than
    # the estimate. What comes back is about as long as what goes.
    longer = 1.0
    if cap.get("contentClass") == "user":
        longer = max(1.0, letters / LETTERS / max(1, (cap.get("est") or {}).get("inTokens") or 1))
    return {"service": service, "label": SERVICE.get(service, service), "model": model,
            "name": choice.get("name") or model, "cents": None if cents is None else cents * longer,
            "longer": longer, "paid": service in KEYS}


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
        times = max(1.0, (max_tokens + THINKING_ROOM) / max(1, est.get("outTokens") or 1) / longer,
                    len(prompt.encode("utf-8", "replace")) / 2 / max(1, est.get("inTokens") or 1) / longer)
    elif cap.get("kind") == "image":
        times = 3.0
    return now["cents"] * times


# --------------------------------------------------------------------------
# text
# --------------------------------------------------------------------------

# A model that thinks spends tokens on it before the first word, out of the same
# limit. Without room for that the answer came back empty and was still paid for.
THINKING_ROOM = 1500

# Asked of OpenRouter with everything sent: only services that do not train on
# it. By its docs they may still keep a copy for a while.
NO_TRAINING = {"data_collection": "deny"}


def _cost(usage: dict) -> float | None:
    """What OpenRouter says it took, in cents. One credit is one dollar."""
    n = _number((usage or {}).get("cost"))
    return None if n is None else n * 100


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


def generate_text(prompt: str, now: dict, system: str | None = None, max_tokens: int = 400,
                  temperature: float = 0.9, cap_id: str | None = None) -> dict:
    """Ask a model for prose. Returns {ok, text, usage} or {ok: False, error}.

    `now` is the plan above, as agreed to. Nothing is looked up again here: a
    choice changed in between must not send this somewhere else.
    """
    chosen, model = now["service"], now["model"]
    if chosen == "openrouter" and cap_id == "connector_test":
        return _try_openrouter()
    if chosen == "retrodiffusion":
        return _try_retro()
    try:
        if chosen == "ollama":
            room = len(f"{system or ''}{prompt}".encode("utf-8", "replace")) // LETTERS + max_tokens + 200
            data = _post_json(f"{_ollama_base()}/api/generate", {
                "model": model,
                "prompt": f"{system}\n\n{prompt}" if system else prompt,
                "stream": False,
                "options": {"temperature": temperature, "num_predict": max_tokens,
                            # Past its window Ollama drops the beginning without a word.
                            **({"num_ctx": room} if room > 4000 else {})},
            }, {})
            return _told({"provider": chosen, "model": model, "capability": cap_id, "here": _ollama_here(),
                          # Ollama counts too, and it costs nothing - recording it
                          # keeps the ledger's arithmetic honest across providers
                          # instead of only where money changed hands.
                          "usage": _usage(data.get("prompt_eval_count"),
                                          data.get("eval_count"))},
                         data.get("response"), cut=data.get("done_reason") == "length")

        if chosen == "anthropic":
            # No temperature: this version of the API refuses one.
            payload = {
                "model": model, "max_tokens": max_tokens + THINKING_ROOM,
                "messages": [{"role": "user", "content": prompt}],
            }
            if not re.search(r"claude-3|(haiku|sonnet)-4-5|(opus|sonnet)-4-(0|1|2025)", model):
                payload["output_config"] = {"effort": "low"}      # two lines, not a proof
            if system:
                payload["system"] = system
            data = _post_json(f"{ANTHROPIC_URL}/messages", payload, _anthropic_headers())
            u = data.get("usage") or {}
            text = "".join(b.get("text", "") for b in data.get("content", [])
                           if b.get("type") == "text")
            return _told({"provider": chosen, "model": model, "capability": cap_id,
                          "usage": _usage(u.get("input_tokens"), u.get("output_tokens"))},
                         text, data.get("stop_reason") == "refusal", data.get("stop_reason") == "max_tokens")

        messages = ([{"role": "system", "content": system}] if system else []) + [
            {"role": "user", "content": prompt}]
        if chosen == "openrouter":
            data = _post_json(f"{OPENROUTER_URL}/chat/completions", {
                "model": model, "messages": messages, "temperature": temperature,
                "max_tokens": max_tokens + THINKING_ROOM, "reasoning": {"effort": "low"},
                "provider": NO_TRAINING}, _bearer("OPENROUTER_API_KEY"))
            u = data.get("usage") or {}
            first = data["choices"][0]
            if isinstance(first.get("error"), dict):
                raise ServiceSaid(first["error"].get("code"), first["error"].get("message"))
            return _told({"provider": chosen, "model": model, "capability": cap_id,
                          "usage": _usage(u.get("prompt_tokens"), u.get("completion_tokens")),
                          "costCents": _cost(u)},
                         first["message"].get("content"), first["message"].get("refusal"),
                         first.get("finish_reason") == "length")

        payload = {"model": model, "messages": messages}
        if _openai_base() == OPENAI_URL and not re.match(r"gpt-[34]|chatgpt-4", model):
            # The ones that think: no temperature, and another name for the limit.
            payload.update(max_completion_tokens=max_tokens + THINKING_ROOM, reasoning_effort="low")
        else:
            payload.update(max_tokens=max_tokens, temperature=temperature)
        data = _post_json(f"{_openai_base()}/chat/completions", payload, _bearer("OPENAI_API_KEY"))
        u = data.get("usage") or {}
        said = data["choices"][0]["message"]
        return _told({"provider": chosen, "model": model, "capability": cap_id,
                      "usage": _usage(u.get("prompt_tokens"), u.get("completion_tokens"))},
                     said.get("content"), said.get("refusal"),
                     data["choices"][0].get("finish_reason") == "length")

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
