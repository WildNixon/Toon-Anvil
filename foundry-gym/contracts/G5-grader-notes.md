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
