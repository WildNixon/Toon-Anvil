"""The wiring of the whole app, read out of the code: python tools/wiring.py

From a screen, to the parts of the page it is built from, to the server's doors
those knock on, to the modules behind a door and the files they keep. It writes
docs/WIRING.html. With --check it writes nothing and says what is not joined up,
and tests/test_wiring.py holds the app to that.

It reads, and never runs, the code. A function counts as used by a screen when a
name leads there from the screen's own file. So a name put together while the app
runs is not seen, and what is listed as loose is for a person to look at.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
PLAN = ROOT / "docs" / "wiring-planned.json"
SIDES = ROOT / "docs" / "wiring-sides.json"
TEMPLATE = Path(__file__).with_name("wiring_page.html")
PAGE = ROOT / "docs" / "WIRING.html"
SKIP = ("sim/",)                                # the gyms: they drive the app, and are no part of it
NAME = r"[A-Za-z_$][\w$]*"

# What each server module keeps, by hand: a file name is put together as it goes.
KEEPS = {
    "table": ["data/table.json", "data/profiles/"], "connectors": ["secrets.json"], "castboard": ["data/cast.json"], "spend": ["data/spend.jsonl"],
    "adding": ["data/copies/", "library/extracted/"], "shelf": ["library/"], "giving": ["data/characters/", "data/chests/"], "trading": ["data/trades/", "data/characters/"],
    "soundpack": ["data/sounds/"], "voicelines": ["data/lines/"], "asked": ["data/asked.json"], "overnight": ["data/overnight.json"], "handin": ["data/handins/"],
    "make_pdf": [], "session": [], "shape": [], "studio": ["data/studio/"], "together": [], "extras": [], "pdf_book": ["library/extracted/"], "pdf_guard": [], "world_history": [], "realm_facts": [], "split_pdf": ["library/extracted/"],
}
# Doors that keep a file of their own, without a module.
FILES = {"/api/events": ["data/events.jsonl"], "/api/events/restore": ["data/events.jsonl"], "/api/copies": ["data/copies/"], "/api/copies/restore": ["data/copies/"],
         "/api/appgym": ["data/appgym.jsonl"], "/api/sim": ["data/sim/"], "/api/vectors": ["library/_vectors.json"], "/api/pdf": ["data/sheets/"],
         "/api/samples": ["samples/"], "/api/examples": ["examples/"], "/api/library": ["library/"], "/api/drop": ["inbox/"]}


# --------------------------------------------------------------------------
# the page's code
# --------------------------------------------------------------------------

def blank(src: str) -> tuple[str, str]:
    """(without comments, and without the insides of strings too), each as long as `src`.
    What stands in a `${...}` is code and stays."""
    code, bare = list(src), list(src)
    i, n, stack, last = 0, len(src), [], ""

    def wipe(a, b, comment=False):
        for k in range(a, min(b, n)):
            if src[k] != "\n":
                bare[k] = " "
                if comment:
                    code[k] = " "

    def template(k):
        while k < n and src[k] != "`":
            if src[k] == "\\":
                wipe(k, k + 2)
                k += 2
            elif src.startswith("${", k):
                stack.append("$")
                return k + 2
            else:
                wipe(k, k + 1)
                k += 1
        return k + 1

    while i < n:
        c = src[i]
        if src.startswith("//", i) or src.startswith("/*", i):
            end = src.find("\n", i) if src[i + 1] == "/" else src.find("*/", i) + 2
            end = n if end < 2 else end
            wipe(i, end, comment=True)
            i = end
            continue
        if c in "'\"":
            k = i + 1
            while k < n and src[k] != c and src[k] != "\n":
                k += 2 if src[k] == "\\" else 1
            wipe(i + 1, k)
            i, last = k + 1, c
            continue
        if c == "`":
            i, last = template(i + 1), "`"
            continue
        if c == "/" and (not last or last in "(,=:[!&|?{};+->\n" or re.search(r"\b(return|typeof|case)\s*$", src[max(0, i - 8):i])):
            k, inside = i + 1, False
            while k < n and src[k] != "\n" and (inside or src[k] != "/"):
                inside = src[k] == "[" or (inside and src[k] != "]")
                k += 2 if src[k] == "\\" else 1
            wipe(i + 1, k)
            i, last = k + 1, "/"
            continue
        if c == "{":
            stack.append("{")
        elif c == "}" and stack and stack.pop() == "$":
            i, last = template(i + 1), "`"
            continue
        if not c.isspace():
            last = c
        i += 1
    return "".join(code), "".join(bare)


def pieces(bare: str) -> list[tuple[int, int]]:
    """Where each statement of a file begins and ends."""
    cuts, depth, at = [], 0, 0
    for line in bare.splitlines(keepends=True):
        if depth == 0 and re.match(r"[A-Za-z_$(\[]", line):
            cuts.append(at)
        depth += sum(line.count(x) for x in "({[") - sum(line.count(x) for x in ")}]")
        at += len(line)
    return list(zip(cuts, [*cuts[1:], len(bare)]))


def names_in(braces: str) -> list[tuple[str, str]]:
    """`a, b as c` as [(a, a), (b, c)]."""
    out = []
    for x in braces.split(","):
        w = re.split(r"\s+as\s+", x.strip())
        if re.fullmatch(NAME, w[0] or ""):
            out.append((w[0], w[-1]))
    return out


def told_names(head: str) -> list[str]:
    """The names a statement gives."""
    m = re.match(rf"(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function\s*\*?|class)\s+({NAME})", head)
    if m:
        return [m[1]]
    m = re.match(r"(?:export\s+)?(?:const|let|var)\s+", head)
    if not m:
        return []
    rest = head[m.end():]
    if rest[:1] in "{[":
        inner = rest[1:re.search(r"[}\]]\s*=", rest).start()] if re.search(r"[}\]]\s*=", rest) else ""
        return re.findall(rf"({NAME})\s*(?=,|$|=)", inner)
    # `let a = 1, b;` on one line, and `const x =`.
    return [m[1]] + re.findall(rf",\s*({NAME})\s*(?==|,|;)", rest.split("\n")[0]) if (m := re.match(rf"({NAME})", rest)) else []


class File:
    def __init__(self, path: Path):
        self.id = path.relative_to(APP).as_posix()
        self.src = path.read_text(encoding="utf-8")
        self.code, self.bare = blank(self.src)
        self.parts: dict[str, list[tuple[int, int]]] = {}     # name -> its statements; "" is what runs at once
        self.exports: set[str] = set()
        self.taken: dict[str, tuple[str, str]] = {}           # name here -> (file, name there), "*" for the whole
        self.passes: list[tuple[str, str, str]] = []          # export { a as b } from
        self.beside_me: set[str] = set()                      # import './x.js': it only runs, and gives no name
        # Files it fetches when it needs them. Who keeps one asks it as `fx.name`.
        self.later = {self.beside(x) for x in re.findall(r"\bimport\(\s*['\"]([^'\"]+)['\"]", self.code)}
        for a, b in pieces(self.bare):
            code, bare = self.code[a:b], self.bare[a:b]
            m = re.match(r"\s*(import|export)\s+(.*?)\s*from\s*['\"]([^'\"]+)['\"]", code, re.S)
            if m and not re.match(r"export\s+(const|let|function|async|class|default)", code):
                self._joined(m[1], m[2], self.beside(m[3]))
                continue
            m = re.match(r"import\s*['\"]([^'\"]+)['\"]", code)
            if m:
                self.parts.setdefault("", []).append((a, b))
                self.beside_me.add(self.beside(m[1]))
                continue
            if re.match(r"export\s+default\b", bare) and not told_names(bare):
                self.parts.setdefault("default", []).append((a, b))
                self.exports.add("default")
                continue
            m = re.match(r"export\s*\{(.*?)\}", bare, re.S)
            if m:
                self.exports |= {there for _here, there in names_in(m[1])}
                continue
            names = told_names(bare)
            for name in names or [""]:
                self.parts.setdefault(name, []).append((a, b))
            if bare.startswith("export"):
                self.exports |= set(names)

    def beside(self, spec: str) -> str:
        return ((APP / self.id).parent / spec).resolve().relative_to(APP.resolve()).as_posix() if spec.startswith(".") else spec

    def _joined(self, how, what, there):
        star = re.search(rf"\*\s*(?:as\s+({NAME}))?", what)
        braces = re.search(r"\{(.*)\}", what, re.S)
        if how == "import":
            alone = re.match(rf"({NAME})\s*(?:,|$)", what)
            if alone:                                         # import NUMBERS from
                self.taken[alone[1]] = (there, "default")
            if star:
                self.taken[star[1]] = (there, "*")
            for a, b in names_in(braces[1]) if braces else []:
                self.taken[b] = (there, a)
        elif star:
            self.passes.append((there, "*", "*"))
        else:
            for a, b in names_in(braces[1]) if braces else []:
                self.exports.add(b)
                self.passes.append((there, a, b))


class Front:
    """Every statement of the page's code, and which others it names."""

    def __init__(self):
        paths = sorted(p for p in APP.rglob("*.js"))
        self.files = {f.id: f for f in map(File, paths)}
        app = self.files["app.js"]
        self.modes = set(re.findall(r"import\('\./(modes/[^']+)'\)", app.code[slice(*app.parts["MODES"][0])]))
        # db.give() is a knock at /api/give: each function of the store that has one door of its own.
        self.asks: dict[str, str] = {}
        told = re.split(r"^  (?:async )?(\w+)\((?=.*\{)", self.files["core/db.js"].code, flags=re.M)
        for name, body in zip(told[1::2], told[2::2]):
            one = set(re.findall(r"/api/[a-z][a-z/-]*", body))
            if len(one) == 1:
                self.asks[name] = one.pop()
        self.asks = {n: d for n, d in self.asks.items() if n != "init" and d.split("/")[2] not in KINDS}
        self.uses: dict[tuple[str, str], set[tuple[str, str]]] = {}
        for f in self.files.values():
            for name, where in f.parts.items():
                self.uses[(f.id, name)] = self._named(f, name, where)

    @lru_cache(maxsize=None)                     # noqa: B019
    def real(self, file: str, name: str, seen=()) -> tuple[str, str] | None:
        """Where a name that `file` hands out is written."""
        f = self.files.get(file)
        if not f or (file, name) in seen:
            return None
        if name in f.parts:
            return file, name
        if name in f.taken and f.taken[name][1] != "*":
            return self.real(*f.taken[name], (*seen, (file, name)))
        for there, a, b in f.passes:
            if b == name or b == "*":
                got = self.real(there, name if b == "*" else a, (*seen, (file, name)))
                if got:
                    return got
        return None

    def _named(self, f: File, name, where) -> set:
        out = set()
        for a, b in where:
            bare, code = f.bare[a:b], f.code[a:b]
            words = set(re.findall(NAME, bare))
            for m in re.finditer(rf"(?<![\w$])(\.\.\.)?({NAME})", bare):
                w, before = m[2], bare[:m.start()].rstrip()[-1:]
                if before == "." and not m[1]:
                    out |= {x for x in (self.real(there, w) for there in (f.later if f.id != "app.js" else f.later - self.modes) if there in self.files and w in self.files[there].exports) if x}
                    continue
                if w in f.taken:
                    there, what = f.taken[w]
                    if what == "*":
                        prop = re.match(rf"\s*\??\.\s*({NAME})", bare[m.end():])
                        got = [self.real(there, prop[1])] if prop else [self.real(there, x) for x in self.files[there].exports] if there in self.files else []
                    else:
                        got = [self.real(there, what)]
                    out |= {x for x in got if x}
                elif w in f.parts and w != name:
                    out.add((f.id, w))
            for spec in re.findall(r"new URL\(\s*['\"]([^'\"]+\.js)['\"]", code):       # a sound worklet
                if f.beside(spec) in self.files:
                    out.add((f.beside(spec), ""))
            for spec in re.findall(r"\bimport\(\s*['\"]([^'\"]+)['\"]", code):
                there = self.files.get(f.beside(spec))
                if there:
                    said = there.exports & words
                    out |= {x for x in (self.real(there.id, y) for y in (said or there.exports)) if x} | {(there.id, "")}
        return out

    def from_(self, starts, frame=False) -> set:
        seen, todo = set(), [s for s in starts if s in self.uses]
        while todo:
            at = todo.pop()
            if at in seen:
                continue
            seen.add(at)
            # The frame stands around every screen, and the list of all of them is in it.
            if at[0] == "app.js" and (not frame or at[1] == "MODES"):
                continue
            todo += [x for x in self.uses[at] if x in self.uses]
            if (at[0], "") in self.uses:         # what a file does as it loads
                todo.append((at[0], ""))
            for there in self.files[at[0]].beside_me & self.files.keys():
                todo += [x for x in [(there, "")] if x in self.uses]
        return seen

    @lru_cache(maxsize=None)                     # noqa: B019 - one of these is made in a run
    def calls(self, file: str, name: str):
        """({door}, {kind read}, {kind written}, {job}) said in a statement itself."""
        f = self.files[file]
        code = "\n".join(f.code[a:b] for a, b in f.parts[name])
        doors = {d.rstrip("/") for d in re.findall(r"/api/[a-z][a-z/-]*", code)}
        doors = {d for d in doors if d.split("/")[2] not in KINDS}
        reads = {k for k in re.findall(r"'([a-z-]+)'", code) if k in KINDS}
        if len(reads) > len(KINDS) - 3:          # the list of all kinds is not a use of one
            reads = set()
        writes = set(re.findall(r"\b(?:put|add|remove|changeRecord|putNew|write|del)\(\s*'([a-z-]+)'", code)) & KINDS
        for table in re.findall(rf"\bput\(({NAME})\[", code):      # db.put(STORE[kind], ...)
            for a, b in f.parts.get(table, []):
                writes |= {k for k in re.findall(r"'([a-z-]+)'", f.code[a:b]) if k in KINDS}
        doors |= {self.asks[x] for x in re.findall(r"\bdb\.(\w+)\(", code) if x in self.asks}
        if re.search(r"/api/events\b|\bappendEvent\b", code):
            doors.add("/api/events")
        # `/api/copies${path}`, and "/restore" somewhere else in the file.
        for d in re.findall(r"(/api/[a-z][a-z/-]*)\$\{", code):
            doors |= {d + tail for tail in re.findall(r"['\"`](/[a-z]+)['\"`]", f.code) if d + tail in DOORS}
        jobs = {j for j in JOBS if re.search(rf"'{j}'", code)}
        return doors, reads, writes, jobs


# Files that only say what a line of the Story means. Who writes one is elsewhere.
SPEAKS = {"core/events.js", "core/transfer.js", "core/recap.js", "core/timeline.js", "core/tablerules.js", "modes/chronicle/marks.js"}


def lines_nobody_writes(front) -> list[str]:
    said = front.files["core/events.js"]
    names = re.findall(r"^  (\w+):\s*\{", "".join(said.src[a:b] for a, b in said.parts["EVENT_TYPES"]), re.M)
    code = "\n".join(f.code for f in front.files.values() if f.id not in SPEAKS and not f.id.startswith(SKIP))
    return [n for n in names if not re.search(rf"['\"]{n}['\"]", code)]


# --------------------------------------------------------------------------
# the two sides of the table
# --------------------------------------------------------------------------

OTHER = {"player": ("dm",), "dm": ("player",), "both": ("player", "dm")}


def ears(front, nodes) -> set[str]:
    """The kinds of news that is listened for in these statements."""
    out = set()
    for file, name in nodes:
        f = front.files[file]
        code = "\n".join(f.code[a:b] for a, b in f.parts[name])
        for said in re.findall(r"\.subscribe\(\s*(\[[^\]]*\]|[A-Z_]+)", code):
            if not said.startswith("["):
                there = front.real(file, said) or front.real(*f.taken.get(said, (file, said)))
                said = "".join(front.files[there[0]].code[a:b] for a, b in front.files[there[0]].parts[there[1]]) if there else ""
            out |= set(re.findall(r"'([a-z-]+)'", said))
    return out


def not_joined(front, reach: dict[str, set], links: list[dict]) -> list[str]:
    """What in docs/wiring-sides.json is not so in the code."""
    out = []
    heard = {side: ears(front, nodes) for side, nodes in reach.items()}
    for x in links:
        say = lambda why: out.append(f"{x['what']}: {why}")
        for end, word, sides in (("from", x["says"], ("player", "dm") if x["side"] == "both" else (x["side"],)), ("to", x["reads"], OTHER[x["side"]])):
            file, name = x[end].split(":")
            at = (file, name)
            if at not in front.uses:
                say(f"there is no {name} in {file}")
                continue
            for side in sides:
                if at not in reach[side]:
                    say(f"no screen of the {side} leads to {x[end]}")
            if word in KINDS or word.startswith("/"):
                which = 0 if word.startswith("/") else 2 if end == "from" else 1
                if not any(word in front.calls(*n)[which] for n in front.from_([at], frame=True)):
                    say(f"{x[end]} never comes to {word}")
            elif not any(re.search(rf"\b{word}\b", front.files[f].code[a:b]) for f, n in {at} | front.uses[at] for a, b in front.files[f].parts.get(n, ())):
                say(f"{x[end]} does not name {word}")
        if x["via"] not in DOORS and x["via"][len("/api/"):] not in KINDS:
            say(f"the server has no {x['via']}")
        if x.get("guard"):
            file, name = x["guard"].split(":")
            if not re.search(rf"^\s*def {name}\(", (ROOT / file).read_text(encoding="utf-8"), re.M):
                say(f"there is no {name} in {file}")
        for side in OTHER[x["side"]]:
            if x["wakes"] not in heard[side]:
                say(f"nobody of the {side} listens for {x['wakes']}")
    return out


def mended(flags: list[dict], loose_: list[dict]) -> list[str]:
    """Flags that are true no longer."""
    has = lambda at: at[1] in (ROOT / at[0]).read_text(encoding="utf-8")
    names = {x["what"] for x in loose_}
    true = lambda f: all(map(has, f.get("while", []))) and not any(map(has, f.get("unless", []))) and f.get("loose") in (None, *names)
    return [f["what"] for f in flags if not true(f)]


KINDS: set[str] = set()
DOORS: set[str] = set()
JOBS: dict[str, dict] = {}


# --------------------------------------------------------------------------
# the server
# --------------------------------------------------------------------------

def words_of(node) -> list[str]:
    return [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def server() -> dict[str, dict]:
    """door -> {how, line, modules}. A door is an `if` over the path in serve.py."""
    tree = ast.parse((ROOT / "serve.py").read_text(encoding="utf-8"))
    handler = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Handler")
    methods = {n.name: n for n in handler.body if isinstance(n, ast.FunctionDef)}
    top = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    mods = {p.stem for p in (ROOT / "tools").glob("*.py")}
    # A module that serve.py takes in at its top is named in a door by its name alone.
    above = {x.asname or x.name: x.name for n in tree.body if isinstance(n, ast.Import) for x in n.names if x.name in mods}

    def behind(node, seen) -> set[str]:
        out = set()
        for n in ast.walk(node):
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                out |= {a.name.split(".")[0] for a in n.names} | {(getattr(n, "module", None) or "").split(".")[0]}
            elif isinstance(n, ast.Name) and n.id in above:
                out.add(above[n.id])
            elif isinstance(n, ast.Name) and n.id in top and n.id not in seen:
                seen.add(n.id)
                out |= behind(top[n.id], seen)
            elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self" and n.attr in methods and n.attr not in seen and not n.attr.startswith("do_"):
                seen.add(n.attr)
                out |= behind(methods[n.attr], seen) | ({"table"} if n.attr == "_table" else set())
        return out & mods

    doors: dict[str, dict] = {}

    def add(door, how, node):
        d = doors.setdefault(door, {"how": [], "line": node.lineno, "modules": set()})
        d["how"] = sorted({*d["how"], how})
        d["modules"] |= behind(node, set())

    for how, name in (("POST", "do_POST"), ("GET", "_api_get")):
        for n in ast.walk(methods[name]):
            if not isinstance(n, ast.If):
                continue
            said = words_of(n.test)
            text = ast.unparse(n.test)
            if name == "do_POST":
                for w in said:
                    if w.startswith("/api/") and "WAITING" not in text and "startswith" not in text:
                        # `if path != "/api/events": 404` guards all that comes after it.
                        add(w, how, methods[name] if "!=" in text else n)
                        if "!=" in text:
                            doors[w]["modules"] = {"table"}
                if text.startswith("action =="):
                    add(f"/api/table/{said[0]}", how, n)
                    doors[f"/api/table/{said[0]}"]["modules"].add("table")
            elif re.match(r"(len\(parts\) == \d and )?parts(\[:3\])? ==", text):
                for m in re.findall(r"\['api', ([^\]]+)\]", text):
                    add("/api/" + "/".join(ast.literal_eval(f"[{m}]")), how, n)
    # The doors that spend are one block, told apart by a table of names.
    for n in ast.walk(methods["do_POST"]):
        if isinstance(n, ast.If) and "'/api/llm'" in ast.unparse(n.test):
            for w in sorted({w for w in words_of(n) if re.fullmatch(r"/api/(llm|image|sfx/\w+)", w)}):
                add(w, "POST", n)
    for door, mod in (("/api/give", "giving"), ("/api/trade", "trading"), ("/api/buy", "buying"), ("/api/land", "landing")):
        doors[door]["modules"].add(mod)
    return doors


# --------------------------------------------------------------------------
# all of it
# --------------------------------------------------------------------------

def read() -> dict:
    global KINDS, JOBS, DOORS                    # noqa: PLW0603
    serve = (ROOT / "serve.py").read_text(encoding="utf-8")
    KINDS = set(re.findall(r'"([a-z-]+)"', re.sub(r"#.*", "", re.search(r"^KINDS = \{(.*?)\}", serve, re.S | re.M)[1])))
    cat = json.loads((APP / "data/connector-capabilities.json").read_text(encoding="utf-8"))
    JOBS = {c["id"]: c for c in cat["capabilities"]}
    front, doors = Front(), server()
    DOORS = set(doors)
    table = (ROOT / "tools/table.py").read_text(encoding="utf-8")
    sees = dict(re.findall(r'^    "([a-z-]+)": (\w+),', re.search(r"^PLAYER_SEES[^{]*\{(.*?)^\}", table, re.S | re.M)[1], re.M))
    own = set(re.findall(r'"([a-z-]+)"', re.search(r"^DMS_OWN = \{(.*?)\}", table, re.M)[1]))

    screens = []
    app = front.files["app.js"].code
    listed = app[app.index("MODES = ["):]
    for m in re.finditer(r"\{ id: '([\w-]+)',\s*label: '([^']+)',(.*?)import\('\./(modes/[^']+)'\)\s*(?:;\s*\}\s*)?\}", listed, re.S):
        body = m[3]
        load = re.findall(r"import\('\./(modes/[^']+)'\)", m[0])[-1]
        seat = re.search(r"shell: '(\w+)'", body)
        screens.append({"id": m[1], "label": m[2], "seat": seat[1] if seat else "both", "file": load})

    def summed(nodes):
        got = [set(), set(), set(), set()]
        for file, name in nodes:
            for k, x in enumerate(front.calls(file, name)):
                got[k] |= x
        return [sorted(x) for x in got]

    everything = set()
    reach = {"player": set(), "dm": set()}
    for s in screens:
        nodes = front.from_([(s["file"], x) for x in ("", *front.files[s["file"]].exports)])
        everything |= nodes
        for side in reach:
            if s["seat"] in (side, "both"):
                reach[side] |= nodes
        s["doors"], s["reads"], s["writes"], s["jobs"] = summed(nodes)
        s["files"] = sorted({f for f, _ in nodes})
    # What the frame around every screen does as it starts.
    shell = front.from_([("app.js", x) for x in front.files["app.js"].parts if x != "MODES"], frame=True)
    frame = {"doors": [], "reads": [], "writes": [], "jobs": [], "files": sorted({f for f, _ in shell})}
    frame["doors"], frame["reads"], frame["writes"], frame["jobs"] = summed(shell)
    everything |= shell
    # The big screen is a page of its own, without a seat.
    big = front.from_([("tv.js", x) for x in front.files["tv.js"].parts])
    everything |= big
    tv = {"seat": "tv", **dict(zip(("doors", "reads", "writes", "jobs"), summed(big)))}

    said = {d for f, n in everything for d in front.calls(f, n)[0]} | {d for f in front.files.values() if not f.id.startswith(SKIP) for n in f.parts for d in front.calls(f.id, n)[0]}
    gym = {d for f in front.files.values() if f.id.startswith(SKIP) for n in f.parts for d in front.calls(f.id, n)[0]}
    files = {f.id: {"doors": sorted({d for n in f.parts for d in front.calls(f.id, n)[0]}),
                    "jobs": sorted({d for n in f.parts for d in front.calls(f.id, n)[3]}),
                    "to": sorted({t for t, _ in (x for n in f.parts for x in front.uses[(f.id, n)]) if t != f.id})}
             for f in front.files.values() if not f.id.startswith(SKIP)}
    out = {"version": (ROOT / "VERSION").read_text(encoding="utf-8").strip(), "screens": screens, "frame": frame, "tv": tv, "files": files,
           "doors": {d: {**v, "modules": sorted(v["modules"]), "keeps": sorted({k for m in v["modules"] for k in KEEPS.get(m, [])} | set(FILES.get(d, [])))} for d, v in sorted(doors.items())},
           "kinds": {k: {"players": "never" if k in own else "all of it" if sees.get(k) == "OPEN" else "a part" if k in sees else "?"} for k in sorted(KINDS)},
           "jobs": {j: {"title": c["title"], "status": c["status"], "private": c.get("contentClass") == "user", "by": c["providers"]} for j, c in JOBS.items()},
           "planned": planned()}
    out["engines"] = engines({m for v in out["doors"].values() for m in v["modules"]})
    out["loose"] = loose(out, front, everything, said, gym)
    sides = json.loads(SIDES.read_text(encoding="utf-8"))
    out |= {"links": sides["links"], "flags": sides["flags"], "refused": sides["refused"],
            "unjoined": not_joined(front, {side: nodes | shell for side, nodes in reach.items()}, sides["links"]), "mendedFlags": mended(sides["flags"], out["loose"])}
    return out


def engines(modules) -> dict[str, list[str]]:
    """What stands behind a module of the server and is no module of tools/: module -> [folder/]."""
    out = {}
    for m in sorted(modules):
        tree = ast.parse((ROOT / "tools" / f"{m}.py").read_text(encoding="utf-8"))
        named = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        got = sorted({f"{x.split('.')[0]}/" for x in named if x and x.split(".")[0] != "tools" and (ROOT / x.split(".")[0] / "__init__.py").exists()})
        if got:
            out[m] = got
    return out


def planned() -> list[dict]:
    rows = json.loads(PLAN.read_text(encoding="utf-8"))["planned"] if PLAN.exists() else []
    return [{**r, "here": bool(r.get("file")) and (ROOT / r["file"]).exists()} for r in rows]


def loose(d, front, everything, said, gym) -> list[dict]:
    """What does not lead anywhere, or comes from nowhere."""
    out = []
    add = lambda kind, what, why: out.append({"kind": kind, "what": what, "why": why})
    known = {*d["doors"], "/api/table"}
    for x in sorted((said | gym) - known):
        if any(d.startswith(f"{x}/") for d in known):      # the beginning of a few of them
            continue
        add("no door", x, "The page asks for it and the server has no such door.")
    beside = "\n".join((ROOT / x).read_text(encoding="utf-8") for x in ("run.py", "tools/smoke.py"))
    for x in sorted(set(d["doors"]) - said):
        by = "the gym" if x in gym else "run.py" if x in beside else None
        d["doors"][x]["by"] = by
        if not by:
            add("nobody knocks", x, "No part of the page uses this door.")
    sw = front.files["sw.js"].src
    for f in d["files"]:
        if f not in {x for x, _ in everything} and f not in ("sw.js", "version.js"):
            add("file nobody opens", f"app/{f}", "No screen leads to it.")
        elif f != "sw.js" and f"'./{f}'" not in sw:
            add("not kept offline", f"app/{f}", "The app asks for it and sw.js does not keep it for a table without a network.")
    for k, v in d["kinds"].items():
        if v["players"] == "?":
            add("no rule for players", k, "tools/table.py does not say what a player sees of it.")
        if not any(k in s["reads"] + s["writes"] for s in (*d["screens"], d["frame"])):
            add("kind nobody shows", k, "No screen reads or writes it by name.")
    for j, v in d["jobs"].items():
        used = any(j in x["jobs"] for x in d["files"].values())
        if v["status"] == "built" and not used and not JOBS[j].get("internal"):
            add("job nobody asks for", j, "Settings offers it, and nothing in the app does it.")
        if v["status"] == "planned" and used:
            add("job said to be planned", j, "The app does it already, and the list says it does not.")
    for x in lines_nobody_writes(front):
        add("line nobody writes", x, "The Story has words for it, and nothing in the app or the server writes one.")
    called = {x for k, v in front.uses.items() for x in v if x != k}
    tests = {w for x in front.files.values() if x.id.startswith(SKIP) for w in re.findall(NAME, x.bare)} \
        | {w for x in front.files.values() for w in re.findall(rf"\.({NAME})", x.bare)} | set(re.findall(NAME, "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "tests").glob("*.*")) if p.suffix in (".py", ".mjs", ".js"))))
    for f in front.files.values():
        if f.id.startswith(SKIP) or f.id == "sw.js":
            continue
        for x in sorted(f.exports & set(f.parts)):
            if (f.id, x) not in called and x not in tests and f.id not in {s["file"] for s in d["screens"]}:
                add("function nobody calls", f"app/{f.id}: {x}", "Nothing in the app or its tests names it.")
    return out


def page(got: dict) -> str:
    """docs/WIRING.html. No line numbers and no list of files in it, so it changes
    when a connection does and not with every edit."""
    notes = json.loads(PLAN.read_text(encoding="utf-8"))
    short = lambda x, label: {"label": label, "seat": x.get("seat", "both"), **{k: x[k] for k in ("doors", "reads", "writes", "jobs")}}
    waiting = notes["waiting"]
    data = {"version": got["version"], "screens": [short(x, x["label"]) for x in got["screens"]], "frame": short(got["frame"], "Around every screen"), "tv": short(got["tv"], "Second screen"), "engines": got["engines"],
            "doorList": list(got["doors"]), "doors": {d: {"modules": v["modules"], "own": FILES.get(d, [])} for d, v in got["doors"].items()},
            "keeps": KEEPS, "kinds": got["kinds"], "jobs": {j: {"title": v["title"], "private": v["private"]} for j, v in got["jobs"].items()},
            "planned": got["planned"], "mended": notes["mended"], "refused": got["refused"],
            "links": [{k: x[k] for k in ("topic", "side", "what", "from", "says", "via", "to", "wakes", "shows")} for x in got["links"]],
            "flags": [{k: x[k] for k in ("sort", "what", "where", "why", "fix")} for x in got["flags"]],
            "loose": [{**x, "why": waiting.get(x["what"], x["why"])} for x in got["loose"]]}
    said = json.dumps(data, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")
    return TEMPLATE.read_text(encoding="utf-8").replace("/*DATA*/null", said)


def not_waiting(got: dict) -> list[dict]:
    waiting = json.loads(PLAN.read_text(encoding="utf-8"))["waiting"]
    return [x for x in got["loose"] if x["what"] not in waiting]


def main() -> int:
    got = read()
    for x in got["loose"]:
        print(f"{x['kind']}: {x['what']}. {x['why']}")
    for x in got["unjoined"]:
        print(f"not joined: {x}")
    for x in got["mendedFlags"]:
        print(f"mended, so take it out of {SIDES.name}: {x}")
    print(f"{len(got['screens'])} screens, {len(got['files'])} files, {len(got['doors'])} doors, {len(got['kinds'])} kinds of record, {len(got['loose'])} loose")
    if "--check" in sys.argv:
        return 1 if not_waiting(got) or got["unjoined"] or got["mendedFlags"] or PAGE.read_text(encoding="utf-8") != page(got) else 0
    PAGE.write_bytes(page(got).encode("utf-8"))
    print(f"Written: {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
