"""Several questions about one book, asked one after the other: a lot.
What the same work is overnight, for less, is worked out here too (Overnight),
and sent and fetched by tools/overnight.py.

    terms(payload)   who would do it, for about how much, and in how many
                     questions. Asks nobody anything and sends nothing.
    start(payload)   the same, held against what the DM agreed to, and off it goes.
    state()          how far it is, and the answers that nobody took yet.
    taken(id, n, ..) the page has the first n of them safe, and what that came to.
    stop(id)         no more of it, and the question under way is cut off.
    close(id, ..)    it is over and done with. Answers that wait go only with `lose`.

There is ONE lot at a time. It runs here and not on the page, so the DM can go
to another page, or load it again, and finds it still at work. It is kept in
memory only: when the app is started again it is gone, and so is what nobody
took. Another one does not take its place while answers wait: they were paid for,
so the DM has them laid down, or throws them away knowingly. serve.py lets only the DM ask any of this.

THE BOOK COMES FIRST in every question, with nothing before it that changes, and
is marked to be remembered. So the second question about it costs a fraction of
the first. A book too long for the model goes chapter by chapter, and then every
question is asked of each part.

SOME WORKS HAVE NO BOOK: a question for each power of the DM's homebrew
(ALONE). Each stands by itself, its answer is written down as it comes
(tools/asked.py), and one that fails does not end the others.

WHAT MAY LEAVE is asked again before each question, and so is the money: a
switch turned off, a key taken away or a limit reached ends the lot, and what
was done until then is kept.
"""
from __future__ import annotations

import json
import math
import threading
import time

import asked
import connectors
import spend

# What each work answers in. A help to the model: core/book-works.js checks it all
# again. Every question of a work has the same form, or the book is not found again.
_TEXT, _LIST = {"type": "string"}, lambda one: {"type": "array", "items": one}


def _form(**fields) -> dict:
    return {"type": "object", "additionalProperties": False, "required": list(fields), "properties": fields}


FORMS = {
    # A line for each numbered gap.
    "lines": _form(lines=_LIST(_form(gap={"type": "integer"}, text=_TEXT))),
    # The same for one scene, and the tab it is mostly about.
    "scene": _form(lines=_LIST(_form(gap={"type": "integer"}, text=_TEXT)), opens={"type": "string", "enum": ["combat", "out", "talk"]}),
    # What is missing, each at a scene that the app has numbered.
    "notes": _form(notes=_LIST(_form(scene=_TEXT, note=_TEXT))),
    # Which of the foe's numbered actions, and why.
    "foe": _form(pick={"type": "integer"}, why=_TEXT),
    # A few short ways a scene can go on.
    "ways": _form(ways=_LIST(_TEXT)),
    # What does not fit in a whole campaign, each at an evening and a scene that the app has numbered, and the last word.
    "whole": _form(found=_LIST(_form(kind={"type": "string", "enum": ["thread", "promise", "place", "other"]}, note=_TEXT, evening=_TEXT, scene=_TEXT)), word=_TEXT),
    # The notes of several questions that were asked in one go: see Overnight.
    "notes_all": _form(notes=_LIST(_form(question={"type": "integer"}, scene=_TEXT, note=_TEXT))),
    # What changed in an evening, each on something the app has numbered.
    "changes": _form(changes=_LIST(_form(id=_TEXT, how={"type": "string", "enum": ["knows", "warmer", "colder", "moved", "done", "failed"]}, text=_TEXT))),
    # What became of somebody, each of whom the app has numbered.
    "fates": _form(fates=_LIST(_form(id=_TEXT, text=_TEXT))),
    # What to draw, to say and to hear for the people and places of a campaign, each of which the app has numbered.
    "studio": _form(items=_LIST(_form(id=_TEXT, picture=_TEXT, speaker=_TEXT, lines=_LIST(_TEXT),
                                      sounds=_LIST(_form(name=_TEXT, words=_TEXT, seconds={"type": "integer"}, loop={"type": "boolean"}))))),
    # Where the things of a scene stand, and through which wall its rooms lead: each by the number the app gave it.
    "lay": _form(things=_LIST(_form(thing=_TEXT, place={"type": "string", "enum": ["north wall", "south wall", "east wall", "west wall", "northwest corner", "northeast corner",
                                                                                  "southwest corner", "southeast corner", "middle", "by the door"]}, sentence=_TEXT)),
                 joins=_LIST(_form(**{"from": _TEXT, "to": _TEXT, "wall": {"type": "string", "enum": ["north", "east", "south", "west"]}, "sentence": _TEXT})),
                 surprised={"type": "string", "enum": ["party", "foes", "nobody"]}, surprised_sentence=_TEXT),
    # Rules that a power of the DM's homebrew may have, and what is doubted of those it has. A value is
    # always text, for the kinds of rules have different fields: app/homebrew/ask-rules.js reads and checks them.
    "rules": _form(rules=_LIST(_form(kind=_TEXT, fields=_LIST(_form(name=_TEXT, value=_TEXT)), quote=_TEXT, better_than={"type": "integer"})),
                   doubts=_LIST(_form(rule={"type": "integer"}, why=_TEXT, quote=_TEXT)), words_only={"type": "boolean"}),
}
# The works that are a lot: the form of their answers, and how many tokens one may have.
WORKS = {"dm_chapter_draft": ("lines", 2000), "dm_book_holes": ("notes", 4000), "campaign_check": ("whole", 6000), "homebrew_effects": ("rules", 2500)}
# Those without a book, and how many of their questions may fail one after the other before it is no accident.
ALONE, MOST_BAD = ("homebrew_effects",), 3
MOST_ALONE = 400                     # questions in one lot of those

MOST_ASKS = 60                       # questions in one lot, before a long book makes more of them
MOST_GAPS, GAPS_IN_ONE = 600, 6      # things to fill in one lot, and in one question
GAPS_OVERNIGHT = 24                  # nobody waits for the first of them
BREATH = 0.5                         # seconds between two looks, while another paid press is under way
MOST_BOOK = 12 * 1024 * 1024         # letters
LETTERS = 4                          # to a token, for what fits. The price counts 3 (connectors.LETTERS), so it is not too low


class Refused(Exception):
    """Why nothing was sent, in words for the DM. `more` goes with them."""

    def __init__(self, words: str, status: int = 400, **more):
        super().__init__(words)
        self.words, self.status, self.more = words, status, more


def _size(text: str) -> int:
    return len(text.encode("utf-8", "replace"))


# --------------------------------------------------------------------------
# what is asked
# --------------------------------------------------------------------------

class Work:
    """A lot as the page sent it, looked over."""

    def __init__(self, payload: dict):
        bad = Refused("That is not something the helper can be asked. Load the page again.")
        self.job, self.rung = payload.get("job"), payload.get("rung")
        self.system, book, asks = payload.get("system"), payload.get("book"), payload.get("asks")
        self.alone = isinstance(self.job, str) and self.job in ALONE
        if self.alone and not book:
            book = []
        if not isinstance(self.job, str) or self.job not in WORKS or not isinstance(self.system, str) \
                or not isinstance(book, list) or not isinstance(asks, list) or not 0 < len(asks) <= (MOST_ALONE if self.alone else MOST_ASKS) \
                or (self.alone and book):
            raise bad
        # The book: its chapters, each with its scenes in order.
        self.chapters = []
        for c in book:
            scenes = c.get("scenes") if isinstance(c, dict) else None
            if not isinstance(scenes, list) or not all(isinstance(s, str) for s in scenes):
                raise bad
            self.chapters.append((str(c.get("name") or "")[:120], scenes))
        # A question: its words, and what the page wants back with the answer. With `gaps` it is asked as often
        # as they need: each gap has its words, its scene, and what the page wants back for it.
        self.asks = []
        for a in asks:
            if not isinstance(a, dict) or not isinstance(a.get("prompt"), str) or not a["prompt"].strip() or _size(a["prompt"]) > 60_000:
                raise bad
            gaps = a.get("gaps")
            if gaps is not None and not (isinstance(gaps, list) and 0 < len(gaps) <= MOST_GAPS and all(
                    isinstance(g, dict) and isinstance(g.get("text"), str) and _size(g["text"]) <= 5000 and type(g.get("scene")) is int for g in gaps)):
                raise bad
            if self.alone and (gaps is not None or not asked.is_key(a.get("about"))):
                raise bad
            self.asks.append({"prompt": a["prompt"], "about": a.get("about"), "gaps": gaps})
        if not self.alone and not any(s.strip() for _n, scenes in self.chapters for s in scenes):
            raise Refused("There are no words in it to read.")
        if sum(_size(s) for _n, scenes in self.chapters for s in scenes) > MOST_BOOK or _size(self.system) > 20_000:
            raise Refused("This is too long to send.", 413)
        self.samples = payload.get("samples") or ""
        wrong = connectors.samples_wrong(self.job, self.samples) if self.samples else None
        if wrong:
            raise Refused(wrong)
        self.about, self.title = payload.get("about"), str(payload.get("title") or "the book")[:120]
        self.form, self.answer = WORKS[self.job]


def parts(chapters: list, room: int) -> list[dict]:
    """The book in as few parts as the model has room for: [{text, scenes}].
    Whole if it fits. Else cut between chapters, and inside one only where a
    single chapter is too long; a scene that alone is too long loses its end."""
    most, out, at = room * LETTERS, [], 0
    now = {"text": [], "size": 0, "scenes": []}

    def shut():
        nonlocal now
        if now["scenes"]:
            out.append({"text": "\n\n".join(now["text"]), "scenes": now["scenes"]})
        now = {"text": [], "size": 0, "scenes": []}
    for _name, scenes in chapters:
        if now["size"] + sum(_size(s) + 2 for s in scenes) > most:
            shut()
        for text in scenes:
            size = _size(text) + 2
            if size > most:
                text = text.encode("utf-8", "replace")[:most - 2].decode("utf-8", "ignore")
                size = most
            if now["size"] + size > most:
                shut()
            now["text"].append(text)
            now["size"] += size
            now["scenes"].append(at)
            at += 1
    shut()
    return out


def _longest(ask: dict) -> int:
    """The letters a question can come to."""
    return _size(ask["prompt"]) + GAPS_IN_ONE * max((_size(g["text"]) + 5 for g in ask["gaps"] or ()), default=0)


def _asked_of(ask: dict, scenes: list, many: int = GAPS_IN_ONE) -> list[dict]:
    """The questions one ask comes to for a part that holds these scenes. Of its
    gaps only those of these scenes: a model that cannot see the scene of a gap makes it up."""
    if ask["gaps"] is None:
        return [ask]
    mine = [g for g in ask["gaps"] if g["scene"] in scenes]
    few = [mine[i:i + many] for i in range(0, len(mine), many)]
    return [{"prompt": "\n".join([ask["prompt"], *(f"{n}. {g['text']}" for n, g in enumerate(gaps, 1))]), "about": [g.get("about") for g in gaps]} for gaps in few]


def _price(now: dict) -> dict | None:
    """What the model costs. None: nobody says."""
    service, model = now["service"], now["model"]
    if not now["paid"]:
        return {"inPerMTok": 0, "outPerMTok": 0}
    if service == "openrouter":
        kept = connectors.rung_choice(now["rung"]) if now.get("rung") else None
        if kept and isinstance(kept.get("price"), dict):
            return kept["price"]
        return next((m["price"] for m in connectors._known_list(service) if m["id"] == model), None)      # noqa: SLF001
    return connectors.price_of(service, model, connectors.catalogue().get("prices", {}))


def _room(now: dict) -> int:
    row = (connectors.catalogue().get("prices") or {}).get(now["service"]) or {}
    room = ((row.get("models") or {}).get(now["model"]) or {}).get("room") or row.get("room") or 24000
    return max(2000, room)


def _cents(price: dict | None, service: str, book: float, ask: float, out: float, again: bool) -> float | None:
    """One question. Anthropic is told to remember the book: the first one pays
    a little more for that, and those after it nearly nothing for the book."""
    if price is None:
        return None
    each = price.get("perCall", 0)
    if service != "anthropic":
        return spend.tokens_cents(price, book + ask, out) + each
    return spend.tokens_cents(price, ask, out, read=book if again else 0, written=0 if again else book) + each


class Plan:
    """Who does a lot, in which questions, and for how much."""

    def __init__(self, work: Work):
        self.work = work
        self.now = now = connectors.plan(work.job, "text", rung=work.rung)
        if now.get("refusal"):
            raise Refused(now["refusal"], 502, **({"setup": True} if work.alone else {}))
        self.cap = connectors.capability(work.job)
        self.price = _price(now)
        # Passages of the book, to show how it is written: the page hands them over, and here it is decided whether they go.
        self.samples = bool(work.samples) and connectors.samples_go(now)
        self.system = connectors.with_samples(work.system, work.samples) if self.samples else work.system
        self.parts = [{"text": "", "scenes": []}] if work.alone else parts(work.chapters, max(1000, _room(now) - math.ceil((_size(self.system) + max(_longest(a) for a in work.asks)) / LETTERS)))
        # Part by part, so that all questions about one come while it is remembered.
        self.questions = []
        for i, part in enumerate(self.parts):
            asks = [q for a in work.asks for q in _asked_of(a, part["scenes"])]
            self.questions += [{**a, "part": i, "first": n == 0} for n, a in enumerate(asks)]
        if not self.questions:
            raise Refused("There is nothing to ask about it.")
        self.usual = (self.cap.get("est") or {}).get("outTokens") or 500
        self.cents = self._sum(lambda q: not q["first"])
        # When the very same book went there a moment ago.
        self.again = self._sum(lambda _q: True) if now["service"] == "anthropic" and not work.alone else None
        self.night = Overnight(self) if not work.alone and now["service"] == "anthropic" and now["paid"] and self.price else None

    def _sum(self, known) -> float | None:
        each = [self.about(q, known(q)) for q in self.questions]
        return None if None in each else sum(each)

    def about(self, q: dict, again: bool) -> float | None:
        book, ask = _size(self.parts[q["part"]]["text"]), _size(q["prompt"]) + _size(self.system)
        return _cents(self.price, self.now["service"], book / connectors.LETTERS, ask / connectors.LETTERS, self.usual, again)

    def most(self) -> float | None:
        """The most they can come to: every token it may write, and the words counted dearly."""
        if self.price is None:
            return None
        out = self.work.answer + connectors.ROOM_BY_EFFORT[connectors._effort(self.cap)]      # noqa: SLF001
        return sum(spend.tokens_cents(self.price, (_size(q["prompt"]) + _size(self.system)) / 2, out) + self.price.get("perCall", 0) for q in self.questions)

    def over(self) -> dict:
        """What the spending cap or this evening's limit has against it, said before the press."""
        if not self.now["paid"]:
            return {}
        hold, no = spend.reserve(self.cents, self.cents)
        spend.settle(hold)
        return {"over": no["error"]} if no and not no.get("busy") else {}

    def terms(self) -> dict:
        now = self.now
        there = asked.these([a["about"] for a in self.work.asks]) if self.work.alone else {}
        return {**{k: now.get(k) for k in ("service", "label", "model", "name", "rung", "paid", "automatic")},
                **{k: now[k] for k in ("away", "keptDays") if now.get(k)},
                **({"samples": True} if self.samples else {}),
                "cents": self.cents, "againCents": self.again, "questions": len(self.questions), "parts": len(self.parts),
                # Those of them that a model has answered before: to ask again is a choice, and is paid again.
                **({"mostCents": self.most(), "answered": sorted(there), **self.over()} if self.work.alone else {}),
                **({"overnight": {"cents": self.night.cents, "questions": len(self.night.asks)}} if self.night and self.night.is_cheaper else {})}


class Overnight:
    """The same work for a night, when nobody waits for it: what is sent, and for how much.

    The service takes half for it, and promises to remember nothing from one
    question to the next. So the book would be paid for with each question, and
    a lot of three would cost more than at once. Therefore as much as can be is
    asked in one go: more gaps in a question, and the questions about the whole
    book in one, whose notes say which of them they answer.
    """

    def __init__(self, plan: Plan):
        self.plan, work = plan, plan.work
        rate = (connectors.catalogue().get("prices", {}).get("anthropic") or {}).get("overnight") or 1
        half = lambda row: {k: v * rate if k.endswith("PerMTok") else v for k, v in row.items()}
        self.price = half(plan.price)
        if self.price.get("over"):               # what a long one costs
            self.price["over"] = half(self.price["over"])
        # {part, prompt, form, most, usual, about}, or in the place of `about` a list `joins` of them.
        self.asks = []
        for i, part in enumerate(plan.parts):
            plain = [a for a in work.asks if a["gaps"] is None]
            if len(plain) > 1 and work.form == "notes":
                self.asks.append({"part": i, "prompt": self._joined([a["prompt"] for a in plain]), "form": "notes_all",
                                  "most": work.answer * len(plain), "usual": plan.usual * len(plain), "joins": [a["about"] for a in plain]})
                plain = []
            for a in (plain + [a for a in work.asks if a["gaps"] is not None]):
                for q in _asked_of(a, part["scenes"], GAPS_OVERNIGHT):
                    # As much as the questions it stands for would come to.
                    times = 1 if a["gaps"] is None else math.ceil(len(q["about"]) / GAPS_IN_ONE)
                    self.asks.append({"part": i, "prompt": q["prompt"], "form": work.form, "most": work.answer * times, "usual": plan.usual * times, "about": q["about"]})
        self.cents = sum(self.about(a) for a in self.asks)
        self.is_cheaper = plan.cents is not None and self.cents <= plan.cents * 0.8

    @staticmethod
    def _joined(prompts: list) -> str:
        return "\n\n".join([*(f"QUESTION {n}\n{p}" for n, p in enumerate(prompts, 1)),
                            "Answer all of these questions, each as if it stood alone, and give each note the number of its question. "
                            'Answer as JSON: {"notes": [{"question": 1, "scene": "s3", "note": "..."}]}'])

    def about(self, ask: dict) -> float:
        sent = _size(self.plan.parts[ask["part"]]["text"]) + _size(ask["prompt"]) + _size(self.plan.system)
        return spend.tokens_cents(self.price, sent / connectors.LETTERS, ask["usual"]) + self.price.get("perCall", 0)

    def params(self, ask: dict) -> dict:
        """What the service gets for one of them. It is told to remember nothing: that costs more, and may be of no use."""
        plan = self.plan
        return connectors.anthropic_ask(plan.now["model"], ask["prompt"], max_tokens=ask["most"], effort=connectors._effort(plan.cap),      # noqa: SLF001
                                        system=plan.system, book=plan.parts[ask["part"]]["text"], schema=FORMS[ask["form"]], remember=False)


def apart(said: dict, joins: list) -> list:
    """The notes of a joined answer, for each of its questions: [(about, said)]."""
    return [(about, {"notes": [{"scene": x["scene"], "note": x["note"]} for x in said["notes"] if x["question"] == n]}) for n, about in enumerate(joins, 1)]


def terms(payload: dict) -> dict:
    return Plan(Work(payload)).terms()


# --------------------------------------------------------------------------
# the one that runs
# --------------------------------------------------------------------------

class Lot:
    def __init__(self, plan: Plan):
        self.id, self.plan, self.line = f"lot-{time.time_ns():x}", plan, connectors.Line()
        self.how, self.done, self.answers, self.gone = "works", 0, [], 0
        self.trouble, self.cents, self.guess, self.paid_for = "", 0.0, False, False
        # Questions that came to nothing, and what the pages made of the others: any window of the DM's may have done it.
        self.lost, self.things, self.unused, self.copied, self.pages = 0, 0, 0, 0, set()

    def said(self) -> dict:
        plan, at = self.plan, self.done
        q = plan.questions[min(at, len(plan.questions) - 1)]
        return {"id": self.id, "job": plan.work.job, "title": plan.work.title, "about": plan.work.about, "how": self.how,
                "done": at, "of": len(plan.questions), "part": q["part"] + 1, "parts": len(plan.parts),
                "deal": plan.terms(), "cents": self.cents, "centsAreEstimate": self.guess, "mayBePaid": self.paid_for,
                "trouble": self.trouble, "lost": self.lost, "laid": {"things": self.things, "unused": self.unused, **({"copied": self.copied} if self.copied else {}), "pages": len(self.pages)}, "from": self.gone, "answers": self.answers[self.gone:]}


_lock = threading.Lock()
_now: Lot | None = None


def state() -> dict:
    with _lock:
        return {"lot": _now.said() if _now else None}


def taken(lot_id, n, came: dict | None = None) -> dict:
    """The page has laid them down: they are not given out again. `came` says what
    of it: {things, unused, copied, pages}. Of two windows that laid the same, the first counts."""
    came, count = came or {}, lambda v: v if type(v) is int and 0 < v < 1000 else 0
    with _lock:
        if _now and _now.id == lot_id and type(n) is int and min(n, len(_now.answers)) > _now.gone:
            _now.gone = min(n, len(_now.answers))
            _now.things += count(came.get("things"))
            _now.unused += count(came.get("unused"))
            _now.copied += count(came.get("copied"))
            _now.pages.update(p for p in (came.get("pages") if isinstance(came.get("pages"), list) else [])[:100] if isinstance(p, str))
            for i in range(_now.gone):
                _now.answers[i] = None
    return state()


def stop(lot_id) -> dict:
    with _lock:
        mine = _now if _now and _now.id == lot_id and _now.how == "works" else None
    if mine:
        mine.line.end()
    return state()


def close(lot_id, lose=False) -> dict:
    """It is over, and no longer spoken of. Answers that nobody took yet are thrown away only with `lose`."""
    global _now
    with _lock:
        if _now and _now.id == lot_id and _now.how != "works" and (lose is True or _now.gone >= len(_now.answers)):
            _now = None
    return state()


def start(payload: dict) -> dict:
    """Off it goes. Raises Refused, and then nothing was sent."""
    global _now
    plan = Plan(Work(payload))
    now, said = plan.now, payload.get("agreed")
    # Free or not: passages that the page did not say would go are a change of terms too.
    if not connectors.agreed(said, {**now, "cents": plan.cents}) or (plan.samples and (now["paid"] or now.get("away")) and said.get("samples") is not True):
        raise Refused("Who does this, or its price, has changed since this page asked. Nothing was sent.", 409, askAgain=True, terms=plan.terms())
    if now.get("away") and said.get("away") is not True:
        raise Refused("This page said that nothing leaves this computer, and now the model is on another one. Nothing was sent.", 409, askAgain=True, terms=plan.terms())
    if plan.work.alone:
        before = said.get("answered") if isinstance(said.get("answered"), list) else []
        new = [k for k in asked.these([a["about"] for a in plan.work.asks]) if k not in before]
        if new:
            raise Refused(f"{len(new)} of these {'was' if len(new) == 1 else 'were'} answered meanwhile, perhaps on another page of yours. Nothing was sent.", 409, askAgain=True, terms=plan.terms())
    with _lock:
        if _now and _now.how == "works":
            raise Refused("The helper is at work on something long already. Wait for it, or stop it first.", 409)
        if _now and _now.gone < len(_now.answers):
            raise Refused(f"What the helper brought for {_now.plan.work.title} is not saved on its pages yet, and another long work would throw it away. "
                          "Let it be saved first, or throw it away yourself. Nothing was sent.", 409, waits=True)
        if now["paid"]:
            # Room for all of it, so that it does not stop in the middle over money that was known before.
            hold, no = spend.reserve(plan.cents, plan.cents)
            if no:
                raise Refused(no["error"], 402, **{k: v for k, v in no.items() if k not in ("ok", "error")})
            spend.settle(hold)
            again = spend.twice(plan.cents, said.get("twice"))
            if again:
                raise Refused(again["error"], 409, **{k: v for k, v in again.items() if k not in ("ok", "error")})
        _now = Lot(plan)
        threading.Thread(target=_run, args=(_now,), daemon=True).start()
    return state()


def _run(lot: Lot) -> None:
    how = "done"
    bad = 0
    try:
        for q in lot.plan.questions:
            if lot.line.ended:
                how = "stopped"
                break
            ok, over = _one(lot, q)
            if lot.line.ended:
                how = "stopped"
                break
            bad = 0 if ok else bad + 1
            # One answer that nobody can use is left out. A second one after it is no accident.
            if over or bad == (MOST_BAD if lot.plan.work.alone else 2):
                how = "failed"
                break
            with _lock:
                lot.done += 1
                lot.lost += not ok
    except Exception as err:                               # noqa: BLE001
        how, lot.trouble = "failed", f"The app stumbled over it ({type(err).__name__})."
    with _lock:
        lot.how = how
        if how == "done" and not lot.answers:
            lot.how = "failed"


def _hold(about: float | None, line) -> tuple:
    """Room for one question. It takes the room of what the question should cost,
    and not of the most it may: that can be the whole evening's limit, and the DM
    goes on working beside it. While another paid press is in the way it waits,
    for what was paid for this lot is lost when it ends here."""
    while True:
        hold, no = spend.reserve(about, about)
        if hold or not no.get("busy") or line.ended:
            return hold, no
        time.sleep(BREATH)


def _one(lot: Lot, q: dict) -> tuple[bool, bool]:
    """One question: (did it come to something, is this the end of it)."""
    plan = lot.plan
    now, work = plan.now, plan.work
    hold, about = None, plan.about(q, not q["first"])
    if now["paid"]:
        hold, no = _hold(about, lot.line)
        if no:
            lot.trouble = "Stopped." if lot.line.ended else no["error"]
            return False, True
    # The switch, the key and the choice, as they are at this moment: it may have waited.
    today = connectors.plan(work.job, "text", rung=work.rung)
    if today.get("refusal") or (today["service"], today["model"], bool(today.get("away"))) != (now["service"], now["model"], bool(now.get("away"))):
        spend.settle(hold)
        lot.trouble = f"{today.get('refusal') or 'Who does this was changed in Settings.'} The rest was not sent."
        return False, True
    # So may the switch that lets passages of the book out, in a lot that goes on without them.
    system = plan.system if plan.samples and connectors.samples_go(now) else work.system
    row, out = {}, {"ok": False, "error": "It broke off."}
    form, room = FORMS[work.form], work.answer
    try:
        out = connectors.generate_text(q["prompt"], now, system=system, max_tokens=room, temperature=0.1 if work.alone else 0.5, cap_id=work.job,
                                       book=plan.parts[q["part"]]["text"], schema=form, line=lot.line)
        used = (out.get("usage") or {}).get("measured")
        not_known = bool(out.get("notKnown")) and now["paid"]
        if out.get("ok") or used or out.get("costCents") is not None or not_known:
            row = {"cap_id": work.job, "provider": now["service"], "model": now["model"], "kind": "llm", "usage": out.get("usage"),
                   "cost_cents": out.get("costCents"), "est_cents": about, "not_known": not_known,
                   "prices": {now["service"]: plan.price or {}}}
    finally:
        kept = spend.settle(hold, **row)
    if kept:
        lot.cents += kept.get("cents") or 0
        lot.guess = lot.guess or bool(kept.get("centsAreEstimate"))
    if out.get("ended"):
        lot.trouble, lot.paid_for = out["error"], bool(out.get("notKnown"))
        return False, True
    if not out.get("ok"):
        lot.trouble = out.get("error") or "The model did not answer."
        # An answer that was thrown away was still an answer: the next question may go well.
        # So may one of those that stand alone, where the service only stumbled.
        return False, not (work.alone or (out.get("usage") or {}).get("measured"))
    said = read(out["text"], form, loose=work.alone)
    if said is None or out.get("cut"):
        lot.trouble = "An answer was not in the form that was asked for, so it was thrown away."
        return False, False
    if work.alone:
        # Written down before the next one goes, so nothing of it waits here for a page.
        try:
            asked.keep(q["about"], connectors.without_keys(said), {k: now.get(k) for k in ("service", "label", "model", "name", "away") if now.get(k)})
        except OSError as err:
            lot.trouble = f"The answer could not be written down ({err.strerror or type(err).__name__}), so the rest was not asked."
            return False, True
        with _lock:
            lot.answers.append(None)
            lot.gone = len(lot.answers)
        return True, False
    with _lock:
        lot.answers.append({"about": q["about"], "part": q["part"] + 1, "said": connectors.without_keys(said),
                            "cents": (kept or {}).get("cents"), "guess": bool((kept or {}).get("centsAreEstimate"))})
    return True, False


# --------------------------------------------------------------------------
# reading an answer
# --------------------------------------------------------------------------

MOST_LOOSE, MOST_ROWS, MOST_WORDS = 60_000, 40, 1500      # letters of an answer, rows of a list, letters of one text


def read(text: str, form: dict, loose: bool = False):
    """The answer, if it has the form that was asked for, else None. A small
    model puts a fence of three marks around it, and that is taken off.
    `loose`: a row that does not fit is left out, and not the whole answer."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0]
    if len(text) > (MOST_LOOSE if loose else 400_000):
        return None
    try:
        got = json.loads(text)
    except (ValueError, RecursionError):
        return None
    if loose:
        got = trimmed(got, form)
    return got if fits(got, form) else None


def trimmed(value, form: dict):
    """Of a value only what the form knows, and of a list only the rows that fit. What a row lacks it still lacks."""
    kind = form["type"]
    if kind == "object" and isinstance(value, dict):
        empty = {"array": [], "boolean": False}
        # Which rule it mends: 0 for none, and a small model leaves it out.
        if "better_than" in form["properties"] and type(value.get("better_than")) is not int:
            value = {**value, "better_than": 0}
        return {k: trimmed(value[k], f) if k in value else empty[f["type"]] for k, f in form["properties"].items() if k in value or f["type"] in empty}
    if kind == "array" and isinstance(value, list):
        return [v for v in (trimmed(v, form["items"]) for v in value[:MOST_ROWS]) if fits(v, form["items"])]
    if kind == "string" and isinstance(value, list) and all(isinstance(v, str) for v in value):
        value = ", ".join(value)
    if kind == "string" and type(value) in (int, float, bool):
        return json.dumps(value)
    return value[:MOST_WORDS] if kind == "string" and isinstance(value, str) else value


def fits(value, form: dict) -> bool:
    """Is a value in this form? Only what FORMS above is made of."""
    kind = form["type"]
    if kind == "object":
        return isinstance(value, dict) and set(value) == set(form["properties"]) and all(fits(value[k], f) for k, f in form["properties"].items())
    if kind == "array":
        return isinstance(value, list) and all(fits(v, form["items"]) for v in value)
    if kind == "integer":
        return type(value) is int
    if kind == "boolean":
        return type(value) is bool
    return isinstance(value, str) and ("enum" not in form or value in form["enum"])
