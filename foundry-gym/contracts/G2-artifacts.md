# G2 artifacts: 3.9: a market that moves

The builder writes this file before any code. The grader reads it, then writes the prereg and the lane from it, and
pins this file by its sha256. After the pin, change it only by adding a dated amendment at the end; the grader pins
each one again.

Written 2026-12-25T01:45+00:00 by TMP-11 (builder), at `9c70d91`, before any 3.9 code. No counted data existed.
It is written with the two amendments of `G1-artifacts.md` built in from the start.

## What is under test

Toon Anvil 3.9 as it ships in this checkout: the modules under `app/` that a browser loads, and the server's own
functions for what a player is sent (`tools/table.py`). Five requirements are sampled, MKT-01 to MKT-05 of
`docs/foundry/ROADMAP.md`:

| Requirement | What must hold | File |
|---|---|---|
| MKT-01 | A shop's shelf fills again as days pass, by settlement size, and the shop's record is not written to do it. The DM prices a shop opened before 3.7 again with one tap | `shelf_days.jsonl`, `price_again.jsonl` |
| MKT-02 | What the party buys up gets dearer in that region and eases back. Buying then selling never makes coin. Good custom raises a shop's regard by a step at most, unless the DM switched that off for the shop | `demand.jsonl`, `round_trip.jsonl`, `regard.jsonl` |
| MKT-03 | Haggling by Persuasion, Intimidation or Deception, against the number the DM set | `haggle.jsonl` |
| MKT-04 | A standing change suggests changes to tied factions, one hop, which the DM accepts or not | `ripples.jsonl` |
| MKT-05 | A faction's standing says Hostile to Revered where it is shown | `steps.jsonl` |

## The command

From the checkout's top. It needs `node` (22 or later) and `python3`, both on the host already, and nothing else: no
browser, no network, no server, no package. It never reads the checkout's `data/` folder. The runner sets
`GYM_RUN_DIR` to the run folder, which exists and holds nothing of the command's. The command writes the files below
into that folder and nothing anywhere else.

    node tools/g2_collect.mjs

- **It holds no copy of a rule.** A case says what is asked. Every answer is what a shipped function gave. The cases
  are fixed: nothing is drawn at random, and two runs on one commit write the same `.jsonl` files byte for byte.
- **What the app answers never stops a run.** When a shipped function throws for a case, or gives nothing where
  something is due, the line is written all the same, with its case as asked, `app_error` (text: which function, and
  what it said), and null for each answer field that could not be had. **A line with `app_error` is a wrong unit,
  whatever else it holds.** A line without a fault has no such field.
- **It writes nothing and does not exit 0 in three cases only**: `GYM_RUN_DIR` is not set or `G2_BREAK` is not a word it
  knows; a module or a function it needs is not there at all (it says which); its own cases are fewer than the least
  numbers below. The last is a fault of the command, never of the app. Those numbers are counted over the cases, by
  what each was built to ask, before any answer is looked at.
- **Every Story record is what a shipped builder answered**: `purchaseEvent()` and `haggleEvent()` in
  `app/modes/shop/market.js`, `standingEvent()` in `app/core/campaign.js`. Two changes are made to one afterwards, and
  only where the case says so: `"old": true` takes the 3.9 fields off (`good` and `regionId` of a purchase, `way` of a
  haggle), as a line from 3.8 has none; and a `day` that is not a whole number is put in place of the record's.
- It exits 0 when every file was written.

## The files

| File | One line is |
|---|---|
| `g2-manifest.json` | one JSON object. Not `manifest.json`: the runner keeps its own of that name in the folder |
| `shelf_days.jsonl` | a shop, what was bought there, and its shelf on some days |
| `price_again.jsonl` | a shop, whether it is offered new prices, and the shop after the tap |
| `demand.jsonl` | what was bought in the campaign, and the price asked of one thing |
| `round_trip.jsonl` | things bought one after another and all sold back |
| `regard.jsonl` | a shop taken through purchases and the DM's changes |
| `haggle.jsonl` | one try at haggling, after others |
| `ripples.jsonl` | a campaign's factions taken through changes and the DM's answers |
| `steps.jsonl` | one standing, and the words for it in each place |

`g2-manifest.json`: `contract` `"G2"`; `version` (the `VERSION` file); `break` (the value of `G2_BREAK`, or null: a run whose
`break` is not null is broken on purpose and is never a counted run); `rows` (file name to number of lines);
`started`, `finished` (ISO 8601, UTC).

`id` is text, unique within its file. A field order inside a line is not promised, and a line may carry fields this
contract does not name; the grader ignores them.

## Rules used in more than one file

**Numbers.** All arithmetic is in IEEE doubles, in the order written, from left to right. `floor` and `trunc` are the usual
ones. `round(x)` is `floor(x + 0.5)`. `held(x, lo, hi)` is `min(hi, max(lo, x))`. Money is in copper: 100 is 1 GP.

**`tidy(x)`**: `n = max(0, round(x))`. Under 100: `n`. Under 1000: `round(n / 10) * 10`. From there, with `k` the number of
decimal digits of `n` and `s = 10^(k-2)`: `round(n / s) * s`. So 105 is 110, 1,823 is 1,800.

**`U(text)`**, a number from 0 up to 1, the same for the same text. `h = 2166136261`; for each UTF-16 unit `c` of the text
`h = ((h XOR c) * 16777619) mod 2^32`. Then, all in unsigned 32-bit arithmetic (every product and sum mod 2^32,
`>>` shifting in zeros):

    a = h + 0x6D2B79F5
    t = (a XOR (a >> 15)) * (a OR 1)
    t = t XOR (t + (t XOR (t >> 7)) * (t OR 61))
    U = (t XOR (t >> 14)) / 2^32

To check with: `U("abc")` 0.5166419988963753, `U("shop-a1|carts")` 0.60611666389741, `U("shop-a1|0-cloak|2")`
0.025127826258540154, `U("shop-a1|0-cloak|6")` 0.46767580742016435. `|` is the character itself.

**Settlement sizes** (`shop.size`):

| Size | `every` | `brings` | `mark` (copper) |
|---|---|---|---|
| `hamlet` | 10 | 1 | 2500 |
| `village` | 7 | 1 | 10000 |
| `town` | 4 | 2 | 50000 |
| `city` | 2 | 3 | 200000 |

**Steps of a regard or a standing.** The number is first made whole and held: `n = held(round(x), -10, 10)`, where `x` that is
null, missing or no number is 0.

| Step | `n` | `mod` | Sells | Haggles |
|---|---|---|---|---|
| `Hostile` | -10 to -6 | 1.25 | no | no |
| `Unfriendly` | -5 to -2 | 1.1 | yes | no |
| `Neutral` | -1 to 1 | 1 | yes | yes |
| `Friendly` | 2 to 5 | 0.95 | yes | yes |
| `Revered` | 6 to 10 | 0.9 | yes | yes |

In the rows a step is written as in this table.

**`log`**, in every file about a shop: the records the case's purchases and haggles became, in the order of the case, each
`{ "type", "characterId", "payload" }`. A purchase's payload holds at least `item` (the name), `priceCp`, `shopId`, `stockKey`,
`good` and, when the campaign has a region then, `regionId`, and `day` when there is a campaign. `good` is the name in small letters with each
run of characters other than a to z and 0 to 9 turned into one `-`, and none at either end. A haggle's payload holds at least `shopId`,
`roll`, `dc`, `success`, `attitude`, `way`, and `day` when there is one. The lines of `log` are part of the answer: with the two
exceptions named under "The command", each must say what the case says.

## `shelf_days.jsonl` (MKT-01)

| Field | Type | Meaning |
|---|---|---|
| `shop` | object | `id`, `size`, `campaignId`, `stock`: list of `key`, `name`, `kind` (`"weapon"`, `"armor"`, `"gear"`, `"magic"`), `rarity` (text or null), `qty` (1 or more), `priceCp` |
| `sales` | list | each one thing sold: `key`, `day` (see below), `old` (true or false) |
| `looks` | list | each: `day` (whole number of 1 or more, or null: the campaign counts no days), and the answers `left` (key to number, one for each row) and `next` (number or null) |
| `record_same` | true or false | whether the shop's record, as JSON, was the same before the first look and after the last |
| `log` | list | see above |

The looks are asked in the order of the list, which may go back in time. Every look is asked with all of `sales`.
`day` of a sale is a whole number or, in some rows, null (bought when no day was counted; the record has no `day`), a
part of a day, a number below 0, or text.

**The truth.**

1. The day of a sale: a number is `max(0, floor(day))`. Anything else is 0.
2. `offset = floor(U(shop.id + "|carts") * every)`. A cart comes on day `d` when `d >= 1` and `(d + offset) mod every` is 0.
3. For each row by itself, with `today` the day of the look: `missing = 0`. Take that row's sales from the earliest day to the
   latest. Before a sale of day `s`, let every cart come that has not come yet for this row, of days up to and including
   `min(s, today)`, in order of day. Then the sale: `missing = min(qty, missing + 1)`. After the last sale, let the rest of the carts come, up
   to and including `today`. So a cart of a day comes before that day's sales, and a sale of a day after today is sold,
   with no cart after today.
4. A cart of day `d` on a row: when `missing` is 0, nothing. When `kind` is not `"magic"`: `missing = missing - min(missing, brings)`. When it is
   `"magic"`: `missing = missing - 1` if `U(shop.id + "|" + key + "|" + d) < chance`, else nothing. `d` is written in plain digits.
   `chance` by `rarity`, letter case and outer spaces aside: `common` 1, `uncommon` 0.5, `rare` 0.15, `very rare` 0.05. Any other rarity,
   or none: 0.
5. `left = qty - missing`. `next` is the first cart's day after `today`.
6. With `day` null no cart ever comes: `left = qty - min(qty, number of sales)`, and `next` is null.
7. `record_same` is true.

*Worked, `id` `"shop-a1"`, a town:* `offset` 2, carts on days 2, 6, 10, 14. A plain row of 5 with key `0-rope`, sold six times on
day 1 and once on day 3: left on day 1 is 0, day 2 is 1, day 3 is 1, day 6 is 3, day 10 is 5. An uncommon magic row of 1 with key `0-cloak`,
sold on day 1: 0 on day 1, 1 from day 2.

## `price_again.jsonl` (MKT-01, decision D6)

| Field | Type | Meaning |
|---|---|---|
| `shop` | object | `type` (`"general"`, `"smith"`, `"alchemist"`, `"arcane"`), `size`, `has` (list: which of `factionId`, `haggle`, `standing`, `priced` the record has) and `stock`: list of `key`, `name`, `kind`, `priceCp`, `costCp`, `qty`, `reserve` (true or false) |
| `offered` | true or false | whether the desk offers it |
| `after` | list or null | the stock after one tap, in the same form. Null when it was not offered: then nothing is tapped |
| `changed`, `unknown` | number or null | rows whose `priceCp` is another than before; rows no book has. Null when not offered |
| `offered_after` | true or false or null | whether it is offered once more after the tap |
| `twice_same` | true or false or null | whether a second pricing of the result, asked of the function itself, gives the same stock |

**The truth.** `offered` is true exactly when `has` lacks at least one of `factionId`, `haggle`, `standing`, and does not hold `priced`.
(Where `has` holds `priced` the record has `priced: true`.)

The rows of `after` are those of `shop.stock`, in order. A row's entry in the books is the one whose `id` is what follows the first `-` of its
`key` (keys are digits, or `a` and digits, then `-`, then the id); if there is none, the first magic item whose `replaces` is
that text; if there is none, the one whose `name` is the row's, letter case and outer spaces aside. The books are
`equipment.json` (`weapons`, `armor`, `gear`) and `magic-items.json`. A row with no entry is as it was, and counts in
`unknown`. For the others `costCp` is the book's price, `priceCp = max(1, tidy(costCp * markup))`, and everything else is as it was.

- `markup`: general 1.0, smith 1.05, alchemist 1.2, arcane 1.15.
- The book's price of a weapon, armour or gear is its `costCp`, or `bundle.costCp` when it has a `bundle`. Of a magic item: its `costCp`
  when that is above 0; of a Spell Scroll by its name, cantrip and level 1 to 9: 30, 50, 200, 300, 2,000, 3,000, 20,000,
  25,000, 30,000 and 100,000 GP; else by rarity, Common 100, Uncommon 400, Rare 4,000, Very Rare 40,000, Legendary 200,000 GP,
  and half of that when `kind` is `"Potion"` or `qualifier` holds the word "Ammunition". No row is an artifact, or a book
  item with no price. `potion-of-healing` is in two books at one price.

`changed` is counted over `priceCp` alone. `offered_after` is false and `twice_same` is true whenever it was offered.

## `demand.jsonl` (MKT-02)

| Field | Type | Meaning |
|---|---|---|
| `campaign` | object or null | `day`, `region` (the id of the region the party is in, or null: the campaign has none), `regionMod` (0.5 to 2, or null with no region). Null: no campaign |
| `shop` | object | `id`, `size`, `standing` (whole number, -5 to 10). Good custom is switched off on it, and the usual limits on haggling hold |
| `row` | object | the thing asked for: `key`, `name`, `priceCp` |
| `bought` | list | each one thing bought before: `name`, `shop` (a shop's id, this one or another), `region` (id or null), `day`, `old` |
| `attitude` | number | what this hero's haggling came to there on an earlier day, -15 to 20 (one `haggle` record in `log` says so; none when 0) |
| `answer` | object | `priceCp`, `demand` (a number), `attitude`, `standing` |
| `log` | list | the purchases of `bought` in order, then the haggle if there is one |

**The truth.** `steps` is the sum, over each entry of `bought` with `old` false, whose name gives the same `good` as `row.name`, whose `region` is
`campaign.region`, and whose `age = campaign.day - day` is 0 or more, of `max(0, 10 - age)`. Another shop in the region counts
the same as this one. `demand = (200 + min(100, steps)) / 200`. With `campaign` null, or `region` null, `demand` is 1.

`priceCp = max(1, tidy(p))` with `p = row.priceCp * regionMod * (1 - attitude / 100) * mod * demand`, multiplied in that order; `regionMod`
is 1 where it is null, `mod` is that of the step of `shop.standing`. `answer.attitude` is the line's `attitude`; `answer.standing` is `shop.standing`.

*Worked:* 100, one bought today, everything else plain: `steps` 10, `demand` 1.05, price 110. 1500 with `regionMod` 1.2, `attitude` 10,
`standing` 2 and `steps` 37: `demand` 1.185, price 1800.

## `round_trip.jsonl` (MKT-02: buying then selling never makes coin)

| Field | Type | Meaning |
|---|---|---|
| `shop`, `attitude` | | as in `demand.jsonl`; `shop.stock` has the one row `row`, with `qty` 12 |
| `row` | object | `key`, `name`, `priceCp` |
| `buy_at` | object | `day`, `region`, `regionMod` |
| `n` | number | how many are bought, one after another, on that day (1 to 12) |
| `sell_at` | object | `day` (the same or later), `region`, `regionMod` |
| `paid` | list | the price asked for each, in order: the one the purse pays |
| `cost` | list | what each thing in the pack says it cost |
| `offers` | list | what a shop gives for each at `sell_at` |
| `log` | list | the haggle if there is one, then the `n` purchases |

**The truth.** `paid[i]` is the price by the rule of `demand.jsonl`, with the `i` things bought before it counted: `steps` is `10 * i`.
`cost[i]` is `paid[i]`, and so is `priceCp` in its record. `offers[i] = floor((paid[i] / 2) * sell_at.regionMod)`. Therefore `offers[i] <= paid[i]`, and the sum of
`offers` is never more than the sum of `paid`: the grader should hold the row to that by itself as well.

## `regard.jsonl` (MKT-02, decisions D4 and D5)

| Field | Type | Meaning |
|---|---|---|
| `shop` | object | `id`, `size`, `made` (`"3.9"`: made by the app's own shop maker; `"3.8"`: the same with no field about custom), `standing` (whole number the record starts with), `stock` (list of `key`, `reserve`) |
| `steps` | list | see below, each with its answer |
| `player` | object | what a player has at the end: `standing` and `step` (worked out by the same shipped function from the shop as the server sent it and the same log), `keys` (the keys sent, in order), `custom` (the field as sent, or null when there is none) |
| `log` | list | the purchases, in order |

| `do` | Fields | What it is |
|---|---|---|
| `"look"` | | nothing changes |
| `"buy"` | `paid` (copper), `old`, `hero` (id) | one purchase of that price at this shop, by any hero of the party |
| `"elsewhere"` | `paid` | one purchase at another shop |
| `"set"` | `value` | the DM types a regard, -10 to 10 |
| `"custom"` | `on` | the DM ticks or unticks "good custom raises it" |
| `"follow"` | `faction`: `{ "standing" }` or null | the DM makes the shop follow a faction, or none |

Each step's answer: `set` (the number on the record), `now` (the number in effect), `step` (the step in effect), `raised` (true or
false).

**The truth.** Keep `S` (starts at `shop.standing`), `spent` 0, `from` 0, `on` true, `follows` false; for both values of `made`.

- `buy`: `spent += paid` when `old` is false. When it is true, nothing. `elsewhere`: nothing.
- `set`: `S = value`, `from = spent`. `custom`: `on` becomes the value, `from = spent`. `follow` a faction: `follows` true, `S = held(round(standing), -10, 10)`.
  `follow` null: `follows` false, `from = spent`, `S` stays.
- After each: `raised` is true when `on`, not `follows`, `spent - from >= mark` of the size, and the step of `S` is Unfriendly, Neutral or
  Friendly. Then `now` is -1, 2 or 6, in that order. Otherwise `now` is `S`. `set` is `S`, and `step` is the step of `now`.

It is one step at most, however much is spent. A Hostile shop and a Revered one are never raised. (A Hostile shop sells
nothing, so a `buy` there is a record from before it was; the rows may have one.) No row has a `set` while the shop follows.

`player.standing` and `player.step` equal `now` and `step` of the last step. `player.keys` is every key when `S` is 2 or more, else
the keys whose `reserve` is false: a raise by custom does not bring out what is kept for friends. `player.custom` is `{ "on": false }` and nothing
more when the shop follows a faction at the end. Otherwise it is not graded.

## `haggle.jsonl` (MKT-03)

| Field | Type | Meaning |
|---|---|---|
| `shop` | object | `id`, `standing` (whole number, custom switched off), `haggle` (object or null): any of `on`, `tries`, `most`, `dc`, as the record holds them |
| `day` | number or null | the campaign's day. Null: no days are counted |
| `past` | list | the tries before, in order: `hero` (id), `way` (or null: a line from before 3.9), `success`, `attitude` (what it left), `day` (number, or null when no days are counted) |
| `ask` | object | `hero`, `way` (text), `mod` (the bonus), `faces` (two numbers 1 to 20: what the dice will show, the second used only when two are rolled) |
| `door` | object | before the try: `open`, `why` (text or null), `attitude`, `tried`, `triesLeft`, `dc`, `advantage`, `shut` (list of the ways that are shut by a failure today, in the order persuasion, intimidation, deception) |
| `result` | object | `ok`, `why` (null when ok), `nat`, `roll`, `success`, `attitude` |
| `event` | object or null | the record of this try, as in `log`; null when it was refused |
| `after` | object | the door once more, with `event` counted: `open`, `why`, `attitude`, `tried`, `triesLeft`, `shut` |
| `log` | list | the records of `past` |

**The truth.** The ways are `persuasion`, `intimidation`, `deception`.

1. **The limits.** `on` is false only when `haggle.on` is false. `tries` is `held(round(x), 1, 10)`, 3 when missing. `most` is
   `held(round(x), 0, 30)`, 20 when missing. `dc` is `held(round(x), 5, 30)`, 15 when missing: the SRD's default for an Influence check. "Missing" is null,
   or no such field; no row holds text.
2. **Today's tries** are those of `past` by this hero whose `day` equals `day`; with `day` null, all of this hero's.
   `tried` is how many, `triesLeft = max(0, tries - tried)`. Other heroes' tries never count.
3. `attitude` is that of this hero's last entry in `past`, on any day, but not more than `most`; 0 with none; and 0 when `on` is false.
4. `shut` holds each way this hero lost by today (`success` false). A null `way` is `persuasion`.
5. `why` is the first that holds, and `open` is true when none does: `"off"` (`on` is false); `"regard"` (the step of `standing` does not haggle);
   `"floor"` (`attitude >= most`); `"caught"` (`deception` is in `shut`); `"tries"` (`triesLeft` is 0); `"ways"` (all three are in `shut`).
6. `advantage` is true when the step is Friendly or Revered.
7. **The try.** Refused with `why` `"way"` when the way is none of the three; else with the door's `why` when it is not open; else with
   `"failed"` when the way is in `shut`. Refused: `ok` false, `nat`, `roll` and `success` null, `attitude` the door's, `event` null, `after` as `door`.
8. Otherwise `nat` is the higher of the two faces with Advantage and the first without; `roll = nat + mod`; `success` is `roll >= dc`. A 20 or a 1 on the
   die is nothing special.
9. `attitude`: won, `now + 5 + floor(nat / 5)`; lost, `now - 5`, or `now - 10` by `intimidation`; `now` is the door's. The result is
   `min(most, max(-15, that))`.
10. `event.type` is `"haggle"`, `characterId` the hero, and the payload has `shopId`, `roll`, `dc`, `success`, `attitude` and `way` as above, and `day` when it is not
    null. `after` is rules 2 to 5 with this try as the last entry of `past`.

## `ripples.jsonl` (MKT-04)

| Field | Type | Meaning |
|---|---|---|
| `factions` | list | each: `id`, `name`, `standing` (whole number, -10 to 10), `public`, `ties` (list of `to` (a faction's id), `words`, `way` (`"out"`, `"in"`, `"both"`), `feeling`) |
| `day` | number | the campaign's day |
| `steps` | list | each a change, with its answer |
| `player_told` | true or false | whether the campaign as the server sends it to a player has a field `ripples` |

| `do` | Fields | What it is |
|---|---|---|
| `"stand"` | `faction`, `value` | the DM sets a standing |
| `"both"` | `sets`: list of `faction`, `value` | several standings set in one save, as a clock that strikes does |
| `"answer"` | `from`, `to`, `by`, `yes` | the DM accepts (`yes` true) or leaves the suggestion shown with that `by` |
| `"cut"` | `faction`, `to` | every tie `faction` has to `to` is removed |
| `"remove"` | `faction` | the faction is removed |

Each step's answer: `standings` (id to number, every faction there is), `suggested` (list of `from`, `to`, `moved`, `by`, `value`; its order is not
promised), `done` (for `"answer"`: true or false; else null), `event` (for `"answer"`: the record that would be logged, or null; else null).

**The truth.** Keep `moved[from, to]`, which starts empty.

1. The **pull** between two factions is the sum of the `feeling` of every tie between them, on either one's list and whatever its `way`, each first made
   `held(round(feeling), -2, 2)`; and the sum is `held(sum, -2, 2)`. No tie: 0.
2. `stand` and `both`: with `delta = new - old` for each faction, and the ties as they are, every other faction `to` whose pull with it is not 0 gets
   `moved[from, to] += delta`. When that comes to 0 the entry goes. `both` counts each faction's change by itself, all at once.
3. **What is suggested**, for each entry: `x = trunc(moved * pull / 4)`, with the pull as it is now. `value = held(standing of to + x, -10, 10)`;
   `by = value - standing of to`. It is in the list when `by` is not 0. An entry that is not in the list is kept, and can come later.
4. `answer`: when no entry is in the list for `from` and `to`, `done` is false and nothing changes. With `yes` false: the entry goes, no standing moves,
   `done` is true, whatever `by` says. With `yes` true: when the `by` given is not the one in the list, `done` is false and nothing changes; else the standing of `to`
   becomes `value`, the entry goes, `done` is true. **An accepted change ripples no further**: it adds to no entry.
5. `event` is null unless a standing was accepted. Then `type` is `"faction_standing"`, and the payload has `factionId` (`to`), `value`, `public` (that faction's) and `day`,
   and no field that holds a faction's name.
6. `cut`: the pull changes, entries stay. `remove`: every entry from or to it goes, at that step. (The names of removed factions stay in others' ties
   and mean nothing.)
7. `player_told` is false.

*Worked,* `x` for: pull 2 and `moved` 4: 2. `moved` 3: 1. `moved` 1: 0. Pull 1 and 4: 1. Pull -1 and -4: 1. Pull 1 and -3: 0.

The command asks the server about the campaign with every tie taken off, since a tie's names are looked up in files.

## `steps.jsonl` (MKT-05)

| Field | Type | Meaning |
|---|---|---|
| `value` | any | the standing on a faction: a whole number, or in some rows a part of one, a number past 10, null, or text that is no number |
| `words` | text | what the app calls it |
| `story` | text | the Story's own line for a change to it, of a faction with no name given |
| `chart_dm`, `chart_player` | text | the note beside a public faction's bar, in the DM's chart and in a player's |
| `tie` | text or null | the words of the tie between the faction and the party in the web of ties. Null: there is none |

**The truth.** With `n` and the step from the table above, and `signed` = `"0"`, or `n` with its sign (`"+3"`, `"-7"`): `words` is
`"<step> (<signed>)"`, such as `"Friendly (+3)"`. `story` is `"A faction: "` and then `words`. `chart_dm` and `chart_player` are the step alone. `tie` is
`"stands at <words> with"`; null when `value` is 0; and graded only when `value` is a whole number from -10 to 10.

## What a unit is

A unit is one line. Nothing is drawn at random and no unit depends on another. A second run on the same commit makes the same units again, so
runs must not be added together: n is the number of distinct lines of one run. Two lines are the same unit when their cases agree; the
command writes no two that are the same, and the grader may void the run for it.

| File | Requirement | Same unit when these agree | At least |
|---|---|---|---|
| `shelf_days.jsonl` | MKT-01 | `shop`, `sales`, the days of `looks` | 40 |
| `price_again.jsonl` | MKT-01 | `shop` | 20 |
| `demand.jsonl` | MKT-02 | everything but `answer`, `log` | 40 |
| `round_trip.jsonl` | MKT-02 | everything but `paid`, `cost`, `offers`, `log` | 24 |
| `regard.jsonl` | MKT-02 | `shop`, the steps without their answers | 32 |
| `haggle.jsonl` | MKT-03 | `shop`, `day`, `past`, `ask` | 60 |
| `ripples.jsonl` | MKT-04 | `factions`, the steps without their answers | 36 |
| `steps.jsonl` | MKT-05 | `value` | 26 |

`id` is never part of it. Inside those numbers the cases hold at least the following, each worked out from the case and
the rules above and never from an answer of the app:

- `shelf_days.jsonl`: 8 lines for each size; 20 where the truth of `left` for some row rises between two looks; 8 whose looks go back to an
  earlier day, and in 6 of them the truth of `left` falls with it; 6 with a look at `day` null; 6 with a sale of a day after a look; 6 with more
  sales of a row than its count; 4 with a sale whose day is null, part of a day, below 0 or text (each once); 8 with `old` sales; 12 with a magic
  row of chance 0.5, 0.15 or 0.05 that a cart passed by at least once and, by the last look, 6 of them brought back; 4 with a row that never comes
  back (a legendary, an artifact, one of no rarity); 2 with a look past day 5000.
- `price_again.jsonl`: 14 offered, for each way of lacking one of the three fields; 6 not offered, 2 of them for `priced`; every `type`; 4 with a row no book has; 4 with a
  thing found by `name` or by `replaces`; 4 with a potion or ammunition; 2 with a Spell Scroll.
- `demand.jsonl`: 24 whose `demand` by the rules is above 1, and 16 of them where `priceCp` is not what it would be at `demand` 1; 4 at the most
  (`steps` over 100); 6 where the same purchases are one to nine days old and 4 where they are ten or more; 4 each of: another region, another thing, another shop in the region, an `old`
  purchase, a purchase of a later day; 3 with no region and 2 with no campaign; every step but Hostile; 8 with an `attitude` that is not 0.
- `round_trip.jsonl`: 8 sold at a `regionMod` of 2, 4 of them bought at 0.5; 8 with `n` of 5 or more; 6 at `attitude` 20 and Revered; 6 with a price
  under 10 copper.
- `regard.jsonl`: 14 with a raise by the rules, from each of the three steps and in each size; 3 one copper short of the mark and 3 on it exactly; 4 with three times the mark
  spent; 5 with a `set` after a raise; 4 with `custom` off, 2 of them on again; 4 that follow a faction with the mark spent, 2 of them let go after; 3 Hostile and 2 Revered; 4 with `old`
  purchases that would have been enough; 6 `made` `"3.8"`; 6 raised to Friendly with a row in `reserve`; 4 with purchases by two heroes that only together
  reach the mark.
- `haggle.jsonl`: 12 accepted tries by each way, 5 won and 5 lost of each; each refusal `"off"`, `"regard"`, `"floor"`, `"caught"`, `"tries"`, `"ways"`,
  `"failed"`, `"way"` at least twice; 8 with a `dc` the DM set, 4 of them where 15 would have gone the other way; 6 with Advantage, 3 of them where the second
  die decides; 4 failed yesterday by the way asked today; 3 with another hero's failure today; 3 with a null `way`; 3 with `day` null; 3 lost at an attitude of -10 or
  lower; 3 with limits out of bounds.
- `ripples.jsonl`: 20 with a suggestion by the rules, 8 of them below 0 and 6 for a pull below 0; 10 accepted and 6 left; 6 where the second
  faction is tied to a third and an accepted change, by itself, would have moved it; 4 where small changes only add up to a suggestion together; 4 where a
  change is taken back; 4 with an answer whose `by` is not the one shown, or to nothing; 4 held at 10 or -10; 3 with `both`; 3 with `cut` or `remove`; 4 with ties on both records;
  4 whose only tie is on the other's record; 3 with a feeling past 2.
- `steps.jsonl`: every whole number from -10 to 10, and 5 other values.

If a line above asks for something the grader reads another way, the grader's reading goes in its notes and the builder answers in an amendment.

## How to see it fail

Set `G2_BREAK` to one of five words and run the command. It then breaks one thing on purpose, between the case and the shipped code
or between the shipped code and the file, writes the same files with the same cases, and sets `break` in the manifest.

| `G2_BREAK` | Requirement | What is broken | What a lane should see |
|---|---|---|---|
| `restock` | MKT-01 | every look is asked with the day of the first look, and `after` is the stock from before the tap | in `shelf_days.jsonl`, every line where the truth of `left` is not the same on all its looks; in `price_again.jsonl`, every offered line whose prices change |
| `demand` | MKT-02 | the price and the regard are asked with an empty Story, and `cost` is written as twice what was paid | every line with `demand` above 1 where the price moves; every line of `round_trip.jsonl`; every raise in `regard.jsonl` |
| `haggle` | MKT-03 | the try is asked with none of the past tries, and as Persuasion whatever the way | refusals for tries, a lie and a failed way are accepted; `way` in `event` is wrong |
| `ripples` | MKT-04 | `suggested` is written empty and an answer is thrown away | every line with a suggestion |
| `steps` | MKT-05 | every place is asked about the number with its sign turned | every value but those in -1 to 1 has the wrong step; every value but 0 has the wrong words |

A broken run writes all eight files; the files of the other requirements are the same as in a sound run.

## How the builder shows it works

Beside the five switches, a fault of the app itself must reach the grader as wrong lines and never as a run that did not finish. The project's own
test `tests/test_g2_collect.py` (which the lane does not read) runs the command on a scratch copy of the tree with one thing in the app changed, for each of
these, and checks that it exits 0, writes every line, and that lines of the named file differ from the sound run:

| Change in the scratch copy | File that must differ |
|---|---|
| `leftNow()` never lets a cart come | `shelf_days` |
| `leftNow()` throws | `shelf_days`, each line with `app_error` |
| `priceAgain()` gives the shop back as it was | `price_again` |
| `demandFor()` answers a factor of 1 | `demand`, `round_trip` |
| `carry()` ignores the price paid | `round_trip` |
| `regardNow()` never raises, or raises by two steps | `regard` |
| `redact_shop()` lets `custom` through, or sends `reserve` rows to all | `regard` |
| `haggleDoor()` opens every way | `haggle` |
| `rippling()` ripples an accepted change on | `ripples` |
| `redact_campaign()` keeps `ripples` | `ripples` |
| `standingWords()` gives the number alone | `steps` |

The test needs no browser. The command and its python part are read by a reviewer for the one thing no lane can see: that they hold no copy of a rule.

## What the command does by itself

A fault in these steps of a screen's own code would not show here; the project's browser tests hold them.

| In the rows | Built by the command | From the shipped code |
|---|---|---|
| A shop | the bare record, from the case; for `regard.jsonl` with `made` `"3.9"` the app's `makeShop()` with fixed dice, its `id`, `standing` and `stock` then set by the case | |
| A campaign | the bare record: id, day, one or two regions, factions | `hereOf()` reads it |
| `left`, `next` | | `standing()` in `stock.js`, `nextCart()` |
| `price_again.jsonl` | | `wasPricedBefore()`, `priceAgain()`, `loadCatalog()` |
| Prices | | `askingPrice()` |
| The pack | the entry is made as the counter makes it: from the shelf's row and the price asked | `carry()`, then `offerFor()` |
| The DM's changes | the coin counted so far is `spent` of `regardNow()`, as the desk reads it | `setRegard()`, `setCustom()`, `followFaction()`, `regardNow()` |
| A try | the two faces, handed over as the dice | `haggleDoor()`, `tryHaggle()` |
| A change of standing | `both`, `cut` and `remove`: a change function of the command's own, handed to `rippling()` as every save of a campaign is | `standAt()`, `rippling()`, `ripplesOf()`, `answering()` |
| `steps.jsonl` | a campaign of one public faction | `standingWords()`, `describe()`, `buildMetric()`, `readWorld()` |
| What a player is sent | a player's seat | `redact_shop()`, `redact_campaign()`, through `tools/g2_collect.py` |

## What the builder does not promise

- **The screens.** That the counter, the desk, the Deck, the World book, the search, a map's pin and the Party screen draw what these functions say is
  checked by the project's browser tests. For MKT-05 this lane sees the words themselves and four of the places.
- **Which goods a new shop has**, and any new goods after it opened: a cart brings back what was sold and nothing else.
- **Whether a purchase in the Story really happened.** The server takes a player's word for it.
- **Two devices at once.** The functions are the same on both; the save that settles a race is not under test.
- **A magic weapon made on a base** (`askMade`), and gems and art, which are sold at full worth and never bought in a shop.
- **Time and host.** Nothing depends on the clock, the network or the host; only `g2-manifest.json` differs between two runs.

## Amendments

Each one: the date and time, who wrote it, whether counted data existed, what changed, why, and what it moves.

### Amendment 1: 2026-12-25T02:19+00:00, TMP-15 (builder), before any 3.9 code

No counted data exists: `foundry-gym/series/G2.json` is not there. No line of 3.9 code was written, and no collector. It
answers `G2-grader-notes.md`. Where this amendment and the text above differ, this one holds.

**What this moves.** This file (so its pin), and `docs/foundry/research/3.9-design.md`, which the lane does not read. In the
lane and its prereg: Q0's least numbers, Q1 to Q3 are graded now, a sale's day in `shelf_days`, the player's side of
`regard`, and the coverage lines marked **least** below.

**Q0. `"ways"`.** Rule 5 of `haggle.jsonl` keeps its order, and `"caught"` stands before `"ways"`. So `"ways"` is never the
answer: it is struck from rule 5 and from the refusals the cases must hold. **Least**, in its place: 2 refused lines where this
hero lost by all three ways that day. Their `why` is `"caught"`, unless `"off"`, `"regard"` or `"floor"` holds before it.

**Q1. A purchase whose day is no whole number.** A day is a **whole number** when it is a number with no part after the point
(so -5 is one, and 2.5, `"3"`, true and null are not).

- `demand.jsonl`: an entry of `bought` whose `day` is not a whole number adds nothing to `steps`. One below 0 is a day like
  any other: `age = campaign.day - day`. With `campaign` null, `demand` is 1 whatever the days are.
- `shelf_days.jsonl`: rule 1 becomes: *the day of a sale is `max(0, day)` when it is a whole number. A sale with any other day
  is left out: it takes nothing off the shelf and no cart brings it back.* Rules 2 to 5 are worked out over the sales that are left. Rule 6
  (a look with `day` null: the campaign counts no days) counts **every** sale of the row, whatever its day.
- `regard.jsonl` asks no day: such a purchase counts as coin spent like any other.
- **Least:** `demand` 2 lines with such a purchase of the same thing in the same region; in `shelf_days` the 4 lines of sales with
  a day that is null, part of a day, below 0 or text stay as asked, and in the three that are left out some dated look has another `left` than if the
  sale had counted.

**Q2. `ripples.jsonl`.** `value` of a `stand` and of each entry of `both` is a number, and is made `held(round(value), -10, 10)` before anything
else; `delta` and `standings` use that. When `both` sets one faction more than once the last one counts and the others are as
if not there: `delta` is that value less the standing from before the save, once. A `stand`, or an entry of `both`, for a faction that
is not there changes nothing and suggests nothing; the other entries of the `both` count as they are. A `delta` of 0 adds no entry.
**Least:** 2 lines with a value past 10 or below -10, 1 with one faction set twice, 1 with a faction that is not there.

**Q3. `steps.jsonl`, and every regard and standing.** Text is not a number, whatever stands in it, and nor are true and false: they
read as no standing, so `n` is 0. `"3"` gives `"Neutral (0)"`, and `chart_dm` and `chart_player` `"Neutral"`. `tie` of such a line is not graded, as above. **Least:** 1 of
the 5 other values is text that reads as a number.

**Q4. `regard.jsonl`: what a player is sent.** A player is never sent `custom`, nor how much coin the party has spent when the DM last
spoke, whether or not the shop follows a faction. A phone cannot work the raise out without them, so **the server says the regard
in effect**: the shop as a player is sent it has a field `regard`, `now` of the rules above and nothing else, worked out by the server from the shop's
record and the purchases in the Story. The DM, and an app with no table, are sent the record as it is, with `custom` and no `regard`.

- `player.standing` and `player.step` stay as they are: `now` and `step` of the last step, given by the same shipped function from the shop as
  sent. The function takes `regard` as it stands and counts no coin again.
- `player.custom` is **null in every line**. (`{ "on": false }` for a shop that follows a faction is struck.)
- Two new fields of `player`: `regard` (number or null: the field as sent) and `fields` (list of text: the name of every field of
  the shop as sent, order not promised). One new field of the line: `record_fields` (list of text: the name of every field on the DM's record at the end).
- The truth: `regard` equals `now` of the last step. `fields` is `record_fields` less `factionId` and `custom`, and `regard` with them, and nothing more.
- The server is handed the row's `log` as its Story. In a run with `G2_BREAK` `demand` it is handed an empty one, as the app is.
- This is not a secret that the Story keeps as well: a player reads each purchase there with its price, as today. What is refused is the
  shop's own count, and with it whether the DM switched custom off.

**Q5. A purchase with a `day` where `campaign` is null.** As the grader reads it: a record has a `day` only when there is a campaign, and the record is not held to the case's `day`.

**Q6. A shop that is not offered.** `after`, `changed`, `unknown`, `offered_after` and `twice_same` are all null.

**Q7. What a case does not say.** As the grader reads it: a record is held to what its case says, and for the rest to the form under "`log`". A
field that is taken off, or that the contract says is not there, may be missing or null. The `event` of `ripples.jsonl` has `characterId` null. `good` is always that of the record's own `item`.

**The SRD, S1 to S5.** What the SRD says is quoted from `app/data/compendium/glossary.json`; the rest is **this app's own choice**, and the DM may rule otherwise at the table.

| Point | The SRD | This app's own choice |
|---|---|---|
| S1, the DC | "a default DC equal to 15 or the monster's Intelligence score, whichever is higher" | 15 for every keeper, for a keeper has no Intelligence score here; and the DM's own number, 5 to 30. "The SRD's default" in rule 1 means this |
| S2, a way that failed | "you must wait 24 hours (or a duration set by the GM) before urging it in the same way again" | the campaign's day stands for the 24 hours; with no days counted the way stays shut |
| S2, more of haggling | nothing | that haggling is by three ways, the number of tries, 5% and more for a win, 5% for a loss, 10% for a failed threat, and that a lie found out ends the day |
| S3, Hostile | "You have Disadvantage on an ability check to influence a Hostile creature" | a Hostile or an Unfriendly keeper does not haggle at all. The SRD has it so for one who is Unwilling: "no ability check is necessary; it doesn't comply" |
| S3, Friendly | "You have Advantage on an ability check to influence a Friendly creature" | that Revered counts as Friendly |
| S4, a thing that is used up | not in the app's data | half price for a potion and for ammunition only. Dust, beads and the like are priced whole, for the data has no mark for them |
| S5, selling | not in the app's data | half of what was paid, times the region's dial of 0.5 to 2, so up to all of it and never more |
| Restocking, demand, good custom, ripples, the five steps and their prices | nothing | all of it |

**The grader's readings and least numbers.** "How the least numbers are read", the table "Added by this prereg" and F1 to F5 are taken as they stand, and are promises of the
command's cases now. For F1: `GYM_RUN_DIR` may be a folder inside a run folder; the command does the same there.

**What 3.11 adds.** A row that has `made` true (a thing the DM made) never comes back, whatever its `kind` and `rarity`. No line of this lane has such a row; G4 grades it.

### Amendment 2: 2026-12-25T03:13+00:00, MGR-1 (manager), before any 3.9 code

No counted data exists, and no 3.9 code or collector. The user had pull requests 1 and 3 merged into this branch after
Amendment 1 was written. Where this and the text above differ, this one holds.

**S4 is changed: a thing that is used up is priced at half, as the SRD has it.** The app priced thirteen of them whole. Beside a
potion (`kind` begins with "Potion") and ammunition, a thing of the books is used up when its id is one of these thirteen:
`bead-of-force`, `bead-of-nourishment`, `dust-of-disappearance`, `dust-of-dryness`, `dust-of-sneezing-and-choking`,
`feather-token-anchor`, `feather-token-bird`, `feather-token-fan`, `feather-token-swan-boat`, `feather-token-tree`,
`feather-token-whip`, `sovereign-glue`, `universal-solvent`. A Spell Scroll keeps its own price, as before, and is not halved.
This is the price the book gives, wherever a rule above asks for it: `price_again.jsonl`, and any price of a shelf made by the
app. **Least:** `price_again` 3 lines with a row that is one of the thirteen, of two rarities. For restocking such a thing is magic of its rarity, as it was.

**A shelf's keys.** `makeShop` and `editShelf` draw a row's `key` at random (8 characters or fewer, a dash, the thing's id), so that a key says
nothing of how much is kept back. No rule reads a key but to tell rows apart. The command draws them as a count, so that two runs write the same rows.

**What the server refuses** (`refuse_counter` in `tools/table.py`) is no part of this lane, and the project's own tests hold it. With 3.9 it has to
know the regard in effect, the three ways, and a price that no counter could ask: a purchase a player writes at more than four
times the price on the shelf is refused, for the coin spent raises a shop's regard.

### Amendment 3: 2026-12-25T04:05+00:00, MGR-1 (manager), after two dev runs, before any counted run

No counted data exists. It answers S6 and Q9 of the grader and two findings of the review (R188, R189). No bar moves.

**S6 is settled by each thing's own text.** `elemental-gem`, `manual-of-golems` and `candle-of-invocation` are one thing each, and using it up destroys it or
ends its magic: they join the thirteen of Amendment 2, so sixteen are priced at half. `necklace-of-fireballs`, `bag-of-beans` and `deck-of-illusions` hold many uses and
stay whole; that is this app's own choice. **Least:** `price_again` holds 1 line with each of the three that join, and 1 with one of the three that stay whole.

**`good` of a name in another script (R188).** Where a name holds a letter outside a to z, `good` is the name with its outer spaces cut and its letters made small.
Every other name keeps the rule it had. **Least:** `demand` 1 line where two things so named are bought in one region and only one makes the asked one dearer.

**Another campaign's sales (R189).** A purchase whose record carries a `campaignId` that is not the campaign's own adds nothing to `demand`. One with no `campaignId` counts, as before. No line of this lane
carries one; the project's own tests hold it.

**Q9.** Amendment 2's "no rule reads a key but to tell rows apart" is corrected: `price_again` looks for the id after the first dash of an old key, and `shelf_days` draws a row's chance from the whole key. Both stand as they were.
