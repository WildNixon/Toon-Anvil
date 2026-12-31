# The Not yets: every one in the changelog, and a design for each that is open

**Status at 3.15.0.** Built: LOOT-a, LOOT-c, FIGHT-A2, FIGHT-B, BREW-H1, BREW-H1s,
BREW-H2, FIGHT-A1, all the checks, and TALK-B and SAVE-1 after 3.17.0. Built and waiting for people: TALK-C and
TABLE. **Not built: LOOT-b, FIGHT-C1, FIGHT-C2.** Left out by your
decision: TALK-A. The later Not yets of 3.15.0 are not designed here; they are in
`docs/PROPOSAL-UNFINISHED.md`.

Read against the code at `da55e07` (version 3.12.0). What has been built since
says so in its row and in its section; nothing else in this file is built. The drawings are in `docs/NOT-YETS-WIRING.html`: a wiring diagram for
every group, and a flow map of an evening with a strip for each item.

The skill and tool checks (3.13/3.14) have their own design and their own plan,
`docs/ACTION-PLAN-3.13.md`. They are not designed again here. What is still to
do of them is in one table near the end, and this file says wherever an item
below touches the same file or the same shape.

Hard-rule files, which need a reviewer who did not write the change:
`tools/table.py`, `serve.py`, `app/modes/shop/pricing.js`, `app/core/derive.js`.
Of the items below, TALK-B and SAVE-1 change `serve.py`; FIGHT-C1, BREW-H1 and
BREW-H2 change `derive.js`. None changes `tools/table.py` or `pricing.js`.

## Every Not yet in the changelog

Sizes: small is one hand and a day or so; middle is one hand and several files;
large is more than one step.

| Version | The line as written | Open? | Size | Section |
|---|---|---|---|---|
| 3.12.0 | "No table of people has played a talk. The odds are worked out and simulated, and whether it feels right only a table can say." | Open. Code cannot close it. **The kit is built** | small (the kit) | TABLE |
| 3.12.0 | ""Say it another way" asks a model on your own computer for other words. It has not been tried with a real one." | **The code and the trial are built.** The trial is open | small, and a trial by a person | TALK-C |
| 3.12.0 | "The words that come with the app for each kind of person can be looked up by a player who opens its files. What you write yourself cannot." | **Built** after 3.17.0 | middle | TALK-B |
| 3.12.0 | "Composure is left out." | Open, by your own decision D7 | large, if built at all | TALK-A |
| 3.12.0 | "Reloading the DM's screen in the moment after Apply can still leave a hero unhurt: the fight and each sheet are saved one after the other." | **Built** after 3.17.0 | middle | SAVE-1 |
| 3.11.0 | "An unidentified thing cannot be sold in a shop, only handed over or traded." | **Built** after 3.12.0 (3.15.0) | none | LOOT-a |
| 3.11.0 | "The app has no rules for curses. It shows the words you wrote." | Open | middle to large | LOOT-b |
| 3.11.0 | "No table of people has played a night on this version yet." | Open. **The kit is built** | with the kit | TABLE |
| 3.10.0 | "A failed save does not set the condition by itself, and the DM says who stands near a Hobgoblin Captain." | The captain: built (3.15.0). The condition: built, for a player's spell after 3.15.0 | middle; small | FIGHT-A1, FIGHT-A2 |
| 3.10.0 | "A cast made while no fight runs is not kept for a later one." | Built (3.15.0) | small | FIGHT-B |
| 3.10.0 | "Several small stacks of one material are not added together." | **Built** after 3.12.0 (3.15.0) | none | LOOT-c |
| 3.10.0 | "No table of people has played a night on this version yet." | Open. **The kit is built** | with the kit | TABLE |
| 3.7.0 | "A magic weapon spell counts on every weapon of the hero, and the temporary hit points of Heroism are a reminder each turn." | Open, both halves | middle; middle | FIGHT-C1, FIGHT-C2 |
| 3.6.1 | "Species, backgrounds, feats and whole classes of your own are recognised, and cannot be used in Build." | Built, all four | middle; small; large | BREW-H1, BREW-H1s, BREW-H2 |
| 3.6.1 | "An adventure is read into its parts. Its own screen comes with 3.8." | **Done in 3.7.0**, earlier than promised: `CHANGELOG.md:398-400`; `app/modes/dm/adventure.js:26` `openReview`, `:173` `reviewPanel`; `app/core/adventure.js:298`, `:359`; `tests/test_v361_adventure.py` | none | none |

When this was written: fifteen lines, one done, fourteen open. Three of the open ones are the
same point (no table has played it), so there are sixteen things to build or
decide: three for talks, one for saving, three for loot, five for the fight,
three for homebrew, and the kit.

One small thing is left of the adventure line and is designed nowhere: an
adventure's map has no picture, only the words "The map is on page N of the
book." (`app/core/adventure.js:76`).

Every section below has the same parts: what the table gets, the rule, the
shapes, who may see what, the files, the tests, and what is left out. The
sections are the settled designs, with their proofs, drawings and review notes
taken out; the drawings are in the HTML page. Where a section's tests name
its steps by number, the steps are kept in words. "The settled checks design"
is the design the action plan was written from; it is not a file of the
repository, so a line number given for it is for the crew's own copy.

---

## TALK-B. The app's own words for each kind of person

**Built after 3.17.0.** As designed below, but for this: the DM's page keeps the file through `keepDmsFiles()`
in `core/db.js`, a browser that becomes a player's lets go of its copy, and the proof with a service worker is
in `tests/test_scene_screens.py` and not in `tools/gym.py`.

Changelog: 3.12.0. Middle. Changes `serve.py` (hard rule). After the checks' guard hand.

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

### What the table gets

- DM side: nothing to do. The line that already stands under "What they object to" is changed to say
  what is so (below). The talk works as before; with no network it works once this browser has read
  the DM's words as the DM since the last release, which a DM's screen now does when it starts.
- A browser at an open table that is not the DM's (a second window with no seat, the DM's own computer
  included) is told why it cannot open a talk, where today it would simply open one.
- Player side: the phone works as before. Asking the server for the DM's words gets the answer a
  missing file gets.
- Said plainly in the changelog: this closes it for a player who has only the table's address. The
  words are still in every copy of Toon Anvil, so a player who downloads the app can read them there.
  Words the DM writes are not in the app, and the changed line says so.

### The rule

The SRD has no rule for this; it is the house rule "a secret is refused at the server, not hidden on
screen" (`docs/DESIGN.md`, `.foundry/rules.md`). The SRD does say what a player is meant to learn by
play and not by lookup: "You might be able to learn an NPC's goals and then use that information to
influence the NPC." (`srd/playing-the-game.md:716`).

### Shapes

Two files where there is one. No record, no event and no API route is added.

- `app/data/social.json` (everybody): `about`, `v`, `approaches`, `stances`, `tokens`. Exactly these.
- `app/data/social-dm.json` (the DM): `about`, `v`, `tags`, `rumours`, `moves`, `looks`, `closes`,
  `patience`, `deals`, `archetypes`. Everything else, so a part added later is the DM's unless somebody
  moves it. `v` must be the same in both.
- `app/core/db.js`:
  - `readJson(url, what, headers = {})` (`:961`) passes headers on. It already throws with the
    `status` of the answer.
  - `dataFile(name, fallback)` (`:1010`) sends `authHeaders()` for a name in `const DMS =
    ['social-dm.json']`, and for no other. The table token is a header (`db.js:689-692`), so a plain
    fetch carries none; that is why the DM's read has to say who it is. A read that failed is not kept
    (`:1015`), so a browser that sits down as the DM later reads again.
- `app/core/scenes.js`:
  - new `export async function talkWords()` giving `{ ...social.json, ...social-dm.json }`, or null
    when either cannot be read. `rulesOf()` (`:184-188`) calls it.
  - new `export function noWordsWhy()`: `'refused'` when the last read of the DM's file was answered
    404 while a table is open and this browser is not its DM (`session.isOpen() && !session.isDm()`),
    else `'lost'`. The two sentences are constants here, `NO_WORDS` and `NOT_THE_DM`, and `rulesOf()`
    throws the one that fits.
  - new `export function keepTalkWords()`: calls `talkWords()` and drops the answer. Its use is that
    the request passes the service worker, which keeps a good answer (below).
- `app/app.js`, where the seat is set (`:433`, `root.dataset.seat`): when the seat is, or becomes,
  `dm`, call `keepTalkWords()` once for that seat. Nothing is awaited and a failure is silent.
- Readers moved to `talkWords()`: `app/modes/dm/social.js:134` and `:1276` (which then show
  `NOT_THE_DM` or `NO_WORDS` by `noWordsWhy()`), `app/sim/sim.html:350`, and
  **`app/sim/appgym.js:289` `talkParts()`**: today a bare `fetch` with no header. The gym opens a
  table as "Gym DM" in many suites (`appgym.js:7517` to `:10309`), and with one open a bare fetch of
  the DM's file is unseated and gets 404, on which `r.json()` throws. Through `talkWords()` the read
  carries `authHeaders()`: the gym's page holds the DM's token while its table is open, and with no
  table open `_viewer()` is `None` at this computer. The builder checks each caller of `talkParts`
  (`:297`, `:12328-12473`) and `atATalk` (`:12499-12589`) for a table left open by a seat that is not
  the DM's; reading at `da55e07` found the social suite opening none.
- `tools/g5_collect.mjs:65` and the new `tools/cue_trial.mjs` (item C) read both files from disk and
  join them. `sceneside.js:34` stays as it is: it reads `social.json` alone.
- `serve.py`, in `send_head()` (`:2172`), which every GET and HEAD of a file passes:
  - `DM_FILES = (APP / "data" / "social-dm.json",)`
  - `def _dm_file(self, st) -> bool`: is `(st.st_dev, st.st_ino)` that of a file in `DM_FILES`. By
    what the file *is*, not by its name: on a Mac or on Windows the same file answers to other
    spellings (capitals, a dot at the end, a short name), and a list of names would miss one.
    `send_head()` has already asked for `st`, so it costs nothing.
  - When it is one and the reader is not the DM (`self._viewer()` is neither `None` nor of role
    `dm`): `self.send_error(404)`, the answer of a file that is not there.
  - **Where the lines stand:** straight after `st = path.stat()` and the `is_file()` test (`:2191`),
    and **before** the ETag block (`:2193-2203`). That block answers 304 on a matching
    `If-None-Match` before the file is opened. Were the gate below it, a browser that was the DM's and
    is now a player's would ask again with the ETag it holds (`Cache-Control: no-cache`,
    `:2135-2139`), be told 304, and read the DM's words out of its own store with the table online.
- `app/sw.js`: `'./data/social-dm.json'` joins `SHELL` (the house rule for a new file under `app/`,
  and the way the file is kept where the app runs with no table or no `serve.py`). The worker itself
  is not changed. What that line does and does not do is under "Who may see what".
- `tools/gym.py check_offline` (`:345`): see the tests.

### Who may see what

- The DM's file is given when `_viewer()` is `None` or a seated DM. `_viewer()` (`serve.py:1574-1587`)
  is `None` only with **no table open** and the request from this computer (or one person with a
  second device under `--solo-lan`). **With a table open, a request with no good token is unseated,
  from this computer too.** So a player, somebody unseated, a second browser on the DM's own computer,
  a phone still on the wifi after the table closed, and a token that cannot be read all get 404. A
  fault while finding out who asks is a 404 too: fail closed.
- The same holds for HEAD, for a `Range` request, for a request with `If-None-Match`, for a path with
  `..`, `%2e`, a query, capitals, or through `/examples/` and `/samples/`.
- **The service worker's install does not get the DM's file at an open table, on any device.** It
  asks for every file of the shell with `cache.add(new Request(url, { cache: 'no-cache' }))`
  (`app/sw.js:345`), which carries no token. With a table open that is 404 for the DM's browser as for
  a phone's. The worker bears the miss (`:340-352`): three tries, 1.4 seconds of waiting in the
  background, one warning in the console. With no table open, at this computer, install does get it.
- **So the DM's file is kept at the first good read by the DM's page, not at install.** A page's read
  carries the token, passes the worker's network-first branch and is put into the cache on a good
  answer (`sw.js:428-433`). `keepTalkWords()` makes that read when a DM's screen starts, so it does
  not wait for the Social panel to be opened. Each release empties the cache (`sw.js:361-363`); the
  DM's next start with a network fills it again.
- A phone never holds the file: its page never asks for it and the worker's asking is refused.
- What is not closed: a browser that was the DM's and is now a player's still holds the file in the
  worker's cache until the next release (it can no longer get it from the server, also not by a 304).
  And the public repository.

### Files touched

- **`serve.py` (hard rule: a reviewer who did not write it)**: `DM_FILES`, `_dm_file`, four lines in
  `send_head` between the `is_file()` test and the ETag block.
- `app/data/social.json` (cut down), new `app/data/social-dm.json`.
- `app/sw.js` (one line in the shell list, and the cache name at release), `app/index.html` only if
  the preload hints name data files (`tests/test_link.py` decides; at `da55e07` they name modules).
- `app/core/db.js`, `app/core/scenes.js`, `app/app.js`, `app/modes/dm/social.js`, `app/sim/sim.html`,
  `app/sim/appgym.js`, `tools/g5_collect.mjs`, `tools/gym.py`.
- Tests that read the words: `tests/test_social.py:459`, `tests/test_social_engine.py:16, 24`,
  `tests/test_scene_twice.py:33`, `tests/test_scene_screens.py:93`.
- `tools/table.py` is **not** edited. Its comment at `:1936` names the file and stays right.

### Tests

| Name | Shows failing today |
|---|---|
| `test_social.py::test_a_player_is_not_given_the_dms_words` | A player's, an unseated reader's and a bad token's `GET /data/social-dm.json` must be 404, and the DM's 200. Today the file is not there; the same test on `social.json` finds `archetypes` in a player's answer |
| `test_social.py::test_no_spelling_gets_round_it` | The same for HEAD, `Range`, capitals, `%2e%2e`, a trailing dot, a query, `/examples/../app/data/...`. Each must be 404 for a player |
| `test_social.py::test_asking_whether_it_is_still_good_gets_nothing` | The DM reads the file and its `ETag`; a player's GET with that ETag in `If-None-Match` must be 404, not 304, and the DM's own must be 304. Shown red by moving the gate below the ETag block in a scratch copy of `serve.py` |
| `test_social.py::test_this_computer_without_a_seat_is_not_the_dm` | Table open, a request from 127.0.0.1 with no token: 404. Table not open, the same request: 200 |
| `test_social.py::test_what_everybody_gets_holds_no_kind_of_person` | The raw bytes of `GET /data/social.json` hold none of the objections, motivations or pitfalls of the six kinds, and its keys are exactly the five. Today it holds all of them |
| `test_social.py::test_a_closed_table_gives_a_waiting_phone_nothing` | With the table closed, another device gets 404 for the DM's file |
| `test_social_engine.py::test_the_two_files_are_one_set_of_words` | Same `v`, no key in both, and joined they have every part the engine reads |
| `test_scene_screens.py::test_a_phone_asks_for_the_small_file_only` | `sceneside.js` names `social.json` and never `social-dm.json` or `talkWords`; the shell names both |
| `test_scene_screens.py::test_empty_objections_say_whose_words_they_are` | The old line ("so a player could look them up") is gone and the new one of flow step 2 is there. Red today: the old line stands at `modes/dm/social.js:453` |
| `test_scene_screens.py::test_without_a_seat_it_says_who_can_open_a_talk` | Table open, a browser with no seat opens the Social panel: "Only the DM of this table can open a talk. Join as the DM.", and not "Load the app again". Today that browser is given the file and opens a talk |
| `test_scene_screens.py::test_the_gym_reads_the_words_as_the_dm` | `appgym.js` holds no `fetch(` of `social.json` or `social-dm.json`; `talkParts` goes through `talkWords` |
| `tools/gym.py check_offline`, as it is | It asks for every `.json` of the shell from the page with no token (`:391-404`) and reds each that is not ok. It keeps the DM's file in `wanted`. It runs after the gym on the same server, with no table open if every suite closed its own; then `_viewer()` is `None` and the file is given and kept. **That proves the no-table case only.** New first line of the check: ask `/api/table`, and if a table is open say "a table was left open: the offline check needs none" in place of "not served offline: /data/social-dm.json (404)" |
| `tools/gym.py check_offline_dm` (new) | A fresh browser and worker: open a table, sit down as the DM, wait for the start, cut the network, load again, open a talk with empty fields: it opens with the kind's objections. Red without `keepTalkWords()`: install was refused the file and nothing else asked for it |
| `tools/gym.py check_offline_dm`, the player's half | In the same run a seated player's browser, network cut: `caches.match('./data/social-dm.json')` is nothing |
| A leak put in on purpose | Move `archetypes` back into `social.json` in a scratch copy: the third test must go red |

Not measured by any of these: a player who has the app from elsewhere. Said in the changelog.

### Left out on purpose

- Sending the words through `/api/`. The app also runs with no server (the browser's own store, the
  sandbox), and there the file has to be an ordinary one.
- Mixing the order of a kind's objections, or more words for each kind. It makes the lookup longer and
  does not close it.
- Hiding `app/core/social.js`. It is rules, the same for every table, and holds none of a person's
  words.
- Clearing a cache that a DM's browser keeps after it becomes a player's.

---

## TALK-C. "Say it another way", with a real model

**Built, in 3.15.0; the trial itself is open.** An empty answer
is refused in words for every Ollama job (decision 5, the default), the cut mark
shows under the box, and `tools/cue_trial.mjs` is there to run. `serve.py` was not
touched: it already passed the cut mark on. The trial reads TALK-B's DM-only words
when that file is there. Decision 6 stands as proposed: at most 4 faulty of 48.
Nobody has run it with a model yet. An answer with no words that ended for lack of
room keeps its cut mark, says so on the screen, and is counted apart in the trial:
that is what shows whether a model that thinks needs more room than the 120 it gets.

Changelog: 3.12.0. Small to build. The trial needs a person, Ollama and three models. Same builder as TALK-B.

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

### What the table gets

- DM side: the button does what it says with the models people really pull, or says why not. An empty
  answer is a line of plain words, not an empty box. A cut answer says so.
- Player side: nothing. The line is the DM's. It goes only to the Ollama the DM set up: that is this
  computer unless the DM pointed the setting `OLLAMA_URL` at another machine
  (`tools/connectors.py:455-456`). `local_only` holds the provider, not the address.
- Every other job done by Ollama: an empty answer is now "The model sent no words back. Try again, or
  choose another in Settings." where it was an empty result.
- For the project: a page that shows what three real models wrote for every kind of person and every
  reaction, and a changelog line that can be taken off with a date and the models' names beside it.

### The rule

The SRD has none: it is no rule of the game. The house rules that bear on it: the line is built from
how a person feels, so it "can never go to a paid service" (`ACTION-PLAN-3.12.md` section 2), and the
request itself says "No rules, no dice, no numbers" (`social.js:675`).

### Shapes

- `app/core/social.js`, pure, new:
  - `cueAsk(scene, npcId, cue, rules)` -> `{ system, prompt, maxTokens: 120 }`. The words of
    `social.js:673-675`, moved, so the panel and the trial ask the very same thing.
  - `cueKept(text)` -> the words as "Keep" would save them (`social.js:666` and `:679`: trimmed, one
    line, 300 letters, no half letter at the end), or `''`.
  - `cueFaults(text)` -> a list out of `'empty' | 'number' | 'long' | 'thinking' | 'preface' |
    'list'`: nothing left; a digit in it; more than 300 letters before the cut; `<think`; begins "Sure",
    "Here", "Okay" or ends its first clause in a colon; begins with `-`, `*` or `1.`.
- `app/modes/dm/social.js anotherWay()`: uses the three. `r.ok` with `cueKept(r.text) === ''` is
  treated as no answer. With `r.cut`, a line under the box.
- `tools/connectors.py`, Ollama branch (`:1124-1139`): the answer goes through `_told(...)`, as the
  others do, with `cut` handed on. **This changes every job Ollama does**: an empty answer becomes
  `ok: False` with the sentence of `_told()` for recaps, voices and the try in Settings as well. That
  is wanted (an empty recap is no recap), and each of those screens already shows a refusal's words;
  the tests below hold it. The answer also gains `here: True | False`: is the host of `_ollama_base()`
  this computer (`127.0.0.1`, `localhost`, `::1`). Nothing reads it but the trial.
- New `tools/cue_trial.mjs` (the pattern of `tools/g5_collect.mjs`): it reads **both** word files from
  disk, `app/data/social.json` and, once item B has landed, `app/data/social-dm.json`, and joins them
  (`cueAsk()` needs `rules.archetypes[...].name`, which B moves to the DM's file); whichever of B and C
  lands second makes that read right. For each of the 6 kinds and each of the 8 reactions it opens a
  fixed talk with `openScene()`, takes `cueFor()` and `cueAsk()`, sends it to `POST /api/llm` of a
  server running on this computer with `capability: 'social_cue'`, and writes
  `out/cue-trial/<model>.md`: the model, whether the Ollama asked was on this computer (`here`), the
  count of answers, how long the first and the slowest took, the count of each fault, and all 48
  answers beside what was asked. It sends nothing anywhere else. It stops with a plain line when the
  server says no local model is there, and with another when the server answers 401: **"A table is
  open. Close it, then run the trial."** (with a table open `/api/llm` wants the DM's token,
  `serve.py:2986-2995`, and a script has none.)
- No record and no event.

### Who may see what

Nothing changes, and the trial proves one part of it on a real run: with Ollama stopped and a paid key
set, the 48 requests must all be refused (`connectors.py:987-999`, `local_only`), and none may go out.
What `local_only` holds is that the service is Ollama; where that Ollama runs is the DM's setting, and
the trial page says which it was. The trial talk is a made-up one: no person of a real campaign is
read, and `/data/` is not opened. The trial runs with no table open, so it needs no token and is given
none.

### Files touched

`app/core/social.js`, `app/modes/dm/social.js`, `tools/connectors.py`, new `tools/cue_trial.mjs`,
tests. **No hard-rule file.** No new file under `app/`, so the shell list and the preloads stay.
`tools/cue_trial.mjs` is one of the readers of item B's two word files.

### Tests

| Name | Shows failing today |
|---|---|
| `test_v36_keys.py::test_ollama_with_no_words_is_no_answer` | Needs a pretend Ollama, which the file does not have (its `StandIn`, `:138`, answers as the hosted services do): a local port that answers `POST /api/generate` with `{"response": ""}`, with the setting `OLLAMA_URL` pointed at it (`connectors.py:455-456`). Red today: `ok: True` with empty text |
| `test_v36_keys.py::test_no_words_is_no_answer_for_every_ollama_job` | The same pretend Ollama, one request for each capability Ollama may do (taken from the catalogue, not a list in the test): each is `ok: False` with the sentence of `_told()`. Red today for each |
| `test_v36_keys.py::test_ollama_with_words_is_as_before` | A guard: with `{"response": " words "}` the answer for each job is `ok: True`, `text: "words"`, and the usage is in it. Passes today and after; shown red by breaking `_told()`'s good branch in a scratch copy |
| `test_v361_recap.py` and the tests of voices and of the Settings try, run whole | They must stay green; where a screen is tested with an answer of its own, one case with an empty answer shows the screen's words and no empty result |
| `test_v36_keys.py::test_ollama_cut_short_says_so` | Passes today on the server; it is there to hold the mark the panel now reads |
| `test_v36_keys.py::test_the_answer_says_whether_ollama_is_here` | `here` is not in the answer |
| `test_scene_screens.py::test_an_empty_rewording_shows_no_box` (the browser, `/api/llm` answered by the test) | An empty box with "Keep" is drawn |
| `test_scene_screens.py::test_a_cut_rewording_says_it_stopped` | No such line |
| `test_scene_screens.py::test_keep_saves_the_words_and_a_reload_has_them` | Not tested today at all: break `keepReply` in a scratch copy to see it red |
| `test_social_engine.py::test_the_ask_names_no_number_and_no_unsaid_objection` | `cueAsk` does not exist. It holds that the request carries the mood in words and none of the DC, the clocks, Suspicion as a number or an objection not said |
| `test_social_engine.py::test_faults_are_told_apart` | `cueFaults` does not exist |
| `test_social.py::test_the_trial_is_refused_without_a_local_model` | Passes today through `local_only`; it is the guard for the trial tool |
| `test_social.py::test_the_trial_stops_at_an_open_table` | With a table open, `node tools/cue_trial.mjs` against the test's server writes nothing and prints the line about the table. The tool does not exist today |
| The trial itself | Not a test: it needs a real model and a reader |

What none of these measures: whether the words are any good. That is step 3 of the trial.

### Left out on purpose

- A pretend model in the gym that stands for a real one. It would turn the changelog line into a
  claim nobody checked.
- More room for a model that thinks (`num_predict`). First see in the trial whether one fails; then it
  is one number in `connectors.py`.
- A way to stop the request while it is "Writing".
- Sending the line to a paid service, under any tick.
- Judging the words by a second model.

---

## TALK-A. Composure

Changelog: 3.12.0. Large if built. **Recommended: do not build.** It is out by decision D7, and what it was meant to be is written nowhere in the repository. What follows is the smallest design that does not repeat Patience, for the case that you turn D7 round.

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

### What the table gets

- DM side: a tick when preparing a talk, "They can lose their head". With it on, the head of the talk
  shows a third clock, "Composure 3 of 3". Threats and pressing wear it down. At 0 the talk is over at
  once, and the end card proposes how: somebody who is afraid gives in, anybody else throws the party
  out. The DM changes that as any other end.
- Player side: nothing new on the phone, and no change on it when Composure runs out. The DM plays
  it. How the person looks ("Rattled", `looks` in the words) is a cue on the DM's screen; a phone is
  not sent it. The phone goes on showing the talk, and takes moves, until the DM ends it; that is how
  Interest 5 behaves today (`tools/table.py:2095-2103` refuses a move only when the talk is no longer
  live).
- With the tick off, which is how every talk starts, nothing changes: not a number, not a word.

### The rule

The SRD has none. Its whole rule for a talk is one check: "you must make an ability check, which is
affected by the monster's attitude ... The GM chooses the check, which has a default DC equal to 15 or
the monster's Intelligence score, whichever is higher. On a successful check, the monster does as
urged." (`srd/rules-glossary.md:947`). Interest, Patience and Composure are all this project's own.
House choice, with these numbers as a first draft that the simulator has to bear out:

1. Composure starts at 3 (the DM may set 1 to 3).
2. A turn that is a Threaten, or is said Pressing, takes 1. A success by 5 or more takes 2. A Probe
   takes none unless Pressing.
3. At 0 the talk is over. If the person is afraid (Fear 2 or more) the proposed end is one step above
   what Interest says, never above "Yes", and how they think of the party drops by 1. Otherwise the
   proposed end is "A no that costs you".
4. A token takes none. Help takes none.

### Shapes

- Talk record: `composure` (whole number 0 to 3, or absent when the tick is off). Three lists hold
  what a step can change, and it goes into all three:
  - the shape `STEP` in `app/core/scenes.js:53-60` and its twin `_STEP` in `tools/shape.py:53`, which
    allow the field in the talk and in `before`;
  - **the engine's own list `STEP` in `app/core/social.js:33`**, which is what `written()` (`:397-398`)
    copies into `before` and what `takeBack()` (`:483`) puts back. Without this one the field is
    allowed in `before` and never written there, and "Take it back" leaves Composure where it was.
  `soundScene()` reads it with `number(out.composure, 0, 3, null)`.
- `newScene()` leaves it out. The prepare form saves `composure: 3` when the tick is on.
- `app/core/social.js`:
  - `effect(scene, move, result, known, skip)` (`:205`) is where a turn's clock changes are worked
    out. Its answer gains `composure` (0, -1 or -2, held at 0; always 0 when the talk has no
    `composure` or `skip` has `'composure'`). `preview()` (`:250`) gives `effect()` for each result as
    its `on`, so the DM sees it before the roll counts with no change to `preview()` itself.
  - `moved(scene, by)` (`:310`) takes `by.composure` off the talk. `resolve()` (`:331`) has no `on`;
    it returns the talk after the turn, and through `moved()` that talk has the lower `composure`.
    `tokenEffect()` (`:235`) gives `composure: 0` (rule 4).
  - `isOver(scene)` (`:68`) becomes `interest >= 5 || patience <= 0 || scene.composure === 0`.
  - `byHand(scene, change)` (`:417`): `'composure'` joins `HAND` (`:409`) and the whole-number check,
    held 0 to 3, as the other clocks are.
  - `endOf(scene, { how, deal, ... }, rules)` (`:560`) stores `how` and never reads it: `how: 'broke'`
    is taken today and gives the deal by Interest. The change: when `how === 'broke'` and no `deal` is
    handed in, the step is rule 3's, and the speaker's `by` is -1 when they were afraid.
  - New export `lostHead(scene)`: `scene.composure === 0`.
- `app/modes/dm/social.js`: the two places that choose `how`. `:1153` (`startEnd`, `how: 'stopped'`)
  and `:1172` (`how = isOver(scene) ? 'over' : 'stopped'`) become `lostHead(scene) ? 'broke' : ...`.
  Left as it is, a talk that broke would be ended as `'over'` with the deal Interest gives.
- No new event. `social_end` already carries `how`.
- `app/sim/social.js`: `EXTRAS` (`:33`) is the list of parts that can be taken *out* of a talk, and
  Composure is off unless put in, so it does not go there. A case of the simulator gains a start value
  `composure` (absent, or 1 to 3) that it opens its talks with; the page gets a box for it beside the
  other start values. No off switch is added: a case without the value is the off case.

### Who may see what

A phone is sent nothing of Composure. `redact_scene` (`tools/table.py:1968-2012`) builds a new object
out of a list, so the field is dropped without a change there. That is the point of the list, and a
test holds it. A phone is also sent no word that the talk is over by Composure: `redact_scene` sends
`patienceBand`, what was said, what was found, tokens, `heard`, and Interest only where ticked. So at
Composure 0 with Patience 3 a phone still reads "Plenty of patience" until the DM ends the talk. A
band for it would be a change to `redact_scene` (a hard-rule file); it is under "Left out on purpose".

### Files touched

`app/core/social.js`, `app/core/scenes.js`, `tools/shape.py`, `app/modes/dm/social.js`,
`app/sim/social.js`, `app/sim/sim.html`, `docs/foundry/research/3.12-numbers.md`, tests. **No hard-rule
file.** `tools/table.py` is read by a test and not edited.

### Tests

| Name | Shows failing today |
|---|---|
| `test_social_engine.py::test_with_the_tick_off_nothing_moves` | Passes today and must go on passing: the five target numbers with `composure` absent are the same to the last digit. It is the guard, written first |
| `test_social_engine.py::test_a_threat_takes_one_and_a_strong_one_two` | `preview().on.won` has no `composure`, and the talk `resolve()` returns has the `composure` it went in with |
| `test_social_engine.py::test_at_nothing_left_it_is_over` | `isOver()` is false at `composure: 0` |
| `test_social_engine.py::test_the_end_goes_by_fear` | `endOf(how: 'broke')` is taken today and gives the deal Interest gives; the test wants rule 3's (one step up and -1 when afraid, "A no that costs you" when not) |
| `test_social_engine.py::test_take_it_back_gives_composure_back` | After a Threaten and `takeBack()` the talk must have `composure: 3`. Today no such field is put back; with the two shape lists changed and the engine's list forgotten it stays red, which is what it is for |
| `test_scene_twice.py::test_composure_is_read_the_same_twice` | `shape.py` refuses the field and `soundScene()` drops it, in the talk and in `before` |
| `test_social.py::test_a_phone_is_sent_no_composure` | A guard: it passes today and after the build, since `redact_scene` builds from a list. Shown red by a leak put in on purpose: in a scratch copy of `tools/table.py` add `out["composure"] = record.get("composure")` before `return out` |
| `test_scene_screens.py::test_the_head_shows_three_clocks_only_when_ticked` | No tick, no third clock |
| `test_scene_screens.py::test_a_broken_talk_is_ended_as_broke` | The end written by the panel has `how: 'over'` (`modes/dm/social.js:1172`) |
| Simulator band | The odds with a case's `composure` set, written into `3.12-numbers.md`. No number is promised here |

### Left out on purpose

A band of Composure on the phone, and any word to the phone that the talk broke: both are a change to
`redact_scene` in `tools/table.py`, a hard-rule file, for a clock the DM plays. Composure for each
person of a cast of two or three (one clock, the speaker's, as with the others). Composure of a hero.
A switch that takes Composure out in the simulator. Any change to the target table of
`ACTION-PLAN-3.12.md` section 3.

---

## SAVE-1. One press of Apply is one act

**Built after 3.17.0.** As designed below, but for this: what is judged is in `tools/landing.py`, beside
`tools/buying.py`; `do_PUT` is as it was; a 409 says `moved` (the records that changed) or `lost` (the sheets
that cannot be read); the conditions a failed save puts on somebody are in the act too, and so is the spell the save was asked for (`lay`); the screen works from
the heroes it has and is sent the newer ones when they moved. The tests are in `tests/test_landing.py`.

Changelog: 3.12.0. Middle. Changes `serve.py` (hard rule). After the checks are joined; not at the same time as FIGHT-A1 in `runner.js`.

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

### What the table gets

**DM side.** Apply lands on everybody it names, or on nobody. After any reload the screen shows one of two things: the save closed and every hero hurt and in the Story, or the save still open with the answers in it and nobody hurt. There is no third state to mend by hand. On slow wifi it is also quicker: one request in place of one for the fight, one per hero and one per line.

**Player side.** Nothing new to press. The hit points on the phone and the line in the Story arrive together, and never a closed save with the hit points still to come.

### The rule

The SRD has no rule about saving records: **all-or-nothing is a house choice.** What it protects is this rule, which Apply already follows:

> "When you create a damaging effect that forces two or more targets to make saving throws against it at the same time, roll the damage once for all the targets."
> (`srd/playing-the-game.md:1170`, "Damage against Multiple Targets")

> "Many saving throw effects deal half damage (round down) to a target when the target succeeds on the saving throw."
> (same file, line 1174, "Half Damage")

One effect, one moment, for all its targets. A Fireball that burned Kim and, because a page was reloaded, never reached Ann is not a thing the rules have. No number changes in this design: who takes what is still worked out by `settleCall`, `savedParts` and `strikeHero` (`app/core/fight.js:860-936`, `runner.js:770`), which use `derive()` and are not touched.

### Shapes

#### The door: `POST /api/land`

Asked by the DM's screen, once per press:

```
{ "act":   "a-<time>-<random>",          // hand.js newAct(); one id for one press, through every try of it
  "fight": { "record":  { ...the fight after landCall(), "edit": n+1, "by": CLIENT_ID },
             "changed": ["combatants","call","asked","edit","by"],
             "was":     { "combatants": [...], "call": {...}, "asked": [...], "edit": n, "by": "..." } },
  "heroes": [ { "id": "kim",
                "record":  { ...the hero after strikeHero() },
                "changed": ["hp","deathSaves","concentration", ...],
                "was":     { "hp": {...}, ... } } ],
  "lines": [ { "id": "e-<16 digits>", "ts": "...", "type": "damage_taken", "cat": "...", "v": 2,
               "characterId": "kim", "fightId": "...", "actor": null, "summary": "...", "tags": [], "payload": {...} } ] }
```

A line is what `makeEvent()` builds (`app/core/events.js:173-191`), with the id the screen gave it, and no `for`: none of these lines has readers.

`fight` is left out when no table is open (the fight is not on the server then). `record` / `changed` / `was` is word for word what `db.put(kind, record, base, { check: true })` sends today as body, `?changed=` and `_was` (`app/core/db.js:531-537`), so the server judges them with the code it has.

Answers:

- `200 { "ok": true, "fight": <record>, "heroes": { "<id>": <record> }, "rev": n }` and, asked again with the same `act`, the same with `"again": true`: the fight and the heroes as they stand at that moment, so the screen that lost the first answer has a fight to go on from.
- `409 { "error": "somebody changed that a moment ago", "records": { "fight": <record>? , "heroes": { "<id>": <record> } } }`: only what did not match, as it stands now. Nothing was written.
- Every record in a 200 or a 409 is sent as `light_record(kind, self._reads(record, me), rid)`, the call `PUT` makes for its own answers (`serve.py:2385-2387`, `2461`), with `me = self._viewer()`. A 400, 401 or 403 carries no record at all.
- `409 { "error": "not saved: the saved file is damaged. ...", "damaged": ["ann"] }` and `404 { "error": "that is not saved here any more", "gone": ["ann"] }`: nothing was written.
- `400` for a body that is not this shape, `401 needsJoin`, `403`.

#### serve.py

- `Handler._land(self, payload: dict)`, beside `_give` and `_trade` (`serve.py:1756`, `1796`), and its line in `do_POST` beside theirs (`serve.py:2477-2487`).
- `_merge_checked(kind, stored, part) -> (merged, held)`: the compare-and-lay of `do_PUT` (`serve.py:2341-2355`) lifted into one function, so the door and `PUT` cannot drift apart. `held` is the stored record when a `was` did not match.
- Before the lock, as `_give` does (`serve.py:1777-1779`): `act` is a string that matches `together.ID` (`tools/together.py:30`) and does not start with `settle-`, else 400. The act id becomes a file name (`data/acts/<act>.json`, `together.py:57`, `:77`), and `settle-` ids are the server's own (`serve.py:647`).
- Inside `_land`, under `_write_lock`, in this order: `together.mend(DATA)`; `together.said_before(DATA, act, seat)`; read `encounters/current` and each hero from disk; `shape.wrong_in_hero(record, keys)` for each hero; `_merge_checked` for each; any `held`, damaged or missing -> refuse, write nothing; for the fight, the rows' effects are the server's as in `PUT` (`giving.settle_rows`, `giving.stop_rows`, `serve.py:2395-2401`); then `change_together(mod, who, act, records, lines, {"ok": True})`; then `self._settle_after(kind, rid, before, now, me)` for each record written, as `PUT` does (`serve.py:2424`), so a hero who fell and held Bane still ends it on the ogre.
- `change_together()` is not changed. `serve.py:599` is `{"id": f"{ident}-{i}", "ts": now_iso(), "actor": "table", **ln}`: the line's own keys come last, so a line that brings its id, time and actor keeps them as the code is. `mod.stamp_events` still says campaign, session and fight. `finish_acts`' "is that line there already" (`serve.py:4234`) asks by id and works on the screen's ids as on its own.
- Because the line's own keys win, the door hands `change_together` only lines it has cut itself: from each line the keys `makeEvent` writes and no other; `id` must match `e-` and 16 digits (`events.js:171`); `type` in `LAND_LINES`; a line with `for` is refused. Else 400.
- `LAND_LINES`: the types this door writes: `damage_taken`, `damage_dealt`, `downed`, `kill`, `concentration_broken`, and whatever else `landCall()` and `strikeHero()` can emit (the builder reads the list out of `core/fight.js` and `core/engine.js`; a test pins it). Any other type: 400.
- The stored answer in the act file is `{"ok": True}` only. The records in the reply are read after the write and are not kept in `data/acts/`.

#### app/core/db.js

- `export function changedKeys(a, b)` (it is there at line 172, not exported).
- `ServerAdapter.land(ask)`: `again(() => this.#json('/api/land', { method: 'POST', body, wait: 12000 }), [500, 1500])`, the same as `give()` (`db.js:585`). `#json` also keeps `body.records`, `body.damaged` and `body.gone` on the error it throws (today only `body.record`, `db.js:472`).
- The local and memory adapters get no `land`. That is how the runner tells.

#### app/core/events.js

- `export function linesOf(lines)`: `[[type, payload, { id, characterId }]]`, the list `logAll()` of the checks design takes, -> whole lines, each made by `makeEvent` (`events.js:173`). Nothing is written.
- `export function tellLines(events)`: the subscribers' loop of `log()` (`events.js:224-226`) under a name.
- `logAll(lines)` (the checks design, the settled checks design 1.4) is then `linesOf`, one `db.appendEvents`, `tellLines`. One maker and one teller for both designs. The land is `linesOf`, the server's yes, `tellLines`.
- The word `heard` is not used: it is a field of the fight that `redact_encounter` drops (`tools/table.py:881`) and a callback in the checks design (`sheet/extras.js`, the settled checks design 1.4).

#### app/modes/dm/runner.js

- `landAll(call, settled, atTable)` becomes a choice: `typeof db.land === 'function' ? landTogether(...) : landOneByOne(...)`. `landOneByOne` is today's body, unchanged, with `paid`, `askAgain` and `landOnHero`.
- `async function landTogether(call, settled, atTable)` -> the same `[{ id, name, pass, amount, healed, stays, downed }]` as now.
- `function heroBlow(c, call, hero)` -> `{ record, changed, was, took: { amount, downed }, lines }` or `null` when the save leaves them nothing. It is the inside of `landOnHero` (`runner.js:1446-1465`) without the saving: `leftOn`, `strikeHero`, `outcome`, and the lines built with `lineOf`.
- One act id per press (`newAct()`), kept through every try of that press: the tries of `again()` and the rounds of step 6.
- **The land is the queue's own write.** `publish()` lets one write of the fight be out at a time (`sending`, `runner.js:396-401`) and `put()` reads a stored fight with this screen's `by` and the number it just sent as "our own last write landed" (`runner.js:424-427`). A fight written beside that queue with the same stamp would be taken for a lost answer and written over. So, in this order:
  1. `while (sending) await sending;` then `await publish({ quiet: true })`: what the desk said before the press (a total typed by hand) is at the table first. `moved`: today's words of step 7. Not ok: the trouble the Stage already shows, and nothing is asked.
  2. With no `await` between: the state is changed as today (`runner.js:1393-1397`: the rows, `state.call`, `state.asked`), and `sending = landSend(...)`. `publish()` called from now on finds `sending`, sets `sendAgain` and hands back the same promise (`runner.js:397`), so `landSend` answers in `send()`'s shape, `{ ok, moved }`.
  3. `landSend` sends `structuredClone(snapshot())` stamped `edit: base.edit + 1, by: CLIENT_ID` as the fight's `record`, with `changed` and `was` against `base`. On yes it does what `send()` does (`runner.js:442-444`): `base = reply.fight`, `state.effects = base.effects || null`, `settled =` the copy sent. In a round of step 6 or 8 it takes a new copy, so what a phone said meanwhile goes along.
  4. `finally { sending = null }`, then `if (sendAgain && unsent()) publish({ quiet: true })`: a phone's answer, a Next turn or a Hit made while the land was out goes as the next numbered write, on top of the landed fight.
  5. The fight did not match (409 with `records.fight`): `settleAndTell(records.fight)`, as `send()` does on `moved` (`runner.js:450-454`), and today's words.
  6. With a server and no table open, `publish()` sends nothing (`runner.js:382-388`) and the body has no `fight`: there is no queue to hold, and steps 1 to 5 are only the request and its answer. There is no shared fight to read after silence either, so there the screen puts its own fight back from a copy taken at the press, and keeps the act id by `call.id` (`const acts = new Map()`, memory only): a second press of that save is the same act, and the server answers "done before" if the first was written.
  7. Silence: see FLOW step 9. The fight is marked not read (`unread = true`, `runner.js:299`), which holds every `publish()` (`runner.js:392`) until `readShared()` has it (`runner.js:498-510`).
- The state is changed before the request, as today, and not after the yes (the first draft had it after). `landCall()` sets a row's hit points to a number worked out at the press (`fight.js:955`, `hp: d.hp`), so laid on the rows after the answer it would undo a Hit made in between; changed first, a later Hit starts from the new number, as now.

### Who may see what

- **Table open:** only the DM's seat may ask. No seat: `401` with `needsJoin`. A player: `403`, "only the DM applies a save". It is judged from the token (`mod.whoami`), before anything is read from disk and outside the lock, as `PUT` does (`serve.py:2293-2297`), so the answer takes as long for a hero that is hidden as for none.
- **Table closed and waiting:** the `CLOSED` answer every other POST gets (`serve.py:2468-2471`); the door is not put in `WAITING_POSTS`.
- **No table:** open, as every write is (`_guard_write`, `serve.py:2032-2033`): play alone has no login.
- **Fails closed:** a body of another shape, an `act` that does not match `together.ID` or starts with `settle-` (it becomes a file name: `../characters/kim` must never reach `together.py`), an id that is not `safe_id`, a hero id in `NO_HERO`, a hero that is not on disk (the door never makes a hero), a fight id other than `current`, a line of a type not in `LAND_LINES`, a line with `for` or with an id not of the screen's form, more than 40 heroes or 200 lines: refused, nothing written. Any error between reading and `change_together` writes nothing; an error inside it is taken back by `together.run` (`tools/together.py:87-89`).
- **Nothing new reaches a player.** No record gets a field. The phones hear the bumps and read the fight and the heroes through `redact_encounter` and `PLAYER_SEES` as today. The reply's records go through `self._reads(record, me)` and `light_record`, as `PUT`'s do, whoever asked. At a table that is the DM. With no table open the door is open to every device, and one that is not the server's own computer is read for as `UNSEATED` (`_viewer`, `serve.py:1574-1587`): it gets what a `PUT` from there would get, no more.
- **The same act from another seat** is refused: "That was already asked by somebody else." (`together.said_before`, `tools/together.py:62-63`).
- The act file in `data/acts/` holds whole heroes and the fight for the moment of the write. That folder is under `/data/`, which no route lists, and the file is cut down to the answer when the act is done (`together._say_done`).

### The steps, in words (the tests name them as FLOW and a number)

The words in quotes are the words on screen. Those marked (today) are there now and stay.

1. The DM has a save open with answers in it and presses "Apply to 3" (today).
2. The button says "Applying" and it and "Drop it" are greyed (today, `fightdesk.js:340-342`).
3. The DM's screen first sends whatever of the fight is not yet at the table, then reads each hero in the save, works out each blow, and sends fight, sheets and Story lines as one request. The rows on the DM's own screen show the new hit points at once, as today. Until the answer is back no other write of the fight leaves this screen: a total that comes in from a phone, a Next turn or a Hit is shown and is sent right after.
4. The server checks who asks, checks that fight and sheets are as the screen believed, and writes all of it as one act.
5. **Yes.** The save leaves the desk, the rows show the new hit points, and the toast says what it says today: "2 failed, 1 made it. Down: Kim Ironhand" (today). The phones show the new hit points and the Story line together.
6. **A hero changed in that moment** (the player drank a potion): the server writes nothing and sends that hero as they are now. The screen works the blow out again from that and sends again, up to ten times, as `changeNow` does today (`db.js:942`). The DM sees only "Applying" a little longer.
7. **The fight changed in another window:** nothing is written. "The fight was changed in another window and is shown as it is now. Nothing was applied from here." (today's words, `runner.js:1399`; today the foes' part can already be written, after this it cannot.)
8. **A hero's sheet cannot be read or is gone:** the screen sends the act again without that hero, who stays asked. "Ann Ashdown: the sheet could not be saved (the saved file is damaged), so nothing landed on them. They are still in the save. Press Apply again." (today's words, `runner.js:1419-1420`.) The button then says "Apply to 1" (today).
9. **No answer** after three tries. The screen does not know whether the act was written, and says only that: "No answer, so it is not known yet whether this was applied. The fight is being read again. Nobody is hurt twice." (New words. They name no table: the same door is used with a server and no table open.) Nothing more of the fight is sent from this screen, and it reads the shared fight again, as it does today when a read fails (`runner.js:511-518`, with today's line "The shared fight could not be read, so nothing here is sent to players yet" while that lasts).
10. When the fight is read, the screen shows what is true. Either the act was written: no save, every hero hurt, the lines in the Story, and nothing to press. Or it was not: "Apply to 3" again with every answer in it and nobody hurt, and the DM presses Apply, which is a new act. If only the answer to one try was lost and the next try of the same press got through, the server answers "done before" with the fight as it stands and the screen goes to step 5. In no order is anybody hurt twice. With a server and no table open there is no shared fight to read: the save is shown open again at once, the words end "Press Apply again: nobody is hurt twice.", and the second press carries the same act id.
11. **The DM reloads at any moment of 3 to 5.** The screen opens on what the server holds: either "Apply to 3" with every answer still in it and every hero unhurt, or no save and every hero hurt with their lines in the Story. If the request was already at the server it is carried out whole; a reload does not stop it.
12. **The server is stopped in the middle of the write.** When it starts again it finishes the act before it answers anybody. The DM does nothing.
13. **The player** presses nothing. During 3 to 5 their phone shows the save as asked and answered; then, together, the new hit points, "Down" where it applies, and the line in the Story. A player who was asked and sends their total while the DM's Apply is on its way is still asked afterwards, their total is in the save, and the heroes who were hurt are hurt once.
14. **With no server** (this device only, or the demo): as today, one sheet after the other. No table can be open there and the fight is in that page only.

### Files touched

| File | What | Hard rule |
|---|---|---|
| `serve.py` | `_land`, its line in `do_POST`, `_merge_checked` lifted out of `do_PUT`, `LAND_LINES`. `change_together` is not changed | **yes: a reviewer who did not write it** |
| `app/core/db.js` | export `changedKeys`; `ServerAdapter.land`; `#json` keeps `records`, `damaged`, `gone` | no |
| `app/core/events.js` | export `linesOf`, `tellLines`; `logAll` of the checks design made of them | no |
| `app/modes/dm/runner.js` | `landAll` chooses; `landTogether`, `landSend` (the queue's write), `heroBlow`; today's body kept as `landOneByOne` | no |
| `tests/test_land.py` (new), `tests/test_v37_crew.py`, `tests/test_asks.py`, `tests/test_v37_crew_rest.py`, `tests/test_routes.py` | below | no |
| `CHANGELOG.md` | a "Fixed" line in the next version; the 3.12.0 entry is history and is left | no |

Not touched: `tools/table.py` (no new field, so `PLAYER_SEES` and `redact_encounter` stand), `tools/together.py`, `app/core/derive.js`, `app/modes/shop/pricing.js`, `app/core/fight.js`. No new file under `app/`, so `app/sw.js` and the preloads of `app/index.html` do not move.

**Where it meets the checks design (3.13/3.14).** Read against the settled checks design. That design has no kind of its own and no route of its own: a check goes as Story lines through `POST /api/events`, with `Handler._checks` beside `_moves` (its 2.2), a rule in `event_is_there` and in `status()` in `tools/table.py`, and `logAll(lines)` in `app/core/events.js` (its 1.4). The two meet in four places:

1. **`app/core/events.js`, a shared shape.** The checks add `logAll`; this adds `linesOf` and `tellLines`. All three stand around the same pair, `makeEvent` and the subscribers' loop. They are built as one: `logAll` = `linesOf` + one `db.appendEvents` + `tellLines`. `events.js` is the guard hand's file there (its 643-row table, hand 1); whoever comes second builds on the first.
2. **The word `heard`.** Taken twice already (a field of the fight dropped at `tools/table.py:881`; a callback in `sheet/extras.js` in the checks design). Not used here.
3. **`serve.py` `do_POST`.** The checks work in the `/api/events` branch (`serve.py:3147-3248`, the bump at `:3239`). This design adds one branch beside `/api/give` and `/api/trade` (`serve.py:2477-2487`) and lifts `_merge_checked` out of `do_PUT`. Not the same lines, the same hard-rule file: one hand at a time, checks first, and one outside reviewer for each.
4. **`runner.js`, where the phones are heard.** The checks' desk work is near `runner.js:1327` and `:2121` and reads rolls beside `takeWords` / `hearWords` (`runner.js:1573-1600`). `takeWords` is also what changes the fight while a land is out (arrow 13c). If the checks add another reader that changes `state` and calls `publish()`, it is held by the same queue with nothing more to build; if it writes the fight any other way, it has the race this design closes.

`tools/table.py` is the checks' and is not touched here. If a failed group check later hands out damage (a trap), it does so by opening a save, and so comes through this door with nothing more to build.

### Tests

Each is new unless said, and each is shown failing on the base first (`.foundry/rules.md`, "Before a builder hands in").

In `tests/test_land.py`, against the server alone (no browser):

1. `test_a_land_writes_the_fight_the_sheets_and_the_story` - one POST; the fight has no call, Kim and Ann are at 18, the Story has two `damage_taken` with the ids the request gave them. Today: 404, "unknown endpoint".
2. `test_a_player_is_refused_and_nothing_is_written` - a player's token: 403, the answer has no `fight`, `heroes` or `records` in it, and the fight and both files are byte for byte as before. Today: 404, so the door does not exist to be closed; the test pins that it is made closed.
3. `test_nobody_seated_is_told_to_join` - no token at an open table: 401 with `needsJoin`, no record in the answer.
4. `test_a_hero_changed_since_writes_nothing` - Ann's `was` is old: 409 with Ann's record, and Kim's file and the fight are unchanged, and the Story has no line. Today: 404. This is the all-or-nothing itself.
5. `test_a_fight_changed_since_writes_no_sheet` - the fight's `edit` is old: 409 with the fight, no hero changed.
6. `test_the_same_act_twice_is_one_blow` - the same body twice: the second says `again` and carries the fight, hit points fell once, each line is in the Story once.
7. `test_a_hero_who_is_not_there_is_never_made` - an unknown hero id: the answer's `gone` is `["nobody"]` and its words are "that is not saved here any more"; no file appears, nothing else is written. (The status alone proves nothing: an unknown path is 404 today, `serve.py:3147-3148`.)
8. `test_a_line_of_another_kind_is_refused` - a `clock_advanced` among the lines, a line with `for`, a line whose id is `kim-0`: each 400, nothing written.
9. `test_a_stop_half_way_is_finished_at_the_start` - through the door, not by hand: `POST /api/land` on a server whose `append_events` is made to raise something that is not an `OSError` after the records are written (a scratch copy of `serve.py`, or the test's own patch), so `together.run` leaves the promise file as it is; then `finish_acts()`; both sheets, the fight and each line are there once, the lines under the screen's ids. Shown failing first by leaving `finish_acts()` out.
10. `test_an_act_that_is_a_path_is_refused` - `act` = `../characters/kim`, then `settle-0123456789abcdef`: 400 both, no file appears in `data/acts/` or anywhere else, Kim's file is byte for byte as before. Fails on a door built without the check.
11. `test_what_a_fallen_hero_held_ends_on_the_ogre` - Kim holds Bane on a row and lands at 0 through the door: the row's effect is over. Fails if `_settle_after` is left out.
12. `test_the_same_act_from_another_seat_is_refused` - at an open table only the DM's seat comes as far as `said_before`, so the other seat is laid by hand: a done act file whose `who` is another seat's id, then the DM posts that `act`: 409 with "That was already asked by somebody else.", nothing written. Fails on a door that does not catch `together.Refused`.
13. `test_the_act_file_keeps_only_the_answer` - after a land, `data/acts/<act>.json` has `id`, `who`, `at`, `answer` and no `files`, `was` or `lines`: no hero and no fight is left in it.
14. `test_with_no_table_open_the_sheets_and_lines_are_one_act` - no table module open, no `fight` in the body: 200, both heroes hurt, the lines written, `encounters/current` not made. And the same with Ann's `was` old: 409, Kim unhurt.
14a. `test_with_no_table_a_second_press_is_the_same_act` (browser, in `OnePressOneBlow`) - a server with no table open; the answer to `/api/land` is dropped three times; the words; Apply again: both heroes are at 18, not 8.
15. `test_what_is_named_as_refused_is_refused` - a fight id other than `current`; 41 heroes; 201 lines; a hero id from `NO_HERO`: each 400 (or the status the builder states in the hand-in), nothing written.
16. `test_the_answer_is_cut_for_who_asked` - no table open, asked from an address that is not the server's own: the heroes in the 200 are what `GET` gives that device, field for field.
17. `test_the_door_is_closed_while_the_table_waits` - **a pin, not a proof**: it passes today, because every POST not in `WAITING_POSTS` is answered `CLOSED` before its path is looked at (`serve.py:2468-2471`). It is there so that nobody adds the door to that list. Said as such in the hand-in.

In `tests/test_v37_crew.py` (browser), class `OnePressOneBlow`:

18. `test_a_reload_in_the_middle_hurts_everybody_or_nobody` - the request to `/api/land` is held, the page is reloaded, the request is let go or dropped. Either the call still has both heroes and both are at 28, or it is gone and both are at 18. Today, written with `**/api/characters/*` held after the fight's write: the call is gone and both are at 28. **This is the changelog's line as a test.** A second page, **a player's phone**, is read at each step of it: it never shows the save closed with Kim at 28.
19. `test_a_total_that_comes_in_while_apply_is_out` - **the race.** Three heroes asked, two answered. `/api/land` is held; the third hero's phone sends `save_rolled`; the DM's screen hears it (the row shows the total); the land is let go. Then: the shared fight has a call with the third hero in it and their total; the two who were hurt are at 18, once; no `PUT /api/encounters/current` left the DM's screen while the land was held (counted on the route); a second press of Apply hurts only the third. Fails on a `landTogether` that posts beside the queue.
20. `test_next_turn_while_apply_is_out_is_kept` - `/api/land` held, the DM presses Next turn, the land is let go: the shared fight has no call, the heroes are hurt once, and the turn is the next one.
21. `test_the_story_is_there_when_the_sheets_are` - `**/api/events` is held; Apply; the moment Kim is at 18 the Story has her line, and has it once (the screen is told of its own lines and also hears the bump). Today: Kim is at 18 and the Story has none until the held request is let go.
22. `test_no_answer_says_only_what_is_known` - `/api/land` aborted three times, and the read of the fight held: the new words of step 9, and no `PUT` of the fight leaves the screen. The read is let go: "Apply to 2" again, both at 28, the ogre unhurt in the shared fight. Today the ogre is already hurt.
23. `test_an_answer_that_was_lost_is_not_a_second_blow` - `/api/land` is let through to the server and its answer dropped, three times: after the read the screen shows no save, both at 18, the ogre hurt once, and the shared fight is not written over with the older one.
24. Rewritten, because they abort `**/api/characters/ann**`, a request this path no longer makes: `test_a_sheet_that_was_not_saved_is_the_only_one_still_asked` (`test_v37_crew.py:77`; Ann's file is made unreadable on disk instead), `test_the_next_saves_form_keeps_what_was_typed` (`:94`), `test_an_attack_applied_twice_is_one_blow` (`:138`), and in `tests/test_asks.py` `test_the_button_says_applying_and_a_second_press_does_nothing` (`:675`, it holds `**/api/encounters/**`), `test_a_fight_read_again_in_the_middle_hurts_nobody_twice` (`:703`) and `test_a_hero_missed_while_another_save_is_open` (`:732`). The last two describe states this design removes at a table (a sheet saved and the fight not); they are kept for the path with no server, run on the memory store, or dropped with the reason written in the hand-in.
25. `tests/test_v37_crew_rest.py:143-144` - the wait of `ed96055` can be an assert again, since the lines are in the same act. Left as a wait is also right; say which in the hand-in.
26. `tests/test_routes.py` - the new door in the list of routes, if that file lists them.

What none of these measures: a real phone on real wifi, and a real power cut of the server's computer in the middle of `write_whole`. The first is for a table to say; the second is what test 9 stands in for. Test 17 proves nothing new. Nothing here measures two DM windows that both press Apply in the same instant with a phone answering between them; the numbered write is what holds that, and tests 5 and 19 each hold one half.

### Left out on purpose

- **Play with no server** (this device only, the demo, the gym's memory store) keeps today's one-after-the-other. No table can be open there, the Stage's fight is not saved anywhere, and a reload loses the fight whole, so there is nothing for "all or nothing" to be measured against. `db.putTogether` (`db.js:270`) could make the sheets and lines one IndexedDB write later; it is not needed for the changelog's line.
- **Hit and Heal on one hero** (`blow`, `applyToHero`, `runner.js:1124-1190`): one record and its line. The sheet-then-Story hole is there too, but a lost line is not a lost blow, and it is not this item.
- **"Next turn", effects, conditions**: each is one record, or already the server's own act (`/api/give`).
- **An intent kept in the fight** (way A): see the table above.
- **No new words for the player.** They see what they see now, sooner.
- **No limit on how often the DM may ask** (`gives_too_much` is for players' giving): the door is the DM's alone at a table.
- **The 3.12.0 changelog entry** is not edited.

---

## LOOT-a. Selling a thing nobody has named

**Built** after 3.12.0, as below but for this:

- There is no `lookSells`. The row asks whether the offer (`offerFor`) is above 0, so that a
  look worth 1 CP has no "Sell for 0 CP" either.
- The box's sum is `worthFrom(amount, coin)` in `drawer-panel.js`. It takes 0.29 GP as 29 copper,
  which plain multiplying does not give, and 0.001 GP is refused.
- The browser test of the box and of the drawer's words is one evening in
  `tests/test_drawer_table.py` (`test_sold_as_it_looks_and_the_drawer_says_so`), with every byte sent to
  a player read for the true name.
- Every sale line made at an open shop has `vendor` and `shopId`, veiled or not.

Changelog: 3.11.0. Small. No hard-rule file.

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

### What the table gets

**Player side.** In "Sell from your pack" a veiled thing has its own row. It says that nobody has said what it is. When the look is worth something, one button sells it as what it looks like, and asks first. When the look is worth nothing, there is no button and the row says why.

**DM side.** When handing a thing over veiled, the DM may say what it looks to be worth. After a sale the drawer says that it was sold, as what, where, on which day and for how much, and the DM can take it back into the drawer (to put it on that shop's shelf, or to keep).

### The rule

The SRD has no rule for selling a magic item that is not identified. It is a house choice. Two SRD lines bound it:

- "Equipment fetches half its cost when sold." (`srd/equipment.md:58`) So a look sells for half of what it looks to be worth, like anything else. No new price rule.
- "Handling a magic item is enough to give you a sense that it is extraordinary, but learning a magic item's properties isn't automatic." (`srd/equipment.md:2143`) So a keeper may sense more than a plain sword. What the keeper gives is therefore the DM's to say, and the default is the plain base.

### Shapes

Nothing new is kept on disk but one number on the cover and one token on the sale line.

- `cover` (in the drawer's record and in `askCover`'s answer) gains `worthCp`: a whole number of copper, 0 to 100,000,000, or left out. `tidyCover(cover)` in `veil.js:39` keeps it when it is a whole number in range.
- The box on the sheet is an amount and a coin (CP, SP, GP, PP; GP first), as the purse's box is (`shop.js:524-529`). The desk works out `worthCp = amount x COIN_CP[coin]` and does not round it to a whole copper: 2.5 GP is 250 and will do; 0.001 GP is refused, not made 0.
- `coverProblems(thing, cover)` (`veil.js:56`) gains the code `worth`, with `COVER_WORDS.worth = 'What it looks to be worth is 0 or more, with nothing smaller than a copper piece.'` The rule that is checked is the rule the words say.
- `veiledEntry(thing, cover, equipment, token)` (`veil.js:76`): `costCp` is `cover.worthCp` when that is given, else the plain base's price as now, else 0. No other key changes; `costCp` is in `VEIL_KEYS` already.
- New in `app/core/veil.js`, pure:
  `export const lookSells = (item) => isVeiled(item) && Number(item.costCp) > 0;`
- The `sale` line (`shop.js:571`): payload gains `veil: item.veil` when the thing was veiled, and `vendor: shop.name, shopId: shop.id` when a shop is open. The token is no secret: it stands in the pack every player reads (`veil.js:6-8`).
- New in `app/modes/dm/drawer.js`, pure:
  `export function soldAs(record, events)` gives `{ price, day, vendor }` of the newest `sale` line whose `payload.veil === record.veil`, or null.
- `sell(item, many, eachCp)` looks again before it sells. Inside `saveCharacter`, with `mine` the entry of that id as the pack is now: it sells only when `(mine.veil ?? null) === (item.veil ?? null)` and `offerFor(mine, priceModFor(campaign)) === eachCp`. Otherwise it sells nothing, says **"It is not as it was. Look again."** and draws the Market again. This holds for every row, veiled or not. It is what keeps a thing the DM named while the player's sheet was open from going at the look's price: `told()` keeps the entry's id (`veil.js:92`), so the id alone does not say it is still the look.
- `whereabouts(record)` in `drawer-panel.js:566` asks `soldAs()` when nobody holds the look. Its lines end with no full stop: `outRow` adds one (`drawer-panel.js:590`).
- `readDrawer()` (`drawer-panel.js:382`) also reads `logOf(['sale'])` (`app/core/events.js:412`) into `read.sales`.

No change to `pricing.js`: `offerFor()` already reads only `valueGp` and `costCp`, and a veiled entry never has `valueGp` (the server takes it off, `table.py:1751-1752`).

### Who may see what

- The price is worked out from the look alone. The phone has nothing else: the truth is in `drawer`, which the server sends to no player (`table.py:1721-1724`, `2144`). Nothing new has to be refused.
- The lock that is there already must hold, and a test says so: a veiled entry saved with `valueGp`, `rarity` or `listCp` on it comes back without them (`plain_veils`, `table.py:1735`). So a look has no price field but its own `costCp`.
- What the server does not hold, said plainly: `costCp` is one of `VEIL_KEYS` (`table.py:1731-1732`), so a changed phone can write any `costCp` on its own look and be paid half of it. That is no new hole: a player can write their own `currency` as well. A player's own purse is theirs to write; the app keeps no lock on it, and this design adds none.
- The number the DM types is a thing the players are told (it is the look's `costCp`). The sheet says so beside the box. A DM who types the true worth has told it.

### Files touched

- `app/core/veil.js` (`tidyCover`, `coverProblems`, `COVER_WORDS`, `veiledEntry`, new `lookSells`)
- `app/modes/shop/shop.js` (`sellPanel`, `sell` with its second look; imports `isVeiled`, `lookSells`, `UNSAID`)
- `app/modes/dm/drawer.js` (new `soldAs`; `MOVES.veil` already asks `coverProblems`)
- `app/modes/dm/drawer-panel.js` (`askCover`, `readDrawer`, `whereabouts`)
- `app/core/events.js` only if the Story's words for a sale should name the shop; not needed
- `app/index.html`: `shop.js` now imports `core/veil.js`, so the preload hints are checked by `tests/test_link.py`. No new file, so `sw.js` is not touched.
- Hard-rule files: **none changed**. `pricing.js` and `table.py` are read, and tests hold them as they are.

Where the checks design (the settled checks design, its table of hands at lines 640-646) touches the same files:

| File | This design | The checks design | Its hand |
|---|---|---|---|
| `app/modes/shop/shop.js` | a: lines 493-576 and one import | near 409 (the haggle's settle) and near 473 (the coin subtraction it reuses) | 4 craft |
| `app/modes/dm/drawer-panel.js` | a: `askCover` (347-366), `readDrawer` (382-386), `whereabouts` (566-582) | gives `aboutItem` the option `after` at lines 555 and 591 (its line 400) | 2 desk |
| `app/index.html` | a: the preload for `shop.js` importing `core/veil.js` | the preloads of its five new files | the one who joins |
| `app/core/events.js` | a: not touched | `EVENT_TYPES` and `describe()` | 1 guard |

**The order.** a is hired first and alone, on 3.12.0, and is joined before any checks hand is hired: it is small, it closes a hole, and its lines in `drawer-panel.js` and `shop.js` are not the checks' lines. The checks' desk and craft briefs then name a as already in the tree. It is never hired side by side with them.

### Tests

Each is new, and each fails on 3.12.0 for the reason given.

- `test_drawer.py::test_a_look_is_worth_what_the_dm_says` — `veiledEntry` with `worthCp: 5000` gives `costCp` 5000; without it, the base's price. Fails today: `worthCp` is ignored.
- `test_drawer.py::test_a_worth_that_will_not_do` — `coverProblems` says `worth` for a `worthCp` of -1, 1.5, "ten" and a number past the most, and not for 250. Fails today: no such code.
- `test_drawer_desk.py::test_the_worth_box_takes_coin_as_the_purse_does` — in the browser: 2.5 GP gives a look with `costCp` 250; 0.001 GP shuts the button and shows the words. Fails today: no such box.
- `test_market.py::test_a_look_is_sold_as_it_looks` — in the browser: a veiled row shows "Nobody has said what this is.", the button says "Sell as it looks for ...", nothing is sold before the sheet is answered, and after it the pack is short of the look, the purse is up by half the look's worth and the Story's line has the token. Fails today: the button says "Sell for ..." and sells at one press.
- `test_market.py::test_named_while_the_sheet_was_open_it_is_not_sold` — in the browser: the sheet is open, the hero's record is saved from the DM's side with the look turned into the thing (same id, no token), the player says yes: nothing leaves the pack, the purse is as it was, no `sale` line is written, the toast says "It is not as it was. Look again." The same with only the look's `costCp` changed. Fails today: `sell()` finds the entry by id and pays the old price.
- `test_market.py::test_a_look_worth_nothing_has_no_button` — a baseless look with `costCp` 0 has no sell button and the words. Fails today: "Sell for 0 CP" is there.
- `test_drawer.py::test_a_look_keeps_no_price_field_but_its_own` — a veiled entry saved through the server with `valueGp`, `listCp` and `rarity` comes back without them and with its `costCp`. It holds that and no more: it does not say a phone cannot change its own `costCp`. Passes today; it is written so that nobody later widens `VEIL_KEYS` by a price field without failing it. Shown failing by adding `valueGp` to `VEIL_KEYS` in a scratch copy.
- `test_drawer_desk.py::test_the_drawer_says_it_was_sold` — after such a sale the out row reads "Sold as ... Nobody holds it." with one full stop at its end, not two. Fails today: it reads "nobody holds ... any more".
- `test_drawer.py::test_sold_as_reads_the_newest_sale_of_that_token` — `soldAs` unit cases: no sale, two sales, a sale of another token. Fails today: no such function.

### Left out on purpose

- The keeper naming a price live while the player waits. It needs the DM at the desk and a new question between phone and desk. The number on the cover does the same work ahead of time.
- Changing what a look is worth after it is handed over. Take it back and give it again once nobody holds it.
- The sold thing appearing on the shop's shelf by itself. A kept shop is written once (`docs/DESIGN.md`); the DM puts it there from the drawer.
- Selling out of the party chest. Nothing is sold from the chest today.
- Buying back.

---

## LOOT-b. Curses

**State at 3.15.0: not built. The branch `claude/test-coverage-analysis-669thc` answers part of it in another way; compare the two first.**

Changelog: 3.11.0. Middle to large. No hard-rule file. After LOOT-a and after the checks' guard, desk and craft hands.

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

### What the table gets

**DM side.** "Say what it is" on a cursed thing offers two ways: all of it, or all but the curse, under a name and with words the DM may change. Later one more press, **Tell the curse**. The drawer says who holds the thing and whether they are attuned to it, so the DM knows when the curse strikes. A made thing can be given a curse in the forge.

**Player side.** A thing told without its curse works as itself: its numbers, its Attune button, under the name and with the words the DM gave. It says nothing of a curse, on the screen or in what the phone was sent. It is built from a short named list and not from the whole thing, so it has no charges (none of the four cursed book things has any). Once the curse is told, its words stand under the thing, and ending the attunement asks first and says the rule.

The app still works out nothing a curse does (a Vulnerability, a Disadvantage, going berserk). It shows the words; the table plays them.

### The rule

- "At the end of the rest, you learn its properties and how to use them (but not any curse the item might bear)." (`srd/equipment.md:2145`) This is why telling has to come in two steps.
- "You can also voluntarily end Attunement by spending another Short Rest focused on the item unless the item is cursed." (`srd/equipment.md:2166`) This is the one thing a curse stops that the sheet does today.
- "Some game effects curse a creature or an object. The effect that confers a curse defines what the curse does. Curses can be removed by the *Remove Curse* and *Greater Restoration* spells or other magic that explicitly ends curses." (`srd/rules-glossary.md:563`) So there is no general effect to work out: each curse is its own words.
- "Cursed magic items are created deliberately or originate as the result of supernatural events. Such items are detailed in "Magic Items."" (`srd/gameplay-toolbox.md:197`)
- Not in the extracts, but in the app's own SRD data: Identify tells "its properties and how to use them, whether it requires Attunement, and how many charges it has" and does not name curses; Remove Curse: "If the object is a cursed magic item, its curse remains, but the spell breaks its owner's Attunement to the object" (`app/data/compendium/spells.json`, ids `identify`, `remove-curse`). Armor of Vulnerability says its curse "is revealed only when the Identify spell is cast on the armor or you attune to it" (`magic-items.json`). So whether Identify tells a curse differs from thing to thing, and the DM presses the button that fits.

House choices, said plainly: the app does not refuse the ending of an attunement, it asks and names the rule (as a casting without its material is asked and not refused, `materials.js:8-9`). And a thing given as itself (not veiled) tells its curse.

### Shapes

One convention and one token. No new kind of record, no new kind of Story line, no new field that names a curse.

**The convention.** A thing's curse is the part of its words from the first paragraph that begins `_Curse._` to the end. The four book things are written so already. New in `app/core/veil.js`, pure:

- `export function splitCurse(text)` gives `{ text, curse }`: the words before, and the curse's words without the mark (`''` when there is none).
- `export const curseOf = (thing, bookText = '') => splitCurse(thing?.text || bookText).curse;` The caller looks the book's words up (`entriesNamed(thing.magic || thing.name, items)[0]?.text`, as `drawer-panel.js:594` does) and passes them in as `bookText`, so `veil.js` imports nothing from `modes/`.
- `export const speaksOfCurse = (thing, bookText = '') => !curseOf(thing, bookText) && /\bcurse/i.test(thing?.text || bookText);` The words name a curse and have no mark. This is today's test (`drawer-panel.js:594`), kept for the things the mark does not find: the book's Mysterious Deck ("_Euryale._ ... curses you", read in `magic-items.json`; it is the only book thing that says "curse" without the mark), and a thing made in 3.11 or 3.12 whose quirk words say it is cursed. For those nothing can be kept back, and the DM is asked first as today.

**The forge.** `recipe.curse` (words, 0 to 600 letters). `makeItem()` (`app/modes/shop/making.js:137`) puts `\n\n_Curse._ <words>` at the end of `text` when there are any. `makeProblems()` (`making.js:106`) gains the code `curse` for words that are too long or not text. A thing made before this version has its curse in its quirk words: it can be changed in the forge to move the curse into the new box only while it still waits in the drawer (`MOVES.change`, `drawer.js:56`). The release note says so.

**The record** (`drawer`) gains two fields, both left out when there is no curse:
- `curse`: `'kept'` after it was told without the curse, `'told'` once all of it was told (at the first press, or by Tell the curse).
- `told`: `{ name, text }`, the name and the words it was told under. They are kept so that a holder told later is told the very same.

**The moves** (`MOVES` in `drawer.js:55`; `known` is line 68, `back` 71, `throw` 73):
- `known`, as it is pressed the first time on a thing with a curse:
  - with `op.without` (`{ name, text }`): asks `['name', () => !nameTells(...)]`, `['words', () => !wordsTell(...)]`, and leaves `{ ...r, state: 'known', curse: 'kept', told: { name, text }, day }`.
  - with `op.all === true`: leaves `{ ...r, state: 'known', curse: 'told', day }`. The record never says `kept` of a thing that was told whole.
  - with neither (a thing with no curse): as today.
- `known`, pressed again (`sayOut` is made to be pressed again for holders who could not be read, `drawer-panel.js:218-221`; the move takes state `known`, `drawer.js:68`):
  - when `r.curse === 'kept'`: asks `['told', () => op.without?.name === r.told.name && op.without?.text === r.told.text]` and `['curse', () => op.all !== true]`. It leaves `curse` and `told` as they are. So a late holder gets the same name and the same words, and the whole truth goes out only through the move `curse`.
  - when `r.curse === 'told'` or there is none: as today, the whole thing.
- new `curse`: asks `['state', () => r.state === 'known' && r.curse === 'kept']`, `['nobody', () => whole(op.said, 1)]`; leaves `{ ...r, curse: 'told', day }`. `said` counts packs and chests alike.
- `back` and `throw` ask one thing more: `['curse', () => r.curse !== 'kept' || op.sure === true]`. The desk asks before it sends `sure`. `back` also takes `curse` and `told` off the record, with `cover` and `veil`.

**The pack entry.** `told(entry, thing)` in `veil.js:90` today drops the token (line 91). From this version every thing told out of a look keeps it under another key: `once: token`. Every one, cursed or not, so that the key says nothing. Then:

- `const SAID_KEYS = ['kind', 'category', 'weight', 'damage', 'properties', 'mastery', 'ac', 'armorClass', 'strength', 'stealth', 'base', 'bonus', 'magical'];` What of the thing an entry told without its curse may have. A named list, as `OF_BASE` is for a look (`veil.js:69`).
- `export function sayWithout(character, record, { name, text, attunement, effects, own })` in `veil.js`: each entry with `veil === record.veil` becomes an entry **built key by key**, never the thing with fields taken off:
  - from the entry in the pack: `id`, `qty`, `equipped`, `note` when it has one, and `costCp` (the look's);
  - from the call: `name`, `text` when there is any, `attunement` when true, `effects` when there are any;
  - from the thing: each key of `SAID_KEYS` it has; and `rarity` and `costCp` only when `own` is true (it is told under its own name);
  - `once: token`.
  Nothing else. Not `magic`, not `made`, not `listCp`, not a field somebody adds next year. `attunement` and `effects` are passed in already worked out (the thing's own, else the book's, else `ITEM_RULES`), because without `magic` the sheet cannot look them up by name (`itemKey`, `app/core/items.js:24`).
- `export function sayTheCurse(character, record)`: each entry with `once === record.veil`, and each that still has `veil === record.veil` (a holder who was never told), becomes the whole thing as `told()` makes it. An entry with `once` keeps `equipped`, `attuned`, `charges` and `note` as they are in the pack by then. An entry with no `once` (told in 3.12) is left alone.
- `export const nameTells = (name, thing, publicCurse)`: true when `publicCurse` (the players' books have a thing of the true name, and its words have a curse) and the name is, or holds, the true name. The same test as `tells` in `coverProblems` (`veil.js:62-64`).
- `export const wordsTell = (text, thing)`: true when the words told hold the true name (the same test), or are not text, or are longer than 4,000 letters.
- `export const wordsAreTheBooks = (text, bookText)`: true when the words told are, letter for letter but for spaces, the book's own words before the mark. It refuses nothing. It is what makes the DM's sheet say so.

**On the phone.**
- `export const isCursed = (item, bookText = '') => !isVeiled(item) && Boolean(curseOf(item, item.text ? '' : bookText));` in `veil.js`. An entry with words of its own is judged by those words alone. That is what keeps a thing told without its curse quiet: it carries its own cut words.
- `describeItem()` (`app/modes/shop/describe.js:45`) already prefers `item.text` to the book's (line 73). No change is needed there for the cut words to show.

**The Story.** `itemKnownEvent(characterId, record, campaign, names = null)` (`veil.js:117`) is reused. With no `names` it writes what it writes today. `names` is `{ was, item, curse? }` and is all that it then reads: it never reads `record.curse`, `record.told` or `record.thing` by itself.
- Told without the curse, the first time or to a late holder: the payload is exactly `{ was: cover.name, item: told.name }` and the day. No `curse` key, and not the true name.
- The curse told: `{ was: told.name, item: thing.name, curse: true }` and the day.
`describe()` (`events.js:359`) says for the second: "Fine Plate is Armor of Vulnerability, and it is cursed", or "Whisper is cursed" when the two names are one. `item_known` is a line only the DM may write already (`table.py:2181`), so `WORLD_TYPES` is not touched.

**The desk.**
- `export const keptFrom = (record, heroes, chests)` in `drawer.js`, shaped as `heldBy` and `chestsWith` are (`drawer.js:130`, `133`): `{ heroes: [{ characterId, name, packId, attuned }], chests: [{ chestId, packId }] }` for every entry with `once === record.veil`.
- `sayOut(id, { saveCharacter, without, all })` and new `tellCurse(id, { saveCharacter })` in `drawer-panel.js`, both built as `sayOut` is today (lines 222-276): every hero's pack, then every chest (`changeRecord('chests', ...)`, as line 254), then the record, then the Story. `tellCurse` walks both lists of `keptFrom` and every holder of the look still veiled.
- What is true of the chest and of a trade, and is leaned on: the chest on disk keeps `once` (a player is sent only `THING_FIELDS`, `tools/trading.py:623-625`, which has no `once`), and a trade carries it from hero to hero (`trading.take` deep-copies the thing, `tools/trading.py:190`). Tests below hold both, since telling the curse depends on them.
- After `back` or `throw` with `sure`, entries with the old token under `once` stay in packs as they are, with their cut words. No record answers to them any more, and no press changes them.

### Who may see what

- The curse's words stand in the drawer's record and nowhere else until they are told. The server sends that kind to no player and does not even say one was saved (`table.py:2141-2144`). That lock is there and is not changed. `record.curse` and `record.told` are on the record only.
- What goes into a pack is built without the curse, key by key from `SAID_KEYS` (`sayWithout`), never the whole thing with a part taken off. This is the rule of `veil.js:10-11`, and a test holds the exact set of keys.
- **The server is no second lock for this entry, and the design does not pretend it is.** `characters` is OPEN (`table.py:2121`); `plain_veils` cuts only an entry that still has `veil` (`table.py:1747`), and a told thing has none. The server cannot cut an entry with `once` to a list either: every told thing has `once`, and a thing told whole has every field. A mark only on things told without a curse would itself say "there is a curse". So the lock is: the truth stays in `drawer` (refused at the server), and the desk sends only what it built. If the user wants a second lock at the server it means a change to `tools/table.py` (hard-rule file, outside reviewer) and a mark the players can read; it is listed under the decisions.
- The key `once` is on every told thing, so its being there tells nothing.
- What the server must still refuse, and does: a player writing a `drawer` record, and a player writing an `item_known` line. Both fail closed today; tests below hold them for the new moves.
- **What no lock can do**, said on the DM's sheet where it applies:
  - A thing whose true name is in the players' books tells its curse by its name. The sheet will not let it be told without the curse under that name.
  - A book thing's words tell too. The words left after the cut are the book's own first paragraphs, word for word (Berserker Axe: "your Hit Point maximum increases by 1 for each level you have attained"; Shield of Missile Attraction: "Resistance to damage from attacks made with Ranged weapons"). A player who searches the book for them finds the thing and its `_Curse._` paragraph. So the sheet has a box for the words told, and while they are the book's own it says: *"These are the book's own words, and the players have that book. Change them, or they can look it up."* It does not refuse: the DM may want that.
  - What the thing does goes with it, because the rule says the holder learns it (`srd/equipment.md:2145`): its numbers (Berserker Axe adds a Hit Point for each level, `app/data/item-effects.json:103`) and that it needs attunement. A player who knows the book well may know the thing by what it does. The app cannot keep that back and still have the thing work. `rarity` is left off a thing told under another name.
- A backup made with a curse kept back opens in 3.12 as a thing that is known; pressing "Say what it is" there is refused ("Everybody who holds it knows already"), and nothing leaks. No backup number moves.

### Files touched

- `app/core/veil.js` (`splitCurse`, `curseOf`, `speaksOfCurse`, `isCursed`, `nameTells`, `wordsTell`, `wordsAreTheBooks`, `SAID_KEYS`, `sayWithout`, `sayTheCurse`; `told()` keeps `once`; `itemKnownEvent` takes the names)
- `app/modes/dm/drawer.js` (`MOVES.known`, new `MOVES.curse`, `back`, `throw`, `keptFrom`)
- `app/modes/dm/drawer-panel.js` (`makerPanel`, `recipeOf`, `outRow` at 585, `whereabouts`, `sayOut`, new `tellCurse`, new `askHowToSay`, the Give of `waitingCard` at 535)
- `app/modes/shop/making.js` (`makeItem`, `makeProblems`, `PROBLEM_WORDS`)
- `app/modes/sheet/sheet.js` (the pack row near 2010-2033, `attune()` at 2137)
- `app/core/events.js` (`describe` for `item_known` with `curse`, line 359)
- `app/modes/shop/describe.js`: read, not changed
- `app/modes/dm/panels.js` only if loot given veiled should offer the same; it uses `giveVeiled` and needs no change
- No new file, so `sw.js` and `index.html` are not touched unless `sheet.js` gains an import it does not have (it imports `veil.js` already, line 30).
- Hard-rule files: **none changed.** `tools/table.py` is read and tested as it is; see "Who may see what" for what that does and does not lock. `app/core/derive.js` is not touched: a curse changes no number.

Where the checks design (the settled checks design) touches the same files, by its own table of hands (lines 640-646):

| File | This design | The checks design | Its hand |
|---|---|---|---|
| `app/modes/dm/drawer-panel.js` | b rewrites `waitingCard` (535-563) and `outRow` (585-605) | gives `aboutItem` the option `after` at lines 555 and 591, inside those two functions (its line 400) | 2 desk |
| `app/modes/shop/describe.js` | read only | changes `aboutItem` (line 86) | 2 desk |
| `app/core/events.js` | b changes `describe()` for `item_known` (359) | `EVENT_TYPES` and `describe()` | 1 guard |
| `app/modes/sheet/sheet.js` | b: the pack panel (2005-2160) | the tool fold (1139-1191), the long rest (790), a `making` list on the hero | 4 craft |

This design's "forge" is the DM's item maker (`modes/shop/making.js`), which is not the players' crafting of the checks design, though the names are close.

**The order.** b is never hired side by side with a checks hand. It goes after the checks' guard and desk hands are joined, on the joined tree, so that it rewrites `waitingCard` and `outRow` with the `after` option already in them and adds its one case to the `describe()` the guard left. The one who joins the checks hands joins b too. If the user wants b before the checks, then the checks' desk and guard briefs are checked again against the tree with b in it before they are hired.

### Tests

- `test_drawer.py::test_the_curse_is_the_words_after_its_mark` — `splitCurse` on the four book things and on words with none; Berserker Axe's three paragraphs are all the curse; `speaksOfCurse` is true of Mysterious Deck and of quirk words "It is cursed", false of the four. Fails today: no such function.
- `test_making.py::test_a_made_thing_with_a_curse` — the recipe's `curse` ends the words as a `_Curse._` paragraph; too long is the problem `curse`. Fails today: the recipe's `curse` is ignored.
- `test_drawer.py::test_told_without_its_curse_is_built_and_not_cut` — the thing in the record carries `rarity`, `costCp`, `listCp`, `made`, `magic` and `someday: 'a field nobody has heard of'` (the fixture of line 475 has one). After `sayWithout` under another name the entry's keys are exactly: `id`, `name`, `qty`, `equipped`, `costCp` (the look's), `text`, `attunement`, `effects`, `once`, and those of `SAID_KEYS` the thing has. No string or key anywhere in the hero's record holds a word of the curse, the true name or its slug. Under its own name it has `rarity` and the thing's `costCp` too, and still no `someday`. Fails today: no such function.
- `test_drawer.py::test_every_told_thing_keeps_the_token` — a thing with no curse, told, has `once` too. Fails today: `told()` drops the token (`veil.js:91`). With it, the expected entries of `test_said_in_its_place` (lines 478-479) gain `"once": "u-1"`; that test is changed in the same commit.
- `test_drawer.py::test_the_curse_is_told_in_its_place` — `sayTheCurse` keeps `equipped`, `attuned` and the note, the name is the true one; an entry still veiled is told whole too; an entry told in 3.12 (no `once`) is left alone. Fails today: no such function.
- `test_drawer.py::test_the_moves_of_a_curse` — `known` with `without` leaves `kept` and `told`; `known` with `all` leaves `curse: 'told'`; `curse` only from `kept`; `back` and `throw` refused with `curse` until `sure`, and `back` leaves no `curse` or `told`. Fails today: `op: 'curse'` answers `op`.
- `test_drawer.py::test_pressed_again_it_tells_the_same` — on a record with `curse: 'kept'`: `known` with another name or other words is refused with `told`; with `all` it is refused with `curse`; with `record.told` it holds and the late holder's entry has the told name and words. Fails today: `known` takes no such fields and always holds.
- `test_drawer.py::test_a_name_or_words_that_will_not_do` — `nameTells` for the true name, a name holding it, and a clean one; `wordsTell` for words with the true name in them; `wordsAreTheBooks` for the book's words and for changed ones. Fails today: no such function.
- `test_drawer.py::test_kept_from_reads_packs_and_chests` — `keptFrom` with the thing in a hero's pack (attuned and not), in a chest, and in neither. Fails today: no such function.
- `test_drawer.py::test_the_first_line_says_nothing_of_a_curse` — the payload of the line written when a thing is told without its curse is exactly `{ was, item: told.name, day }`: no `curse`, no true name, no other key; the second line is `{ was: told.name, item, curse: true, day }`. Fails today: `itemKnownEvent` takes no names and would write the true name.
- `test_drawer.py::test_taken_back_the_old_token_answers_to_nothing` — after `back` with `sure` and a new giving (a new token), `keptFrom` of the record finds nobody and `sayTheCurse` leaves the entry with the old `once` as it is. Fails today: no such functions.
- `test_private.py::test_a_curse_kept_back_reaches_no_player` — through the server: a record with `curse: 'kept'` and `told` is listed to no seat but the DM's; the hero as a player reads it has no word of the curse; and the `item_known` line as a player reads it has no `curse` key and not the true name. It passes today for the record (the lock is old); the rest fails for want of `sayWithout`. Shown failing whole by making `redact_drawer` answer the record in a scratch copy.
- `test_private.py::test_once_stays_in_the_chest_and_goes_with_a_trade` — through the server: a thing with `once` put in the chest is sent to a player without `once` and read back by the DM with it; traded from Ann to Bo it has `once` in Bo's pack and `attuned` off. Passes today (both are as the code stands, `trading.py:190`, `623-625`); held because telling the curse rests on it. Shown failing by adding `once` to what `take` drops in a scratch copy.
- `test_drawer.py::test_only_the_dm_tells_a_curse` — a player's `item_known` line with `curse: true` is refused. Passes today (the type is the DM's); held so it stays. Shown failing by taking `item_known` out of `WORLD_TYPES` in a scratch copy.
- `test_drawer_desk.py::test_two_ways_to_say_it` — in the browser: the sheet with both buttons, the name box shut for a book's name, the line about the book's words and its going when the words are changed, the toast and the row's words after each; pressed again no sheet shows. Fails today: one button and a yes/no.
- `test_drawer_desk.py::test_the_curse_is_told_out_of_the_chest` — in the browser: told without the curse, put in the party chest, the row says the chest has it, Tell the curse tells it there. Fails today: no such button.
- `test_drawer_desk.py::test_words_that_only_speak_of_a_curse_still_ask` — in the browser: Mysterious Deck given veiled, "Say what it is" shows the one sheet with "a curse too". Passes today; held because `curseOf` takes the place of today's test at line 594. Shown failing by leaving `speaksOfCurse` out of `outRow` in a scratch copy.
- `test_drawer_table.py::test_a_cursed_attunement_asks_first` — on the phone: "Cursed." under the name, the ask with its words, "Leave it" leaves it attuned. Fails today: one press ends it.
- `test_events.py::test_the_story_of_a_curse` — the two lines' words. Fails today: `curse` is not read.
- `test_drawer.py::test_older_backups_are_read_and_a_drawer_goes_round_whole` (there already, line 536) gains a record with `curse: 'kept'` and `told`, and an entry with `once`. That part passes today, since nothing cuts a record or a told entry by key; it is shown failing by having the backup's reader keep only the fields 3.12 knew in a scratch copy. New beside it, and failing today for want of the functions: data shaped as 3.12 left it (a told entry with no `once`, a known record with no `curse`) is told to a late holder as before, `keptFrom` finds nobody, and `sayTheCurse` changes nothing.

### Left out on purpose

- What a curse does: Vulnerability, Disadvantage, the berserk save, "cannot doff". The SRD says each curse defines itself (`rules-glossary.md:563`); the app shows the words.
- Stopping a cursed, attuned thing from being dropped, sold or traded. Those end the attunement today with no ask (`tools/trading.py:197-199`). The ask is on the Attune button only; the rest is the table's. The rule line used (`srd/equipment.md:2166`) bars only the Short Rest way of ending; the other ways in that paragraph (100 feet apart for 24 hours, death, another creature attuning) still end it, and the app leaves those to the table as well.
- What each curse rests on. Demon Armor's is on putting it on, Berserker Axe's and the Shield's are on the creature until Remove Curse. The one line on the sheet names the attunement only; the thing's own words say the rest.
- A second lock at the server for a thing told without its curse. See "Who may see what": it would need a mark the players can read.
- Keeping the curse of Mysterious Deck, or of a thing made before this version, back. Their words have no mark; the DM is asked before all is told, as today.
- A curse on a creature (Bestow Curse, a werewolf's): that is a condition's matter, not loot.
- Telling the curse to one holder and not another. All who hold it are told, as with "Say what it is".
- Attuning to a thing that is still veiled. A look gives no Attune button, as 3.11 decided; the DM says what it is without the curse first.
- The app marking by itself that a curse struck on attunement. The drawer shows who is attuned; the DM presses.
- Charges of a book's thing told under another name. None of the four cursed things has any.

---

## LOOT-c. Small heaps of one material, added together

**Built** after 3.12.0, as below. The heaps are listed in the order of the pack: `entry` is the first
of them there, and `more` the others. Of two heaps that are worth the same, the later one stays in the sum.
Two things differ from the text below. The key of several heaps names how much of each goes
(`material:uses:a*1+b*3`), so a pack that changed meanwhile is asked about again. And `tookBy()` no longer
compares two packs by id: `castNow()` says what went (`took`), and a heap without an id gets one when it is used.

Changelog: 3.10.0. Small. No hard-rule file.

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

### What the table gets

**Player side.** The question before a casting counts every heap of the stuff the spell asks for. When no one heap is enough and several together are, it says which heaps go and how much of each. The same for things asked for by the number (four ivory strips, a pair of platinum rings) lying in two entries.

**DM side.** Nothing new to do. The Story's line of the casting names each heap that was used up, as it names one today.

### The rule

The spells chapter is not among the extracts in `srd/`. The spells' own words are in the app's SRD data (`app/data/compendium/spells.json`, field `material`): Stoneskin "diamond dust worth 100+ GP, which the spell consumes"; True Resurrection "diamonds worth 25,000+ GP, which the spell consumes"; Legend Lore "four ivory strips worth 50+ GP each"; Warding Bond "a pair of platinum rings worth 50+ GP each". The price is asked of the stuff, not of one pouch of it, so heaps add up. Where the book asks for one thing ("a diamond worth 300+ GP", Revivify) two small ones do not add up, and that stays as it is (`materials.js:69-70`, test line 211).

From the extracts, only this bears on it: "A Spellcasting Focus is an object that certain creatures can use in place of a spell's Material components if those materials aren't consumed by the spell and don't have a cost specified." (`srd/rules-glossary.md:1325`) It is why a focus never stands in here, which is unchanged.

### Shapes

`findMaterial(pack, part)` keeps its name, its arguments and what it answers for every pack it finds something in today. One field is added to its answer.

- Answer: `{ index, entry, worth, units, more }`. `more` is `[]` or the other entries that go with the first: `[{ index, entry, worth, units }]`.
- The order of looking, in `findMaterial`:
  1. As today: one entry that is enough by itself, the cheapest. `more: []`. Every case that passes today gives the same answer.
  2. New, only when step 1 finds nothing and `part.stuff` is true: every fitting entry whose worth is known, cheapest first, then by its place in the pack; units are taken from each until the price is met. The last entry gives only as many units as are still short (`Math.ceil(short / worth)`). Then one pass back over what was chosen, cheapest first: a unit is given back while the sum without it still meets the price. So two heaps of 40 GP and one of 90 GP for a price of 100 GP give one of 40 and the 90 (130), not all three (170). An entry left with no unit drops out of the answer.
  3. New, only when step 1 finds nothing, the part is not stuff and `part.n > 1`: every fitting entry worth the price each, cheapest first; units are taken until `n` are found.
  4. As today: an entry nobody knows the worth of, alone. It is never added to others, since nobody can say what the sum is.
- `takeMaterials(pack, parts)` (`materials.js:95`): `used` gets one `{ name, qty }` for each entry that gave, and `without()` (line 86) is run for each, highest index first so that no index moves under another.
- `castNow()` (`casting.js:86`; the question is made at line 117): still one question for one part. Its key names every entry: `material:uses:<id>+<id>`, in pack order. It carries `item`, `units` as today and `more`.
- `questionWords()` (`casting.js:174`; the words of a thing used up are lines 185-189): with `more`, each heap is said, joined as `listed()` joins (line 171).
- `tookBy()` (`casting.js:146`) already compares the whole pack before and after by id, so taking a casting back gives each heap back. No change.

### Who may see what

Nothing is hidden here and nothing new is sent. One thing must go on holding: a veiled thing is never used up, alone or as part of a sum (`materials.js:57-58`, `fits()`), because the drawer would go on saying somebody holds it. Step 2 and 3 pass every entry through the same `fits()`.

### Files touched

- `app/core/materials.js` (`findMaterial`, `takeMaterials`, `without`)
- `app/core/casting.js` (`castNow`'s question at 117, `questionWords` at 174-190)
- `tests/test_casting.py`
- Hard-rule files: **none.**

The checks design does not touch these two files. Its crafting counts raw materials as coin.

### Tests

- `test_casting.py::test_which_one_goes` (there, line 204): the sixth case, line 215 (its expected value is in line 223), changes from `None` to the two heaps `[0, 3, 3000]` with `more` of `[1, 1]`. It is the line that holds the old behaviour, so it fails on today's code once changed. Every other expected value in that test stays; that they stay is the proof that step 1 answers as before.
- `test_casting.py::test_small_heaps_are_added_together` — two and three heaps; the cheapest goes first; the last gives only what is short; two of 40 GP and one of 90 GP for 100 GP give one of 40 and the 90; heaps that fall short together find nothing; a heap of unknown worth is not added in. Fails today: each answers null.
- `test_casting.py::test_things_asked_for_by_the_number_in_two_entries` — Legend Lore's four ivory strips as 3 and 1, Warding Bond's rings as 1 and 1; a strip worth less than 50 GP is not counted. Fails today: null.
- `test_casting.py::test_one_thing_is_still_one_thing` — two diamonds of 150 GP for Revivify find nothing. Passes today; held so the new steps cannot loosen it. Shown failing by dropping the `part.stuff` test from step 2 in a scratch copy.
- `test_casting.py::test_a_look_is_never_part_of_a_sum` — a veiled "Diamond Dust" beside a plain one that is short: nothing found, the look untouched. Passes today for one entry (line 225); the sum is new. Shown failing by letting step 2 skip `fits()` in a scratch copy.
- `test_casting.py::test_both_heaps_go_and_both_come_back` — `castNow` with a yes: the pack, `used` with two lines, the one key; then `tookBy` names both. Fails today: the question is "missing".
- `test_cast_screen.py::test_the_question_names_each_heap` — in the browser: the words of step 2 above. Fails today: "There is none in your pack."

### Left out on purpose

- Joining the entries in the pack into one. They may differ in price and in name; the pack is the player's.
- Choosing which heaps go. The cheapest go first, as the cheapest single thing does today.
- Always spending the very least. After the pass back no unit goes that could have stayed, but another choice of heaps may now and then cost a little less (heaps of 30, 30, 30 and 70 GP for 100 GP: 30+30+30+70 is cut to 30+70, which is the least here; with odder prices it may not be). Finding the least every time is a search over every choice of heaps; the pack does not need it.
- Adding small single things into one ("two diamonds of 150 GP"). The book asks for one.
- Materials in the party chest or in another hero's pack.
- A heap nobody knows the worth of, as part of a sum.

---

## FIGHT-A1. A failed save sets the condition by itself

**Built, the rest after 3.15.0.** The design below was written on 3.12.0. Since then:

- Built, in another shape than below: a called save carries one or two conditions
  with their end (`call.puts`, not `cond` and `condEnds`), a monster's save fills
  them in (`failureDoes()`), they land with Apply on whoever failed, on a hero's
  sheet and in the Story too, whoever is immune is left out and named, and the
  DM is told who failed. The two-condition stat blocks are read. "none" in the
  form does what the tick below did.
- Built with FIGHT-A2 and FIGHT-B: who cannot have it is said on the card before
  the roll, an immunity laid by a spell counts, and `owedCasts()` with its line.
  The fight keeps how each cast's save ended (`casts`, taken out for a player in
  `tools/table.py`), so the line says who has the condition, or that nobody failed,
  and the DM can put it away. The caster still closes the spell on their own phone.
- Built after 3.15.0: a player's own spell (`onFail` and `only` in `effects.json`,
  `laysOf`, `layFailed`). The phone still asks "Who gets it?", with "Leave it to the save" first, because
  closing that question is how a cast is taken back; it goes away when the DM's Apply has given it.
- Built after 3.15.0: an attack with a save inside it, and the save repeated each turn. `docs/COMBAT.md` has both.

Changelog: 3.10.0. Middle, the largest of the fight items. No hard-rule file. After the checks' guard (`effects.json`) and phone hand (`cast.js`).

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

### What the table gets

**DM side.** A save that came from a cast, or from a monster's own save
action, knows what a failure brings. The card says so before anybody rolls. On
Apply (or Done) everybody who failed has it: a foe as an effect on its line,
held by the caster's Concentration and ending with it; a hero as a condition
on their sheet. Nothing more is pressed. A tick turns it off for this one
save. One who is immune, or whom the spell is not for, gets nothing and is
named under "Yours to settle".

**Player side.** For a spell whose first failed save *is* the effect (Hold
Person, Charm Person, Fear), and that the DM was asked about, the caster is no
longer asked "Who gets it?": the save decides. Their sheet says the spell is
paid for and waits, as it does today, until the DM applies the save. Every
other spell asks "Who gets it?" as today: one with a choice (Blindness or
Deafness), one whose save is not made at the cast (Stinking Cloud), one whose
effect does not hang on the save (Spirit Guardians). A hero who failed a
monster's save sees the condition on their own sheet and in the Story.

### The rule

- `srd/rules-glossary.md:1376`, Saving Throw Effect Notation: "If an effect
  forces a saving throw, the effect's entry starts by identifying the kind of
  saving throw required and then provides the save's DC, a description of which
  creatures must make the save, and what happens on a failed or a successful
  save."
- `srd/rules-glossary.md:909`: "If you have Immunity to a damage type or a
  condition, it doesn't affect you in any way." So before the app says
  somebody is Charmed, it looks.
- The spells are not in the scratch SRD folder (it holds the chapters, not the
  spell list). The app's own copy, `app/data/compendium/spells.json`, source
  "SRD 5.2.1":
  - Hold Person: "Choose a Humanoid that you can see within range. The target
    must succeed on a Wisdom saving throw or have the Paralyzed condition for
    the duration. At the end of each of its turns, the target repeats the save,
    ending the spell on itself on a success."
  - Spirit Guardians: "Any other creature's Speed is halved in the Emanation",
    and the save is for the damage only. A failed save is **not** what slows.
  - Stinking Cloud: "Each creature that starts its turn in the Sphere must
    succeed on a Constitution saving throw or have the Poisoned condition
    until the end of the current turn." The save is not at the cast.
- So "whoever fails gets it" is true of some `harm` entries and false of
  others, and no rule in the data says which. **This design marks them by
  hand**, one by one, from each spell's text (`onFail`, below). An entry that
  is not marked is left to the player, as today.
- **House choice:** a condition from a monster's save action is laid with the
  end the stat block gives only when that end is "until the start/end of its
  next turn" (the app has that timer already). Any other end ("until the web
  is destroyed", "repeats the save") is prose the app does not read; the
  condition is "until removed" and the DM ends it on the line, as now.

### Shapes

Existing ones, with what is added in **bold**.

- `app/data/effects.json`: **`"onFail": true`**, or
  **`"onFail": { "only": ["humanoid"] }`** for a spell that names the kind of
  creature it is for (a stat block's `type`, lower case). Only on an entry
  that has `spell` and `harm`, no `choices`, no `amount`, and whose spell asks
  a save at the cast. A test walks every marked entry and holds those five
  things.
  - Marked at first (each read from its text): `hold-person` (humanoid),
    `hold-monster`, `charm-person` (humanoid), `charm-monster`, `fear`,
    `banishment`, `dominate-person` (humanoid), `dominate-beast` (beast),
    `dominate-monster`, `suggestion`, `mass-suggestion` ("must succeed on a
    Wisdom saving throw or have the Charmed condition").
  - Not marked, and why: `spirit-guardians`, `stinking-cloud`, `web`,
    `storm-of-vengeance` (the save is not at the cast, or does not decide the
    effect); `sleep` (two saves); `bestow-curse`, `blindness-deafness`,
    `contagion`, `divine-word`, `eyebite`, `flesh-to-stone`, `imprisonment`,
    `prismatic-spray`, `hex`, `symbol`, `antipathy-sympathy`,
    `power-word-stun` (a choice the caster makes: `_from_spec`,
    `tools/giving.py:809-812`, refuses a gift without it, "Say which for
    Blindness/Deafness.").
  - The other `harm` entries with a spell (84 `harm` entries in all, counted
    from the file) stay unmarked until somebody has read the spell. Unmarked
    is today's behaviour, so nothing breaks by waiting.
- A waiting cast, from `openAsks(events, fight)` in `fight.js`:
  `{ id, characterId, spell, ask, `**`act, level`**` }`. `act` is
  `ev.payload.act` when it is a string, else null: the name of the payment the
  caster still owes (`castEvent()` in `casting.js:237` writes it; `owe()` in
  `owed.js`). `level` is `ev.payload.level` when it is a whole number from 0
  to 9, else null: the slot the cast line names.
- `callFrom(open, { targets, inAura })`: `from` becomes
  `{ event, spellId, characterId, `**`act, level`**` }`.
- `newCall({ ..., `**`cond = null, condEnds = null`**` })`: the call keeps
  `cond`, one of the condition names of `core/conditions.js` or null, and
  `condEnds`, `{ at: 'start' | 'end' }` or null. For a save called by hand or
  from a stat block.
- The call while it lives: **`from.gave`** (true once anybody got the effect;
  it goes out with the desk's next write of the fight, so a reload keeps it),
  **`lays`** (false when the DM unticked it; left out means yes).
- `readActions(monster)`: a `save` action also has **`cond`** and
  **`condEnds`**, read from the first failure sentence only:
  `/_(?:First )?Failure:_[^_]*?\bhas the (\w+) condition/i`, kept when it is a
  condition name **and the failure text names no other condition**; `condEnds`
  when the same sentence goes on "until the (start|end) of its next turn".
  Anything else is null and the DM picks in the form.
  - Counted from `monsters.json` with that pattern: 75 actions of kind `save`
    match (the first draft said 77); 13 of them name another condition in the
    failure text (Chuul: "has the Poisoned condition ... While Poisoned, the
    target has the Paralyzed condition"; Behir, Kraken, Tarrasque and others)
    and read as null; a Rakshasa's "has the Frightened and Incapacitated
    conditions" does not match at all and reads as null; 28
    carry an "until the start/end of" end.
  - An attack that has a save inside it (Ghoul's Claw, Ghast, Cockatrice,
    Death Dog, Homunculus, Pit Fiend, Otyugh, Bearded Devil and the five
    lycanthropes: 13 actions) is kind `attack`: `readActions` tests the attack
    pattern first (`fight.js:214-218`). It gets no `cond`. See "Left out".
- New, pure, in `fight.js`:
  - `failedOf(call, done) -> [combatant id]`: those of `done`
    (`settleCall()`'s answer) whose `pass` is false.
  - `laysOf(call, catalogue) -> { key, name, conds, only } | { cond, ends } | null`:
    the entry of `call.from.spellId` in `effects.json` with `onFail` (and so
    `harm`, not `hidden`, no `choices`, no `amount`); `conds` are the
    conditions of its `condition` rules, `only` the kinds from `onFail`. Else
    `call.cond` with `call.condEnds`. Else null. Null when
    `call.lays === false`.
  - `notFor(row, lays, { statOf, lain, immune }) -> text | null`: why this one
    gets nothing. "immune to Charmed" when a condition in `lays.conds` (or
    `lays.cond`) is among the stat block's `immunities` (split at `;` and `,`
    as `neverTires` does, `fight.js:629`), among what was laid on the row
    (`laid.js:22`, `condition_immunity`) or, for a hero, among
    `immune(row)`, the sheet's `conditionImmunities` (`derive.js:134`).
    "not a Humanoid" when `lays.only` is set, the row has a stat block and its
    `type` is not in it. A row with no stat block and no sheet is not judged:
    the DM picked it.
  - `landingOf(from, caster, fight, heroes) -> 'first' | 'later' | 'none'`:
    - `'first'` when `from.act` is set and the caster's `toGive` still holds it;
    - `'later'` when `from.gave`, or an effect whose id starts with
      `${from.act}-` lies on a row or a hero (what `whoGot` in
      `effects.js:252` reads; an older phone that gave it first is seen
      here), or `from.act` is null (B's early cast, or a cast that owed
      nothing);
    - `'none'` otherwise: the caster took it back, or said "Nobody".
  - `owedCasts(events, fight, heroes) -> [{ id, characterId, spell }]`: the
    casts of this fight whose id is in `fight.asked`, that are not the open
    call's, and whose `act` the caster's `toGive` still holds. What was
    applied, or put away, and never given.
- New in `runner.js`:
  - `async function layFailed(call, done) -> { name, to: [name], kept: [{ name, why }] } | null`.
    Called from `applyCall()` after `landAll()` has come back, **not** inside
    `landAll()` (see "Where this meets the saving design"). Never throws: what
    it could not do is a toast. In this order:
    1. `lays = laysOf(call, catalogue)`; ids = `failedOf(call, done)` without
       those for whom `notFor()` answers. Nobody left: go to step 5.
    2. With `{ cond }`: `await addEffect(id, cond, ends && { at: ends.at, whose: id, turns: 1 })`
       for each id (existing, `runner.js:1254`; a hero's goes on the sheet
       through `setHeroCondition`, which writes `condition_gained`). Done.
    3. With `{ key }`: read the caster's record anew (`db.get`), and
       `landingOf()`:
       - `'none'`: lay nothing. "Mira took Hold Person back."
       - the spec is held (`concentration`, and not freed at this level) and
         the landing is `'later'`, and the caster's `concentration` is not the
         spec's name: lay nothing. "Hold Person was not put on Goblin 2: Mira
         is not concentrating on it any more."
       - `'first'` and the owed entry's `held` is not the caster's
         `concentrationId` (the server's test at `serve.py:1853`): the same
         words, without asking the server.
    4. One act through `hand(ask, ownRows())` of `core/hand.js` (`ownRows()`
       is what the Stage already passes at `runner.js:1670`, so it also works
       with no table open, where `hand()` needs the screen's own rows,
       `hand.js:199-212`):
       `{ act, do: 'give', key, by: from.characterId, level, to: ids.map((row) => ({ row })) }`.
       `act` is `from.act` for `'first'` and `newAct()` for `'later'`.
       `level` is the owed entry's `level` for `'first'`, else `from.level`;
       left out when neither is known. For a held spell the server puts the
       casting's own slot in its place (`serve.py:1861`); for one that is not
       held (Mass Suggestion, Bestow Curse from a level 5 slot) this is the
       only place the slot comes from. The DM may give at any level, so
       nothing new is trusted.
       - The refusal "That was already asked by somebody else."
         (`tools/together.py:62`, an older phone gave it under the same act
         from another seat) is read as "given already": no red toast, the
         fight is read again.
       - Any other refusal: "Hold Person was not put on Goblin 2: " and the
         server's words.
       - Then `state.call.from.gave = true` when the call is still open.
    5. Nobody got it: when the call is over (`state.call` is null after the
       landing), the landing was `'first'` and nothing was given: the caster
       owes nothing more and nothing goes back.
       `changeRecord('characters', ..., (c) => given(c, act))` and the lines of
       `nowOver(one)`, exactly what `closed()` in `effects.js:281-286` does
       for "Nobody: it missed, or they saved".
- In `modes/sheet/cast.js`: `castIt()` answers `{ ...done, asked }`, true when
  an `ask` was written and a fight runs. `castOnce()` does not call
  `fx.choose()` when `one.spec.onFail && done.asked`; what was paid stays owed
  (`toGive`), as it already does between the payment and the gift. For every
  other spell `castOnce()` is as it is.

No new record, no new Story line type, no new route.

### Who may see what

- `cond`, `condEnds`, `lays`, `from.act`, `from.level`, `from.gave` are on
  `fight.call`. A phone is sent a call through `_player_call()`
  (`tools/table.py:827-846`), which copies
  `id, ability, label, showDc, dc, targets, answers` and nothing else. So the
  new fields are refused by what is already there, and it fails closed: a
  field nobody named is not sent. A test holds it.
- The effect on a foe goes to phones through `giving.for_players()`
  (`table.py:895-897`), as any effect on a foe does now. That a foe is immune
  is said on the DM's card only; a phone sees that the foe has no effect, as
  it would at a table without the app.
- Only the DM gives in another's name: `serve.py:1851` refuses a player with
  "You can only give from your own hero." (403). A player cannot lay a harmful
  effect on a hero: "Only the DM lays that on a hero." (403, `serve.py:1891`).
  Both exist; the design leans on them and changes neither.
- A player's `act` and `level` in the cast line are their own word. A made-up
  `act` can only make the desk read "took it back" and lay nothing. A made-up
  `level` reaches only a spell that is not held, and the DM's gift may have
  any level anyway; the server holds it to 0-9 and to the spec.
- With an older phone page the player is still asked "Who gets it?". If they
  gave it first, the desk sees the effect by its id (`landingOf`), gives the
  rest under a new act, and the server's twin rule (`lay()`,
  `giving.py:1106`: one from the same giver by the same name takes its place)
  keeps anybody from having it twice.
- **A hole this design does not close.** In `serve.py` `_lay`, the DM's gift
  of a held spell whose caster does not concentrate on it is laid with no
  `hold` (the refusal at 1907-1913 is `elif not dm`). `layFailed` looks first
  (step 3), so the hole is open only for the moment between that look and the
  server's answer: the caster presses "Take it back" in that moment. Closing
  it for good is one line in `serve.py`, a hard-rule file; see "Decisions for
  the user".

### Where this meets the saving design

`notyet-saving.md` (the group
"saving") splits `landAll()` into `landTogether()` / `landOneByOne()` with one
server act for the fight, the sheets and the Story. So that the two hands do
not both rewrite `landAll()`, this design leaves `landAll()` alone and calls
`layFailed()` from `applyCall()` once the landing, whichever it is, has come
back. The laying is a second act, after the land, on purpose: the land act is
`serve.py`'s and stays what that design made it.

What a reload between the two leaves, said plainly: the hit points are
landed, the save is closed, nothing is laid, and the caster's sheet still says
"Hold Person is paid for, and nobody has it yet." with "Give it". The DM is
told: `owedCasts()` puts a line on the desk, read from the Story and the
heroes, with no new field.

### The steps, in words (the tests name them as FLOW and a number)

A cast (Hold Person, two goblins and an ogre):

1. Mira taps Hold Person, picks the slot, agrees. Her phone says:
   **"Hold Person cast at level 2. The DM is asked: WIS save DC 15, 1 target. Whoever fails is held by it."**
   No sheet "Who gets it?" opens. Under Effects: "Hold Person is paid for, and
   nobody has it yet." with "Give it" and "Take it back", as today.
2. The DM's desk: **"Mira cast Hold Person: WIS save DC 15, 1 target"**, "Ask
   for the save" / "Nothing to ask" (unchanged).
3. The DM presses "Ask for the save", ticks Goblin 2, presses "Ask 1".
4. The card: "Wisdom save, DC 15: Hold Person" and under it, new:
   a ticked box **"Whoever fails has Hold Person from Mira on them"**.
5. The app rolls for the goblin. Its line: "Goblin 2 · 9: failed ·
   **Hold Person**".
6. The DM presses "Done". Toast:
   **"1 failed, 0 made it. Hold Person from Mira is on Goblin 2."**
   The goblin's line shows the chip "Hold Person" and Paralyzed with it.
7. Mira's phone: the Effects panel now reads "Your Hold Person is on
   Goblin 2." (existing words, `effects.js:581`).
8. Everybody made it: toast **"0 failed, 1 made it. Hold Person reached nobody."**
   Mira's panel loses the "paid for" line; the slot stays spent.
9. The DM ticked the Ogre (a Giant). Its line on the card says, before any
   roll: **"Yours to settle: not a Humanoid"**. It fails. Nothing is put on
   it. Toast: "1 failed, 0 made it. Hold Person was not put on Ogre: not a
   Humanoid." The DM who rules otherwise gives it by hand on the line.
10. A Ghoul fails Charm Person (its stat block: immune to Charmed): the card
    said **"Yours to settle: immune to Charmed"**, and nothing is put on it.
11. Mira pressed "Take it back" while the card was open. The DM presses
    "Done": the hit points, if any, land; nothing is laid. Toast, warn:
    **"Mira took Hold Person back."**
12. Two landings: Goblin 2 failed and has it. Before Goblin 3 answers, Mira is
    hit and loses Concentration; Goblin 2's effect ends as now. Goblin 3
    fails, the DM presses "Done". Toast, warn: **"Hold Person was not put on
    Goblin 3: Mira is not concentrating on it any more."**
13. The DM pressed "Nothing to ask": nothing is laid. Mira still has "Give it"
    and "Take it back". The desk says, quietly, above the order:
    **"Mira's Hold Person is paid for, and nobody has it yet."**
14. The DM's page was reloaded in the moment after "Done" and before the
    effect was laid: the same line as in 13. Mira gives it from her sheet
    ("Give it"), or the DM gives it on the goblin's line.
15. Mira casts Blindness/Deafness (a choice): her phone asks "Who gets it?"
    and "Blinded or Deafened?" as today. The desk card has no "Whoever fails"
    line. The same for Spirit Guardians, Stinking Cloud and Sleep.
16. Kim (a hero, charmed into the goblins' side) is ticked and fails: Kim has
    Hold Person on the sheet, from Mira, held by her Concentration, and the
    Story says "Got an effect: Hold Person from Mira". The server lets the DM, and only the DM,
    lay it.

A monster's save action (a Giant Spider's Web, a hero):

1. The DM presses "Web". The form opens filled in (Dexterity, DC 13); new
   field **"On a failure"** with a list: "nothing more" and the condition
   names. It is set to "Restrained" because the stat block says "_Failure:_
   The target has the Restrained condition until the web is destroyed".
2. "Ask 1". The card: **"Whoever fails is Restrained"** (ticked).
3. Kim's phone asks for the save as today and is told nothing about the
   condition.
4. Kim fails. The DM presses "Apply to 1". Toast:
   **"1 failed, 0 made it. Kim Ironhand is Restrained."** Kim's sheet shows
   Restrained, and the Story: "Gained a condition: Restrained".
5. The DM ends it on Kim's line when the web is destroyed.
6. A stat block that says "until the end of its next turn": the card reads
   **"Whoever fails is Poisoned until the end of their next turn"**, and the
   condition goes by itself then (the existing timer of `addEffect`).
7. A Rakshasa's Baleful Command names two conditions: "On a failure" is set to
   "nothing more" and the DM picks, or leaves it.

### Files touched

- `app/data/effects.json`: `onFail` on the entries named above
- `app/core/fight.js`: `openAsks`, `callFrom`, `newCall`, `readActions`, new `failedOf`, `laysOf`, `notFor`, `landingOf`, `owedCasts`
- `app/modes/dm/runner.js`: `applyCall`, new `layFailed`; `landAll` is **not** changed
- `app/modes/dm/fightdesk.js`: the save form ("On a failure"), the card (the tick, the row's words, "Yours to settle"), `castLines` (the still-owed line), the toast
- `app/modes/sheet/cast.js`: `castIt`, `castOnce`, `dmWords`
- `docs/COMBAT.md`, `CHANGELOG.md`
- New tests: `tests/test_fails.py`
- **No hard-rule file.** `tools/table.py` and `serve.py` are read, not changed.
  No new file under `app/`, so `sw.js` and `index.html` stay.

### Tests (`tests/test_fails.py`)

Each fails today for the reason given, or is marked **passes today** with the
way to see it fail (house rule: a new test is shown failing on the base; where
the code was right and only untested, it is broken on purpose in a scratch
copy).

1. `test_a_cast_that_waits_names_what_is_owed`: `openAsks` gives `act` and `level`. Today the keys are not there.
2. `test_what_a_failure_brings`: `laysOf` for a call from `hold-person` gives `{ key: 'hold-person', conds: ['Paralyzed'], only: ['humanoid'] }`; for `fireball`, `spirit-guardians`, `stinking-cloud`, `sleep` and `blindness-deafness` null; for `cond: 'Poisoned'` that; for `lays: false` null. Today `laysOf` does not exist.
3. `test_every_marked_entry_is_sound`: each entry with `onFail` has `spell` and `harm`, no `choices`, no `amount`, and `askOf` gives a save for its spell. Today no entry is marked, so it is written to fail on an empty list.
4. `test_a_stat_block_says_the_condition`: `readActions` of a Giant Spider gives `cond: 'Restrained'`, `condEnds: null` on Web; an action with "until the end of its next turn" gives `condEnds: { at: 'end' }`; a Rakshasa's Baleful Command and a Chuul's Paralyzing Tentacles (two conditions each) and a Ghoul's Claw (an attack) give no `cond`. Today no `cond`.
5. `test_a_phone_is_told_nothing_of_it`: `table.redact_encounter` of a fight whose call has `cond`, `condEnds`, `lays`, `from.act`, `from.level`, `from.gave` holds none of those words for a player. **Passes today** (the whitelist). To see it fail, add `cond` to the tuple in `_player_call` in a scratch copy.
6. `test_the_one_who_failed_has_it_and_the_one_who_saved_has_not` (browser, a table, DM and a phone): cast Hold Person from the phone, ask two goblins, one fails, Done. The record `encounters/current` has the effect on that row with `hold.by` the caster; the other row has none; the caster's `toGive` is empty. Today `effects` stays empty and `toGive` keeps the act.
7. `test_the_phone_is_not_asked_who_gets_it`: after the cast no sheet with "Who gets it?" is on the phone, and the toast ends "Whoever fails is held by it." Today the sheet opens.
8. `test_a_spell_with_a_choice_still_asks_the_phone`: Blindness/Deafness in a fight: the sheet "Who gets it?" opens, and the desk card shows no "Whoever fails" line. **Passes today.** To see it fail, take the `onFail` test out of `castOnce` in a scratch copy (so every `harm` spell skips the sheet).
9. `test_all_of_them_saved`: the caster's `toGive` is empty, the slot is still spent, the Story has no "what it cost is back". Today `toGive` keeps the act.
10. `test_two_landings_of_one_save`: one foe answers and is applied, the second later. Both have the effect, the second under another act. Today neither.
11. `test_taken_back_while_the_card_is_open`: the phone presses "Take it back", the DM presses Done: no effect on the row, the toast names it, the slot is back. **Passes today** in its first half (nothing is laid today). To see it fail, drop the `'none'` branch of `landingOf` in a scratch copy: the goblin is then Paralyzed with no `hold`.
12. `test_concentration_lost_between_two_landings`: as FLOW 12; the second row has no effect. **Passes today** (nothing is laid). Broken on purpose the same way, without the Concentration test of step 3.
13. `test_one_who_is_immune_gets_nothing`: a Ghoul fails Charm Person, an Ogre fails Hold Person: no effect on either, and the card names why. `notFor` alone: a hero whose sheet has `condition_immunity` Charmed. Today `notFor` does not exist; the browser half **passes today** and is broken by making `notFor` answer null.
14. `test_a_hero_who_failed_a_players_spell`: FLOW 16: the hero record has the entry with `hold.by` the caster. Today nothing.
15. `test_a_monsters_save_puts_the_condition_on_the_sheet`: a hero fails a save with `cond`; the hero record has it and the Story has `condition_gained`. Today neither.
16. `test_until_the_end_of_their_next_turn`: a call with `condEnds`; after the target's next turn ends the condition is gone. Today no condition.
17. `test_unticked_it_lays_nothing`. **Passes today.** Broken by making `laysOf` ignore `lays`.
18. `test_an_older_phone_gave_it_first`: the gift with the same act was posted from the phone's seat before Apply; after Apply the row has one entry, not two, and the DM sees no red toast. **Passes today** in its count (nothing is laid). It guards `landingOf`'s look at the ids and the reading of "That was already asked by somebody else." (`together.py:62`: the DM's seat is another seat, so the server refuses; it does not answer `again`). Broken by making `landingOf` answer `'first'` always.
19. `test_with_no_table_open` (browser, one screen): the Stage alone, a hero's cast, a foe fails: the effect is on the row. Today nothing. Guards `hand(ask, ownRows())`.
20. `test_a_higher_slot_without_concentration`: Mass Suggestion (no Concentration, `longer` by slot) cast at level 7: the entry on the row has `level: 7` and the longer time. Today nothing is laid; without `level` in the ask it would be laid at level 6 (`giving.casting`, `tools/giving.py:663`, answers only for a spell the hero concentrates on).
21. `test_reloaded_after_apply_the_desk_says_what_is_owed`: `owedCasts` gives the cast; the desk shows the line. Today `owedCasts` does not exist.

### Left out on purpose

- The save a target repeats at the end of each of its turns. The DM takes the
  effect off on the line ("Take it off").
- An end for a monster's condition other than "until the start/end of its
  next turn".
- **An attack with a save inside it** (Ghoul's Claw and twelve more). The save
  comes after a hit, and the attack box has no "Ask for the save" today. It is
  a change to the attack box, not to the save; see "Decisions for the user".
- A second thing a failure brings beside a condition (pushed 10 feet, Speed 0,
  a second failure that petrifies). The DM does it.
- Spells with an attack roll: there is no save, the player is asked who was hit
  as today.
- A spell with a choice, with an amount, with a save that is not at the cast,
  or simply not yet marked `onFail`: nothing is laid, the player gives it as
  today.
- Who a spell is for beyond its kind of creature ("a creature you can see",
  "that can hear you"): the DM unticks.
- No fight: the phone asks as today.

---

## FIGHT-A2. Who stands near a Hobgoblin Captain

**Built (3.15.0)**, tests in `tests/test_fails.py`. One change: the form keeps
no list of its own (`draft.inAura` is gone). The form and the button read and
write the one set of the page, so they cannot disagree. Each mark remembers which
captains were named when it was pressed, and holds while they all stand and are able.

Changelog: 3.10.0. Small. No hard-rule file. Same hand as FIGHT-A1 or FIGHT-B (`fightdesk.js`).

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

### What the table gets

**DM side.** The DM says once who stands within 10 feet, and it holds for the
fight: for every save and, new, for every attack roll, which now reads "by the
rules: advantage (Aura of Authority)" without the box being changed by hand.
One press changes it when somebody moves.

**Player side.** Nothing. Where a foe stands by its captain is not theirs.

### The rule

- `app/data/compendium/monsters.json:9756` (SRD 5.2.1, Hobgoblin Captain),
  Aura of Authority: "While in a 10-foot Emanation originating from the
  hobgoblin, the hobgoblin and its allies have Advantage on attack rolls and
  saving throws, provided the hobgoblin doesn't have the Incapacitated
  condition."
- The SRD measures the 10 feet. The app cannot: a token's place is a share of
  a picture, a map has no feet, and many fights have no map at all. **That the
  DM says it is a house choice**, and it stays one here. This design removes
  the saying it again and again, and the attack rolls it never reached.

### Shapes

- In `fightdesk.js`, beside `aims` and `edges`: `const near = new Map()`,
  fight id -> `Set` of row ids. Page memory, like the other two: not in the
  record, not sent anywhere.
- `nearNow() -> [row id]`: the set of this fight, without rows that left.
- `newDraft()`: `inAura: new Set(nearNow())`. A press in the form writes both
  the draft and `near`.
- `ruleOf(c, monsters)`: passes `inAura: nearNow()` to `traitEdge()`
  (`fight.js:675`, which already gives `attack` for it).
- The attack box: the line "Advantage within 10 feet of ..." becomes a button
  with `aria-pressed`.
- `fight.js` is not changed.

### Who may see what

Nothing leaves the DM's page, so there is nothing for the server to refuse.
This is why it is page memory and not a field of the fight: `redact_encounter`
takes named keys *out* (`table.py:881`), so a new key on the record would go
to every phone until somebody remembered to name it. A reload forgets the set.
On the next save card each hobgoblin's line then says "Yours to settle: Aura
of Authority" (`leftToDm`, `fight.js:755-757`, drawn at `fightdesk.js:307`:
it needs a call, so it is on a save card only). An attack shows just the
button, not pressed.

### Files touched

- `app/modes/dm/fightdesk.js` only. No hard-rule file.
- `docs/COMBAT.md`, `CHANGELOG.md`.
- Tests: one class added to `tests/test_fails.py`.

### Tests

1. `test_said_once_it_holds_for_the_next_save` (browser): tick Hobgoblin 1 in one save, drop it, open another: it is ticked. Today the new form is empty.
2. `test_an_attack_near_the_captain_rolls_two`: press the button; the roll line says "by the rules: advantage (Aura of Authority)". Today there is no button and `ruleOf` gives no rule.
3. `test_a_captain_who_cannot_act_gives_nothing`: with the captain Stunned the button is not there and the rule is gone. **Passes today** (no button and no rule today). It guards `auraHolds`; to see it fail, make `nearNow()` ignore `auraKeepers` in a scratch copy.
4. `test_no_phone_hears_of_it`: the fight a phone reads after the presses equals the one before. **Passes today**; it guards the choice of page memory. To see it fail, write `near` into `snapshot()` in a scratch copy.
5. `test_after_a_reload_the_attack_button_is_not_pressed`: and the next save card says "Yours to settle: Aura of Authority". **Passes today** in its second half; the first half has no button today.

### Left out on purpose

- Measuring it. See "Decisions for the user".
- Keeping it over a reload.
- A paladin's Aura of Protection: that is a player's effect with its own
  giving (`effects.json:12`).

---

## FIGHT-B. A cast made just before the fight is kept for it

**Built (3.15.0)**, tests in `tests/test_fails.py`. Beyond the design:

- The page also listens for casts while the DM is on another of their screens.
  Else a cast of an hour ago would count as new when they come back to the Stage.
- What the page wrote itself is noted at once: the server does not tell it back.
- One taken back is known at the press of Start, not only at the next line heard.
- One the DM has seen to is not taken along by a second fight within the ten minutes,
  nor by another window of the DM's: on their other screens each hears the fight's `asked`.
- One the server had before the fight, and the page hears only after Start, is taken
  along (`hearsLate()`), until a minute after the table has the fight. Else "I cast,
  roll Initiative" lost the cast on a slow network.
- Known limit: a second window that was offline or asleep during the whole first fight
  did not hear what was seen to there, and may offer it again.
- Known limit: a page read again in the moment after Start does not take a late one along.
- Known limit: a computer that slept hears a cast when it wakes, and counts from
  then. The DM presses "Nothing to ask".

Changelog: 3.10.0. Small. No hard-rule file. Can be built now.

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

### What the table gets

**DM side.** A spell that asks a save, cast in the ten minutes before the DM
pressed Start while the DM's page was open, waits on the desk of the new fight
like any other, marked "before the fight". "Nothing to ask" puts it away.

**Player side.** Nothing changes on the phone. With no fight it still says
"Tell the DM: WIS save DC 15", which is still true: the DM may never start one.

### The rule

The SRD has none: it does not know of an app, and a spell cast before
Initiative is simply cast. **House choice:** ten minutes, short enough that a
spell from the last scene is not offered, long enough for "I cast, roll
Initiative".

**One clock only.** A cast's `ts` is the phone's own clock
(`app/core/events.js:176`; the server fills in only a missing one,
`serve.py:3223`). The first draft compared it with the DM's clock at Start; a
phone two minutes fast would have been dropped, one nine minutes slow would
never wait. The checks design records the same mistake
(the settled checks design, line 42). So no time is compared across devices: the DM's page
notes, by its own clock, when it first *heard* each cast.

### Shapes

- `runner.js`, page memory: `const heardAt = new Map()`, event id -> the DM's
  `Date.now()` when `hearCasts()` (`runner.js:1539`, which already runs on the
  DM's page "fight or no fight") first saw a `spell_cast` with no `fightId`.
  - The first hearing after the page was opened notes every cast it finds as
    heard at 0 ("was there before"): a page opened a minute ago cannot say
    when they were cast, so none of them waits. Fails closed.
  - At most `ASKED_KEPT` ids are held; older ones are dropped.
- `fight.js`: `export const EARLY_MS = 10 * 60 * 1000;` and, pure,
  `earlyOf(heardAt, now) -> [event id]`: the ids heard in
  `now - EARLY_MS .. now`.
- The fight record: **`early`**, a list of at most 20 event ids, written once
  where `fightId` is made (`runner.js:921`) from `earlyOf(heardAt, Date.now())`,
  kept in the snapshot (`runner.js:~184`) and read back (`~204`), cleared with
  it (`~101`). No time is stored.
- `openAsks(events, fight)`: a line counts when
  `ev.fightId === fight.fightId`, **or** it has no `fightId` and its id is in
  `fight.early`. Such a one has **`early: true`**. Everything else of
  `openAsks` holds for it: not taken back, not in `fight.asked`, not the one
  being asked, a sound `ask`. `ev.ts` is not read.
- A fight with no `early` (begun on an older page) keeps none: fails closed.
- `castLines()` in `fightdesk.js`: the words for `early`.
- Nothing on the server: it already holds every `ask` to its caster and to a
  DC that hero could have, fight or no fight (`table.py:2537-2540`).

### Who may see what

- `early` reaches the phones with the fight (`redact_encounter` takes named
  keys out, and this is not one of them). It holds the ids of Story lines of
  casts, lines a phone that may see the cast has already. It says nothing the
  table did not see happen. It is not a secret.
- A player's page cannot put a cast into `early`: the DM's page writes the
  fight, and the id gets in only when the DM's page heard the line arrive. A
  player who sends the same cast twice has two lines and two waits; the DM
  puts one away.
- `asked` (which casts were seen to) stays stripped for players
  (`table.py:881`).

### Files touched

- `app/core/fight.js` (`openAsks`, `EARLY_MS`, `earlyOf`)
- `app/modes/dm/runner.js` (`heardAt` in `hearCasts`, `early` at Start, in the snapshot, on load)
- `app/modes/dm/fightdesk.js` (`castLines` words)
- `tests/test_asks.py`: `test_a_cast_before_the_fight_asks_nobody` (line 450)
  says the opposite today and is rewritten into the tests below.
- `docs/COMBAT.md:151`, `CHANGELOG.md`. No hard-rule file.

### Tests

1. `test_a_cast_just_before_the_fight_waits_in_it` (`fight.js` alone): a cast with no `fightId` whose id is in `fight.early` is in `openAsks` with `early: true`. Today it is not.
2. `test_heard_long_ago_it_does_not`: `earlyOf` with one id heard eleven minutes ago, one heard at 0, one heard two minutes ago: only the last. Today `earlyOf` does not exist.
3. `test_a_fight_from_an_older_page_keeps_none`: no `early` on the fight: empty. **Passes today.** To see it fail, make `openAsks` take every cast with no `fightId` in a scratch copy.
4. `test_one_taken_back_before_the_fight_does_not_wait`: the journal line `back` is there. **Passes today** (no early cast waits today). Broken on purpose: drop the `back` test for early lines in a scratch copy.
5. `test_put_away_it_stays_away`: its id in `asked`: not offered again. **Passes today**, broken the same way with the `asked` test.
6. `test_a_phone_whose_clock_is_wrong` (browser): the phone's clock set five minutes ahead (and, a second case, twenty behind); cast with no fight, Start: the line waits both times. Today no line.
7. `test_the_desk_says_before_the_fight` (browser): cast with no fight, Start, the line reads "... before the fight: ...". Today no line.
8. `test_a_page_opened_after_the_cast_keeps_none` (browser): cast, reload the DM's page, Start: no line. **Passes today**; broken by noting the first hearing with the clock instead of 0.

### Left out on purpose

- A cast from an earlier evening, or from an hour ago.
- A cast made while the DM's page was closed or before it was reloaded. The
  server could stamp when it received each line, and then a reload would not
  forget; that is a change to `serve.py`, a hard-rule file, for a small gain.
- Asking for a save with no fight at all: the DM calls it by hand, or uses the
  check call, which is in 3.15.0.
- A cast of the DM's own foes before the fight.

---

## FIGHT-C1. A magic weapon spell is on one weapon

**State at 3.15.0: not built.**

Changelog: 3.7.0. Middle. Changes `app/core/derive.js` (hard rule). After FIGHT-C2 in `giving.py`.

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

### What the table gets

**Player side.** Giving Magic Weapon asks "Which weapon?" with the weapons of
the hero who gets it. Only that weapon is better to hit and to hurt with. The
effect is named "Magic Weapon: Longsword". Two casters can each make another
weapon of the same hero magic, and both count.

**DM side.** The same when the DM gives it. On a creature with no sheet there
is no list and nothing changes: its attacks come from its stat block.

### The rule

`app/data/compendium/spells.json`, source "SRD 5.2.1", Magic Weapon (the
scratch SRD folder has no spell list): "You touch a nonmagical weapon. Until
the spell ends, that weapon becomes a magic weapon with a +1 bonus to attack
rolls and damage rolls. The spell ends early if you cast it again." Higher
slots: "+2 with a level 3-5 spell slot ... +3 with a level 6+ spell slot."
One weapon, and one that is not magic already. "Ends early if you cast it
again" is there already (`"single": true`).

### Shapes

- `effects.json`, `magic-weapon`: add **`"pick": "weapon"`**; `says` becomes
  "One weapon is magic and better to hit and to hurt with."
- The ask of `hand()`: **`weapon: { id }`**, the id of the inventory entry of
  the one who gets it. No name is sent.
- The entry on the hero: **`weapon: { id, name }`**, `name` is
  "Magic Weapon: Longsword" and **`group` is `magic-weapon:<item id>`**. The
  weapon's name is the server's, read from the hero's own inventory entry, so
  nothing a player types becomes part of an effect's name on another sheet.
- `tools/giving.py`:
  - `_from_spec(key, spec, ask)`: with `spec["pick"] == "weapon"` and
    `ask["weapon"]["id"]` a line of 60 letters at most, puts
    `weapon: { id }` on the entry. It runs before the hero is known, so it
    names nothing.
  - `lay_on_hero(hero, entry, fight)`: with `entry["weapon"]`, the hero's
    inventory must have an entry of that id, of kind `weapon`, with no `magic`
    and no bonus (what `magicBonus(item)` reads in `derive.js:437`). Else
    `Refused("Kim Ironhand has no weapon like that.", 400)` or
    `Refused("That weapon is magic already.", 400)`. Then, on a copy of the
    entry: `weapon.name` and the end of `name` from the inventory entry's
    `name`, and `group`. `lay_on_hero` runs inside `_lay`'s `try`, before
    anything is written, so the whole act is refused.
    - **Only the pack entry is read, never the DM's drawer.** "Nonmagical" is
      the spell's word; a named magic weapon has `magic` on its pack entry
      (`app/core/items.js:24`, `giving.py:979`), also when it has no bonus
      (Flame Tongue). A weapon nobody has identified has neither `magic` nor a
      bonus in the pack (`VEIL_KEYS`, `app/core/veil.js:23`), so it is taken,
      with the same words as a plain one. That is meant: a refusal there
      would tell the player it is magic.
  - `lay_on_row(effects, entry, fight, rid)`: takes `weapon` off the entry. A
    row has no sheet.
  - Why the `group`: `counting()` (`giving.py:182`, `given.js:41`) keeps one
    entry per `group || key`. With the weapon in it, Mira's on the Longsword
    and Tom's on the Shortbow both count; two on the same weapon count once,
    the stronger. Mira casting it again on another weapon replaces her first
    (`lay()`'s twin rule and `"single": true`), which is the spell: "ends
    early if you cast it again".
  - With no `weapon` in the ask (an older page): the entry is laid as today
    and says "The app counts it on every weapon you attack with."
  - `_FITS` (`giving.py:75-86`): `"weapon": dict with lines `id`, `name``.
- `app/core/giving.js`: the same in `fromList`, `layOnHero`, `layOnRow`
  (`tests/test_v37_given.py` gives both the same cases).
- `app/core/given.js` `FITS`: `weapon: all(['id', 'name'], line)`.
- The Story line and the toast say "Magic Weapon", without the weapon: they
  are written by `_lay` from the entry as it was before the hero was read
  (`serve.py:1967-1972`), and `serve.py` is not changed. The sheet says which.
- `app/core/derive.js` (hard rule): a weapon attack gets `item: item.id`
  (at 439), and `fits` (461) also asks
  `(!e._from?.given?.weapon || e._from.given.weapon.id === atk.item)`.
- `app/ui/components/effects.js` `choose()`: when `spec.pick === 'weapon'`
  and the one ticked is a hero whose inventory has weapons with no `magic`
  and no bonus, a field "Which weapon?" under "Who gets it?"; "Give it" waits
  for both.

### Who may see what

A hero is open to the table (`PLAYER_SEES["characters"]` is `OPEN`), so a
giver may read the weapons of the one they give to. The server does not
believe the page: it looks the weapon up in the hero's own record, refuses
one that is not there or is magic, and writes the name itself. A veiled
weapon looks plain to the giver's page and to the server's answer alike, so
nothing about it is told. Nothing new is secret.

### Files touched

- `app/data/effects.json`
- `tools/giving.py`, `app/core/giving.js`, `app/core/given.js`
- **`app/core/derive.js` (hard rule: a reviewer who did not write it)**
- `app/ui/components/effects.js`
- `tests/test_v37_given.py` (the twin cases), new `tests/test_one_weapon.py`
- `CHANGELOG.md`. `serve.py` is not changed.

### Tests

1. `test_only_the_one_weapon_is_better` (`derive` alone): a hero with a Longsword and a Shortbow and the entry with `weapon` of the sword: the sword's attack bonus is one more, the bow's is not. Today both are one more.
2. `test_an_entry_from_before_counts_on_all`: no `weapon`: both, as today. Guards old heroes.
3. `test_the_server_looks_the_weapon_up` (`giving.py` and its twin): a weapon that is not in the inventory, one of kind armour, one with a bonus, one with `magic` and no bonus (Flame Tongue): refused with the words above. Today `weapon` is ignored and it is laid.
4. `test_the_name_is_the_inventorys`: the ask carries `weapon: { id, name: 'x' * 60 }`; the entry's name ends with the inventory entry's name. Today "Magic Weapon".
7. `test_two_givers_two_weapons_both_better`: `counting()` keeps both, and `derive` gives +1 on each. Two givers, one weapon: +1 once. Today both entries share the key and one counts.
8. `test_a_veiled_weapon_is_taken_like_a_plain_one`: a pack entry cut to `VEIL_KEYS`: laid, and the answer is word for word that of a plain weapon. Today `weapon` is ignored, so it is written to compare the two answers with the weapon named in the entry.
5. `test_the_sheet_asks_which` (browser): the field, the grey button. Today no field.
6. `test_a_higher_slot_is_plus_two_on_that_one`: level 3. Guards `value` by level with `weapon`.

### Left out on purpose

- Divine Favor ("Your weapon attacks", every weapon by its own text) and
  Shillelagh stay as they are.
- A weapon of a creature with no sheet.
- Following the weapon when it is handed to another hero: the effect stays on
  the hero it was given to and counts for nothing once the weapon is gone.
- That the weapon counts as magic against resistances: the app has no such
  rule for any weapon.
- The weapon's name in the Story line and the toast (it would need `serve.py`).

---

## FIGHT-C2. Heroism gives its temporary hit points each turn

**State at 3.15.0: not built.**

Changelog: 3.7.0. Middle. No hard-rule file. After the checks' guard hand in `giving.py`.

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

### What the table gets

**Player side.** At the start of each turn of the hero who has Heroism, their
temporary hit points are raised to the caster's modifier if they are lower.
The phone says so once a turn. Nobody has to remember.

**DM side.** The same on a hero's line in the fight. An ally with no sheet
gets it on its row.

### The rule

- `app/data/compendium/spells.json`, source "SRD 5.2.1", Heroism: "Until the
  spell ends, the creature is immune to the Frightened condition and gains
  Temporary Hit Points equal to your spellcasting ability modifier at the
  start of each of its turns."
- `srd/playing-the-game.md:1263`: "Temporary Hit Points can't be added
  together. If you have Temporary Hit Points and receive more of them, you
  decide whether to keep the ones you have or to gain the new ones." The app
  keeps the higher, as it does for every other source (`giving.py:1187-1189`).
- `srd/playing-the-game.md:1259`: "Temporary Hit Points last until they're
  depleted or you finish a Long Rest." So nothing is taken away when the spell
  ends.
- The number is the caster's own spellcasting modifier, which the phone
  already works out for the roll (`app/core/spellcast.js:92-94`:
  `Math.max(0, by.mod)` from `castingFor`). A modifier of 0 gives 0.
- **House choice:** the server's ceiling for a player is Charisma, 1 at least
  (`within()`, `giving.py:1066-1071`). In the SRD only the Bard and the
  Paladin have Heroism, and both cast with Charisma. The server does not know
  through which class a spell is cast, so it holds the number to that and no
  closer; the DM can give any.

### Shapes

- `effects.json`, `heroism`: add `"amount": [0, 10]`, `"byAbility": "cha"`,
  `"byCasting": true`,
  the rule **`{"type": "temp_hp", "value": "amount", "each": "turn"}`**, and
  `says`: "You cannot be frightened. At the start of each of your turns you
  have at least {amount} temporary hit points." (`{amount}` and
  `"value": "amount"` are filled in by `_from_spec`, as for Aura of
  Protection.)
- `effects.js` `choose()`: with `spec.byCasting` the amount is not the
  `aura` of line 234 but `Math.max(0, castingFor(d, spell).mod)`, no higher
  than the server's ceiling `Math.max(1, mods.cha)`. No "How much?" is shown.
- The entry: **`fed`**, the turn it last gave for:
  `{ fight: <fightId>, round: <whole number> }`, the shape `ends` has. The
  bearer is not in it: an entry lies on one bearer.
- "Later" is: another `fight`, or the same and a higher `round`. A turn that
  is not later than `fed` gives nothing.
- `tools/giving.py`:
  - `lay_on_hero` and `lay_on_row`: a `temp_hp` rule with `each` gives nothing
    when it is laid. **When the bearer is up at that moment, `fed` is stamped
    with the turn that runs**: the start of that turn has passed ("at the
    start of each of its turns"), and `_lay` ends in `_all_settled`
    (`serve.py:1974-1982`), which would otherwise give in the same act.
  - `settle(effects, bearer, fight, ...)`: when `timed`, the fight runs, the
    one who is up is `bearer`, the entry is not over and has such a rule, and
    this turn is later than `e["fed"]` (or there is no `fed`): `e["fed"]` is
    this turn.
  - `settle_hero`: for each entry whose `fed` moved,
    `hp.temp = max(hp.temp, value)`.
  - The clock only compares (`serve.py:636-639`), and `fed` keeps that true:
    run twice in one turn it gives once; after Back and Next it gives nothing
    more, also when Back went past a whole round (`fed` is round 3, the turn
    is round 2: not later; Next into round 3: not later).
  - `_FITS` (`giving.py:75-86`): `"fed"`, a dict with a line `fight` and a
    count `round`, as `"ends"` is. Unknown keys pass there today, so this is
    for the twins to say the same, not for the rule to hold.
- `app/core/giving.js`: the same in `settle`, `settleHero`, `layOnHero`,
  `layOnRow`.
- `app/core/given.js` `FITS`: `fed: (x) => dict(x) && line(x.fight) && count(x.round)`.
- `app/core/laid.js` `counted()`: for a row with no sheet, `temp` lists
  `[e.fed ? `${e.id}@${e.fed.fight}|${e.fed.round}` : e.id, value]`, and leaves out an `each` rule
  that was never fed. `rowHp()` (`effects.js:687-698`) then sees each new turn
  as a new one and raises `c.temp`, with no change of its own.
- `app/ui/components/effects.js` `moved()`: when an entry's `fed` moved and
  the temporary hit points rose, the words below.
- `app/core/spellcast.js:48`: the note stays; it is on the caster's roll.

### Who may see what

Temporary hit points of a hero are on the hero, open to the table. `fed` holds
a fight id and a round, both of which a phone has. For a foe's row
`giving.for_players()` names the keys it sends (`giving.py:1246`) and `fed` is
not one of them, so it stays with the DM without anybody doing anything. A
player's own page may end an effect on their hero and may not make or change
one (`only_ended`, asked at `table.py:1068`), so a `fed` written by a phone is
refused with the rest of that save. `only_ended` must go on reading a moved
`fed` as a change: a test holds it. A phone's honest save of its own hero made
on a copy from before `fed` moved is not lost either: the base check of
`changeRecord` in `db.js` catches it and the save is made again on the new
record.

### Files touched

- `app/data/effects.json`
- `tools/giving.py`, `app/core/giving.js`, `app/core/given.js`, `app/core/laid.js`
- `app/ui/components/effects.js`
- `tests/test_v37_given.py` (the twin cases), new `tests/test_each_turn.py`
- `CHANGELOG.md`. No hard-rule file: `serve.py` and `derive.js` are not changed.

### Tests

1. `test_laid_it_gives_nothing_yet`: the bearer is up when it is laid (a Paladin on themself): after the gift `hp.temp` is what it was and `fed` is this turn; with a bearer who is not up, no `fed`. **Passes today** in the number (Heroism has no temp rule today). To see it fail, add the rule to `heroism` in a scratch copy without the change to `lay_on_hero`: its old loop (`giving.py:1186-1189`) gives at once.
2. `test_their_turn_begins_and_they_have_them` (`giving.py` and its twin): the fight moves to the bearer; `hp.temp` is 3 and `fed` is this turn. Today `heroism` has no such rule and `hp.temp` stays 0.
3. `test_the_clock_twice_gives_once`: settle again with the same fight: nothing moved. **Passes today** (nothing is ever given). Tests 3 and 5 to 8 are all of this kind: each is shown failing in a scratch copy that has the new rule and lacks the one guard the test names. Here: without the look at `fed`.
4. `test_spent_they_come_back_next_turn`: temp 1, the next round: 3. Today 1.
5. `test_more_from_elsewhere_stays`: temp 8 stays 8. **Passes today.** Broken by writing the value instead of the higher of the two.
6. `test_back_and_next_gives_nothing_more`: Back and Next; and Back from round 3 into the bearer's turn of round 2 with temp spent to 0, then Next into round 3: still 0. **Passes today.** Broken by comparing `fed` for equality instead of "later".
7. `test_somebody_elses_turn_gives_nothing`. **Passes today.** Broken by dropping the "is up" test.
8. `test_with_no_fight_nothing`. **Passes today.** Broken by dropping the "fight runs" test.
9. `test_an_ally_with_no_sheet` (`counted` and `rowHp`): the row's `temp` rises on its turn. Today never.
10. `test_a_player_gives_no_more_than_their_charisma`: an `amount` above the modifier is refused, "Mira gives 3 at most." Today `heroism` takes no amount.
10a. `test_the_phone_sends_the_casters_own_modifier` (browser): a caster with +3 sends 3 and is asked no "How much?"; `_from_spec` with `amount: 0` lays an entry that gives nothing. Today no amount is sent.
11. `test_a_phone_cannot_write_that_it_was_fed`: a player's save of their own hero with `fed` changed on an entry is refused, as any made-up effect is. Expected to pass today (the entry differs); it guards `only_ended`.
12. `test_the_phone_says_it_once_a_turn` (browser).

### Left out on purpose

- Asking the hero whether to keep the old ones: the higher is kept.
- A server rule that knows the caster's true spellcasting ability. The phone
  sends the true number; the server only refuses more than Charisma, 1 at
  least (`within()`'s rule for every `byAbility`, made for Aura of
  Protection). So a changed page could give 1 where the rules give 0.
- A Story line each turn. The Story would fill with them.
- Other "each turn" effects (Regenerate, Armor of Agathys is not one). The
  rule `each: "turn"` is there for them; none is added.

---

## BREW-H1 and BREW-H1s. A species, a background and a feat of your own

**State at 3.15.0: built.**

Changelog: 3.6.1. H1: middle; one line of `app/core/derive.js` (hard rule), which should land before the checks' phone hand opens that file. H1s: small, about 15 lines in `tools/giving.py`, after the checks' guard hand. The sections below are H1's; what belongs to H1s is named as such in them.

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

### What the table gets

**DM side.** On the Homebrew screen a page that reads as a species, a
background or a feat opens a review, as a subclass does today. The DM puts
right what was read (name, size, speed, the three abilities, the two skills,
the feat it gives, each trait's words and rules), and saves it. It can also be
written by hand, and a species or feat found inside a PDF book can be opened
from that book's list. It is listed under "Your homebrew" with its kind in a
plain word, can be opened again, changed and removed. Removing one says who
has it.

**Player side.** In Build the Species and Background pickers, and the feat
pickers, list the table's own beside the bundled ones, marked "(homebrew)", as
homebrew subclasses are today. Picked, it counts on the sheet by itself: speed,
size, skills, the origin feat, resistances, and every rule the DM gave a trait.
A player cannot make or change one. A player's phone gets it without a reload.
A phone that has the hero and not the table's rules says so, and writes nothing
down about the hero until it has them.

### The rule

- **Background.** SRD 5.2.1 has the rule for making one, and the design follows
  it. `srd/gameplay-toolbox.md:142-171` "Creating a Background":
  "Choose three abilities that seem appropriate for the background" (`:148-150`);
  "Choose one feat from the Origin category." (`:159`);
  "Choose two skills appropriate for the background." (`:163`);
  "Choose one tool used in the practice of the background or often associated
  with it." (`:167`);
  "Assemble a package of equipment worth 50 GP (including unspent gold). Don't
  include Martial weapons or armor, as characters get them from their class
  choices." (`:171`).
  The review asks for exactly these five. It warns, and never refuses, when a
  part is missing or not by this rule (four abilities, a feat that is not an
  Origin feat, a 2014 background that names no abilities).
- **Species.** The SRD extracts in `srd/` have no rule for making a species.
  The only line that bears on it: "A character's size is determined by species"
  (`srd/playing-the-game.md:965`). The parts asked for (creature type, size,
  speed, traits) are the parts every bundled species has
  (`app/data/compendium/species.json`). What a species of your own may give is
  a **house choice**: the DM's.
- **Feat.** The SRD extracts in `srd/` have no feats chapter and no rule for
  making a feat; the one line is "Choose one feat from the Origin category"
  (`gameplay-toolbox.md:159`), which lists none. **House choice**, fitted to
  how the app already keeps the bundled seventeen
  (`app/data/compendium/feats.json`: 4 Origin, 2 General, 4 Fighting Style, 7
  Epic Boon): a category, and what it needs. The app's own table gives a
  General feat "needs level 4", an Epic Boon "needs level 19" and a Fighting
  Style feat "needs the Fighting Style feature" (`app/data/feat-effects.json:32-36`).
  A feat of your own **always** gets what its category needs, and the DM may
  add to it, not take from it. A feat from a 2014 book says no category: it is
  read as General, and marked as a guess.
- "When an exception and a general rule disagree, the exception wins."
  (`srd/playing-the-game.md:109`): this is why a trait's own rule is laid over
  the general numbers, as a subclass feature's is today.

### Shapes

**No new kind, no new store.** A record of the existing `homebrew` kind, told
apart by `kind`. **Not every record there has a `kind`**: the server checks no
shape for homebrew, and a subclass file written by hand or by an older version
has none (`tools/session.py:408` saves `{"id": "gym-storm", "name": "Storm
Guard", "class": "fighter", "features": [...]}` and expects its feature on the
sheet; `tests/test_link.py:579`, `tests/test_asks.py:195` write kindless
records too). So the rule everywhere is:

```
NEW_KINDS = ['species', 'background', 'feat', 'class']        // app/core/store.js, exported
a record is one of the new things   only when  NEW_KINDS.includes(h.kind)
a record may be a subclass          when       !NEW_KINDS.includes(h.kind)   // no kind, 'subclass', or one unknown
```

The body of each is the bundled record's shape, so what reads the bundled lists
reads these unchanged.

```
species     { id, kind: 'species', name, ruleset: '2024'|'2014', sourceFile, custom: true,
              creatureType: 'Humanoid', size: 'Medium', speed: 30,
              text,                    // begins "**Creature Type:** ..\n**Size:** ..\n**Speed:** 30 feet"
              traits: [{ name, text, effects: [] }] }

background  { id, kind: 'background', name, ruleset, sourceFile, custom: true,
              abilityScores: 'Strength, Dexterity, Constitution',
              feat: 'Alert',           // a name; 'Magic Initiate (Cleric)' as the bundled ones say it
              skillProficiencies: 'Insight and Religion',
              toolProficiency: "Calligrapher's Supplies",
              equipment: '_Choose A or B:_ (A) ..; or (B) 50 GP',
              text }

feat        { id, kind: 'feat', name, ruleset, sourceFile, custom: true,
              category: 'Origin'|'General'|'Fighting Style'|'Epic Boon',
              prerequisite: 'Level 4+; Strength 13+' | null,   // the words
              repeatable: false,
              benefits: [{ name, text }], text,
              rule: { needs: { level?, feature?, anyScore? },  // only what the DM ADDED to the category's
                      increase: { type: 'ability_increase', abilities: [..], max: 20, points? } | undefined,
                      effects: [] } }
```

- `text` of a species is written by the saver from the three fields, because
  `derive.js:1286-1296` reads speed and size out of `text`
  (`/\*\*Speed:\*\*\s*(\d+)/`).
- `rule.increase` carries `type: 'ability_increase'`. The browser does not need
  it (`feats.js:470` `askIncrease` takes `abilities, max, points` and nothing
  else reads `rule.increase`, `:515-516`). The **server** does: its test of
  whether the table's own rules can move a save DC is the text
  `"type": "ability_increase"` in a homebrew file (`tools/table.py:2434`
  `_DC_RULES`). See "Who may see what".
- **The id.** `idFor(name)` (`app/homebrew/reader.js:22`), as a subclass. Three
  refusals at save, in words, so an id never means two things:
  1. a name the bundled list **of that kind** has ("Elf");
  2. a name any **bundled subclass** has (Hunter, Thief, Champion, Evoker and
     the other eight), of whatever kind the new record is, because a hero's
     subclass is looked up among all homebrew by id;
  3. a name **anything already in the library** has, when that record is of
     another kind or is not the one being changed. Today `save()` asks this
     only of a blank one (`homebrew-ui.js:1214`); for any other, `db.add` not
     made falls to `changeNewest(.. mergedInto(now, brew))` (`:1234-1236`) and
     a feat "Storm Guard" would be merged into the subclass "Storm Guard".
- `traits[].effects` and `rule.effects` are the effect shapes of
  `app/homebrew/effects.js`, made with the form that is there
  (`app/homebrew/rule-form.js:198` `ruleForm`) and guessed by
  `app/homebrew/mapping.js:236` `suggestForFeature`.

**Functions.**

| Where | Function | What |
|---|---|---|
| `app/core/store.js` (new) | `NEW_KINDS` | the four words above |
| `app/core/store.js` (change) | `sources({ compendium, homebrew })` `:50-57` | `species`, `backgrounds`, `feats` become `[...bundled, ...ownOf(homebrew, kind)]`. `homebrew` stays whole. |
| `app/core/store.js` (new, pure) | `ownOf(homebrew, kind) -> object[]` | records whose `kind` is exactly that word, without `_error`, and without an id a bundled one of that kind or a bundled subclass has |
| `app/core/store.js` (new) | `listsHere() -> { species, backgrounds, feats, classes }` | the same lists for a screen. Not `rulesHere`: that name is taken (`app/core/feats.js:35`, read by `derive.js:29`) |
| `app/core/store.js` (new, pure) | `notHere(hero, lists, homebrew) -> [{ what, id }]` | the hero's species, background, each class, each subclass and each chosen feat id (`feats[]` and the `choices['feat:..']` values) that is in no list. `null` and `''` are not missing. |
| `app/core/derive.js` **(hard rule)** | `:1184` | `(sources.homebrew).find((h) => h.id === entry.subclass && !NEW_KINDS.includes(h.kind))`. One line. |
| `app/core/feats.js` (change) | `ruleOf(feat) -> object` | a bundled id: `RULES.feats[feat.id]`. Else **merged, not fallen through**: `{ ...feat.rule, needs: { ...byCategory(feat).needs, ...feat.rule?.needs } }`. Used at `:453` (`barred`), `:500` (`takeFeat`), `:603` (`casts`). `byCategory`: General `{needs:{level:4}}`, Epic Boon `{needs:{level:19}}`, Fighting Style `{needs:{feature:'Fighting Style'}}`, Origin `{needs:{}}` |
| `app/homebrew/origin.js` (new) | `readOrigin(part, kind) -> record` | the blocks of `_part` (`reader.js:548`), or a `_json` entry, or a PDF book's row text, into the shape above; every field it guessed is named in `record._guess` |
| | `blankOrigin(kind) -> record` | by hand |
| | `originLacks(record, lists, homebrew, bundledSubclassIds) -> { say, at } \| null` | what stops a save: no name, and the three id refusals above |
| | `originWarns(record, lists) -> string[]` | what is not by the SRD's rule, said and not refused |
| | `finishedOrigin(record) -> record` | what is written: `text` of a species, `type` on `rule.increase`, no `_guess` |
| | `originReview(record, { draw, save, discard }) -> Element` | the review panel; rebuilt on every draw, each field with `data-keep` |
| `app/homebrew/read-json.js` (change) | `DEAD` rows at `:261` | carry the whole entry as `_json`, so `readOrigin` has more than a name |
| `app/homebrew/correct.js` (change) | `DEAD_WORDS` `:13-19` | keeps `class` only (until H2) |
| `app/homebrew/door.js` (change) | `:281-283` | a species, background or feat gets "Open the review" |
| `app/homebrew/homebrew-ui.js` (change) | `save` `:1212-1236` | a record of a new kind goes through `originLacks` and `finishedOrigin`, then the same `db.add` / `changeNewest`; never `mergedInto` a record of another kind |
| | PDF book rows `:402-422` | a row of kind `feat` or `species` gets "Open the review" in place of "Parse" (which today has no store for them, `:487-488`): it fetches the row's text as "Parse" does (`:458-468`) and hands `{ name: title, text, page }` to `readOrigin` |
| | library row `:1325-1348` | chip: a plain word ("Species"), not the raw `b.kind` (`:1331`); the line under the name is by kind (`:1335` says "class not known · 0/0 features live" for anything without features); **Edit** (`:1346` `disabled: !b.features`) opens `originReview` for a new kind |
| | `followers` `:1188` | who has it: by `species`, `background`, or a feat among `choices` values and `feats` |
| `app/modes/build/build.js` (change) | `identityPanel` `:672-691`, `featsPanel` `:1000`, `:1009` (`notOpen(c.blocked, ..)`), `:1029` `fileFeats`, `:230`, `:1159-1164` | lists from `listsHere()`; own ones named "Name (homebrew)". **`:688-690` hands `compendium` to `pickBackground` as its sources** (`app/core/levelup.js:27-33` looks the background up there to set `choices['feat:background']`): it gets `listsHere()` too, or an own background picked in Build gives no feat. Test 4 catches it. The picker's empty word is passed in (`picker(.., placeholder)`, `:1291`, 'None' by default). |
| `app/app.js` (change) | `reconcileHp` `:265-283` | also returns the hero unchanged when `notHere(hero, ..)` is not empty: no hit points are written down on rules that are missing. Beside the `_error` test at `:269`. |
| `app/sim/runner.js` (change) | `buildMatrix` `:48-62` | `!NEW_KINDS.includes(brew.kind)` beside the class test, so a kindless subclass is still swept and a feat never is |
| `app/modes/sheet/sheet.js` | none in H1 | `:327` (the name of a subclass) and `:1607` (subclasses to pick) read homebrew by id or by `class`. With the three id refusals no new record can stand where they look, and a species or feat has no `class`. H2 adds the kind test there. |

**Events.** None. Picking a species is a change to the hero, as today.

### Who may see what

- A species, background or feat of the table is **rules everybody plays by**:
  sent to every player whole, as a homebrew subclass is (`PLAYER_SEES['homebrew']
  = OPEN`, `tools/table.py:2133`). There is no secret in it, and the design adds
  none: no `dmOnly` field, no hidden trait. A DM who wants a secret origin
  writes it as a page in the World book.
- **Only the DM writes one.** The server already refuses a player's write to
  `homebrew` (`tools/table.py:1003-1004`). Build shows a player no "make" or
  "change" button; that is not the guard, the server is. Test 6 below proves it
  for the new `kind` values.
- **Fail closed in the browser.**
  - A record that is damaged (`_error`) or of a kind this version does not know
    is left out of every list by `ownOf`.
  - A hero whose species, background, class, subclass or chosen feat is in no
    list keeps the id; Build and the sheet say so (FLOW 9); nothing is guessed
    in its place; and **`reconcileHp` writes nothing** for that hero. Today it
    holds a hero still only when a homebrew file is damaged (`app/app.js:269`),
    not when one is missing. A phone with no server (`app/core/db.js:748-760`
    runs alone from the browser's own store) or a hero's file carried to
    another table (`app/core/transfer.js`) has the hero and not the rules; a
    species trait or a feat can give hit points, and with it missing
    `reconcileHp` would save the lower `hp.max` and clamp `hp.current`
    (`app/app.js:275-282`).
- **The server's check of a save DC** (`tools/table.py:2449-2496`). `dc_range`
  allows for the background's +2 and each Ability Score Improvement
  (`:2472-2475`, `grown = 1 + level//4 ..`). A feat of your own that raises a
  score goes past that: a point-buy 15, +2 from the background, +1 from an own
  Origin feat is 18, save DC 14 at level 1, where the range ends at 17 and DC
  13. `_refuse_ask` (`:2493`) would refuse the honest cast with "that is not a
  save DC this hero could have", unless `_own_rules_reach_a_dc` (`:2437-2446`)
  says the table's own rules can move a DC. That test is the text
  `"type": "ability_increase"` (or `spell_dc`, `ability_set`) in a homebrew
  file. A trait or benefit with such a rule has that text already. A feat's
  choice of score (`rule.increase`) had no `type`: **the saver writes one**
  (`finishedOrigin`), so the saved file matches and `tools/table.py` is not
  changed. Test 14 pins it at the server. What this does, as it does today for
  a subclass with such a rule: once one such file is at the table, the DC check
  is off for every hero there, and the DM's screen is what says when a DC and a
  sheet differ (`dc_range`'s own words, `:2453-2456`). A feat file written by
  hand without the `type` leaves the check on, and an honest cast above the
  range is refused: closed, not open.
- **The server's bound on what a hero may give** (`tools/giving.py`). Not in
  H1's reach, and said here so nobody is surprised:
  - `may_know` (`:1032-1048`) believes homebrew "when it names the skill", and
    reads the records whose ids are the hero's `background`, `species`,
    `feats[]` and subclasses (`serve.py:512` `_brew_kept`). **An own background
    or species is found.** An own feat taken in a slot is kept in
    `choices['feat:<class>:<level>']` (`feats.js:589-592`), not in `feats`, so
    its record is not read: Help with a skill that only that feat gives
    (`effects.json` `help`, `bySkill`) is refused with "... is not proficient
    in that skill."
  - `ability_mod` (`:992-1012`) counts `ability+N` among the choices, so a
    feat's chosen increase is counted; it does not count an
    `ability_increase` rule the DM put on a species trait by hand.
  - The checks design adds `may_use(giver, tool, brew)` beside `may_know`
    (the settled checks design, line 214) with the same sources, so an own feat's tool would
    be refused there too.
  - **H1s** puts these right, in `giving.py`: `own` also takes the hero's
    choice values that are ids of homebrew records of kind `feat`, and
    `ability_mod` adds the `ability_increase` rules of the hero's own species
    and feats. Until H1s lands, the refusal is the closed side, and the DM can
    give the advantage by hand.
- The forge: a closed forge already refuses a change to `species`,
  `background`, `feats` (`tools/table.py:925` `FROZEN_FIELDS`). Unchanged.

### The steps, in words (the tests name them as FLOW and a number)

**The DM makes one from a file.**

1. The DM opens Homebrew and drops `puddlefolk.md`.
2. The row says, with the chip **Species**: "Puddlefolk is a species. Look it
   over before it is saved." and a button **Open the review**. (Today: "Puddlefolk
   is a species. Build cannot use a species of your own yet, so it cannot be
   saved here.") The button **It is a subclass** stays beside it.
3. The review opens below. Heading "Puddlefolk", under it "species · 2024".
   Fields: **Name**, **Edition**, **Creature type**, **Size**, **Speed, in
   feet**. Then "Traits", each with its words, **Change the words**, its rules
   in plain words (as a subclass feature shows them), and **Add a rule**.
4. A field that was guessed has "A guess" beside it. A warning stands above the
   buttons where there is one, for example: "No speed was found, so it says 30
   feet. Put it right if it is another."
5. The DM presses **Save**. Toast: "Puddlefolk is saved. Build has it under
   Species." The row in step 2 now says "It is in your library."
6. What stops a save, each with the Name field in focus and nothing saved:
   - "Give it a name."
   - "The rules have an Elf already. Give yours another name."
   - "The rules have a subclass called Hunter. Give yours another name."
   - "You have "Storm Guard" already, and it is a subclass. Give this one
     another name."
7. If the save is refused or lost: the words that are there today
   ("Not saved: ... Try again."), and the review keeps all that was typed.

**From a PDF book.** A dropped book says "Also in it: 3 feats and 2 species."
with **Show them in the library** (`door.js:312-313`, today). In that list a
feat or species row has **Open the review** (today: "Parse", which saves
nothing for these two kinds). It opens the review of step 3 with what the
page's text gave, more of it marked "A guess" than from a page of its own. A
book lists no backgrounds: the splitter does not know one, and it knows a
species by the 2014 line "Ability Score Increase" (`tools/split_pdf.py:748`),
so a 2024 species inside a PDF is not in the list. Both are said under "Left
out on purpose".

**A background.** The same, with the chip **Background** and the fields
**Name**, **Edition**, **Three abilities** (three pickers), **Feat** (a picker
of Origin feats, the table's own among them), **Two skills** (two pickers),
**Tool**, **Equipment** (one box, with the hint "Choose A or B: (A) ..., 8 GP;
or (B) 50 GP"). Warnings, none of which stops a save:

- "A background gives three abilities. This one names two."
- "No feat was found. A background gives one Origin feat."
- "There is no feat called Tough here. Add it first, or choose another."
- "Grappler is a General feat. The rules give a background an Origin feat."
- "This is a background of the 2014 rules: it names no abilities and no feat.
  Choose them here, or a hero who takes it gets neither."

**A feat.** Chip **Feat**. Fields **Name**, **Edition**, **Kind** (Origin,
General, Fighting Style, Epic Boon), **It needs** (first a line that cannot be
changed, from the kind: "A General feat needs level 4." / "An epic boon needs
level 19." / "A Fighting Style feat needs the Fighting Style feature." /
nothing for Origin; then "Also: Level" and "A score of at least" with ability
and number, both optional), **It can be taken more than once** (tick), **It
raises a score** (which abilities, by 1, up to 20), then the benefits with
their rules as in step 3. Warning: "No kind was found, so it says General. A
General feat needs level 4."

**By hand.** "Write it by hand" (`door.js:290`) asks first: "What is it?" with
**A subclass**, **A species**, **A background**, **A feat**.

**The player uses it.**

8. In Build, Species lists the nine bundled and then "Puddlefolk (homebrew)".
   The player picks it. The sheet's speed, size and traits follow, and a trait
   with a choice asks its question in the same place the bundled ones do.
   Background and the feat pickers work the same. The feat picker says why one
   cannot be taken, as today: "needs level 4", "needs the Fighting Style
   feature".
9. A hero whose species is in no list here (removed by the DM, or a phone that
   has not got the table's rules, or a hero's file from another table; the
   screen cannot tell which and does not claim one): the picker's empty option
   reads "Not chosen yet", and above it "This hero's species, puddlefolk, is
   not among the rules here. Choose another, or open this hero where the table
   is." The hero keeps the id until somebody picks. The sheet says the same
   line once, at the top, and "Hit points are left as they were until it is."
   Nothing about the hero is written down by itself meanwhile.

**The DM changes or removes one.**

10. "Your homebrew (4)" lists it with the chip **Species** (plain word, not
    `species`) and under the name "3 traits · 2 rules · puddlefolk.md" (a
    background: "3 abilities · Alert · 2 skills · file"; a feat: "General ·
    needs level 4 · 1 rule · file"). **Edit** brings the review back.
    **Remove** asks: "Remove Puddlefolk? Mira and Tobble have it, and their
    sheets lose its traits." with **Remove** and **Keep it**.

**Help with a skill an own feat gives (until H1s).** The player picks Help and
the skill; the server answers "Mira is not proficient in that skill." The DM
gives the advantage by hand. After H1s it goes through.

### Files touched

| File | Hard rule? |
|---|---|
| `app/core/derive.js` (`:1184`, one line) | **yes**: a reviewer who did not write it |
| `app/homebrew/origin.js` (new; goes in `app/sw.js` shell list and `app/index.html` preloads where the import graph says, `tests/test_link.py`) | no |
| `app/homebrew/correct.js`, `door.js`, `read-json.js`, `homebrew-ui.js`, `homebrew.css` | no |
| `app/core/store.js`, `app/core/feats.js` | no (`feats.js` is imported by `derive.js`: the reviewer of the derive line reads `ruleOf` too) |
| `app/app.js` (`reconcileHp`) | no |
| `app/modes/build/build.js` | no |
| `app/sim/runner.js`, `app/sim/appgym.js` (one new scenario) | no |
| `app/sw.js`, `app/index.html` | no |
| `tests/test_own_origins.py` (new), `tests/test_v361_pages.py:353` (the pinned sentence changes) | no |
| `CHANGELOG.md` (the "Not yet" line under 3.6.1 is rewritten to name what is still open) | no |
| `tools/giving.py` | not a hard-rule file by the list; **H1s only**, after the checks' guard step |
| `serve.py`, `tools/table.py`, `app/modes/shop/pricing.js` | **hard rule, not touched** |

### Tests

New file `tests/test_own_origins.py`, in the browser as `test_v37_species.py`
is, with the server tests in it that need no browser. Each is shown failing on
the base first; where the base passes, that is said, and how it is broken on
purpose in a scratch copy.

1. `test_a_species_file_opens_a_review` - drop the Puddlefolk page: a review
   with Name, Size, Speed. **Today**: the row says "cannot be saved here" and
   has no "Open the review".
2. `test_a_saved_species_is_in_build` - save it, open Build: the Species picker
   has "Puddlefolk (homebrew)". **Today**: nine options, and nothing to save.
3. `test_its_speed_size_and_trait_count` - speed 25, Small, a trait with
   resistance to cold: the sheet has speed 25, carries as Small, resists cold.
   **Today**: with the record put in the store by hand, the picker lacks it and
   `derive` gives 30.
4. `test_a_background_gives_its_feat_skills_and_tool` - own background with
   Alert, Stealth and Survival, Thieves' Tools, **picked in Build**:
   `choices['feat:background']` is `alert`, both skills are proficient
   unticked, the tool is held. **Today**: not in the picker. It is also the
   test that `pickBackground` gets the new lists (`build.js:688-690`).
5. `test_a_feat_of_your_own_is_barred_and_counts` - a General feat with
   **nothing typed under "It needs"** and +1 to initiative: a level 3 hero
   reads "needs level 4"; at 4 it can be taken and initiative goes up by 1.
   **Today**: `heroFeats` never sees it, and with it forced in,
   `RULES.feats[id]` is undefined so nothing bars it and nothing counts.
6. `test_the_kinds_needs_cannot_be_dropped` - an own Fighting Style feat with
   nothing typed under "It needs": refused to a level 4 wizard ("needs the
   Fighting Style feature"), open to a fighter; an own Epic Boon is refused in
   a level 4 slot. **Today**: no such feat can be saved. Red against a
   `ruleOf` that falls through (`RULES || feat.rule || byCategory`).
7. `test_a_player_cannot_save_one` (server, no browser) - PUT
   `/api/homebrew/puddlefolk` with `kind: 'species'` as a player: refused with
   "only the DM can change homebrew."; as the DM: kept; a player's GET has it
   whole. **Today it passes**: it is the net under "no change to the guard",
   shown failing once in a scratch copy with the `SHARED_KINDS` test taken out
   (rule "Before a builder hands in").
8. `test_a_name_that_is_taken_is_refused` - save a species "Elf": "The rules
   have an Elf already."; a background "Hunter": "The rules have a subclass
   called Hunter."; a feat "Storm Guard" over a saved subclass "Storm Guard":
   "You have "Storm Guard" already", and the subclass record is byte for byte
   what it was. **Today**: no save exists; with `save()` opened to the new
   kinds and no `originLacks`, the third case merges the feat into the subclass.
9. `test_a_hunter_keeps_its_features` (pure, `derive` in a page) - a record
   `{ id: 'hunter', kind: 'background', name: 'Hunter' }` is in `homebrew`
   (put there by hand, as an older or hand-made file could be): a Hunter
   ranger at level 3 still has the bundled Hunter features and the sheet names
   the subclass "Hunter" from the class. **Today: fails**: `derive.js:1184`
   takes the background as the subclass and `sub.features || []` is empty.
10. `test_a_subclass_with_no_kind_still_counts` - the record of
    `tools/session.py:408` (no `kind`), on a fighter 9: "Gym Thunder" is on the
    sheet, and `buildMatrix` has a combo for it. **Today it passes**; red
    against a guard written as `h.kind === 'subclass'`.
11. `test_a_phone_gets_it_without_a_reload` - DM saves, the player's open Build
    lists it. **Today**: nothing to list.
12. `test_a_missing_species_says_so_and_writes_nothing` - remove it while a
    hero has it: Build says "is not among the rules here", the hero's id is
    kept, derive does not throw. And with an own feat that gives hit points
    (`hp_max`) on a wounded hero: the record gone, `hp.max` and `hp.current`
    in the store are what they were. **Today**: no such words; `reconcileHp`
    saves the lower numbers (`app/app.js:275-282`).
13. `test_a_phone_alone_with_the_hero_and_no_homebrew` - the browser's own
    store holds the hero and no homebrew, no server (`db.js:748-760`): the
    sheet opens, says the line, and the hero in the store is unchanged after a
    redraw. **Today**: the hero's hit points are rewritten.
14. `test_an_own_feat_that_raises_a_score_is_not_refused` (server) - the file
    exactly as `finishedOrigin` writes it (made by the browser in the test,
    then read from `data/homebrew`) for an Origin feat with +1; a level 1
    wizard with `abilities.int` 15 and nothing in `abilityBonuses` (the +2 of
    the background and the +1 of the feat are among `choices`, as Build keeps
    them, so the server sees 15), true Intelligence 18, casts with DC 14: not
    refused. And `_DC_RULES` matches the saved file. **Today / red**: with the
    feat saved without `type` on `rule.increase`, refused with "that is not a
    save DC this hero could have" (range ends at DC 13).
15. `test_a_damaged_one_is_left_out` - save a good species: it is in the
    picker. Then damage its file: it is in no picker, and a hero who has it
    reads as in test 12. **Today**: red at the first half (nothing to save), so
    the second half is not passed by default.
16. `test_a_species_from_a_pdf_book` - a PDF with a 2014 species page: its row
    has "Open the review", and the review has the name and the speed.
    **Today**: the row has "Parse", and pressing it saves nothing.
17. Scenario `the_sweep_takes_subclasses_only` in `app/sim/appgym.js`, in the
    `homebrew` suite (`:2663`), where the sim's own scenarios run (as
    `feat_rules_match_the_book`, `:465`, does): `buildMatrix({ ...sources,
    homebrew: [a feat, a species, a kindless subclass for fighter, a record of
    kind 'class' with class 'fighter'] })` has one homebrew combo. **Today**:
    two (the `class` record is swept as a fighter subclass). Not in
    `tests/test_gym_runner.py`: that file tests `tools/gym.py` in Python with
    the page stood in for, and cannot call JavaScript.
18. `tests/test_v361_pages.py:353` - the sentence becomes "Puddlefolk is a
    species. Look it over before it is saved."

H1s, in the guard's test file for `giving.py`:

19. `test_help_with_a_skill_an_own_feat_gives` (server) - a hero with
    `choices['feat:fighter:4'] = 'dock-hand'`, the feat's rule gives Athletics:
    Help with Athletics is not refused. **Today**: "... is not proficient in
    that skill."
20. `test_an_own_species_rule_counts_in_the_bound` (server) - a species trait
    with `ability_increase` Strength +1: `ability_mod` counts it.
21. Once `may_use` exists: the same as 19 for a tool.

Not measured by any of these: whether the reader's guess of a real third-party
species page is good. The corpus in `tests/homebrew/` has subclasses; three
real pages of each kind should be added with what is expected of them
(`tests/homebrew/expected.json`), and their coverage looked at by a person.
Also not measured: a hand-written feat file without `type` on its increase
(said above: the DC check stays on for it).

### Left out on purpose

- **A secret origin.** Everything here is sent to every player.
- **A player's own.** Only the DM makes one. A player asks the DM.
- **A background inside a PDF book**, and **a 2024 species inside a PDF book.**
  The splitter (`tools/split_pdf.py:745-749`) knows a feat by "Prerequisite:"
  and a species by "Ability Score Increase", and no background. Such a page is
  made by dropping it as a page of its own, or by hand. The changelog's "Not
  yet" line keeps this.
- **Subspecies / lineages as a kind.** A lineage is a trait with a choice; the
  rule form's choice makes it. A 2014 subrace file comes in as a species.
- **A species that sets scores.** A 2014 species with "+2 Dexterity" is read,
  and the line is shown as words with the warning "In the 2024 rules a species
  raises no score; the background does. This line is kept as words." The DM
  may add a rule by hand; the server's bound on Help does not count it until
  H1s.
- **Languages.** The app keeps none for bundled species either.
- **Balance and the simulator** for these three kinds. The gym measures
  subclasses.
- **Turning a saved subclass into a feat**, or the other way.
- **Taking the place of a bundled one.** A homebrew subclass with a bundled id
  does (`derive.js:1177-1184`, on purpose); the new kinds may not.

---

## BREW-H2. A whole class of your own

**State at 3.15.0: built.**

Changelog: 3.6.1. Large. Three places in `app/core/derive.js` (hard rule). Waits for BREW-H1 and for the whole of 3.13/3.14 to be joined.

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

**Built, and wider than first drawn.** The first drawing could hold a class that
casts as a bundled one or not at all. Many classes people write are neither:
they have a pool of points of their own, a die that grows, a list of things to
pick from, or half a caster's slots with another ability. "The extension" below
is what was added for them. Where it and an older line of this section differ,
the extension is what stands.

### The extension

The rule that kept it small: **a pool and a list are the two effects the engine
has already, `resource` and `choice`**, on the feature that gives them. The
review shows them apart, the saver puts them there, and opening the record takes
exactly those back out (`own: true` on a pool, a key that begins `own:` on a
list). New in the record are only facts no effect can say:

```
subclassLevel: 1 | 2 | 3                      // 3 when nobody said
columns: [{ key: 'coil_limit', name: 'Coil Limit', kind: 'number' | 'die', steps: [[1, 1], [3, 2]] }]
casting: { castsAs: one of the seven | null,  // whose slots, and how many it prepares
           ability: 'int' | null,             // null: the ability of castsAs
           points: { pool: 'Coils', cost: 'level' | { 1: 2, 2: 3 }, most: 'coil_limit' | null } | null }
spellList: [{ name, level }]                  // the saver copies the list of castsAs when none is given
options: { knacks: [{ id, name, cost, level, repeatable, prerequisite, text, effects }] }
```

- **Columns.** A number column is a word in every formula (`coil_limit + 1`),
  resolved at the level in that class. A die column is a die wherever a rule
  takes one (`coil_die`, `2 coil_die`). A key that is a formula word already
  gets `_own`. The sheet and the level-up card show every column.
- **A pool** may have `most` (spent at once) and `die`. Then Spend asks how many,
  rolls that many dice and says the total. Rests go by `recharge`, as before.
- **A list** is a `choice` `from: 'class options'`. An entry names the level it
  needs, whether it may be taken twice, and rules of its own, which count while
  it is chosen. `changes: 'rest'` lets it move at a long rest; `swap` only says
  at level-up that one may be changed in Build.
- **Points instead of slots.** A spell costs its level, or what the table of five
  says, and never more than `most`. A spell that grows asks at which level. The
  cast button names the price, a refusal names what is missing, and undo gives
  back what was paid.
- **Half a caster's slots** and its own ability or list: `castsAs` with `ability`
  or `spellList` filled in.
- **A high spell once a long rest** for a class with no slots: a pool of one and a
  `choice` from its spell list, from the level the review says.
- **A subclass** may carry `casting` too, with another ability or a pool to pay
  with. It never brings slots: those stay the class's.
- **The mapper** knows the class's pools, so "expend 1 Coil" in a subclass does not
  make a second pool with the wrong rest.
- **A damaged record never throws.** `store.js soundClass` drops steps, lists and
  effects that are not in shape; an unknown `castsAs`, or the warlock, is no casting.
- `derive.js` changed in about fifteen places and not three. For the twelve
  nothing moved: 240 heroes (each class at each level) and all 144 pairs give the
  same bytes before and after.

**What must hold around it** (put right after the review of the first build):

- **Missing.** With a class, a subclass, a species or a feat that is in no list
  here, `derive()` uses the maximum that was saved, so a blow, a heal and a rest
  count from the true number. A maximum set by hand still comes first. The die
  of a missing class is not known (`die: null`): none is spent on a short rest,
  and what was spent stays written.
- **Beside another.** A pool of a class of the table's own that something else
  of the hero has by the same name is called after its class too, "Coils
  (Tinker)", with everything that pays from it. The bundled one keeps its name.
- **Changed.** A column that is taken away is named in the review with every rule
  that went by it, also those of its subclasses. Until they name something else
  such a rule counts for nothing, and the sheet says so (`derived.missing`).
- **A die that starts later** is no die before that: no extra damage, and a bare
  fist does 1.
- **A pool** may give one back on a short rest and all on a long one
  (`recharge: 'long', shortRest: 1`), read from the words and in the review.
- **A backup** brings such a hero back. A class that is neither in the file nor
  here is said before restoring, and refuses nothing. One hero alone, in Build,
  is still refused when the class is not here.
- **What a hero may give** (`giving.py`) counts the skills, tools and raised
  scores of the class's rules up to the hero's level, and its tool when it is the
  first class. The features themselves are not given to others.
- **A made-up hero** for the printed sheet and for the balance measure puts the
  best scores where the class says: primary ability, casting, saves, Constitution.

**The reader** takes the facts from bold labels, two-cell rows and "label: value"
lines, and the rest from the level table: feats, the subclass's level, and each
column it does not know. A column named as something spent becomes a pool, one that
ends in "Known" a list with the entries under the heading of that name. Slot
columns up to the fifth level are read as half a caster. Everything guessed is
marked, and what was not placed stays in a feature's words. When the table names
features, others on the page are left out and named (they are most often those of
its subclasses).

**A limit that stays.** With the forge closed the server takes a subclass from a
player from level 3 on (`tools/table.py _only_names_subclass`). For a class that
chooses earlier, the sheet says the DM opens the forge for it.

### What the table gets

**DM side.** A page that reads as a whole class opens a review: name, hit
die, the two saving throws, how many skills from which list, armour and weapon
training, starting equipment, the features by level with their rules, at which
levels it gives a feat, and how it casts ("It does not cast", or "It casts as
a ..." one of **seven** bundled casters: bard, cleric, druid, paladin, ranger,
sorcerer, wizard). Saved, it is in the library. A homebrew subclass can name
it as its class.

**Player side.** Build's Class picker lists it as "Name (homebrew)". Hit
points, saves, skills to pick, features by level, feats at its levels, spell
slots and the spell list of the class it casts as, all follow. Its look is the
house style, or the class the DM named under "It looks like".

### The rule

The SRD extracts in `srd/` have **no rule for making a class**: a **house
choice** throughout. Two lines bound it:

- "Hit Point Dice, or Hit Dice for short, help determine a player character's
  Hit Point maximum, as explained in 'Character Creation.'"
  (`srd/rules-glossary.md:887`): a class must say its die, and the review will
  not save without one (d6, d8, d10 or d12).
- "A character gains proficiency with various weapons and tools from their
  class and background." (`srd/playing-the-game.md:604`): the class says its
  weapon, armour and tool training in the fields the bundled ones use.

Casting is the house choice that matters. Three honest ways: no casting at all;
"casts as" a bundled class (its slots, its ability, its spell list, its way of
preparing); a casting table of its own. **Picked: "casts as"**, because every
table the app has is keyed by a bundled class id (`rules2024.js:65`
`CASTER_PROGRESSION`, `derive.js:513` `CASTING_ABILITY`,
`rules2024.js:488-537` `spellbookProblems`) and a class that casts as one reads
all of them by one lookup. A table of its own is left out.

Two things are counted by a class's **id** and not by those tables, and
"casts as" does not reach them:

- **Pact Magic.** `CASTER_PROGRESSION.warlock` is 0 (`rules2024.js:68`); the
  pact slots come from `derive.js:534-536`, which counts levels where
  `c.class === 'warlock'`. A class that "casts as a warlock" would get no
  slots at all. **So the warlock is not offered.**
- **Sorcery Points.** `app/core/sorcery.js:19` counts levels where the class
  is `'sorcerer'`. A class that casts as a sorcerer gets the slots, the list
  and Charisma, and no Sorcery Points. The review says so.

### Shapes

```
class  { id, kind: 'class', name, ruleset, sourceFile, custom: true,
         primaryAbility: 'Intelligence', hitDie: 8, savingThrows: ['con', 'int'],
         skillChoices: 'Choose 2: Arcana, History, or Investigation',
         weaponProficiencies, toolProficiencies, armorTraining, startingEquipment,
         progression: [['Level', 'Proficiency Bonus', 'Class Features'], ['1', '+2', '..'], ..],
         features: [{ level, name, text, effects: [] }],
         subclasses: [],                       // always empty: its subclasses are homebrew records
         castsAs: 'wizard' | .. | null,        // one of the seven; never 'warlock'
         spellList: [],                        // empty: the list of castsAs is used
         basedOn: 'fighter' | null }           // the look; app/ui/classes.js:129-136 reads it already
```

`progression` is written by the saver from the features and the feat levels,
with "Ability Score Improvement" and "Epic Boon" in the "Class Features"
column, because `feats.js:412-417` `featLevels` reads them there. Default feat
levels 4, 8, 12, 16 and a boon at 19.

The id: H1's three refusals, and a fourth, a name a bundled class has
("Fighter").

| Where | Function | What |
|---|---|---|
| `app/core/store.js` | `sources()`, `listsHere()`, `notHere()` | `classes` = bundled + `ownOf(homebrew, 'class')` |
| `app/core/rules2024.js` | `castsAs(id, classes) -> id` (new, pure) | the class's `castsAs`, or the id itself for a bundled one |
| | `spellSlotsFor(classes, defs = [])` `:77-85` | rate by `castsAs(c.class, defs)` |
| | `spellbookProblems(...)` `:488-537` | lists and budgets by `castsAs` |
| `app/core/derive.js` **(hard rule)** | `:1173` | `f.effects?.length ? f.effects : classEffects[f.name] \|\| []`, as `:1196` does for subclasses |
| | `:513` | `CASTING_ABILITY[castsAs(id, sources.classes)]` |
| | `:956` | the spell list of `castsAs` when the class's own is empty |
| | `:1184` | done in H1; nothing more |
| | `:534-536` | **not changed**: no own class casts as a warlock |
| `app/homebrew/class.js` (new) | `readClass(part) -> record`, `blankClass()`, `classLacks(record, ..)`, `classWarns(record)`, `classReview(record, host)` | as `origin.js`; the level table is read by `blocks.js:337` `levelTable` |
| `app/homebrew/reader.js` | `CLASS_NAMES` use at `correct.js:65` | the subclass review's class picker also lists own classes |
| `app/homebrew/correct.js` | `DEAD_WORDS` | removed |
| `app/modes/build/build.js` | `classRow` `:722-745`, `:619` | class list from `listsHere()`; subclasses of an own class are the homebrew ones with `class === id` and not of a new kind |
| `app/core/levelup.js` | `openQuestions` `:82-91` | reads `compendium.classes` for "which subclass" and for `skillLines`: gets the new list |
| `app/modes/sheet/sheet.js` | `:259` (`skillLines(.., compendium?.classes)`), `:323-327` (the class's name), `:1607` | the new list; at `:1607` `!NEW_KINDS.includes(h.kind)` beside `h.class === id`, so a record of kind `class` is not offered as a subclass |
| `app/app.js` | `reconcileHp` | nothing more: H1's `notHere` already names a missing class, so no d8 is ever written down |
| `app/sim/runner.js` | `buildMatrix` | own classes are not swept (they have no bundled baseline); H1's scenario 17 already holds it |

Events: none.

### Who may see what

As H1: rules everybody plays by, the DM alone writes, the server's guard is the
one that is there, and **no server file is changed**.

- A class decides hit points and saves, which the server does not work out (it
  trusts the browser's derive for the sheet, `tools/table.py:2452-2456`). That
  is why the `derive.js` lines have a hard-rule review and test 12.
- **The save DC.** The first writing changed `_own_rules_reach_a_dc` for an own
  class. It is dropped. `dc_range` (`tools/table.py:2449-2481`) is by total
  level and the best score, not by class; its one line by class (`:2478`,
  `more = 1` for a hero with a `sorcerer` class) stands for what the
  sorcerer's own feature gives. An own class has its own features: it gets +1
  to a DC only through a `spell_dc` rule on one of them, and then the file
  already has the text `_DC_RULES` looks for (`:2434`). No honest DC of an own
  class is outside the range with the server as it is, and the dropped line
  would have switched the DC check off for the whole table as soon as any
  class file was there.
- **A missing class writes nothing.** With the class in no list `derive.js:1253`
  counts a d8. H1's `reconcileHp` holds the hero still, so a wounded d12 hero
  on a phone without the class keeps the hit points it had.
- `tools/giving.py has_feature` (`:1016-1027`) asks for a level in a bundled
  class or a homebrew subclass's feature by name. An own class's feature of
  the same name as a bundled one ("Bardic Inspiration") is not found by it:
  giving from an own class's feature is refused at the server. Closed side;
  left out (below).

### The steps, in words (the tests name them as FLOW and a number)

1. The DM drops `tinker.md`. The row, chip **Class**: "Tinker is a whole
   class. Look it over before it is saved." **Open the review**.
2. The review: **Name**, **Edition**, **Hit die** (d6, d8, d10, d12),
   **Saving throws** (two pickers), **Skills** ("How many" and a list to
   tick), **Armour**, **Weapons**, **Tools**, **Starting equipment**,
   **It gives a feat at level** (4, 8, 12, 16 ticked, and "An epic boon at 19"),
   **Magic** ("It does not cast" or "It casts as a ..." with the seven: Bard,
   Cleric, Druid, Paladin, Ranger, Sorcerer, Wizard; under it "Pact Magic, the
   Warlock's way, cannot be borrowed."),
   **It looks like** ("The house style" or one of the twelve). Then "Features",
   by level, as a subclass review shows them.
3. Warnings, none stops a save: "No feature was found for levels 7, 9 and 13."
   "It casts as a Wizard: its slots, its spell list and Intelligence are the
   Wizard's." "It casts as a Sorcerer: its slots, its spell list and Charisma
   are the Sorcerer's. Sorcery Points do not come with them." "The page speaks
   of Pact Magic. It is set to "It does not cast": choose another way, or leave
   it." "A class of the 2014 rules gets its subclass at another level. Look at
   the levels."
4. What stops a save: "Choose the hit die." "Choose two saving throws." "The
   rules have a Fighter already. Give yours another name." and H1's three.
5. **Save**. Toast: "Tinker is saved. Build has it under Class."
6. A subclass review's Class picker now ends with "Tinker (homebrew)".
7. In Build the player picks Class "Tinker (homebrew)". The card says "d8 ·
   Leads with Intelligence". Subclass lists the homebrew ones made for it, or
   "None available". Skills, feats and spells ask as for a bundled class.
8. A hero whose class is in no list here (removed, or a phone without the
   table's rules, or a file from another table): Build says "This hero's
   class, tinker, is not among the rules here. Choose another, or open this
   hero where the table is." The sheet keeps the level, shows no features of
   it, and says "Hit points are left as they were until it is." The number
   shown is the one stored; the d8 that `derive.js:1253` falls back to is not
   written down (`reconcileHp`, H1) and not shown as the hero's.

### Files touched

| File | Hard rule? |
|---|---|
| `app/core/derive.js` (about fifteen places) | **yes** |
| `app/core/rules2024.js`, `formula.js`, `store.js`, `levelup.js`, `heroacts.js`, `spellcast.js`, `casting.js` | no |
| `app/homebrew/class.js`, `class-review.js` (new; `sw.js`), `origin.js`, `effects.js`, `rule-form.js`, `mapping.js`, `rules.js`, `read-json.js`, `correct.js`, `door.js`, `reader.js`, `homebrew-ui.js` | no |
| `app/modes/build/build.js`, `app/modes/sheet/sheet.js`, `cast.js`, `agree.js`, `app/modes/lobby/lobby.js` | no |
| `tests/test_own_class.py`, `tests/own_class_pages.py` (new) | no |
| `app/core/engine.js`, `transfer.js`, `events.js`, `app/homebrew/sheet.js`, `emit-html.js`, `app/sim/campaign.js`, `app/modes/settings/settings.js`, `table.js`, `party.js`, `chronicle.js`, `app/ui/find-data.js`, `tools/giving.py`, `tools/make_pdf.py` | no |
| `serve.py`, `tools/table.py`, `app/modes/shop/pricing.js` | not touched |

### Tests

New files `tests/test_own_class.py` and `tests/test_own_class_holds.py`.

1. `test_a_class_file_opens_a_review` - **today**: "is a whole class. Build
   cannot use a class of your own yet".
2. `test_no_die_no_save` - "Choose the hit die."
3. `test_hit_points_saves_and_skills_follow` - d10, Con and Int saves, 2 of 3
   skills: a level 3 hero has 10 + 2x6 + 3xCon hit points, both saves
   proficient, "2 more skills". **Today**: the picker lacks it; forced in, hit
   points are counted with d8.
4. `test_its_features_carry_their_own_rules` - a level 1 feature with +2 AC
   unarmoured counts. **Today**: `derive.js:1173` gives a class feature only
   the bundled overlay, so it counts nothing.
5. `test_it_gets_a_feat_at_its_levels` - feats at 4 and 6: two slots at 6.
6. `test_casts_as_a_paladin` - level 3: the slots of half a caster rounded up,
   Charisma, the paladin's list in the spell picker. **Today**: no slots
   (`CASTER_PROGRESSION[...] ?? 0`).
7. `test_two_classes_one_of_them_own` - wizard 3 / own full caster 2: slots of
   caster level 5.
8. `test_the_warlock_is_not_offered` - the Magic picker has seven and no
   Warlock; a class file by hand with `castsAs: 'warlock'` is read as "It does
   not cast" with the warning, and derive gives it no slots and does not
   throw. **Today**: no picker.
9. `test_casts_as_a_sorcerer_says_what_is_missing` - the warning is shown, and
   the hero has the slots and no Sorcery Points pool.
10. `test_a_subclass_for_an_own_class` - saved with `class: 'tinker'`, picked in
    Build, its features count; and a record of kind `class` is not in any
    subclass picker (`sheet.js:1607`, `build.js:733`). **Today**: the picker
    offers the twelve only.
11. `test_a_dc_under_an_own_class_is_in_the_range` (server) - a level 5 hero
    of an own class that casts as a sorcerer, Charisma 18, true DC 15: not
    refused. **Today it passes** (the range is by level and score): a net, not
    a red test, shown failing once in a scratch copy with `dc_range`'s `best`
    lowered. It is here so that nobody adds the dropped line back.
12. `test_a_player_cannot_save_a_class` (server) - as H1 test 7.
13. `test_a_missing_class_says_so_and_writes_nothing` - a wounded d12 hero,
    the class record gone: the words of FLOW 8, and `hp.max` / `hp.current`
    in the store are what they were. **Today**: `reconcileHp` saves the d8
    numbers.
14. `test_derive_is_the_same_for_the_twelve` - the derived sheet of every
    pregen (`app/core/pregen.js`) is byte for byte what it was. It is the proof
    the three changed places of derive moved nothing for bundled classes.

Not measured by the gym: balance of an own class against the twelve (the gym has
no baseline for it), and the look of a class with no `basedOn` on every screen.

**Where it met the measure and the PDF reader** (the join after 3.12.0):

- **The measure plays it as itself.** `app/sim/ownhero.js`, `across.js` and
  `closest.js` were built beside this, for a subclass of an own class. With this
  `derive()` a class that casts as one of the seven has that class's slots, so a
  simulated fight casts its spells and it is judged. It was "not judged" before,
  for lack of exactly that. It stays "not judged" where no spell of it is one a
  fight shows (`tests/test_closest_class.py`). The measure takes the record as
  Build has it (`store.js ownOf`, through `balance.js ownClassOf`), and the scores
  of its made-up hero from `ownhero.js priorityOf`, not from `scoreOrder`.
- **A limit of points at once** is a number column (`kind: 'number'`). The measure
  goes by what the sheet says (`saveDcs[].points.most`): a limit that names no
  such column is no limit, there as here.
- **The live counter** (`app/homebrew/live.js`) takes a class as its record too:
  a subclass of an own class is then "known", and the class's pools and switches
  are there to pay from (`tests/test_live_count.py`). It still has no screen.
- **A species, a background, a feat and a whole class that a PDF book lists** have
  "Open the review" beside "Read" in the library. Tried with a species and a feat
  of books made for the tests; a background and a whole class of a book are not.

### Left out on purpose

- **A slot table of its own**, and **Pact Magic** for an own class, borrowed
  or its own. It has the slots of one of the seven, pays with points, or neither.
- **Sorcery Points** for a class that casts as a sorcerer.
- **Giving from an own class's feature at the server** (`giving.py has_feature`
  knows bundled classes and homebrew subclasses).
- **Multiclass prerequisites.** The app asks none of the bundled classes
  either (no such check in `build.js`).
- **Weapon Mastery counts.** A column for it is shown and not used.
- **Costs of a list's entries are words.** The engine takes a cost from a rule
  (`cost` of an action), not from the brackets after a name.
- **Balance in the gym.**
- **A class made by a player.**
- **A change to `tools/table.py`.** See "Who may see what".

---

## TABLE. No table of people has played it: the play-test kit

**The kit is built, in 3.15.0. No table has played it.** It is for
the version with the checks (decision 21), so it differs from the text below:

- Step 4 asks the phones, for the party and for one hero; the third check is asked
  aloud. `checks_of` counts by `call`. Its waits are the server's own clock.
- The fight step has the hit that waits for the DM, healing for others, and a save
  that carries a condition. `fights_of` counts hits and what landed, `healing_of`
  is new, and counts what a foe was given apart.
- Step 2 has a player prepare something first: "Play something" is empty on a first
  evening. "Somebody else" is named as what it is for and is not on the list to try.
- A test plays a short evening in browsers and holds the tool to what the app
  wrote. The text below said no browser.

Decisions 22 to 24 stand on their defaults: a clone only, a night file is
committed only by the one whose table it is, and only that person says a table
has played it.

Changelog: 3.12.0, 3.11.0, 3.10.0 and the checks. Small. Outside the app: no file under `app/`, no change to `serve.py` or `tools/table.py`. Waits only for your answer on which version the first evening is played on.

Drawn in `docs/NOT-YETS-WIRING.html`: the wiring of its group, and its own strip in the flow map.

### What the table gets

**DM side**

- One printed page, `docs/PLAYTEST.md`: seven steps for one evening of about two and a half hours, with
  the button to press at each step in the words the screen uses, and what to look for. Its first
  line says which version it is for: "For Toon Anvil 3.12".
- One printed note sheet (the second page of the same file): a line for each step with three boxes,
  **went well / got stuck / went wrong**, and room for a sentence.
- After the evening, one command on the DM's own computer, `docs\playtest\WHAT-WAS-TRIED.bat` (or
  `python3 tools/tried.py`), that reads what the app already wrote that night and prints what it can
  count by itself: how many turns each talk had, about how long a phone's move waited for the DM, how
  many saves came from phones and how many of those were real dice, and what it saw nothing of. It
  writes the same to one file. The file has numbers and times only, and no name.

**Player side**

- Nothing new on the phone. The play-test is of 3.12.0 as it was released.
- Three questions the DM asks aloud at the end (on the note sheet). A player who would rather not
  say it aloud writes it on paper and hands it to the DM. The app has no place for it: "Suggest this
  to the DM" stands only under a player's own journal line (`app/modes/chronicle/chronicle.js:445-448`)
  and is for the story ("I think the baron is lying", `app/core/suggestions.js:2`), so the kit does
  not use it.

**Who the kit is for: a clone, not the ZIP.** `.gitattributes` leaves `/docs`, `/tests` and
`/tools/*` (all but a named few) out of GitHub's ZIP, and `tests/test_easy_install.py:46-48` holds
the ZIP's top folder to an exact list. So the script, the tool and the launcher all live where the
ZIP does not reach (`docs/`, `tools/tried.py` with no `-export-ignore` line, the `.bat` inside
`docs/playtest/`), and the README, which is in the ZIP, does not point at them. Nothing in
`.gitattributes` or `tests/test_easy_install.py` changes; one new test holds that the ZIP has none
of the kit. Putting it in every DM's download is a later choice (decisions for the user).

**Why outside the app.** `docs/ROADMAP.md:11` says "before anything is changed or added". A kit built
into the Stage would change the screen that is being tried, and would need a release (the cache name
in `app/sw.js`). A page of words and a tool that only reads do neither. The other way (script lines in
the prep sheet, marks on the Stage, a button "Save what was tried") is under "Left out on purpose" and
in the decisions for the user.

### The rule

The SRD 5.2.1 has no rule for trying a game out. The kit is a house choice. The done-when is the
project's own, `docs/history/ROADMAP.md:77`: "nobody lost data, nobody was stuck, and no serious
finding is open."

What a step is held against at the table is in the SRD, and the script names it so that "went
wrong" means "against this line, in the part the app keeps":

| Step | The SRD line | Where it is read | What "wrong" means here |
|---|---|---|---|
| A talk | "The GM chooses the check, which has a default DC equal to 15 or the monster's Intelligence score, whichever is higher. On a successful check, the monster does as urged. On a failed check, you must wait 24 hours (or a duration set by the GM) before urging it in the same way again." | `app/data/compendium/glossary.json`, entry `influence` (`srd/rules-glossary.md:947`) | **Kept:** the base DC, 15 or the person's Intelligence, whichever is higher (`app/core/social.js:178`). Wrong is a base the screen shows that is neither. **Replaced on purpose:** the parts added to the DC (`social.js:179-187`) and the two clocks in place of "wait 24 hours" ("or a duration set by the GM"). Those are never "wrong"; they are "feels off" or nothing |
| A thing that is not named yet | "you can focus on one magic item during a Short Rest while being in physical contact with the item. At the end of the rest, you learn its properties and how to use them (but not any curse the item might bear)." | SRD 5.2.1, Magic Items, "Identifying a Magic Item" (`srd/equipment.md:2145`). **No file the app ships has this sentence**; it is checked by hand against the SRD and no test reads it | Wrong is a player who learns what it is before the DM says so, or learns a curse from it |
| A save in the fight | "You normally make a saving throw only when a rule requires you to do so, but you can decide to fail the save without rolling. The result of a save is detailed in the effect that allowed it." | `glossary.json`, entry `saving-throw` (`srd/rules-glossary.md:1238`) | Wrong is a save's result that is not what the effect says |
| A reaction | "Once you take a Reaction, you can't take another one until the start of your next turn." | `glossary.json`, entry `reaction` (`srd/rules-glossary.md:1197`) | Wrong is a second reaction let through before that hero's next turn |
| A group check | The SRD has none (`docs/ACTION-PLAN-3.13.md:285`) | | Never "wrong". "At least half" is a house choice; the note sheet asks whether the table took it as fair |

Hiding has no row. Step 2 is a group Stealth check against a DC the DM picks, and the SRD's Hide
action is another thing (DC 15, behind cover, "and you must be out of any enemy's line of sight").
Hiding as an action belongs to the checks design (the settled checks design, built in 3.15.0); its row
is not in the script yet.

The talk's two clocks, six ways and three manners are the app's own (`docs/foundry/research/3.12-design.md`);
the note sheet asks how they felt, and no SRD line judges that.

### Shapes

Nothing is added to a record, an event or the store. The tool reads what is there.

**What it reads** (all on the DM's computer, under `data/`):

- The whole log, the way the server reads it (`serve.py:384-389`, `event_files`): every
  `data/events-*.jsonl` in the order of their names, then `data/events.jsonl`. At 100 MB the live
  file is set aside under such a name (`serve.py:3187-3190`), and a night can lie across the two.
  One line each: `{ id, ts, type, characterId, sessionId, fightId, campaignId, payload }`.
  `sessionId` and `fightId` are the server's own stamp (`tools/table.py:2239`, `stamp_events`), so a
  night is told without guessing. **`ts` is not the server's**: it is the clock of the browser that
  wrote the line (`app/core/events.js:176`); the server fills it only when it is missing (`serve.py:3223`).
- `data/scenes/<id>.json`: a talk (`app/core/scenes.js:60`, `SCENE`): `state`, `sessionId`, `liveAt`,
  `simple`, `turns[{ n, heroId, moveId }]`, `heard[{ id, what }]`, `end: { how, deal, id }`.
- `data/drawer/<id>.json`: `state` is one of `waiting`, `given`, `veiled`, `shelf`, `known`
  (`app/modes/dm/drawer.js:47-72`).

**The lines it counts**

| Thing | From | How |
|---|---|---|
| A talk's turns | the talk's `turns` | their number, as the talk stands at the end |
| Taken back | `social_turn` with `back: true` (`app/modes/dm/social.js:1085`) | counted |
| A move from a phone | a turn whose `moveId` is not null (`app/core/social.js:402`); null is a turn the DM typed | counted for each talk |
| Rolled on the phone, or real dice | the `social_move` of that `moveId` (`app/core/scenes.js:362`): `total` is null and `dice` is set when the phone rolled; `total` is a number and `dice` null when the player typed real dice (`app/ui/components/sceneside.js:122-123`, `:153`) | counted apart |
| About how long a move waited | the `ts` of that `social_move` (the phone's clock) to the `ts` of the **last** `social_turn` with that turn's `n` that is not `back` (the DM's clock). A turn taken back and played again leaves two lines with one `n` (`social.js:1085`); the last one is the turn that stands | the middle value and the longest, said as "about". A wait below nothing, or with no line to pair, is "could not be told" and is not in either number |
| Moves not used | the talk's `heard[].what == "passed"` | counted, as **"not used"**. The mark is written by the DM's "Put aside" (`scenes.js:347`, `passMove`) and also when a player sent another move in its place (`scenes.js:314-319`, `hear`); nothing saved tells the two apart, so the page does not say "put aside" |
| How it ended | the talk's `end.deal`, 0 to 5, an index into the six ends of `app/data/social.json:76` (the same as `social_end.payload.deal`, `scenes.js:483`) | "step `deal + 1` of 6". `end.how` is a second fact: `over` is "it ran its course", `stopped` is "you ended it" (`app/core/social.js:556-574`). Either missing: "How it ended could not be told" |
| One roll decides | the talk's `simple` | yes or no. By itself such a talk ends at step 2 or step 5 (`social.js:563`) |
| A save answered on a phone | `save_rolled` (`app/ui/components/fightside.js:105`): `{ call, total, by }` | by `call` and `fightId`; `by: "hand"` is real dice (`fightside.js:171`), `by: "player"` was rolled there (`:158`) |
| A reaction called | `reaction_called` (`fightside.js:287`) | counted for each fight |
| A fight | `encounter_start`, `encounter_end` (`app/modes/dm/runner.js:934`, `fightReport`): `{ outcome, rounds }` | rounds, minutes (both lines are the DM's, one clock) |
| A spell cast in a fight | `spell_cast` with that `fightId` | counted, leaving out a cast its caster took back: a `journal` line of the same `characterId` whose `payload.back` is the cast's `payload.act` (`app/core/fight.js:777-779`, as `openAsks` does) |
| A thing said to be what it is | `item_known` (`app/core/veil.js:116-121`), one line for each hero who held it | counted by thing, not by line: the lines of the night with the same `payload.was` and `payload.item` are one. The two words are used to tell lines apart and are never printed |
| Things given veiled and not yet said | drawer records with `state: "veiled"` | counted, and said to be of all nights (a drawer record has no night) |
| A check | Today nothing marks one: during a watch the players' rolls are plain `roll` lines (`app/modes/dm/party.js:294-306`) and the watch is kept in the tab. With 3.13's call, its lines (below, "Where it meets the checks") | "not seen", or counted by `payload.call` |

**Not counted, because nothing saved shows it:** a total the DM changed. "Another total" is kept in
the tab (`view.edits`, `app/modes/dm/social.js:859`) and no line marks it. A phone-rolled move
carries no total at all (the DM's side works it out, `app/core/social.js:274-278`), so the turn's
total cannot be held against the move's. It is listed on the page under "The app saw nothing of".

**New file `tools/tried.py`** (Python, the standard library only, no import of `serve` or `table`):

```python
def log_files(data: Path) -> list[Path]
    """events-*.jsonl by name, then events.jsonl: the same files in the same order as serve.event_files."""

def read_lines(data: Path) -> tuple[list[dict], int]
    """Every line of every log file that is an object, and how many could not be read."""

def nights(lines: list[dict]) -> list[dict]
    """[{ sessionId, first, last, lines }], oldest first, from the server's own sessionId."""

def read_kind(folder: Path) -> tuple[list[dict], int]
    """The records of one kind, and how many files could not be read."""

def talks_of(lines, scenes, session_id) -> list[dict]
    """[{ turns, back, from_phone, rolled_there, real_dice, typed_by_dm, not_used,
          wait_mid, wait_long, wait_untold, deal, how, one_roll, minutes }]
    deal is 0..5 or None; how is 'over', 'stopped' or None; a wait is seconds or None."""

def fights_of(lines, session_id) -> list[dict]
    """[{ rounds, minutes, outcome, saves, rolled_there, real_dice, reactions, casts }]"""

def loot_of(lines, drawer, session_id) -> dict        # { said, still_veiled }
def checks_of(lines, session_id) -> dict | None       # None: no line of a check is in this log
def tried(lines, scenes, drawer, session_id) -> dict  # all of the above, with `not_seen: [str]`
def as_text(found: dict) -> str                       # the page: numbers, times, fixed words. No name
def main(argv=None) -> int                            # --night <sessionId>, --nights, --data <folder>, --out <file>
```

There is no number for the gap between two nights in it: a night is the server's `sessionId` and
nothing else.

`as_text` is built only from numbers, times of day, and words that stand in this file. It never copies
a string out of a record or a payload: not a title, a name, a note, an id. That is the whole of its
privacy rule, and one test holds it.

**What it writes:** `data/tried/<date of the night>.md`, and the same to the window. `/data/` is in
`.gitignore:17`, so it cannot be committed by mistake.

**New file `docs/playtest/TEMPLATE.md`**, which the DM copies for each night. Its first lines:

```
No names of people. A hero by their class ("the rogue"), a person of the world by what they are
("the innkeeper"). Nothing the players are not to know yet. This file is committed and can be read
by anyone who can read the repository.
```

Whether a night file is committed at all is a decision for the user (`docs/` is tracked and the
remote is on GitHub). The tool's page is safe by its test; what a person types is safe only by that
line.

**Where it meets the checks (3.13/3.14).** It touches none of their files. the settled checks design section
1.2 names three lines: `check_called` (one line for **each hero**, id `<call>.<heroId>`),
`check_answered` (`by: player | hand | dm`) and `check_closed`. So `checks_of` counts a check by
`payload.call`, not by lines, and answers by `by`. Until such lines are in the log it answers None
and the page says "Checks: the app does not mark which rolls were a check you asked for. See your
notes." Two of the script's words must follow that design: "Watch for it", and "Stop watching",
which the settled checks design, line 296 renames to "Finish the check" where phones were asked.

### Who may see what

- The tool runs on the DM's computer, from the DM's own window, and reads files. It opens no
  connection and starts no server. Nothing leaves the table.
- **The server is not touched**, and must go on refusing: `tried` is not in `serve.KINDS`
  (`serve.py:56`), so no record route reads or writes `data/tried/` (they read `<id>.json` under a
  kind: `serve.py:2272`, `:3281`, `:4036`), for a player or for the DM over the wifi; static files
  come from `app/` only (`serve.py:46`); and the daily copies and the backup are built from the
  kinds and the event files (`serve.py:939`, `:1043`, `:388`).
- The page holds no name, so the DM can hand it back whole. What the DM types into a night file is
  held by the template's first lines and by nothing else.
- **Fails closed.** A talk or a drawer file that cannot be read is "1 could not be read" and nothing
  of it is shown. A line of an unknown type is not counted and not shown. A night with no
  `sessionId` is not guessed at: "No night is marked in the log. Open a table and play first."
  A wait that cannot be told is not printed as a number.
- Players' phones are not read. What a phone showed, a player says.

### Files touched

| File | New? | Hard-rule file? |
|---|---|---|
| `docs/PLAYTEST.md` | new | no |
| `docs/playtest/TEMPLATE.md` | new | no |
| `docs/playtest/WHAT-WAS-TRIED.bat` | new (the same finding of Python as `2-RUN-Toon-Anvil.bat`, then `tools\tried.py` from the folder two above, then `pause`) | no |
| `tools/tried.py` | new; stays out of the ZIP by `/tools/* export-ignore` | no |
| `tests/test_tried.py`, `tests/test_playtest_words.py` | new | no |
| `docs/ROADMAP.md` | the "Next:" line names the kit | no |

Not touched: `tools/table.py`, `serve.py`, `app/modes/shop/pricing.js`, `app/core/derive.js`, anything
under `app/`, `README.md`, `.gitattributes`, `.gitignore`, `tests/test_easy_install.py`. So no cache
name, no shell list, no preload hint and no version moves; `python3 run.py --check` has nothing new
to say; and the ZIP's exact list (`tests/test_easy_install.py:46-48`) and its three launchers
(`BATS`, line 23) stay as they are.

### Tests

All in Python with made-up lines in a temporary folder; no browser. The made-up lines are shaped as
the app writes them: a phone-rolled move has `total: null` and `dice: [a, b]`, a real-dice move has
`total: <n>` and `dice: null`, and a `social_turn` always has a total. On the base every test of
`tests/test_tried.py` fails because `tools/tried.py` is not there; that is not the proof asked for
by `.foundry/rules.md` ("Before a builder hands in"), so each has the break that shows it failing
for its own reason, made in a scratch copy with the network blocked.

| Test | What it shows | The break that makes it fail |
|---|---|---|
| `test_tried.Nights.test_the_last_night_is_the_servers` | Two `sessionId`s give two nights and the last is taken; lines with none make no night | `nights` groups by the day of `ts` |
| `test_tried.Nights.test_a_night_over_two_log_files_is_one` | Half the night in `events-20261227-200000.jsonl`, half in `events.jsonl`: one night, every turn counted once | `log_files` gives only `events.jsonl` |
| `test_tried.Talks.test_turns_and_what_was_taken_back` | A talk with 3 turns and one `back: true` line is "3 turns, 1 taken back" | turns counted from `social_turn` lines (gives 4) |
| `test_tried.Talks.test_a_phone_roll_has_no_total_and_is_not_a_change` | A real phone move (`total: null`, `dice` set) with a turn total of 17: counted as "rolled there", and the page has no word "changed" outside "saw nothing of" | a `changed` count of `turn.total != move.total` is put back |
| `test_tried.Talks.test_real_dice_are_told_from_a_phone_roll` | `total: 14, dice: null` is "with real dice"; a turn with `moveId: null` is "typed by you" | the two swapped |
| `test_tried.Talks.test_a_turn_taken_back_and_played_again_waits_once` | Two `social_turn` lines with `n: 2`, a `back` between them: the wait runs to the last one, and there is one wait for that turn | pairing with the first line of that `n` |
| `test_tried.Talks.test_a_phone_clock_a_minute_ahead` | The move's `ts` is 60 seconds after its turn's: "could not be told" is 1, no number below nothing is in the page, and the middle and longest are of the other moves only | the wait printed as it comes out |
| `test_tried.Talks.test_a_changed_mind_is_not_called_put_aside` | Two `heard` marks `passed` (one from `passMove`, one from a move sent again): "2 moves were not used", and the words "put aside" are in the page only under "saw nothing of" | the line worded "you put 2 moves aside" |
| `test_tried.Talks.test_how_it_ended` | `end: { how: 'stopped', deal: 0 }` is "You ended it, at step 1 of 6"; `{ how: 'over', deal: 4 }` with `simple` is "It ran its course, at step 5 of 6"; no `end` is "could not be told" | the step read from `end.how`, or `deal` printed without the 1 added |
| `test_tried.Fights.test_saves_by_phone_and_by_real_dice` | `save_rolled` with `by: "hand"` is counted apart from `by: "player"`, by `call` and `fightId` | `by` not read |
| `test_tried.Fights.test_a_reaction_is_counted_in_its_fight` | `reaction_called` of another fight is not counted here | `fightId` not read |
| `test_tried.Fights.test_a_cast_taken_back_is_not_a_cast` | Two `spell_cast`, one followed by the caster's `journal` line with `back` equal to its `act`: "Spells cast: 1" | every `spell_cast` counted |
| `test_tried.Loot.test_one_thing_held_by_two_is_one` | Two `item_known` lines of one thing for two heroes, one drawer record `veiled`: "1 was said", "not yet said: 1 (all nights)" | counting lines |
| `test_tried.Checks.test_none_today_says_so` | No line of a check gives None, and the page says "does not mark which rolls were a check" | `checks_of` answers `{}` |
| `test_tried.Checks.test_a_check_is_counted_by_its_call` | Three `check_called` lines with one `payload.call` (ids `<call>.<heroId>`) are one check | counting lines |
| `test_tried.ThePage.test_no_name_is_in_it` | Titles, names, notes, ids and payload words all carry a mark (`KEPT...`, as `tests/test_talk_evening.py:32` does); none is in the page or the file | a talk's title printed |
| `test_tried.ThePage.test_what_cannot_be_read_is_counted_and_not_shown` | A broken scene file and a broken log line: "1 could not be read", and no part of either | the broken line's text put in the page |
| `test_tried.ThePage.test_nothing_is_sent` | `main` runs with `socket.socket` made to raise | `main` opens a socket |
| `test_tried.NotServed.test_no_road_gives_the_page` | With a file in `data/tried/`, a player and a DM over the wifi get 404 for it by every road `tests/test_routes.py` knows and by the static road (`/data/tried/...`, `/../data/tried/...`) | static files served from `ROOT` in place of `APP` (`serve.py:46`). Passes on the base, as it should |
| `test_tried.NotServed.test_tried_is_no_kind` | `"tried"` is not in `serve.KINDS` | `"tried"` added to `KINDS`. Passes on the base |
| `test_tried.NotServed.test_the_zip_has_none_of_it` | `git archive --worktree-attributes` (as `tests/test_easy_install.py:31` makes it) has no `PLAYTEST.md`, no `tried.py` and no fourth `.bat` | `/tools/tried.py -export-ignore` added, or the `.bat` moved to the root |
| `test_playtest_words.TheScript.test_every_word_stands_where_the_script_says` | Each `**bold**` word of the script's steps is a row of "Where each word stands", is a quoted string in the file named there, and, where a place is named, lies between that function's first line and the next function | "Ask for the save" listed for the form (`callForm`); a word listed for the wrong file |
| `test_playtest_words.TheScript.test_it_is_for_this_version` | The script's first line names the first two numbers of `VERSION` | `VERSION` moved to 3.13.0 with the script left alone: the release that brings the checks must put in the other step 2 |
| `test_playtest_words.TheScript.test_three_srd_lines_are_the_apps` | The talk, save and reaction quotes are each inside the text of the `glossary.json` entry named (`influence`, `saving-throw`, `reaction`), and the script says of the identify line that it is checked by hand | one word of a quote changed |
| `test_playtest_words.TheScript.test_it_touches_each_untried_thing` | The script has a step for a talk, a thing not named, a save, a reaction and a group check | a step taken out |
| `test_playtest_words.TheTemplate.test_it_says_no_names_first` | `docs/playtest/TEMPLATE.md` begins with "No names of people." | the line taken out |

The words test runs on the tree it is in, so on a 3.12 tree it holds the 3.12 script against the
3.12 app, and the step 2 of 3.13 is held only once it is put in.

What no test measures, and the hand-in must say: whether the script fits in an evening; whether the
questions are the right ones; the identify quote (no shipped source); whether a person kept names
out of a night file; and whether `WHAT-WAS-TRIED.bat` runs on Windows (the `.bat` tests of
`tests/test_easy_install.py` run on Windows only and do not know this file). Only the first night
shows the first two; the script is changed after it.

### Left out on purpose

- **The script inside the app**: its lines on the prep sheet (`app/core/prep.js`, a `try` and a `went`
  on a line), three buttons on the Stage's fold (`app/modes/dm/tonight.js`), a button "Save what was
  tried" beside the Story's export (`app/modes/dm/story.js:466`). It is the nicer evening for the DM
  and it would be safe (a prep sheet is already refused to every player: `redact_prep`, `DMS_OWN`,
  `tools/table.py:1715`, `:2144`). Left out because it changes the Stage before the Stage has been
  tried, against `docs/ROADMAP.md:11`. After the first night it is a middle-sized job.
- **The kit in the ZIP every DM downloads.** It would need `PLAYTEST.md` and a fourth launcher at
  the root, a `-export-ignore` line for `tools/tried.py`, and the exact list of
  `tests/test_easy_install.py:46-48` changed. The first table is the user's own, on a clone.
- **A mark for a total the DM changed, and one that tells "put aside" from "sent again".** Each
  would be a new field written by `app/modes/dm/social.js` or `app/core/scenes.js`, and so a change
  to the talk before it has been tried. The page says it saw nothing of either. Both are good rows
  for after the first night.
- **A true wait.** It would need the server's own time on each line (`serve.py`, a hard-rule file).
  The rough number is enough to see "seconds" from "minutes".
- **Keeping the red messages** the DM's screen showed. It would need a change in `app/core/store.js`
  (`toast`). The DM copies them by hand this once.
- **Anything from a phone.** No count, no timing, no error leaves a player's phone, and the
  suggestion box is not used for what a player thought of the evening.
- **Timings of the screens.** `app/core/perf.js` keeps them in the page and nowhere else; the tool
  cannot read a page. A slow screen is a sentence on the note sheet.
- **A save no phone answered, and what the DM said to a reaction.** Neither is written anywhere
  today (`save_rolled` and `reaction_called` are the players' lines; the call itself lives in the
  fight's record and goes when it is applied). The page says so in its last lines.
- **Names in the page**, also behind a switch. A page that can be handed back whole is worth more.
- **Reading `inbox/` or `data/`** by the crew. Both are closed (`.foundry/rules.md`, "Always"). The
  user carries the night file into `docs/playtest/` by hand, and that is the only way in.
- **A second script** for a long campaign night, a one-on-one, or play by video. One evening first.
- **Hiding** (built since). **Curses, selling an unnamed thing, the Hobgoblin
  Captain's neighbours, Composure** and the other "Not yet" lines: they belong to other groups. The
  script does not go near them.

---

## The checks still to do

**All seven are built and went out in 3.15.0.** Only the last line is open: no evening
has been played with them. The table is as it was.

Not designed here. The plan is `docs/ACTION-PLAN-3.13.md`; section 0 says what is
built. They are drawn in `docs/NOT-YETS-WIRING.html` in their own colour.

| ID | Still to do | Hand | Meets which item here |
|---|---|---|---|
| CHK-04 | A DC the DM says, shown on the phone's card | phone | none |
| CHK-05 | The call on the players' phones: three kinds of line in the log, one for each hero; a kept DC never leaves the DM's tab | guard, then desk and phone | TALK-B and SAVE-1 (`serve.py`, `db.js`); SAVE-1 (`events.js`, under `logAll`) |
| CHK-08 | One call to every phone, "At least half of you must make it." | desk, phone | none |
| CHK-09 | A hero's Stealth total kept as the DC to find them | guard (`giving.py`), desk, phone | FIGHT-C1, FIGHT-C2, BREW-H1s (`giving.py`) |
| CHK-10 | Help with a tool | guard (`giving.py`, `effects.json`), phone (`derive.js`) | FIGHT-A1 (`effects.json`); FIGHT-C1, BREW-H1 (`derive.js`); BREW-H1s (`may_use`) |
| CHK-11 | "Call it", wherever the DM reads a DC | desk | LOOT-a, LOOT-b (`drawer-panel.js`) |
| CHK-13 | Starting to make a thing | craft | LOOT-b, BREW-H2 (`sheet.js`) |
| the checks' own Not yet | No evening has been played with them | none | TABLE: the same kit, with a first line that says 3.13 |

The hands: the guard lands first and alone (`serve.py`, `tools/table.py`,
`tools/giving.py`, `db.js`, `effects.json`). Then the desk, the phone and the
craft hand side by side. Then one joiner for `sw.js` and `index.html`.

## A suggested order of building

**Mostly done.** What is left: FIGHT-C2, then
FIGHT-C1; the rest of FIGHT-A1; and LOOT-b once the other branch is decided. The rest
of this section is as it was.

What decides the order is which files two items share. Where two share a file
they go one after the other, and the same joiner joins both.

**Now, on 3.12.0, side by side (no shared file among them):**

| Item | Files | Note |
|---|---|---|
| LOOT-a | `drawer-panel.js`, `veil.js`, `drawer.js`, `shop.js` | First and alone in `drawer-panel.js`, before any hand of the checks opens it |
| LOOT-c | `materials.js`, `casting.js` | |
| FIGHT-B, and FIGHT-A2 if wanted | `runner.js`, `fight.js`, `fightdesk.js` | One hand for both |
| BREW-H1 | `app/homebrew/*`, `store.js`, `feats.js`, `build.js`, `app.js`, one line of `derive.js` | **Hard rule**: its own reviewer. The line lands before the checks' phone hand opens `derive.js` |
| TABLE | `docs/`, `tools/tried.py`, tests | Waits only for your answer on the version |

**Then the checks' guard hand, alone.** Nothing else touches `serve.py`,
`tools/table.py`, `tools/giving.py`, `db.js` or `effects.json` while it works.

**Then the checks' desk, phone and craft hands, and their join.**

**After the join, three queues. Each queue goes in order; the queues can run side by side:**

| Queue | Order | Why in this order |
|---|---|---|
| `serve.py` (**hard rule**, an outside reviewer for each, one at a time) | TALK-B, then TALK-C (same builder), then SAVE-1 | All three meet in `serve.py` or `db.js`. TALK-B and TALK-C share `core/social.js` and `dm/social.js` |
| `giving.py` and its twin `giving.js` | FIGHT-C2, then FIGHT-C1 (**hard rule**: `derive.js`), then BREW-H1s | The same functions in `giving.py`; BREW-H1s also needs the guard's `may_use` |
| the DM's fight and the drawer | FIGHT-A1 (then FIGHT-A2 if not done), and LOOT-b | FIGHT-A1 needs the guard's `effects.json` and the phone hand's `cast.js`. LOOT-b needs LOOT-a and the desk's and craft hand's `drawer-panel.js` and `sheet.js` |

SAVE-1 and FIGHT-A1 both change `runner.js` around Apply: not at the same time.
FIGHT-A1 calls its new step from `applyCall`, after the landing, so it does not
matter which lands first, but the second one is read against the first.

**Last:** BREW-H2 (**hard rule**, three places in `derive.js`; waits for BREW-H1
and the whole join). TALK-A only if you turn D7 round.

Files more than one item changes, for whoever joins:

| File | Items |
|---|---|
| `serve.py` | TALK-B, SAVE-1, the checks' guard |
| `app/core/db.js` | TALK-B, SAVE-1, the checks' guard |
| `app/core/events.js` | SAVE-1 (`linesOf`, `tellLines`, which the checks' `logAll` then uses), LOOT-b (`describe`) |
| `app/modes/dm/runner.js` | SAVE-1, FIGHT-A1, FIGHT-B |
| `app/modes/dm/fightdesk.js` | FIGHT-A1, FIGHT-A2, FIGHT-B |
| `tools/giving.py`, `giving.js`, `effects.json`, `effects.js` | FIGHT-C1, FIGHT-C2, BREW-H1s, FIGHT-A1 (`onFail`), the checks' guard |
| `app/core/derive.js` | FIGHT-C1, BREW-H1, BREW-H2, the checks' phone hand |
| `app/modes/sheet/sheet.js` | LOOT-b, BREW-H2, the checks' craft hand |
| `drawer-panel.js` | LOOT-a, LOOT-b, the checks' desk hand |
| `core/social.js`, `modes/dm/social.js` | TALK-A, TALK-B, TALK-C |
| `sw.js`, `index.html` | TALK-B (a data file), BREW-H1 (`origin.js`), BREW-H2 (`class.js`), LOOT-a (a preload) |
| `app/app.js` | TALK-B (the seat), BREW-H1 (`reconcileHp`) |

Two functions would both be called `newCall`: one in `core/fight.js` today, one
in the checks' `core/checks.js`. No item here adds a third.

## Decisions that are yours

Only what the designs could not settle. Each has what the design does if you say
nothing.

**Talk**

1. Composure (TALK-A). It stays out unless you say so, and unless you say what it was meant to be: that is written nowhere. If nothing is said: not built, and the changelog line stays.
2. Should a phone be told when a talk breaks? The design says no: the player sees the talk until the DM ends it.
3. TALK-B closes the DM's words to a player who has only the table's address. A player with their own copy of Toon Anvil can still read them, and the screen says so. Is that enough? If not, the only other way is to ship no words at all.
4. After TALK-B a second browser with no seat, the DM's own computer included, cannot open a talk at an open table. It is told to join as the DM.
5. An empty answer from Ollama becomes a refusal in words for every Ollama job, not only this one.
6. Who runs the trial of TALK-C, with which three models, and what counts as passed. The design proposes: you or a person you name; no more than 4 faulty answers in 48 for a model to be named in the changelog.

**Saving**

7. All or nothing is a house choice: if one hero's sheet cannot be saved, nobody is hurt and the DM presses Apply again. The other way (hurt who can be hurt) is what the app does today.
8. With no table and no server (one browser alone), the smaller promise stays: one by one, as today.
9. Two older tests, `tests/test_asks.py:703` and `:732`, test the one-by-one path. Kept for the path with no server, or dropped.

**Loot**

10. A shop pays half of what the look is said to be worth, as for anything. Or the full amount, or nothing ever.
11. The desk is the one lock that keeps a curse back from the entry a player is sent. A second lock in `tools/table.py` would need a mark on the entry that the players could read. The design does not add one.
12. Ending a cursed attunement asks first and does not refuse: the app does not know whether Remove Curse was cast.
13. Things made before this, and words with no mark for a curse (the Mysterious Deck): told whole, as today, with one sentence that says so.

**Fight**

14. FIGHT-A2: the DM says who is near the captain, once a fight. The other way is to measure on the map, which only works when every token is placed.
15. FIGHT-B: ten minutes. Any number works.
16. FIGHT-A1: an attack that has a save inside it (a Ghoul's claw) has its button now. Which eleven spells are marked first is a list in the section, to change as you like.

**Homebrew**

17. BREW-H2 now or later. It is large and waits for everything else.
18. A class of your own casts as one of seven bundled casters or not at all. No table of its own, no Pact Magic.
19. A name the rules already have is refused, for all four kinds.
20. A feat of your own that raises a score turns the server's check of a spell DC off for that hero, as the bundled ones do. The other way is a change to `tools/table.py`.

**A real table**

21. Which version the first evening is played on: 3.12.0 as released, or after the checks are joined. The kit's first line follows.
22. Is a night's file committed? `docs/` is tracked and pushed. The template's first lines say "No names of people."
23. Is the kit for the clone only, or also in the ZIP every DM downloads?
24. Only you sign "a table has played it". The crew does not write that sentence.

## What could not be placed

- What Composure was meant to be. Decision D7 says it stays out and nothing in the repository says what it is.
- The fight design's table of where it meets the checks names an older draft of the checks (a kind called `checks`, `redact_check`, `may_know_tool`). The settled checks design has lines in the event log, `_refuse_check`, `plain_check` and `may_use`. This file and the drawings use the settled names. No hand of the checks lists `fightdesk.js`, so FIGHT-A1, A2 and B have it to themselves.
- The loot design points to an earlier draft of the checks for materials counted as coin. That draft is not the settled one; LOOT-c does not depend on it.
- The spell list of SRD 5.2.1 is not among the extracts the crew read. Spell words are quoted from `app/data/compendium/spells.json`.
- The sentence that a Short Rest tells a thing's properties "but not any curse" is in no file the app ships. It should be checked by hand against the book before LOOT-b says it on a screen.
- The picture for an adventure's map (see the first table) has no design.
- What homebrew still leaves out after H2 becomes the changelog's new line: a background or a 2024 species read from a PDF, a casting table of your own, Pact Magic, Sorcery Points, a spell list of your own, and anything a player makes or the DM keeps secret.
