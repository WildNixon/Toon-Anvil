# Action plan: tools and skills

Written 2026-12-25. Proposed as 3.13 and 3.14, after 3.12.

**This replaces a first draft that was wrong about where the app stands.** The
first draft was written on a branch still at 3.7.0, called itself 3.12, and
said 3.8 to 3.11 were not built. They are built: 3.11.0 is on the branch
`claude/bold-franklin-o752iv` (`4896088`, pull request 2), and 3.12 there is
"a talk that matters", social scenes, with its crew at work. This plan is
checked against that branch and against `docs/ACTION-PLAN-3.12.md` and
`docs/foundry/research/3.12-design.md` on it. File and line below are from
`4896088`.

It starts from one thing the user handed over:

- **A research note, "Tools and skills"**, on three kinds of source for the
  mathematics of a skill check: dice engines that work the odds out exactly,
  notebooks and simulators that estimate them, and writing on how the d20
  check behaves. Eight sources in all.

The user asked for it to be widened to what the app needs, with a DM's side
and a player's side, and put in an order as an update. The pictures are in
`docs/CHECKS-WIRING.html`: what joins to what, and where a check sits in an
evening at the table.

## 0. Where it stands

All fourteen are built, on the branch `claude/confident-hypatia-aaj15h`, joined
with 3.12.0. It is not released: the version is still 3.12.0, and the changelog
has it under "Unreleased" with what is not yet. Sections 1 to 7 are the plan as
it was written before that.

| ID | Built | Where | Still to do |
|---|---|---|---|
| CHK-01 | All | `core/fight.js`, not a new file | |
| CHK-02 | All | the sheet | |
| CHK-03 | All | `modes/sheet/extras.js` | |
| CHK-04 | All. A DC the DM tells shows on the phone's card with the chance | `ui/components/checkside.js` | Halfling Luck and Indomitable Might are named and not counted |
| CHK-05 | All: "Ask their phones", a DC told or kept, totals back on the desk, a typed total, second tries, a reload | `serve.py` and `tools/table.py` (the lines `check_called`, `check_answered`, `check_closed`), `core/checks.js`, `modes/dm/party.js`, `ui/components/checkside.js` | A stream has no seat, so a phone hears a call as a `pages` notice with no name and reads the log again |
| CHK-06 | All | `modes/dm/party.js` | |
| CHK-07 | All. Heavy armour's disadvantage on Stealth counts too | | |
| CHK-08 | All: "As a group", with the count on the DM's screen | `modes/dm/party.js`, `tally` in `core/checks.js` | |
| CHK-09 | All: a Stealth total kept as the DC to find a hero, the panel on the Stage, the phone ending it on an attack or a spoken spell | `modes/dm/hidden.js`, `comeOut` in `modes/sheet/extras.js` | Nothing ends it by itself on the DM's side |
| CHK-10 | All, with a tool too | `ui/components/effects.js`, `keysOf` in `core/tilts.js`, three lines of `core/derive.js` | |
| CHK-11 | All: "Call it" under an item, a rule, a stat block's entry, a generated trap, a page's part, a prepared line, and in Find | `modes/dm/callit.js` | Only the pack item, a rule, a stat block, the trap and Find for a rule are pressed in a test |
| CHK-12 | All | | |
| CHK-13 | All: begun on the sheet, counted by the DM's days or by long rests, landed by the Deck or the sheet | `core/crafting.js`, `modes/sheet/craft.js`, `turnDay` in `modes/dm/deck.js` | The DM judges helpers. A day turned back takes its work with it |
| CHK-14 | All | | |

The settled design had six defaults, and they are what is built: the DC is kept
unless the DM ticks "Tell them the DC"; a hidden hero's sheet shows Invisible
and the Stealth total; making counts every day the DM turns until it is put
aside, and long rests with no campaign; materials are lost on giving up; a roll
in the app shows on the table's dice and a typed total goes to the DM alone; the
DM judges helpers.

The two sides together are tested in `tests/test_checks_together.py`. The desk
alone is `tests/test_checks_phones.py` and `tests/test_checks_desk.py`, the
phone alone `tests/test_checks_phone_side.py`, the server `tests/test_checks_core.py`.

Not done before a release: the whole suite, the gym and `tools/session.py` on
this tree, a review of `core/derive.js`, `serve.py` and `tools/table.py` by
somebody who did not write them, and a night at a real table.

Three reviews of the joined work were answered in `tests/test_checks_repair.py`
and beside the older tests. What changed against the settled design: a roll for
another player's hero is refused at the server, and after "Ask their phones" the
desk counts a roll of the log only for a hero somebody plays ("rolled on their
sheet"); `may_use` counts what `derive()` counts and no longer any value of
`choices` or a tool named in words; a Help with a tool reaches an ally who is not
proficient with it (`tried` in `checkFor`); the Deck lands by itself only a job
that `byTheBook()` of `core/crafting.js` passes, and asks the DM about another.

Where it meets 3.12's talk: Reliable Talent counts there, and a Help for the
next check neither counts there nor is used up, because a talk has its own.

## 1. The research, source by source

Each link was opened on 2026-12-25. "Not read" means the page would not load
for a program, so nothing is claimed about it.

| Source | The note says | What it is | Use to the app |
|---|---|---|---|
| anydyce (dyceum.org) | A browser alternative to AnyDice with Reliable Talent, Guidance and tool advantage, kept in a link | The manual of `anydyce`, a Python picture layer over the `dyce` library, MIT. It has none of those D&D features built in; a person writes them | The idea only: a roll is a table of totals and their chances, and tables are added together |
| d20 (Python) | Reads dice expressions into a tree | Real (`avrae/d20`, MIT). The note's link goes to an encyclopedia page about the d20 System instead. It rolls dice. It does not work out odds | None. `app/core/dice.js` already reads and rolls expressions |
| DPRcalc | An open engine proved by tests | Not read | None claimed |
| TimidRobot/dnd_probabilities | Public-domain notebooks, advantage against luck | Real, CC0. Two notebooks | A second opinion on the advantage numbers. Its "luck" is the 2014 rule (see section 3) |
| ProbDnD_EN | An R app that estimates the chance of meeting a DC | Real. It estimates by rolling many times. No licence is stated | None. An estimate is the wrong tool for sums this small |
| D&D Stats (Streamlit) | A skill check calculator | Not read (it asks for a sign-in) | None claimed |
| RPG Stack Exchange 4213 | Each +1 is 5% | Not read | The claim is true and is used below |
| Tabletop Builds, part 2 | Formulas for `2d20kh1 + 1d4` and opposed rolls | Real. It gives closed formulas for a d20 plus one extra die, with and without advantage. It has nothing on opposed rolls | Its worked example (1d20 + 1d4 needing 7 is 66 in 80) is a test the app's own sums must pass |

**None of them can be put in the app, and none needs to be.** Three are
Python, one is R, and the app has no build step and takes no new dependency
without the user's word.

What the research settles is the method, and the app already uses it. Since
3.10 `app/core/fight.js` works out the chance of a hit and of a save by
counting faces (`hitChance`, `saveChance`), and lays dice over each other to
give every total of a damage roll with its chance (`spread`), "worked out and
not thrown". A check with Guidance on it is those two put together: the d20's
table and the added die's table. That piece is missing, and it is small.

Numbers worked out this way, for a hero with +5:

| DC | Plain | Advantage | Disadvantage | With Guidance | Advantage and Guidance | Reliable Talent | Tactical Mind (1d10 after a miss) |
|---|---|---|---|---|---|---|---|
| 10 | 80% | 96% | 64% | 92.5% | 99.1% | 100% | 97% |
| 15 | 55% | 79.8% | 30.2% | 67.5% | 89.1% | 100% | 82% |
| 20 | 30% | 51% | 9% | 42.5% | 66.6% | 30% | 57.5% |

Two things a table like this tells a DM that "+1 is 5%" does not. Advantage is
worth most in the middle (almost 25 points at DC 15, 16 at DC 10), and
Reliable Talent is all or nothing: it makes DC 15 certain and does nothing at
all for DC 20.

## 2. What the app does at 3.11.0

### What the first draft asked for and is already there

| The first draft asked for | It is built | Where |
|---|---|---|
| Advantage rules the app can read, and a roll armed by itself with the reason | Yes. A rule's own words are read; one that leaves a doubt stays a line on the sheet | `core/tilts.js`, `derive.js:229` |
| One description of a roll that the sheet and the dice both use | Yes: `{mod, advantage, disadvantage, dice}` from `derive()`, rolled by `rollOwn` | `dice.js:92` |
| Guidance on one named skill, and Bardic Inspiration offered after a miss | Yes, as dice others add to a roll | `data/effects.json`, `derive.js:235` |
| +5 and -5 on passive Perception | Yes | `derive.js:309` |
| A request to roll that goes from the DM to the phones, with a DC the server keeps back | Yes, for a save in a fight. The phone answers, the first total stands, the DM decides | `fight.js:717` (`newCall`), `table.py:827` (`_player_call`), `ui/components/fightside.js` |
| Haggling by Persuasion, Intimidation or Deception, with the keeper's stubbornness set by the DM | Yes, in 3.9 | `modes/shop/market.js`, `dm/shops.js:437` |
| The 2024 Influence rule, with regard as advantage or disadvantage | 3.12 builds it as the social scene | `core/social.js`, planned |
| Help | 3.12 gives one Help in a talk | planned |

So the largest piece of the first draft's design, one message for "roll
this", exists. What it does not do is leave the fight or ask for anything but
a save.

### What is still missing

| Side | Thing | Today |
|---|---|---|
| Player | Tool checks | The tools a hero is proficient with are a list of names (`sheet.js:1027`). Nothing reads a tool's ability, the tasks the book gives it with their DCs ("Pick a lock (DC 15)") or what it can craft, though all three are in `equipment.json` for all 25 tools |
| Player | Reliable Talent | Does nothing. `d20()` has no floor |
| Player | Tactical Mind | Does nothing. Second Wind is counted as uses and no check reads it |
| Player | Heroic Inspiration | Held and ticked off. Spending it rolls nothing again |
| Player | A natural 20 on a check | The roll card calls it a critical (`sheet.js:81`, `rollcard.js:61`). Only attack rolls have one |
| Player | A skill with another ability | Not offered: Strength for Intimidation, a barbarian's Primal Knowledge |
| Both | The chance of a check | Nothing says it. `saveChance` has no added dice and no floor |
| DM | Calling for a skill or tool check | Only a save, and only in a fight |
| DM | Setting a DC | No ladder (5 very easy to 30 nearly impossible), and no word on what a DC means for this party |
| DM | Passive scores | Perception is right. Investigation and Insight are 10 plus the modifier with no +5 or -5 (`dm/party.js:35`), and no other skill is offered |
| DM | Checks by several | No group check. No hero against a foe outside a talk |
| DM | Foes' skills | 216 of 330 monsters carry skills as words ("Perception +9"). Nothing reads them as numbers |

## 3. Where the research is thin or describes older rules

The app plays the 2024 rules (SRD 5.2.1). Each line below was read from the
app's own copy of the SRD in `app/data/compendium`, unless it says otherwise.

- **Luck.** One source compares advantage with luck. That is the 2014 Lucky
  feat, where a third die is rolled and one is chosen. It is not in the SRD
  the app carries, and the 2024 feat (as remembered, not read from the data)
  gives advantage and nothing else. Nothing to build.
- **Reliable Talent** is a rogue's at level 7, not 11, and covers tools as
  well as skills: "treat a d20 roll of 9 or lower as a 10".
- **Tool and skill together.** The note calls it a synergy. In 2024 it is a
  plain rule: proficiency with the tool adds the proficiency bonus, and
  proficiency in a skill that fits the same check gives advantage. This line
  is from the 2024 rules as remembered: the tool entries in the data carry an
  ability and DCs but not this sentence, so it wants reading in the SRD file
  before it is built. Which skill fits is the DM's call, not the app's.
- **Tactical Mind comes after a miss** and is kept if the check still fails,
  as Bardic Inspiration is. The app already has the shape for it: a die that
  is offered and spent by the roll (`one` in `effects.json`).
- **Heroic Inspiration** rolls one die again and the new roll must be used. It
  is not advantage. Its worth depends on what was rolled, so the app can say
  it exactly at the moment it matters: "roll again: 55% to pass".
- **A natural 20 or 1 means nothing on a check.**
- **Passive scores** take +5 for advantage and -5 for disadvantage, for every
  skill and not only Perception.
- **Hide** is a Stealth check against DC 15, and the total becomes the DC for
  anybody looking. This is the opposed roll the note asks about, and in 2024
  it is not two rolls at once.

### What the research left out

**The DM's half.** Every source answers "what are the chances of this roll".
None asks the question a DM has: what DC makes this interesting for the people
at my table. That needs the whole party's modifiers at once, which the DM's
party panel already has.

**Tools.** The note is called "Tools and skills" and has nothing on tools.
The data has a full entry for each of the 25, read by nothing.

**Secrets.** If odds are shown, a DC is shown. The app's rule is that a
secret is refused at the server. The save call already keeps to it: a phone
is sent the DC only when the DM says it, and until then is not told who made
it either, because "a total beside 'made it' is the DC, give or take". A
check must keep the same rule, and add one line to it: no chance is shown for
a DC that was not sent.

**Honest rounding.** 99.1% must not read as "certain" and 0.25% must not read
as "never". The app should say "almost certain" and "almost never" at the
ends, and the exact figure on a tap.

## 4. The design

Three additions to what is there. No new road through the server.

**The chance of a check** (`app/core/odds.js`, new, small). It takes the same
description `rollOwn` takes, with a DC, and gives the chance. It counts the
d20's faces as `saveChance` does, lays the added dice over them with
`spread`, and honours a floor. So the chance shown and the dice rolled read
one description and cannot disagree. Its answers can be compared with every
possible roll counted out, and with the published example.

**A floor and a tool in the description.** `d20()` takes a floor, for
Reliable Talent. `derive()` gives every tool a hero holds the same kind of
entry a skill has: its ability, the proficiency bonus, what leans the roll,
what dice are added. The tool's tasks and DCs are read from the words in
`equipment.json`.

**A call that is not only a save and not only in a fight.** The call of 3.10
names an ability, a DC, who is asked, and whether the DC is said. It gains a
skill or a tool in place of the save. The harder part is where it lives:
today it is a field of the fight's own record, and a check is mostly asked
for when there is no fight. It needs a home that a phone may read and not
write, guarded as the fight is. 3.12 makes exactly such a thing for a talk
(a record of a new kind, a fixed list of fields a phone is sent, a line from
a phone that waits for the DM). **This is the one part that should be
designed after 3.12 is in, by reading its code, and not before.**

## 5. The order

Two releases after 3.12, each with a player's side and a DM's side. Effort: S
is a day, M a few, L a week of the kind of work 3.6 was. The IDs are for the
Foundry's roadmap, if the plan is taken up.

### 3.13: a check, weighed

| ID | Side | What | Done when | Effort |
|---|---|---|---|---|
| CHK-01 | Both | The chance of a check | `odds.js` agrees with every roll counted out for a d20 plain, with advantage, with disadvantage, with a floor of 10 and with one or two added dice; gives 66 in 80 for 1d20 + 1d4 needing 7; and agrees with `saveChance` where there is no added die | S |
| CHK-02 | Player | Tool checks | A tool on the sheet opens to its ability, the book's tasks with their DCs, and a roll that adds the proficiency bonus. "With a skill" gives advantage when the hero is proficient in the one chosen. Guidance and what leans a roll count as they do for a skill | M |
| CHK-03 | Player | Floors and second tries | Reliable Talent lifts a low roll to 10 on a skill or tool the rogue is proficient in, and the card says so. Tactical Mind is offered after a failed check and spent only on a pass. Heroic Inspiration rolls the die again and keeps the new roll. A check is never called a critical | M |
| CHK-04 | Player | "What are my chances" | Against a DC the DM has said, or one the player types, a skill or tool says its chance in words and as a figure, and what each thing in hand would add | S |
| CHK-05 | DM | Call for a check, anywhere | With or without a fight the DM picks heroes, a skill or tool and a DC, said or kept. Each phone is asked by the panel that asks for a save today. The DM sees each total with passed or failed. A player is never sent a DC that was kept | L |
| CHK-06 | DM | The party's chances | Before calling, the DM sees every hero's chance at the DC chosen, and the book's ladder from 5 to 30 with the party's best and worst at each step | S |
| CHK-07 | Both | Passive scores, every skill | Advantage adds 5 and disadvantage takes 5 for any skill, as for Perception now. The DM's panel offers any skill, not three | S |

### 3.14: checks together

| ID | Side | What | Done when | Effort |
|---|---|---|---|---|
| CHK-08 | DM | Group check | One call to the party passes when half or more pass. The DM sees the chance before calling | M |
| CHK-09 | Both | Hide and find | A hero's Stealth total becomes the DC to find them, kept until they are found. A foe's passive Perception and skills, read from the bestiary as numbers, are compared with it | M |
| CHK-10 | Player | Help outside a talk | A hero lends advantage on a named skill or tool to one other hero's next check, and only if the helper is proficient | S |
| CHK-11 | DM | DCs that can be called | A generated trap, a lock and a tool's task carry a "call it" button that fills the check | S |
| CHK-12 | DM | The curve | A chart of the party's chance at every DC, one line a hero, drawn with the charts the app has | S |
| CHK-13 | Player | Making things with tools | A tool opens to what it can craft. Starting one says the days and the cost, and the DM is told | M |
| CHK-14 | Player | A skill with another ability | A check can be rolled with an ability other than its usual one when the DM says, and Primal Knowledge offers Strength by itself while raging | S |

### Later, if wanted

A skill challenge (so many passes before so many failures). A bench where the
DM tries a made-up modifier against a made-up DC. A shop's keeper as a talk of
3.12, in place of haggling's own rules.

## 6. How it meets 3.12

3.12 is being built by three hands on files of their own. This plan touches
none of them before it ships, and should not be started until it has.

| 3.12 | Touches | What to do |
|---|---|---|
| The engine works a talk's odds out exactly for its own band (`sim/social-bars.json`) | The same counting of faces | CHK-01 goes beside it. If 3.12 ships a helper for a d20's table, use that one and write no second |
| A line from a phone waits for the DM to press (`social_move`, `waiting()`) | A roll that answers a call does the same | CHK-05 uses the shared piece, if there is one, as the 3.12 design asks of 3.10's |
| A record of a new kind, with a fixed list of fields a phone is sent | The home a call needs outside a fight | CHK-05 is designed from that code, not from this page |
| One Help in a talk | CHK-10 | Leave the talk's Help alone. CHK-10 is for checks outside one |
| The store goes to version 5 | A new kind for a call would take 6 | One hand owns `db.js`, `serve.py` and `table.py` for the release, as m5-guard does |

Files that hold a hard rule and would be touched: `app/core/derive.js`
(CHK-02, CHK-07), `tools/table.py` and `serve.py` (CHK-05). Each change there
is reviewed by somebody who did not write it.

## 7. What needs deciding

1. **Is it 3.13 and 3.14, after the talk?** As written. It could also wait
   until two real talks have been played, since CHK-05 leans on what 3.12
   builds.
2. **Should a player see a chance at all?** As written: yes, for a DC the DM
   has said or one the player types, and never for one that was kept. Some
   tables think any percentage spoils the roll. It could be a switch the DM
   sets for the campaign. 3.12 took the same care with Interest: players see
   it only where the DM ticks it.
3. **Said or kept by default?** As written the DM chooses each time and the
   last choice is remembered. A save in a fight is kept unless said.
4. **Who chooses the skill that fits a tool?** As written the player picks it
   on a free roll and the DM names it in a call.
5. **Is crafting wanted?** It is the least like the rest, and it leans on the
   day count the Deck keeps.

## 8. What has not been tried

No evening has been played with it: it has been used by tests and by programs
that press the buttons, and not by people. Three of the eight sources could
not be read, and the Lucky feat is written from memory.

Read in the SRD since the plan was written: a tool and a fitting skill
together give advantage; making a thing costs half its price and takes a day
for every 10 GP, shared among those who work on it; the DC to influence
somebody is 15 or their Intelligence, whichever is higher. A group check is
**not** in the SRD. The app says "at least half" and does not name the SRD
for it.
