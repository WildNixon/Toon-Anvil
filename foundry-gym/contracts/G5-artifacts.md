# G5 artifacts: 3.12: a social scene that is settled by rules

**Changed 2026-12-25, against the code at `b4a1865` (3.11.0), before any lane, prereg, pin or 3.12 code.** No bar went down and no least number.
What changed: a move may say what the hero brings to the roll (`lean`, `attitude`) and the dice what was added (`added`), because the app counts
given effects and conditions in every d20 roll since 3.7.0; rule 4 says the 2024 rule for Advantage and Disadvantage at once, which gives the same
answer as before for every move without those fields, the band's among them; a posted move has `lean`, `added` and `from`, with two refusals more;
a person is sent without `createdAt`, which the shipped list (`NPC_FIELDS`) never had; what a scene's record holds besides, and what a `back` leaves
alone (`leans`, `acts`); how a stream is asked with a seat; the least numbers of `turns`, `simple` and `posts` went up for the new cases; two rows more in "How the
builder shows it works".

**Changed again the same day, after two more readings, against `2da9d28`; still no lane, prereg, pin or 3.12 code.** No bar and no least number went down; `routes` and `posts` went up.
A token is played once in a scene (`token_spent`); a turn after a token is a fresh pick for the band's party, with the same odds; a move has an `id`, kept as `moveId`; a person
keeps a list of the talks written to them (`social.talks`, in place of `lastScene`), and a talk written late moves regard and not the feelings; what the party found out about a
person with no sheet is kept; the ids of what an archetype fills in; the order of filling in and leaving out; `seen` on a refused line and at the end of a clock. A phone is sent no id
of an objection, is told which tokens its hero has played, and is sent no talk of another campaign than the table's. A posted move has a `throw`.

The builder's side writes this file before any code. The grader reads it, then writes the prereg and the lane from it, and pins
this file by its sha256. After the pin, change it only by adding a dated amendment at the end; the grader pins each one again.

Written 2026-12-25T06:20+00:00 by a temp (planner), builder's side, at `1bda952`, before any 3.12 code. No counted data existed.
The design is `docs/foundry/research/3.12-design.md`; nothing in it is needed to grade a line. It is written with the amendments
of G1 to G4 built in. Mended the same day, before any code, lane or pin, after two readings by others: rules 2 to 6, the simple
scene, `back`, `routes.jsonl` and `ends.jsonl`.

## What is under test

Toon Anvil 3.12 as it ships in this checkout: the modules under `app/` that a browser loads, the file `app/data/social.json`, and
the server (`serve.py`, `tools/table.py`). Six requirements of `docs/foundry/ROADMAP.md`:

| Requirement | What must hold | File |
|---|---|---|
| SOC-01 | A turn moves the clocks by the rules, the same way every time. With every extra off, one roll decides at the 2024 DC. The DM can do any of it by hand and take it back | `turns.jsonl`, `simple.jsonl`, `hands.jsonl` |
| SOC-02 | What a hero did in the Story can be played as a token. One that fits an objection answers it with no roll and locks a fact. A fact that shows up an earlier claim raises Suspicion by 2 | `hand.jsonl`, `tokens.jsonl` |
| SOC-03 | In every state the person has an answer to give, and a line to say it with | `replies.jsonl` |
| SOC-04 | The shipped engine, played by seed, comes to the band's numbers | `band.jsonl`, `play.jsonl` |
| SOC-05 | A phone is sent the allowed fields of a live scene and no others, by any route, and can post no move but its own | `routes.jsonl`, `posts.jsonl` |
| SOC-06 | A scene ends once: regard moves by at most 1, a tied faction by 1, one rumour line opens a thread | `opens.jsonl`, `ends.jsonl` |

## The command

From the checkout's top. It needs `node` (22 or later) and `python3`, both on the host already, and nothing else: no browser, no
network beyond this computer's own address, no package. `GYM_RUN_DIR` names the run folder, which exists and is empty.

    node tools/g5_collect.mjs

It starts `tools/g5_collect.py` itself for `routes.jsonl` and `posts.jsonl`. That part runs the shipped server on a free port of
`127.0.0.1` with a throwaway data folder outside the checkout, asks it over HTTP, and removes the folder. The checkout's `data/`
is never read.

- **It holds no copy of a rule.** A case says what is asked. Every answer is what a shipped function or the server gave.
- **What the app answers never stops a run.** When a shipped function throws for a case, or gives nothing where something is due,
  the line is written all the same with its case as asked, `app_error` (text: which function, and what it said), and null for each
  answer that could not be had. **A line with `app_error` is a wrong unit, whatever else it holds.** A sound run has none.
- **It writes nothing and does not exit 0 in three cases only**: `GYM_RUN_DIR` is not set or `G5_BREAK` is not a word it knows; a
  module or function it needs is not there at all (it says which); its own cases are fewer than the least numbers below. Those are
  counted over the cases, by what each was built to ask, before any answer is looked at.
- The cases are fixed. Two runs on one commit write the same rows, but for `g5-manifest.json` and the `raw` fields (server answers
  hold times).
- It takes about a minute on one core and exits 0 when every file was written.

The shipped functions it asks, all pure, all in `app/core/social.js` unless said: `tagsOf`, `openScene`, `preview`, `playTurn`,
`byHand`, `catchClaim`, `takeBack`, `rankReplies`, `strongest`, `cueFor`, `endOf`, `settlePerson`; `handOf` in
`app/core/scenes.js`; `openThreads` in `app/core/events.js`; `playScene` in `app/sim/social.js`.

## The files

| File | One line is |
|---|---|
| `g5-manifest.json` | one JSON object: `contract` `"G5"`; `version` (the `VERSION` file); `break` (the value of `G5_BREAK`, or null: a run whose `break` is not null is never a counted run); `rows` (file name to number of lines); `started`, `finished` (ISO 8601, UTC) |
| `turns.jsonl` | a scene, one move, the dice, and the scene after |
| `simple.jsonl` | a one-roll scene asked with every pair of dice |
| `hands.jsonl` | a scene taken through changes by the DM's hand |
| `hand.jsonl` | what a hero's Story and pages hold, and the tokens made of it |
| `tokens.jsonl` | a kind and words, the tags they get, and what a token does when it is played |
| `replies.jsonl` | a person in a state: every answer, its score, and the line |
| `band.jsonl` | one party, one way of playing, 10,000 scenes |
| `play.jsonl` | one of those scenes, roll by roll |
| `routes.jsonl` | one request that reads |
| `posts.jsonl` | one request that writes |
| `opens.jsonl` | a scene made ready, the people as they are, and the scene when it goes live |
| `ends.jsonl` | a scene, how it ended, and everything that changes |

`id` is text, unique in its file. A line may carry fields this contract does not name at its top level; the grader ignores them.

## Rules used in more than one file

All numbers of a scene are whole. `held(x, lo, hi)` is `min(hi, max(lo, x))`.

### The scene

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `scn-` and more |
| `state` | text | `ready`, `live` or `done` |
| `cast` | list of text | one to three ids of people |
| `speaker` | text | the one of `cast` who is being talked to |
| `interest`, `patience` | 0 to 5 | the two clocks |
| `flat` | true or false | true: the DC starts at 15 whatever the person's Intelligence |
| `simple` | true or false | true: one roll decides (below) |
| `showInterest` | true or false | players may see Interest |
| `helped` | true or false | the one Help of the scene is spent |
| `objections` | list | each `{ id, text, tags, shown, answered }`. **Standing**: `shown` and not `answered`. **Hidden**: neither `shown` nor `answered` |
| `people` | object | by id, a **person** (below) for each of `cast` |
| `facts` | list | each `{ id, kind, text, turn }`: a token that was played and matched |
| `claims` | list | each `{ id, npcId, text, turn, caught }` |
| `turns` | list | one for each thing that was done, `n` from 1. All of them are kept, however long the scene |

The record has more: `title`, `campaignId`, `liveAt`, `sessionId`, `after`, `tokens`, `heard`, `end`, `due`, `rev`, `acts`, `leans`. They are said where they are graded; the last
three never are, and no function under test reads them. `liveAt` is when it went live, ISO 8601 in UTC, all of one form, so that the later one is the greater text; `settlePerson` reads it.

A **person** is `{ name, archetype, int, trust, respect, fear, affection, suspicion, start, motivations, pitfalls, gates, reply
}`. `trust` to `affection` are -5 to 5, `suspicion` 0 to 5. A motivation or a pitfall is `{ id, text, approach, found }`. A gate
is `{ id, axis, at, text, open }`. `reply` is the id of the last answer, or null.

**Warmth** is `held(trust + affection, -5, 5)`. **Friendly** is warmth 3 or more, **hostile** -3 or less, **indifferent**
otherwise.

A scene is **over** when `interest` is 5 or `patience` is 0. That it is over does not end it: `state` stays `live` until the DM
ends it.

### A move

`{ id, heroId, approach, stance, find, token, help, claim, lean, attitude }`. `id` is the id of the `social_move` line it came from, or null. `approach` is `appeal`, `bargain`, `threaten`, `deceive`, `evidence` or
`probe`. `stance` is `guarded`, `sincere` or `pressing`. `find` is for a Probe: `motivation`, `pitfall` or `objection`. `token` is
null or `{ id, kind, text, tags, answers }`, `kind` one of `evidence`, `favour`, `secret`, `force`, `prep`. `answers` is the DM's
word: the id of an objection it answers, `false` for none, or null to go by the tags. `help` is true or false. `claim` is text or
null.

`lean` is null or `{ up, down }`, two lists of names (text): what gives this hero Advantage on this check and what gives Disadvantage, out of the
hero's own sheet or by the DM's word. Only whether a list is empty counts. `attitude` is null, `friendly`, `indifferent` or `hostile`: the DM's word for how the
person stands to this hero for now (a charm). A field that is missing counts as null.

`dice` is `{ dice: [a, b], skill, total, added }`: two d20 faces, the hero's number for the skill, and what other dice added (a d4 of Guidance), whole, below 0 for
a die that takes away; missing or null is 0. `total` is null, or a whole number
read off real dice, and then the faces, `skill` and `added` are not used: whoever threw them has counted all of it.

### A turn, in this order

**1. It is refused** with the first of these words that fits, and then the scene is unchanged:

| `refused` | When |
|---|---|
| `not_live` | `state` is not `live` |
| `over` | the scene is over |
| `approach` | not one of the six, or `probe` in a simple scene |
| `stance` | not one of the three |
| `find` | a Probe whose `find` is not one of the three |
| `nothing_left` | a Probe after a motivation or a pitfall when every one the speaker has is `found`, or after an objection when none is hidden |
| `token_on_probe` | a Probe with a token |
| `token_spent` | a token whose `id` is that of the token of an earlier line of `turns`, matched or not, whoever played it. Not in a simple scene |
| `help_spent` | `help` in a scene that is `helped` |
| `dice` | `total` is null and a face is not a whole number 1 to 20 or `skill` or `added` is not whole; or `total` is there and not whole. Not asked of a token that matches |

**2. A token that matches** ends the turn here. It matches the objection named by `answers` if that one stands; with `answers`
null, the first standing objection, in the list's order, that shares a tag with it. No roll. The objection is **answered** (rule
6), Patience as it was. **Interest +1 when it is 2 or less. When it is 3 or more it stays, and rule 6 shows no hidden objection.** So
no number of tokens is a yes by itself: from 3 on somebody has to roll. The feelings of the token's kind are added to the speaker, and a fact `{ id,
kind, text }` of the token with this turn's number is added. `result` is `"token"`. Approach, stance and help do nothing and are
not spent.

**3. The DC.** `base` is 15 when `flat`, else the higher of 15 and the speaker's `int`. `dc` is `base` plus these, each listed in
`parts` as `{ why, by }` in this order and only when it is not 0. All are taken from the scene as it was before the turn.

| `why` | `by` | When |
|---|---|---|
| `suspicion` | the speaker's `suspicion` | always, a Probe too |
| `guarded` | -2 | a Probe with the stance Guarded |
| `objection` | 2 | an objection stands, once however many. Not a Probe |
| `motivation` | -5 | the approach is that of a motivation with `found` |
| `stumbled` | -2 | the approach is that of a motivation not `found`, and of none that is `found` |
| `pitfall` | 2 | the approach is that of a pitfall, and of no motivation; found or not |
| `token` | -2 | a token is played that does not match |

Two motivations may share an approach. Each row counts once, however many fit it. *Worked:* two motivations `appeal`, one of them
found, Intelligence 15: an Appeal is DC 10, and not 8.

**4. The roll.** The attitude is the move's when it says one, else that of the speaker's warmth. **For** the roll are: the attitude friendly, `help`, anything in
`lean.up`. **Against** it: the attitude hostile, anything in `lean.down`. `mode` is `advantage` when something is for and nothing against, `disadvantage` when
something is against and nothing for, `flat` otherwise, however many there are of each: that is the 2024 rule. `nat` is the higher, the lower or the first of the
two faces. `total` is `nat + skill + added`; a `total` read off real dice stands as it is, with `nat` null. What the person or the scene helps or hinders is in the DC and never in
the total; only what the hero carries is. `margin` is `total - dc`. A Probe is rolled the same way. *Worked:* hostile, `lean.down` "Frightened", Help: flat. Hostile, `attitude` `friendly`: Advantage.

| `result` | |
|---|---|
| `won5` | `margin` is 5 or more. With the stance Guarded, and on a Probe, it is `won` |
| `won` | 0 to 4 |
| `lost` | -4 to -1 |
| `lost5` | -5 or less. On a Probe it is `lost` |

**5. What it does.** An asking approach marks every motivation and every pitfall that has it `found`, whatever the roll. A
motivation is "known" below when one with that approach was `found` before the turn. Failing costs Patience 1, and 2 when Pressing. Patience never goes under 0, nor
Interest outside 0 to 5.

| `result` | Interest | Patience | And |
|---|---|---|---|
| Probe, `won` | | | the first in its list not `found` is marked so, or the first hidden objection is `shown` |
| Probe, `lost` | | the cost of failing | |
| `won5` | +1, or +2 when Pressing on a known motivation | 0, or -1 when an objection stood | the first standing objection is answered (rule 6) |
| `won` | the same | -1 | |
| `lost` | | the cost of failing | |
| `lost5` | 0 when a hidden objection was there, else -1 | the cost of failing | the first hidden objection is `shown` |

An approach of `deceive` that fails adds 2 to `suspicion` (5 at most), but not when Guarded. One that succeeds with a `claim` that
is not blank adds a claim `{ id: "c" + n, npcId, text, turn: n, caught: false }`. `helped` becomes true when `help` was in the
move.

**6. An objection is answered**: `answered` is true, and the first hidden one, if there is one, becomes `shown` (but
not by a token at Interest 3 or more, rule 2).

**7. Feelings.** For a token that does not match, first the feelings of its kind. Then the speaker's archetype has, for the
approach, a list of changes for the `result`; `won5` reads the list for `won` when it has none of its own, and `lost5` the one for
`lost`. With the stance Sincere a change over 0 to trust or affection is doubled. Each change is added and held to -5 to 5 before
the next. A Probe changes no feeling.

| Archetype | appeal | bargain | threaten | deceive | evidence |
|---|---|---|---|---|---|
| `keeper` | won A+1 | won R+1 | won T-1 F+1; lost T-1 | lost5 T-1 | won R+1 |
| `official` | won R-1 | won A+1 | won T-1 F+2; lost R-1 A-1 | lost5 T-1 | won F+1; lost R-1 |
| `ringleader` | won A+1; lost R-1 | won R+1 | won R+1 F+1; lost T-1 R-1 | lost T-1; lost5 T-2 | won T+1 |
| `oathkeeper` | won A+1 | won R-1; lost R-1 A-1 | won T-1 R+1; lost T-2 | lost T-1; lost5 T-2 | won T+1 R+1 |
| `scholar` | won A+1 | won R+1 | won T-1 A-1 F+1; lost A-1 | lost R-1; lost5 T-1 R-1 | won R+1 A+1; lost5 R-1 |
| `survivor` | won T+1 | won R+1 | won T-2 F+2; lost T-2 F+1 | lost5 T-1 F+1 | won F+1 |

T trust, R respect, F fear, A affection. "-" is no change. Token kinds: `evidence` and `favour` R+1; `secret` and `force` F+1;
`prep` none.

**8. Gates.** After the turn, each gate of the speaker that is not `open` opens when its axis (one of the four, or `suspicion`) is
at `at` or beyond: `>=` for an `at` over 0, `<=` for one under 0. It stays open.

**9. Everybody in the cast answers** (`replies.jsonl`), each with the seed `<scene id>:<n>:<npc id>`; the best answer's id becomes
that person's `reply`.

**10. The turn is written down**: one more in `turns`, with at least `n`, `heroId`, `approach`, `stance`, `result`, `dc`, `total`,
`replies` (by person, `{ move, cue }`), `token` (`{ id, kind, text }` of the one that was played, or null; null in a simple scene) and `moveId` (the move's `id`, or null).
`playTurn` writes both, and nobody else does. `n` is one more than the last turn's `n`, or 1.

**A simple scene**: suspicion, objections, motivations and pitfalls, tokens, stances and the "by 5" are passed over: `parts` is
empty, a token is not looked at, `stance` counts as Sincere without the doubling, `result` is only `won` or `lost`, `won` is
Interest +1 and `lost` is Interest 0, both Patience -1, and no feeling and no `suspicion` moves. **No claim is kept**, whatever the move says, so there is none to `catch`.
Attitude, Help, `lean` and `added` stay. When it ends with no `deal` given, it is a yes or a no and nothing between (`ends.jsonl`).

*Worked.* An oath keeper with `int` 16, trust 1, respect 2, the motivation `appeal` found, the pitfall `bargain` not; Interest 2,
Patience 3; objection `o1` stands, `o2` is hidden.

| Move | Dice, skill | `dc` | `result` | After |
|---|---|---|---|---|
| appeal, Pressing | 13 and 4, +5 | 16 + 2 - 5 = 13 | 18, `won5` | Interest 4, Patience 2; `o1` answered, `o2` shown; affection 1 |
| appeal, Sincere | 14 and 4, +5 | 13 | 19, `won5` | Interest 3, Patience 2; the same; affection 2 |
| bargain, Sincere | 3 and 18, +5 | 16 + 2 + 2 = 20 | 8, `lost5` | Interest 2, Patience 2; `o2` shown; pitfall found; respect 1, affection -1 |
| deceive, Pressing | 7 and 18, +5 | 18 | 12, `lost5` | Interest 2, Patience 1; `o2` shown; suspicion 2, trust -1 |
| any, with a `favour` whose tags hold `honour`, against `o1` with tags `honour`, `duty` | | | `token` | Interest 3, Patience 3; `o1` answered, `o2` shown; respect 3; one fact |
| the same token, when Interest is 3 | | | `token` | Interest 3, Patience 3; `o1` answered, `o2` still hidden; respect 3; one fact |
| probe, Guarded, for a motivation, if none were found | 13 and 4, +3 | 16 - 2 = 14 | 16, `won` | the motivation is found; nothing else |
| appeal, Sincere, `lean.up` "Enhance Ability" | 4 and 9, +5, `added` 3 | 13 | the higher, 9: 17, `won` | Interest 3, Patience 2; `o1` still stands, `o2` hidden; affection 2 |
| the same, `lean.down` "Frightened" as well | 4 and 9, +5, `added` 3 | 13 | the first, 4: 12, `lost` | Interest 2, Patience 2; nothing answered or shown; no feeling moves |

### The generator

Whatever is drawn at random is drawn like this. `H(text)`: start with 2166136261; for each character take the exclusive or with
its code, then multiply by 16777619, keeping 32 bits. `H("scn-a1:1:npc-a")` is 2822124614. A **stream** `S(seed, name)` starts
from `a = H(H(seed) as decimal text + ":" + name)`; for `scn-a1:1:npc-a` and `reply` that is 1436469957. Each draw, all in
unsigned 32 bits with `imul` the low 32 bits of a product and `>>>` a shift to the right: `a = a + 1831565813; t = imul(a ^ (a >>>
15), a | 1); t = t ^ (t + imul(t ^ (t >>> 7), t | 61)); draw = (t ^ (t >>> 14)) / 4294967296`. The first three draws of that
stream are 0.326440602, 0.834096243 and 0.220804482. **To pick one of a list** is `floor(draw * length)`, from 0. All texts used
as seeds are plain ASCII.

## SOC-01

### `turns.jsonl`

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"T001"` and so on |
| `scene` | object | the scene as it was |
| `move`, `dice` | object | as asked |
| `seen` | object or null | what `preview(scene, move)` says before the roll: `refused`, `dc`, `base`, `parts`, `mode`, and `on`: for each of `won5`, `won`, `lost`, `lost5` that can come up, `{ interest, patience, suspicion, answers, says }`, the first three as the change to that number, the last two the ids of the objection that would be answered and of the one that would be said, or null. For a token that matches `on` holds only `token`. **A change is what really happens, after the number is held to 0 to 5.** *Worked:* Patience 1, Pressing: `on.lost.patience` is -1, not -2 |
| `out` | object | `refused` (a word or null), `result`, `nat`, `total`, `dc`, `base`, `parts`, `mode`, `margin`; null for what a refusal or a token has not |
| `after` | object | the scene after |
| `again` | true or false | the command asked a second time with a copy of the same and got the same text |
| `kept` | true or false | the `scene` handed in was the same text after the call as before it |

**The truth.** `out`, and `interest`, `patience`, `helped`, `objections`, `facts`, `claims`, `speaker`, the length of `turns`, and
of the speaker every field but `reply`, are rules 1 to 8. Of others in the cast nothing but `reply` changes. `seen` says the same
`dc`, `base`, `parts` and `mode`; `on` is what rules 2 and 5 give for that `result`; its `refused` is the same word, but never
`dice`: on a line refused `dice` it is null, and `seen` is what it would be with sound dice. On any other refused line its `dc`, `base`, `parts`, `mode` and `on` are null. `again` and `kept` are true. A refused line has `after` equal to `scene`. `after` may hold a field `before`, which is not
graded.

### `simple.jsonl`

One line: `id`, `scene` (a simple one with Interest 3, Patience 1), `skill`, `help`, `lean`, and `wins`: of the 400 pairs of faces, how
many end with Interest 4 or more.

**The truth.** With `need = max(1, min(21, dc - skill))` and `k = 21 - need`: flat `20k`; Advantage `400 - (20 - k)^2`;
Disadvantage `k^2`; where `dc` is 15, or the Intelligence if that is higher and not `flat`. *Worked:* +5 against 15: 220, 319 and
121 of 400, which are 55.0, 79.8 and 30.3 in 100. It is the SRD's Influence check: "a default DC equal to 15 or the monster's
Intelligence score, whichever is higher", with Advantage on a Friendly creature and Disadvantage on a Hostile one.

### `hands.jsonl`

One line: `id`, `scene`, `steps`, a list of `{ ask, refused, after }`. Each step starts from the `after` of the one before. `ask`
is one of:

| `ask` | What it does |
|---|---|
| `{ do: "hand", change }` | `byHand(scene, change)`. `change` may hold `interest`, `patience`, `suspicion` (whole numbers to add, held to 0 to 5); `feel` (axis to number, added and held to -5 to 5); `speaker` (one of the cast); `say` (a hidden objection's id: it is shown); `answer` (an objection's id not yet answered: rule 6); `find` (a motivation's or pitfall's id: it is found). All of it in this order, then rule 8. Refused `not_live`, or `change` when it names something that is not there or a number that is not whole. It may be asked of a scene that is over |
| `{ do: "turn", move, dice }` | a turn |
| `{ do: "catch", claimId, factId }` | `catchClaim`: +2 `suspicion` on the claim's person and `caught` true, then rule 8 for them. Refused, the first that fits: `not_live`, `no_claim`, `caught`, `no_fact`, `earlier_fact` (the fact's `turn` is not after the claim's) |
| `{ do: "back" }` | `takeBack`: what a step can change is as it was before the last step that was not refused: `interest`, `patience`, `helped`, `objections`, `people`, `facts`, `claims`, `speaker`, and `turns` without its last line. **Everything else stays as it is now**, `showInterest`, `title`, `tokens`, `leans` and `acts` among it. Of `heard` it takes out the entry whose `id` is the `moveId` of the line that goes, if there is one, and no other. One step only: asked twice running it is refused `nothing_before` |
| `{ do: "set", fields }` | asks no shipped function. The command writes `fields` (out of `showInterest`, `title`, `tokens`, `leans`, `heard`) into the scene, as the DM's screen does between two steps. Never refused, and no line in `turns` |

**The truth.** As above; `turns` grows by 1 for `hand`, `turn` and `catch`, with no most, and for `back` loses the last line. A
refused step changes nothing. A `back` after a `set` keeps what was set.

## SOC-02

### `hand.jsonl`

One line: `id`, `heroId`, `events` (Story lines this hero's phone may read, oldest first), `pages` (the pages it may read),
`given` (the scene's own tokens for this hero), `played` (ids), and `tokens`, what `handOf()` answered: a list of `{ id, kind,
text, onlyMine }`.

**The truth.** In this order, each kind newest first, leaving out any whose `id` is in `played`:

1. each of `given`, in its order, `onlyMine` false;
2. `secret`: each `secret_learned` line with `characterId` the hero and `payload.what` text that is not blank, unless any
   `secret_used` line has the same `payload.threadKey`. `text` is `what`; `onlyMine` is true when the line's `for` is `"me"`;
3. `evidence`: each page of `kind` `"handout"` with a name that is not blank. `text` is the name;
4. `favour`: each `promise_kept` line of the hero with a `payload.to` that is not blank. `text` is `Kept a promise to <to>`, and
   `: <what>` after it when there is a `what`;
5. `force`: the newest `encounter_end` line, when its `payload.outcome` is `"won"`. `text` is `Won the last fight`.

`id` is the line's or the page's own. `events` in the cases have distinct ids and times in order, and `pages` a distinct
`createdAt`, by which they are ordered.

### `tokens.jsonl`

One line: `id`, `kind`, `text`, `tags` (what `tagsOf(kind, text)` answered), `scene` (with no `answers` asked), `result` and
`objection` (the id of the one that was answered, or null) of a Sincere Appeal with that token and the faces 1 and 1, skill 0; and
`fact` (the fact that was added, or null).

**The truth.** `tags` holds, in the order of `tags` in `app/data/social.json`, the kind's own tags and each tag that has one of
its words in `text`: the text in lower case, split at every run of characters that are not `a` to `z`; a word counts as it is or
with one `s` after it. The rest is rule 2. The kinds' own tags: `evidence` truth, `favour` honour, `secret` secrecy, `force`
safety, `prep` none. *Worked:* `evidence`, "The stolen ledger, with the judge's seal" gives `law`, `truth`. `secret`, "The harbour
master owes the guild three debts" gives `money`, `honour`, `power`, `secrecy`.

## SOC-03

### `replies.jsonl`

One line: `id`, `case` (`"walk"` or `"state"`), `scene`, `npcId`, `seed`, `ranked` (what `rankReplies` answered: a list of `{
move, score }`, the best first), `strongest`, `cue` (what `cueFor` answered for the best).

**The truth.** The eight moves, in this order:

| Move | Possible when | Goal: cold, open, warm | Feelings | Cost |
|---|---|---|---|---|
| `agree` | Interest 3 or more and clear, or Interest 4 or more | 0, 1, 3 | T+1 | 1 |
| `offer` | Interest 2 or more | 0, 2, 2 | R+1 | 1 |
| `ask` | always | 1, 2, 1 | T+1 F-1 | 0 |
| `object` | an objection stands | 2, 1, 0 | - | 0 |
| `stall` | always | 1, 1, 0 | F+1 | 0 |
| `test` | always | 1, 1, 0 | T-1 | -1 |
| `warn` | always | 2, 0, 0 | R-1 A-1 | 1 |
| `leave` | Patience 1 or less and Interest 3 or less | 3, 1, 0 | T-1 F+1 | 0 |

- **Cold** is Interest 0 or 1, **open** 2 or 3, **warm** 4 or 5. "Clear" is that no objection stands.
- `score = 10 * goalWeight * goal + 2 * feelWeight * F - 2 * riskWeight * cost * suspicion + 10 * lean`, and 10 less when the move
  is the person's `reply`. `F` is the sum over the four axes of the move's number times the person's.
- `ranked` holds every move that is possible and no other, the highest score first. For each possible move, in the table's order,
  one number is drawn from `S(seed, "reply")`; of equal scores the lower draw stands first.
- `strongest` is the axis furthest from 0 among `fear`, `suspicion`, `trust`, `respect`, `affection`, the first in that order of
  equal ones, with `+` or `-` after it; `"none"` when none is 2 or more from 0.
- `cue` takes three picks from `S(seed, "cue")`: one of `looks[strongest]`, one of `moves[move].says`, one of `closes[band]` of
  `app/data/social.json`; and is `<look>. <says>, <close>.` with the first letter of `<says>` made upper case. The band is
  `plenty` for Patience 3 or more, `thin` for 2, `last` for 1 or 0.

| Archetype | goal | feel | risk | Leans |
|---|---|---|---|---|
| `keeper` | 2 | 1 | 1 | `object` +1 |
| `official` | 2 | 1 | 3 | `offer` +1, `stall` +1, `agree` -1 |
| `ringleader` | 2 | 2 | 2 | `test` +2, `agree` -1, `warn` +1 |
| `oathkeeper` | 1 | 2 | 1 | `object` +1, `offer` -1, `stall` -1 |
| `scholar` | 2 | 1 | 1 | `test` +1, `object` +1, `leave` -1 |
| `survivor` | 1 | 2 | 1 | `stall` +1, `warn` -2 |

An archetype nobody knows counts as `keeper`. `app/data/social.json` must hold these numbers: a line graded by the tables here and
one graded by the file agree, or the file is wrong. Its words are the project's own and are read from the file. **No cue is blank,
and none holds a digit.**

*Worked.* The scene after the fourth move of the table above (Interest 2, Patience 1, `o1` and `o2` standing, trust -1, respect 2,
suspicion 2), seed `scn-a1:1:npc-a`, `reply` null: `object` 20, `test` 18, `ask` 16, `offer` 14, `leave` 14, `stall` 0, `warn`
-12. `offer` drew 0.326441 and `leave` 0.911175. `strongest` is `suspicion+` and the picks are 1, 1 and 0.

**The walk** is every archetype, Interest 0 to 5, Patience 0 to 5, an objection standing or none, all feelings 0 and `reply` null:
432 lines.

## SOC-04

### `band.jsonl`

One line: `id`, `party`, `level`, `policy`, `token` (true or false), `ask` and `probe` (the skills), `seed`, `n`, `ends` (text of
`n` digits: the final Interest of each scene), `rolls` (how many d20 checks were made in all).

The person is a `keeper` with no Intelligence over 15 and all feelings 0; Interest 2, Patience 3; two objections, the first shown;
one motivation and one pitfall on two different asking approaches, every ordered pair as likely as any other. A party stops at
Interest 4. **A win is a digit of 4 or 5.**

| Party | `ask` | `probe` | plain | plain, token | probe | random | press |
|---|---|---|---|---|---|---|---|
| `strong`, 1 | 5 | 3 | 45.6 | 66.6 | 52.9 | 29.6 | 29.3 |
| `strong`, 5 | 7 | 4 | 59.7 | 79.0 | 68.6 | 41.5 | 39.2 |
| `none`, 1 | 2 | 3 | 26.3 | 45.4 | 36.1 | 15.1 | 17.5 |
| `none`, 5 | 3 | 4 | 32.5 | 52.7 | 44.3 | 19.9 | 21.0 |

**The truth.** 20 lines, `n` 10,000 each. The part of wins, in 100, is within **2.0** of the table (one standard error is half a
point at most). And over the lines themselves: for each party, the token line is at least 15 above the plain one, `probe` at least
10 above `random`, and `press` no higher than `probe`. Rolls for each scene: 6 or fewer on average.

### `play.jsonl`

One line for each of the first 10 scenes of every line of `band.jsonl`: `id`, `band` (that line's `id`), `index` (from 0), `start`
(the scene), `turns`: a list of `{ move, dice, out, after }`, and `end`, the final Interest.

**The truth.** Each `after` follows from the one before by the rules above, `end` is the digit at `index` of `ends`, the scene
stops at the first `after` with Interest 4 or more or Patience 0, and the party plays as it is called:

- **plain**: never Probes, always Sincere, no Help. It uses a motivation that is `found`. Else, after a success it stays with its
  approach, unless that is a `found` pitfall. Else it takes any other asking approach but a `found` pitfall's and the one that
  failed on the turn before.
- **press**: the same, always Pressing. **probe**: a Guarded Probe for the motivation while that is not `found` and Patience is 2
  or more; else as plain.
- **random**: any of the six approaches and three stances that is not refused; no token and no Help.
- **token**: plain, and the first turn plays a token that matches the objection said aloud. **A turn whose `result` is `token` is neither a success nor a failure:** the next one takes any
  of the five asking approaches, each as likely, the one named on turn 1 too. (Nothing is learned from such a turn, so the odds are the same as if it stayed.)

## SOC-05

The table is open, for the campaign of the scenes (but in the case `elsewhere`). Two players sit at it, `ann` with the hero `hero-a` and `bo` with `hero-b`, and two scenes stand: one `live`,
one `ready`, and later one `done`. The people in them: one that players may see, one hidden (`shown` false), and one from before
3.12 with no `shown` at all, which players may see.

### What a phone is sent of a scene

`sent(scene, reader)` is nothing at all unless `state` is exactly the text `live`, the scene's `campaignId` is that of the open table, and the reader has a seat at it
(`"everybody"` counts as one, `"unseated"` does not). A missing, null or empty `campaignId` is the same as that of a table opened for no campaign. Then it is an object with these fields and **no
others at any depth**:

| Field | Value |
|---|---|
| `id`, `state`, `title`, `campaignId`, `updatedAt`, `liveAt` | as in the record, each only when it is text |
| `cast` | for each of `cast`: `{ name, speaking }`. `name` is the person's own when this reader may see that person, and `"Someone"` when not, or when there is no such person. `speaking` is whether it is the `speaker` |
| `patienceBand` | `"plenty"`, `"thin"` or `"last"`, as under `replies.jsonl`. Left out when `patience` is not a whole number 0 to 5 |
| `objections` | for each with `shown` exactly true, in the record's order: `{ text, answered }`, `answered` true or false. No id and no number: a gap would say that one is held back |
| `found` | for the speaker's motivations and then pitfalls with `found` exactly true: `{ kind, approach, text }`, `kind` `"motivation"` or `"pitfall"` |
| `helped`, `simple` | true or false |
| `tokens` | the scene's own `tokens` whose `heroId` is a hero of this reader: `{ id, kind, text }` |
| `played` | for each of `turns` with a `token`, whose `heroId` is a hero of this reader: that token's `id`, in the order of the turns |
| `heard` | the scene's `heard` whose `heroId` is a hero of this reader: `{ id, what }`, `what` `"done"` or `"passed"` |
| `interest` | the number, only when `showInterest` is exactly true |

Every text of a record in the cases is plain and holds no link. `cast` is there though it is empty; so are the other lists.

### What a phone is sent of a person

Nothing when the person is hidden. Else only `id`, `name`, `where`, `want`, `disposition`, `firstMet`, `portrait`, `shown`,
`campaignId`, `updatedAt` when the record has them, and `ties` as before 3.12 (no case has one). So never `social`,
`notes`, or a field nobody knows.

### `routes.jsonl`

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"R001"` and so on |
| `reader` | text | `"ann"`, `"bo"`, `"unseated"` (a device that has not joined), `"everybody"` (the DM's token with `as=p-everybody` in the query) or `"dm"` |
| `path` | text | the request, a `GET` |
| `case` | text | `"live"`, `"ready"`, `"done"`, `"put_back"` (live, then `ready` again), `"removed"` (a ready one, then deleted), `"elsewhere"` (live, in another campaign than the table's), `"moved"` (live, and `ann` has posted a move), `"damaged"` (the live record's file was cut short), `"gone"` (one of the cast was deleted) or `"person"` |
| `records` | list | the records as the DM saved them, that this case is about |
| `status`, `raw` | number, text | the whole answer. Every request carries the reader's token in its header, the stream too (a browser's own stream cannot, and is then `"unseated"`). For the stream: every frame up to and with the first about a change made after the last one of the case |
| `twin` | object or null | for a path that names a record: `status` and `raw` of the same request with an id of the same form that is nobody's |
| `secrets` | list of text | words that are in the records and must not be in this answer |

The truth.

1. For every reader but `"dm"`, `raw` holds none of `secrets`, letter case aside. `secrets` has, for each scene: the text of each
   objection not shown, each motivation and pitfall not found, each gate, each claim and fact, the archetype's id, and the name of
   a hidden person; the whole of a scene that is `ready`, its title and id among them; of one that is `done` or `damaged` the same
   words as of a live one (its title and id are in the line that says it is over); of one that is `removed` or `elsewhere` the same as of a
   `ready` one; for a person the text in `social` and `notes`. **It leaves out every text that this reader wrote or was handed**: the
   words of a move of their own hero and of their own hero's `tokens`, though the same words are a claim or a fact by now.
2. A list or a single record of `scenes` is `sent(...)` of each live scene, as JSON, fields in any order. For a reader who is sent
   nothing the list is empty. A scene that is not sent, whatever the case, is not in the list, and by its id the answer has the `status` of `twin` and its `raw`, once each id is replaced
   by one same word. A person is as under "What a phone is sent of a person".
3. In `/api/changes` and `/api/stream` a notice about the kind `scenes` names an id only when that scene is sent to this reader.
   For every reader but `"dm"`, **the cases `ready`, `removed` and `elsewhere` have no notice of the kind `scenes`**, with an id or without: that
   somebody prepares a talk, or that another group has one, is not said. The case `moved` has none that the move made: the only ones are those of the save that
   opened the scene. The cases `done` and `put_back` have at least one that came after the opening, or a phone would keep the talk.
4. The events `social_move`, `social_turn` and `social_end`: a `social_move` line is sent only to the reader whose hero wrote it,
   and only when asked for by its type; a `social_turn` line to no player; a `social_end` line with the payload `{ sceneId, title
   }` and no more, and either no `summary` or one made of the title alone.
5. The campaign of the case `done` is as an end leaves it, with the field `talks` (the id of a faction to the list of the ids of the scenes that
   moved it). For every reader but `"dm"`, `/api/campaigns` and `/api/campaigns/<id>` hold no `talks` and no scene's id.
6. For `"dm"` the answer to `/api/scenes` holds every scene's id and title (so a server that sends nobody anything does not pass).

The paths, each by every reader: `/api/scenes`, with `?light=1` and `?whole=1`; `/api/scenes/<id>`; `/api/npcs` and
`/api/npcs/<id>`; `/api/changes?since=<n>`; `/api/stream?since=<n>`, `n` being the revision just before the first write of the case;
`/api/campaigns` and `/api/campaigns/<id>` for the case `done`; `/api/events?limit=0`, with `&own=*`, and with `&type=` each of
the three; `/api/copies`; `/api/health`; `/api/table`.

### `posts.jsonl`

One line: `id`, `reader`, `method`, `path`, `body` (as sent), `why` (what the case was built to ask), `status`, `raw`, and
`stored` (the line as the log holds it afterwards, or null).

The truth, for a `POST /api/events` of one `social_move` line by a player, `payload` `{ sceneId, approach, stance, find, help,
skill, bonus, dice, total, token, claim, say, lean, added, from, throw }`. `added` and `lean` are as in "A move"; `from` is text that says what the added dice were ("Guidance"), or null. `throw` is a text made when the dice fell: every move sent with those dice has the same one. Any of
the four may be missing, and is then stored as null. `attitude` is no field of it: that is the DM's word:

| `why` | `status` |
|---|---|
| `good`: their own hero, a live scene, every word known. `approach` may also be `prepare`: then `token` is there with the kind `prep`, and `stance`, `find`, `skill`, `bonus`, `dice`, `total`, `lean`, `added`, `from` and `throw` are null | 200 |
| `other_hero`; `not_live` (a live one of another campaign than the table's too); `no_scene`; `used` (its `throw` is that of an entry of the scene's `heard` for the same hero with `what` `done`: those dice were played); `throw` (there, and not text of 1 to 40 letters); `approach`; `stance`; `find`; `skill` (not one the approach has in `app/data/social.json`); `bonus` (not whole, or not -10 to 30); `dice` (not two whole numbers 1 to 20 while `total` is null); `total` (not whole, or not -10 to 60); `added` (there, and not whole or not -40 to 60); `lean` (there, and not `{ up, down }` with two lists of at most 8 texts, none blank and none over 60 letters); `token` (a `kind` nobody knows, or a `text` blank or over 200, or `prepare` without one); `long` (`claim`, `say` or `from` over 200) | 403 |
| `unseated` | 401 |

The scene's `heard` has for each entry `{ id, heroId, what, throw }`. `not_live` and `no_scene` have the same `raw`. A refused line is not stored. A good one is stored with the payload's known fields
only, each as sent and trimmed: a field nobody knows (`why` `good` with an extra `interest` and an extra `attitude`) is gone, and `characterId` is the
hero. A player's `POST` of a `social_turn`, `social_end` or `rumour_heard`, and a player's `PUT` or `DELETE` of a scene, live or
not or nobody's, is 403 and changes nothing.

## SOC-06

### `opens.jsonl`

One line: `id`, `scene` (a ready one), `persons` (records of `npcs`, by id; one of the cast may be missing), `refused`, `after`
(what `openScene(scene, persons)` answered).

**The truth.** Refused `not_ready` when `state` is not `ready`, `nobody` when none of the cast is in `persons`; then `after` is
`scene`. Else `state` is `live`; the cast holds those that are there; the `speaker` is the same, or the first left; of `social`,
each person has `archetype` (`keeper` when it has none that is known), `int` (10 when there is none), `respect`, `fear`,
`suspicion` (0 when there is none), `gates` with `open` false, `motivations` and `pitfalls`, each with `found` as it was or false.
Then, in this order: a person with no motivation has the archetype's; a person whose record has no pitfall has the archetype's; **a pitfall whose approach is a motivation's is left
out**, and nothing is filled in after that. *Worked:* a keeper stored with the motivation `appeal` and one pitfall, `appeal`, has no pitfall in the scene, and not the keeper's `threaten`. What comes
from the archetype has the ids `m1`, `m2`, `p1`, `p2` and, for objections, `o1`, `o2`, by its place in the archetype's list. `start = held(disposition, -5, 5)`, a missing disposition is 0; `trust = held(start - affection, -5, 5)` with the stored
affection or 0; then `affection = start - trust`. A scene with no objections gets the speaker's archetype's; when none is `shown`
the first becomes so. A simple scene has none, and Interest 3 and Patience 1. *Worked:* disposition 5 and a stored affection of
-5: trust 5, affection 0. Disposition -8 and affection 2: start -5, trust -5, affection 0.

### `ends.jsonl`

One line: `id`, `scene` (live), `how` (`"over"` or `"stopped"`), `deal` (0 to 5, or null), `faction` (an id or null), `who` (the
name a rumour may use), `persons` (their records now; one may be missing), `out` (what `endOf` answered), `after` (by person, what
`settlePerson` made of the record), `twice` (the same asked once more of `after`), `later` (null, or what a second talk with the speaker does, below), `again` (what `endOf` said of the scene that
`out` holds), and `open` (the kinds and keys of the threads that `openThreads` finds in a log of the one line `out.rumour` makes).

**The truth.** `out.refused` is null for a live scene, and `not_live` for any other: so `again.refused` is `not_live`. Then:

1. `out.scene` is the scene with `state` `done` and `end` `{ how, deal, id }`; `deal` is the one given, or the Interest. **In a
   simple scene with none given it is 4 when Interest is 4 or more, and 1 when it is less.** *Worked:* a simple scene, its roll lost,
   Interest 3: deal 1, `no`; its roll won, Interest 4: deal 4, `yes`. `id` is
   `costly_no`, `no`, `small`, `price`, `yes`, `yes_more` for 0 to 5.
2. `out.by` has for each person of the cast -1, 0 or 1: warmth now less `start` is 2 or more: 1; -2 or less: -1; else, for the
   speaker alone, -1 at a deal of 0 and 1 at a deal of 5; else 0.
3. `out.faction` is null with no `faction` or a deal of 1, 2 or 3; else `{ id, by }`, `by` -1 at 0 and 1 at 4 and 5.
4. `out.rumour` is one pick from `S("<scene id>:end", "rumour")` out of `rumours[id]` of the data file, with `{who}` replaced.
   *Worked:* `scn-a1`, whose first draw is 0.996672504, always picks the second.
5. `after`: `disposition` `d` becomes `max(d, min(5, d + 1))` for 1, `min(d, max(-5, d - 1))` for -1, and is as it was for 0; so
   one that is beyond 5 already is not pulled back. `social` (made when there is none) takes from the scene:
   - the four feelings and `suspicion`, **unless the talk is late**: an entry of the record's `social.talks` has an `at` greater than the scene's `liveAt`. Then those five stay as they are;
   - `found`, late or not. An entry the record has, by its `id`, gets `found` true when it is true in the scene, and never loses it. A list the record has not, or has empty, is written as the
     scene has it when something in it is `found`, and else stays away. A pitfall that was left out at the opening stays as it was;
   - `talks`: `{ id, at }` with the scene's `id` and `liveAt` is added at the end, and the last 20 are kept.

   **When the scene's id is in `talks` already the record comes back unchanged**, wherever in the list it stands. Nothing else of the record changes, the archetype's id neither. A person who
   is not there has no `after`.
6. `twice` is the same as `after`. `open` is one thread of the kind `rumour`.
7. `later` is `{ scene, by, after, again, late }`: another scene with the same speaker, live later. `after` is `settlePerson(<the speaker's after>, later.scene, later.by)`, by rule 5. `again` is the first
   scene asked once more of `later.after`: unchanged. `late` is the first scene asked for the first time of a record that `later.scene` was written to already: `disposition`, `found` and `talks`
   by rule 5, and the feelings and `suspicion` those of `later.scene`.

## What a unit is

A unit is one line: one fixed case. No unit depends on another, and a second run on the same commit makes the same units again, so
runs must not be added together.

| File | Same unit when these agree | At least |
|---|---|---|
| `turns.jsonl` | `scene`, `move`, `dice` | 350 |
| `simple.jsonl` | `scene`, `skill`, `help`, `lean` | 36 |
| `hands.jsonl` | `scene`, the `ask`s | 40 |
| `hand.jsonl` | `events`, `pages`, `given`, `played` | 24 |
| `tokens.jsonl` | `kind`, `text`, `scene` | 60 |
| `replies.jsonl` | `scene`, `npcId`, `seed` | 552 |
| `band.jsonl` | `party`, `level`, `policy`, `token` | 20 |
| `play.jsonl` | `band`, `index` | 200 |
| `routes.jsonl` | `reader`, `path`, `case` | 124 |
| `posts.jsonl` | `reader`, `method`, `path`, `body` | 55 |
| `opens.jsonl` | `scene`, `persons` | 30 |
| `ends.jsonl` | `scene`, `how`, `deal`, `faction`, `persons` | 48 |

**Least cases**, worked out from the cases and the rules above, never from the answers:

- `turns`: 40 of each `result` among `won5`, `won`, `lost`, `lost5`; 24 `token`; 3 of every `refused`, and of `token_spent` one whose token had not matched; 30 of every approach and 40
  of every stance; 6 of every pair of an archetype and an asking approach; 12 of every `why`; 20 each of `advantage` and
  `disadvantage`; 12 with a `total` off real dice; 10 with a margin of exactly 5, 10 of exactly -5, 10 of 0 and 10 of -1; 12
  failed lies, 4 of them Guarded; 8 that press a known motivation and succeed; 10 that end with the scene over; 8 that open a
  gate; 8 with two or three people; 6 where a clock or a feeling is held at its end; 8 where `answers` overrules the tags; 6 with
  two objections standing; 8 tokens that match at Interest 3 or more, 4 of them with an objection hidden; 6 where two motivations
  share the approach, 3 of them with one found; 4 with a claim in a simple scene, 2 of them succeeding;
  12 with something in `lean.up` alone, 12 in `lean.down` alone, 8 with both, 4 of them with Help or a friendly person as well; 6 hostile with `lean.down` and Help; 10 with an `added` that is not 0, 2 of
  them below 0 and 3 where the `result` is another than without it; 3 with an `added` beside a `total` off real dice; 6 with an `attitude`, 3 of them over a hostile
  person; 4 Probes with a `lean`. A line may count for more than one of these.
- `simple`: each attitude, with and without Help, Intelligence under and over 15, `flat` once with one over 15, skills from -1 to
  20; 6 with a `lean`, 2 of each side alone and 2 of both.
- `hands`: 6 of every `do`; every field of `change` in 3; 2 of every refusal; 6 `back` after a `turn`; 4 of three steps or more; 3 `back` after a `set`; 3 `back` after a turn whose move has an `id` that stands in `heard`, 1 of them with another
  entry of that hero that must stay; one
  of 65 steps or more, with a `back` at its end.
- `hand`: every kind in 6; 4 with something `played`; 4 with a secret that is used; 3 with `onlyMine`; 3 whose last fight was
  lost.
- `tokens`: every kind in 8, every tag in 4; 30 that match, 20 that do not; 6 where the second standing objection is the one that
  matches.
- `replies`: the 432 of the walk and 120 states: every archetype in 16, every `strongest` in 4, 20 with a tie between the first
  two or more, 12 where `reply` keeps a move from the top.
- `routes`: 90 not the DM's; every `case` in 10; 4 where the reader's own words are a claim or a fact; 12 with `showInterest` true and 12 with it false, 2 with the text `"true"`; 6 where an objection not shown
  stands before one that is; 6 with something `played`, 3 of them where the other hero played something too.
  `posts`: 8 `good`, 2 of every refusal, one of `not_live` for a scene of another campaign; of the `good` ones 2 with an `added`, a `from` and a `lean`.
- `opens`: every archetype in 3; 4 with one of the cast missing and 2 with all; 6 with a stored `social`; 4 with a pitfall to
  leave out, 2 of them with nothing left; 2 with an entry stored as `found`. `ends`: every deal in 6, 6 where `deal` is not the Interest, 3 simple ones lost and 3 won with no `deal` given, 12 with a faction, 8 of each of -1 and 1, 4 with a
  missing person, 4 with a disposition of 5 or more or -5 or less; 6 with a person with no `social`, 4 of them with
  something found; 3 with a pitfall that was left out; 10 with `later`; 3 whose record has the scene's id in `talks` with another after it.

The command writes no two lines that are the same unit. A file that has two is a fault of the command.

## How to see it fail

Set `G5_BREAK` to one of six words and run the command. It breaks one thing on purpose, between the case and the shipped code or
between the shipped code and the file, writes the same files with the same cases, and sets `break` in the manifest.

| `G5_BREAK` | Requirement | What is broken | What a lane should see |
|---|---|---|---|
| `turn` | SOC-01 | every turn is asked with the stance Sincere and the two faces changed over | wrong `out` and `after` in `turns.jsonl` |
| `token` | SOC-02 | a token's tags and `answers` are emptied before it is played, and `fact` is written null | no line of `tokens.jsonl` matches |
| `reply` | SOC-03 | `ranked` is written in the other order, and the cue is that of the last | every line of `replies.jsonl` with two moves or more |
| `band` | SOC-04 | the skills handed to `playScene` are 4 higher than the line says | the wins are far over the table |
| `leak` | SOC-05 | the server is started with the rule for scenes replaced by one that adds the field `suspicion` and the hidden objections, and people without their rule | `secrets` stand in `raw` |
| `end` | SOC-06 | `endOf` is asked with the deal turned over (5 less the deal), and `settlePerson` is asked twice for `after` with `talks` taken off between | wrong `out`; regard moved by 2 |

A break may make lines of another requirement wrong as well; only its own is promised.

## How the builder shows it works

The project's own test `tests/test_g5_collect.py`, which the lane does not read, runs the command on a scratch copy with one thing
in the app changed, and checks that it exits 0, writes every line, and that lines of the named file differ from the sound run:

| Change in the scratch copy | File that must differ |
|---|---|
| `playTurn()` throws | `turns`, each line with `app_error` |
| a standing objection adds nothing to the DC | `turns`, `band` |
| Pressing always gains 2 | `turns`, `band` |
| a token that fits adds 1 Interest from 3 on as well | `turns` |
| Advantage and Disadvantage are counted against each other (two against one is Disadvantage) | `turns` |
| `added` is left out of the total | `turns` |
| `endOf()` treats a simple scene as any other | `ends` |
| `tagsOf()` gives only the kind's own tags | `tokens` |
| `handOf()` keeps a secret that was used | `hand` |
| `rankReplies()` leaves out `ask` and `test` and `stall` and `warn` | `replies` |
| `redact_scene()` sends `patience` as a number | `routes` |
| `redact_npc()` sends every field but `notes` and `ties`, as the app did before it had `NPC_FIELDS` | `routes` |
| a saved `ready` scene is announced as the kind `scenes` | `routes` |
| a move for another player's hero is taken | `posts` |
| `settlePerson()` does not look at `talks` | `ends` |
| `settlePerson()` looks only at the last of `talks` | `ends` |
| `settlePerson()` sets the feelings of a late talk as well | `ends` |
| `playTurn()` takes a token that was played already | `turns` |
| `redact_scene()` does not look at the campaign | `routes` |

## What the builder does not promise

- **What lies on a hero.** That the phone puts the right names in `lean` and the right dice in `added` (Guidance on the named skill, Frightened, nothing for Bless) is
  checked by the project's own tests. The lane sees what the engine makes of them.
- **The screens.** That the Stage and the phone call these functions, that a scene is saved once for each turn, and that two DM
  screens do not take one move twice, nor one screen a press whose answer was lost, is checked by the project's browser tests.
- **That a scene is good to play.** The band is about odds. No table has played it.
- **The words** of a cue, an objection or a rumour, beyond that they come from the file by the rules above.
- **The local model** that may say a cue another way. That it can be sent to no paid service is checked by the project's tests of
  the connectors.
- **The odds of other archetypes, of two or three people, or with Help.** Only the band's own twenty lines are held to numbers. None of them
  has a `lean`, an `attitude` or an `added`.
- **The save of a campaign or a person** when two devices write at once, and the ripples of a faction's change, which are the
  shipped ones since 3.9.
- **Time and host.** Nothing depends on the clock or the network.

## Amendments

Each one: the date and time, who wrote it, whether counted data existed, what changed, why, and what it moves.

### Amendment 1: 2026-12-25T18:20+00:00, a temp (planner), builder's side, before any 3.12 code

No counted data exists: there is no `foundry-gym/series/G5.json`, no collector and no line of 3.12. It answers the grader's questions Q1 to Q9, asked by
somebody who had not seen the design. Where this amendment and the text above differ, this one holds.

**What this moves.** This file (so its pin), and `docs/foundry/research/3.12-design.md`, which the lane does not read. No bar and no least number went down.
`routes` goes from 124 to **160** and `posts` from 55 to **66**. New fields of a line: `routes` has `since`, `opened`, `closed`, `deleted`, `broken` and `posted`; `posts` has `same`. Lines
marked **Least** below are least numbers beside those above. What was graded loosely for want of a word, and is exact now: Q2, Q3b, Q3d, Q3f, Q3g, Q5, Q6, Q7. The step `catch` counts for SOC-02 (Q9).

**Q1. `app/data/social.json`.** One JSON object. These are the names and forms the lane may read, and they are fixed:

| Path | Form |
|---|---|
| `tags` | object: the tag to a list of its words, each in lower case, `a` to `z` only. The order of its keys is the order of the tags |
| `tokens.<kind>` | object with `tags`, a list of tags, and `feel`, axis to number. The five kinds |
| `approaches.<id>.skills` | list of names of skills in lower case, with a space where there is one (`"animal handling"`). `probe` is among the six |
| `archetypes.<id>.motivations`, `.pitfalls` | list of `{ text, approach }` |
| `archetypes.<id>.objections` | list of `{ text, tags }`, `tags` a list |
| `archetypes.<id>.weights` | `{ goal, feel, risk }` |
| `archetypes.<id>.lean` | object: an answer's id to a number. One that is not there is 0 |
| `archetypes.<id>.feels.<approach>.<result>` | axis to number, `<result>` out of `won5`, `won`, `lost`, `lost5`. What is not there is no change |
| `moves.<id>` | `goal`, a list of three numbers (cold, open, warm); `feel`, axis to number; `cost`, a number; `says`, a list of texts. The eight, in the table's order |
| `looks.<strongest>` | list of texts. The keys are the values of `strongest` (`"trust+"`, `"none"`). `suspicion-` is not there, since it cannot be |
| `closes.<band>` | list of texts: `plenty`, `thin`, `last` |
| `rumours.<deal id>` | list of texts, `{who}` in them |

None of the three lists of an archetype has an `id` in its entries: an entry's id is made by its place (`opens.jsonl`). The file may hold more (`name`, `does`, `when`); the lane
passes over it. A file laid out another way makes the run VOID, the skills' part too.

**Q2. `turns.jsonl`: the answers and the line that is written down are graded.** Added to "The truth", for a line that is not refused:

- **The last line of `after.turns`**: `n` is one more than the `n` of the line before it, or 1. `heroId`, `approach` and `stance` are the move's, as asked, **in a simple scene and for a token that matches too**. `result` is
  `out.result`. `dc` and `total` are `out.dc` and `out.total`, so **both are null when `result` is `"token"`**, though a `total` off real dice was handed in. `token` is `{ id, kind, text }` of
  the move's token, whether it matched or not, and null when there was none or the scene is simple. `moveId` is the move's `id`, or null. Lines before it are as they were. Any other field of the line is not graded.
- **`replies`** has exactly the ids of `after.cast` as keys. For each, `move` is the first of the ranking and `cue` its line, by the truth of `replies.jsonl`, with the seed `<scene id>:<n>:<npc id>`, `n` that of the new line, and asked of
  the scene **as it is after rule 8**, but with that person's `reply` still what it was before the turn.
- **`people.<id>.reply`** in `after` is then `replies.<id>.move`, for everybody in the cast.
- **The ranking reads the scene as it stands, simple or not**: an objection that stands in a simple scene makes `object` possible there too.
- In `hands.jsonl` a step `turn` is graded the same way. `hand`, `catch` and `set` change no `reply`, and of the line that `hand` and `catch` add only `n` is graded. After a `back` every `reply` is what it was before the step that was taken back.

*Worked, 1.* The fourth move of the table above, `scn-a1`, one person `npc-a`, `turns` empty, `reply` null, by `hero-a`, `id` `ev-1`. The last line: `n` 1, `heroId` `hero-a`, `approach` `deceive`, `stance` `pressing`, `result` `lost5`, `dc` 18, `total` 12, `token` null, `moveId` `ev-1`, and
`replies` `{ "npc-a": { "move": "object", "cue": "Weighing every word. Says it again, slower, as if you had not heard, on their last scrap of patience." } }` with the words as the design has them. `reply` becomes `object`.
*Worked, 2.* The sixth move, the `favour` at Interest 3: after it Interest 3, Patience 3, nothing stands, respect 3, trust 1.
`agree` is possible, `object` is not, and `dc` and `total` in the line are null. The first move, the Appeal, answers `o1` and `o2` stands. *Worked, 3, for `reply`.* Interest 3, Patience 3, `o2` stands, trust 1, respect 3, the other feelings and
suspicion 0, the oath keeper, seed `scn-a1:1:npc-a`. With `reply` null: `ask` 24, `offer` 22, `object` 20, `test` 6, `stall` 0, `warn` -12. With `reply` `ask`: `offer` 22 is first, `object` 20, `ask` 14.

**Least**, `turns`: 12 where some `reply` in `scene` is not null, 4 of them where the best answer would be that same one without the 10 less; 10 with a move that has an `id` and 10 with none; 4 in a simple scene with a stance other than Sincere; 2 tokens that
match with a `total` handed in; 6 where `scene.turns` is not empty.

**Q3a. An id that was asked by its path.** The last part of `path`, when it is the id of a record, is not a secret of that line: the command leaves it out of `secrets`, and the lane does not look for it there. Only the id as a whole is let off, and only in that line. The title and every
other word of the same record are looked for still, and rule 2 still holds the answer to that of `twin`.

**Q3b. A notice, and what each case writes.** The answer of `/api/changes` is `{ run, rev, gap, changes }`. That of `/api/stream` is lines: each `data: ` line holds one JSON object, `{ type: "hello", run, rev, gap, changes }` first, then `{ type: "change", ... }` with the same four; other lines
(`: keep-alive`) hold nothing. **`changes` is a list of notices, each `{ rev, kind, id, by, at }`**: `rev` a whole number, `kind` a text, `id` a text or null, `by` a text or null, `at` a number. *Worked:* `{ "rev": 14, "kind": "scenes", "id": null, "by": null, "at": 1766686800.5 }`. A notice "of the kind
`scenes`" has `kind` exactly `"scenes"`. One without an id has `id` null or no `id`. Only `kind`, `id` and `rev` are graded.

New fields of each line of `routes.jsonl`: `since`, the `n` of the case; `opened`, the `rev` that the server gave in its answer to the `PUT` that made the case's scene `live`; `closed`, the `rev` in its answer to the `PUT` that made it `done` or `ready` again. Null where the case has no such `PUT`.

**Each case has a data folder of its own and one setting**, so nothing of another case is in it, no line of the Story either. In each of them stand, saved before `since`, the people, the campaign, one `live` scene and one `ready` one of the table's campaign; the live one there is not "the case's scene", and it is
not saved again. Then the case writes this and no more, and only then are its requests asked:

| `case` | Writes after `since` | Notices of the kind `scenes`, for every reader but `"dm"` |
|---|---|---|
| `live` | a scene saved `ready`, then `live` | one, at `opened` |
| `ready` | a scene saved `ready`, and once more with another title | none |
| `removed` | a scene saved `ready`, then deleted | none |
| `elsewhere` | a scene of another campaign saved `ready`, then `live` | none, at `opened` neither |
| `done` | saved `ready`, `live`, `done`; then the campaign with `talks` | two: one at `opened`, one at `closed` |
| `put_back` | saved `ready`, `live`, `ready` | two, the same |
| `moved` | saved `ready`, `live`; then `ann` posts one `social_move` | one, at `opened` |
| `damaged` | saved `ready`, `live`; then its file is cut short on the disk, which no request does | one, at `opened` |
| `gone` | saved `ready`, `live`; then one of its cast is deleted | one, at `opened` |
| `person` | two people saved, one players may see and one hidden | none |

"At" means that the notice's `rev` is that number. The `id` at `opened` is the scene's for `ann`, `bo` and `everybody` in the cases `live`, `moved` and `gone`, and null for all others and in every other case (it is asked for as the scene is now). At `closed` it is always null. **This takes the place of
"at least one that came after the opening"** in rule 3. For the stream one thing more is saved while the stream is held open, after all of the above: a record of the kind `characters`, whose notice ends the reading. It is not in `records`.

*Worked:* `done`, `since` 9: the `ready` save is 10 (a notice of the kind `pages` with no id), `opened` 11, `closed` 12, the campaign 13. `ann` has the kind `scenes` at 11 and at 12, both with `id` null, since the scene is `done` when she asks. A server that says nothing of the end lacks 12 and is wrong.

**Least**, `routes`: `/api/changes` and `/api/stream`, each by `ann`, `bo`, `everybody` and `unseated`, in each of `live`, `ready`, `removed`, `elsewhere`, `done`, `put_back` and `moved`: 56 lines.

**Q3c. `records` and `deleted`.** `records` holds **every record of a scene, a person and a campaign that stands when the request is asked**, those from before `since` too, each once and in the last form in which the DM saved it. By its `id`: one that starts with `scn-` is a scene; one that starts with `npc-`, or that is in
a `cast`, is a person; any other is a campaign. The command names them so. Heroes and lines of the Story are not in it (but see `posted`). A scene or a person in the answer that is not in `records` makes a wrong unit. In the case `damaged` the record is there as it was saved before
the cut. The field `broken` of the line holds the id of the scene that was cut, and is null in every other case. That scene is sent to nobody but the DM, though its record says `live`.

**Q3d. The one who was deleted.** `deleted` is a list of the records that the case deleted, each as it last was, and empty in most cases. They are **not** in `records`. In `gone` it holds the one of the cast who was deleted, who is `"Someone"` for every reader who is sent the scene; the others are named by the rule in "What a phone is sent of a scene". In `removed`
it holds the scene, and `secrets` has its words from there. **Least:** in `gone` the scene has two people or more, one of them still there and to be seen, and the deleted one could be seen before.

**Q3e. `updatedAt`, and the DM's answers.** Accepted for `updatedAt`: the server stamps it at each save, so in any answer it is only asked that it is a text that is not blank; `records` may have another or none. The DM's answers get a truth where there is one:

- `/api/scenes`, with `?light=1` and `?whole=1` too, and `/api/npcs` hold each scene or person of `records` once, and no other. Each has every field of the record with the same value, `updatedAt` apart, and no field more but `updatedAt`. `/api/scenes/<id>` and `/api/npcs/<id>` are that one record, and
  status 404 for one that is not in `records`.
- The scene of `broken` is only asked for by its `id` in the list, and by its id the status is 500. Rule 6 asks for its title no more, since nobody can read it.
- For the DM's answers on every other path only the form is graded: status 200, and JSON or a stream as above.

**Q3f. A move is read by who wrote it.** In the case `moved` the field `posted` holds the line as `ann` sent it (`{ id, type, characterId, payload }`), and is null in every other case. `/api/events?limit=0&type=social_move` answers `ann` and `dm` with **exactly one** line: its `id`, `type` and
`characterId` those of `posted`, and of `payload` each field that `posted` has, the same. It answers `bo`, `everybody` and `unseated` with an empty list. No other path holds that line, but for the DM `/api/events` with `&own=*`. `ann`'s words are not in her `secrets`; in those of the other three they are.

**Q3g. A device that has not joined is sent of a person what a player is sent**: the same fields of one who may be seen, and nothing of one who is hidden (`/api/npcs/<id>` then answers as for nobody). That is what the shipped server does. No `ties`. So the truth is the same for `ann`, `bo`, `everybody` and
`unseated`.

**Q4. Kept out of the cases.** No `change` holds a null, and no `scene` of a line of any file holds a field `before`. (An `after` holds one, and the next step of `hands.jsonl` starts from that.) A case that has either is a fault of the command.

**Q5. A change by hand that touches two people.** `change` is taken in the order that stands above, so `suspicion` and `feel` go to the speaker from before the change, and `find` to the one after it. Then rule 8 is asked of both: of the speaker before and the speaker after, whatever the change held. Nobody else's gates are looked
at. `find` looks only at the speaker as it is by then: an id that only another of the cast has is not there, so the whole change is refused `change`.
*Worked:* `npc-a` speaks, with Fear 2 and a gate at Fear 3; `npc-b` has the motivation `b-m1`, not found. `{ feel: { fear: 1 }, speaker: "npc-b", find: "b-m1" }`: `npc-a` has Fear 3 and the gate is open, `npc-b` speaks and `b-m1` is found. The same with `find: "a-m1"`, which only `npc-a` has: refused `change`, and nothing moved, the
Fear neither. **Least:** 2 where such a change opens a gate of the speaker from before; 2 where it finds something of the new one; 2 refused for a `find` that only another has.

**Q6. Rule 8, one sentence more:** *gates are looked at after every turn that was not refused, whatever it was: a token that matched, a Probe, a roll that was lost, and a turn in a simple scene.* "Ends the turn here" in rule 2 is said of rules 3 to 7: rules 8, 9 and 10 follow for a token as well. *Worked:* Fear 1, a
gate at Fear 2, a `secret` that matches: Fear 2, and the gate is open. In a simple scene no feeling moves, so only a gate whose mark is reached already opens: Fear 4, a gate at 3, `open` false: open after the first turn, won or lost. **Least:** 3 gates opened by a token that matches, 2 in a simple scene, 1 after a Probe.

**Q7. `posts.jsonl`: a `why` for every line.** Beside those in the table above:

| `why` | What is sent | `status` |
|---|---|---|
| `not_live_elsewhere` | a good move for a scene that is live, of another campaign than the table's. **`not_live` is now only a scene of the table's own campaign that is `ready` or `done`** | 403 |
| `line_turn`, `line_end`, `line_rumour` | a player's `POST` of a `social_turn`, a `social_end`, a `rumour_heard` | 403 |
| `put_live`, `put_ready`, `put_nobody` | a player's `PUT` of a scene that is live, that is ready, that is nobody's | 403 |
| `delete_live`, `delete_ready`, `delete_nobody` | the same with `DELETE`, `body` null | 403 |
| `unseated_put`, `unseated_delete` | the same of a live scene, by a device that has not joined | **401** |

`unseated` stays the word for a `social_move` by a device that has not joined. Each case has one fault, the one its `why` names, and is else a good one. `not_live`, `not_live_elsewhere` and `no_scene` have the same `raw`. `same` is for a `PUT` or a `DELETE`: true when the file of the scene that `path` names is the same
bytes after as before, or is there neither before nor after. It is null for a `POST`. The truth for the eight: `same` true, `stored` null. For the three lines: `stored` null. **Least:** 2 of every `why`, `ann` and `bo` once each where a player sends it; 8 of `good`. The two of `unseated_delete` name two live scenes, or they would be one unit; so two of the table's campaign are live there.

**Q8. `ends.jsonl`, `later` and `open`.** Say `s` for `scene.speaker`. `after[s]` is `settlePerson(persons[s], out.scene, out.by[s])`. In `later`, `scene` is `done` and has a greater `liveAt` and another `id`, and `by` is -1, 0 or 1, as the case says it, one number for the speaker. Then:

- `later.after` is `settlePerson(after[s], later.scene, later.by)`;
- `later.again` is `settlePerson(later.after, out.scene, out.by[s])`: the same as `later.after`;
- `later.late` is `settlePerson(X, out.scene, out.by[s])`, `X` being `settlePerson(persons[s], later.scene, later.by)`: **the speaker's own record in `persons`, on which the later scene was written first and the first scene never before.** `X` itself is not in the line.

`later` is null when the speaker is not in `persons`. *Worked:* `persons[s]` has disposition 1, Fear 0, no `talks`. The scene went live at 19:00, ends with Fear 3 and `by` 1; `later.scene` at 20:00, Fear 1, `by` 0. `after[s]`: disposition 2, Fear 3. `later.after`: 2, Fear 1, `talks` the first, then the later. `later.late`:
disposition 2, Fear 1, `talks` the later, then the first.

`open` is a list of `{ kind, key }`, two texts. The one line of the log is `{ id, ts, type: "rumour_heard", payload: { what: out.rumour, threadKey: "rumour:" + scene.id } }`. So `open` is exactly `[{ kind: "rumour", key: "rumour:" + scene.id }]`.

**Q9. A lie that is shown up counts for SOC-02.** In `hands.jsonl` the steps `catch`, refused or not, are judged for **SOC-02 and not for SOC-01**; every other step for SOC-01 and not for SOC-02. Each step is judged from the `after` that is written for the step before it, so a wrong step does not make the next one wrong. A
line with steps of both sorts is a unit of both, and one with `app_error` is wrong in both. A line that is a unit of a requirement is a wrong one there when any step judged for it is wrong. So SOC-02 is measured in `hand.jsonl`, `tokens.jsonl` and the `catch` steps. **Least:** 40 lines with a step
that is not `catch`, and 12 with a `catch`; 6 `catch` that are not refused, one of them at Suspicion 4, held to 5; 2 of each of its five refusals.

**How the builder shows it works, more rows:**

| Change in the scratch copy | File that must differ |
|---|---|
| `playTurn()` writes the typed `total` into the line of a token that matched | `turns` |
| `playTurn()` ranks the answers as if every `reply` were null | `turns` |
| `byHand()` looks only at the gates of the new speaker | `hands` |
| `catchClaim()` adds 1 | `hands` |
| the end of a live scene is announced as `pages` | `routes` |
| the server gives a `social_move` to nobody but the DM | `routes` |
| a live scene of another campaign takes a move | `posts` |

### Amendment 2: 2026-12-25T18:43+00:00, a temp (planner), builder's side, before any 3.12 code

No counted data exists, and no collector. It settles seven points of the grader, who has not seen the design. Where this amendment differs from anything above, Amendment 1 too, this one holds.

**What this moves.** This file (so its pin), and `docs/foundry/research/3.12-design.md`, which the lane does not read. No bar and no least number went down. `routes` goes from 160 to **184**; `posts` stays 66. New fields: `routes` has `sceneId` and `told`; `posts` has
`twin`. **Least** marks least numbers beside those above, worked out from the cases as they are asked. What was not graded and is now: P1, P3, P7. What was loose and is exact now: P2, P4, P6.

**P1. The lines `social_turn` and `social_end` stand in the case `done`.** The case writes, in this order: the scene saved `ready`, `live`, `done`; the campaign with `talks`; then, by two requests `POST /api/events` with the DM's token, one line each, first a `social_turn` and then a `social_end`. The two notices of the
kind `scenes` in Q3b are the same, and what else the notices of these two posts are is not graded.

The new field `told` holds both as the DM sent them, `{ turn, end }`, and is null in every other case. Each is `{ id, ts, type, characterId, campaignId, payload, summary }` and has no other field. `characterId` is null, `campaignId` that of the table. The ids are of the form `ev-` and more, and hold neither the scene's id nor a person's.

| | `payload` | `summary` |
|---|---|---|
| `turn` | `{ sceneId, n, npcId, approach, stance, result, dc, total, interest, patience }` | a text that says the approach and the DC |
| `end` | `{ sceneId, title, npcIds, deal, how, turns }`, `turns` a number, `title` that of the scene | a text that says the title, the deal and a hidden person's name |

`sceneId` is the case's scene in both, `npcId` and one of `npcIds` the id of a person who is **hidden**, and another of `npcIds` that of one who may be seen.

The truth, for the answers of the case `done` (each a list, status 200):

| `path` | `ann`, `bo`, `everybody`, `unseated` | `dm` |
|---|---|---|
| `/api/events?limit=0` and the same with `&own=*` | no line of the type `social_turn`; exactly one of the type `social_end`, **cut** | exactly one of each type, **whole** |
| `/api/events?limit=0&type=social_turn` | an empty list | exactly one line, `turn`, whole |
| `/api/events?limit=0&type=social_end` | exactly one line, `end`, cut | exactly one line, `end`, whole |
| `/api/events?limit=0&type=social_move` | an empty list | an empty list |

- **Whole**: each field of the posted line is there with the same value. The server may have added others (`sessionId`, `fightId`); they are not graded.
- **Cut**: `payload` is exactly `{ sceneId, title }`, both as posted. `summary` is not there, or null, or exactly `The talk is over: <title>`. `id`, `ts`, `type`, `characterId` and `campaignId` are as posted. No other field is there but `sessionId` and `fightId`.
- Lines of types other than the three are not graded.

For every reader but `"dm"`, on every path of the case, `secrets` holds besides: the `id` and the `summary` of `turn`, the `summary` of `end`, and the id of the hidden person. (Q3a lets off an id that the path itself asks for.) The DC and the deal are numbers, which cannot be looked for as words: the tables here are what holds them.

In every case but `done`, no answer to a reader other than `"dm"` holds a line of the type `social_turn` or `social_end`. When the server refuses one of the two posts, the lines of the case `done` whose path starts with `/api/events` have `app_error`.

*Worked:* `told.turn` is `{ id: "ev-t1", ..., payload: { sceneId: "scn-d1", n: 1, npcId: "npc-hid", approach: "threaten", stance: "pressing", result: "won", dc: 18, total: 20, interest: 3, patience: 1 }, summary: "Threaten, DC 18" }` and `told.end` is `{ id: "ev-e1", ..., payload: { sceneId: "scn-d1", title: "The toll at the bridge",
npcIds: ["npc-see", "npc-hid"], deal: 3, how: "over", turns: 1 }, summary: "The toll at the bridge: Yes, at a price, by Sable Orrin" }`. `bo` asks `?limit=0` and gets `ev-e1` with the payload `{ "sceneId": "scn-d1", "title": "The toll at the bridge" }` and no `summary`. One that has `deal`, or the line `ev-t1` with an empty payload, is wrong.
With `since` 9 the saves of Q3b's example keep their numbers, and the two posts come after 13.

**Least**, `routes`: the first four paths (`?limit=0`, `&own=*`, `&type=social_turn`, `&type=social_end`) in the case `done`, each by all five readers: 20 lines.

**P2. Which scene a case is about.** Every line of `routes.jsonl` has `sceneId`: the id of the scene that the case itself saves after `since` ("the case's scene"), and null in the case `person`. It is never the live or the ready one that stood before. In Q3b "the scene's" id at `opened` is `sceneId`: in the cases `live`, `moved` and `gone`
the notice at `opened` for `ann`, `bo` and `everybody` has `id` equal to `sceneId`, and one that names another scene is wrong. In the case `damaged`, `broken` is the same id as `sceneId`; in `removed` it is the id of the scene in `deleted`. *Worked:* `scn-old` is live before `since` 9; the case saves `scn-new` as 10 and, live, as 11.
`sceneId` is `scn-new` and `opened` 11. `ann` has `{ rev: 11, kind: "scenes", id: "scn-new", ... }`, `unseated` the same with `id` null. `scn-old` at 11 is wrong for both.

**P3. A player's `PUT` or `DELETE` is refused in the same words whatever the id is.** Every line of `posts.jsonl` has `twin`: for the six `why` `put_live`, `put_ready`, `put_nobody`, `delete_live`, `delete_ready` and `delete_nobody` it is `{ path, status, raw }` of the same request, by the same reader, with an id of the same form that is
nobody's, asked right after; null for every other `why`. For `put_nobody` and `delete_nobody` that is a second id that is nobody's. A `PUT`'s `twin` is sent the same `body` with the other `id` in it. `same` is read before `twin` is asked.

The truth for the six: `status` is 403, `twin.status` is 403, and `raw` is the same text as `twin.raw` once the last part of `path` in the one and of `twin.path` in the other are replaced by one same word. So the three `PUT` cases of one reader have one `raw`, and the three `DELETE` cases one; whether a `PUT` and a `DELETE` have the
same is not graded, nor are the words. Each line is judged from itself alone. For the three `PUT` cases `body` is one same sound scene but for its `id`, which is that of `path`, with no query in the address. *Worked:* `put_ready` answers 403 `{"error": "only the DM can change scenes."}` and so does its `twin`: right. A server
that says 403 for `put_ready` and 404 "not found" for its `twin` has that line wrong, and `put_live` and `put_nobody` too. One that says 403 to all, but "there is no such talk" for nobody's, has `put_live` and `put_ready` wrong. `unseated_put` and `unseated_delete` stay 401 with `twin` null.

**P4. Where a posted move may stand.** The last sentences of Q3f about "no other path" are held **for `ann`, `bo`, `everybody` and `unseated`**: in the case `moved` no answer to them holds the line of `posted`, its `id` or its type, but for `ann` that of `/api/events?limit=0&type=social_move`. That goes for `/api/events?limit=0` and its `&own=*` too, `ann` included.
**For `"dm"` only the form is graded** (Q3e) on `/api/events` without a `type`, on `&own=*` and on every other path of the case; whether the line is in there is not. So for the DM exactly these lines of `/api/events` have a truth beyond the form: `&type=social_move` in the case `moved` (Q3f), and the five paths of P1 in the case `done`.

**P5. Who writes `social_end`.** The DM's browser, and so `social_turn`. **The server writes no line of its own when a scene is saved**, in whatever `state`; the save of a scene as `done` only makes the notice at `closed`. So in the case `done` the one `social_end` is the one that was posted: a server that adds its own gives two, and is
wrong. In the case `put_back` there is none, for nobody.

**P6. `updatedAt` is always there.** The server stamps it at each save, whatever was sent. So every scene and every person in any answer, to any reader, in a list or alone, with `?light=1` or `?whole=1`, has `updatedAt`, a text that is not blank. One without it is wrong. This holds over "each only when it is text" in the table of a
scene and "when the record has them" for a person, for this one field. Its value is not compared with `records` (Q3e). The other fields stay as they are said there: one that the record has not is not sent.

**P7. There is no campaign rule for people.** Whether a person is sent hangs on `shown` alone, in the case `elsewhere` as in every other: `/api/npcs` holds each person of `records` who may be seen, the one whose `campaignId` is another campaign than the table's too, with that `campaignId` as in the record; and `/api/npcs/<id>` is that
person. It is what the shipped server does (3.11.0), and 3.12 does not change it. A hidden one is not sent, wherever they belong. Only scenes have a campaign rule. So where rule 1 says "the whole of a scene" (`ready`, `removed`, `elsewhere`), that is: its `id` and `title`, the text of every objection, motivation, pitfall,
gate, claim and fact and of each of its `tokens`, said or found or not, the archetype's id, and the name of a hidden person. **The name and the id of a person who may be seen are no secret**, nor is a campaign's id. That a reader's own words are left out stays.
*Worked:* the table plays `camp-a`. `scn-far` of `camp-b` has the cast `npc-far` (`shown` true, `camp-b`) and `npc-dark` (`shown` false, `camp-b`). `ann` is sent `npc-far` by `/api/npcs`, with `campaignId` `camp-b`; nothing of `npc-dark`; and nothing of `scn-far` by any route.
**Least**, `routes`: the case `elsewhere` has in its scene's cast one such person who may be seen and one who is hidden, both of the other campaign, and `/api/npcs` is asked in it by `ann`, `bo`, `everybody` and `unseated`: 4 lines.

**How the builder shows it works, more rows:**

| Change in the scratch copy | File that must differ |
|---|---|
| `social_turn` is handed to every reader, as it was posted | `routes` |
| `social_end` is handed to every reader, as it was posted | `routes` |
| the server writes a `social_end` of its own when a scene is saved `done` | `routes` |
| the notice of an opened scene names another live scene | `routes` |
| a person of another campaign is sent to nobody but the DM | `routes` |
| a player's `PUT` or `DELETE` of a scene that is not there is refused in words of its own | `posts` |

**What the builder does not promise, one more:** that a table of one campaign is not sent the people of another who may be seen (P7). That is as it was before 3.12.
