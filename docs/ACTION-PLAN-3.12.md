# Action plan: tools and skills

Written 2026-12-25, against 3.7.0 (`e3f9e61`), while 3.8 to 3.11 are queued
and not built. It starts from one thing the user handed over:

- **A research note, "Tools and skills"**, on three kinds of source for the
  mathematics of a skill check: dice engines that work the odds out exactly,
  notebooks and simulators that estimate them, and writing on how the d20
  check behaves. Eight sources in all.

The user asked for it to be widened to what the app needs, with a DM's side
and a player's side, and put in an order as an update. The research is checked
below against the sources themselves, the code and the 2024 rules. The
pictures are in `docs/CHECKS-WIRING.html`: what joins to what, and where a
check sits in an evening at the table.

Nothing here is built. No file under `app/` was changed.

## 1. The research, source by source

Each link was opened on 2026-12-25. "Not read" means the page would not load
for a program, so nothing is claimed about it.

| Source | The note says | What it is | Use to the app |
|---|---|---|---|
| anydyce (dyceum.org) | A browser alternative to AnyDice with Reliable Talent, Guidance and tool advantage, kept in a link | The manual of `anydyce`, a Python picture layer over the `dyce` library, MIT. It has none of those D&D features built in; a person writes them | The idea only: a roll is a table of outcomes and their chances, and tables are added together |
| d20 (Python) | Reads dice expressions into a tree | Real (`avrae/d20`, MIT). The note's link goes to an encyclopedia page about the d20 System instead. It rolls dice. It does not work out odds | None. `app/core/dice.js` already reads and rolls expressions |
| DPRcalc | An open engine proved by tests | Not read | None claimed |
| TimidRobot/dnd_probabilities | Public-domain notebooks, advantage against luck | Real, CC0. Two notebooks | A second opinion on the advantage numbers. Its "luck" is the 2014 rule (see section 3) |
| ProbDnD_EN | An R app that estimates the chance of meeting a DC | Real. It estimates by rolling many times. No licence is stated | None. An estimate is the wrong tool for sums this small |
| D&D Stats (Streamlit) | A skill check calculator | Not read (it asks for a sign-in) | None claimed |
| RPG Stack Exchange 4213 | Each +1 is 5% | Not read | The claim is true and is used below |
| Tabletop Builds, part 2 | Formulas for `2d20kh1 + 1d4` and opposed rolls | Real. It gives closed formulas for a d20 plus one extra die, with and without advantage. It has nothing on opposed rolls | Its worked example (1d20 + 1d4 needing 7 is 66 in 80) is a test the app's own sums must pass |

**None of them can be put in the app, and none needs to be.** Three are
Python, one is R, and the app has no build step and takes no new dependency
without the user's word. Running Python in a phone's browser means a download
of several megabytes for a sum a page of JavaScript does exactly.

What the research does settle is the method. A d20 has twenty faces and a
Guidance die four, so every check in the game is a short table of totals and
their chances. Adding a die is one loop over two tables. The answer is exact,
it is the same on every phone, and it takes less time than drawing the number.
Simulation, which three of the eight sources use, gives a different answer
each time and is only worth having where a table cannot be written.

Numbers worked out this way, for a hero with +5:

| DC | Plain | Advantage | Disadvantage | With Guidance | Advantage and Guidance | Reliable Talent | Tactical Mind (1d10 after a miss) |
|---|---|---|---|---|---|---|---|
| 10 | 80% | 96% | 64% | 92.5% | 99.1% | 100% | 97% |
| 15 | 55% | 79.8% | 30.2% | 67.5% | 89.1% | 100% | 82% |
| 20 | 30% | 51% | 9% | 42.5% | 66.6% | 30% | 57.5% |

Two things a table like this tells a DM that "+1 is 5%" does not. Advantage is
worth most in the middle (almost 25 points at DC 15, 16 at DC 10) and
Reliable Talent is all or nothing: it makes DC 15 certain and does nothing at
all for DC 20.

## 2. What the app does today

"Exists" means it is in 3.7.0. File and line are from that version.

### The player's side

| Thing | Exists | Absent |
|---|---|---|
| Skill checks | Eighteen skills, each a button that rolls with its modifier and says how the modifier is made up (`sheet.js:839`). Proficiency, expertise, Jack of All Trades, bonuses from features and the exhaustion penalty are all counted (`derive.js:200`) | A skill with another ability (Strength for Intimidation, a barbarian's Primal Knowledge). Any word on the chance |
| Tool checks | The tools a hero is proficient with are listed with where each comes from (`sheet.js:873`) | Everything else. A tool cannot be tapped. Nothing reads the tool's ability, the tasks the book gives it with their DCs ("Pick a lock (DC 15)") or what it can craft, though all three are in `equipment.json` for all 25 tools |
| Advantage | Three buttons arm the next roll (`rollmode.js`). Advantage and disadvantage cancel (`dice.js:73`). A hampered ability forces disadvantage | The app never offers advantage by itself. The eleven advantage rules in the data are sentences ("Athletics checks") that the sheet shows and nothing reads. The tool-and-skill rule is missing |
| Extra dice | Bardic Inspiration and Second Wind are counted as uses | Nothing adds a die to a check: not Guidance, Bardic Inspiration or Tactical Mind |
| Floors and second tries | Heroic Inspiration is held and spent | Reliable Talent does nothing. Spending Heroic Inspiration rolls nothing again. Stroke of Luck and Indomitable Might do nothing |
| Passive scores | Passive Perception on the sheet (`derive.js:226`) | The +5 for advantage and -5 for disadvantage that the rule asks for |
| What the DM is told | Every roll goes to the Story as a `roll` with its faces and total (`sheet.js:62`) | What the roll was against, and whether it passed |

### The DM's side

| Thing | Exists | Absent |
|---|---|---|
| The party at a glance | Armour class and passive Perception, Investigation and Insight for every hero (`dm/party.js`) | Any other skill. Who is best at what |
| Calling for a check | The DM says it aloud. The roll shows on the dice rail | A way to ask one hero, some or all for a named check. A DC. A check the players roll without knowing the DC |
| Setting a DC | A generated trap carries a save DC (`dm/panels.js:407`). A shop's keeper has a haggling DC (`shop.js:328`) | The book's ladder (5 very easy to 30 nearly impossible) and what each step means for this party tonight |
| Checks by several | Nothing | A group check, a hero helping another, a hero against a foe |
| Foes' skills | 216 of 330 monsters carry skills as words ("Perception +9"), and every one has a passive Perception in its senses | Nothing reads them as numbers |
| Persuading somebody | Haggling is a Persuasion check with its own code. A shop's regard for the party is kept from -10 to 10 | The 2024 Influence rule, which is what a keeper's stubbornness and a friend's welcome already are |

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
- **Guidance names one skill** when it is cast and lasts a minute under
  concentration. It is not +1d4 on every check.
- **Bardic Inspiration and Tactical Mind come after a miss**, and are kept if
  the check still fails. For the chance of success this is the same as adding
  the die, which is why the table above can show them. For the resource it is
  not: the app must ask after the roll, not before.
- **Heroic Inspiration** rolls one die again and the new roll must be used. It
  is not advantage. Its worth depends on what was rolled, so the app can say
  it exactly at the moment it matters: "roll again: 55% to pass".
- **A natural 20 or 1 means nothing on a check.** Only attack rolls have
  them. The roll card should not call a check a critical. Today it does.
- **Passive scores** take +5 for advantage and -5 for disadvantage.
- **Help** gives advantage on a check, and the helper must be proficient in
  the skill or tool.
- **Hide** is a Stealth check against DC 15, and the total becomes the DC for
  anybody looking. This is the opposed roll the note asks about, and in 2024
  it is not two rolls at once.
- **Influence** is the 2024 rule for moving a creature that hesitates: a
  check by Deception, Intimidation, Performance, Persuasion or Animal
  Handling, with advantage if it is friendly and disadvantage if hostile. The
  first sentences were read from the data; the DC (15, or the creature's
  Intelligence if that is higher) is as remembered.

### What the research left out

**The DM's half.** Every source answers "what are the chances of this roll".
None asks the question a DM has: what DC makes this interesting for the people
at my table. That needs the whole party's modifiers at once, which the DM's
party panel already has.

**A check is asked for, not only rolled.** The app's largest gap is not
mathematics. A player rolls, and the DM reads a total. Nobody tells the app
what the roll was for, so it can never say "passed" or keep a secret DC.

**Tools.** The note is called "Tools and skills" and has nothing on tools.
The data has a full entry for each of the 25, read by nothing.

**Secrets.** If odds are shown, a DC is shown. The app's rule is that a
secret is refused at the server, not hidden on the screen. So a check with a
secret DC must reach a phone with no DC in it, the phone must show no odds,
and the pass or fail must be worked out where the DC is.

**Honest rounding.** 99.1% must not read as "certain" and 0.25% must not read
as "never". The app should say "almost certain" and "almost never" at the
ends, and the exact figure on a tap.

## 4. The design

Three small pieces, and everything else is a screen that uses them.

**One table of chances** (`app/core/odds.js`, new). A roll is a list of
totals with the chance of each. It knows a d20 plain, with advantage, with
disadvantage, with a floor, and how to add a die or a flat number. Its answers
are fractions of 400 and their multiples, so a test can compare them with
every possible roll counted out, and with the published example. About a
hundred lines, no dependency.

**One description of a check** (`app/core/check.js`, new). What ability, what
skill or tool, what modifier and why, what gives advantage or disadvantage and
where each comes from, what extra dice may be added, what floor applies. The
sheet's roll and the odds both read this one description, so the chance shown
can never disagree with the dice rolled. `dice.js` keeps rolling; it is not
changed except to take a floor.

To write that description, the eleven advantage rules in the data gain the
skills, abilities or tools they cover beside their sentence, and the
Homebrew effect editor offers the same. A rule the app cannot read stays a
sentence the player acts on, as now.

**One call** (a new Story event, `check_called`, that only the DM may write).
It names who is asked, for what, and the DC. A hero's roll that answers a call
carries the call's number. Two kinds:

- *Open*: the DC is sent. The phone shows the chance and says passed or failed.
- *Secret*: `tools/table.py` drops the DC before a player is sent the call.
  The phone shows no chance. The DM's desk, which has the DC, says who
  passed. The total is still the player's to see, as it would be at a table.

This is the same road a save asked of a hero will take in 3.10 (CAST-07 asks
the DM's foes; the other direction is this). They should be one message with
two uses, which is why question 4 below is worth answering before 3.10 is
built.

## 5. The order

Two releases after 3.11, each standing by itself and each with a player's
side and a DM's side. Effort: S is a day, M a few, L a week of the kind of
work 3.6 was. The IDs are for the Foundry's roadmap, if the plan is taken up.

### 3.12: a check, weighed

| ID | Side | What | Done when | Effort |
|---|---|---|---|---|
| CHK-01 | Both | The table of chances | `odds.js` agrees with every roll counted out for a d20 plain, with advantage, with disadvantage, with a floor of 10 and with one or two extra dice, and gives 66 in 80 for 1d20 + 1d4 needing 7 | M |
| CHK-02 | Both | One description of a check | Every skill, ability and tool roll on the sheet is made from it. The data's advantage rules that name a skill, ability or tool are read, and the sheet arms the roll by itself and says why | M |
| CHK-03 | Player | Tool checks | A tool on the sheet opens to its ability, the book's tasks with their DCs, and a roll that adds the proficiency bonus. "With a skill" gives advantage when the hero is proficient in the one chosen | M |
| CHK-04 | Player | Dice and floors that are owed | Guidance on a named skill adds 1d4. After a failed check the sheet offers Bardic Inspiration or Tactical Mind and spends it only on a pass. Reliable Talent lifts a low roll to 10 and the card says so. Heroic Inspiration rolls again and keeps the new roll. A check is never called a critical | M |
| CHK-05 | Player | "What are my chances" | Against a DC the DM has shown, or one the player types, a skill or tool says its chance in words and as a figure, and what each thing in hand would add | S |
| CHK-06 | DM | Call for a check | From the Deck the DM picks heroes, a skill or tool and a DC, open or secret. Each phone is asked. The DM sees each total with passed or failed. A player is never sent a secret DC | L |
| CHK-07 | DM | The party's chances | Before calling, the DM sees every hero's chance at the DC chosen, and the book's ladder from 5 to 30 with the party's best and worst at each step | S |
| CHK-08 | Both | Passive scores, right | Advantage adds 5 and disadvantage takes 5, on the sheet and in the DM's party panel. The panel offers any skill, not three | S |

### 3.13: checks together

| ID | Side | What | Done when | Effort |
|---|---|---|---|---|
| CHK-09 | DM | Group check | One call to the party passes when half or more pass. The DM sees the chance before calling | M |
| CHK-10 | Both | Hide and find | A hero's Stealth total becomes the DC to find them, kept until they are found. A foe's passive Perception and skill, read from the bestiary, is compared with it | M |
| CHK-11 | Player | Help | A hero lends advantage on a named skill or tool to one other hero's next check, and only if the helper is proficient | S |
| CHK-12 | DM | DCs that can be called | A generated trap, a lock and a tool's task carry a "call it" button that fills the check | S |
| CHK-13 | Both | Influence | A check on somebody who hesitates takes advantage or disadvantage from how they regard the party. A shop's keeper uses the same rule as any other person | M |
| CHK-14 | DM | The curve | A chart of the party's chance at every DC, one line a hero, drawn with the charts the app has | S |
| CHK-15 | Player | Making things with tools | A tool opens to what it can craft. Starting one says the days and the cost, and the DM is told | M |

### Later, if wanted

A skill challenge (so many passes before so many failures). A bench where the
DM tries a made-up modifier against a made-up DC. Checks for a hero the DM
plays.

## 6. How it meets what is queued

Nothing in 3.8 to 3.11 has to change for this plan, and this plan waits for
them. Four places touch.

| Queued | Touches | What to do |
|---|---|---|
| ITEM-01, effects on items (3.8) | An item that gives advantage on a skill, such as a cloak that helps hiding, is an advantage rule on an item | Nothing now. When CHK-02 makes advantage rules readable, items get it with features |
| MKT-03, haggling three ways (3.9) | It is the Influence rule in a shop | Build it as planned. CHK-13 then moves it onto the shared check, and its tests keep it honest |
| CAST-07, a cast reaches the DM's fight (3.10) | A request for a roll, sent from one side to the other | Shape its message so a call for a check can be the same message. See question 4 |
| FORGE-01, made items (3.11) | A made item may carry a skill bonus or advantage | Nothing now |

Files that hold a hard rule and would be touched: `app/core/derive.js`
(CHK-02, CHK-08), `tools/table.py` and `serve.py` (CHK-06). Each change there
is reviewed by somebody who did not write it.

## 7. What needs deciding

1. **Is the order right?** 3.12 and 3.13 after 3.11, as written. The other
   choice is 3.12 before 3.10, so that casting and checks share one message
   from the start.
2. **Should a player see a chance at all?** As written: yes, for a DC the DM
   has shown or one the player types, and never for a secret one. Some tables
   think any percentage spoils the roll. It could be a switch the DM sets for
   the campaign.
3. **Open or secret by default?** As written the DM chooses each time and the
   last choice is remembered.
4. **One message for "roll this" in both directions?** As written, yes, and
   3.10's CAST-07 is asked to leave room for it. It costs 3.10 a little
   thought and saves 3.12 a second road through the server.
5. **Does the app say passed and failed, or only the DM?** As written the app
   says it for an open DC and the DM's desk says it for a secret one. The DM
   can always overrule, because the table is where rules are bent.
6. **Who chooses the skill that fits a tool?** As written the player picks it
   on a free roll and the DM names it in a call.
7. **Is crafting wanted?** It is the least like the rest, and it leans on the
   day count the Deck keeps.

## 8. What has not been tried

Nothing in this plan is built, so nothing in it has been used. Three of the
eight sources could not be read. The 2024 rules for tool and skill together,
the Lucky feat, the DC for Influence and the cost and time of crafting are
written from memory and not from the SRD file. A group check is a rule of the
DM's book, and whether the SRD carries it was not checked. The numbers in
section 1 were worked out by a short program written for this plan, not by
code in the app.
