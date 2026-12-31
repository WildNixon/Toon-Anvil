# G2 grader's notes on the contract

Written 2026-12-25 by EMP-04 (the lane's independent grader), from `foundry-gym/contracts/G2-artifacts.md` at sha256
`d11b659f6588d6d0e92ae3dc0127f032b18c2c92841124258bfd1aa97928a510`, before any 3.9 code and before any counted data
(`foundry-gym/series/G2.json` did not exist). I did not open the design note, the app's code, `tools/` or `tests/`.
This file holds forms and questions only; no outcome of a run goes here.

The contract let me write a truth for every file, and its worked numbers all come out of the lane's own rules. Each
question below has the answer I graded by. A line marked **ungraded** is left out of n and counted, and a run with one
such line cannot say PASS (it says MARGINAL): keep such lines out, or answer by a dated amendment, which I pin again.

## One thing the builder must change

- **Q0. `haggle.jsonl`: `"ways"` can never be the answer, and the contract asks for it at least twice.** Rule 5 takes
  the first that holds, and `"caught"` (deception is in `shut`) stands before `"ways"` (all three are in `shut`). When
  all three are shut, deception is one of them, so `"caught"` always comes first. A command that counts "each refusal
  at least twice" by the rules would find none of `"ways"` and could never exit 0.
  **Graded by:** rule 5 as written, in its order. With all three shut `why` is `"caught"`, and `"ways"` is a wrong
  answer. The lane asks instead for at least 2 refused lines where all three ways were lost today.
  **What the amendment should say:** either strike `"ways"` from the least numbers (and from rule 5, where it does
  nothing), or put it before `"caught"`. The second changes the truth and needs a new pin and a lane change.

## Questions where the contract is open

- **Q1. `demand.jsonl`: a purchase whose `day` is no whole number.** `shelf_days.jsonl` says how such a day is read;
  `demand.jsonl` does not. **Ungraded**, except with `campaign` null, where the age plays no part and `day` may be null.
- **Q2. `ripples.jsonl`: a `stand` or `both` with a value past 10 or below -10, one faction set twice in one `both`, or
  a change to a faction that is not there.** The contract does not say if the value is held first. **Ungraded.** An
  `answer` that names a faction that is not there is graded: there is no entry, so `done` is false.
- **Q3. `steps.jsonl`: a `value` that is text and reads as a number (`"3"`).** "Text that is no number" is 0; this is
  not that. **Ungraded.**
- **Q4. `regard.jsonl`: `player.custom` when the shop follows no faction.** The contract does not grade it, so the lane
  does not. It is a gap: the record may hold how much coin the party had spent when the DM last spoke, and nothing here
  shows whether a player is sent that. I would like a rule, such as "a player is sent `on` and nothing else".
- **Q5. `demand.jsonl` with `campaign` null and a purchase that has a `day`.** The record's `day` is not held to it, as
  the contract says a record has a `day` when there is a campaign.
- **Q6. `price_again.jsonl`: `changed`, `unknown`, `offered_after` and `twice_same` of a shop that is not offered.** The
  contract says null for the first two. **Graded by:** null for all four.
- **Q7. `log`: what a case does not say.** The lane holds each record to what its case says and to the form for the
  rest. In `shelf_days.jsonl` the case gives no price paid and no region; in `regard.jsonl` no thing, day or region; in
  `demand.jsonl` no price and no row for a purchase before; in `ripples.jsonl` the contract names no `characterId`. In
  `regard.jsonl` `good` must still be that of the record's own `item`. A field the contract says is taken off, or not
  there, may be null.

## The contract beside the SRD

I read `app/data/compendium/glossary.json` ("Influence", "Hostile [Attitude]", "Friendly [Attitude]"). None of these
makes the contract's rule wrong at a table where the DM decides; each is graded by the contract.

- **S1. The DC.** The SRD's default for an Influence check is 15 **or the creature's Intelligence score, whichever is
  higher**. The contract says 15. A shopkeeper has no Intelligence score here, so 15 stands; the words "the SRD's
  default" in rule 1 are half of it.
- **S2. How long a failure shuts a way.** The SRD says 24 hours, "or a duration set by the GM", before urging in the same way
  again. The contract says: for the campaign's day. With no days counted the way stays shut for good. Both fit "a duration set by the GM".
- **S3. Hostile.** The SRD gives Disadvantage on a check to influence a Hostile creature; the contract refuses the
  try, and an Unfriendly keeper's too. The SRD lets the GM call a creature unwilling, and then there is no check.
- **S4. Half for what is used up.** The SRD halves a magic item's price by rarity for a consumable other than a Spell
  Scroll (from my own knowledge of its table; the app's data does not hold it). The contract halves potions and
  ammunition only, so a dust or a bead is priced as a lasting thing. The data has no mark for "used up".
- **S5. Selling.** The SRD gives half the price. With a `regionMod` of 2 the contract gives the whole price
  back. That never makes coin, which is what MKT-02 asks.

## How the least numbers are read

All counted from the case and the lane's own truth, never from an answer of the app, so that a fault of the app reads
FAIL and not MEASURING. Where the contract's words allow two readings I took the one that exercises the rule:

- **`shelf_days`:** "the truth rises between two looks": some row's `left` is higher at a later day than at an earlier
  one, in any order of asking. "Look back": a look at an earlier day than the dated look before it in the list. "A cart passed by": a cart
  came while the row was short, up to the latest dated look. "Never comes back" counts rows that were sold and that a cart
  passed by, and wants a legendary, an artifact and one of no rarity.
- **`price_again`:** "for each way of lacking one of the three fields": for each of the three, at least one offered
  shop that lacks **that one alone**. "2 of them for `priced`": `priced` is held and one of the three is lacking, so that `priced` decides.
- **`demand`:** a purchase shows "another region", "another thing", "old", "a later day" or "ten days or more" only
  when **that is the one reason** it does not count.
- **`regard`:** "3 Hostile and 2 Revered", "`custom` off" and "follow a faction" count when the mark is spent, else
  they show nothing. "Two heroes": neither reaches the mark alone. "`reserve`": the raise to Friendly holds at the end.
- **`haggle`:** "failed yesterday": the day before `day`, by this hero, the way asked, and the try is accepted. "The
  second die decides": the first alone would have gone the other way. "Another hero's failure today" is any way.
- **`ripples`:** "small changes that only add up": more than one change in the entry and none of them enough alone.
  "Would have moved it": the third is neither of the two in the suggestion. "Held at 10 or -10": the hold makes `by` less than `x`, or 0.

**Added by this prereg**, to be met by the builder's cases:

| Line | At least |
|---|---|
| `shelf_days`: two rows of one shelf sold from | 4 |
| `price_again`: a thing sold by the bundle (arrows, bolts, bullets, needles) | 2 |
| `demand`: a counted purchase whose name is spelled another way and gives the same `good` | 2 |
| `haggle`: refused, with all three ways lost today (Q0) | 2 |
| units the null gets wrong: `shelf_days` 20, `price_again` 14, `demand` 16, `round_trip` 12, `regard` 14, `haggle` 24, `ripples` 20, `steps` 26 | |

## What the lane does that the contract does not say

- **F1. The breaks are run inside every run.** The command is run six times: once, then once per word of `G2_BREAK`
  into `control-break-<word>/`, a folder that exists and is empty. Each broken run must hold the same cases, and every
  unit the contract's table says the word spoils, and that was right in the run, must be wrong there. Read as: `restock`,
  looks whose `left` is not the first look's, and offered shops with a price that changes; `demand`, a price that moves,
  every round trip, every raise; `haggle`, refusals for `tries`, `caught` and `failed`, and accepted tries that are not
  Persuasion; `ripples`, a suggestion at any step; `steps`, every value whose `n` is not 0. Else the run is VOID.
- **F2. The files a break does not touch must be the run's, line for line.** The contract promises it. It also shows
  that the command answers one case one way. Else the run is VOID.
- **F3. A counted run with `G2_BREAK` set is VOID.** For a broken dev run by hand, set it and run `dev`: the lane grades it as it is
  and skips the controls.
- **F4. The books are pinned.** `equipment.json` (sha256 `9a9853bc…b699`) and `magic-items.json` (sha256
  `228862c1…4ee7`), the same texts G1 pins. If 3.9 changes either, the run is VOID until I read and pin the change.
- **F5. Cases are held to the contract's promises.** A case that breaks one (a `set` while the shop follows a faction, a
  row of a book item with no price, a `regionMod` outside 0.5 to 2, a sale of a row that is not there) is a wrong unit.

## What the lane cannot see

The prereg's `what_the_lane_cannot_see` has the list. Two matter most: MKT-05 says "wherever it is shown" and the rows
hold four places and the words themselves, so a screen that still shows a bare number is the browser tests' to catch;
and a screen that does not save what these functions answer would not show here.

## After Amendment 1

Written 2026-12-25T02:26+00:00 by EMP-07 (g2-grader-2), from the contract at sha256
`98c4d266d9aaaf43715a6e196e52473bd1865f85473ecdcdd117cbadb8a17615`, before any 3.9 code and before any counted data.
Where this part and the text above differ, this one holds. The prereg's amendment A1 has the pin and the list of changes.

**Followed, and graded now:** Q0 to Q7 as Amendment 1 answers them. Nothing of Q1 to Q3 is left ungraded.

**Refused: S4, a thing used up that is priced whole.** The SRD halves the worth of a consumable other than a Spell Scroll (from my
own knowledge of SRD 5.2.1; the app's data does not hold that table). The data has no mark for dust and beads, as the amendment says:
I read `item-charges.json`, and its `consumables` are the potions alone. That is why the app does not know, and no rule. So a
`price_again` line with one of these is **ungraded**, and a run with one cannot say PASS. Keep them out of the cases: Bead of Force,
Bead of Nourishment, Dust of Disappearance, of Dryness, and of Sneezing and Choking, the six Feather Tokens, Sovereign Glue, Universal
Solvent. To have them graded, the contract would halve them by a list of its own, in a dated amendment.

**Taken as the app's own choice, and not as the SRD's:** S1, S2, S3 and S5. The five quotations of the glossary are word for word.
Two are wider than the SRD: Hostile is there a Disadvantage and not a refusal (only one who is Unwilling has no check), and
selling is there half of what a thing costs, where the contract has half of what was paid, times the region's dial.

**Still open: Q8.** `ripples.jsonl`: a `cut` or a `remove` of a faction that is not there. Amendment 1 answers for `stand` and `both`.
**Ungraded.** No least number needs such a line; keep it out.

**How the new least numbers are read.** Each counts only where the case shows the rule:

| Line | At least | Counted when |
|---|---|---|
| `demand`: a purchase whose day is no whole number | 2 | that is the one reason it does not count; where its day reads as a number (2.5, `"3"`), that number is 0 to 9 days old |
| `shelf_days`: a sale left out that would have shown | 3 kinds | null, part of a day and text, each: with its day read the old way (rounded down and not below 0; 0 for null and text) some dated look has another `left` |
| `ripples`: a value past 10 or below -10 | 2 | past it once made whole, of a faction that is there |
| `ripples`: one faction set twice in one save | 1 | an earlier value is neither the last one nor the standing from before, and the faction has a pull with another |
| `ripples`: a change to a faction that is not there | 1 | in a `stand` or in a `both` |
| `steps`: a text that reads as a number | 1 | and the number would not be 0 |

- `haggle`, refused with all three ways lost: as before, only a line whose `why` is `"caught"` counts. The amendment's own words would also let a line count
  where `"off"`, `"regard"` or `"floor"` comes first; such a line does not show the rule.
- `shelf_days`: "more sales than its count" and "two rows sold from" count only sales whose day is a whole number. `ripples`: "several set
  in one save" counts factions that are there.

**What the lane asks of `record_fields`.** So that the two lists of names cannot agree by both leaving a thing out: it holds `id`, `size`, `standing` and
`stock`; `factionId` when the shop follows a faction at the end; `custom` when custom is off then and no faction is followed; and never `regard`. If
the record keeps one of these under another name, the builder says so by an amendment before the run.

**What the lane still cannot see of Q4:** what is inside a field that is sent. The coin counted, put inside `haggle`, would not show here.

## After Amendment 2

Written 2026-12-25T03:25+00:00 by EMP-10 (g2-grader-3), from the contract at sha256
`910a862694b0cb210be89e47b93107984af5e89f204dd8109569bc2277dc0c94`, before any 3.9 code and before any counted data.
Where this part and the text above differ, this one holds. The prereg's amendment A2 has the pin and the list of changes.

**Followed, and graded now: S4.** The thirteen things are priced at half. I read the book's own text of each: all thirteen are used up, and
halving them is right by the SRD. In gold: a common one 50, an uncommon 200, a rare 2,000, a legendary 100,000, before the shop's
`markup`. A Spell Scroll is not halved. The list "Keep them out of the cases" above is struck: the cases need at least 3 of them.

**Refused: S6, six more things that are used up and are still priced whole.** By the same reading of the same book:

| Id | What its text says | How sure |
|---|---|---|
| `elemental-gem` | broken to use it, and then it "ceases to be magical" | sure: one use, like a feather token |
| `manual-of-golems` | when the golem is made "the book is consumed" | sure: one use |
| `candle-of-invocation` | after burning 4 hours "the candle is destroyed"; one _Gate_ destroys it too | nearly: used in parts, like the glue |
| `necklace-of-fireballs` | its beads are thrown and burst | open: a thing that holds the ones used up |
| `bag-of-beans` | no longer magical when no bean is left | open: the same |
| `deck-of-illusions` | a thrown card is spent when its illusion ends | open: the same |

A `price_again` line with one of these is **ungraded**, and a run with one cannot say PASS: keep them out of the cases. To have them graded, a
dated amendment says of each if it is half or whole, and why. I would halve the first three. A thing with charges that end (Gem of Brightness, Ring of
Three Wishes, Scarab of Protection, the talismans) I take for whole.

**Q9. "No rule reads a key but to tell rows apart."** Two rules do: `price_again` looks up the id after the first dash, and in `shelf_days` the
chance of a magic row is drawn from the whole key. **Graded by:** both rules as they stand. A key may now also be up to 8 characters
with no dash in them, then `-` and the id. The command draws its keys as a count, so a line's truth is the same in every run.

**How the new least numbers are read.** Offered shops only: at least 3 lines with one of the thirteen, however it is found in the book, and
two different rarities among them. One of the thirteen does not count as "a potion or ammunition".

**What the lane still cannot see.** What a new shelf made by the app asks (only `price_again` asks the book's price), that `makeShop` and
`editShelf` draw a key at random, and what `refuse_counter` turns away. For that last one, by the contract's own rules the
dearest price a counter can ask is four times the shelf's price exactly (a row of 2 copper asks 8, at a region of 2, an attitude of -15, an Unfriendly keeper
and the most demand). "More than four times" lets it through; "four times or more" would not.

## After Amendment 3

Written 2026-12-25T04:11+00:00 by EMP-11 (g2-grader-4), from the contract at sha256
`7f70d29d5ec5bedca5d05089c59b27144773e4f9a2c564e6e00117b73689af0c`, after two dev runs that I did not see, and before any counted data.
Where this part and the text above differ, this one holds. The prereg's amendment A3 has the pin and the list of changes.

**Settled: S6 and Q9.** I read the book's own text of the six things.

- Elemental Gem (200 GP), Manual of Golems and Candle of Invocation (20,000 GP each) cost half, before the shop's `markup`. That is right by the SRD.
- Necklace of Fireballs, Bag of Beans (4,000 GP each) and Deck of Illusions (400 GP) cost all of it. The SRD's text does not say which they are, so I take it as
  **this app's own choice**, as the contract calls it. The reason it gives, many uses, does not part them cleanly from what is halved: glue,
  solvent and dust of dryness hold many uses too, and the bag of beans is no longer magical when empty.

**Refused: S7, one more thing that is used up and is priced whole.** `marvelous-pigments`: 1d4 pots, and each painting expends one. That is the same case as
Sovereign Glue, ounce by ounce, which is halved. A `price_again` line with it is **ungraded**, and a run with one cannot say PASS: keep it out of the cases. To
have it graded, a dated amendment says if it is half or whole, and why. I would halve it. The Robe of Useful Items, the Efreeti Bottle and the Chime of
Opening hold many uses, and I grade them whole by the choice above.

**`good` of a name in another script (R188): how I read it.**

- "A letter outside a to z": big letters A to Z are inside. A letter is what Unicode calls one (its categories L). So a curly apostrophe, a star or a digit
  of another script is none, and "Smith’s Tools" keeps the rule it had.
- One such letter keeps the whole name: "Épée du Roi +1" gives "épée du roi +1", with its spaces and its plus sign.
- The rule holds for the `good` of every record, in all four files that have purchases, and not in `demand.jsonl` alone.

**N1. Ungraded: names where the contract's words can be read two ways.** Keep them out of the cases, or say the rule in an amendment:

- No letter of another script, but a mark set on a letter ("é" written as "e" and an accent), a letter number (Ⅳ) or a ringed letter (Ⓐ).
- A letter that is outside a to z only until it is made small (the Kelvin sign, and the Turkish big I with a dot).
- A name in another script with a sign at one end that not every language's own cut takes for a space (U+FEFF, U+0085, U+001C to U+001F).

**A hole that stays.** A name with no letter and no digit of a to z and 0 to 9 ("★", "⚔") still gives an empty `good`, so two such
names are one thing in the market. The contract says so ("every other name keeps the rule it had"), and it is graded so. And "é" as
one sign and as two are two names: the rule does not bring them together.

**Another campaign's sales (R189).** This lane does not see the rule. A line whose record, payload or entry of `bought` has a `campaignId` is a wrong unit, for
the contract says no line of this lane carries one. If the shipped `purchaseEvent()` writes it, say so by an amendment before the run.

**How the new least numbers are read.**

| Line | At least | Counted when |
|---|---|---|
| `price_again`: each of the three that join | 3 kinds | the shop is offered; one line may hold all three. They do not count as "one of the thirteen" |
| `price_again`: one of the three that stay whole | 1 | the shop is offered |
| `demand`: two things named in another script, one of which counts | 1 | the asked thing and both bought ones have such a letter, both were bought in the region zero to nine days ago, and the rule from before would take the two for one thing and ask for another factor. "炎の剣" and "氷の剣" do; "Épée" and "Étui" do not |

**Still open:** Q8 (a `cut` or a `remove` of a faction that is not there), S7 and N1.
