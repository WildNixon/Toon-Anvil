"""Every feature of the app, and the wiring behind each: python tools/features.py

docs/features.json is the list, kept by hand: what a feature is called, whom it is
for, on which screens it is used and which parts of the page make it. This file
joins that list to what tools/wiring.py reads out of the code, and writes
docs/FEATURES.html. With --check it writes nothing and says what does not join:

  a part that is not there, or that no screen of the feature leads to
  a part of the page, a door of the server, a kind of record, a job for a model
  or a wire between the DM and a player that belongs to no feature
  a feature that nobody walks to: neither `ways`, nor what it `needs` first and
  the test that plays it (`by`)

tests/test_features.py holds the app to that, and tests/test_features_use.py goes
to each feature in a browser, by the `ways` that stand in the list: the table it
begins at, the screen, what is pressed, and what is there then ("=" before words
that are read, and nothing before something that can be pressed).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import wiring

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / "docs" / "features.json"
TEMPLATE = Path(__file__).with_name("features_page.html")
PAGE = ROOT / "docs" / "FEATURES.html"
OWN = ("modes/", "homebrew/", "ui/")            # parts of the page a person sees: each belongs to a feature
# From app.js only what saves: the rest of it is the frame, and leads everywhere.
SAVES = {"saveCharacter", "adjustHp", "saveWorked"}
STEPS = 3


def listed(given: dict) -> list[dict]:
    return [{**f, "area": a["name"]} for a in given["areas"] for f in a["features"]]


def spots(front, feature: dict) -> tuple[list[tuple[str, str]], list[str]]:
    """The statements a feature is made of, and what of its list is not there."""
    out, gone = [], []
    for said in feature["from"]:
        file, _, name = said.partition(":")
        f = front.files.get(file)
        if not f or (name and name not in f.parts):
            gone.append(said)
        else:
            out += [(file, name)] if name else [(file, x) for x in f.parts]
    return out, gone


def behind(front, starts: list[tuple[str, str]]) -> set[tuple[str, str]]:
    """What a feature uses: its own parts and the rules under them, and not the
    other features that a name in them leads to. STEPS away at the most: further
    off, one word that means two things leads through half the app."""
    own = {f for f, _ in starts}
    seen, now = set(), set(starts)
    for _ in range(STEPS + 1):
        now = {at for at in now - seen if at in front.uses and (at in starts or at[0] in own or not at[0].startswith(OWN))
               and (at[0] != "app.js" or at in starts or at[1] in SAVES)}
        seen |= now
        now = {x for at in now if at[0] != "app.js" or at in starts for x in front.uses[at]}
    return seen


def joined(given: dict, front, got: dict) -> tuple[list[dict], list[str]]:
    """Each feature with its wiring, and what does not join."""
    wrong: list[str] = []
    screens = {s["id"]: s for s in got["screens"]}
    frame = front.from_([("app.js", x) for x in front.files["app.js"].parts if x != "MODES"], frame=True)
    reach = {i: front.from_([(s["file"], x) for x in ("", *front.files[s["file"]].exports)]) for i, s in screens.items()}
    reach["tv"] = front.from_([("tv.js", x) for x in front.files["tv.js"].parts])
    features, ids = [], set()
    owned: set[str] = set()
    used = {"doors": set(), "kinds": set(), "jobs": set()}
    for f in listed(given):
        say = lambda why, f=f: wrong.append(f"{f['name']}: {why}")
        if f["id"] in ids:
            say("its id is there twice")
        ids.add(f["id"])
        starts, gone = spots(front, f)
        for x in gone:
            say(f"there is no {x}")
        owned |= {x.partition(":")[0] for x in f["from"]}
        at = [a.split("/")[0] for a in f["at"]]
        for a in at:
            if a not in reach:
                say(f"there is no screen {a}")
            elif not any(x in reach[a] or (x in frame and a in f.get("around", ())) for x in starts):
                say(f"the screen {a} does not lead to it")
            elif a in screens and screens[a]["seat"] not in ("both", f["who"]) and f["who"] != "both":
                say(f"{a} is not a screen of the {f['who']}")
        if not f.get("ways") and not (f.get("needs") and f.get("by")):
            say("nobody walks to it")
        file, _, name = f.get("by", "").partition(":")
        if file and not ((ROOT / "tests" / file).is_file() and f"def {name}(" in (ROOT / "tests" / file).read_text(encoding="utf-8")):
            say(f"there is no test {f['by']}")
        there = frame.union(*(reach[a] for a in at if a in reach))
        for x in f["from"]:
            file, _, name = x.partition(":")
            if x not in gone and not any(n[0] == file and (not name or n[1] == name) for n in there):
                say(f"no screen of it leads to {x}")
        doors, kinds, writes, jobs = set(), set(), set(), set()
        for file, name in behind(front, starts):
            d, r, w, j = front.calls(file, name)
            doors |= d & set(got["doors"])
            kinds |= r | w
            writes |= w
            jobs |= j
        doors |= set(f.get("doors", []))
        for d in set(f.get("doors", [])) - set(got["doors"]):
            say(f"the server has no {d}")
        used["doors"] |= doors
        used["kinds"] |= kinds
        used["jobs"] |= jobs
        mods = sorted({m for d in doors if d in got["doors"] for m in got["doors"][d]["modules"]})
        features.append({**f, "doors": sorted(doors), "kinds": sorted(kinds), "writes": sorted(writes), "jobs": sorted(jobs), "modules": mods, "links": []})
    under = given["underneath"]
    for f in sorted(front.files):
        if f.startswith(OWN) and f not in owned and f not in under:
            wrong.append(f"app/{f} belongs to no feature")
    for f in under:
        if f not in front.files and f not in got["doors"] and f not in got["kinds"] and f not in got["jobs"]:
            wrong.append(f"{f} stands under `underneath` and is not there any more")
        elif f in owned:
            wrong.append(f"{f} stands under `underneath` and belongs to a feature")
    for sort, all_, words in (("doors", got["doors"], "the door {}"), ("kinds", got["kinds"], "the kind of record {}"),
                              ("jobs", [j for j, v in got["jobs"].items() if v["status"] == "built"], "the job {}")):
        wrong += [f"{words.format(x)} belongs to no feature" for x in sorted(set(all_) - used[sort] - set(under))]
    # A wire between the two sides belongs to whoever has one of its ends, the nearest first.
    for x in got["links"]:
        ends = {x["from"], x["to"]}
        mine = [f for f in features if ends & set(f["from"])] or [f for f in features if {e.partition(":")[0] for e in ends} & set(f["from"])]
        if not mine:
            mine = [f for f in features if x["what"] in f.get("wires", [])]
        if not mine:
            wrong.append(f"the wire \"{x['what']}\" belongs to no feature")
        for f in mine:
            f["links"].append({k: x[k] for k in ("side", "what", "shows", "via")})
    wrong += [f"what was found: there is no feature {x['feature']}" for x in given["found"] if x["feature"] not in ids]
    return features, wrong


def read() -> dict:
    got = wiring.read()
    given = json.loads(LIST.read_text(encoding="utf-8"))
    features, wrong = joined(given, wiring.Front(), got)
    return {"given": given, "got": got, "features": features, "wrong": wrong}


def walked(features: list[dict]) -> str:
    ways = [w for f in features for w in f.get("ways", [])]
    there = sum(1 for f in features if f.get("ways"))
    return (f"{there} of the {len(features)} features are walked to in a real browser, by {len(ways)} ways: the DM at 1366 by 680, a player on a phone 360 wide. "
            f"What a way ends at is not there before the last press, and then it is: a button that can be pressed, or words on the page. The other {len(features) - there} need something to happen first, and a test plays that.")


def page(all_: dict) -> str:
    """docs/FEATURES.html. No line numbers in it, so it changes when a connection does."""
    got = all_["got"]
    for f in all_["features"]:
        f["keeps"] = sorted({f"data/{k}/" for k in f["kinds"]} | {k for d in f["doors"] for k in got["doors"][d]["keeps"]})
    keep = ("id", "area", "name", "who", "what", "at", "from", "doors", "kinds", "writes", "jobs", "modules", "keeps", "links", "ways", "needs", "by")
    data = {"version": got["version"], "areas": [a["name"] for a in all_["given"]["areas"]], "features": [{k: f[k] for k in keep if k in f} for f in all_["features"]],
            "found": all_["given"]["found"], "walked": walked(all_["features"]), "screens": {s["id"]: s["label"] for s in got["screens"]} | {"tv": "Big screen"},
            "jobs": {j: v["title"] for j, v in got["jobs"].items()}}
    said = json.dumps(data, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")
    return TEMPLATE.read_text(encoding="utf-8").replace("/*DATA*/null", said)


def main() -> int:
    all_ = read()
    for x in all_["wrong"]:
        print(f"not joined: {x}")
    print(f"{len(all_['features'])} features in {len(all_['given']['areas'])} parts, {len(all_['wrong'])} not joined")
    if "--check" in sys.argv:
        return 1 if all_["wrong"] or PAGE.read_text(encoding="utf-8") != page(all_) else 0
    PAGE.write_bytes(page(all_).encode("utf-8"))
    print(f"Written: {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
