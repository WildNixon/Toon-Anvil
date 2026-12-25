# G5 grader's notes on the contract

Written 2026-12-25 by EMP-16 (the lane's independent grader), from `foundry-gym/contracts/G5-artifacts.md` at sha256
`b3c754e73eacf51fccf502fbd2ead0520a43fc4662691185daeff8a5003e1923`, before any 3.12 code and before any data. I did not open the
design note, the reviews, the app's code, `tools/` or `tests/`. This file holds forms and questions only; no outcome of a run goes here.

The contract let me write a truth for every file. Each of its worked answers comes out of the lane's own engine as written, and so do
the generator's numbers. **The band's twenty numbers are right:** worked out again, exactly, by that engine and the parties as the contract
describes them, every one agrees to a tenth of a point.

## What the lane does that the contract does not say

- **F1. The command gets an empty folder,** `sound/` under the run folder, as the contract promises it: the runner's own `manifest.json`
  already lies in the run folder itself.
- **F2. The six break switches are run inside every run,** into `control-break-<word>/`. A broken run must hold the same cases as the run in
  the files of its own requirement, and a wrong unit in the file the contract names. With `reply` every line of `replies.jsonl` must be
  wrong, and with `token` every line whose token matches. Otherwise the run is VOID. So the command runs seven times.
- **F3. A counted run with `G5_BREAK` set is VOID.** To see a broken run by hand, use `dev`.
- **F4. `app/data/social.json` is copied into the run folder** and only its words are read. Its numbers are not: a file with another number
  makes wrong units.
- **F5. Secrets are looked for** in the answer as sent, with JSON escapes read, and with percent escapes read, letter case aside. Beside the
  line's own `secrets` the lane looks for the whole texts that `records` holds and this reader must not be sent, by the contract's rule 1,
  if the line leaves one out. A line with no secret to look for is a wrong unit: it could not fail.
- **F6. A case is held to the contract's own promises** (a clock outside 0 to 5, a `why` whose fault the body has not, a `later` that is not
  later). A line that breaks one is a wrong unit.
- **F7. Rolls** are also no fewer than one a scene.

## Coverage lines the prereg adds

- **B1.** In each file, a number of units that an app that does nothing gets wrong.
- **B2.** `routes`: each of the 18 paths the contract names, by each of the five readers, 90 in all.
- **B3.** `routes`: 6 lines of `/api/scenes` where the reader is sent a live scene.
- **B4.** Four rules the contract gives no least number, each asked once at least (a late talk twice): `back` asked twice running; a last fight lost with
  one before it won; a pitfall left out with the archetype's own not filled in after; a talk written late.

## Questions, with how I graded and how I would settle each

**All nine are answered** by the contract's Amendment 1. What I wrote then stands below as it was; how it is graded now is under "Amendment 1" at the end.

An amendment can answer otherwise; I then read it and pin it again. **Q1 to Q3 should be answered before the command is written:** a builder
who reads them another way gets VOID or a false FAIL.

- **Q1. `social.json` has no layout.** The contract names `tags`, `looks[..]`, `moves[..].says`, `closes[..]` and `rumours[..]`, and says no more. **Read as:**
  `tags` an object from a tag to its list of words (or to an object with `words`), in order; `archetypes.<id>.motivations` and `.pitfalls`, lists of `{ text,
  approach }`; `.objections`, a list of `{ text, tags }`; `approaches.<id>.skills`, a list of names. A list of objects with an `id` in place of an object by id does as
  well. *Settle it:* write these names into the contract.
- **Q2. What a turn writes down is not in the truth of `turns.jsonl`.** Rules 9 and 10 give `reply`, `replies` and the line of `turns` (`token`, `moveId`), but "The truth" stops at rule 8 and
  the length of `turns`. **Graded:** the length only; `token` and `moveId` show where a later step of `hands` needs them. *Settle it:* add to the truth the best answer in each
  person's `reply`, and `n`, `heroId`, `approach`, `stance`, `result`, `dc`, `total`, `replies`, `token` and `moveId` of the last line; say what a token's line has for `dc` and `total` (null), and
  what `stance` is in a simple scene (as asked).
- **Q3. `routes.jsonl` leaves forms open.**
  - *Rule 1 against rule 2.* The id of a scene that is `ready` is a secret and `raw` may hold none, yet rule 2 compares answers "once each id is replaced", so an answer may say the asked id back.
    **Graded:** an id that stands in the path is not looked for in that line; the twin still must be alike.
  - *A notice* has no form. **Read as** an object somewhere in the answer, or in a frame's `data`, with `kind` `"scenes"` and perhaps `id`. *Settle it:* say so.
  - *"At least one that came after the opening"* (`done`, `put_back`) cannot be told from the opening's own. **Graded:** at least one, for `ann`, `bo` and `everybody`. *Settle it:* give the line `opened`, the revision
    after the opening, and say which field of a notice is its revision.
  - *`records`.* Nothing says that every scene and every person who stands is there, which kind a record is, or whether a scene saved twice is there twice. **Read as:** all that stand; an id with `scn-` is a scene, one with
    `npc-` or in a `cast` is a person, any other a campaign; the last form of an id is how it stands, but in `put_back`, `removed`, `elsewhere` and `damaged` nothing is sent. A scene sent that is not in
    `records` is a wrong unit.
  - *`gone`* does not say who was deleted. **Graded:** if the whole cast is in `records`, any one of them may be Someone. *Settle it:* leave the deleted one out of `records`.
  - *`updatedAt`* is the server's to stamp. **Graded:** only that it is text. A person's `portrait` is not compared either, only allowed.
  - *The DM's other answers* have no truth. **Graded:** a whole number and a text. `/api/scenes` and `?whole=1` are held to rule 6; `removed` and `damaged` are let off, since a deleted or a broken record has no title.
  - *A player's own `social_move` line,* asked for by its type: must it come? **Graded:** it may. *Settle it:* say that it does, in the case `moved`, by `ann`.
  - *A person, for `unseated`:* **graded:** may be sent or not, but never a hidden one or another field.
- **Q4. A `change` with a null in it,** and a scene of `hands.jsonl` that comes with a `before`. **Not graded:** keep both out of the cases. A run with one cannot say PASS.
- **Q5. A `change` that names a new `speaker` as well.** By the order given, `suspicion` and `feel` are the old speaker's, `find` and rule 8 the new one's. Graded so. **Not graded:** a `find` that only
  another of the cast has, and a change that brings the old speaker past a gate. *Settle it:* "rule 8 for everybody the change touched; `find` looks at the speaker".
- **Q6. Gates after a token, and in a simple scene.** "Ends the turn here" (rule 2) and the list of what a simple scene passes over could each be read as no rule 8. **Graded by the letter:** rule 8 is "after the turn", and
  gates are not in that list, so both open them. A `stance` nobody knows is refused in a simple scene too. A `find` of something that is found already is no refusal.
- **Q7. `posts.jsonl`.** `why` is not listed for a `PUT`, a `DELETE` or another type; any word does. An `unseated` one of those may be 401 or 403. That a `not_live` case is of another campaign cannot be seen in the line, so that least number is not
  checked. *Settle it:* a `why` of its own, `not_live_elsewhere`. Of a stored `token` the `id`, `kind` and `text` are graded, and that nothing is there that nobody sent.
- **Q8. `late` in `ends.jsonl`** does not say which record `later.scene` was written to. **Read as** the speaker's own in `persons`: first `later.scene` with `later.by`, then the first scene with its own `by`. `open` is read as a list of `{ kind, key }`.
- **Q9. A lie shown up is a SOC-02 rule** and is only measured in `hands.jsonl`, which is SOC-01's. **Graded:** a wrong `catch` fails SOC-01. Nothing is lost, since all six must hold, but the word will name the wrong row.

## Amendment 1, read and pinned

Written 2026-12-25 by EMP-16, before any 3.12 code and before any data. The contract at sha256 `8461c6b9982a50db23890c3d7fbc3d2bd4fb471a1f28ce07602f7c1a477d1ba6`.
All nine answers are taken. Every worked answer in it comes out of the lane's own engine: the line and the reply of the fourth move, the six scores with `reply` null and `ask`, the change that touches two
people, the gates, the two talks, the notices of `done`. Its counts agree too: 160 lines of `routes` can hold what is asked, and 66 is the sum of the `posts` lines. One thing is refused, R1.

**For the builder, before the command is written.** These lines of coverage are mine and stand in the prereg. Without them a run says MEASURING:

- **B5.** `routes`: 17 lines where Amendment 1 shows. In `moved`, `/api/events?limit=0&type=social_move` by all five readers. In `gone`, `/api/scenes` by `ann`, `bo`, `everybody`. In `damaged`, `/api/scenes` and `/api/scenes/<the cut
  one>` by `ann` and `dm`. In `person`, `/api/npcs/<the hidden one>` by `ann`, `unseated`, `dm`. In `removed`, `/api/scenes/<the deleted one>` by `ann` and `dm`.
- **B6.** `catch`: 12 lines that an app that does nothing gets wrong. For `routes` that number is 120 now, and for `posts` 58.
- **B7.** `routes`: a live scene stands in every case now, so "12 with `showInterest` true" would be met by lines that send no scene at all. So these six are asked twice each on a path that sends the reader that scene: `showInterest` true, false
  and `"true"`; an objection held back before one that is said; the reader's own words as a claim or a fact; both heroes played something.

**How it is read where it leaves room:**

- **F8.** The numbers of `social.json` are compared with the contract's tables and never graded by. One that differs keeps the run from PASS (MARGINAL when all else is right). What counts for a feeling is what a result comes to: `won5` with no
  list of its own has that of `won`.
- **F9.** `play.jsonl`: the amendment names `turns.jsonl` and `hands.jsonl` alone. So the line of a turn and the answers are not graded there, only that `turns` grew by one.
- **F10.** `live` has two live scenes, and nothing says which one the case opened. A notice may name either. In `moved` it is the one of `posted`; in `gone` one that had the deleted person in its cast. *Settle it:* a field with the id.
- **F11.** Q3e says that the DM's `/api/events` is graded for its form; Q3f says that ann's line is in no answer but the ones it names. Read as: held for the players, and form alone for the DM. To the DM the line is no secret.
- **F12.** A word of `secrets` that this very answer has to hold is a broken promise of the case, so a wrong unit.
- **F13.** `updatedAt` must be there wherever a scene or a person is sent, since the server stamps each save. A person's `portrait` is still not compared, only that one was saved.
- **F14.** In `hands.jsonl` a step is a step "that was not refused" by what is written for it, since the next one goes on from there. A step with no scene after it leaves the later ones wrong: there is nothing to judge them from.

**Refused:**

- **R1. "This and no more" (Q3b).** With a data folder for each case and "no line of the Story either", no case has a `social_turn` or a `social_end` line in its Story. Then rule 4 of `routes.jsonl` has nothing to look at: a server that sends every
  player each turn with its DC, and the end with its deal, passes. SOC-05 asks for the allowed fields "by any route". Rule 1 even leaves the title and the id of an ended scene out of `secrets` because "they are in the line that says it is over", and no
  case writes that line. *Graded* by the contract's table all the same, since what a case writes is the contract's to give. So **a PASS does not say that these two lines are kept from a phone**, and the honest grade says so each time. *Settle it:* let `done` hold one `social_turn` and
  one `social_end` line, posted by the DM, with the two lines in a field of their own as `posted` is; say what each reader is answered; give a least number. I then pin that.

**Seen, and not graded:** in what words a player's `PUT` or `DELETE` is refused. One that says "that talk is not live" for a ready scene and "no such talk" for nobody's tells that a talk is being made ready. The contract asks for one `raw` only of the
three moves. *Settle it:* the same `raw` for `put_live`, `put_ready` and `put_nobody`, and for the three of `DELETE`, once each id is replaced.

## Amendment 2, read and pinned

Written 2026-12-25 by EMP-17, before any 3.12 code and before any data. The contract at sha256 `cbee7f4c9eb045cb5bb303d13c8ce0fa9c03c4aab614ba8d72f9aaf5366ac990`.
All seven points are taken, and one reading of them is refused (R2). R1, F10, F11 and "Seen, and not graded" above are settled by it.

**For the builder, before the command is written.** Every line of `routes.jsonl` has `sceneId` and `told`, and every line of `posts.jsonl` has `twin`, null where the contract says null: a line without the field is a wrong unit.
One line of coverage is mine again, and one is raised:

- **B8.** `routes`: 12 lines where Amendment 2 shows. In `moved`, `/api/events?limit=0` and the same with `&own=*`, by `ann`, `bo`, `everybody` and `unseated`: 8. In `put_back`, `/api/events?limit=0` by `ann` and `dm`: 2. In `elsewhere`, by `ann`, `/api/npcs/<id>` of a
  person of the other campaign who may be seen, and of one of it who is hidden: 2.
- **B6, raised.** 144 lines of `routes` that an app that does nothing gets wrong (it was 120).

**How it is read where it leaves room:**

- **F15.** A null that was posted (`characterId`) is there as null, in the whole line and in the cut one. A server that leaves the field out is wrong.
- **F16.** `sceneId` is held to the state its case leaves the scene in. Where two of one state stand (`live`, `ready`, `put_back`, `moved`, `gone`), that it is the one the case saved is the command's word.
- **F17.** The notices of the two posts are not graded, but the turn's id is a secret on every path of `done`. So a notice may be there, and may not name `ev-...` of the turn to anyone but the DM. In `moved` no notice names the id of ann's move, to ann neither (P4).
- **F18.** Of the "sound scene" in the body of a `PUT` the `id`, a `title`, a `state` and a first one of the `cast` are looked at. The ids start with `scn-`. A `twin` is the same path but for the id.

**Refused:**

- **R2. P4 against P5, in `put_back`.** P4 says that for the DM exactly six askings of `/api/events` have a truth beyond the form, none in `put_back`. P5 says that there is no `social_end` there, for nobody. I hold to P5: an end in the DM's log of `put_back` is wrong. *Settle it:* add those askings to
  the sentence in P4. Nothing hangs on it for a server that does as P5 says.

**Not mine to check:** P7 says that the shipped server sends people by `shown` alone. I may not open the server, so I take the contract's word, and the honest grade says each time that this is not a fault here.
