# Action plan: faster, safer, and the holes closed

**Status: built, all nine groups,** on 2027-01-02. What came out otherwise than planned:

- **A5** could not be made to happen again. Dropped.
- **D4** is not worth its risk: the fight engine loads after the first screen now, and once for each version.
- **G**: a part at a time everywhere, with "All on one page" for who wants it.
- **H**: the Stage stays and has a button in the Workshop. That was my choice, until the DM says otherwise (question 1).
- **Questions 2 and 3** are built as suggested: any seat, with a question first, and after three evenings.
- **I**: each start of the app's code in node waited 3.3 seconds for a server that was not there. Without that, all files together
  take 6,757 seconds on GitHub's computers, where it was 7,253: 7 in 100 less, and far less in the files that start node often (the
  slowest went from 338 seconds to 75 here). Three parts by measured time in place of two halves: the longest took 37 minutes, and now 20.

The plan as it was written 2027-01-02, against Toon Anvil 3.34.0, after the map of all
features (`docs/FEATURES.html`).

Each point says how it is known:

- **Measured**: timed or counted in a browser against a test server.
- **Reproduced**: made to happen on a test server.
- **Read**: followed through the code, not made to happen.
- **Suspected**: looks possible, not shown. The first step is to show it or drop it.

Sizes: S is under about 50 lines, M a few hundred, L more.

## 1. The order, in one table

| Group | What the table gets | Size |
|---|---|---|
| A | Three wrong results put right | S |
| B | Nobody is locked out of their seat | M |
| C | A copy that holds everything, and a reminder to make one | M |
| D | The app opens faster, on phones above all | M to L |
| E | Nothing is lost when the wifi drops or the server restarts | M |
| F | A new field can not give a secret away | M |
| G | Three very long screens made short | M to L |
| H | The four missing joins on the map | M |
| I | The tests take less time | M |

A to C come first because they go wrong during or after an evening. D is what everybody notices. F to I can wait.

## 2. The groups

### A. Wrong results

| | What happens | Known | Where | What to do | Size |
|---|---|---|---|---|---|
| A1 | A critical hit on a hero at 0 hit points gives one failed death save. The rules give two. A hit from within 5 feet on somebody Unconscious is a critical hit, so this is the usual case | Reproduced | `strikeHero` in `app/modes/dm/runner.js`, called from `fightdesk.js` | Hand the critical hit on as far as the death saves. A tick "critical" for a hit that is typed in | S |
| A2 | After a campaign is deleted, the shops of the others count each sale twice. Stock that is limited reads as sold out until the server restarts | Reproduced | `_campaign_gone` in `serve.py` | Empty `sold` with the other two | S |
| A3 | Setup says "Grant levels from Combat". The button is on the Screen, under "At the table" | Read | `app/modes/dm/setup.js` | The right words, as a link | S |
| A4 | A test server writes to the real `library/` folder. It overwrote a tracked file once during this work; that was put back | Reproduced | `tests/_harness.py`, `/api/vectors` in `serve.py` | Give the test server a library folder of its own, and write that file the safe way | S |
| A5 | While a map was playing, a robot could not press "Big screen" in time. Not explained yet | Suspected | `app/modes/dm/map-room.js` | Look at it by hand, then mend or drop it | S |

### B. Nobody is locked out

| | What happens | Known | What to do | Size |
|---|---|---|---|---|
| B1 | The DM's seat lives in one browser. In another browser on the same computer, or after its storage is cleared, the DM is a player at their own table and no button leads back | Reproduced | On the DM's own computer only: "I am the DM: take my seat back". Everybody else keeps their seat | S to M |
| B2 | A player with a new phone joins as a second person. Their hero is missing from the list, with no word why | Reproduced up to the list, the rest read | Say who holds the hero, and ask the DM for it with one press | M |
| B3 | A player who has gone home stays in the list of who is ready. The DM can not take the seat away | Read | "Free this seat" for the DM. The hero stays | S |

B touches `tools/table.py`, a hard-rule file: somebody who did not write it reviews it. B1 must work from the DM's
own computer and from nowhere else, with a test that tries it from a phone.

### C. Copies

| | What happens | Known | What to do | Size |
|---|---|---|---|---|
| C1 | "Keep a copy of everything" leaves out recordings, spoken lines, studio pictures and fights that were put aside, and does not say so | Read | First say it (S). Then offer them as a second file (M) | S, M |
| C2 | The daily copies hold no Story, and stand on the same disk as the originals | Read | Copy the Story each day too. Remind the DM when the last saved file is some evenings old | S |
| C3 | One damaged record stops the whole backup, just when it is wanted most | Read | "Save without this one", and name it in the file | S |

### D. Faster

Measured on a test server with a small campaign. The slow phone is an emulation: a processor four times slower and
80 ms for each answer. Real phones will differ.

| Measured | Now |
|---|---|
| Phone, first start, good wifi and a fast processor | 0.9 s |
| Slow phone, first start | 4.2 s |
| Slow phone, every later start | 3.6 s |
| The same with files the browser may keep (a trial, outside the repository) | 1.1 s |
| Files asked for at each start | about 217 on a phone, 376 to 394 on the DM's desk |
| DM's desk until it can be used, new campaign | 1.5 s |
| The same with 40,000 lines in the Story | 2.8 to 3.0 s, and 6.4 MB of old lines |

| | What to do | Size |
|---|---|---|
| D1 | Let the browser keep the app's files. Today it asks for each one again at every start, although nothing has changed. Put a mark of the version in the address, so that a changed file is always fetched anew. **This is the largest gain.** The risk is an old file after an update, so a test changes a file and starts again | M |
| D2 | The Story: fetch the newest nights, and older ones when somebody looks. The desk reads all `roll` and `spell_cast` lines today to show a few | M |
| D3 | Ask once. The desk asks up to six times for the same list while it opens (`custom-items`, the last rolls, the spending) and 23 to 27 times for the Story. Share an answer that is already on its way | M |
| D4 | A phone loads the DM's whole fight engine (`runner.js`, the largest script there). Move the few parts a phone needs into a file of their own | M to L |

Order: D1, D3, D2, D4. After each, the table above is measured again. A step that gains nothing is taken out.

### E. Nothing lost

| | What happens | Known | What to do | Size |
|---|---|---|---|---|
| E1 | A roll or a cast made while the phone is offline is tried once, then lost. The phone says so, but the DM never gets it | Read | Keep the line on the phone and send it when the wifi is back. Lines have ids, so a repeat is recognised | M |
| E2 | Started twice by hand, the server could finish an interrupted change twice | Suspected | Take the port first | S |
| E3 | On a computer with a slower clock, open phones might ignore newer heroes until they reload | Suspected | Start from the newest time on the disk | S |

### F. Secrets

No leak was found. But what a player gets of a campaign is made by taking known secrets out, so a new field goes
along by itself (reproduced with an invented field). People and pages already work the other way round. Turn
`redact_campaign` in `tools/table.py` into a list of what may be sent. Before that, add a test that is red for any
field nobody has decided on. Size M, a hard-rule file.

### G. Long screens

| Screen | Now | What to do |
|---|---|---|
| Campaign, on the DM's computer (1366 by 680) | 12 screens high, 178 controls | One part at a time, with the row of parts always in sight |
| Build, on a phone | 9 screens high | One step at a time, as a new hero has it already |
| Settings | 13 on the computer, 9 on a player's phone, 17 on a phone that plays alone | Groups that are shut, and a search box |

Measured with one test campaign. Show a drawing of each before building it.

### H. The missing joins

From the map, in this order: foes of a scene to the test campaign; a house rule to the rule it changes; one reader of
checks in place of two; then the Stage, which draws the fight a second time and which no menu leads to. For the Stage
the question is whether to keep it.

### I. The tests

The full suite takes 42 minutes or more on four cores. Time each file, split the slowest, and share one
browser where files are safe to share it. No test is taken out or made weaker.

## 3. Questions for the DM

1. **The Stage (H):** keep it and give it a way in, or take it out?
2. **A freed seat (B3):** may the DM free any seat at any time, or only one that has been away for a while?
3. **The reminder to save (C2):** after how many evenings? Suggested: three.

## 4. How each group is checked

- Each fault gets a test that is red before the change and green after it.
- `python3 tools/gym.py`, `python3 tools/run_tests.py` and `python3 run.py --check` are green.
- Somebody who did not write the change reviews it. That is a must for `serve.py` and `tools/table.py`.
- `docs/features.json` changes with the app, so the map stays true.

## 5. Looked at and sound

- Two windows that save one record, a full disk, a half-written last line, a laptop that slept.
- Books, preparation, the DM's rules, hidden maps, foes' hit points and the line-up before initiative: no leak found.
- Every control the two robot passes could reach was pressed. The app did not crash.

**Not looked at:** two people as DM at once beyond B1, every cache in the browser, most feats and subclass
features, and real phones.

## 6. Not in this plan

Plans that are already written keep their own place: the rest of the PDF preparation
(`ACTION-PLAN-PDF-PREP.md`), the arena (`ACTION-PLAN-ARENA.md`) and the open points of the mechanics
(`ACTION-PLAN-MECHANICS.md`).
