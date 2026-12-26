# Mechanics a DM can switch: the research, checked

Written 2026-12-26 for `docs/ACTION-PLAN-MECHANICS.md`.

**What this is.** You gave a research note: an assistant's answer, pasted in, on how software lets rules be added, changed and switched off. This file says what in it held up, what did not, what it left out, and what the plan took.

**How it was checked.** Every project the note names was opened on 2026-12-26 by a research pass of this work: its repository page and its list of commits, through a web fetch that summarises a page. No code of any of them was run or read file by file. Stars, dates and licences are as the pages showed them that day. The links were **not fetched again** when this file was written. "From memory" marks the few lines for which no page was opened. Our own code was read at commit `f405e67` (3.12.0).

## The answer first

1. **All thirteen names in the note exist.** Three of its claims are false and four are half true (the table below). The worst: the two projects named for "JSON Patch overlays" do nothing of the kind.
2. **Its best lead is real and newer than it says.** Foundry's D&D 5e system added, in its versions 6.0 and 6.1, conditions on effects and rules that are worked out when a die is rolled. It is the nearest thing anywhere to what you asked for.
3. **Nobody ships the page you asked for.** The nearest is a form of about a dozen switches with a line of help each. No tool found shows, for one switch, what turning it on would do and who it is changing now.
4. **The plan takes ideas only.** No code, no text and no data of any project is used.

## What in the note was true, wrong, or not found

| The note says | Verdict | What was found |
|---|---|---|
| Foundry's dnd5e system has ordered "modes" for changes, and effects that revert cleanly | **True**, with gaps | The five modes are right. It leaves out two more and the whole idea of a phase. Reverting is clean for a plain reason: an effect never writes into the saved value |
| The same system has "roll-time predicate rules" as JSON boolean trees | **True** | Versions 6.0 and 6.1. The note's own example is the first one on that project's page, nearly word for word |
| rpg-toolkit has listeners named `BeforeAttackRoll`, `OnDamageTaken`, with unsubscribe | **True in shape, wrong in detail** | Chained events with five stages and other names. No unsubscribe on its page. Licence GPL-3.0: nothing of its code may be taken |
| tapestria/nat20 is an engine where rule resolvers are trivial to swap | **True, renamed; one claim not found** | It is now "doomring". The only swap its page documents is a data loader |
| opencombatengine | **True, but the wrong edition** | It is built on the 2014 rules (SRD 5.1, under the OGL), not the 2024 ones |
| dnd2024-character-json uses JSON Patch overlays for homebrew | **False** | A schema for a character and a PDF filler. No patch, no overlay |
| dnd-homebrew uses JSON Patch overlays | **False** | A small pile of homebrew files, quiet since April 2022 |
| rule-them-all is a stand-alone rules engine built around SRD 5.2 | **Half true** | It is a module inside Foundry. SRD 5.2 is one of two examples |
| darsh-homebrew resolves collisions between rules | **Mostly true, narrower** | It asks "keep or replace" when an identifier is taken. It reads pasted text and proposes; a person confirms |
| borealis has a ruleset and homebrew editor | **Half true** | Two rule profiles (2014, 2024) are real. An editor is not on the page |
| dnd_engine | **True** | Quiet for 16 months |
| moddable-engine is a TypeScript engine | **Half true** | It is plain JavaScript with no build step, and it is not about D&D. No licence shown |
| OpenPythonRPG | **True as far as its README goes** | Four commits; nothing behind it |
| tdgs has MIT-licensed schemas | **Half true** | MIT is right. No schemas or code were on the page; it is a rule system of its own |
| JSON Patch (RFC 6902) is how these projects overlay rules | **The standard is real; the claim is not** | No named project uses it |
| "4NF association graphs", from a forum | **Not looked for** | The note names no thread. Not described here |

## What was added that the note does not have

- **How a DM switches rules in tools that exist** (section 3): the full list of Foundry dnd5e's world switches, read from its settings file; what a community module adds; Pathfinder's toggle that other rules ask about; Fantasy Grounds' three states for an effect.
- **How they show "what is touching this one"** (section 4): always one creature at a time, never starting from the rule.
- **What goes wrong, by their own pages** (section 2): ten faults, each with its source.
- **Eight things the note misses that matter for a table of phones** (section 5): an honest word for how far a rule is carried; four kinds of switch; off must not destroy; who may see a switch; where it is read; a rule waived once; sets; a change in the middle of a campaign.
- **The open rules on what does not add up** (section 2), read from the SRD 5.2.1 extracts.

## Lessons, and what became of each in the plan

| Lesson | From | In the plan |
|---|---|---|
| Never write an effect into a saved number | Foundry; already our way | **Taken**, and made stricter: no table rule may reach the most hit points, because one place in our code does write that number into the hero |
| A closed list of what a rule can do, not "path, mode, value" | Foundry's forbidden keys and unshowable formulas | **Taken.** The first draft added one general "named number" type; a review showed it would rewrite the sums it claimed to leave alone, and it was dropped |
| Their fixed order: times, plus, at most, at least, set | Foundry | **Not needed** once the general type was dropped. Each sum keeps the order it has |
| A name to stack by: same name, the strongest counts | Foundry's missing rule; Pathfinder's typed bonuses | **Not taken as a switch.** The open rules cover only a few cases and the app follows those already. Laying a wider rule over every feature would strike homebrew by accident of naming. The page lists the rule with a lock |
| Built with menus, never typed JSON or a formula | Foundry 6.0 and 6.0.1; the Fantasy Grounds forum | **Taken**: four kinds of setting, each with bounds |
| On, off, and "not this once" | Fantasy Grounds' Skip | **Taken in part**: only on a card the DM is offered. A number that is worked out on every read has no "next time" |
| One pass makes the number and its reasons | Foundry's fix in 6.1.2 | **Taken**: the page reads the same list the sums were made from |
| An honest word for how far a rule goes | doomring's capability page | **Taken**: the five words the app's homebrew work already uses, one for each setting |
| Four kinds of switch | Foundry's list | **Taken**, with two more: tracker, words |
| Off must not destroy | Foundry keeps a Sanity score | **Taken**: a count is never touched by a switch |
| A secret is refused at the server | our own rule; Foundry hides on screen | **Taken**, and it is the first packet |
| A set of switches under one name | Foundry's rest variant | **Taken** |
| A change is a line in the Story | none of them does it | **Taken**, with the round |
| Work the sheet out twice and show what differs | ours; nobody has it | **Taken**: it is the page's "If you turn it on" |
| A reader that proposes, a person who confirms | darsh-homebrew | **Taken** for rules found in PDFs |
| No event bus with interceptors | rpg-toolkit, dnd_engine | **Taken**: none |
| No RFC 6902 patches | the standard itself | **Taken**: none |
| No switch that needs a reload | Foundry's seventh score | **Not fully met.** Rests, critical hits and death saves are worked out on the phone, so a phone that has not loaded the new rule plays the old one. The plan tells the DM whose phone that is |

## 1. The projects the note names

| Name | Found | What it is, as its own page says | Licence | Last commit seen | The note's claim |
|---|---|---|---|---|---|
| [foundryvtt/dnd5e](https://github.com/foundryvtt/dnd5e) | yes | The D&D 5e system for Foundry VTT. 621 stars, branch 6.2.x | MIT (code); SRD 5.1 and 5.2 text CC-BY-4.0; art has its own terms | releases 6.1.2 on 26 Nov | **Mostly true.** See section 2 for what is off |
| [KirkDiggler/rpg-toolkit](https://github.com/KirkDiggler/rpg-toolkit) | yes | Go modules for rules engines; folders `events`, `mechanics`, `rulebooks/dnd5e` are there. 3 stars, 2,931 commits | **GPL-3.0** | 24 Dec 2026 | **True in shape.** Chained events with five named stages (`base`, `features`, `conditions`, `equipment`, `final`) and names like `combat.attack`, `combat.damage`, `combat.save`. Not `BeforeAttackRoll`/`OnDamageTaken`: those names are not on the page. The events page shows no "unsubscribe". Edition is not said; only SRD 5.1 is named for content |
| [tapestria/nat20](https://github.com/tapestria/nat20) | yes, renamed | Now **tapestria/doomring** ("formerly Nat20"). Python 3.12 engine for SRD 5.2, seeded dice, no network needed. 15 stars, 159 commits | MIT (code), CC-BY-4.0 (data) | 25 Dec 2026 | **True**, with the new name. "Trivial to swap rule resolvers" is not on its page: the only switch it documents is a swappable data loader. It says itself it "implements much, but not all" of the SRD |
| [jamesplotts/opencombatengine](https://github.com/jamesplotts/opencombatengine) | yes | C#/.NET 8 combat engine, interfaces first, a gRPC sidecar. v0.6.0-rc1. 7 stars | MIT; rules under **OGL 1.0a** | 15 Sep 2026 | **True**, but it is **SRD 5.1 (2014 rules)**, not ours |
| [TheBigS/dnd2024-character-json](https://github.com/TheBigS/dnd2024-character-json) | yes | A JSON Schema for a 2024 character and a filler for the PDF sheet. 6 commits, 6 stars | Apache-2.0 | 9 Jul 2026 | **False.** No JSON Patch, no overlay, no homebrew pack. Homebrew is written straight into each character's file |
| [d-a-s-h-o/dnd-homebrew](https://github.com/d-a-s-h-o/dnd-homebrew) | yes | A small pile of homebrew JSON files for one site. 19 commits, 0 stars | MIT | **28 Apr 2022** (dead) | **False.** No JSON Patch, no overlay |
| [ScallDePell/rule-them-all](https://github.com/ScallDePell/rule-them-all) | yes | A **Foundry VTT v14 module**: a Configurator to write a ruleset as data, JSON import and export. Two example rulesets, one of them "SRD 5.2 1.0.0". 211 commits, 0 stars | MIT | 28 Oct 2026 | **Half true.** It is not a stand-alone engine; it lives inside Foundry. SRD 5.2 is one example, not what it is "built around" |
| [Darshyne/darsh-homebrew](https://github.com/Darshyne/darsh-homebrew) | yes | Foundry V14 module for dnd5e 6.x, beta 0.5.0: makes automated items step by step, reads pasted text and proposes automation, the GM reviews. Needs another module ("DAS Core") | MIT | 18 Dec 2026 | **Mostly true.** "Collision" is narrow: when a rule with the same identifier exists it asks keep or replace. By its own words "tested by automated scenarios, little by people" |
| [TeamBorealis/borealis](https://github.com/TeamBorealis/borealis) | yes | A 5e character builder (Rust core, Tauri, React). 2014 and 2024 rule profiles. v1.6.0, 1,277 commits, 20 stars | MIT or Apache-2.0; SRD data CC-BY-4.0 | 24 Dec 2026 | **Half true.** The two rule profiles are real. A "ruleset and homebrew editor" is not on the page: `borealis-content` is schema, loaders and checking |
| [furlat/dnd_engine](https://github.com/furlat/dnd_engine) | yes | Python engine: entities made of blocks, a registry by id, every change goes through events, a value-and-modifier system. 221 commits, 25 stars | MIT | 22 Aug **2025** (quiet 16 months) | **True.** Edition not said ("5e") |
| [Moddable-Games/moddable-engine](https://github.com/Moddable-Games/moddable-engine) | yes | Engine for board and card games (chess, go, shogi and many more) where "a game is a configuration, not code". Plain ES modules, **no build step**, no dependencies. 1,334 commits, 1 star | **none shown** | 23 Dec 2026 | **Half true.** It is plain JavaScript, not TypeScript. It is not about D&D |
| [rodmarkun/OpenPythonRPG](https://github.com/rodmarkun/OpenPythonRPG) | yes | "OpenEscordia": a text RPG engine with JSON modules and plugins. **4 commits**, by its own words "the earliest stages" | **none shown** | 19 May 2024 (dead) | True as far as the README goes; nothing behind it |
| [TacticalDice/tdgs](https://github.com/TacticalDice/tdgs) | yes | A written rule system of its own (not D&D), mostly Markdown. 9 commits, 2 stars | MIT | 16 Feb 2026 | **Half true.** MIT is right. No schemas or code were on the page. Nothing to take for 5e |
| [RFC 6902, JSON Patch](https://www.rfc-editor.org/rfc/rfc6902) | yes | The standard: `add`, `remove`, `replace`, `move`, `copy`, `test` against a path | an IETF standard | 2013 | Real, but **no named project uses it** |

The "4NF association graph from r/AskProgramming" in the note names no thread. Not looked for; not
described.

What a licence means for us: an idea is free to take from any of them. **Code** may only come from
the MIT and Apache ones, with the notice kept. Nothing from rpg-toolkit (GPL-3.0) and nothing from
the two with no licence. Rule text under OGL 1.0a (opencombatengine) is not ours to mix with
CC-BY-4.0 text. None of this is needed: nothing below asks for anybody's code.

Worth a second look, in this order: **Foundry dnd5e** (section 2), **doomring's capability page**
(section 5), **Moddable** (proof that a no-build ES-module app can hold rules as data and test them
in Node), **darsh-homebrew** (a reader that proposes, a person who confirms: the same shape as our
PDF reader and spell maker).

## 2. How Foundry's effects really work

Sources: [Foundry's own article](https://foundryvtt.com/article/active-effects/) (page marked
version 14.371, 4 Dec 2026), the [dnd5e Active Effect Guide](https://github.com/foundryvtt/dnd5e/wiki/Active-Effect-Guide)
(marked up to date for 6.1.0), [Active Effects](https://github.com/foundryvtt/dnd5e/wiki/Active-Effects),
[Filters](https://github.com/foundryvtt/dnd5e/wiki/Filters),
[Active Effect Rules](https://github.com/foundryvtt/dnd5e/wiki/Active-Effect-Rules),
the [change data type](https://foundryvtt.com/api/interfaces/foundry.documents.types.ActiveEffectChangeData.html),
and the [dnd5e releases](https://github.com/foundryvtt/dnd5e/releases).

### The modes and the order

A change is: a key (a path into the actor's data), a type, a value, a priority, and since v14 a
phase.

| Type | Default priority | What it does |
|---|---|---|
| Custom | 0 | Nothing by itself (dnd5e does not use it) |
| Multiply | 10 | Times the value |
| Add | 20 | Adds to a number; appends to a list or text |
| Subtract | 20 | New in v14 |
| Downgrade | 30 | Takes the new value only if it is lower |
| Upgrade | 40 | Takes the new value only if it is higher |
| Override | 50 | Replaces it |

All changes of all of an actor's effects are sorted into one list; the lower number goes first. So
the built-in order is multiply, then add, then the "at most", then the "at least", then "set".
Phases are groups that run one after another whatever the priority; two come ready-made and a
system may add more. The note's five-name list is right but leaves out Custom, Subtract and the
whole idea of a phase.

The note says taking an effect away "cleanly reverts derived stats without recalculation drift".
True, and for a plain reason worth copying: **an effect never writes to the saved value.** Every
number is worked out again from the saved base each time. Our `derive.js` already works so.

### What goes wrong, by their own pages

- **Same thing twice adds twice.** "Add" is a sum. Nothing in the article, the guide or the release
  notes speaks of same-named effects. Two modules exist only to mend it
  ([dnd5e-buff-on-trigger](https://foundryvtt.com/packages/dnd5e-buff-on-trigger): "normal,
  sameEffect, noStack"; [SC Conditional AE](https://foundryvtt.com/packages/sc-conditional-ae):
  "stacking controls"). No issue in the dnd5e tracker was found that states it; the search came up
  empty, so this rests on the docs and on those modules.
- **Order between two values that lean on each other.** The guide has to say that speeds are worked
  out walk, burrow, climb, fly, swim, so a fly speed may name the walk speed and not the other way.
  The Pathfinder guide warns the same of its phases: move a rule later and the number it wanted to
  feed has already been worked out.
- **A typed formula cannot be shown.** "Formulas may not show on the sheet. The bonus still applies
  when rolled." A number the sheet cannot show is a number nobody can check.
- **Keys never to touch.** The guide forbids changing current hit points or temporary hit points
  with an effect ("will cause issues") and allows maximum hit points only for monsters. A general
  path-writer needs a list of forbidden paths; a closed word list needs none.
- **Setting a group wipes its neighbours.** Overriding `token.light` whole resets every light
  setting not named.
- **A value set by an effect cannot be edited on the sheet**; it springs back.
- **Ended is not gone.** An effect past its time stops counting but stays, unless the system clears
  it. dnd5e 6.0.3 and 6.0.4 each mended a bug where effects ended too soon or on the wrong rest.
- **Marks that do nothing.** An older community page says resistance and immunity were "only
  markers" with no automation ([hackmd](https://hackmd.io/@foundryvtt-dnd5e/active-effects), an old
  page listing four modes only; newer versions do apply them).
- **Raw JSON for a person to type.** 6.0: "The condition editor at the moment is limited to raw
  JSON". 6.0.1 then mended "a filter with invalid JSON causing the filter to become uneditable".
- **The reason trail lied.** 6.1.2 mended the Armor Class breakdown "displaying attributions from
  ActiveEffect changes that were disabled due to their conditions". A "what is counting" list must
  be built from the same pass that does the counting, never by a second reading.

### Things worked out when the die is rolled

The note calls this "Roll-Time Predicate Rules". It is real: dnd5e 6.0 ("ActiveEffect v2") and 6.1
("the new ActiveEffect rules framework").

- **A condition** can sit on a whole effect or on one of its changes. A false one on the effect
  switches the whole effect off. It is checked just before the effect's first change is applied.
- **The filter form** is small: `{k: path, o: comparison, v: value}`. Comparisons: `exact` (when
  none is given), `contains`, `startswith`, `endswith` (and forms that ignore capitals), `empty`,
  `has`, `hasany`, `hasall`, `in`, `gt`, `gte`, `lt`, `lte`. Joins: `AND`, `OR`, `NOT`, `NAND`,
  `NOR`, `XOR`. Their example "only while Bloodied" is `{"k":"statuses.bloodied","v":1}`.
- **A rule** is a change that touches no saved number. It is read when a roll is made and changes
  that one roll. It is filed under one of six kinds of roll: `d20`, `attack`, `check`, `save`,
  `damage`, `healing`. It can do four things: advantage or disadvantage (`+1`, `-1`, forced
  `=+1`/`=-1`, and `>=0` "disadvantage cannot land", `<=0` "advantage cannot land"); a bonus (a
  number, dice, `@prof`, a damage type in brackets); a least or greatest face of the d20; and how
  damage lands (ignore resistance, immunity or vulnerability of a type; or step immunity down).
- **What a rule's condition can ask**: `roll.ability`, `roll.skill`, `roll.tool`, `roll.type`,
  `roll.proficient`, `roll.attack.type`, `roll.attack.mode`, `roll.attack.classification`,
  `roll.damage.type`, `roll.scaling`, and the item rolled. These exist only on a change, not on the
  whole effect: at the effect's level the roll is not there yet.
- **What it cannot ask**: the page lists nothing about the target of the roll. A community module
  that does the same job says so outright: it "does not inspect targets or roll dialog choices"
  ([Rave 5e](https://foundryvtt.com/packages/rave5e)). So "advantage against a Prone creature
  within 5 feet" is beyond even this.
- 6.1 used it at once for an antimagic area ("will suppress all ActiveEffects marked as magical"),
  and shipped ready-made effects for "no opportunity attacks" and "no reactions".

The note's own example ("if the attack is ranged, the d20 is at least 10") is example 1 on the
rules page, nearly word for word. The note's "JSON boolean trees" is right.

### The 5e rule on things that do not stack

From the SRD 5.2.1 text this session held (six extracted chapters, CC-BY-4.0; the file names are those extracts'):

- Advantage and Disadvantage: many of one kind is still one; any of both is neither
  (`playing-the-game.md:405`).
- Proficiency Bonus is never added twice to one number (`playing-the-game.md:472`).
- Temporary Hit Points are not added together; the holder picks one (`playing-the-game.md:1261`).
- A condition does not stack with itself, Exhaustion apart (`rules-glossary.md:495`).
- Expertise is not had twice in one skill (`rules-glossary.md:794`).
- The Slow mastery does not slow twice (`equipment.md:108`).

**Not in the six extracts:** the rule for a spell cast twice on one creature ("Combining Spell
Effects": different spells add up, the same spell does not, the strongest counts, the newest if
equal). It is quoted on forums from the 2024 free rules
([one thread](https://www.dndbeyond.com/forums/rules-game-mechanics/240855-reverse-gravity/previous)),
and belongs to the SRD's spells chapter, which is not among our extracts. **To be read from the SRD
5.2.1 itself before any code leans on it.** The wider rule for every same-named game effect, not
only spells, is in the Dungeon Master's Guide and is not open text: we may follow it as a house
choice in our own words, and not quote it.

Pathfinder 2e solved stacking by giving each bonus a type (circumstance, item, status) with only
the highest of a type counting; that typed form is what its Foundry system's `FlatModifier` carries
([rule elements guide](https://github.com/foundryvtt/pf2e/wiki/Quickstart-guide-for-rule-elements)).
The rule's own wording is from memory, not fetched. 5e has no bonus types, so for us the key is the
**name of the source**.

## 3. How a GM switches rules in the tools that exist

### Foundry dnd5e, read from its code

[`module/settings.mjs`](https://raw.githubusercontent.com/foundryvtt/dnd5e/master/module/settings.mjs),
master branch. These are the world-wide switches, GM only, most of them behind a "Variant Rules"
form, a "Combat" form and a "Visibility" form:

| Switch | Choices | Starts as |
|---|---|---|
| Rules version | modern (2024), legacy (2014) | modern; needs a reload |
| Rest variant | normal, gritty, epic | normal |
| Proficiency | a bonus, or a die | bonus |
| Honor, Sanity, Loyalty, Piety, Renown scores | on, off | off (Honor and Sanity need a reload) |
| Feats allowed | on, off | on |
| Coins have weight | on, off | on |
| Encumbrance | none, normal, variant | none |
| Levelling | no XP, XP, XP and boons | XP and boons |
| Critical hit: double the modifiers too | on, off | off |
| Critical hit: the extra dice are their greatest | on, off | off |
| Initiative: Dexterity breaks ties; group the same monsters; one roll for a group; a fixed score for none, monsters, or all | | |
| Switch off: advancement, concentration, exhaustion, falling | on, off | all off |
| Movement worked by the app | full, no blocking, none | full |
| Who sees Bloodied; who sees a DC; who sees an attack's result against AC | all, players' own, none | |
| Players may: rest, change shape, summon, use the damage tray, use the effects tray | on, off | |
| Refill monsters' recharge; roll monsters' hit points; mark the downed | no, silently, yes | |
| Bastions | on, off, length of a turn | off |

Three things to learn from the list:

- **Flanking is not there.** Nor are lingering injuries, massive damage or any rule that needs a
  map and a judgement. The system switches only what it can carry out itself; the rest is left to
  modules ([Optional Rules for D&D5e](https://foundryvtt.com/packages/optional-rules-dnd5e) has
  flanking as advantage or as a number, default +2, and says it does not work on hexes). From
  memory, not fetched: the 2024 core books dropped the flanking rule, so for a 2024 app it is a
  house rule in any case.
- **A switch is one of three kinds**: on or off; pick one of a few; a number. Never free text.
- **The switch sits in one saved world record**, read by the code that works out the numbers.
  Several need a reload, because the shape of every sheet changes (a seventh ability score). 6.1
  added Renown "under the 'Variant Rules' settings" and falling "you may turn it off via the
  settings at any time".

The fullest house-rule list found is the module
[Custom D&D 5e](https://github.com/Larkinabout/fvtt-custom-dnd5e/) (its code is **not licensed for
reuse**; the list of ideas is all we take): Bloodied at a chosen share of hit points; instant death
and massive damage with a chosen line; what happens at 0 hit points for heroes and for monsters;
death saves (who sees the roll, the number to beat, what a rest clears); re-roll low hit dice;
negative hit points; initiative each round; speed-factor initiative; Inspiration on a chosen face
of the d20; average damage by kind of creature; mobs; a long rest that costs camp supplies;
encumbrance lines and weights; the base die for kinds of roll; the lists of abilities, skills,
conditions and damage types; greatest ability score and greatest level.

### Pathfinder 2e on Foundry

Its [package page](https://foundryvtt.com/packages/pf2e) says it supports "out of the box"
Proficiency Without Level, the Critical Hit deck and Automatic Bonus Progression. Which other
variants it carries was not confirmed.

Its smaller switch is the better lesson: a **toggle on the sheet that other rules ask about**. A
`RollOption` rule with `toggleable: true` puts a tick box on the sheet; other rules name it in
their `predicate`. It can have sub-choices, a state it starts in, and a "shown but greyed while X"
(`disabledIf`). This is our `toggle` effect and `requiresToggle`, already in `effects.js`. The same
idea one level up, at the table and not the hero, is a house rule.

### Fantasy Grounds

[Its effects page](https://fantasygroundsunity.atlassian.net/wiki/spaces/FGCP/pages/996642031/5E+Effects+for+Advanced+Automation):
an effect is a line of typed text (`Ring of Protection; AC:1; SAVE: 1`). Each effect has three
states: **On, Skip (leave out the next time only, then on again), Off (stays listed, counts for
nothing)**, and may be for the GM's eyes only. "Skip" is worth taking: a DM waiving a rule once is
not the DM turning it off. Its forum is the warning against typed effect text: users report that
the order of two parts changed the result and that a missing colon was silently read as "nothing
follows" ([thread](https://www.fantasygrounds.com/forums/archive/index.php/t-25925.html)).

## 4. How they show "what is touching this one"

- **Foundry dnd5e**: an Effects tab on each sheet listing its effects in groups (from memory:
  temporary, passive, inactive, and those switched off because the item is not worn or attuned);
  since 6.0 a changes tab that "gives you a more readable overview of the changes the effect
  makes"; a breakdown on Armor Class that names each thing counted. It is **one actor at a time**.
  There is no page that starts from a rule and lists who it touches.
- **Pathfinder 2e**: every roll carries its list of modifiers with name, type and whether each
  counted; "Inspect Roll" on a chat message shows the facts the roll was judged by. Per roll, not
  per rule.
- **Fantasy Grounds**: the effects sit on the combat tracker beside each creature, with who laid
  them and on whom, and only for creatures in the fight.
- **darsh-homebrew**: "showing what automation applies to an item".
- **doomring**: a tape of events from a fight.

So everybody answers "what is on this hero". Nobody answers "this switch: who is it changing right
now, and by how much". That second question is the user's, and it is cheap for us where it is dear
for them: we have a pure function from a hero to a sheet. **Work the sheet out twice, with the rule
and without, and show what differs.** That is honest by construction and cannot drift from the real
sums, which is the 6.1.2 bug avoided.

## 5. What the note misses, and matters here

1. **An honest word for how far a rule is carried out.** doomring's
   [capability page](https://doomring.tapestria.quest/capabilities/) marks each mechanic Resolved,
   Partial or Not modelled, says "any rule not listed as resolved should be assumed unenforced",
   and counts its spells: 234 of 339 do something, 105 load and do nothing. Our five states in
   `app/homebrew/live.js` (works by itself, has a button, you and the DM do this, nothing to count,
   not live yet) are the same idea and are already ours. **A house rule gets the same five
   states.** "Flanking" on a table of phones with no map is honestly "you and the DM do this", and
   a switch for it is still worth having: it tells every phone the table plays so.
2. **Kinds of switch.** The note treats "a mechanic" as one thing. In the tools that exist there
   are four, and they need different handling:
   - *a variant of a core rule* (rest length, critical hits, encumbrance): pick one of a few; read
     at one place in the code;
   - *an added subsystem* (Sanity, Renown, Bastions): changes what a sheet holds; data must outlive
     the switch being turned off;
   - *a content gate* (feats allowed, a book allowed): changes what may be chosen, and must say
     what becomes of a hero who already chose;
   - *an effect on creatures* (a blessing on the party, an antimagic room): this alone is an
     "effect" in Foundry's sense.
3. **Turning off must not destroy.** Foundry keeps the Sanity score when the switch goes off. A
   switch hides and stops counting; it never deletes what a player entered.
4. **Who may see a switch.** A table rule is for everybody ("homebrew" is OPEN in
   `tools/table.py`'s `PLAYER_SEES`: "the rules everybody plays by"). But a DM-only modifier (a
   secret curse, a hidden DC shift) is a secret, and here a secret is refused at the server. Foundry
   hides with the screen; we may not. A switch therefore needs to say which it is, and the "who is
   touched" list of a secret one must not be sent to a player.
5. **Where the switch is read.** In Foundry a setting is read wherever the code needs it, scattered.
   For us the numbers belong to `app/core/derive.js` and prices to `app/modes/shop/pricing.js`,
   both files that hold a hard rule. A switch should arrive there as data in one argument, not as a
   global looked up from many places.
6. **A rule waived once.** Fantasy Grounds' "Skip".
7. **Presets.** Foundry's rest variant is one choice that moves several numbers. "Gritty", "Heroic"
   are a named set of switches, and a DM wants to see what a set changes before taking it.
8. **Changing a rule mid-campaign.** None of the pages read says what happens to a fight under way
   when a rule flips. We keep a Story of events; the flip should be an event in it, so a later
   reader knows which rule a past roll was made under.

## 6. Lessons for a no-build vanilla JS app

This section is the research as it stood before the design was reviewed. The table "Lessons, and what became of each in the plan" above says which of these were taken, narrowed or dropped.

**Take**

- Never write an effect into a saved number. Work everything out from the base each time (Foundry;
  already our way).
- A closed, small list of what a rule can do, each with a form (ours: `EFFECT_TYPES`), over a
  general "path, mode, value". The general form is what brought Foundry its forbidden keys, its
  unshowable formulas and its order bugs.
- Their fixed order, as the rule of thumb where our types meet on one number: times, plus, "at
  most", "at least", "set". Our `ability_set` is already "at least" and `ac_formula` already "the
  best one".
- A name to stack by on every numeric rule. Same name: the strongest counts. Different names: they
  add. It makes a general rule of the one case `derive.js:146-151` already has, and it belongs
  where `totalOf` is called (`derive.js:194`, `:256`). That file holds a hard rule: a second pair
  of eyes reviews it.
- A small "when" on a rule, as data, in their six-kinds-of-roll shape (`d20`, `attack`, `check`,
  `save`, `damage`, `healing`) and with a handful of questions (which ability, which skill, melee
  or ranged, damage type, a condition the hero has). `advantage_rule` today keeps anything with a
  condition as "a reminder"; this is the step that lifts some of those to "works by itself".
- Built with menus, never typed JSON (their 6.0 and 6.0.1).
- Three states for a rule: on, off, and "not this once".
- One pass makes both the number and the list of what went into it.
- The page the user asked for, per switch: what it is in plain words; what on does and what off
  does; how far the app carries it out (the five states); who it is touching now, found by working
  each hero out with and without it.
- Rules as plain ES modules that Node can test without a browser (Moddable does exactly this, with
  9,458 tests by its own count).

**Avoid**

- A priority number for a person to set. It is there in Foundry because the general form needs it.
- Dice or free formulas in a value the sheet must show.
- Conditions on the target of a roll, at first. Even Foundry's does not do it; it is "you and the
  DM do this".
- An event bus with interceptors (rpg-toolkit, furlat). It suits an engine that runs a whole fight
  by itself. Ours is a sheet and a table of people; the screens redraw by rebuilding and the Story
  is already the record of events. A second bus would be a second engine, which
  the design for "every feature live" ("Not a second engine") already refuses.
- RFC 6902 patches as the way to change bundled rules. A patch names a path into a file; when the
  file's shape moves, every saved patch breaks, and the standard says one failed step fails the
  whole patch. What is worth keeping from it is one idea: `test` before `replace`, that is, "change
  this only if it still says what I saw". An override that names a thing by its id and carries the
  old value does that without paths.
- A switch that needs a reload or changes what is saved on every hero.
- A second reading of the rules to make the "what counts" list (the 6.1.2 bug).
- A rule that is listed as on and does nothing, unsaid (doomring's "inert" spells, said out loud,
  are the right way).

## 7. What was not done

- No project's code was read file by file or run. Claims about them are their own pages' claims.
- The links were opened once, on 2026-12-26, and not again for this file.
- The groups on Foundry dnd5e's Effects tab, the wording of Pathfinder's stacking rule and what the 2024 books did with flanking are from memory and marked so.
- The rule for the same spell cast twice was not found in the six SRD extracts. Nothing in the plan rests on it now.
- No issue was found in Foundry dnd5e's tracker that states the stacking fault; it is inferred from the docs and from the modules that mend it.
- Roll20, D&D Beyond and Owlbear were not looked at.
- Your PDFs were not seen. They are on your own computer.
