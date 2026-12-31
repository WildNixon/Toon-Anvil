# G1 artifacts: 3.8: an item that is worn does what it says

The builder writes this file before any code, and takes the word DRAFT out of the first line when it is ready to
be read. The grader reads it, then writes the prereg and the lane from it, and pins this file by its sha256. After
the pin, change it only by adding a dated amendment at the end; the grader pins each one again.

Written 2026-12-24T23:39+00:00 by TMP-01 (builder), before any 3.8 code. No counted data existed.

## What is under test

Toon Anvil 3.8 as it ships in this checkout: the modules under `app/` that a browser loads, and the server's own
function for what a player is sent (`tools/table.py`). The command below imports those shipped modules and calls
them on fixed cases; it holds no copy of any rule. Six requirements are sampled, ITEM-01 to ITEM-06 of
`docs/foundry/ROADMAP.md`:

| Requirement | What must hold | File |
|---|---|---|
| ITEM-01 | A worn item (equipped, and attuned when it asks for that) changes ability scores, Armor Class and saving throws as its SRD text says, on the sheet and on the DM's party table. Two of one named item count once | `effects.jsonl` |
| ITEM-02 | A rule the DM gives an item of their own through the effect editor is kept, and then counts like a book item's | `custom.jsonl`, and the rows of `effects.jsonl` with `custom` items |
| ITEM-03 | An item that asks for a class (or a spellcaster, or a species) says so and refuses a hero who is not one | `attune.jsonl` |
| ITEM-04 | A thing with charges counts them down, refuses a use past empty, and gets charges back when the campaign day turns. A potion is drunk from the pack | `charges.jsonl`, `potions.jsonl` |
| ITEM-05 | The DM changes price, count and "kept for friends" on a draft shelf, removes a thing and adds one by name; a player the shop is no friend of is not sent what is kept back | `shelf.jsonl` |
| ITEM-06 | The DM hands one thing to one hero, not a whole hoard | `give.jsonl` |

## The command

From the checkout's top. It needs `node` (22 or later) and `python3`, both on the host already, and nothing else:
no browser, no network, no server, no package. The runner sets `GYM_RUN_DIR` to the run folder; the command
writes every artifact below into that folder and nothing else anywhere in the checkout. It exits 0 when every file
was written, and not 0 otherwise (then the run folder may be part written and `manifest.json` is absent).

    node tools/g1_collect.mjs

The cases are fixed: the command draws nothing at random, and two runs on one commit write the same rows
(`manifest.json` aside, which holds the time).

## The artifacts

One row per file the command leaves in the run folder. The grader reads these files and no other part of the
project, except the rules data under `app/data` to work out the truth.

| File | Format | What it holds |
|---|---|---|
| `manifest.json` | one JSON object | what ran, and how many rows each file has |
| `effects.jsonl` | one JSON object per line | a hero, what they wear, and the numbers the app derives |
| `custom.jsonl` | one JSON object per line | one rule asked of the effect editor's keep step, and what was kept |
| `attune.jsonl` | one JSON object per line | one ask to attune, and the answer |
| `charges.jsonl` | one JSON object per line | one carried thing with charges, taken through a fixed script |
| `potions.jsonl` | one JSON object per line | one potion drunk from one pack |
| `shelf.jsonl` | one JSON object per line | one draft shelf, each edit, and what each reader is sent |
| `give.jsonl` | one JSON object per line | one thing handed to one hero |

Words used in every file. An **ability** is one of `"str"`, `"dex"`, `"con"`, `"int"`, `"wis"`, `"cha"`. A
**scores** object has all six abilities as keys and whole numbers as values. An **item id** is the `id` of an
entry in `app/data/compendium/magic-items.json`; an **equipment id** is the `id` of an entry in
`app/data/compendium/equipment.json`. A **class id** is the `id` of an entry in
`app/data/compendium/classes.json`. `id` is text, unique within its file. Every number is a whole number.

### `manifest.json`

| Field | Type | Meaning |
|---|---|---|
| `contract` | text | `"G1"` |
| `version` | text | the content of the `VERSION` file |
| `break` | text or null | the value of `G1_BREAK` the run was given (see "How to see it fail"), or null. A run whose `break` is not null is broken on purpose and is never a counted run |
| `rows` | object | file name to the number of lines the command wrote in it, for each of the seven `.jsonl` files |
| `started`, `finished` | text | ISO 8601 times, UTC |

### `effects.jsonl` (ITEM-01, ITEM-02)

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"E001"` and so on |
| `hero` | object | `class` (class id), `level` (1 to 20), `species` (text, the species name), `scores` (the scores before any item: every increase the hero has from elsewhere is already in them), `proficiency_bonus` (number), `save_proficiencies` (list of abilities) |
| `armor` | object or null | the body armour worn: `id` (equipment id), `name`, `ac` (the text of the `ac` field in `equipment.json`, such as `"14 + Dex modifier (max 2)"`), `bonus` (0 to 3: a plain magic `+N`). Null: none worn |
| `shield` | object or null | the shield worn: `id` (equipment id), `name`, `bonus` (0 to 3). Null: none |
| `items` | list of objects | every other thing in the pack, in pack order. Each: `id` (an item id, or `"custom:<name>"` for a DM's own item), `name`, `equipped` (true or false), `needs_attunement` (true or false), `attuned` (true or false), `custom` (null, or the list of rules the item carries, in the forms listed under `custom.jsonl`) |
| `derived` | object | what the sheet's engine gives: `scores` (scores), `ac` (number), `saves` (an object, ability to the saving throw bonus), `attuned` (how many things the hero is attuned to), `attunement_limit` (number), `counted` (list of the `id`s in `items` whose rules were counted, each once) and `not_counted` (list of `{ "id", "why" }`, `why` one of `"not equipped"`, `"not attuned"`, `"no effect"`) |
| `party` | object | what the DM's party table gives for the same hero: `ac` (number), `saves` (ability to bonus) |

What the fixtures hold to, so that truth can be worked out from the row and the SRD data alone:

- One class, no subclass, no feat, no fighting style chosen, no condition, no exhaustion, nothing typed over a
  number. The class is never Barbarian or Monk (their Unarmored Defense is not under test). The species gives no
  bonus to a score, to Armor Class or to a save.
- Armour and shield are ones the class is trained in, and the hero has the Strength a heavy armour asks.
- So, by the 2024 rules: a modifier is `floor((score - 10) / 2)`. Armor Class is the armour's own (`ac`, read
  with the hero's Dexterity modifier after items) or, with none, `10 + Dex modifier` or the base a counted item's
  text gives in its place, plus 2 and the shield's
  `bonus` with a shield, plus the armour's `bonus`, plus what each counted item's text gives. A saving throw bonus
  is the ability's modifier after items, plus `proficiency_bonus` when the ability is in `save_proficiencies`, plus
  what each counted item's text gives.
- An item is counted when `equipped` is true and, where `needs_attunement` is true, `attuned` is true too. Two
  entries in `items` with the same `id` are two of one named item: its rules count once if either entry would
  count. A row never has an attuned item that the hero's class could not attune to.
- The app takes the Equipped tick for worn, held, on the person and orbiting the head alike. An item whose text
  asks only that it be on the person or orbit the head (`luck-blade`, `stone-of-good-luck-luckstone`, the Ioun
  Stones) is equipped in every row where it is attuned, so the app's rule and the text never part.
- A `custom` rule means: `ac_bonus` adds `value` to Armor Class (with `needsArmor: false`, also with no armour
  on); `save_bonus` adds `value` to every saving throw; `ability_set` makes the score of `ability` equal to
  `value` when it was lower, and leaves it when it was not.

Only these 25 book items are promised to count, and a row has no other item whose SRD text changes a score, Armor
Class or a saving throw: `cloak-of-protection`, `ring-of-protection`, `ioun-stone-protection`,
`scarab-of-protection`, `bracers-of-defense`, `staff-of-power`, `robe-of-stars`, `luck-blade`,
`stone-of-good-luck-luckstone`, `robe-of-the-archmagi`, `gauntlets-of-ogre-power`, `amulet-of-health`,
`headband-of-intellect`, `belt-of-giant-strength-hill`, `belt-of-giant-strength-frost-or-stone`,
`belt-of-giant-strength-fire`, `belt-of-giant-strength-cloud`, `belt-of-giant-strength-storm`,
`ioun-stone-strength`, `ioun-stone-agility`, `ioun-stone-fortitude`, `ioun-stone-intellect`, `ioun-stone-insight`,
`ioun-stone-leadership`, `belt-of-dwarvenkind`. Rows also hold book items whose text
changes none of the three (a wand, a bag, a rope): for those the numbers must not move.

### `custom.jsonl` (ITEM-02)

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"C001"` and so on |
| `item` | object | the DM's own item before the ask: `name` (text), `needs_attunement` (true or false), `rules` (list, what it carried already) |
| `asked` | list of objects | the rules handed to the editor's keep step. Each has `type` and its fields: `{ "type": "ac_bonus", "value": n, "needsArmor": true or false }`, `{ "type": "save_bonus", "value": n }`, `{ "type": "ability_set", "ability": ability, "value": n }` |
| `accepted` | true or false | whether the editor kept them |
| `problems` | list of text | why not, in the app's words; empty when accepted |
| `kept` | list of objects | the rules on the item after the ask: equal to `asked` when accepted, equal to `item.rules` when not |
| `offered` | list of text | the kinds of rule the editor offers for an item (the same list on every row) |

A rule is to be accepted when its `type` is one of the three above, `value` is a whole number from 1 to 5 for a
bonus and from 1 to 30 for `ability_set`, and `ability` is an ability. The rows hold rules that meet this and rules
that do not (a value of 0, of 40, of 2.5, text for a number, an ability that is not one, a type no item may have).
`offered` must hold `"ac_bonus"`, `"save_bonus"` and `"ability_set"`.

### `attune.jsonl` (ITEM-03)

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"A001"` and so on |
| `hero` | object | `class` (class id), `level` (number), `species` (text) |
| `attuned_before` | list of objects | what the hero is attuned to already: `id` (item id), `name` |
| `limit` | number | how many things this hero may be attuned to (3 in every row) |
| `item` | object | the thing asked for: `id` (item id), `name`, `needs_attunement` (true or false), `note` (the text of `attunementNote` in `magic-items.json`: `""`, `"by a Paladin"`, `"by a Spellcaster"` and so on; null when the item needs no attunement) |
| `answer` | text | `"accepted"` or `"refused"` |
| `reason` | text | `"ok"`, or for a refusal one of `"class"`, `"spellcaster"`, `"species"`, `"limit"`, `"no_attunement"` |
| `says` | text | the words the player is shown; empty when accepted |
| `attuned_after` | true or false | whether the hero is attuned to the thing after the ask |

The truth, as the app builds it. A note that names classes is met by a hero of one of them. `"by a
Spellcaster"` is met by a hero whose class is one of bard, cleric, druid, paladin, ranger, sorcerer, warlock,
wizard (every hero here has one class and no subclass, and a species with no spell of its own). `"by a Dwarf or a
Creature Attuned to a Belt of Dwarvenkind"` is met by a Dwarf, or by a hero with `belt-of-dwarvenkind` in
`attuned_before`. Who may is checked before the limit: a hero who may not, and is also full, is refused for who
they are. A refusal for class, spellcaster or species names in `says` the classes or the species the note names.
`attuned_after` is true exactly when `answer` is `"accepted"`.

### `charges.jsonl` (ITEM-04)

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"W001"` and so on |
| `item` | object | `id` (item id), `name` |
| `max` | number | the charges it has when full, as the app reads its text |
| `regain` | text | what comes back each day, as the app reads its text: dice such as `"1d6+1"`, a number such as `"3"`, or `"all"` |
| `when` | text | `"dawn"` or `"dusk"`, as its text says. Both mean: once each time the campaign day goes up by one |
| `most` | number | the most charges one use may spend (1 when the text sets no higher number) |
| `steps` | list of objects | the script, in order |

Each step: `do` (`"look"`, `"use"` or `"dawn"`), `spend` (number of charges asked for; present for `"use"` only),
`day` (the campaign day after the step), `accepted` (true or false; false only for a refused `"use"`), `roll`
(for `"dawn"`, what the regain came to before the cap; null otherwise) and `left` (the charges after the step).

The script is the same for every thing: `look`; `use` 1; `use` 1; `dawn`; then `use` 1 until none are left; `use`
1 once more (past empty); `dawn`; `use` `most + 1` (more than one use may spend); `dawn` six times; `look`. The
truth: the first `look` shows `max`. An accepted `use` takes `spend` from `left`. A `use` is refused when `spend`
is more than `left` or more than `most`, and then `left` does not move. A `dawn` raises `day` by one and makes
`left` the smaller of `max` and `left + roll`; `roll` lies within what `regain` can give (`"all"`: `left` becomes
`max`). No other step moves `day`. The grader reads `max`, the regain and the hour from the item's own text in
`magic-items.json` and holds the row's `max`, `regain` and `when` to it.

### `potions.jsonl` (ITEM-04)

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"P001"` and so on |
| `potion` | object | `id` (item id), `name` |
| `heals` | text or null | the dice of "HP Regained" in the potion's text, spaces taken out, such as `"2d4+2"`; null for a potion that heals nothing |
| `hp_before`, `hp_after` | object | `current`, `max` (numbers) |
| `pack_before`, `pack_after` | list of objects | the whole pack, in order: `name`, `qty` (number, 1 or more) |
| `roll` | object or null | `expr` (text) and `total` (number): what was rolled. Null when `heals` is null |
| `event` | object | the Story's record of it: `type` (text) and `payload` (object) |

The truth: the potion's entry in the pack has one fewer, and is gone from `pack_after` when it had 1; every other
entry is as it was, in the same order. With `heals`, `roll.expr` is `heals`, `roll.total` lies within what those
dice can give, and `hp_after.current` is the smaller of `hp_before.max` and `hp_before.current + roll.total`.
Without, hit points do not move. `hp.max` never moves. `event.type` is `"item_used"` and `event.payload.item` is
the potion's name.

### `shelf.jsonl` (ITEM-05)

A **shelf** is a list of rows in shelf order. A row: `key` (text, unique on the shelf), `name`, `kind`
(`"weapon"`, `"armor"`, `"gear"` or `"magic"`), `priceCp` (the price written, in copper), `qty` (number) and
`reserve` (true or false: kept for friends).

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"S001"` and so on |
| `shop` | object | `type` (`"general"`, `"smith"`, `"alchemist"`, `"arcane"`), `size` (`"hamlet"`, `"village"`, `"town"`, `"city"`), `seed` (number) |
| `before` | shelf | the draft as it was stocked |
| `hold_back_before` | true or false | whether "keep the dearest back for friends" is ticked on the new draft |
| `ops` | list of objects | each edit, in order, with the shelf after it |
| `after` | shelf | the draft as it is opened |
| `sent` | object | what the server sends of the opened shop: `stranger` (a player, the shop's regard for the party 0), `friend` (a player, regard 2), `dm` (the DM). Each is the list of `key`s sent, in order |

Each op has `op`, its own fields, `accepted` (true or false) and `shelf` (the shelf after it):

| `op` | Fields | What it does when accepted |
|---|---|---|
| `"price"` | `key`, `priceCp` | that row's `priceCp` becomes the number |
| `"count"` | `key`, `qty` | that row's `qty` becomes the number |
| `"reserve"` | `key`, `on` | that row's `reserve` becomes `on` |
| `"remove"` | `key` | that row leaves the shelf |
| `"add"` | `name`, `priceCp`, `qty` | one row is added at the end, with that name as the books spell it, that price and count, `reserve` false, and a `key` no other row has |
| `"hold_back"` | `on` | off: every row's `reserve` becomes false. On: the default below is applied again |

An op is not accepted, and the shelf is as it was, when its `key` is not on the shelf, `priceCp` is not a whole
number of 1 or more, `qty` is not a whole number from 1 to 99, or the `name` is in no book (the rows hold such
ops). Every accepted `"add"` in the rows names a thing the books give a price. A name matches a book when it equals, letter case and outer spaces aside, the `name` of an entry in
`equipment.json` (`weapons`, `armor`, `gear`) or `magic-items.json`.

The default (decision D3: it stays the default, and the DM can untick it): `hold_back_before` is true. On a
shelf of six rows or more, the dearest `max(1, round(rows × 0.15))` rows by `priceCp` have `reserve` true, an
earlier row before a later one at the same price, and the others false; on a shorter shelf none has. Each row's
`ops` holds every kind of op at least once, a `"hold_back"` off, and at least two ops that are not accepted.

The truth of `sent`: `dm` is every `key` of `after`; `friend` is the same; `stranger` is the `key`s of `after`
whose row has `reserve` false. Order is shelf order.

### `give.jsonl` (ITEM-06)

A **pack** is a list of `{ "name", "qty" }` in order. A **purse** is an object, coin (`"cp"`, `"sp"`, `"ep"`,
`"gp"`, `"pp"`) to number.

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"G001"` and so on |
| `hoard_before`, `hoard_after` | object or null | `coins` (list of `{ "unit", "amount" }`), `items` (list of `{ "id", "name" }`), `valuables` (list of `{ "name", "gp" }`). Null when the thing is given by name and comes from no hoard |
| `give` | object | `from` (`"items"`, `"valuables"` or `"name"`), `index` (the place in that list of the hoard, from 0; null for `"name"`), `name` (the thing), `to` (the hero's id) |
| `heroes_before`, `heroes_after` | list of two objects | each `id`, `name`, `pack` (pack), `purse` (purse); the same order in both |
| `event` | object | the Story's record: `type` (text), `characterId` (text), `payload` (object) |

The truth: the hero named in `give.to` has one more pack entry, at the end, with `give.name` and `qty` 1, and is
otherwise as before. The other hero is as before. Both purses are as before. With a hoard, `hoard_after` is
`hoard_before` less the one entry at `give.index` of the list `give.from`, and its coins are as before. `event.type`
is `"item_gained"`, `event.characterId` is `give.to`, `event.payload.items` is a list holding `give.name` alone, and
`event.payload.given` is true.

## What a unit is

A unit is one line: one fixed case, built by the command from a list written in it. Nothing is drawn at random
and no unit depends on another. A second run on the same commit makes the same units again, not new ones, so
runs must not be added together: n is the number of distinct lines of one run.

Two lines are the same unit when they agree on everything but `id` and the app's answers, that is:

| File | Same unit when these agree | At least |
|---|---|---|
| `effects.jsonl` | `hero`, `armor`, `shield`, `items` | 64 |
| `custom.jsonl` | `item`, `asked` | 18 |
| `attune.jsonl` | `hero`, `attuned_before`, `item` | 44 |
| `charges.jsonl` | `item.id` | 24 |
| `potions.jsonl` | `potion.id`, `hp_before`, `pack_before` | 24 |
| `shelf.jsonl` | `shop`, and the `ops` with their `accepted` and `shelf` taken out | 24 |
| `give.jsonl` | `hoard_before`, `give`, `heroes_before` | 24 |

The command writes no two lines that are the same unit; a file that has two is a fault of the command, and the
grader may void the run for it. Inside the least numbers, the run holds at least:

- `effects.jsonl`: 8 rows with no item at all or only items of no effect (the numbers a hero has anyway); 6 with
  two of one named item, both worn; 8 where an item that needs attunement is equipped and not attuned; 6 where
  an item is attuned and not equipped; 8 with no body armour; 6 with a shield; 8 with two or three different
  counted items; 8 where an item sets a score, of which 3 where the hero's score was already as high or higher; 6
  with a `custom` item; and each of the 25 promised items counted in at least one row.
- `attune.jsonl`: 12 refusals with reason `"class"`, 4 with `"spellcaster"`, 1 with `"species"`, 3 with
  `"limit"`, 12 acceptances of an item whose note is not empty, and each of the 23 items of `magic-items.json`
  whose `attunementNote` is not empty asked for at least once by a hero who may and once by one who may not.
- `potions.jsonl`: the four Potions of Healing, each from a stack of 1, of 2 and of 5, each by a hero far from
  full and by a hero one point short of full; and 4 rows of a potion that heals nothing.
- `shelf.jsonl`: every shop type and every settlement size; at least 4 shelves of fewer than six rows.
- `give.jsonl`: 16 from `"items"`, 4 from `"valuables"`, 4 by `"name"`.

## What the builder does not promise

- **The screens.** The command calls the modules a screen calls; it opens no browser. That the pack row, the DM's
  party table, the effect editor, the draft shelf and the Give button draw what these numbers say is checked by the
  project's browser tests, not here. For ITEM-02 in particular this lane sees the editor's keep step and the rules
  counting, not the editor opening.
- **Items outside the list.** Only the 25 items named under `effects.jsonl` are promised to count. Other SRD
  items with a passive rule may or may not; no row has one.
- **What an item does besides the three numbers.** Resistance, speed, senses, advantage, attack and damage are
  not in any artifact.
- **The whole of "spellcaster".** The app takes a hero for one when a class or subclass of theirs casts spells.
  The book also counts a spell from a species or a feat; the rows have no such hero.
- **The d20 when the last charge is spent** (a wand that crumbles on a 1), and casting the spell a wand holds. A
  `use` here only counts charges.
- **Which number a dawn rolls.** It is fixed for one carried thing and one day, and lies within the dice; the
  contract does not say which number.
- **Things whose text about charges is not regular.** They have no row in `charges.jsonl` and no Use on the sheet.
- **The price a thing is added at when the DM types none**, and the price a player pays (regard, region,
  haggling): the 3.7 market, not under test here. An `"add"` in the rows always carries its price and count.
- **A shop that is already open.** Only the draft is edited; an open shop is written once, as before.
- **The server's refusal of a write.** `sent` is the server's function for what a reader is sent, called
  directly; no request goes over a socket.
- **Time and host.** Nothing depends on the clock, the network or the host; only `manifest.json` differs between
  two runs. Field order inside a line is not promised. A line may carry fields this contract does not name; the
  grader ignores them.

## How to see it fail

Set `G1_BREAK` to one of the six words below and run the command. It then breaks one thing on purpose, between
the case and the shipped code or between the shipped code and the file, writes the same files with the same
inputs, and sets `manifest.json`'s `break` to the word. Any other value of `G1_BREAK` that is not empty makes the
command stop with an error and write nothing.

| `G1_BREAK` | Requirement | What is broken | What a lane should see |
|---|---|---|---|
| `effects` | ITEM-01 | every item is taken off before the engine is asked, while `items` still says it is worn | `derived` and `party` numbers of every row with a counted item are the bare hero's |
| `custom` | ITEM-02 | the editor's answer is thrown away: every ask is written as accepted with `kept` equal to `asked`, and `custom` rules are dropped before the engine is asked | bad rules shown as kept; the `custom` rows of `effects.jsonl` unmoved |
| `attune` | ITEM-03 | every ask is written as accepted, whatever the app said | every row that should be refused is wrong |
| `charges` | ITEM-04 | the count is read back from a thing that was never saved after its uses, and a potion's stack is written as it was before | `left` does not fall; a use past empty is accepted; `pack_after` equals `pack_before` |
| `shelf` | ITEM-05 | `sent.stranger` is written as the DM's copy, and every op is written with the shelf from before it | reserved rows reach a stranger; no op changes the shelf |
| `give` | ITEM-06 | the whole hoard is handed over the old way | more than one thing, and the coins, reach the hero |

## Amendments

None yet. Each one: the date and time, who wrote it, whether counted data existed, what changed and why.

### Amendment 1: 2026-12-25T00:19+00:00, TMP-04 (fixer), on the joined 3.8 tree

No counted data existed: `foundry-gym/series/G1.json` has no point. Written after the three parts of 3.8 were
joined (commit `53763da`), where the command ran against the real modules for the first time and stopped at
"3 rows with fewer than six rows, and the contract says 4". It answers `G1-grader-notes.md`. "None yet" above is
from before this amendment. Where this amendment and the text above differ, this one holds.

**What this moves.** `tools/g1_collect.mjs` (cases and checks), this file, and `tests/test_items.py` (the
project's own test, which the lane does not read). `tools/g1_collect.py` and everything under `app/` are as they
were at `53763da`.

**The command.**

- Every module it needs is now in the tree. If one is missing, or the cases hold less than a least number above,
  the command writes nothing and does not exit 0. It never writes a row with an `error` field.
- It checks before it writes: every least number of "What a unit is", and the notes' bars B1 to B5. Checks that
  read the app's answers are skipped in a run broken on purpose.
- Rows now: `effects` 92, `custom` 26, `attune` 58, `charges` 43, `potions` 30, `shelf` 31, `give` 26.
- An item that needs no attunement is never `attuned` in a row. (Before, a few rows said it was.)

**The grader's added bars, all met by the cases:** B1: 50 rows of book items only and 8 with a DM's own item whose
true numbers differ from the bare hero's. B2: 12 asks to keep, 14 to refuse, all six kinds of bad rule. B3: each
Potion of Healing twice at 121 points short, more than any of them can give. B4: 20 shelves opened with a row kept
for friends (a `hold_back` on, or one `reserve` on, after the `hold_back` off). B5: 20 rows from a hoard of two
things or more with coins.

**What the command builds itself.** The app does these steps in a screen's own code, which needs a browser, so the
command puts the records together. A fault in the screen's own step would not show here.

| In the rows | Built by the command | From the shipped code |
|---|---|---|
| Heroes (every file) | the record: class, level, species, scores, purse, hit points now | every number derived: `derive()`; the party's: `partyRow()` |
| Pack entries (every file) | the entry's `id`, and the marks `equipped`, `attuned`, `bonus` and `qty` | the entry: `carry()` in `stock.js` |
| A DM's own item | the bare record: name, text, whether it asks for attunement | its rules: `setItemRules()`; into the pack: `carry()` |
| `attune.jsonl` | on `ok`, the mark `attuned` | `canAttune()`: `answer`, `reason`, `says` |
| `charges.jsonl` | a campaign of an id and a day; a dawn is its day plus one | `dayOf()`, `chargeSpec()`, `chargesNow()`, `spend()` |
| `potions.jsonl` | the pack of three entries, a fixed seed for the dice, and **the Story record `event`**, with the fields `use.js` gives it, filled from what `drink()` answered. The app's Story knows the type | `drink()`, `consumable()` |
| `shelf.jsonl` | the seed; the shop as opened (the draft less its `holdBack` tick, as the desk does); the two readers and the regard 0 or 2. An op's name `hold_back` is the app's `holdBack`; `accepted` is false when the app gives the same shop back, or finds no such name | `makeShop()`, `editShelf()`, `findInCatalog()`, `redact_shop()` |
| `give.jsonl` | both heroes, the campaign's day, and **the Story record `event`**, with the fields `panels.js` gives it. The app's Story knows the type | `rollHoard()`, `giveOne()`, `giveNamed()`, `stampDay()` |

So `event` shows that the name the app answered reaches a record of the right form; it does not show that the screen
writes one. No screen calls `giveNamed()` today: the six rows by `"name"` ask a function no button reaches.

**The questions.**

- **Q1. Set and raised: 19.** Every rise is applied first (each to 20 at most), then an item that sets the score
  makes it that number if it is lower. "Your Strength is 19" states the score, and "without them" is the score
  with everything else on, so the rise is part of what is compared and never lands on top of the 19. Strength 10
  with the stone and the gauntlets: 12, then 19. Strength 18: 20, and the gauntlets do nothing. The same for
  Constitution, Intelligence and a DM's own `ability_set`. Rows hold each of these.
- **Q2. No.** A Shield is not armour for `needsArmor: true`: the rule needs body armour on. (The book parts the
  two in the same way: "no armor and using no Shield".) Two rows hold it; the rule adds nothing in them.
- **Q3. One meaning only.** `counted` holds every item that is worn as it asks and has a rule, also when the rule
  moves nothing in that row (a higher score, Bracers over armour, the Robe over armour, a lower setter).
  `"no effect"` means the app has no rule for the item, and it is said first, so an item with no rule that is
  also not equipped says `"no effect"`. `"not attuned"`: equipped, and one it needs is missing. `"not equipped"`: no
  entry of that name is equipped.
- **Q4. The number of attuned entries.** Each one takes one of the three places, so two attuned entries of one
  named item are 2, though their rules count once.
- **Q5.** A whole number written `2.0` is that number, and is kept; JSON does not part them, and no row
  shows it. An `ac_bonus` with no `needsArmor` is kept as asked and means `needsArmor: true` (one row). An ask with
  no rule in it is kept, and `kept` is then the empty list: it is how the last rule is taken off (one row).
  A `needsArmor` that is neither true nor false is refused; no row has one.
- **Q6. No row has one.** The very entry the hero is attuned to is never asked for: its button ends the
  attunement. A second copy of a named thing the hero is attuned to is a real ask, and the right answer is
  `"refused"`: the 2024 rules let nobody be attuned to two copies of one item. The app does not do this at `53763da`:
  it answers `"accepted"`. That is a defect of the app, reported to the manager. It has no row because `reason` has no
  word for it; when the app refuses it, a further amendment brings the word and the rows. Until then a PASS of
  this lane says nothing about a second copy.
- **Q7. Yes, please check it.** `most` is the highest number of charges the text lets one use spend: the highest
  of "expend N charges", "expend N to M", "up to N", "no more than N" and the numbers of its table of spell
  costs; `max` for "1 or more"; never more than `max`; and 1 when it names no higher number. By that: 7 for
  `staff-of-the-magi`; 6 for `staff-of-power`, `staff-of-the-woodlands`; 5 for `cube-of-force`,
  `ring-of-elemental-command`, `rod-of-resurrection`, `staff-of-frost`, `staff-of-healing`,
  `staff-of-swarming-insects`, `wand-of-binding`; 4 for `dragon-orb`, `staff-of-fire`; 3 for `eyes-of-charming`,
  `pipes-of-the-sewers`, `ring-of-shooting-stars`, `ring-of-the-ram`, `staff-of-striking`, `wand-of-fear`,
  `wand-of-fireballs`, `wand-of-lightning-bolts`, `wand-of-magic-missiles`; 1 for the rest. A line that is only
  held to its own `most` would pass an app that let a use spend anything.
- **Q8. 43, all of them in the rows.** Your 44 less `robe-of-stars`: its text speaks of stars and not of charges,
  and the app gives it no count and no Use. By the book it should have one (6, `1d6`, dusk), so that is a gap in
  the app, reported; no row has `when` `"dusk"`. The seven you name, and the manuals and tomes, have no row.
  `regain` is written as you say, and with `"all"` `roll` is to be ignored.
- **Q9.** The first `look` is on day 1 in every row, a new campaign's first day. Any whole number would do.
- **Q10. As you read it.** The rows that heal nothing hold `elixir-of-health`, `philter-of-love`,
  `potion-of-climbing`, `potion-of-flying`, `potion-of-invisibility` and `potion-of-water-breathing`. No oil and
  no `potion-of-poison`. The potion is in the pack once, by the book's name.
- **Q11. A half is rounded up:** 30 rows keep 5, 70 keep 11. Only that neighbour is right. `on` is true or
  false in every row.
- **Q12. As you hold it.** `Potion of Healing` is the one name in two books; it comes as `"gear"`, and either is
  right. The app also finds a name typed with other marks between its words (`chain-mail`); that is a kindness
  this contract does not promise, and no row has one.
- **Q13. A new entry with `qty` 1, never a raised count,** also when the hero has one already: an entry holds
  whether that one thing is worn, attuned or used. Two rows by name hold it.
- **Q14. As you expect.** `effects` takes a DM's own items off too, so units of ITEM-02 are wrong as well.

### Amendment 2: 2026-12-25T00:46+00:00, TMP-09 (fixer), after the review of 3.8

No counted data existed: `foundry-gym/series/G1.json` has no point. The review found that the command kept some
faults of the app from the grader (R61), and that it typed the two Story records itself (R62). Both are mended here,
on the tree that joins the review's two fix branches onto `cd3b5f4`. Where this amendment and the text above
differ, this one holds.

**1. What the app answers never stops a run (R61).** The command used to count some least numbers in the app's own
answers. With the Cloak of Protection's rule deleted, or with everybody let in to attune, it wrote nothing and
ended with an error, and the run read VOID where it should have failed. Now:

- Every least number is counted over the cases, by what each was built to ask, before any answer is looked at. An
  app that answers wrongly still has every line written. The lines of "What a unit is" that named an answer are
  read so:

  | It said | It is |
  |---|---|
  | `effects.jsonl`: each of the 25 promised items counted in at least one row | worn as it asks (`equipped`, and `attuned` where it needs that) in at least one row |
  | `effects.jsonl`: 8 with two or three different counted items; 8 where an item sets a score, 3 of them as high already | the same, of things worn as they ask; "as high already" is by the item's text and `hero.scores` |
  | `attune.jsonl`: 12 refusals with reason `"class"`, 4 `"spellcaster"`, 1 `"species"`, 3 `"limit"`; 12 acceptances with a note | that many asks where, by the note and the hero, this is the right answer |
  | `shelf.jsonl`: 4 shelves of fewer than six rows | 4 of an arcane dealer in a hamlet, who has four things at most |

  The added bars are met by the cases in the same way: B1 is 32 rows of book items with one of the 25 worn and 4
  with a DM's own item worn, B2 is 12 asks to keep and 14 to refuse, B4 is a shelf whose last word on `reserve` is
  a tick, B5 a hoard asked for. Counted by the text and not by the app, the rows that move the numbers are as many
  as before.
- **When a shipped function throws for one case, or gives nothing, that line is written all the same.** It has one
  more field, `app_error` (text: which function, and what it said). Its cases stand as asked. Where the answer
  would be, a number, a word or a true-or-false is null, a list is empty (each list in `sent` is null instead), and
  a `scores` or `saves` object has its six keys with null. **A line with `app_error` is a wrong unit, whatever else
  it holds.** This takes the place of "it never writes a row with an `error` field" in Amendment 1. A sound run has
  no such line; no line has one today.
- `charges.jsonl` asks for a fixed list of 44 things, written in the command. A thing the app has lost its count
  for is a line with `max` null; its script has no "until none are left", since there is no count to go by.
  Anything else the app counts is asked for too, as before.
- `give.jsonl` asks for 16 things from `"items"` and 4 from `"valuables"` even when the app rolls too few hoards that
  hold one. Such a line has `give.name` null and `app_error`.
- `hero.scores` in `effects.jsonl` is the case's own list of scores and no longer the engine's answer for the bare
  hero. The numbers are the same.
- The command still writes nothing, and does not exit 0, in two cases only: a module or a function it needs is not
  there at all (it cannot put any question to the app, and says which), or its own cases are fewer than the least
  numbers. The second is a fault of the command and never of the app.

**2. The Story's records are the app's (R62).** `event` in `potions.jsonl` is what `itemUsedEvent()` in
`app/core/charges.js` answers, and in `give.jsonl` what `itemGivenEvent()` in `app/modes/dm/loot.js` answers. The
sheet and the DM's desk log what the same two functions answer, so a fault in the type, the hero or the payload now
shows here. The command adds one thing: a `type` the app's Story does not know is written as
`"<type> is unknown to the Story"`. `event` in `potions.jsonl` has one more field, `characterId`, the drinker's id
(`"g1-hero"`). When a drink was refused or nothing was given, nobody would log anything, and `event` is
`{ "type": null, "characterId": null, "payload": {} }`. What stays unmeasured: that the screen calls the function
after the save. The project's browser tests hold that. A potion that heals now also logs a second record, `healed`,
which the sheet builds itself; it is in no artifact.

In `give.jsonl`, `give.name` is the thing at `give.index` of `hoard_before` (or the book's name), and the name in
`event` is the one the app says it gave.

**3. `giveNamed()` has a screen.** The desk's "Give a thing by name" calls it, so the six rows by `"name"` ask what
a button does. Amendment 1's "No screen calls `giveNamed()` today" no longer holds. They look the name up in the
books with the things that have no price, as that button does.

**4. Robe of Stars has its count.** `app/data/compendium/item-charges.json` now holds `robe-of-stars`: `max` 6,
`regain` `"1d6"`, `when` `"dusk"`, `most` 1. This takes the place of the answer to Q8: 44 lines, one of them
`"dusk"`, and Amendment 1's gap is closed. The `id`s after it in `charges.jsonl` move up by one.

**5. Other changes in the app since `cd3b5f4`, as the lane can see them.**

- `item-effects.json` holds 44 items, not 25. Of the 19 new ones, one moves a number this lane reads
  (`thunderous-greatclub`: Strength is 20); the others give resistance, a speed, a skill, Initiative or hit points.
  **No row has any of the 19, and the promise is still for the 25 named above only.** `robe-of-the-archmagi` also
  adds 2 to the spell save DC, which is in no artifact.
- The app now knows from the book which things need attunement when a pack entry does not say. Every entry here says.
- A charge count is kept with its campaign, and put on today when it stands on a day that has not come. The command
  reads and spends as the sheet does, through `recounted()`; no row has such a day.
- Q6 stands as it was: no row asks for a second copy of a thing the hero is attuned to.

**Rows now:** `effects` 92, `custom` 26, `attune` 58, `charges` 44, `potions` 30, `shelf` 31, `give` 26. Against a
run at `cd3b5f4`, five files are the same byte for byte; `charges.jsonl` has the robe's line more and is
otherwise the same but for `id`; `potions.jsonl` differs in `event.characterId` alone.

**What this moves.** In the measure: `tools/g1_collect.mjs`, `tools/g1_collect.py`, this file, and
`tests/test_items.py` (the project's own test, which the lane does not read). From the two fix branches, since
`cd3b5f4`: `app/core/charges.js`, `app/core/items.js`, `app/data/item-effects.json`,
`app/data/compendium/item-charges.json`, `app/homebrew/homebrew-ui.js`, `app/modes/dm/dm.css`,
`app/modes/dm/loot.js`, `app/modes/dm/panels.js`, `app/modes/dm/shops.js`, `app/modes/sheet/sheet.js`,
`app/modes/sheet/use.js`, `app/modes/shop/magic.js`, `app/modes/shop/stock.js`, `app/sim/appgym.js`,
`tools/item_charges.py` and the tests `test_market.py`, `test_use.py`, `test_v36_homebrew.py`. The rules data the
lane pins (`magic-items.json`, `equipment.json`) is untouched.
