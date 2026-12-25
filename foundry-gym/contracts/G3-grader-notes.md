# G3 grader's notes on the contract

Written 2026-12-25T01:47+00:00 by EMP-05 (the lane's independent grader), from
`foundry-gym/contracts/G3-artifacts.md` at sha256 `aa46973c002de6e8d5b2971b390bd356bdd4482c86074757799bb810af8ad67f`,
before any 3.10 code and before any counted data. I did not open the design note or any code of the app, its tools
or its tests. This file holds forms and questions only; no outcome of a run goes here.

I checked every table of the contract against the text of the spells: targets, the 51 materials (price, consumed),
the damage, the saves, the Sorcerer's costs and least levels. They agree. What does not is below.

**Q12 must be answered before the code is written**: as the contract stands, a line of `points.jsonl` cannot be built.

## Where a line is left ungraded

A line of this kind is left out and counted, and a run with one cannot say PASS (it says MARGINAL). There are two
ways out for the builder: keep such lines out of the cases, or answer by a dated amendment, which I then pin and grade.
In Q5 to Q10 the SRD text stands in the app's own data, and the contract's rule gives another answer. I would grade
by the SRD if the contract took it over; I do not grade the app wrong for following its contract, nor right against
the rules. All six are about `settled.jsonl`.

- **Q1. Plant Growth** (`concentration.jsonl`). Its casting time is "Action (Overgrowth) or 8 hours (Enrichment)". By
  the contract's rule it needs no Concentration, since the text does not begin with a number; the 8 hours do need it.
  The line has no field for which one was cast.
- **Q2. A price in a name** (`materials.jsonl`). "A number followed by `GP`": which one, when a name has two different
  ones, or a part of a coin such as `2.5 GP`?
- **Q3. Circle of Death** (`materials.jsonl`). The spell asks for "the powder of a crushed black pearl", and rule 2
  (Dust) refuses an entry named "Powdered black pearl", which is the very thing asked for. Only a pack with such an
  entry is ungraded; "Black Pearl" is graded by the contract.
- **Q4. A yes that comes again** (`turns.jsonl`). The contract says no later question of a script had its yes before.
  After an undo one can: cast, cast (yes), undo, cast, cast with `reuse`. The last question has the same turn key and
  as many names as one agreed to.
- **Q5. Shatter and a Construct.** "A Construct has Disadvantage on the save." The contract's `mode` has only
  Restrained. Ungraded: any line of Shatter with a foe whose `type` holds "construct", ticked or not.
- **Q6. Blight and a Plant.** "A Plant creature automatically fails the save." The contract's `fails` is for `"str"` and
  `"dex"` only. Ungraded: any line of Blight with a foe whose `type` holds "plant", ticked or not.
- **Q7. Petrified.** The condition gives Resistance to all damage. The contract names it among the conditions that fail
  a save, and takes only the monster's own defences. Ungraded: a ticked Petrified foe and an ask with damage. (With
  no damage it is graded, and fails the save.)
- **Q8. Evasion** (`assassin`). A Dexterity save for half: nothing on a success, half on a failure. Ungraded: a ticked
  assassin and such an ask.
- **Q9. A foe that gains from the damage**: Clay Golem (acid), Flesh Golem and Shambling Mound (lightning), Iron Golem
  (fire). They take none and regain that many hit points. The contract has them immune and says no more. Ungraded:
  such a foe, ticked, and that type.
- **Q10. A foe that does not die at 0**: Zombie and Ogre Zombie (Undead Fortitude: a Constitution save to stay at 1),
  Vampire (it turns to mist). The contract writes a `kill`. Ungraded: such a ticked foe when a failed save would bring
  it to 0.
- **Q11. Numbers and gaps in `clean`** (`server.jsonl`). A number written `15.0`, which the contract says no row has; and an
  entry of `damage` with no `type` at all: is that the same as `type` null, or is the entry dropped?

## Questions I answered, and graded by

- **Q12. Two fields named `pact`** (`points.jsonl`). A `"to points"` step has an input `pact` (true or false) and an answer
  `pact` (the Pact Magic slots left), and one JSON object holds a name once. **Graded by:** `pact` is the answer, on every
  step; the input is named **`by_pact`**. Both are in the step, and `by_pact` is part of the "same unit" key. A
  `"to points"` step with no `by_pact` cannot be graded, and the run then says MEASURING. The builder should confirm the
  name by an amendment, or name another one, which I will take.
- **Q13. An undo after two slots on one turn** (`turns.jsonl`). The contract empties the whole list. One slot of that turn
  is still spent, so by the 2024 rule the next slot on it should be questioned too. **Graded by the contract:** the
  sheet's "+1 back" does not say which casting it takes back, the SRD does not speak of it, and nothing is refused.
- **Q14. What the data says of a long casting.** The contract says the sentence "a long casting needs Concentration" is
  not in the repository's data. It is: `glossary.json`, under the Magic action. The rule is right. No change.
- **Q15. Two kinds of damage and a save.** Each kind is halved and rounded down by itself (the contract). The SRD's "half as
  much damage" could also mean half the sum, which differs by 1 when both are odd. **Graded by the contract.**
- **Q16. Advantage for a creature being fought** (Charm Person and five more). Always given, since the DM is asked only in
  a fight that has begun. **Graded by the contract.**
- **Q17. `half` for a spell with no damage** is not looked at in `asks.jsonl`. In `settled.jsonl` it must be true or false.
- **Q18. `words` for one target** begins `1 target`, and the next character is not a letter (so not `1 targets`).
- **Q19. The minutes of a Ritual** stand in `words` as one number: 70 for Find Familiar, not "1 hour and 10 minutes".
- **Q20. A clean ask that is not an object** (text, a list, null): nothing is kept, null.

## What the lane does that the contract does not say

- **F1.** The command's `manifest.json` and the runner's are one path. The lane moves the command's file (the one with a
  `contract` field) to `g3-manifest.json` in the same folder. The command does nothing different.
- **F2.** The seven break switches are run inside every run, each into an empty sub-folder `control-break-<word>/` of the
  run folder, so the command runs eight times. Each broken run must say its word in its manifest, hold the same cases,
  have a wrong unit in **every** file of its requirement (so `ask` must be seen in `asks`, `settled` and `server`), and leave
  the units of the other files judged as they were. Otherwise the run is VOID.
- **F3.** A counted run with `G3_BREAK` set is VOID. For a broken dev run by hand, set it and run `dev`: the lane grades
  the broken run as it is, and skips the controls.
- **F4.** `spells.json`, `classes.json` and `monsters.json` are pinned by sha256. If 3.10 changes one, the run is VOID until
  I have read the change and pinned it.
- **F5.** Inputs are held to the contract's promises, and a line that breaks one is a wrong unit: a cantrip in
  `concentration.jsonl`; a spell not on the class's list; an unprepared Wizard's Ritual; a Ritual of a spell that is none; two
  pack entries with one id; a casting with no slot left; a `sold` where nothing was named; a rakshasa or a half-dragon; a foe
  with Exhaustion; a player with `bo` and `ask` false.
- **F6.** Coverage is counted by what a line truly exercises, worked out from its inputs by the lane's own truth. Where the
  contract's words leave room: "two slots on one turn key", "three" and "a `no`" count lines where the truth asks a
  question; "a cantrip, a Ritual or a free casting between" counts when a slot goes before and after it on the same turn
  key; the refusals of `points.jsonl` count by the step, everything else by the line; the defences, Magic Resistance,
  Restrained and the DM's word count only for a ticked foe in a line that is open; "immune" and the like only when the
  ask has that type.

## Bars the prereg adds to the contract's least numbers

So that each requirement has units that an app which checks nothing gets wrong. The cases must meet them, or the run
says MEASURING.

- **B1.** Units the null gets wrong: `concentration` 20, `rituals` 29, `targets` 51, `materials` 70, `turns` 10, `points` 20,
  `asks` 70, `settled` 30, `server` 21.
- **B2. `materials`:** `has` true for a consumed material that is there, at least 1 (it must still ask); `has` true for one that
  is not consumed and is missing, at least 1; a price read from the name, at least 2; a `sold` after which another entry
  serves, at least 1.
- **B3. `turns`:** `reuse` true on a cast where something is asked, at least 2.
- **B4. `asks`:** each cantrip at two hero levels with different numbers of dice.
- **B5. `settled`, by the dice dealt:** a foe that rolled and failed, in 5 lines; that rolled and saved, in 5; that rolled, saved
  and takes half, in 3; two different faces under Disadvantage, in 2; a foe brought to 0, in 3. The command deals its dice
  by a fixed sequence, so its cases can be chosen to show these.
- **B6.** All seven requirements must hold on every unit, P0 and P1 alike, as in lane G1.

## What the lane cannot see

The screens and the wire; spells the contract does not name; what a spell does after its first save; whether a d20 is
fair, and that a 1 or a 20 is no more than its number, unless a line happens to roll one; Legendary Resistance; an
unprepared Wizard's Ritual; the cases of Q1 to Q10; and that the command calls the shipped modules and holds no copy of a
rule, which is a reviewer's to check.

## Second round: the contract's Amendment 1

Written 2026-12-25T02:26+00:00 by EMP-08 (the lane's independent grader, second round), from the contract at sha256
`76cb4199114c9a07b42e8d62bb88d1fccd65af3cb21a18b2dfdaf7048386a96c`, before any 3.10 code and before any run.
Where this section and the text above differ, this one holds. I read each answer against `spells.json`, `conditions.json`,
`glossary.json` and the traits in `monsters.json`.

**Taken, and graded now:** Q1 to Q12. No line of them is left ungraded any more. Q12 is stricter: a `"to points"` step with no
`by_pact`, or another step that has it, is a wrong unit. Q13 and Q15 to Q20 stand as I had them.

**Not taken: two traits left to the DM.** A line of this kind is left ungraded, so the run can say MARGINAL at most. No least
number needs one. The way out is to keep these foes out of the cases, or to take the rule over by an amendment.

- **Q21. A Hobgoblin Captain in its own aura.** "The hobgoblin and its allies have Advantage on attack rolls and saving throws,
  provided the hobgoblin doesn't have the Incapacitated condition." Who else stands in the aura is the DM's to say; the captain
  always does. Its own `mode` has Advantage by the SRD, and rule 6 gives none. Ungraded: an open line with a captain that is
  not Incapacitated (by itself or through Paralyzed, Petrified, Stunned or Unconscious).
- **Q22. A Bloodied Berserker.** "While Bloodied, the berserker has Advantage on attack rolls and saving throws." Bloodied is half
  the hit points or fewer, and the line now has `hp` and `hp_max`. Ungraded: an open line with a berserker whose `hp` x 2 is
  `hp_max` or less.

Both hold for a foe that is not ticked too, since its `mode` is given. When another cause already gives Advantage, the
line is graded.

**How I read three places.**

- `healed` is the damage dealt, not cut to what fits under `hp_max`: a golem at 250 of 252 that takes 28 fire has `healed` 28
  and `hp_after` 252.
- "3 with Evasion, a save and a failure among them and one kept from it by a condition" is three lines in all.
- `Shatter` and a Construct with Magic Resistance does not count toward "2 with both", nor a Plant and Blight toward "5 that
  fail by a condition", nor a golem that regains toward "4 immune": those numbers were set before these rules.

**B7. Least numbers this prereg adds**, one line of each, for the rules the amendment gives no number for. The cases must meet
them, or the run says MEASURING.

- `concentration`: Plant Growth with a spell held.
- `materials`: a powder that fits for Circle of Death; a price read from a name that has part of a coin, or two prices.
- `turns`: a yes given before that is not asked for again (an undo between, and `reuse`).
- `settled`: a zombie that fails its save (3 that only save would pass an app that never lets one fall); a foe that regains and ends
  under its most.
- `server`: a `clean` ask with a number written `15.0`; one with a damage entry that has no `type`. The point must stand in
  the file: JavaScript writes 15.0 as `15`, and such a line is another case.

**A price in exact decimals.** Rule 4 is worked out exactly. In floating point `1.005 x 100 + 0.5` rounds down to 100 where the rule
gives 101. No price in the books has a tenth of a copper; keep such names out of the cases.

**Still not seen by the lane:** Q21 and Q22; whether the DM does what `leaves` names; and the sentence "one spell slot a turn", which
no data file holds: I know it as the contract gives it, and did not read the document.

## Third round: the contract's Amendment 2

Written 2026-12-25T04:14+00:00 by EMP-12 (the lane's independent grader, third round), from the contract at sha256
`0562e2cf3795e2bce1d827a6f25b655ae2efcea3eaaecf9864c6cea70c709249`, before any 3.10 code and before any run. Where this
section and the text above differ, this one holds. I read each rule against `spells.json`, `glossary.json` and the traits, sizes and
immunities in `monsters.json`.

**Taken, and graded now:** Q21, Q22, `passes`, the three spells, `record_fight`, the open call and `answer`. A line with a
captain or a berserker is no longer left ungraded.

**Not taken: Q23. Four spells whose words bend the save, and which the contract does not name.** It says `passes` is false for every
other spell, and it does not say which spells an ask of `settled.jsonl` may be of. By the SRD that is wrong for these:

- **Enthrall**: "Any creature you or your companions are fighting automatically succeeds on this save."
- **Animal Messenger**: a target whose Challenge Rating is not 0 "automatically succeeds".
- **Geas**: "The target automatically succeeds if it can't understand your command."
- **Scrying**: the save has a modifier for what the caster knows and holds.

An open line with an ask of one of them is left ungraded, so the run can say MARGINAL at most. No least number needs one. The way
out is to keep them out of the cases, or to name them in an amendment.

**How I read six places.** The builder can say otherwise by an amendment before the run.

- **R1.** "Over and above every number above": a foe that shows one of the new rules (an ask of the three spells, Advantage by the aura or the
  frenzy) does not count toward the older lines: Magic Resistance, a condition that fails the save, Restrained, both, no damage, a foe with
  no monster, the DM's word, two or more ticked, not ticked. A `read` with a call does not count toward the 6 older `read`.
- **R2.** "For ticked foes with no `said`: ... 2 of these three spells with a foe with no monster" cannot be: a ticked foe with no monster
  always has `said`. I count any such foe in an open line, ticked or not.
- **R3.** `record_fight` is an input, so it is part of the same unit, though the table does not name it.
- **R4.** The 2 lines with `record_fight` `"none"` and the 2 with `"other"` must be shut by that alone (begun, and not answered). A
  line shut by two causes shows neither.
- **R5.** "No line has a foe with Undead Fortitude that has either": a zombie that has Advantage by the aura is a wrong unit. A zombie beside a
  captain with `in_aura` false is graded as any other foe.
- **R6.** A line shows a reason for Advantage only when it is the foe's only one: Charm Person on a captain, or Ensnaring Strike on a
  Large foe with Magic Resistance, is graded and does not count. Numbers count lines, not foes: two golems in one line are 1.

**B8. Least numbers this prereg adds**, one line of each: a foe with two reasons for Advantage and one for Disadvantage (`"normal"`); a foe in the
aura of a captain that is not ticked; "Aura of Authority" in `leaves` after another name, so that "last" is seen.

**A promise that is broken is a wrong unit**, as in F5: an ask of the three spells with another save or with damage; `same_fight` that does not
agree with `record_fight`; no `in_aura`; a zombie as in R5.

## Fourth round: the contract's Amendment 3

Written 2026-12-25T05:41+00:00 by EMP-14 (the lane's independent grader, fourth round), from the contract at sha256
`e53354c670b5d7e90929467d9480157d57233f99976cebd4b82015b8ce63e866`, before any 3.10 code and before any run. Where this
section and the text above differ, this one holds. I read `spells.json`, the traits in `monsters.json` and `glossary.json` once more
for whatever bends the first save of a spell.

**Taken: Q23.** No line of `settled.jsonl` has an ask of Enthrall, Animal Messenger, Geas or Scrying. A line that has one breaks a promise and is
a **wrong unit**, open or not; it is no longer left ungraded. R1 to R6 and B8 are promises of the cases now. A line that is shut by two causes is
still graded, and counts for neither.

**Not taken: Q24. A shadow in a spell's own sunlight.** Sunlight Weakness: "While in sunlight, the shadow has Disadvantage on D20 Tests." Sunburst: "Brilliant
sunlight flashes in a 60-foot-radius Sphere"; Sunbeam: "This light is sunlight." By the SRD the shadow's save has Disadvantage, and the contract's `mode`
gives none. An open line with an ask of `sunbeam` or `sunburst` and a foe with that trait, ticked or not, is left ungraded, so the run can say
MARGINAL at most. No least number needs one. The three rounds before did not see it. The way out:

- keep a shadow out of the cases of those two spells; or
- an amendment: Disadvantage also when `ask.spellId` is `sunbeam` or `sunburst` and the foe has a trait named `Sunlight Weakness`.

For every other spell the light at the table is the DM's to know. `leaves` does not name the trait, and the lane does not ask for it.

**No bar moved**, and no least number.
