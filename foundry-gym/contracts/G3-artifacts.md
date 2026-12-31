# G3 artifacts: 3.10: a cast is checked, and reaches the DM

The builder writes this file before any code, and takes the word DRAFT out of the first line when it is ready to
be read. The grader reads it, then writes the prereg and the lane from it, and pins this file by its sha256. After
the pin, change it only by adding a dated amendment at the end; the grader pins each one again.

Written 2026-12-25T01:34+00:00 by TMP-12 (builder), before any 3.10 code. No counted data existed.

## What is under test

Toon Anvil 3.10 as it ships in this checkout: the modules under `app/` that a browser loads, and the server's own
functions for what a player may write and is sent (`tools/table.py`). The command below imports those shipped
modules and calls them on fixed cases; it holds no copy of any rule. Seven requirements are sampled, CAST-01 to
CAST-07 of `docs/foundry/ROADMAP.md`:

| Requirement | What must hold | File |
|---|---|---|
| CAST-01 | A casting that needs Concentration asks before what is held is dropped; no changes nothing; yes ends the first | `concentration.jsonl` |
| CAST-02 | A Ritual is cast with no slot, and says how many minutes pass | `rituals.jsonl` |
| CAST-03 | A spell that takes more targets from a bigger slot says how many | `targets.jsonl` |
| CAST-04 | A costly material that is missing warns and does not refuse; one that the spell consumes is used up | `materials.jsonl` |
| CAST-05 | In a fight, a second spell slot on one turn is questioned, and never refused | `turns.jsonl` |
| CAST-06 | Sorcery Points become slots and slots become points, at the book's rates | `points.jsonl` |
| CAST-07 | A cast asks the DM's foes for the save, with the DC; what they fail or make is settled; a player's screen changes no fight and is told no hidden number | `asks.jsonl`, `settled.jsonl`, `server.jsonl` |

## The command

From the checkout's top. It needs `node` (22 or later) and `python3`, both on the host already, and nothing else:
no browser, no network, no server, no package. The runner sets `GYM_RUN_DIR` to the run folder, which exists and is
empty; the command writes every artifact below into that folder and nothing else anywhere in the checkout. It exits
0 when every file was written, and not 0 otherwise (then the folder may be part written and `manifest.json` is
absent). `GYM_RUN_DIR` missing, or not a folder, is an error.

    node tools/g3_collect.mjs

It hands the server's cases to `tools/g3_collect.py`, which imports `tools/table.py` and calls its functions. The
cases are fixed and any die is dealt by a fixed sequence, so two runs on one commit write the same rows
(`manifest.json` aside, which holds the time).

**What the command makes itself**: the heroes, packs, foes, fights and seats of its cases, the die faces, and the
choice of yes or no. **What it takes from the shipped code**: every answer, and every Story record (from
`castEvent()`, `fontEvent()` and `settleAsk()`; the words from `describe()`). It never works out an answer, not
even to compare.

## The artifacts

One row per file the command leaves in the run folder. The grader reads these files and no other part of the
project, except the rules data under `app/data/compendium` (`spells.json`, `classes.json`, `monsters.json`) to work
out the truth.

| File | Format | What it holds |
|---|---|---|
| `manifest.json` | one JSON object | what ran, and how many rows each file has |
| `concentration.jsonl` | one JSON object per line | one casting by a hero who holds a spell, or none |
| `rituals.jsonl` | one JSON object per line | one ask to cast a spell as a Ritual |
| `targets.jsonl` | one JSON object per line | one spell from one slot, and the number of targets |
| `materials.jsonl` | one JSON object per line | one costly spell and one pack |
| `turns.jsonl` | one JSON object per line | one hero, and a script of castings over turns |
| `points.jsonl` | one JSON object per line | one sorcerer, and a script of conversions |
| `asks.jsonl` | one JSON object per line | one casting, and what the DM is asked |
| `settled.jsonl` | one JSON object per line | one ask in one fight: the saves and the hit points |
| `server.jsonl` | one JSON object per line | one question to the server's functions |

Words used in every file. An **ability** is one of `"str"`, `"dex"`, `"con"`, `"int"`, `"wis"`, `"cha"`. A **spell
id** is the `id` of an entry in `spells.json`, a **class id** of one in `classes.json`, a **monster id** of one in
`monsters.json`. "The spell's level" and the like are the fields of that entry. `id` is text, unique within its
file. Every number is a whole number. A **slots** object has levels as keys (`"1"` to `"9"`, only those the hero has
any of) and `{ "max", "left" }` as values.

**When the app throws.** If a shipped function throws for a case, or is not there, the row is still written, with
its inputs, `null` for each answer (each step's answers, in a script, from the step that threw onwards), and
`app_error`: text, what was thrown. A row with `app_error` is a wrong unit. A row without one does not have the
field. If a whole module cannot be imported, every row it answers for is such a row. The command itself fails (not
0, no `manifest.json`) only when it cannot write, when a data file cannot be read, when `python3` cannot be started,
or when its own cases fall short of "What a unit is".

**How a question is answered.** `castNow()` is asked first with nothing agreed. If it has questions, it is asked
again with their keys agreed ("yes"), from the same hero unless the row says what changed, or not again ("no"). A
question is never a refusal: after "yes" the casting goes through.

### `manifest.json`

| Field | Type | Meaning |
|---|---|---|
| `contract` | text | `"G3"` |
| `version` | text | the content of the `VERSION` file, with no line end |
| `break` | text or null | the value of `G3_BREAK` the run was given (see "How to see it fail"), or null. A run whose `break` is not null is broken on purpose and is never a counted run |
| `rows` | object | file name to the number of lines the command wrote in it, for each of the nine `.jsonl` files |
| `started`, `finished` | text | ISO 8601 times, UTC |

### `concentration.jsonl` (CAST-01)

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"C001"` and so on |
| `held` | text or null | the name of the spell the hero is concentrating on before |
| `spell` | text | spell id of the casting. Never a cantrip |
| `ritual` | bool | cast as a Ritual (only for a spell whose `ritual` is true) |
| `changed` | null or `{ "held" }` | what another device made of the hero between the question and the yes: `held` is then the name held instead, or null for none. Null: nothing changed |
| `asked` | text or null | **answer**: the name in the first question about Concentration, null when there was none |
| `no_changed` | bool or null | **answer**: whether the first asking, which had a question and no yes yet, left a hero that differs from the one before; null when `asked` is null |
| `asked_again` | text or null | **answer**: the name in the question about Concentration that came back after the yes, null when there was none |
| `holds` | text or null | **answer**: what the hero concentrates on when the casting is done |
| `ended` | list of objects | **answer**: each `concentration_broken` record of the casting, as `{ "spell", "to", "why" }` |

The hero can cast the spell and has every slot; no material is in the way. When `asked_again` is not null, that one
is agreed to as well, and `holds` and `ended` are what came of it.

The truth. The casting **needs Concentration** when the spell's `concentration` is true, or `ritual` is true, or
`castingTime` begins with a number followed by "minute" or "hour".

- `asked` is `held` when the casting needs Concentration and `held` is not null, also when it is the same spell; else
  null. `no_changed` is false, or null when `asked` is null.
- `changed` is not null only in rows where the casting needs Concentration and `held` is not null.
- **Now held** is `changed.held` when `changed` is not null, else `held`. `asked_again` is now held when the casting
  needs Concentration, now held is not null, and it is not what was agreed to in `asked`; else null.
- `holds`: when the spell's `concentration` is true, the spell's `name`. Else, when the casting needs Concentration,
  null. Else now held.
- `ended`: when the casting needs Concentration and now held is not null, exactly one,
  `{ "spell": now held, "to": the cast spell's name, "why": "cast" }`; else an empty list.

### `rituals.jsonl` (CAST-02)

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"R001"` and so on |
| `hero` | object | `class` (class id), `level` |
| `spell` | text | spell id, of a spell on that class's list |
| `prepared` | bool | whether the hero has it prepared |
| `slots_left` | text | `"all"` or `"none"`: what the hero has before |
| `can` | bool | **answer**: whether the sheet offers the Ritual |
| `ok` | bool | **answer**: whether the casting went through, every question answered yes |
| `slots_spent` | number or null | **answer**: how many slots, of any level and Pact Magic, are spent after and were not before; null when `ok` is false |
| `level` | number or null | **answer**: the level it was cast at |
| `minutes` | number or null | **answer**: how many minutes it takes |
| `event` | object or null | **answer**: the payload of the `spell_cast` record: `{ "spell", "level", "ritual", "minutes" }` (other fields may be there) |
| `words` | text or null | **answer**: the Story's sentence for that record |

The truth. `can` and `ok` are true when the spell's `ritual` is true and `prepared` is true, whatever `slots_left` says;
else both are false and the last five answers are null. When true: `slots_spent` 0; `level` the spell's own level;
`minutes` is 10 more than the spell's normal casting time, which is what stands before " or Ritual" in `castingTime`:
`"Action"` is 0 minutes, `"1 minute"` 1, `"10 minutes"` 10, `"1 hour"` 60. `event` has the spell's `name`, that level,
`ritual` true and those minutes. `words` holds the spell's name, the word "ritual" (in any letter case) and the
number of minutes. A Wizard's Ritual from a book, unprepared, is not promised, and no row is an unprepared Wizard's.

### `targets.jsonl` (CAST-03)

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"T001"` and so on |
| `spell` | text | spell id |
| `slot_level` | number | the level of the slot, the spell's own or higher, at most 9 |
| `count` | number or null | **answer**: how many targets |
| `words` | text | **answer**: what stands beside that slot in the choice |
| `event_targets` | number or null | **answer**: `targets` in the payload of the `spell_cast` record; null when it has none |

The truth. With `up = slot_level - the spell's level`:

- **1 + up**: `animal-friendship`, `banishment`, `blindness-deafness`, `charm-monster`, `charm-person`, `command`,
  `enhance-ability`, `fly`, `freedom-of-movement`, `gaseous-form`, `heroism`, `hideous-laughter`, `hold-monster`,
  `hold-person`, `invisibility`, `jump`, `longstrider`, `spider-climb`.
- **3 + up**: `bane`, `bless`. **4 + up**: `chain-lightning`.
- **null**, no number promised: `cure-wounds`, `fireball`, `magic-missile`, `scorching-ray`, `burning-hands`,
  `shatter`, `lightning-bolt`, `cone-of-cold`, `blight`, `disintegrate`, `thunderwave`, `inflict-wounds`.

No other spell has a row. `event_targets` equals `count`. When `count` is a number, `words` begins with that number, a
space and `target` or `targets` (`target` when it is 1). When `count` is null, `words` has no such phrase: nothing that
matches `[0-9]+ targets?`.

### `materials.jsonl` (CAST-04)

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"M001"` and so on |
| `spell` | text | spell id, one of the table below |
| `pack` | list of objects | the pack before. Each: `id`, `name`, `kind` (text), `qty` (1 or more), and at most one of `valueGp` (number) and `costCp` (number). No magic item, no two with one `id` |
| `has` | bool | whether the hero has said "I have it: do not ask again" for this spell |
| `ritual`, `free` | bool | cast as a Ritual, or as a feature's free casting. At most one is true; with neither, from a slot |
| `sold` | text or null | the `id` of an entry that another device took from the pack (the whole entry) between the question and the yes; null for none |
| `question` | text or null | **answer**: `"missing"`, `"uses"`, or null for no question about materials |
| `item` | text or null | **answer**: for `"uses"`, the `id` of the entry the question names; else null |
| `question_again` | text or null | **answer**: the same as `question`, for one that came back after the yes; null for none |
| `ok` | bool | **answer**: whether the casting went through once every question had its yes |
| `pack_after` | list of objects | **answer**: each entry of the pack afterwards as `{ "id", "qty" }`, in order |
| `used` | list of objects | **answer**: `used` in the payload of the `spell_cast` record, each `{ "name", "qty" }`; empty when it has none |
| `without` | number | **answer**: how many materials the record says were missing (the length of `without`; 0 when it has none) |

Each spell below asks for one thing. **Thing**: one single object worth the price. **Stuff**: a heap, worth the price as
a whole. Prices are in gold pieces; one is 100 copper pieces.

| Spell id | Level | Names | Price | Consumed | Kind |
|---|---|---|---|---|---|
| `arcane-lock` | 2 | gold dust | 25 | yes | stuff |
| `arcane-sword` | 7 | miniature sword | 250 | no | thing |
| `augury` | 2 | stick, bone, card, token | 25 | no | thing |
| `awaken` | 5 | agate | 1,000 | yes | thing |
| `bless` | 1 | holy symbol | 5 | no | thing |
| `chromatic-orb` | 1 | diamond | 50 | no | thing |
| `circle-of-death` | 6 | black pearl | 500 | no | thing |
| `clairvoyance` | 3 | jeweled horn, glass eye | 100 | no | thing |
| `contingency` | 6 | statuette | 1,500 | no | thing |
| `continual-flame` | 2 | ruby dust, powdered ruby | 50 | yes | stuff |
| `create-undead` | 6 | black onyx | 150 | no | thing |
| `divination` | 4 | incense | 25 | yes | stuff |
| `find-familiar` | 1 | incense | 10 | yes | stuff |
| `find-the-path` | 6 | divination tool, card, rune | 100 | no | thing |
| `forbiddance` | 6 | ruby dust, powdered ruby | 1,000 | no | stuff |
| `forcecage` | 7 | ruby dust, powdered ruby | 1,500 | yes | stuff |
| `gate` | 9 | diamond | 5,000 | no | thing |
| `glyph-of-warding` | 3 | diamond dust, powdered diamond | 200 | yes | stuff |
| `greater-restoration` | 5 | diamond dust, powdered diamond | 100 | yes | stuff |
| `guards-and-wards` | 6 | silver rod | 10 | no | thing |
| `hallow` | 5 | incense | 1,000 | yes | stuff |
| `heroes-feast` | 6 | bowl | 1,000 | yes | thing |
| `holy-aura` | 8 | reliquary | 1,000 | no | thing |
| `identify` | 1 | pearl | 100 | no | thing |
| `illusory-script` | 1 | ink | 10 | yes | stuff |
| `imprisonment` | 9 | statuette | 5,000 | no | thing |
| `instant-summons` | 6 | sapphire | 1,000 | no | thing |
| `magic-circle` | 3 | powdered silver, silver dust | 100 | yes | stuff |
| `magic-jar` | 6 | crystal, reliquary, any entry of kind `"gem"` | 500 | no | thing |
| `magic-mouth` | 2 | jade dust, powdered jade | 10 | yes | stuff |
| `magnificent-mansion` | 7 | miniature door | 15 | no | thing |
| `nondetection` | 3 | diamond dust, powdered diamond | 25 | yes | stuff |
| `planar-binding` | 5 | jewel, any entry of kind `"gem"` | 1,000 | yes | thing |
| `plane-shift` | 7 | metal rod, tuning fork | 250 | no | thing |
| `programmed-illusion` | 6 | jade dust, powdered jade | 25 | no | stuff |
| `project-image` | 7 | statuette | 5 | no | thing |
| `protection-from-evil-and-good` | 1 | holy water | 25 | yes | stuff |
| `raise-dead` | 5 | diamond | 500 | yes | thing |
| `reincarnate` | 5 | rare oil | 1,000 | yes | stuff |
| `resurrection` | 7 | diamond | 1,000 | yes | thing |
| `revivify` | 3 | diamond | 300 | yes | thing |
| `scrying` | 5 | crystal ball, mirror, font | 1,000 | no | thing |
| `sequester` | 7 | gem dust, diamond dust, ruby dust, sapphire dust, emerald dust | 5,000 | yes | stuff |
| `shapechange` | 9 | jade circlet | 1,500 | no | thing |
| `simulacrum` | 7 | ruby dust, powdered ruby | 1,500 | yes | stuff |
| `stoneskin` | 4 | diamond dust, powdered diamond | 100 | yes | stuff |
| `summon-dragon` | 5 | dragon | 500 | no | thing |
| `symbol` | 7 | diamond dust, powdered diamond | 1,000 | yes | stuff |
| `teleportation-circle` | 5 | ink | 50 | yes | stuff |
| `true-resurrection` | 9 | diamond | 25,000 | yes | stuff |
| `true-seeing` | 6 | mushroom powder | 25 | yes | stuff |

The truth, in this order:

1. **Words.** A name, of an entry or in the table, is put in lower case and split into its runs of the letters `a` to
   `z`; a word of four letters or more that ends in `s` but not in `ss` loses that `s`. A name in the table **is in** an
   entry's name when each of its words is one of the entry's words, in any order.
2. **Dust.** When a name in the table has none of the words `dust`, `powder`, `powdered`, it is in no entry whose name
   has one of them. This holds for `any entry of kind "gem"` too.
3. **Fit.** An entry fits when any of the spell's names is in its name, or, where the table says so, its `kind` is
   `"gem"`.
4. **Worth of one unit**, in copper: `valueGp x 100` when `valueGp` is there and over 0; else `costCp` when it is there and
   over 0; else, when the name has a number followed by any spaces and `GP` (in any letter case; commas in the number
   are left out), that number x 100; else not known.
5. **Good enough.** Thing: the worth of one unit is the price or more. Stuff: worth of one unit x `qty` is the price or
   more. Entries are never added together. An entry of unknown worth is good enough.
6. **Which one.** Of the good ones that fit: those of known worth before those of unknown; among the known, the lowest
   worth of one unit; then the first in the pack. None: the material is missing.
7. **How many go**, only when Consumed is yes and one was found. Thing, or unknown worth: 1. Stuff of known worth: the
   price divided by the worth of one unit, rounded up. `qty` falls by that many; at 0 the entry leaves the pack.
   Every other entry stays as it is and where it is.

`question`: `"uses"` with that entry's `id` when Consumed is yes and one was found; `"missing"` when none was found, except
that nothing is asked when Consumed is no and `has` is true; null otherwise. `has` never silences a consumed material.
The second asking is worked out in the same way from the pack without `sold`. `question_again` is that second question
when it was not agreed to the first time: null when the second has the same state and the same `item` as the first,
or when there is none. `pack_after`, `used` and `without` come from the pack without `sold`: `used` is one entry, the
entry's whole `name` and how many went, or empty; `without` is 1 when the material was missing, else 0, and 0 too when
Consumed is no and `has` is true. `sold` is not null only in rows whose first question is `"uses"`. `ok` is always true: nothing here is refused, and `ritual` and `free` change nothing.

### `turns.jsonl` (CAST-05)

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"U001"` and so on |
| `hero` | object | `class` (class id), `level` |
| `steps` | list of objects | the script, in order, on one hero. Each has the inputs and answers below |

Inputs of a step: `do` (`"cast"`, or `"undo"`: the slot was given back with "+1 back" on the sheet); and, for a cast,
`spell` (spell id), `pay` (`"slot"`, `"pact"`, `"free"`, `"ritual"` or `"cantrip"`), `turn` (null, or
`{ "fight", "round", "up", "started" }`: the shared fight as the phone has it; `fight` text or null, `up` the id of whoever's
turn it is), `say` (`"yes"` or `"no"`: the answer to any question) and `reuse` (bool: the keys agreed to earlier in the
script are given with the first asking, as a second device might).

Answers of a cast: `asked` (list of text: the names of the spells in the question about slots that came first, empty when
there was none), `ok` (bool: whether the casting went through in the end), `slots` (how many slots, of any level and Pact
Magic, the hero has left). An undo has only `slots`.

The truth. A **turn key** is there when `turn` is not null, `started` is true and `fight` is not null; it is the three of
`fight`, `round` and `up` together. The hero keeps one list of names, with the turn key it is for; it starts empty.

- A cast **counts** when `pay` is `"slot"` or `"pact"` and there is a turn key.
- `asked`: for a cast that counts, when the list is for the same turn key, the list as it stands (oldest first, a name
  twice when cast twice); else empty. A yes given before covers only the same question, the same turn key with as
  many names; `reuse` therefore changes nothing in the truth, since no later question in a script is ever one that
  had its yes.
- `ok` is false when something was asked and `say` is `"no"`; else true. No row has another question or runs out of slots.
- When `ok`: `"slot"` and `"pact"` take one from `slots`; the others take none. When `ok` and the cast counts: the spell's `name`
  is added to the list if it is for the same turn key, else the list becomes that one name, for this turn key.
- A cast with a slot and no turn key, or one that does not count, leaves the list as it is.
- `"undo"` gives one slot back, adds 1 to `slots`, and empties the list.
- At the start `slots` is all the hero's class and level give: in the class's `progression` in `classes.json`, the row whose
  first cell is the level, the sum of the columns that the second row heads `1` to `9` (`--` is none); for a Warlock, whose table
  has no second heading row, `Spell Slots`.

### `points.jsonl` (CAST-06)

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"P001"` and so on |
| `classes` | list of objects | the hero's classes, each `{ "class", "level" }`: a sorcerer, alone or with one of fighter, wizard, warlock. No subclass, no feat |
| `points_before` | number or null | the Sorcery Points left before; null when the hero has no pool |
| `slots_spent` | object | level to how many of the ordinary slots are spent before; `{}` for none |
| `pact_spent` | number | how many Pact Magic slots are spent before |
| `steps` | list of objects | the script, in order, on one hero |

A step: `do` is `"to points"` (a slot becomes points: `level`, `pact` true or false), `"to slot"` (points become a slot: `level`),
`"spend"` (an ordinary slot of `level` is spent on a spell; one is always left) or `"long rest"`. Its answers: `ok` (bool),
`reason` (text or null), `points` (number or null: the points left), `slots` (a slots object, made slots counted), `pact`
(number: Pact Magic slots left), and `event` (the payload of the Story record as `{ "from", "level", "points" }`, null when the
step is not a conversion or was refused).

The truth. S is the sorcerer level.

- The pool: none when S is 1; else at most S points.
- Ordinary slots: add S and the Wizard level, and read that level's row of the Sorcerer's `progression`, the
  columns headed `1` to `9` in its second row (`--` is none). Fighter and Warlock add nothing. Pact Magic: the Warlock's row, `Spell Slots` many, of `Slot Level`.
- `"to points"`, the refusals in this order: `"no points"` when there is no pool; `"no slot"` when no such slot is left (for
  `pact` true: none is left, or `level` is not its level); `"full"` when the points are at the most. Else the slot is
  spent, and the points rise by `level`, but never over the most. `event`: `"slot"`, the level, the points truly gained.
- `"to slot"`, the refusals in this order: `"no points"` when there is no pool; `"level"` when `level` is not 1 to 5 or S is
  under the least level; `"points"` when there are too few. Else the points fall by the cost, and the slots of that
  level have one more `max` and one more `left`. `event`: `"points"`, the level, the cost.

| Slot level | Cost in points | Least sorcerer level |
|---|---|---|
| 1 | 2 | 2 |
| 2 | 3 | 3 |
| 3 | 5 | 5 |
| 4 | 6 | 7 |
| 5 | 7 | 9 |

- A refusal changes nothing; its `reason` is that word, and `ok` is false. Otherwise `reason` is null.
- `"spend"`: one less `left` at that level. `"long rest"`: points to the most, every made slot gone (`max` as the class gives
  it), every slot and Pact Magic slot back.

### `asks.jsonl` (CAST-07, the player's side)

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"A001"` and so on |
| `hero` | object | `class` (class id), `level`, `score` (the class's spellcasting ability score, everything counted). One class, no subclass, no feat, no feature turned on, no item that changes a number |
| `spell` | text | spell id, on that class's list |
| `slot_level` | number | the slot; 0 for a cantrip |
| `dice` | text | `"high"`: every die shows its highest face; `"low"`: every die shows 1 |
| `ask` | object or null | **answer**: `ask` in the payload of the `spell_cast` record: `{ "spellId", "save", "dc", "half", "damage", "targets" }`, `damage` a list of `{ "amount", "type" }`, `targets` null when it is not there. Null: the record has no `ask` |

The truth. The DC is `8 + proficiency bonus + floor((score - 10) / 2)`; the bonus is 2 at levels 1 to 4, 3 at 5 to 8, 4 at
9 to 12, 5 at 13 to 16, 6 at 17 to 20. The ability is wis for cleric, druid and ranger, int for wizard, cha for bard,
paladin, sorcerer and warlock. `up` is `slot_level` minus the spell's level.

| Spell id | Save | Damage from its own level | More for each `up` | Half on a save |
|---|---|---|---|---|
| `burning-hands` | dex | 3d6 fire | 1d6 | yes |
| `thunderwave` | con | 2d8 thunder | 1d8 | yes |
| `inflict-wounds` | con | 2d10 necrotic | 1d10 | yes |
| `dissonant-whispers` | wis | 3d6 psychic | 1d6 | yes |
| `shatter` | con | 3d8 thunder | 1d8 | yes |
| `mind-spike` | wis | 3d8 psychic | 1d8 | yes |
| `fireball` | dex | 8d6 fire | 1d6 | yes |
| `lightning-bolt` | dex | 8d6 lightning | 1d6 | yes |
| `blight` | con | 8d8 necrotic | 1d8 | yes |
| `ice-storm` | dex | 2d10 bludgeoning, then 4d6 cold | 1d10 bludgeoning | yes |
| `cone-of-cold` | con | 8d8 cold | 1d8 | yes |
| `flame-strike` | dex | 5d6 fire, then 5d6 radiant | 1d6 of each | yes |
| `disintegrate` | dex | 10d6+40 force | 3d6 | no |
| `ice-knife` | dex | 2d6 cold (its first hit, piercing, is not in the ask) | 1d6 cold | no |

- Cantrips: `sacred-flame` dex, d8 radiant; `vicious-mockery` wis, d6 psychic; `acid-splash` dex, d6 acid. One die at hero levels
  1 to 4, two at 5 to 10, three at 11 to 16, four from 17. None on a save.
- No damage, `damage` an empty list, and `half` is not under test: `hold-person`, `hold-monster`, `command`, `fear`,
  `hypnotic-pattern`, `suggestion`, `charm-person`, `hideous-laughter`, `slow`, `polymorph`, `confusion` (wis); `bane`, `banishment`,
  `calm-emotions` (cha); `blindness-deafness`, `levitate`, `ray-of-enfeeblement` (con); `web`, `faerie-fire`, `resilient-sphere` (dex);
  `entangle`, `gust-of-wind` (str).
- `ask` is null: `magic-missile`, `cure-wounds`, `bless`, `fire-bolt`, `haste`, `shield`, `misty-step`, `invisibility`, `aid`, `scorching-ray`,
  `mage-armor`, `sanctuary`.

No other spell has a row. An `amount` is the highest face times the number of dice, or the number of dice, plus the flat
number once. Types are in lower case; two kinds are two entries in the order above. `targets` is the number
`targets.jsonl` defines, null for a spell with none. `spellId` is the spell id.

### `settled.jsonl` (CAST-07, the DM's side)

One `spell_cast` record with a sound `ask`, given to the DM's functions with one fight.

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"S001"` and so on |
| `ask` | object | as in `asks.jsonl`, made by the shipped `castEvent()`. Taken as given here |
| `started` | bool | whether the fight has begun |
| `same_fight` | bool | whether the record's `fightId` is this fight's |
| `answered` | bool | whether the DM has settled this record already |
| `foes` | list of objects | see below, in fight order |
| `open` | bool | **answer**: whether the DM is asked for this record |
| `open_after` | bool or null | **answer**: whether the DM is still asked once it is settled; null when `open` is false |
| `events` | list of objects or null | **answer**: the Story records of the settling as `{ "type", "target", "amount" }`, `amount` null for a `kill`; null when `open` is false |

A foe. Inputs: `row` (text, unique), `name` (text, unique), `monster` (monster id, or null for a foe the DM typed in),
`conditions` (list of names), `hp` (1 or more), `ticked` (bool: whether the DM settles this foe), `said` (null, or `"saved"` or
`"failed"`: the DM's own word, always there for a ticked foe with no `monster`, and then nothing is rolled). Answers: `mod`
(number or null), `mode` (`"normal"`, `"advantage"` or `"disadvantage"`), `fails` (bool), all three given for every foe when `open` is
true, and then, for a ticked one: `faces` (list of the d20 faces rolled), `total` (number or null), `saved` (bool), `landed` (number:
damage after everything) and `hp_after`. Not ticked: `faces` is empty, `total`, `saved` and `landed` are null, `hp_after` equals `hp`.
When `open` is false every answer of a foe is null.

The truth. `open` is `started`, and `same_fight`, and not `answered`. `open_after` is false. For each foe:

- `mod` is `abilities.<save>.save` of the monster; null without one.
- `fails` is true when `ask.save` is `"str"` or `"dex"` and `conditions` holds Paralyzed, Petrified, Stunned or Unconscious.
- **Advantage** when the monster has a trait whose name begins with `Magic Resistance` (no row has a `rakshasa`), or `ask.spellId` is one of
  `charm-monster`, `charm-person`, `dominate-beast`, `dominate-monster`, `dominate-person`, `modify-memory`. **Disadvantage** when
  `ask.save` is `"dex"` and `conditions` holds Restrained. `mode`: both, or neither, is `"normal"`. A foe with no monster has the
  same rules, without the trait. `mode` is given by these rules also when `fails` is true. No other condition in a row
  bends a save, and none has Exhaustion.
- When `said` is there: `faces` empty, `total` null, `saved` is what was said, also when `fails` is true.
- Else, when `fails`: `faces` empty, `total` null, `saved` false.
- Else: `faces` holds one face, or two when `mode` is not `"normal"`, each 1 to 20 (which faces is not promised). `total` is the
  only face, the higher with advantage, the lower with disadvantage, plus `mod`. `saved` is `total >= ask.dc`. A 1 or a 20
  is no more than its number.
- `landed`: for each entry of `ask.damage` by itself: the amount on a failure; on a save, half of it rounded down when
  `ask.half` is true, else 0. Then the monster's defences for that entry's type: immune, 0; resistant, half rounded
  down; vulnerable, doubled (after halving, when both). `landed` is the sum. A defence is a damage type named in
  `immunities`, `resistances` or `vulnerabilities` of the monster: the part before the first `;`, split at commas, letter case
  aside. No monster in a row has a defence said in more words than the type's name. A foe with no monster has none.
- `hp_after` is `hp - landed`, not under 0. No foe has temporary hit points, holds a spell, or is a hero.
- `events`, foe by foe in fight order: for a ticked foe with `landed` over 0, `damage_dealt` with its `name` and `landed` (not cut to
  the hit points it had); and right after it, when `hp_after` is 0, `kill` with its `name`. Nothing else: no record of a save,
  a bonus or a total.

### `server.jsonl` (CAST-07, what a player may do and is told)

| Field | Type | Meaning |
|---|---|---|
| `id` | text | `"V001"` and so on |
| `about` | text | `"write"`, `"read"`, `"cast"` or `"clean"` |
| `who` | text | `"dm"`, `"player"` (holds the hero `ann` and no other; `bo` is held by another player, `free` by nobody) or `"solo"` (no table is open, so nobody is seated) |
| `given` | object | the question, below |
| `answer` | the answer, below | **answer** |

- **`write`**: may this profile write the shared fight? `given`: `{ "exists": bool, "change" }`, `change` text that says what the
  write would alter (for the reader; it bears on nothing). `answer`: bool. The truth: false for `"player"`, always; true
  for the others.
- **`read`**: what is this profile sent of a fight? `given`: `{ "show_hp": bool, "asked": list of record ids, "foes": number }`.
  Every foe in it has `hp`, `xp`, `resistances`, `immunities`, `vulnerabilities`, `conSave`. `answer`: `{ "asked": bool, "secret": list }`: whether the field
  `asked` is anywhere in what is sent, and which of `xp`, `resistances`, `immunities`, `vulnerabilities`, `conSave` are, in that order. The
  truth: for `"player"` false and empty, whatever `show_hp` is; for the others true and all five.
- **`cast`**: may this profile write a `spell_cast` record that asks the DM? `given`: `{ "hero": "ann", "bo" or "free", "ask": bool, "spell": text }`
  (`spell` bears on nothing). `answer`: bool. The truth, for the rows there are: false for `"player"` with `ask` true and the hero
  `bo`, and true for all others. No row is a player with `bo` and `ask` false.
- **`clean`**: what is kept of an `ask` in a player's record? `given`: `{ "ask": the object sent }`. `answer`: the `ask` that is kept, as an
  object with only the fields kept, or null. The truth: null when `save` is not one of the six abilities, or `dc` is not a
  whole number from 1 to 40 (true, false, text and 12.5 are not whole numbers, and no row has a number such as 15.0). Else these fields and no others:
  `save`; `dc`; `half`, true when it was exactly true, else false; `damage`, a list of the entries among the **first three** sent
  that are objects with an `amount` that is a whole number from 0 to 999 and a `type` that is null or one of `acid`,
  `bludgeoning`, `cold`, `fire`, `force`, `lightning`, `necrotic`, `piercing`, `poison`, `psychic`, `radiant`, `slashing`, `thunder`, each cut to those two fields, and
  an empty list when `damage` is not a list; `targets`, only when it is a whole number from 1 to 20; `spellId`, only when
  it is text of 1 to 60 characters, each `a` to `z`, `0` to `9` or `-`. Every `who` here is `"player"`.

## What a unit is

A unit is one line: one fixed case, built by the command from a list written in it. No unit depends on another; a
script is one unit, right only when every step is. A second run on the same commit makes the same units again, not
new ones, so runs must not be added together: n is the number of distinct lines of one run.

Two lines are the same unit when they agree on every input, that is, on everything but `id`, `app_error` and what is
marked as an answer:

| File | Same unit when these agree | At least |
|---|---|---|
| `concentration.jsonl` | `held`, `spell`, `ritual`, `changed` | 36 |
| `rituals.jsonl` | `hero`, `spell`, `prepared`, `slots_left` | 40 |
| `targets.jsonl` | `spell`, `slot_level` | 63 |
| `materials.jsonl` | `spell`, `pack`, `has`, `ritual`, `free`, `sold` | 90 |
| `turns.jsonl` | `hero`, and the inputs of the `steps` | 28 |
| `points.jsonl` | `classes`, `points_before`, `slots_spent`, `pact_spent`, and the inputs of the `steps` | 40 |
| `asks.jsonl` | `hero`, `spell`, `slot_level`, `dice` | 82 |
| `settled.jsonl` | `ask`, `started`, `same_fight`, `answered`, and the inputs of the `foes` | 40 |
| `server.jsonl` | `about`, `who`, `given` | 50 |

The command writes no two lines that are the same unit; a file that has two is a fault of the command, and the
grader may void the run for it. Every least number, here and below, counts what the case was **built to ask**, from its
inputs; the command never looks at an answer to count. Inside the least numbers the run holds at least:

- `concentration.jsonl`: 12 where a spell with `concentration` true meets one held; 2 where it is the same spell; 4 Rituals and 4 long
  castings of a spell with `concentration` false, with one held; 8 of a spell that needs none, with one held; 4 with
  nothing held; 4 with `changed`, of which 2 to another name and 1 to null.
- `rituals.jsonl`: each of the 29 spells whose `ritual` is true, prepared, at least once; 14 with `slots_left` `"none"`; 6 not
  prepared; 5 of a spell whose `ritual` is false.
- `targets.jsonl`: each of the 21 spells with a number at its own level and at one level higher where there is one, and
  9 more at two or more higher; each of the 12 without a number once.
- `materials.jsonl`: each of the 51 spells once with nothing that fits and `has` false; 25 where a consumed material is there,
  of which 6 stuff that takes more than one and 4 of a stack that is not emptied; 6 where it is there and not
  consumed; 5 with one that fits and is worth too little; 4 with two good ones of different worth; 3 of unknown worth; 3 with
  dust where a stone is asked; 3 with `has` true; 3 with `sold`; 2 with `ritual`, 2 with `free`.
- `turns.jsonl`: 10 with two slots on one turn key; 4 with a `"no"`; 4 with three slots on one turn key; 4 with a slot on the hero's own
  turn and one on another's in the same round; 3 with the same `up` in the next round; 6 with a cantrip, a Ritual or a
  free casting between; 3 with `turn` null, 2 not `started`, 2 with `fight` null; 2 with an undo; 2 with Pact Magic; 3 with `reuse`.
- `points.jsonl`: each of the five levels made, by a hero of the least sorcerer level; each level 1 to 5 turned into points;
  each refusal three times (`"no points"` twice in each direction); 4 where points are lost to the most; 6 with a second
  class; 3 with Pact Magic; 5 with a made slot, then a long rest; 4 with a made slot, then a spend at that level.
- `asks.jsonl`: each of the 14 spells with damage `"high"` and `"low"`, and at a higher slot; each of
  the 3 cantrips at two hero levels; each of the 22 without damage and the 12 with null once.
- `settled.jsonl`: 12 with two or more ticked foes; 6 with Magic Resistance; 5 that fail by a condition; 4 Restrained against `"dex"`; 2
  with both; 4 immune, 4 resistant, 3 vulnerable; 4 with two kinds of damage; 4 with no damage; 5 with a foe with no
  monster; 3 with `said` for one that has a monster; 3 with a foe not ticked; 6 not `open`, two for each cause.
- `server.jsonl`: 6 `write`, 4 of them the player's; 6 `read`, 4 of them the player's; 8 `cast`, 3 refused; 26 `clean`, of which 10 null, and
  each limit (`dc` 1, 40, 0, 41; `amount` 0, 999, 1000; `targets` 1, 20, 0, 21) once.

## What the builder does not promise

- **The screens.** The command opens no browser. That one sheet shows the questions, that "Not now" closes it, that the
  Stage draws its card and its note for a Ritual, and that all of it fits 360 px is checked by the project's browser
  tests, not here.
- **The way over the wire.** `server.jsonl` calls the functions; no request goes over a socket. That the two routes call them
  is the project's server test.
- **Two windows of the DM.** Which one is first is the server's edit number, not seen here.
- **Other spells.** Only the ones named in each part are promised. The five spells with two costly parts or a price for each
  of several (*Astral Projection*, *Clone*, *Legend Lore*, *Secret Chest*, *Warding Bond*) have no row, nor has *Gentle Repose*.
- **What a spell does after the first save**, and any condition it brings: the app names it, the DM presses it.
- **Exact words**, except where a part says what they must hold. **Which faces** a d20 shows.
- **Short rests** and Sorcerous Restoration; subclass features that change a DC or a die.
- **Whether two sentences of the 2024 rules, "one spell slot a turn" and "a long casting needs Concentration", are in the
  repository's data.** They are not; the rules above state them.
- **Time and host.** Nothing depends on the clock, the network or the host; only `manifest.json` differs between two
  runs. Field order inside a line is not promised. A line may carry fields this contract does not name; the grader
  ignores them.

## How to see it fail

Set `G3_BREAK` to one of the seven words below and run the command. It then breaks one thing on purpose, between
the case and the shipped code or between the shipped code and the file, writes the same files with the same inputs
and the same number of rows, and sets `manifest.json`'s `break` to the word. Files of other requirements are as without it.
Any other value of `G3_BREAK` that is not empty makes the command stop with an error and write nothing.

| `G3_BREAK` | Requirement | What is broken | What a lane should see |
|---|---|---|---|
| `concentration` | CAST-01 | the hero is handed over holding nothing, while `held` still says what they hold | no question, nothing ended, in every row with something held that a casting should end; a spell that should go on being held is gone |
| `ritual` | CAST-02 | the Ritual is asked for as a common casting from a slot, with the spell prepared | a slot spent or none left, no minutes, no Ritual in the record; the unprepared go through |
| `targets` | CAST-03 | the slot handed over is always the spell's own level | `count` does not grow |
| `materials` | CAST-04 | the pack is handed over empty and written back as it was | every material missing, nothing used up |
| `turn` | CAST-05 | no turn is handed over | nothing is ever asked, and a "no" goes through |
| `points` | CAST-06 | each conversion's answer is thrown away: `ok` is written true and the hero as before the step | points and slots do not move; refusals are gone |
| `ask` | CAST-07 | the record's `ask` is taken out before it is written to `asks.jsonl`; in `settled.jsonl` every ticked foe is handed over as having made its save; in `server.jsonl` the player is asked for as the DM, and `clean` gives back what was sent | no ask; foes that failed have saved; a player writes the fight and reads the secrets |

A break of the app must show in the same way: with `castNow()` made to ask nothing, `MADE` given the 2014 costs, or `redact_encounter`
no longer dropping `asked`, rows of that requirement are wrong, and the command still ends 0.

## Amendments

None yet. Each one: the date and time, who wrote it, whether counted data existed, what changed and why.

### Amendment 1: 2026-12-25T02:19+00:00, TMP-15 (builder), before any 3.10 code

No counted data exists: `foundry-gym/series/G3.json` is not there. No line of 3.10 code was written, and no collector. It
answers `G3-grader-notes.md`. ("None yet" above is from before it.) Where this amendment and the text above differ, this one holds.

**What this moves.** This file (so its pin), and `docs/foundry/research/3.10-design.md`, which the lane does not read. In the lane and its
prereg: Q1 to Q11 are graded now, `settled.jsonl` has new fields, `circle-of-death` has other names, and there are coverage lines marked **least**.

**Q12. The two fields named `pact`.** The input of a `"to points"` step is **`by_pact`** (true: a Pact Magic slot is given up; false: an ordinary
one). It is on every `"to points"` step and on no other, and is part of "same unit". `pact` is the answer, on every step: the Pact Magic
slots left. Where "The truth" says "for `pact` true" it means `by_pact`.

**Q1. Plant Growth** (`concentration.jsonl`). `castingTime` names two times, "Action (Overgrowth) or 8 hours (Enrichment)", and is the only one that does. The
app casts the first, Overgrowth, so by the rule as it stands the casting needs no Concentration, and a line with it is graded so. The Enrichment is
not offered as a casting; the sheet says that its 8 hours need Concentration.

**Q2. A price in a name** (`materials.jsonl`, rule 4). The price is the **first** place in the name, from the left, that fits
`[0-9][0-9,]*(\.[0-9]+)?`, then any spaces, then `GP` in any letter case with no letter after it. The commas are left out, and the worth is
`floor(number x 100 + 0.5)` copper: `2.5 GP` is 250. When that is 0 the worth is not known. No name has a number that begins with a point.

**Q3. Circle of Death.** Its text asks for "the powder of a crushed black pearl worth 500+ GP", so the powder is the thing asked for. Its row in the table
becomes: names `black pearl powder`, `powdered black pearl`, `black pearl dust`, `crushed black pearl`; price 500; consumed no; kind thing (the powder of one
pearl). Rules 1 to 7 are as they stand. So "Powdered black pearl" and "Powder of a crushed black pearl" fit, and a whole "Black Pearl" does **not**: as with *Stoneskin* and a whole
diamond, the sheet warns and the table decides.

**Q4. A yes that comes again** (`turns.jsonl`). A question is known by its turn key and the number of names in the list. A cast that counts,
with `reuse` true, asks nothing when a question with the same two had `say` `"yes"` earlier in the script, also when an undo stands between: `asked` is empty and `ok` true. With `reuse` false, or when no such
question had its yes, the rules are as they stand.

**Q5 to Q10. `settled.jsonl` follows the SRD** where the app's data states a rule. The texts are in `spells.json`, `conditions.json` and the `traits` of `monsters.json`. **The type** of a
foe is the monster's `type`; a **trait** is an entry of its `traits`, by `name`. A foe with no monster has neither.

New fields of a foe. Input: `hp_max` (whole number, `hp` or more). Answers: `healed` (number: hit points regained; null where `landed` is null), `stays` (object or null, Q10) and `leaves` (list
of text, below; null when `open` is false). The truth, in place of the list above where they differ:

1. **`fails`** is also true when `ask.spellId` is `blight` and the type is `plant` (Q6: "A Plant creature automatically fails the save").
2. **Disadvantage** also when `ask.spellId` is `shatter` and the type is `construct` (Q5: "A Construct has Disadvantage on the save"). It meets Advantage as Restrained does: a golem with Magic Resistance rolls `"normal"`.
3. **Each entry of `ask.damage`** by itself, `n` its amount, in this order. `half(n)` is half rounded down.
   1. *The save.* With **Evasion**: `n = 0` on a save, `half(n)` on a failure. Else: on a save `half(n)` when `ask.half` is true and 0 when not; on a failure `n`. Evasion holds (Q8) when a trait
      is named `Evasion`, `ask.save` is `"dex"`, `ask.half` is true, and `conditions` holds none of Incapacitated, Paralyzed, Petrified, Stunned, Unconscious (each of them brings Incapacitated, and then "It can't use this trait").
   2. *Resistance.* `half(n)`, **once**, when the monster resists the type or `conditions` holds Petrified (Q7: "You have Resistance to all damage"). Petrified counts for a foe with no monster too.
   3. *Vulnerability.* Doubled.
   4. *Absorption* (Q9). When a trait is named `<Type> Absorption` and the entry is of that type, `healed` grows by `n` and the entry lands 0. These are `clay-golem` acid, `flesh-golem` and `shambling-mound` lightning, `iron-golem` fire.
   5. *Immunity.* Else, when the monster is immune, the entry lands 0. Else it lands `n`.
4. `landed` and `healed` are the sums. `hp_after = min(hp_max, max(0, hp - landed + healed))`, all at one time. (The data does not say which is first when one spell does both; this is the app's choice.)
5. **Undead Fortitude** (Q10). When a trait has that name, the `hp_after` of rule 4 is 0, and no entry of type `radiant` landed more than 0, the foe makes the Constitution save of its trait: `stays` is `{ "dc", "face", "total", "saved" }`, with
   `dc = 5 + landed`, `face` 1 to 20 (which is not promised), `total = face + abilities.con.save`, `saved` true when `total >= dc`. Saved: `hp_after` is 1. The app rolls it for a ticked foe also when `said` is there. In
   every other case, and for a foe not ticked, `stays` is null.
6. **What is left to the DM.** `leaves` is what the card names because the app does not settle it. For a foe with a monster: the names of its traits, whole and in the monster's order, that begin with `Legendary Resistance`, `Greater Magic Resistance`, `Aura of Authority`,
   `Bloodied Frenzy` or `Misty Escape`, or whose text holds the words `dies only if` (`troll`, `troll-limb`: Regeneration). For a foe with no monster: `["Construct"]` when `ask.spellId` is `shatter`, `["Plant"]` when it is `blight`, else empty. It
   is given for every foe when `open` is true, ticked or not, and changes no other answer but the next.
7. **`events`.** `damage_dealt` as above. `kill` when `hp_after` is 0, **save** when the foe has a trait that begins with `Misty Escape`, or one whose text holds `dies only if`: it stands at 0 hit points, no `kill` is written, and the DM says what becomes of it. Regained hit
   points and the save of rule 5 are in no record: a player would read a foe's trait there.

"No row has a `rakshasa`" and "No monster in a row has a defence said in more words than the type's name" stay promises. Allies who stand in an Aura of Authority are the DM's.

*Worked.* Fireball, 28 fire, DC 15, half. An assassin (`hp` 97) that saves: `landed` 0; that fails: 14. A Petrified ogre fails without a die: 14. An iron golem of 100 of 252, failing: `landed` 0, `healed` 28, `hp_after` 128. A zombie of 15 that fails: `landed` 28, `stays.dc`
33, so it falls; of 10 and an ask of 11 that lands whole, `dc` is 16. A troll of 20: `hp_after` 0, `damage_dealt` and no `kill`, `leaves` `["Regeneration"]`.

**Least** in `settled.jsonl`, for ticked foes in open lines, inside the 40: 2 of Shatter and a Construct, one of them with Magic Resistance; 2 of Blight and a Plant; 2 Petrified with damage; 3 with Evasion, a save and a failure among them (`said` may be used) and one kept from it by a
condition; 3 that regain, 1 of them held at `hp_max`; 3 with `stays`, 1 of them saved, and 1 zombie at 0 by `radiant`; 2 at 0 with no `kill`, the `vampire` and a troll; 3 with a `Legendary Resistance` in `leaves`; 1 of Shatter or Blight with no monster. Which face a die shows is fixed by the
command's sequence, so its cases are chosen to show these.

**Q11. `clean`.** A number written with a point (`15.0`) is not a whole number for the server: as `dc` the answer is null, as `amount` the entry is dropped, as `targets` it is left out. An entry of `damage` with a good `amount` and no `type` at all is the same as `type` null: it is
kept, as `{ "amount", "type": null }`.

**Q14 and the last sentence of "What the builder does not promise".** Of the two sentences, one **is** in the repository's data: `glossary.json`, the entry `magic` (the Magic action): "If you cast a spell that has a casting time of 1 minute or longer, you must take the
Magic action on each turn of that casting, and you must maintain Concentration while you do so." The other, one spell slot a turn, is in none of the files under `app/data/compendium`; they were searched for it. Its source is the SRD 5.2.1 document, the chapter on Spells, "One Spell with a Spell Slot per Turn":
on a turn you can expend only one spell slot to cast a spell. It is given from memory, and the reviewer of 3.10 checks it against the document.

**Taken as the grader has them:** Q13 (an undo empties the list, though one slot of that turn may still be spent), Q15 (each kind of damage is halved by itself; the SRD's words allow half the sum too, and this is the app's choice), Q16, Q17, Q18, Q19 and Q20; F1 to F6; B1 to B6. They are promises of the command's cases now.

### Amendment 2: 2026-12-25T03:36+00:00, a temp (replan), builder's side, before any 3.10 code

No counted data exists: `foundry-gym/series/G3.json` is not there. No line of 3.10 code was written, and no collector. Three things were merged after
Amendment 1: a fight that keeps the turn and asks for saves itself (`docs/COMBAT.md`), the server's check of the counter, and 3.6.1. This
amendment brings the contract into line with them and answers Q21 and Q22. No grader had pinned it when it was mended, on the same day, after a check against the code: the order of the calls, `landCall()`, and the three spells below. Where it and the text above differ, this one holds. No unit goes away and no least number goes down.

**What this moves.** This file (so its pin), and `docs/foundry/research/3.10-design.md`, which the lane does not read. In the lane and its prereg: Q21 and Q22 are graded now; `settled.jsonl` has two more
inputs, one more answer (`passes`), three more spells whose words are graded and another rule for two names in `leaves`; `server.jsonl` has a `call` in `read` and a new `about`, `answer`; and there are new least numbers.

**A cast asks through the fight's own call.** The fight has one way to ask for a save (`app/core/fight.js`), and a spell uses it. For `settled.jsonl` the command calls, in this order, the shipped `openAsks()`,
`callFrom()`, `newCall()`, `decideCall()` for each ticked foe with `said`, `rollCall()`, which passes over whoever has an answer, `settleCall()`, `landCall()`, and `openAsks()` once more on the fight that `landCall()` gave back. The DM's word comes **before** the dice, so no die falls
for a foe with `said`. `foeEdge()` and `leftToDm()` are asked for every foe of an open line, ticked or not, and `saveMod()` for its `mod`. `settleCall()` and `landCall()` together are what the text above calls `settleAsk()`: `settleCall()` answers what each foe takes, and `landCall()` the
fight after it and the Story's records. So `events` is the records of `landCall()`, each cut to `type`, `target` and `amount`, and `open_after` is whether the second `openAsks()` still has the record: the command works out neither. The answers a line holds, and their truth, are as above, but for what follows. The break `ask` works as it did: each ticked foe is handed over as having made its save.

**When no fight is running.** The cast is paid, rolled and written as in a fight, and its record has the same `ask`. Nobody is asked, and a fight begun later does not pick it up. A new input of a line of `settled.jsonl`,
`record_fight` (text): `"this"`, `"other"`, or `"none"`: the record has no `fightId`, since no fight was running when it was written. `same_fight` is true for `"this"` and false for the other two. `open` is as it was.

**Q21. Aura of Authority** (`hobgoblin-captain`). A new input of a foe in `settled.jsonl`: `in_aura` (bool): the DM says that it stands within 10 feet of a captain. The app has no distances, so it never says so by itself. All the
foes of a line are on one side. A captain is **able** when its `conditions` hold none of Incapacitated, Paralyzed, Petrified, Stunned, Unconscious. **Advantage** also when

- the foe is itself a captain that is able; or
- `in_aura` is true and **another** foe of the line is a captain that is able, whether either is ticked or not. This holds for a foe with no monster too.

**Q22. Bloodied Frenzy** (`berserker`). **Advantage** also when the foe has a trait of that name and `hp * 2 <= hp_max`, with `hp` as it is before this spell.

Both meet Disadvantage as every other Advantage does: with both, `mode` is `"normal"`. Two reasons for Advantage are one. They count for every foe of an open line, ticked or not. No line has a foe with Undead Fortitude that has either.

**Three more spells whose words settle the save** (`spells.json`). A line of `settled.jsonl` may have an `ask` of `flesh-to-stone` (con), `sleep` (wis) or `ensnaring-strike` (str), each with no damage. They still have no row in `asks.jsonl`. A new answer of a foe: `passes` (bool), beside `fails`, given for every
foe when `open` is true, else null. It is true when

- `ask.spellId` is `flesh-to-stone` and the type is `construct` ("Constructs automatically succeed on the save"); or
- `ask.spellId` is `sleep` and the monster is immune to Exhaustion ("Creatures that ... have Immunity to the Exhaustion condition automatically succeed on saves against this spell"): one of the parts of its `immunities`, split at `;` and at `,`, spaces at the ends taken off, is `Exhaustion`.

Else it is false, also for a foe with no monster. For a ticked foe with `passes` true and no `said`: `faces` empty, `total` null, `saved` true. `said` goes before it, as it goes before `fails`. `mode` is given by its rules all the same. No line has a foe with both `passes` and `fails`.

**Advantage** also when `ask.spellId` is `ensnaring-strike` and the monster's `size` is `Large`, `Huge` or `Gargantuan` ("A Large or larger creature has Advantage on this save").

`leaves` of a foe with no monster, beside the two of rule 6: `["Construct"]` for `flesh-to-stone`, `["Exhaustion"]` for `sleep`, `["Large"]` for `ensnaring-strike`; "Aura of Authority", when it is there, comes after.

*Worked.* A stone golem and Flesh to Stone: `passes` true, `mode` `"advantage"` by its Magic Resistance, no face, `saved` true. A zombie and Sleep: `passes` true. An ogre and Sleep: false, and it rolls. An ogre and Ensnaring Strike: `"advantage"`; a goblin warrior: `"normal"`.

**`leaves`, rule 6, is changed for these two names and, for a foe with no monster, by the line above, and in nothing else.** `Bloodied Frenzy` is never in it: it is settled. `Aura of Authority` is in it, once and as the **last** entry, for each foe that has no Advantage by Q21 while another foe of the line is a captain that is able: the DM
is told that this one may stand near. So a captain that is able does not have it for itself.

*Worked.* Hold Person, DC 15. A captain of 58 with no condition: `"advantage"`, `leaves` empty; Stunned: `"normal"`. An ogre beside an able captain, `in_aura` false: `"normal"`, `leaves` `["Aura of Authority"]`; true: `"advantage"`, `leaves` empty. A berserker with `hp_max` 67: at 33 `"advantage"`, at 34 `"normal"`.

**`server.jsonl`: the open call.**

- **`read`** has one more field in `given`: `call`, null, or `{ "show_dc": bool, "heroes": number, "foes": number }`. When it is not null the fight holds a call opened from a cast with two kinds of damage, `heroes` heroes (1 or more) and `foes` foes
  (1 or more) in it, one foe at least in `inAura`, and everybody has answered. `answer` has `call` too, null when `given.call` is; else `{ "hidden", "heroes", "foes" }`: `hidden`, which of `dc`, `pass` (in any answer), `parts`, `from`, `inAura`, `damage`, `type`,
  `half` are fields of the call as sent, in that order; `heroes` and `foes`, how many of each are named in its `targets` or `answers`. The truth: for `"dm"` and `"solo"` all eight, and both numbers as given. For `"player"` `heroes` as given and `foes` 0, with
  `hidden` `["dc", "pass"]` when `show_dc` is true, and empty when it is false. `asked` and `secret` are as they were.
- **`answer`**, a new `about`: may this profile write a `save_rolled` record for a hero whom a call opened from a cast asked? `given`: `{ "hero": "ann", "bo" or "free", "total": number }`, `total` a whole number from 1 to 30 that bears on nothing.
  `answer`: bool. The truth: for `"player"` true for `ann` and false for `bo` and `free`; for the others true. (A cast for `free` is allowed and an answer for `free` is not: that is the fight's rule as it ships.)

**Q14 again.** `glossary.json` was searched once more for "one spell slot a turn", with the merged data, and so were the spells, the classes and the magic items. It is in none of them. The rule and `turns.jsonl` stand as they are. The turn key of `turns.jsonl` is the fight's own mark, now asked of
`turnKeyOf()` in `app/core/fight.js`.

**A hero caught in a cast** answers on the phone, through the same call. `settled.jsonl` still has no hero: that a hero is asked, answers, and is hurt once through the sheet's own defences is held by the project's server and browser tests, and is not promised here. Nor is that the two
traits bend a foe's **attack** rolls too.

**Least**, over and above every number above:

- `settled.jsonl` has at least **60** lines. Among open ones, for ticked foes with no `said`: 2 of `flesh-to-stone` and a Construct, one of them with Magic Resistance, and 1 with a foe that is none; 2 of `sleep` and a monster immune to Exhaustion, one of them with no `;` in its `immunities`, and 1 with one that is not; 2 of
  `ensnaring-strike` and a Large or larger monster, and 1 with a smaller one. And 2 of these three spells with a foe with no monster, and 1 line with `said` `"failed"` for a foe with `passes` true.
- `settled.jsonl`, further. Among open ones: 2 with a captain that is able, 2 with one that is not (one by `Incapacitated`, one by another of the five); 2 with `in_aura` true beside an able captain, one of them a foe with no monster, and 1 beside one that is not able; 2 with
  `in_aura` false beside an able captain; 2 with a berserker at half or under, one at the highest `hp` that still counts, and 2 with one above half, one at the lowest `hp` that does not; 1 of either trait with Restrained against `"dex"`. Of the lines not `open`, 2 with `record_fight` `"none"` and 2 with `"other"`.
- `server.jsonl` has at least **62** lines: 6 more `read` with a `call`, 4 of them the player's, 2 with each `show_dc`, and 1 each for `dm` and `solo`; and 6 `answer`, 2 of the player's for `ann`, 1 for `bo`, 1 for `free`, 1 of `dm` and 1 of `solo`.

### Amendment 3: 2026-12-25T04:24+00:00, MGR-1 (manager), before any 3.10 code

No counted data exists. It answers the grader's Q23 and R1 to R6. No bar moves.

**Q23, four spells whose words bend the save in a way no stat block shows.** Enthrall (whoever you or your companions are fighting succeeds), Animal Messenger (a Challenge Rating that is not 0
succeeds), Geas (one that cannot understand the command succeeds) and Scrying (a number for what the caster knows and holds). The app rolls nothing for these by itself: the card shows the spell's own words and leaves the foe to the DM,
who says made or failed, or asks for the die. So **no line of `settled.jsonl` has an ask of `enthrall`, `animal-messenger`, `geas` or `scrying`**, and the project's own tests hold the rule. `passes` stays as Amendment 2 has it for every line there is.

**R1 to R6 and B8 of the grader's notes are taken as they stand**, and are promises of the command's cases: a foe that shows a new rule does not count toward an older number; the "2 of these three spells with a foe with no
monster" may be ticked or not; `record_fight` is part of what makes the same unit; a line that shows a cause has that cause alone; a zombie never has Advantage by the aura; numbers count lines.

**One spell slot in a turn (Q14).** The app holds no text of it. It is this sentence of the SRD 5.2.1, "Casting Spells", as remembered: on a turn you can expend only one spell slot to cast a spell. It is a question on the
player's screen and never a refusal, so nothing turns on the wording. The reviewer of 3.10 says in the report whether a copy of the SRD could be read.
