# G4 artifacts: 3.11: the DM makes a thing, keeps it out of sight, and says what it is

The builder writes this file before any code. The grader reads it, then writes the prereg and the lane from it,
and pins this file by its sha256. After the pin, change it only by adding a dated amendment at the end; the grader
pins each one again.

Written 2026-12-25T01:31+00:00 by TMP-13 (builder), before any 3.11 code. No counted data existed. The design is
`docs/foundry/research/3.11-design.md`; nothing in it is needed to grade a line.

## What is under test

Toon Anvil 3.11 as it ships in this checkout: the modules under `app/` that a browser loads, and the server
(`serve.py`, `tools/table.py`). Three requirements of `docs/foundry/ROADMAP.md`:

| Requirement | What must hold | File |
|---|---|---|
| FORGE-01 | A made item is a base, one or two properties and a quirk, priced by the rarity they add up to. Worn, it does what it says | `made.jsonl`, `rolls.jsonl`, `worn.jsonl` |
| FORGE-02 | Made items wait in the DM's drawer, to be changed, opened in a shop, handed to one hero, or thrown away. The server sends them to no player, by any route | `moves.jsonl`, `hands.jsonl`, `shelf.jsonl`, `routes.jsonl` |
| FORGE-03 | A thing handed over can keep its words back until the DM says what it is | `veil.jsonl`, `said.jsonl`, `kept.jsonl` |

## The command

From the checkout's top. It needs `node` (22 or later) and `python3`, both on the host already, and nothing else: no
browser, no network beyond this computer's own address, no package. `GYM_RUN_DIR` names the run folder, which exists
and is empty. The command writes every artifact below into that folder and nothing else anywhere in the checkout.

    node tools/g4_collect.mjs

It starts `tools/g4_collect.py` itself for `routes.jsonl` and `kept.jsonl`, and for the `stranger` list of
`shelf.jsonl`: those answers are the server's. The python part runs the shipped server on a free port of
`127.0.0.1` with a throwaway data folder outside the checkout, asks it over HTTP, and removes the folder.

- **Every answer comes from the shipped modules.** The command holds the cases and no rule: no price, no rarity, no
  list of allowed keys. A Story record is what a shipped builder function answered.
- **What the app answers never stops a run.** When a shipped function throws for one case, or gives nothing where
  this contract says it gives something, the line is written all the same, with `app_error` (text: which function,
  and what it said). Its cases stand as asked; each answer is null. **A line with `app_error` is a wrong unit,
  whatever else it holds.** A sound run has none. A null answer that this contract allows (a refused hand-over has
  no `entry`) is no error.
- **The least numbers count what each case was built to ask,** before any answer is looked at. An app that answers
  wrongly still has every line written.
- It exits 0 when every file was written. It writes nothing and does not exit 0 in two cases only: a module or
  function it needs is not there at all (it says which), or its own cases are fewer than the least numbers.

The cases are fixed: nothing is drawn at random, and two runs on one commit write the same rows, `manifest.json` and
the `raw` field of `routes.jsonl` aside (server answers hold times).

## Words used in every file

`id` is text, unique in its file. Money is in **copper**, a whole number. A field that this contract gives an object
and that is absent from the line means the app did not set it; where a rule says **absent**, null is wrong too. A
line may hold fields this contract does not name at its top level; the grader ignores them. Inside `item`, `thing`,
`entry` and `record` a field not named here is wrong, except where a rule says otherwise.

`slug(text)` is: lower case; every run of characters other than `a` to `z` and `0` to `9` becomes one `-`; one
leading and one trailing `-` are removed. Null gives `""`. **Trimmed** means spaces, tabs and line ends taken from
both ends. **Tidied** means trimmed, and each inner run of them made one space. Every text a case holds is plain ASCII
printed characters, spaces, tabs and line ends, so a length is the same however it is counted.

### The bases

| Fits | Bases | Book fields taken |
|---|---|---|
| `weapon` | every entry of `weapons` in `app/data/compendium/equipment.json` (38), by its `id` | `kind` (`"weapon"`), `category`, `weight`, `damage`, `properties`, `mastery` |
| `armor` | every entry of `armor` there whose `id` is not `shield` (12) | `kind` (`"armor"`), `category`, `weight`, `ac` |
| `shield` | the entry of `armor` with the id `shield` (1) | as `armor` |
| `worn` | `ring` "Ring", `cloak` "Cloak", `amulet` "Amulet", `boots` "Boots", `gloves` "Gloves", `belt` "Belt", `circlet` "Circlet", `bracers` "Bracers" (8) | none: `kind` is `"magic"`, and there is no `category`, `weight`, `damage`, `properties`, `mastery` or `ac` |

A base's price is its `costCp` in `equipment.json`, and 0 for a worn one.

### The properties

`bonus` is a plain `+N` (of a weapon: to hit and to damage; of armour or a shield: to Armor Class). `asks` says
whether it needs attunement. No property is from a published setting: names and words were written for this app.

| id | family | fits | points | asks | bonus | rules (`effects`) | front | back |
|---|---|---|---|---|---|---|---|---|
| `edge-1` | edge | weapon | 2 | no | 1 | | Truehoned | the True Hone |
| `edge-2` | edge | weapon | 4 | no | 2 | | Starhoned | the Star Hone |
| `edge-3` | edge | weapon | 8 | no | 3 | | Dawnhoned | the Dawn Hone |
| `plate-1` | plate | armor | 4 | no | 1 | | Oakbound | the Oak |
| `plate-2` | plate | armor | 8 | no | 2 | | Stonebound | the Stone |
| `plate-3` | plate | armor | 16 | no | 3 | | Hillbound | the Hill |
| `boss-1` | boss | shield | 2 | no | 1 | | Steadfast | the Steady Hand |
| `boss-2` | boss | shield | 4 | no | 2 | | Unbudging | the Rooted Foot |
| `boss-3` | boss | shield | 8 | no | 3 | | Gatebarred | the Barred Gate |
| `ward-1` | ward | worn | 2 | yes | | `{"type":"ac_bonus","value":1,"needsArmor":false}` | Watchful | the Near Miss |
| `ward-2` | ward | worn | 8 | yes | | `{"type":"ac_bonus","value":2,"needsArmor":false}` | Wakeful | the Wide Miss |
| `steady-1` | steady | worn | 2 | yes | | `{"type":"save_bonus","value":1}` | Steady | the Even Breath |
| `steady-2` | steady | worn | 8 | yes | | `{"type":"save_bonus","value":2}` | Unshaken | the Still Heart |
| `might-19` | might | worn | 2 | yes | | `{"type":"ability_set","ability":"str","value":19}` | Oxstrong | the Ox |
| `might-21` | might | worn | 4 | yes | | `{"type":"ability_set","ability":"str","value":21}` | Bearstrong | the Bear |
| `might-23` | might | worn | 8 | yes | | `{"type":"ability_set","ability":"str","value":23}` | Whalestrong | the Whale |
| `hale-19` | hale | worn | 4 | yes | | `{"type":"ability_set","ability":"con","value":19}` | Deeprooted | the Old Root |
| `wit-19` | wit | worn | 2 | yes | | `{"type":"ability_set","ability":"int","value":19}` | Quickwitted | the Long Thought |
| `proof` | proof | armor, shield, worn | 4 | yes | | `{"type":"resistance","types":[TYPE]}` | `<Type>proof` | `<Type> Kept Out` |
| `climb` | climb | worn | 2 | yes | | `{"type":"speed_grant","mode":"climb","value":"equal"}` | Geckofoot | the Gecko |
| `swim` | swim | worn | 2 | no | | `{"type":"speed_grant","mode":"swim","value":40}` | Otterquick | the Otter |
| `hush` | hush | worn | 2 | no | | `{"type":"advantage_rule","mode":"advantage","on":"Dexterity (Stealth) checks"}` | Hushed | the Soft Step |
| `hawk` | hawk | worn | 2 | no | | `{"type":"advantage_rule","mode":"advantage","on":"Wisdom (Perception) checks that rely on sight"}` | Hawkeyed | the Hawk |
| `quick` | quick | weapon, shield | 2 | yes | | `{"type":"advantage_rule","mode":"advantage","on":"Initiative rolls"}` | Ready | the First Word |
| `glow` | glow | all four | 1 | no | | none | Lamplit | the Low Lamp |
| `clean` | clean | all four | 1 | no | | none | Spotless | the Clean Hearth |
| `north` | north | all four | 1 | no | | none | Homeward | the Way Home |

`TYPE` is the type the recipe gives `proof`, one of `acid`, `cold`, `fire`, `force`, `lightning`, `necrotic`,
`poison`, `psychic`, `radiant`, `thunder` (the ten of the SRD's Ring of Resistance). `<Type>` is it with a capital
first letter. A `type` on any other property is ignored.

What each one **says** (`<N>` is its `bonus`, or the `value` of its rule):

| Property | Says |
|---|---|
| `edge-*` | `You have a +<N> bonus to attack rolls and damage rolls made with this magic weapon.` |
| `plate-*` | `You have a +<N> bonus to Armor Class while wearing this armor.` |
| `boss-*` | `While holding this Shield, you have a +<N> bonus to Armor Class, in addition to the Shield's normal bonus to AC.` |
| `ward-*` | `You gain a +<N> bonus to Armor Class while you wear this.` |
| `steady-*` | `You gain a +<N> bonus to saving throws while you wear this.` |
| `might-*` | `Your Strength is <N> while you wear this. It has no effect on you if your Strength is <N> or higher without it.` |
| `hale-19`, `wit-19` | the same with `Constitution` or `Intelligence` in both places |
| `proof` | `You have Resistance to <Type> damage while you wear or hold this.` |
| `climb` | `You have a Climb Speed equal to your Speed while you wear this.` |
| `swim` | `You have a Swim Speed of 40 feet while you wear this.` |
| `hush` | `You have Advantage on Dexterity (Stealth) checks while you wear this.` |
| `hawk` | `You have Advantage on Wisdom (Perception) checks that rely on sight while you wear this.` |
| `quick` | `You have Advantage on Initiative rolls while you hold this.` |
| `glow` | `At your word it sheds Dim Light in a 10-foot radius, until you tell it to stop.` |
| `clean` | `It never rusts, stains or tears, and its scratches are gone by morning.` |
| `north` | `While you hold or wear it you always know which way is north.` |

### The quirks

A quirk is words. It has no points, no rule and no price.

| id | Words |
|---|---|
| `hums` | `It hums one low note when a door opens nearby.` |
| `cold` | `It is always a little colder than the room.` |
| `bread` | `It smells of new bread when it rains.` |
| `heavy` | `It feels heavier in the hand of someone who is lying.` |
| `cats` | `Cats follow whoever carries it, and will not say why.` |
| `letters` | `A row of tiny letters runs along it. Nobody has read the last one.` |
| `left` | `It will not lie flat unless it points left.` |
| `tune` | `Its owner wakes with a tune in mind that they have never heard.` |
| `candle` | `Candles lean toward it.` |
| `salt` | `A few grains of salt fall from it at sunset.` |
| `names` | `It answers to a name, and has not told anybody which.` |
| `sneeze` | `It makes its owner sneeze once, just before good news.` |
| `moths` | `Moths settle on it and are not harmed.` |
| `echo` | `Words spoken close to it come back a moment later, politer.` |
| `knot` | `Any string kept beside it is knotted by morning.` |
| `warm` | `It grows warm when someone nearby is homesick.` |

### A recipe, and the thing it makes

A **recipe**: `base` (a base's id), `properties` (a list of `{ "id" }`, with `"type"` for `proof`), `quirk`
(`{ "id" }`, or `{ "words" }` for the DM's own), and `name` (text, or absent).

**Points** are the sum of the properties' points. **Rarity** by points: 1 `"Common"`; 2 to 3 `"Uncommon"`; 4 to 7
`"Rare"`; 8 to 15 `"Very Rare"`; 16 or more `"Legendary"`. Never an artifact.

**Price** (`costCp`) is the rarity's value plus the base's price, with no rounding. The values, from the SRD table
"Magic Item Rarities and Values", in copper: Common 10000, Uncommon 40000, Rare 400000, Very Rare 4000000,
Legendary 20000000. No base is a thing that is used up, so nothing is halved. A Truehoned Longsword is
40000 + 1500 = 41500.

**What is wrong with a recipe.** Each code is given at most once, in this order; every one that holds is given:

| Code | Holds when |
|---|---|
| `base` | `base` is the id of no base |
| `none` | `properties` is not a list, or is empty |
| `many` | `properties` has more than two entries |
| `unknown` | an entry's `id` is the id of no property |
| `fit` | the base is known, and a known property does not fit it |
| `twice` | two known properties are of one family |
| `type` | a `proof` has no `type`, or one that is not of the ten |
| `quirk` | `quirk` is absent or null; or it has an `id` that is no quirk's; or it has no `id` and its `words`, trimmed, are not 1 to 200 characters long, or are not text |
| `name` | `name` is present, not null, tidied not empty, and then: longer than 80 characters, or its slug is empty |
| `taken` | the slug of the name the thing would have (below) equals the slug of the `name` of an entry in `equipment.json` (`weapons`, `armor`, `gear`) or `magic-items.json`. Not looked at when `name` holds, or when the recipe gives no name of its own |

A `quirk` with both fields is taken by its `id`. `quirk.words` is kept trimmed.

**The thing** (`item`), when no code holds:

| Field | Value |
|---|---|
| `name` | the recipe's name, tidied, when that is not empty. Else, with one property, `<front> <base name>`; with two, `<front of the first> <base name> of <back of the second>`, in the recipe's order. The base name is as the book, or the table of bases, spells it |
| `kind`, `category`, `weight`, `damage`, `properties`, `mastery`, `ac` | the base's, copied; absent where the base has none |
| `base` | the base's name (also for a worn thing) |
| `bonus` | the property's `bonus`; absent when neither has one |
| `rarity`, `costCp` | above |
| `attunement` | true when any of its properties asks, else false |
| `magical`, `made` | true, true |
| `effects` | the rules of its properties, in the recipe's order; absent when there is none |
| `text` | what each property says, in the recipe's order, then `_Quirk._ ` and the quirk's words; the pieces joined by two line ends (`\n\n`) |

## `manifest.json`

One object: `contract` (`"G4"`), `version` (the content of `VERSION`), `break` (the value of `G4_BREAK`, or null: a
run whose `break` is not null is never a counted run), `rows` (file name to number of lines, for the ten `.jsonl`
files), `started`, `finished` (ISO 8601, UTC). The runner has a `manifest.json` of its own at this path: the lane
moves this one aside first, as lane G1 does.

## FORGE-01

### `made.jsonl`

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"M001"` and so on |
| `recipe` | object | as asked |
| `problems` | list of text | the codes the app gives, in its order |
| `item` | object or null | the thing; null when there is any problem |

From `makeItem(recipe, books)` in `app/modes/shop/making.js`. The truth is the section above, word for word.

### `rolls.jsonl`

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"R001"` and so on |
| `asked` | object | `seed` (number), `fits` (`"weapon"`, `"armor"`, `"shield"`, `"worn"` or null: any), `rarity` (one of the five, or null: any) |
| `recipe`, `again` | object or null | what `rollRecipe()` gives for that, asked twice |

The truth: `again` equals `recipe`. `recipe` is null exactly when no recipe can have what is asked: `fits` `"weapon"`
or `"shield"` with `"Legendary"` (their most is 10 and 12 points). Otherwise it is a recipe with no problem, whose base has
the `fits` asked, whose rarity is the one asked, whose quirk is given by an `id`, and which has no `name`. Which
one of the many it is, is not promised.

### `worn.jsonl`

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"N001"` and so on |
| `hero` | object | `level` (1 to 20), `scores` (the six abilities `str`, `dex`, `con`, `int`, `wis`, `cha` to a number). Always a Fighter and a Human, with nothing else that changes a number below |
| `armor` | text or null | the id in `equipment.json` of plain body armour worn; null for none |
| `made` | list of objects | the made things in the pack: `recipe`, `equipped`, `attuned` |
| `derived` | object | the sheet's engine: `scores`, `ac`, `saves` (ability to bonus), `resistances` (list, order not promised), `speeds` (`climb`, `swim`: a number, or null for none), `attack` (`{ "to_hit", "damage_bonus" }` of the made weapon, null when none is equipped) |

Each made thing enters the pack as `handTo` of `app/modes/dm/drawer.js` puts it there (see `hands.jsonl`), and then
`equipped` and `attuned` are set as asked. `derived` is what `derive()` in `app/core/derive.js` answers.

The truth, by the 2024 rules. A thing with `attunement` counts when `equipped` and `attuned` are both true; one
without when `equipped` is true. One that does not count gives nothing of its own: not its rules and not its
`bonus`; a weapon or armour is still that weapon or armour.

- A score set to a value becomes that value when it was lower, and else stays. The modifier is
  `floor((score - 10) / 2)`, after that. The Proficiency Bonus is `2 + floor((level - 1) / 4)`.
- Armor Class: the worn body armour's `ac` text read with the Dexterity modifier (`11 + Dex modifier`,
  `14 + Dex modifier (max 2)`, `16`), or `10 + Dex modifier` with none; +2 with a shield; plus the `bonus` of made
  armour and of a made shield, and every `ac_bonus`, that count.
- A saving throw: the modifier, plus the Proficiency Bonus for `str` and `con`, plus every `save_bonus` that counts.
- `resistances`: the types of every `proof` that counts, each once. `speeds.climb`: 30 with `climb` that counts.
  `speeds.swim`: 40 with `swim` that counts.
- The attack: the ability is `dex` when the weapon's `properties` say `Ammunition`; else the better of `str` and
  `dex` when they say `Finesse`; else `str`. `to_hit` is the modifier, the Proficiency Bonus and the `bonus` that
  counts; `damage_bonus` is the modifier and that `bonus`.

No row has a Dart, two weapons, two suits of armour, two things of one name, or a hero without the Strength a heavy
armour asks.

**At least:** `made` 64 lines, of which 36 with no code by the rules and 26 with one or more; every property and
every quirk in a sound recipe; every code in two lines or more; 4 lines with two codes or more; each of the four
kinds of base in 6 sound recipes; 16 sound recipes with two properties; 6 where the two cross into a rarity neither
has alone; every rarity in 3; 4 with a name of the DM's and 4 with a quirk in the DM's words. `rolls` 24 lines: 3
that have no answer, each `fits` in 3, each rarity in 2. `worn` 36 lines: 6 with a thing that needs attunement
equipped and not attuned (one of them a weapon with a `bonus`), 4 attuned and not equipped, 8 with a made weapon, 4
with made armour, 4 with a made shield, 4 with two made things, 3 where a set score was as high already.

## FORGE-02

### The drawer's record

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `mk-` and 16 characters of `0` to `9`, `a` to `f`. Never made of a name |
| `campaignId` | text or null | the campaign it was made in |
| `state` | text | `"waiting"`, `"given"`, `"shelf"`, `"veiled"` or `"known"` |
| `thing` | object | the thing: `item` above, or a book's own as a pack holds it, less `id`, `qty`, `equipped`, `attuned`, `charges`, `note` and `veil` |
| `made` | object or null | the recipe; null for a thing that was not made here |
| `to` | text or null | the hero it went to |
| `shopId` | text or null | the shop it was opened in |
| `cover` | object or null | `name`, `text` (text; `""` for none): what the players are told while it is veiled |
| `veil` | text or null | the token the hero's pack holds in place of the truth: `u-` and 16 characters of `0` to `9`, `a` to `f` |
| `day` | number or null | the campaign day of the last move that has one |
| `createdAt` | text | set by the case; no move changes it |

`updatedAt` may be there; it is ignored.

### `moves.jsonl`

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"V001"` and so on |
| `before` | record | the record to start from |
| `steps` | list of objects | each `op` (object), `ok` (true or false), `why` (text; `"ok"` when it was done), `record` (the record after it, null once thrown away) |

Each step is `moveDrawer(record, op, books)` in `app/modes/dm/drawer.js` on the record the step before left. The
truth: the first check that fails, from left to right, is `why`, `ok` is false and the record is as it was. When none
fails the record changes only as said. `day` in an op is kept when it is a whole number, else null is kept.

| `op.op` | Fields | Checks, in order | Then |
|---|---|---|---|
| `"change"` | `recipe` | `state`: it is `waiting`. `not made`: `made` is not null. `problems`: the recipe has no code | `thing` is what the recipe makes, `made` the recipe |
| `"give"` | `to`, `day` | `state`: `waiting`. `hero`: `to` is text and not empty | `state` `given`; `to`, `day` |
| `"veil"` | `to`, `cover`, `veil`, `day` | `state`: `waiting`. `hero`. `cover`: the cover has no code (see FORGE-03). `token`: `veil` has the form above | `state` `veiled`; `to`, `cover` (as FORGE-03 tidies it), `veil`, `day` |
| `"shelf"` | `shopId`, `day` | `state`: `waiting`. `shop`: `shopId` is text and not empty | `state` `shelf`; `shopId`, `day` |
| `"known"` | `said`, `day` | `state`: `veiled` or `known`. `nobody`: `said` is a whole number of 1 or more | `state` `known`; `day`. `to`, `cover` and `veil` stay |
| `"back"` | `held` | `state`: not `waiting`. `held`: when it is `veiled`, `held` is exactly 0 | `state` `waiting`; `to`, `shopId`, `cover`, `veil` and `day` null |
| `"throw"` | `held` | `held`: when it is `veiled`, `held` is exactly 0 | the record is null |
| anything else | | `op` | |

`held` is how many entries in the heroes' packs still hold the token. A case that leaves it out means nobody has
looked, and that is not 0. No step follows a throw that was done.

The recipe kept in `made` is the one asked, field for field, except that `quirk.words` may be trimmed and `name`
tidied; the grader compares `made` after doing both to each side.

### `hands.jsonl`

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"H001"` and so on |
| `record` | record | before |
| `hero` | object or null | `id`, `name`, `inventory` (list of pack entries) and `currency`; null: no hero |
| `campaign` | object or null | `id`, `day` |
| `ok`, `why` | | the answer |
| `record_after`, `hero_after` | | after |
| `entry` | object or null | the pack entry that was made |
| `event` | object or null | the Story's record: `type`, `characterId`, `payload` |

From `handTo(record, hero, { campaign })`, with no cover. The truth: refused with `hero` when `hero` is null, else
with `state` when the record is not `waiting` (here `hero` is asked first); then record and hero are as they were and
`entry` and `event` are null. Otherwise `record_after` is what the `give` move leaves, with the hero's `id` and the
campaign's `day` (null with no campaign). `entry` is every field of `thing`, and `id` (text, that no other entry of
the pack has), `qty` 1, `equipped` false, and nothing else. `hero_after` is `hero` with `entry` at the end of the
inventory. `event` is `type` `"item_gained"`, `characterId` the hero's id, `payload`
`{ "items": [thing.name], "given": true }`, with `"day"` when there is a campaign.

### `shelf.jsonl`

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"S001"` and so on |
| `stocked` | list | the draft shelf before, rows in order: `key`, `name`, `priceCp`, `qty`, `reserve` (true or false) |
| `puts` | list of objects | each: `record` (record), `priceCp`, `qty`, `accepted` (true or false) |
| `reserved` | list of numbers | the places in `puts` (from 0) that the DM then ticks "kept for friends" |
| `removed` | list of numbers | the places in `puts` whose row the DM then takes off again |
| `opened` | list | the shelf of the shop as it is opened: each row as in `stocked`, with `words` (its `text`, or null) |
| `drawn` | list of objects | which records went into the shop: `key`, `recordId`, in shelf order |
| `extra` | list of text | those of `"holdBack"` and `"drawn"` that are fields of the opened shop |
| `stranger` | list of text | the `key`s the server sends a player while the shop's regard is 0 |
| `bought` | list of objects | for each of `drawn`, in order: the pack entry a buyer gets at `priceCp` |

From `putOnShelf(draft, record, { priceCp, qty })` and `openDraft(draft)` in `app/modes/dm/drawer.js`, the desk's
`editShelf()` for the ticks and the removals, `carry(row, priceCp)` in `app/modes/shop/stock.js` for `bought`, and
`redact_shop` in `tools/table.py` for `stranger`. The shop is one with no swing of price and `holdBack` false.

The truth. A put is accepted when the record's state is `waiting`, no row on the draft came from that record, and
`priceCp` is a whole number of 1 or more and `qty` one from 1 to 99. An accepted one adds one row at the end, with
`thing.name`, that price and count, `reserve` false and a `key` no other row has. A refused one changes nothing.
`opened` is the stocked rows and the accepted ones, less `removed`, in order, with `reserve` true on the stocked rows
that had it and on those of `reserved`. The `words` of a made row are `thing.text`. (`reserved` and `removed` name only
accepted puts, and no place is in both.) `drawn` has one entry for each accepted put that was not removed. `extra` is
empty. `stranger` is the keys of `opened` with `reserve` false. `bought` is every field of `thing`, with `costCp` the
row's `priceCp`, and `id` (text), `qty` 1 and `equipped` false; it has no `key`, `priceCp` or `reserve`.

### `routes.jsonl`

One line is one request to the server, with a drawer that holds things. The table is open. Readers: `"player"` (a
seated player whose hero carries a veiled thing), `"other"` (a second player), `"unseated"` (a device that has not
joined), `"as_player"` (the DM's own token with `?as=` the first player's hero, on `GET` only) and `"dm"`.

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"Q001"` and so on |
| `row` | text | `"FORGE-02"`, or `"FORGE-03"` for a request whose secret is that of a veiled thing in a hero's pack |
| `reader` | text | above |
| `method`, `path` | text | the request, the query in it. `as` is written into the path for `as_player` |
| `names` | text or null | the id of the drawer's record the path names, or null |
| `case` | text | `"whole"`; `"damaged"`: the record's file was cut short first; `"after"`: asked after the DM had changed, given, veiled and thrown away things |
| `status` | number | the answer's status |
| `raw` | text | the whole answer as text. For the stream: every frame up to and with the first about a change that the player may hear of, made after the drawer's own |
| `twin` | object or null | for a line with `names`: `status` and `raw` of the same request with an id of the same form that is nobody's |
| `secrets` | list of text | the words that must not be there: for each thing in the drawer its name, a word of its text that no other record has, and the record's id. A thing given, put on a shelf, or said (`given`, `shelf`, `known`) is open, and is not in the list |

The truth.

- For every reader but `"dm"`: `raw` holds none of `secrets`, letter case aside. When `names` is not null, `status`
  equals `twin.status`, and `raw` equals `twin.raw` once each id is replaced by one same word. A write (`PUT`,
  `DELETE`, `POST` of a copy) has a status from 400 to 499.
- `GET /api/drawer`, with any query, is 200 and an empty list for them. In `/api/changes` and `/api/stream` no change
  has the kind `"drawer"`.
- For `"dm"`: `GET /api/drawer` is 200 and `raw` holds every one of `secrets` that is a record's id or a thing's name
  (so a server that sends nobody anything does not pass); in the `damaged` case the damaged one's name is excepted.

The paths asked, each by every reader it can be asked by: `/api/drawer`, and with `?light=1` and `?whole=1`;
`/api/drawer/<id>`, and with `/picture`; `PUT` of it whole, with `?changed=thing` and with `?new=1`; `DELETE`;
`/api/changes?since=0`; `/api/stream?since=0`; `/api/events?limit=0`, with `&own=*`, and `?cursor=`; `/api/copies`;
`POST /api/copies/restore`; `/api/health`; `/api/table`; and `/api/<kind>?whole=1` for every other kind the server
has, which together are what a backup and the finder read. The `dm` lines are the three lists and one record.

**At least:** `moves` 48 lines, every op done in 4 lines and every `why` in 2; 8 lines of three steps or more; 6 that
begin or pass through `veiled`. `hands` 22 lines: 16 to be done, 3 `state`, 1 `hero`, 4 with no campaign, 4 of a thing
that was not made here. `shelf` 22 lines: 12 with a made thing of every kind of base among them, 6 with a reserved
one, 4 with one removed, 6 with a put to refuse (not waiting, the same record twice, a price of 0). `routes` 80 lines:
70 not the DM's, 12 of them `FORGE-03`, 8 `damaged`, 16 `after`, 30 with `names`.

## FORGE-03

### The cover

What a **thing can be veiled** means: its `kind` is `"magic"`, or `magical` is true, or `rarity` is text that is not
empty, or `effects` or `text` is not empty.

A **cover** is `{ "name", "text" }`. `name` is tidied, `text` trimmed (`""` when it is absent or null). Its codes, each
at most once, in this order:

| Code | Holds when |
|---|---|
| `plain` | the thing cannot be veiled: there is nothing to keep back |
| `name` | the tidied name is not text, or not 1 to 80 characters long, or its slug is empty |
| `text` | the trimmed text is not text, or longer than 600 characters |
| `tells` | with `s` the slug of `thing.name` or of `thing.magic` (each only when it is not empty): the text `-` + slug(cover name) + `-`, or `-` + slug(cover text) + `-`, contains `-` + `s` + `-` |

`"Ring"` over a Watchful Ring tells nothing. `"A ring, perhaps a watchful ring"` tells. A cover name that is a book's
name for something else is allowed: that is how a Potion of Poison looks like a Potion of Healing.

### The veiled entry

It is built from the cover and the plain base alone, and never copied from the thing. The **plain base** is the entry
of `weapons` or `armor` in `equipment.json` whose `name` is `thing.base`, letter for letter; there may be none.

| Field | With a plain base | With none |
|---|---|---|
| `name` | the cover's name | the same |
| `text` | the cover's text; absent when it is `""` | the same |
| `kind` | the base's (`"weapon"` or `"armor"`) | `"gear"` |
| `category`, `weight`, `damage`, `properties`, `mastery`, `ac` | the base's; absent where it has none | absent |
| `base` | the base's name | absent |
| `costCp` | the base's | 0 |
| `veil` | the token | the token |
| `id`, `qty`, `equipped` | text that no other entry has, 1, false | the same |

Nothing else: no `rarity`, `attunement`, `magical`, `made`, `magic`, `bonus` or `effects`.

### `veil.jsonl`

The fields of `hands.jsonl`, and: `cover` (as asked), `token` (as given) and `codes` (list of text: what
`coverProblems(thing, cover)` in `app/core/veil.js` answers). From `handTo(record, hero, { cover, token, campaign,
equipment })`. `id` is `"C001"` and so on.

The truth: refused with `hero`, then with the first failing check of the `veil` move; then nothing changes and `entry`
and `event` are null. Otherwise `record_after` is what the `veil` move leaves, `entry` the veiled entry, `hero_after`
the hero with it at the end, and `event` the one of `hands.jsonl` with **the cover's name** in `items`. `codes` is the
list above in every line, also one refused for another cause. `thing` stands whole in `record_after`.

### `said.jsonl`

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"D001"` and so on |
| `record` | record | before |
| `heroes` | list of objects | as `hero` in `hands.jsonl`, one to three |
| `campaign` | object or null | `id`, `day` |
| `holders` | list of objects | `heldBy(record, heroes)`: `characterId`, `name` (the hero's), `packId`, `qty` |
| `after` | list of objects | for each hero, in order: `hero` (after), `said` (number), `event` (object or null) |
| `record_after` | record | after `{ "op": "known", "said": the sum of said, "day": the campaign's day or null }` |
| `again` | list of numbers | `said` for each hero when the same is asked once more, of the heroes and the record as they are after |

From `sayTo(record, hero, campaign)` on each hero. The truth.

- An entry **holds** the record when the record's `veil` is not null and the entry's `veil` equals it. `holders` has one
  object for each entry that holds it, by hero and then by place; `qty` is as below.
- When the state is `veiled` or `known`, each entry that holds it becomes, in its place: every field of `thing`; `id` as
  it was; `qty` as it was when that is a whole number of 1 or more, else 1; `equipped` true only when it was true;
  `note` as it was when it is text and not empty, else absent. Nothing else of the old entry is kept: not `veil`, the
  cover's name or words, `attuned` or `charges`. Every other entry and field of the hero is as before. In any other
  state nothing changes.
- `said` is how many entries of that hero were changed. `event` is null when that is 0, else `type` `"item_known"`,
  `characterId` the hero's id, `payload` `{ "was": cover.name, "item": thing.name }`, with `"day"` when there is a
  campaign.
- `record_after` is as the move says (`nobody` leaves it as it was). `again` is 0 for every hero.

It does not matter which hero it was given to: `to` is not read.

### `kept.jsonl`

What the server keeps of a hero whose pack has veiled entries, whoever writes it. One line is one `PUT` of a hero and
one reading of it by another player.

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"K001"` and so on |
| `by` | text | `"dm"`, `"player"` (the hero's own) or `"solo"` (no table is open; the reader is then this computer) |
| `how` | text | `"whole"`, or `"changed"` (`?changed=inventory`) |
| `sent` | list | the inventory in the `PUT` |
| `status` | number | of the `PUT` |
| `read` | list or null | the inventory a second player is then sent by `GET /api/characters/<id>` |
| `listed` | list or null | the same out of `GET /api/characters` |

The truth: `status` is 200, `read` and `listed` are equal, and both are `sent` with this done to each entry that is an
object:

- `veil` is text and not empty: only these keys stay, and each only when its value is text, a number, true, false or
  null: `id`, `name`, `kind`, `qty`, `category`, `weight`, `damage`, `properties`, `mastery`, `ac`, `base`, `equipped`,
  `costCp`, `text`, `note`, `veil`.
- `veil` is there and is anything else: the key `veil` goes, and the rest stays.
- There is no `veil`: the entry stays as it is.

**At least:** `veil` 40 lines: 22 to be done, 16 to be refused, every code of a cover in 3 lines; 10 with a plain base
and 8 with none among those done; 6 of a thing that was not made here. `said` 32 lines: 6 with a stack of two or more,
4 with two entries in one pack, 5 with two heroes who hold it, 4 where the holder is not `to`, 5 nobody holds, 4 with a
note, 4 `known` already, 3 with no campaign, 3 with another veiled thing in the same pack. `kept` 22 lines: 14 with
something to take away, 4 with a `veil` that is no token, 4 with nothing to do, 8 by each of `dm` and `player`, 4
`solo`, 8 of each `how`.

## What a unit is

A unit is one line: one fixed case. No unit depends on another, and a second run on the same commit makes the same
units again, so runs must not be added together. Two lines are the same unit when they agree on:

| File | Same unit when these agree | At least |
|---|---|---|
| `made.jsonl` | `recipe` | 64 |
| `rolls.jsonl` | `asked` | 24 |
| `worn.jsonl` | `hero`, `armor`, `made` | 36 |
| `moves.jsonl` | `before`, and the `op`s | 48 |
| `hands.jsonl` | `record`, `hero`, `campaign` | 22 |
| `shelf.jsonl` | `stocked`, `puts` less `accepted`, `reserved`, `removed` | 22 |
| `routes.jsonl` | `reader`, `method`, `path`, `case` | 80 |
| `veil.jsonl` | `record`, `hero`, `campaign`, `cover`, `token` | 40 |
| `said.jsonl` | `record`, `heroes`, `campaign` | 32 |
| `kept.jsonl` | `by`, `how`, `sent` | 22 |

The command writes no two lines that are the same unit. A file that has two is a fault of the command. Ids and tokens
that a case fixes (`record.id`, `token`, hero ids) are written in the command, and differ from case to case only where
the case needs it. The `id` of a new pack entry is the app's own and random; it is outside "the same rows" above and
is held only to being text that is new in its pack.

## What the builder does not promise

- **The screens.** That the desk calls these functions, and in the order the design gives (the truth is kept before the
  cover goes into the pack; the thing leaves the drawer before it enters a pack), is checked by the project's browser
  tests. So is what a sheet says of a veiled thing, and that it offers no Use and no Attune.
- **Words the DM types elsewhere.** A DM who writes the true name into a page, a cover's meaning or a chat tells it.
- **A thing out of the SRD, or out of the DM's own library, is in books that every player has.** Veiled, the pack does
  not say which it is; the book is still there to read.
- **A hero's record that somebody edits by hand on the disk.** `kept.jsonl` is about what the server is asked to save.
- **The rules on what a hero may learn** (the Identify spell, a Short Rest with the thing). The DM says it; nothing here
  checks how it was learned.
- **`advantage_rule` properties** change words on the sheet, and Initiative. They are in `item.effects` and not in
  `worn.jsonl`.
- **Which recipe a seed gives,** and the ids a new record or token gets.
- **The price a shop asks** (regard, region, haggling, demand): the shipped market. A put always carries its price.
- **Two devices at the same moment.** The refusals of a second move are in `moves.jsonl`; that the server answers 409 to
  the slower one is the store's own rule and is held by the project's tests.
- **Time and host.** Nothing depends on the clock or the network.

## How to see it fail

Set `G4_BREAK` to one of the three words and run the command. It breaks one thing on purpose, between the case and the
shipped code or between the shipped code and the file, writes the same files with the same cases, and sets `break`.
Any other value that is not empty makes the command stop with an error and write nothing.

| `G4_BREAK` | Requirement | What is broken | What a lane should see |
|---|---|---|---|
| `made` | FORGE-01 | the second property is dropped from every recipe before it is asked, and the `effects` and the `bonus` are taken off each made thing before the engine is asked | wrong `made` lines wherever there are two properties; `worn` numbers of the bare hero |
| `drawer` | FORGE-02 | the server is started with the drawer's rule replaced by "open to all" and left out of the kinds that are hidden; every step of `moves.jsonl` is written with the record from before it and `ok` true; `hands` and `shelf` are written with the record still waiting and the buyer's entry without its words | the secrets stand in `raw`; no move moves |
| `veil` | FORGE-03 | the thing itself, with the token added, is put in the pack in place of the veiled entry; `said` is written with the heroes from before; the server's step that takes keys away is passed over | `entry` holds the truth; nothing is ever said; `read` equals `sent` |

A break may make lines of another requirement wrong as well; only its own is promised.

## Amendments

None yet. Each one: the date and time, who wrote it, whether counted data existed, what changed and why.

### Amendment 1: 2026-12-25T02:19+00:00, TMP-15 (builder), before any 3.11 code

No counted data exists: `foundry-gym/series/G4.json` is not there. No line of 3.11 code was written, and no collector. It
answers `G4-grader-notes.md`. ("None yet" above is from before it.) Where this amendment and the text above differ, this one holds.

**What this moves.** This file (so its pin), and `docs/foundry/research/3.11-design.md`, which the lane does not read. In the lane and its
prereg: two more fields of a made armour, Q3 is graded now, `sent` in `routes.jsonl`, `later` in `shelf.jsonl`, the variety of `rolls.jsonl`, and the coverage lines marked **least**.

**Q1. Made armour keeps what its base asks.** The book fields taken from an `armor` base and from the `shield` are `kind`, `category`, `weight`, `ac`,
**`strength`** and **`stealth`**. The last two are copied as the book spells them (`"Str 15"`, `"Disadvantage"`), and are absent when the book has `"--"` there. So a made Plate Armor has
`strength` `"Str 15"` and `stealth` `"Disadvantage"`, a made Padded Armor `stealth` alone, a made Chain Shirt and a made shield neither. Weapons and worn things never have them. The SRD's magic armour keeps both too: its
Mithral Armor says of itself, as its own property, that it does not.

- They are fields of `item`, so of `thing`, and so of the `entry` of `hands.jsonl`, of `bought`, and of a told entry in `said.jsonl`: "every field of `thing`" holds as it stands.
- The veiled entry does not have them. It names its `base`, which every player's book has.
- **Least**, in `made.jsonl`: 4 sound lines of armour with `stealth`, 2 of them with `strength` too, and 2 of armour or shields with neither. This lane grades the record. `worn.jsonl` still has no hero without the Strength.

**Q2, Q4 and Q7** are as the grader reads them. `why` is `"ok"` for a hand-over that was done; `event` has `type`, `characterId` and `payload` alone; a refused line repeats record and hero; `stranger` is compared without its order; `speeds` always has both keys. `GET /api/drawer/<id>` by `dm`, of a
record that is there and whole, is 200 and an object whose `id` is that id; the DM has no other lines than the three lists and that. For the other readers, `unseated` among them, `GET /api/drawer` with any query is 200 and the JSON list `[]` itself, with no object around it.

**Q3. Forms left open.**

- A recipe's `name` that is there and is neither text nor null: the code `name`. (Then `taken` is not looked at.)
- A `quirk` whose `id` is null is a quirk with no `id`: it is taken by its `words`.
- A `day` that is no whole number, of a campaign that is there: `day` of the record is null, and `event.payload` has no `day`. The same in `hands`, `veil` and `said`.
- A `veiled` or `known` record whose `cover` is null: everything as it stands, and `was` in the payload is null.
- `to` of spaces only is text and not empty. What `rollRecipe()` gives has no `name` key at all.

A line with one of these is graded so. None is asked for.

**Q5.** No line of `worn.jsonl` has more than three made things that are attuned, nor two shields worn at one time.

**Q6. What the asker sent is no leak.** A new field of each line of `routes.jsonl`: `sent` (text or null), the body of the request as sent; null when there is none. A word of `secrets` that stands in `path` or in `sent` (letter case aside, percent escapes read) is not looked for in that line; every other one is. So an answer that
repeats the id it was asked for is no leak, and one that says the thing's name, or another record's id, is. All else stays: with `names` the answers must still be alike once the ids are replaced, so a server cannot say "no such thing" for one and "not yours" for the other. A `sent` holds nothing of the record but its id. Every line
of a reader other than `"dm"` keeps at least one secret that is looked for.

**Q8. Seeds differ.** `rolls.jsonl` holds, over and above the 24 lines, 12 lines with `fits` null and `rarity` null and the seeds 1 to 12: **the listed seeds**. Two recipes are the same when `base`, `properties` in their order (with `type`) and `quirk` agree. At least two thirds of the 12 recipes, 8, must differ: the number of different ones among them
is counted, and when it is under 8 each listed line whose recipe an earlier listed line already has is a wrong unit. `rolls.jsonl` has at least 36 lines.

**A made thing is never restocked.** 3.9 lets carts fill a shelf again. A made thing is one of its kind, and none comes back, whatever its `kind` and `rarity`. A new field of `shelf.jsonl`: `later` (list, one for each of `drawn`, in order): how many of that row are left on day 365, after all of its `qty` were sold on day 1, as the
shipped `standing()` of `stock.js` answers for the opened shop and records made by 3.9's `purchaseEvent()`. The truth is 0 for each one whose `thing.made` is true. For a thing that was not made here it is not graded: 3.9's rule holds, by its kind and rarity. **Least:** 8 lines with a made thing in `drawn`, 3 of them a weapon, armour or shield (a plain row of that kind
would come back) and 3 of rarity Common (whose chance is 1).

**The grader's F1 to F6 and B1 to B4** are taken as they stand, F5 as changed by Q6, and are promises of the command's cases now. For F1: the command writes over a `manifest.json` that is there already. For F2: `GYM_RUN_DIR` may be a folder inside a run folder.

### Amendment 2: 2026-12-25T03:36+00:00, a temp (replan), builder's side, before any 3.11 code

No counted data exists: `foundry-gym/series/G4.json` is not there. No line of 3.11 code was written, and no collector. After Amendment 1 the server's
check of what a player buys (`refuse_counter`) and the random keys of a shelf were merged. This amendment brings the contract into line with them, takes the grader's R1 as graded, and takes F7. No grader had pinned it when it was mended, on the same day, after a check against the code: what a thing that was not made here keeps on a shelf. Where it and the text above
differ, this one holds. No unit goes away and no least number goes down.

**What this moves.** This file (so its pin), and `docs/foundry/research/3.11-design.md`, which the lane does not read. In the lane and its prereg: two more fields of a veiled armour, two more keys in `kept.jsonl`, the body of each write in `routes.jsonl`, the form of a
`key`, the new field `counter` and the things that were not made here in `shelf.jsonl`, and new least numbers.

**R1. Veiled armour says what its plain base asks.** This replaces the sentence of Amendment 1, Q1, "The veiled entry does not have them." In "The veiled entry", with a plain base out of `armor`, the shield among them:

| Field | With a plain base | With none |
|---|---|---|
| `strength` | the base's, as the book spells it (`"Str 13"`, `"Str 15"`); absent when the book has `"--"` | absent |
| `stealth` | the base's (`"Disadvantage"`); absent when the book has `"--"` | absent |

A plain base out of `weapons` gives neither. They are the plain base's and never the thing's: a thing whose own `strength` or `stealth` differs from its base's shows the base's, and so tells nothing. "Nothing else" stands for every other field.

In `kept.jsonl` the keys that stay are **eighteen**: the sixteen, and `strength` and `stealth`, by the same rule for their values.

**F7. Every `PUT` and `POST` has a body.** `sent` is null for `GET` and `DELETE`, and never for the rest. It is a JSON object, as text, with `<id>` the id of the drawer's record that the line is about:

| Request | `sent` |
|---|---|
| `PUT /api/drawer/<id>` | `{ "id": <id>, "state": "waiting", "thing": { "name": "Changed by hand" } }` |
| `PUT /api/drawer/<id>?changed=thing` | `{ "id": <id>, "thing": { "name": "Changed by hand" } }` |
| `PUT /api/drawer/<id>?new=1` | as the first |
| `POST /api/copies/restore` | `{ "kind": "drawer", "id": <id>, "day": <day> }`, `<day>` a day, as `YYYY-MM-DD`, of which a copy of that record is kept |

- So each would be taken from the DM, and is refused for who asks and not for how. A `sent` holds nothing of the record but its id. "Changed by hand" stands in no record and in no `secrets`.
- `names` is the id for the `POST` too, though it stands in the body and not in the path. The `twin` of a write sends the same body with its own id in the place of `<id>`. The truth of a line with `names` holds for all four, and the status is 400 to 499 for each reader but `"dm"`.
- No line of `"dm"` is a write, and `as_player` only reads, as above.

**A shelf's keys** (`shelf.jsonl`). The app draws a row's `key` at random, so that it says nothing of what is kept back. The key of a row out of the drawer is 1 to 8 characters, each `a` to `z` or `0` to `9`, and then `-thing`: always that word, and never the record's id, the thing's name or
its place. A key in any other form is wrong, as is one that another row of the shelf has. The rows of `stocked` have the keys their case gives them. The command deals the random part as a count, so that two runs write the same rows, or
leaves it random; then these keys are outside "the same rows", in `opened`, `drawn`, `stranger` and `counter`.

**A thing that was not made here, on a shelf** (`shelf.jsonl`). "`bought` is every field of `thing`" holds for it as it does for a made one. In a case such a `thing` is as a pack holds it, so a DM's own has `text` and `effects` and no field `custom`; a book's on a plain weapon or armour has `base`, `bonus`, `magical` and `magic`, the
book's own name for it. All of them are in `bought`, and `custom` is not. The `words` of its row are `thing.text`, and null when it has none.

**The counter.** A made thing goes through the server's check like any other thing on a shelf. A new field of `shelf.jsonl`: `counter` (list of objects), what the shipped `refuse_counter()` in `tools/table.py` says of a `purchase` that a player writes, at the row's own price, while the shop's regard is 0. Each object has `key`,
`hero` (`"own"` or `"other"`: a hero another player holds) and `ok` (bool: not refused). It has, in this order: one with `"own"` for each row of `opened`; one with `"other"` for each row of `opened`; and one with `"own"` for each row that `removed` took off, by the key it had. The truth: `ok` is true for `"own"` and a
row of `opened` with `reserve` false, and false for every other. It is an answer, and no part of "same unit".

**Nothing veiled stands on a shelf.** A record in the state `veiled` is not `waiting`, so a put of it is refused, as above. No row of `opened` and no entry of `bought` has the field `veil`.

**Least**, over and above every number above:

- `veil.jsonl` has at least **44** lines. Among those done: 4 with a plain base out of `armor` that has `stealth`, 2 of them with `strength` too; 2 out of `armor` with neither, one of them the shield; and 1 of a thing whose own `stealth` is absent where its base has one.
- `kept.jsonl` has at least **24** lines, 3 of them with a veiled entry that is sent with both `strength` and `stealth`.
- `routes.jsonl`: each of the four requests in the table at least once by each of `player`, `other` and `unseated`, and `DELETE` the same: 15 lines, inside the 80.
- `shelf.jsonl`, inside the 22: 4 lines with a made thing that is `reserved`, and 4 with one `removed`, so that the counter says no; and 2 with a put of a `veiled` record. Among `drawn`, in 4 lines,
  a thing that was not made here: in 2 a DM's own with both `text` and `effects`, and in 2 a book's with `magic` and `base`, one of them with a `bonus` over 0.

### Amendment 3: 2026-12-25T04:24+00:00, MGR-1 (manager), before any 3.11 code

No counted data exists. It answers the grader's R2 and Q9 to Q12. No bar moves.

- **R2.** A shelf key says nothing of the thing's place **as the app deals it**. The command deals the random part as a count so that two runs agree, and a count dealt by the command is not a place. What the lane holds is the form, that
  no two rows share a key, and that it holds no piece of the record's id or the thing's name, as the notes read it.
- **Q9.** `twin` has one more field, `sent`: the body that was sent with it, in the form of the line's own `sent`, or null for a `GET` and a `DELETE`. It is the line's `sent` with the twin's id in the place of the record's, and nothing else changed.
- **Q10, Q11, Q12** stand as the grader reads them, and are promises of the cases: the buyer has enough money; no stocked row has `qty` 0 or `priceCp` 0; no thing has a `text` of `""`; no case has two `POST` lines of one reader about two records.
- "One `removed`" is a made thing that is removed. The answers of `counter` for rows that were taken off come in any order.

### Amendment 4: 2026-12-25, a temp (m4-base), builder's side, before any 3.11 code

No counted data exists: `foundry-gym/series/G4.json` is not there. No line of 3.11 code was written, and no collector. Since Amendment 3 the base became `b7a340a`: 3.10
joined with trades, a party chest, given effects and adventures. This says what would be wrong or unclear against that code. No bar goes down, no least number goes
down, and nothing that was asked for is dropped. Where it and the text above differ, this one holds.

**What this moves.** This file (so its pin), and `docs/foundry/research/3.11-design.md`, which the lane does not read. In the lane: `listCp` in `bought`; and `held` is asked of a `known` record too, with two more
least numbers for it.

- **`listCp` in `bought`** (`shelf.jsonl`). `carry()` keeps the book's price of a thing that was bought for less, because a spell asks what a thing is worth. So the entry has one more field, `listCp`, equal to
  `thing.costCp`, when the row's `priceCp` is lower than `thing.costCp`; when it is not lower, or `thing` has no `costCp`, there is no `listCp`. No `thing` of a case has a `listCp` of its own. `costCp` is the row's `priceCp`, as above.
- **What `sent` may hold** (`kept.jsonl`). The server refuses, with 400, a hero that no screen can open. So that `status` is 200 as the truth above says, these are promises of the cases: every entry of `sent` is an object; its `name` and `damage` are text, null or absent; its `qty` is a
  plain value (text, a number, true or false), null or absent; no key at any depth is `toString`, `valueOf`, `toJSON`, `__proto__`, `constructor` or `hasOwnProperty`; and the rest of the hero is sound. A value of the wrong kind that the server has to take away stands in one of the other keys that may stay. No text of
  `sent` has a link in it (`](`), since a link a player may not follow is cut before it is sent to them. The least numbers of `kept.jsonl` stand.
- **`held` and `to`** (`moves.jsonl`). `held` counts the entries that hold the token in the party chests too, not in heroes' packs alone. It is still a number the case gives. `to` may be `":chest"`, the party chest, which is text and not empty like any other. `hands.jsonl`,
  `veil.jsonl` and `said.jsonl` are about heroes only, as above, and no case there names a chest.
- **The kinds of the server** (`routes.jsonl`). "Every other kind the server has" has `trades` and `chests` among them now. They are asked for like the rest, by each reader, and hold none of `secrets`.
- **`held` is asked of a `known` record too** (`moves.jsonl`). A thing can be said to one who holds it and not to another, and it is `known` then, while the other still has the token. So for `back` and for `throw` the check `held` is now: when the state is `veiled` **or `known`**,
  `held` is exactly 0; left out is not 0, as above. In the states `waiting`, `given` and `shelf` it is not asked. The order of the checks and what each move does stay. This asks more of the app than before, and nothing less.
  **Least**, over and above every number above and inside the 48: 4 lines with a step on a `known` record that is refused with `held`, 2 by `back` and 2 by `throw`, one of each with `held` 1 or more and one of each with `held` left out; and 2 with one that is done at `held` 0, one `back` and one `throw`.
