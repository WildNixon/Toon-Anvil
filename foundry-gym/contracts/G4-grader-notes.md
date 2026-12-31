# G4 grader's notes on the contract

Written 2026-12-25T01:48+00:00 by EMP-06 (the lane's independent grader), from `foundry-gym/contracts/G4-artifacts.md` at sha256
`948cc09dc9b4b2c3fc77c747606aa37e5a96338ee2b882716c0b89bec401a54b`, before any 3.11 code and before any data. I did not
open the design note, the app's code, `tools/` or `tests/`. This file holds forms and questions only; no outcome of a run goes here.

The contract let me write a truth for every file. The rarity and price tables agree with the SRD's (the values by rarity, the
base's price added, a +1, +2 and +3 weapon, armour and Shield at their SRD rarities). `weapon` and `shield` with
Legendary are the only asks no recipe can have: I looked through every pair. No default name is a name a book has.

## What the lane does that the contract does not say

- **F1. The command's `manifest.json`** is moved to `g4-manifest.json` before the runner writes its own, as in lane G1. The
  runner's file is there before the command starts: the command writes over it, and must not stop because of it.
- **F2. The three break switches are run inside every run,** into `control-break-<word>/` under the run folder. A broken run
  must hold the same cases as the run **in the files of its own requirement**, and at least one wrong unit in **each**
  file the contract says it breaks: `made` in `made` and `worn`; `drawer` in `moves`, `hands`, `shelf` and
  `routes` (lines whose `row` is FORGE-02); `veil` in `veil`, `said` and `kept`. Otherwise the run is VOID.
- **F3. A counted run with `G4_BREAK` set is VOID.** To see a broken run by hand, use `dev`.
- **F4. A case is held to the contract's own promises,** and a line that breaks one is a wrong unit: a record without one of
  its eleven fields, or with one the contract does not name (`updatedAt` aside), or whose thing is not what its recipe
  makes, or whose thing holds `qty`, `note` or another of the pack's own; a `worn` line with a Dart, two weapons, two suits
  or a hero too weak for the armour (looked at after a set Strength); `reserved` or `removed` that names a put to be
  refused; a `routes` line whose `names` is not the id in its path, that has no twin, or that has **no secret at all** (it
  could not fail); a step after a throw.
- **F5. Secrets are looked for** in the answer as sent, with JSON escapes read, and with percent escapes read, letter case aside.
  Beside the line's own `secrets` the lane looks for the id, the name and, for a made thing, the whole `text` of each record
  that the DM's own `GET /api/drawer` shows as waiting or veiled in the same `case`. So one DM list per case is welcome.
- **F6. The rules data is pinned** (`equipment.json`, `magic-items.json`). If either changes, the run is VOID until I read it.

## Coverage lines the prereg adds

- **B1.** In each file, a number of units an app without a forge gets wrong (`min_n.coverage` in the prereg has them).
- **B2.** `worn`: each of eleven kinds of help counts in at least one line: the bonus of a weapon, of armour and of a shield;
  `ac_bonus`; `save_bonus`; a set Strength, Constitution and Intelligence **that raises the score**; Resistance; a Climb
  Speed; a Swim Speed. "A made weapon", "made armour" and "a made shield" count lines where it is `equipped`.
- **B3.** `routes`: each path the contract names, by each reader who can ask it: 18 by `player`, `other` and `unseated`, and the
  13 read by `GET` by `as_player`, 67 in all; and three other kinds read whole by `player`.
- **B4.** `routes`: 20 reads that a seated reader is answered with 200, and one stream in which such a reader hears of a change
  (`"kind"` stands in `raw`). A server that refuses everything leaks nothing and shows nothing. These two look at answers,
  so they never turn a FAIL into MEASURING.

"4 with a `veil` that is no token" is counted as an entry whose `veil` is there and is not text, or is empty.

## Questions, with the answer I graded by

An amendment to the contract can answer otherwise; I then read it and pin it again.

- **Q1. Armour made here loses what the book says of Stealth and Strength.** By the SRD a magic Plate Armor still asks Strength 15
  and still gives Disadvantage on Stealth. The contract takes only `kind`, `category`, `weight` and `ac`, and any other field in
  `item` is wrong. **Graded: by the contract.** The lane does not see what the sheet then does. Does the shipped engine look the two up by
  `base`? If not, made armour is better than the rules allow, and this is a rule defect no line shows.
- **Q2. Words of the answer.** `why` is `"ok"` for a hand-over that was done (`hands`, `veil`), as in `moves`. `event` has the three fields
  `type`, `characterId`, `payload` and no other. A refused `hands` or `veil` line repeats record and hero as they were. The `stranger`
  list is compared without its order. `speeds` always has both keys.
- **Q3. Forms left open.** A recipe's `name` that is neither text nor null; a quirk whose `id` is null; a campaign with no whole `day`;
  a veiled record with no `cover`. **Graded: the line is left ungraded**, and a run with one cannot say PASS. Keep them out of the cases,
  or say what holds. A `to` of spaces only is text and not empty, so it passes; a rolled recipe has no `name` key at all, null included.
- **Q4. The DM's one record.** The truth names only the DM's lists. **Graded:** `GET /api/drawer/<id>` by `dm` is 200 and an object whose `id`
  is that id. Any other request by `dm` is left ungraded.
- **Q5. More than the body allows.** The SRD lets a hero be attuned to three things and wield one Shield. The contract promises neither.
  **Graded: a line with four attuned things that ask for it, or two shields worn, is left ungraded.**
- **Q6. An id in a refusal.** A record's id is in `secrets`, and `raw` may hold no secret. So an answer that repeats the id asked for ("no thing
  mk-...") is a leak by the contract's letter, even when nobody's id is answered alike. **Graded: by the letter.**
- **Q7. A server that says the drawer is empty.** `GET /api/drawer` is 200 and `[]` for `unseated` too, where another path may say 401.
  **Graded: by the letter**, the JSON list itself and not an object around it.
- **Q8. One recipe for every seed.** The contract does not promise that two seeds differ. The lane does not ask, and says so.

## After the contract's Amendment 1

Written 2026-12-25T02:25+00:00 by EMP-09 (the lane's grader, second round), before any 3.11 code and before any data, from the contract at sha256
`879917694758c3ce95130b3d5d1d33ded17f4a4402e9a568c964cfe4a78f71d2`. What follows holds where it differs from the text above. The numbers and
the reasons are in the prereg's amendment A1.

- **No question of Q1 to Q8 is left ungraded.** Each has a truth now. The word MARGINAL is left for a form nobody thought of.
- **Stricter than before:** two shields worn, more than three made things with `attuned` true, or a request of the DM's that the
  contract does not have, is a wrong unit (these were left ungraded). A cover in a record is null, or a name and a text.
- **F5 now.** A secret that stands in `path` or in `sent` is not looked for in that line. In `sent` only the id of the record the path
  names may stand (where the path names none, one id): a name, a word of the thing or another id makes the line a wrong unit.
- **F7, new, not in the contract.** A `PUT` or a `POST` of `routes.jsonl` has a body: with `sent` null it could be refused for that alone, and
  the line is a wrong unit. `DELETE` may have none.
- **Seeds.** "Earlier" is by the order of the lines in the file. A listed line written twice is one line. A `type` on a property other than
  `proof` does not make two recipes different.
- **`later`** has a number for every row of `drawn`; only those of made things are graded.

### Refused

- **R1. Veiled armour does not say that it hinders Stealth or asks a Strength.** Amendment 1 gives both to made armour and leaves them out of the
  veiled entry, since the entry "names its `base`, which every player's book has". By the SRD both hold whether or not the wearer knows what
  else the armour does, the two tell nothing that `base` does not, and the same reason would have excused made armour. **Graded: by the
  contract's table,** so the entry has neither field; this is not the lane saying the rule is right. **Open, for the contract's owner:** add
  `strength` and `stealth` to the veiled entry of armour and to the keys `kept.jsonl` lets stay, or say where the sheet finds them. Until then a
  PASS says nothing about it, and the honest grade says that.

## After the contract's Amendment 2

Written 2026-12-25T04:12+00:00 by EMP-13 (the lane's grader, third round), before any 3.11 code and before any data, from the contract at sha256
`bb9ee0e68278a2279a88575afcc2e2ecfd7983a1c81752f9e68abc388182617b`. What follows holds where it differs from the text above. The numbers and the
reasons are in the prereg's amendment A2.

- **R1 is closed.** Armour handed over veiled has the `strength` and the `stealth` of its plain base, never the thing's own.
- **F7 is the contract's now, and stricter.** Each `PUT` and `POST` has the one body the contract gives it, field for field. `GET` and `DELETE` have
  none. A write that is not in the contract's list is a wrong unit. `Changed by hand` in what the DM is sent means that a write got through: wrong.
- **Keys.** The random part of a key may not be the thing's name, nor (with four characters or more) a piece of that name or of the record's id. A
  row that was taken off is held to the same, by its key in `counter`.
- **`counter`.** The answers for the rows of `opened` are held to their order. Those for the rows taken off are not: the contract does not say theirs.
- **"One `removed`"** in the least numbers of `shelf.jsonl` is read as "a made thing that is removed".
- **A DM's own thing** is told from a book's by having no `magic` and a name that no book has.

### Refused

- **R2. A key that is "never its place".** Not graded: the same paragraph lets the command deal the keys as a count, and a count is the place wherever
  no put was refused. **Open, for the contract's owner:** drop the word, or say that a count is not a place.

### Questions, with the answer I graded by

- **Q9. The `twin` of a write** has no field for its body, so that it was sent the same body cannot be checked. A `sent` in `twin` would show it.
- **Q10. The purse, and a stocked row with nothing left.** The contract gives `ok` by the hero, the row and `reserve` alone. **Graded: so**, also for a stocked row with `qty` 0 or `priceCp` 0. Keep both out
  of the cases, and give the buyer enough money.
- **Q11. A thing whose `text` is `""`.** "Null when it has none" can mean it. **Graded: `words` is `thing.text`**, so `""`. Keep it out of the cases.
- **Q12. Two copies in one case.** `sent` is no part of "same unit", so two `POST` lines of one reader in one `case` about two records are one unit.

## After the contract's Amendments 3 and 4

Written 2026-12-25T14:33+00:00 by EMP-15 (the lane's grader, fourth round), before any 3.11 code and before any data, from the contract at sha256
`76aec504a337ce833b01b68ed5d2d0b706a1d7c86cd17ed84938bad2436ecf29`. What follows holds where it differs from the text above. The numbers and the
reasons are in the prereg's amendment A3.

- **R2 is closed.** A count the command deals is not a place. How the app deals its keys is not seen.
- **Q9 to Q12 are closed.** The `twin` says what it was sent: for a `PUT` and a `POST` the line's own `sent`, letter for letter, with an id that is
  nobody's in the place of the record's; for the rest null. A stocked row with `qty` 0 or `priceCp` 0, a thing whose `text` is `""`, and two `POST` lines of
  one reader in one `case` about two records make a wrong unit.
- **`listCp`.** A thing bought for less than its `costCp` keeps that number as `listCp`. At the same price, for more, or with no `costCp`, the field is absent, and null is wrong.
- **`held` of a `known` thing** is asked as of a veiled one. A line with a known thing taken back and no `held` was right before and is wrong now.
- **`kept.jsonl`.** An entry that is no object, a `name` or `damage` that is not text, a `qty` that is a list or an object, one of the six keys at any
  depth, or a `](` in any text makes the line a wrong unit.
- **The chest.** In `hands`, `veil` and `said` neither a hero's `id` nor the record's `to` is `:chest`.
- **B5, coverage lines of this prereg's own.** The contract gives no least number for these, and a rule nobody asks shows nothing. `shelf`, counting lines with such a
  thing in `drawn`: 4 where it goes for less than its `costCp`, 4 for that or more, 1 for just that. `moves`: 1 line where a thing is given or handed over veiled to `:chest`. `routes`:
  `/api/trades?whole=1` and `/api/chests?whole=1` by each of `player`, `other`, `unseated` and `as_player`, 8 in all.

### Open, for the contract's owner

- **Q13. A veiled thing in the party chest or in a trade.** Amendment 4 lets a thing go veiled to `:chest`, and `held` counts the chest's tokens. But `kept.jsonl` and `said.jsonl` are
  about heroes only. No line shows that the server takes the extra keys off a veiled entry in a chest or in a trade, that the DM can say what it is while it lies
  there, or that the count is right. **Graded: nothing of it.** A chest's lines in `kept` and in `said` would show it; until then a PASS does not speak of it, and the honest grade says so.
