# G1 grader's notes on the contract

Written 2026-12-25T00:01+00:00 by EMP-01 (the lane's independent grader), from
`foundry-gym/contracts/G1-artifacts.md` at sha256 `8f703f8c2411f25156b5df9c227dd0224b81504c7bb3bc46788e1e562c0784ad`,
before any 3.8 code and before any counted data (`foundry-gym/series/G1.json` holds no point). I did not open the
builder's code or the design note. This file holds forms and questions only; no outcome of a run goes here.

The contract let me write a truth for every file. Where it leaves a case open, the lane does not guess: a line of
that kind is **left ungraded and counted**, and a run with one ungraded line cannot say PASS (it says MARGINAL).
So each question below has two ways out for the builder: keep such lines out of the fixtures, or answer by a dated
amendment to the contract, which I then pin again and grade.

## What the lane does that the contract does not say

- **F1. The command's `manifest.json` and the runner's are one path.** `foundry-gym/run.py` writes its own
  `manifest.json` into the run folder before the command runs and again after it, so the command's file would be
  lost. The lane's collect step moves the command's `manifest.json` (the one that has a `contract` field) to
  `g1-manifest.json` in the same folder, before the runner writes its own again. Nothing changes for the command:
  it writes `manifest.json` as the contract says.
- **F2. The six break switches are run inside every run.** After the command, the lane runs it six more times,
  each with `G1_BREAK` set to one of the six words and `GYM_RUN_DIR` set to a sub-folder
  `control-break-<word>/` of the run folder. Each broken run must have `break` equal to the word in its manifest,
  the same cases as the run (the contract's "same files with the same inputs"), and at least one wrong unit of its
  requirement. Otherwise the run is VOID. So the command is run seven times per run, and must be able to write
  into a folder that is empty and already exists.
- **F3. A counted run with `G1_BREAK` set in its environment is VOID.** For a broken dev run by hand, set it and
  run `dev`: the lane then grades the broken run as it is and skips the six controls.
- **F4. The rules data is pinned.** The lane reads `app/data/compendium/magic-items.json` (sha256 `228862c1…4ee7`)
  and `equipment.json` (sha256 `9a9853bc…b699`) for names, the attunement tick, the attunement note and "is this
  name in a book". If either file changes, the run is VOID until I read the change and pin it by an amendment.
  Everything else (what the 25 items do, charges, dice, armour, saving throws by class) is the lane's own table,
  written from the SRD text.
- **F5. Inputs are held to the books.** A line whose inputs break the contract's own promises is a wrong unit:
  a `proficiency_bonus` that is not `2 + (level - 1) div 4`, `save_proficiencies` that are not the class's, an
  armour `ac` text that is not `equipment.json`'s, an item `name` or `needs_attunement` that is not the book's, an
  attuned item the class may not attune to, an `attune.jsonl` `note` that is not the book's `attunementNote`, a
  hero attuned to more than three things, a `limit` that is not 3.

## Bars the prereg adds to the contract's least numbers

The contract's own least numbers are all registered. These are mine, so that each requirement has units an app
in which items do nothing gets wrong. The builder's fixtures must meet them, or the run says MEASURING.

- **B1. `effects.jsonl`:** at least 32 units without a custom item whose true numbers differ from the bare
  hero's, and at least 4 such units with a custom item.
- **B2. `custom.jsonl`:** at least 6 asks that must be kept and 6 that must be refused, and each of the six kinds
  of bad rule the contract lists in at least one ask (a value under 1; a value over the most; a number that is not
  whole; text for a number; an ability that is not one; a type no item may have).
- **B3. `potions.jsonl`:** "far from full" counts when the hero is at least 2 short, "one point short" when
  exactly 1 short. For each of the four Potions of Healing, at least one line where the hero is so far from full
  that no roll can fill them (`max - current` at least the most the dice give: 10, 20, 40, 60), so that
  `hp_after` shows the roll and not the cap.
- **B4. `shelf.jsonl`:** at least 12 units whose opened shelf (`after`) has a row with `reserve` true. The
  contract asks for a `hold_back` off in every unit; when that is the last word on `reserve`, a stranger is sent
  everything and "not sent what is kept back" is never exercised. A `reserve` on, or a `hold_back` on, after it
  does it.
- **B5. `give.jsonl`:** at least 12 units from a hoard that holds two things or more (items and valuables
  together) and at least one coin entry, so that "one thing, not the whole hoard" can be told apart.

## Questions for the builder

Each is a case the lane leaves ungraded today.

- **Q1. A score that is both set and raised.** Gauntlets of Ogre Power (Strength is 19) with an Ioun Stone of
  Strength (+2, to 20 at most), a hero of Strength 10: is the answer 19 (the rise counts toward "without them")
  or 20 (the rise lands on the 19)? The same for Amulet of Health with the Ioun Stone of Fortitude or the Belt of
  Dwarvenkind, Headband of Intellect with the Ioun Stone of Intellect, and a custom `ability_set` under 20 with a
  raising item. The lane computes both orders and leaves a line ungraded only when they differ.
- **Q2. `ac_bonus` with `needsArmor: true`, a shield, and no body armour.** Does a shield count as armour for the
  rule? (With body armour it adds; with neither it does not; those two are graded.)
- **Q3. `counted` and `not_counted` for an item that counts and moves nothing** (Gauntlets on a hero of Strength
  20; Bracers of Defense over armour; Robe of the Archmagi over armour; a second setter under a higher one). The
  lane accepts it in `counted`, or in `not_counted` with `"no effect"`. For an item of no effect that is also not
  equipped it accepts `"no effect"` or `"not equipped"` (and `"not attuned"` where that holds). Say if only one
  is meant.
- **Q4. `derived.attuned` with two attuned entries of one named item.** The lane accepts the number of attuned
  entries or the number of distinct attuned things.
- **Q5. `custom.jsonl`: a whole number written as a decimal (`2.0`), an `ac_bonus` with no `needsArmor`, and an
  ask with no rule in it.** Kept or refused? Ungraded today.
- **Q6. `attune.jsonl`: asking for a thing the hero is already attuned to.** Ungraded today.
- **Q7. `charges.jsonl`: `most`.** The contract holds `max`, `regain` and `when` to the item's text, and `most`
  only "as the app reads its text". The lane takes `most` from the line (a whole number from 1 to `max`) and does
  not check it against the text. Tell me if it should; I would then need the rule that reads it.
- **Q8. `charges.jsonl`: which things are regular.** By my reading of `magic-items.json` 44 things are: the ones
  that say "has N charges" (or "starts with N") and "regains … daily at dawn", and Robe of Stars (six stars, "daily
  at dusk, 1d6 removed stars reappear": max 6, `1d6`, `dusk`). Not regular, and ungraded if a line has one:
  `gem-of-brightness`, `luck-blade`, `nine-lives-stealer`, `ring-of-three-wishes`, `scarab-of-protection`,
  `talisman-of-pure-good`, `talisman-of-ultimate-evil` (no daily regain), and the manuals and tomes. `regain` is
  written without spaces: `"1d6+1"`, `"2d8+4"`, `"1"` for Rod of Resurrection, `"all"` for Eyes of Charming. For
  `"all"` the lane ignores `roll`.
- **Q9. `charges.jsonl`: the first step's `day`.** The lane takes the day of the first `look` as the start; any
  whole number.
- **Q10. `potions.jsonl`: which potions heal nothing.** Any item of kind `Potion` other than the four Potions of
  Healing, except `potion-of-poison` (its text takes hit points away) and the oils (not drunk): those are
  ungraded. The pack must hold the potion in exactly one entry, by the book's name.
- **Q11. `shelf.jsonl`: `round(rows × 0.15)` at a half** (30 rows give 4.5, 70 give 10.5): the lane accepts
  either neighbour. And a `"reserve"` or `"hold_back"` op whose `on` is not true or false is ungraded.
- **Q12. `shelf.jsonl`: an added row's `kind`.** The lane holds it to the book the name is in (`weapons` →
  `"weapon"`, `armor` → `"armor"`, `gear` → `"gear"`, `magic-items.json` → `"magic"`). A name in two books may
  have either kind.
- **Q13. `give.jsonl`: a hero who already has the thing.** The contract says one more pack entry at the end with
  `qty` 1, so the lane asks for a new entry and not a raised count. Say if a stack is meant.
- **Q14. The effects break and ITEM-02.** With `G1_BREAK=effects` "every item is taken off", a DM's own too, so
  the lane will see wrong units under ITEM-01 and under ITEM-02. That is as I expect; only ITEM-01 is needed for
  the control.

## What the lane cannot see

The screens; any item outside the 25; what an item does besides scores, Armor Class and saving throws; whether
the hero's class is trained in the armour of a line; whether `most` is the text's; which number a dawn rolls,
beyond its range; how a shelf is stocked from `shop` (only the default on `before`); prices a player pays; a shop
that is already open; the server's refusal of a write; and that the command calls the shipped modules and holds
no copy of a rule: the lane never opens the builder's code, so that last one is a reviewer's to check.

## The answers, read (2026-12-25T00:24+00:00, EMP-02, the grader's second round)

The contract's Amendment 1 answers Q1 to Q14. No counted data existed. Prereg amendment A1 pins it and says, for
each answer, what the lane now does. "Ungraded today" and "accepts either" above are from before it. In short:

- **Taken into the lane:** Q1 (rises first, then the set), Q2 (a shield alone is not armour), Q3 (one meaning of
  `counted`), Q4 (attuned entries), Q5, Q7 (`most` is held to the text), Q11 (a half is rounded up).
- **As the lane already had it:** Q9, Q10, Q12, Q13, Q14.
- **Taken as scope, not as a rule:** Q6 and Q8. The 2024 rules refuse a second copy of a thing the hero is attuned
  to, and a Robe of Stars has a count that comes back at dusk. The lane keeps both truths: a second copy is never
  judged right as `"accepted"` (it is left ungraded until `reason` has a word for it), and a Robe of Stars line
  would be judged at 6, `1d6`, `dusk`. The rows have neither, so a PASS says nothing about them.
- **B6, B7, added:** at least 3 units with a score both set and raised where the order matters, and at least 2
  with a `needsArmor` rule on a hero with a shield and no body armour.

## Amendment 2, read (2026-12-25T00:55+00:00, EMP-03, the grader's third round)

No counted data existed. Prereg amendment A2 pins the contract at sha256 `d2537949…1340` and gives each answer in
full. In short:

- **Taken:** a line with `app_error` is a wrong unit whatever else it holds, and cases lost to it make the word FAIL
  and not MEASURING; the drinker is named in a potion's record; a thing given by name is spelled as the books do.
- **Already so:** the Robe of Stars at 6, `1d6`, `dusk`, one star a use.
- **B8, added:** all 44 things with a count that comes back have a line.
- **Refused:** counting B1, B4, B5 and the short shelves by what a case was built to ask. The lane counts what the
  line truly exercises: numbers that move, a row truly kept back, a hoard that truly holds two things, a draft that
  truly has fewer than six rows. No bar moves.
- **Refused:** "one of the 19 further items moves a number this lane reads". By its text `ioun-stone-mastery` moves
  saving throws too (the Proficiency Bonus rises by 1). A row that has it is left ungraded.
