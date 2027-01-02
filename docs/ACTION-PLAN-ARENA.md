# Action plan: the arena, and a screen for talks

Written 2026-12-29, against 3.15.2 (`d928533`), and brought up to 3.29.0 on 2026-12-31. It starts
from your arena notes of 28 December: four places in a line, real feet underneath, people moved by
the attacks they make, and a screen of its own for talks. **The stage is built, in 3.30.0, and
distance counts on it since. The rest is a plan.** Section 0 says what is there and section 0a what comes next. The drawings of the screens, the flow
and the wiring are in [ARENA-DRAWINGS.html](ARENA-DRAWINGS.html). What joins to what, and how each
turn goes on the screens, is in [ARENA-WIRING.html](ARENA-WIRING.html). **What to do next is in section 0a**, misses are in
section 0b, and what is needed from you is in section 0c. What the DM said after playing is in section 0d,
and the plan from the written notes of that night in section 0e.

Your seven decisions stand and are not asked again: the app may know where people stand, with a
switch that starts off; turns, not timer bars; friends in a blast are hit; no half damage for the
back row; a front line gives half cover on both sides; a real board may come in by hand or by
photo; the DM sets up fights, talks and roles, and a role never changes a number.

## 0. Where it stands

### Built in 3.30.0: the stage

| Part | Where | What it does |
|---|---|---|
| The rules | `app/core/arena.js` | Feet between people, who is close to whom, a strike that walks, a shot that steps up, speed, blasts, the four places. Every case of your notes is a test |
| The fight | `app/modes/dm/runner.js` | `arena` and `arenaDm` on the fight, `at`, `on` and `walked` on each row. A new turn gives the feet back, Back puts the places back, whoever falls is on nobody |
| The DM's lanes | `app/modes/dm/lanes.js` | The switch, the four lanes, a foe that walks when it attacks, a hero that walks when their roll comes in, by hand, Undo, the gap |
| The players' stage | `app/modes/fight/stage.js`, `phone.js`, `room.js` | The four places on a phone, four lists on a wide screen, how far a tapped foe is, and the aim that goes out with an attack |
| The server | `tools/table.py` | A foe's place goes out after initiative. `arenaDm` and a foe's `walked` never do |
| Tests | `tests/test_stage.py` | The rules, what a phone is sent, the phone at 360 pixels, and a round on the DM's screen |

In 3.30.0 nothing counted yet. Since then it does:

### Built in 3.32.0: distance counts

| Part | Where | What it does |
|---|---|---|
| The rules | `app/core/arena.js` | `aimAt`, `halfCover`, `strikesAt`, `flanks`, `areaIn`, `inBlast`, `bestSpot`, `sparedBy` |
| A foe's roll | `app/modes/dm/lanes.js`, `fightdesk.js` | Long range, a foe on the shooter, Prone near and far, Pack Tactics, Flanking and 10-foot auras from the feet. Half Cover in the Armor Class. The DM's own choice wins |
| Strikes in passing | the same two | Offered for a turn, to whoever was left or run past and has a Reaction. None for Flyby and its like. Who can Disengage is said |
| Blasts | the same two, `app/core/fight.js` | Who stands inside is ticked, friends are named, the spot can be moved, Half Cover is 2 more on the Dexterity save |
| A player's roll | `app/modes/fight/stage.js`, `app/modes/sheet/extras.js`, `cast.js` | The same rules for the foe they tapped, a small word on each button, and a box that takes it off |
| The measuring | `app/sim/distance.js` | The fights of the written campaign twice, with the same dice: with places and without. The balancer does not use it |

**What it does to fights.** 1,000 campaigns and 10,000 of each built fight, each way with the same dice. Four
plain heroes, two in front and two in back:

| Fights | Wins in 100, as before | With distance |
|---|---|---|
| The written test campaign, levels 1 to 20 | 83.0 | 83.7 |
| Its whole days, without losing a fight | 69.8 | 72.1 |
| Built at high difficulty, level 3, up to 3 foes | 91.7 | 93.1 |
| Built at high difficulty, level 3, up to 5 foes | 54.7 | **60.7** |
| Built at high difficulty, level 5, up to 5 foes | 94.7 | 96.9 |

The campaign as a whole stays within the 5 points. The hardest small fights get easier by 6, because foes need a
turn to get there. Single levels move more, both ways: level 6 from 68.6 to 93.4, level 10 from 68.3 to 60.4.
What a free foe does is a guess (one in four goes for the back line). If none do, the campaign is at 80.1 and those
small fights at 48.9. If all do, 87.5 and 72.7.

**Not in it yet:** standing up for half the speed, Careful Spell and Sculpt Spells by themselves (the desk names
them and the DM unticks), abilities that lengthen a range, and the aim of a feature's own button.

### What the versions since changed for this plan

| Since the plan was written | What it means here |
|---|---|
| The phone got one fight screen with a scene, and a tap on a foe already aims at it | The stage is that scene in four places. The aim only had to be sent |
| A talk has the whole screen of a phone, and features count in a talk (3.29) | Of section 4, the person in the middle is there. Left: whoever spoke last stepping forward, Take them aside, and setups and roles for talks |
| Players see their chances against a foe | The attack buttons say "reaches" or "Disadvantage" in the same line |
| Features from a book have buttons that send damage and saves to the fight desk (3.29) | They can carry the aim too. Not done yet |
| The version numbers 3.16 to 3.20 were used for other work | Section 6 has no numbers any more, only the order |

### Where the build left the plan, and why

- **The switch is a button under "Add to the fight"**, "Stage", and the stage itself has "Turn off". The
  plan made it the rule "Near and far", but that row is a rule in words and belongs to the rules pages. Among
  the buttons of the turn there is no room for it on a laptop.
- **Who stands in back is remembered on the DM's browser**, for a hero and for a kind of foe. The plan had
  `homeLine` on the hero's sheet, which only the player writes.
- **The aim is checked on the DM's page, not on the server.** It counts at a row of a fight that has started,
  on the other side, for a hero in that fight. After initiative every row is sent to every player, so the
  server would let through the same aims.
- **"Behind you", a fifth place,** waits for the setups: nothing walks past a back line yet.

### Built after 3.32.0: the real board

The board is not copied by hand. It is made from the living map of the scene (`core/arena-map.js`), and its rules are `core/grid.js`.
`rulesOf(fight)` gives the rules of the four places or those of the squares under the same names, so that the desk and the phones ask one thing.
Left out: a fall is not rolled by itself, no spell leaves ground behind by itself (the DM paints it), and a shape is not turned by hand.

**The world engine and the map.** In a fight it has nothing to say: it counts in years and provinces. What a fight can use of the
world is the land of the region and the weather of the campaign's day, and those reach the arena through the living map. Out of a fight the engine
belongs on the world map, as what is true of a land today: a war, a ruin, a hard winter. That is for the work on the world engine, and is not built here.

### Next

The order is in section 0a. It was changed on 1 January 2027, after the stage was played on both sides.

## 0a. What playing it showed, and the plan from here

Written 2027-01-01, against 3.30.0. I ran the stage in a browser as a player (360 by 640, and 1300 wide)
and as the DM (1366 by 768 and 1366 by 680), and read the code under it. "Seen" means it was measured or is in
a picture of the screen. "Read" means it is plain from the code and was not played.

**In one line:** the stage knows where everybody stands, and hardly tells anybody. The player is not told
what reaches, and the DM is asked things the app already knows. So the easy use comes first, and the rules
that count distance come after it.

### What is wrong today

| No. | Who | What | How sure |
|---|---|---|---|
| H1 | DM | The player taps the Ogre and hits. The app walks the hero to the Ogre, and then asks the DM which of four foes the hit was for. Flow 2 of the wiring said "the foe filled in" | Seen |
| H2 | DM | The stage is a third list of the same people, over the strip and the rows. It is 288 pixels high with 8 fighters and 324 with 10. Of the rows with hit points, 8 of 8 are in sight without it, 2 of 8 with it, and with 10 fighters none. The plan asked for a fight with 4 heroes and 6 foes with no scrolling | Seen |
| H3 | DM | The switch is inside the closed fold "Add to the fight", so it is not in sight when a fight begins | Seen |
| H4 | DM | A foe's first attack takes five presses: open the list of targets, pick, attack, apply, next turn. Each goblin of a group does it alone, also when it already stands on somebody | Read |
| H5 | DM | The desk still asks by hand what the places could answer: who flanks, who is near for an aura, who stands in a blast, and Prone from near or far | Read |
| H6 | DM | No key moves anybody on the stage. M is earlier or later in the order | Seen |
| H7 | DM | Undo takes back only the last move. It stays on offer a whole round later, and then quietly puts a hero back where they stood the round before | Seen |
| P1 | Player | Aimed at an archer 60 feet away, the button says "Roll Unarmed Strike" and the panel "+5 to hit". Nothing says it is out of reach, and the name of the foe is gone | Seen |
| P2 | Player | A hero cannot move but by attacking. No falling back, no Dash, no Disengage, no standing behind a friend. "Move" only marks the movement as used | Seen |
| P3 | Player | With more than one foe and none tapped, the attack goes out with no aim, nobody walks, and nobody is told | Seen |
| P4 | Player | Only a foe can be aimed at. A healer who touches a friend at the other end stays where they are. 66 of the 339 spells have a range of touch | Read |
| P5 | Player | At 360 by 640 the third face in a place is cut off at the top, and an opened crowd of four shows two. The button "Fewer" is under the edge | Seen |
| P6 | Player | "Who is on me" shows only after a tap. All foes have the same claw mark | Seen |
| P7 | Player | On a wide screen everybody is drawn twice, and the attacks start at the lower edge | Seen |
| P8 | Player | Nothing says what the stage is the first time it is there | Seen |
| B1 | Player | The backdrop is a strip of 176 by 48 made for the top of a page, blown up 3.9 times on a small phone, 9.6 times on a tall one and 8.7 times on a wide screen. The sides are cut away and the squares are larger than the detail of the figures | Seen |
| B2 | Player | The names of the places stand on the picture with no solid panel, against the rule in `docs/ART-HANDOFF.md`, part 1 | Seen |
| B3 | Both | The picture comes from the land of the region. A fight in a tavern or a crypt is shown in the forest or the swamp | Read |

### What others do, and what is taken from it

| Found | What it gives here |
|---|---|
| [D&D Beyond's advice on abstract maps](https://www.dndbeyond.com/posts/360-using-abstract-maps) has a style with two sides and a front and back line, much like the stage. It warns that rulings must be clear before a player chooses | The four places stay. The result is shown before the roll, never after |
| The makers of Into the Breach [gave up good ideas for clarity](https://gamedeveloper.com/design/-i-into-the-breach-i-dev-on-ui-design-sacrifice-cool-ideas-for-the-sake-of-clarity-every-time-), and say a small movement tells more than words | The walk is shown as a pale figure at the place where the hero will stand |
| [Zones in 5e, by Sly Flourish](https://slyflourish.com/fate_style_zones_in_5e.html): a melee attack makes two people close, and areas catch an agreed number: small 2, medium 3, large 4, very large 8 or more | Close is already made by attacks. The numbers are the first guess for a blast |
| In his [poll of 2,800](https://slyflourish.com/facebook_surveys.html), 78% play on a grid, 14% in the mind, 8% with abstract distances. He says himself that his readers are not everybody | Most players think in feet, so the feet stay in sight beside the words |
| [Midi QOL for Foundry](https://foundryvtt.com/packages/midi-qol) fills in damage and saves, with nearly everything optional. [One player](https://www.dndbeyond.com/forums/d-d-beyond-general/general-discussion/82194-foundry-vtt-is-wowing-me) of such a table felt like a witness | The app fills in, and a person presses. Nothing lands by itself |
| The [free rules](https://www.dndbeyond.com/sources/dnd/free-rules/playing-the-game): any foe within 5 feet that sees you gives Disadvantage on a shot, not only the one you shoot at. Disengage stops strikes in passing. Movement may be split around the action | The words on the buttons, and moving before and after an attack |
| [WCAG 2.2](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html): a target of 24 pixels at least, 44 for the higher level, and [a way without dragging](https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements.html) | Tap a figure, tap a place. Buttons on a phone stay at 44 |
| A [study of four apps](https://www.nngroup.com/articles/mobile-tutorials/) found that people who read the tutorial did no better than those who skipped it | One line at the moment it is needed, and no tour |

I looked for a measured study of what slows a fight down and found none: only polls and what people
tell. So each step below is judged by presses and by what fits on the screen, which can be counted.

### The steps

Each can be played by itself. The switch stays off until the DM turns it on, and with it off everything is
as today. S, M and L are the sizes used in `docs/PROPOSAL-UNFINISHED.md`.

| Step | What | Mends | Size | Done when |
|---|---|---|---|---|
| **1. The app stops asking what it knows. Built** | A hit comes with the foe the player aimed at as the one big button, "Land 4 on Ogre", and the others behind "Somebody else". A spell that asks for a save ticks the foe aimed at. A foe that stands on somebody has that one picked as its target, and its next attack goes there unless the DM changes it. An attack with no aim says so on the phone before the roll: "At whom?" with the foes as buttons | H1, H4, P3 | M | A hit of a hero who aimed takes one press. A foe that is close needs three: attack, apply, next. Nothing lands without a press |
| **2. One list on the DM's desk. Built** | With the stage on, the four lanes are the list, as in drawing 3: hit points, Armor Class, feet left and Reaction on each line, and the same small menu, keys and bar as the rows have. The separate rows go. The switch stands in the row with "Enemy HP", or in "More" where there is no room. "Front lines 30 feet apart" goes into one small menu with "Turn off". Key P puts the picked one in a place: P, then 1 to 4 | H2, H3, H6 | L | 4 heroes and 6 foes at 1366 by 768 with no scrolling, and all 10 hit points in sight. At 1366 by 680 whoever is up and their target are in sight. Every test of the rows passes on the lanes |
| **3. The player sees what reaches, before the roll. Partly built, 3.32.0** | Each attack says one thing under its name: "reaches", "walk 25 ft", "15 ft short" or "Disadvantage: a foe is on you". The button names the foe: "Roll Shortbow at Archer". The line over it says the feet, and a pale figure shows where the hero will stand. Nothing is locked | P1, P8 | M | On a 360 pixel phone, every attack says whether it reaches with one foe tapped. The words are the same rules as the DM's page uses. The first time, one line says what the four places are, and it does not come again |
| **4. The player can move** | "Move" opens a small sheet: Closer to the foe, Back to your line, Behind a friend, Dash, Disengage, each with its feet. The phone sends a wish. The DM's page moves the hero, notes it with Undo, and the phone says "Sent" until the new place is there. A tap on a friend aims a spell or a touch at them | P2, P4 | L | A hero can attack, and fall back with the feet that are left. The server takes a wish only for one's own hero, in their own turn. A healer walks to the friend. No player can write a place |
| **5. A scene that can be read** | Three faces fit at 360 by 640, and a crowd opens as a list over the scene with its button in sight. A thin line joins those who trade blows. Names on a solid panel. On a wide screen the stage takes the place of the second row of faces. Foes get a shape by size, with no kind until the DM shows it | P5, P6, P7, B2 | M | Nothing is cut with 4 heroes and 8 foes at 360 by 640. Who is on you can be seen with no tap, and not by colour alone |
| **6. Better backdrops** | The order in `docs/ART-HANDOFF.md`, part 7: one picture for each of the ten lands and six for fights indoors, made for this screen. **Built, with the first three pictures: swamp, town and hall. 13 to go.** The DM picks the place of a fight, and it starts with the land of the region. Waits only for the pictures, and can go beside any step | B1, B3 | M, and the order | No picture is shown at a broken scale. The names of fighters can be read on all 16 |
| **7. Distance counts. Built, 3.32.0** | As planned before: speed, range, Disadvantage, half cover, strikes in passing. Now also Flanking, auras and Prone from the places. Each is a tick already set, which the DM can take off | H5 | L | The simulator shows fights within 5 points of today. Every ability is tested with a hero who has it and one who does not |
| **8. Blasts and groups. Blasts built, 3.32.0** | A blast ticks whom it likely catches, friends too, and the DM corrects it. Foes of one kind may take their turn together: one target, one roll each, one button for all that hit | H4, H5 | L | Six goblins take one turn with no more presses than two do. Each has its own d20 |
| **9. Setups, goals and roles. Then the talk screen.** (The real board is built, from the living map) | As in sections 4 and 6 | | L | As in section 6 |

**H7** goes with step 1: Undo is offered until the next turn begins. Older moves stay in a short list, each
with "Put back", which moves only that one. **Built.**

**What 3.32.0 brought from the other side.** Step 7 and the blasts of step 8 were built beside steps 1 and 2, and the two are
joined: "Rough" stands beside the feet between the front lines, and "Dash" on the row of whoever is up. A foe that goes on at
whoever it stands beside has its reach, cover and flanking worked out for that one. A spell that bursts starts at the foe the
player tapped. Of step 3 the words under each attack are there. The name of the foe on the button, the pale figure and the line
for the first time are not. Of step 8 foes of one kind taking their turn together is not.

**Where steps 1 and 2 left the plan.** The switch stands in the row "Hits on foes count for", because the row with
"Enemy HP" is full at 1366 pixels. The feet between the front lines and Undo stand beside it, so there is no small menu.
The fields for damage are on the row that is picked, and key D goes to them. While a foe's attacks are open, they take
part of the height: then the list scrolls to whoever walked, and not all ten are in sight at once.

### What to watch in these steps

- **The DM's own lanes are a big change to the most used screen.** Step 2 is behind the switch, so the rows
  of today stay as they are for whoever does not use the stage.
- **A hit that is filled in can be filled in wrong**, when the player forgot to tap another foe. So it is
  never landed by itself and the name of the foe is the largest word on the button.
- **Secrets.** "Reaches" uses only what the phone was sent: places, and the hero's own weapons. A foe's speed
  stays with the DM, so the phone never says "it can get to you".
- **Names must be read by whoever does not see the picture.** Each place, each join and each "reaches" is a word
  for a screen reader too.

## 0b. A miss does nothing

Written 2027-01-01, after misses were seen to do damage at the table. This holds with the stage on or off.

**Why it happened.** A phone does not know the foe's Armor Class, so it rolls the damage together with the attack and
sends both. That is quick, and it stays. But then the DM's page has to hold the damage back when the roll misses, and it did not.

| No. | What | State |
|---|---|---|
| M1 | Pressing a foe landed the damage even where its button said "misses" | **Mended.** It says "misses Ogre, AC 11. No damage." and "It hits after all" is there for a late die |
| M2 | A feature with its own button, 1d8 or a flat 5 more "when you hit", went out as damage that never misses. So did a feature that makes an attack of its own | **Mended.** The line says "only if the attack hit", and the DM is asked before anybody is hurt |
| M3 | The card on the phone said "8 damage", as if it had landed | **Mended.** "8 damage if it hits", for weapons and for spells that roll to hit |
| M4 | The DM answers twice: for the attack, and for the extra dice that go with it | **Mended.** One line says both, and one press lands or clears both |
| M5 | A feature that makes an attack of its own rolls no d20. The player rolls it by hand and says the total | Open |
| M6 | Divine Smite, and dice with a price, are paid when the roll is made. Only a natural 1 is spared, so a miss still costs the slot. The rules let the player decide after the hit | **Mended for the smite**: it is asked for on the card, after the hit. Dice of your own with a price are still paid with the roll |
| M7 | The player is never told if it hit. They hear it from the DM | **Mended.** Their phone says "Hit" or "Missed" |
| M8 | A foe with no Armor Class written down is hit by every roll | **Mended.** The DM is asked for it, and it is kept. "It hits" is there to say so at once |

| Step | What | Mends | Size | Done when |
|---|---|---|---|---|
| **A, built** | The extra dice carry the attack they go with. Missed, they go with it. Hit, they land on the same foe with the same press | M4 | M | One press for an attack and all that rides on it. A miss clears both |
| **B** | A feature that says "make a melee spell attack" rolls it, with the hero's own bonus | M5 | M | It shows "hits" or "misses" for each foe, as a weapon does |
| **C** | The DM's answer goes back to the phone: "Hit" or "Missed", with no Armor Class and no hit points | M7 | M | The phone that rolled says it within a few seconds, and no other number of the foe is sent |
| **D** | What has a price is offered after "Hit". Where the table wants it at once, as today, a miss gives it back | M6 | L, after C | A missed smite costs no slot. A double press gives back one slot, not two |
| **E, built** | A foe with no Armor Class asks the DM for it at the first attack | M8 | S | No roll lands on a foe whose Armor Class nobody knows, unless the DM says so |

**Order:** E and A are built. Then C, then D and B.

## 0c. Handoff: what is needed, and from whom

### Needed from you

| No. | What | Why | Without an answer |
|---|---|---|---|
| 1 | Read the pull request and merge it | The mended misses reach the table only then. Afterwards, load every open page again | Misses go on doing damage |
| 2 | Play one fight with the stage on, and say what is in the way | E and A of 0b and steps 1, 2 and 7 of 0a are built. What is left of step 3 is next, and then the player's own move | They go by what we measured |
| 3 | Look at the first three backdrops at the table, and say if the other 13 may be ordered (about $13.50) | Nothing is bought without your word | The other lands keep their strip |
| 4 | Divine Smite on a miss: may the slot come back by itself, or should it be asked for after the hit? | Step D. Advised: ask after the hit, as the rules have it | D waits |
| 5 | May a player's phone say "Hit" or "Missed"? | Step C. It tells them a little about the Armor Class, as a DM does aloud. Advised: yes | C and D wait |

### To try at the table

1. A player rolls low. Press the foe: no hit points go, and the line says that it misses.
2. A player uses a feature that adds damage when they hit. The attack and its extra dice are one line, and one press.
3. Magic Missile, or another spell that never misses: it still lands with one press.
4. A foe attacks and misses: there is no button that applies damage.
5. With the stage on, tap a foe on the phone and attack. The DM has one button, "Land 4 on Ogre".
6. On the DM's screen pick somebody, then P and 1 to 4: they stand in that place.

If damage still goes through somewhere, note **the name of the weapon, spell or feature**, the number rolled and the
foe's Armor Class. A feature is known by its words, so words we have not met can still slip by.

### For whoever builds next

| What | Where |
|---|---|
| Which attack do extra dice go with? | `rides` is written in `log()` in `app/core/events.js`, and read in `openHits()` |
| The stage as the list | `list()` in `app/modes/dm/lanes.js`; the rows are `combatantRow()` in `runner.js` |
| Does a hit land? One place decides | `gets()` and `aimedAt()` in `app/modes/dm/fightdesk.js` |
| What waits for the DM | `openHits()` in `app/core/fight.js`. `ifHit` marks what rides on an attack |
| Which words wait for a hit | `waitsForHit()` in `app/core/featurecards.js` |
| What a feature sends | `useCard()` in `app/core/heroacts.js` |
| What a smite costs, and when | `swingNow()` in `app/modes/sheet/extras.js` |
| Tests | `OnTheDesk` in `tests/test_v37_reach.py`, and `tests/test_feature_cards.py` |

Keep to these: nothing lands without a press, a foe's Armor Class never goes to a phone unless the DM shows it, and a
double press answers once.

## 0d. What the DM said after a night of play

From a talk on 2027-01-01. It was taken down by a machine and some answers were lost, so read it as notes and not as decisions.
Which version was played is not known.

| No. | What was said | What the app does now | What could follow |
|---|---|---|---|
| T1 | The damage was there before the DM saw the roll | **Mended.** Nothing lands without a press, and the number rolled stands first and large | Play it again. If it is still too fast: the roll first, and the damage after a second press, as a choice of the table |
| T2 | Whose turn it is, and the hit points, read clear | The turn strip and the rows | Keep both as they are |
| T3 | The heroes did not begin with all of their gear, and some spells did not say what casting them asks for | **Spells mended**: each card says "Casting needs", with the material. Gear: see N6 in section 0e | |
| T4 | Restrained in the app follows the rules: speed 0. The adventure had a kind that lets you walk | **Mended.** "Shackled" is there to start from: as Restrained, and they can walk | |
| T5 | Conditions that the DM writes | **Built.** Start from a condition, change a tick, and keep it. From then on it is one press among the conditions of a row | |
| T6 | The DM could roll nothing in a fight and used real dice | **Built.** "Dice", key Q: any die, and the checks and saves of a foe. A foe with no stat block can be given an attack | Play it |
| T7 | Going into a fight and out of it was muddy. The DM did not know where to take the scene, and scenes want to be split up better | **A part is built, in 3.32.0:** Out of combat shows the chapter, the scene, and the scenes of the chapter as steps to press. Going into a fight and out of it is as it was | Play that tab. The rest is N1 to N3 in section 0e |

**Since answered:** the written notes of the night came on 2027-01-01. They are in section 0e.

## 0e. The written notes of the night, and the plan from them

Three handwritten pages, from the DM and the players, read against 3.34.0. "Now" is from reading the code. None of it was
played for this table.

| No. | What was written | What the app does now | What to build |
|---|---|---|---|
| N1 | Trouble finding the way through the scenes. Too many "mini" chapters | Each heading of an adventure book becomes a page, and each page is a scene, however short. Pages can be joined by hand only | Short headings become parts of the scene above them. The DM sees the joined list once and can split or join. Nothing of the book is lost |
| N2 | Fighting is not fluid. Going in and out of it was muddy | A scene and its fight are two tabs. Ending a fight leaves the DM on Combat | One strip on both tabs: the scene, its fight, and what comes next. "Start the fight" brings the foes of the scene. Ending it goes back to the scene and offers the next one |
| N3 | Where to pause and save has to be clear | There is no pause. Everything is saved as it happens, and no screen says so. "Close the table" stands on Main alone, and its warning is about players losing their seats | "Pause" on every tab: the phones say so, and the fight, turn and timers stay. "Stop for tonight" beside it. A line that says when it was last saved |
| N4 | The DM needs the heroes' sheets close by, to change them on the fly. A party tab | Hit points, conditions and the pack can be changed, each in another place. There is no page of one hero for the DM | "Party" for the DM: a hero at a press, with hit points, slots, conditions, pack, spells and languages to change there |
| N5 | A message from the DM to one player is hard to find. Perhaps on the hero's sheet | It is there, as "Words", a fold far down beside the work, and only while a table is open | "Write to them" on that hero page, in the small menu of a row and beside each name of the party |
| N6 | Link the component to the cast. No arcane focus, or a component that is not on them: block the spell | 189 of the 339 spells have a material. The 56 with a price are looked for in the pack, and "I have it" goes past that. Of the other 133 nothing is asked, so a hero with no focus casts them | A spell with a material needs it, a Component Pouch or the focus of that class. Without it the button is shut and says what is missing. The DM can let it through once. A switch under Mechanics: shut, ask, or do not count |
| N7 | Spells need cards that open, with links to cast and to what they do | A card opens in a fight, with its ways to cast and what casting needs. In other lists less of it is there | The same card everywhere a spell is named, with Cast on it, and each condition it puts on as a link |
| N8 | Languages: added for players, a choice of them, and a section linked for the DM | Only the Ranger's and the Rogue's extra languages are chosen. Common and the two that everybody has are missing, and no sheet shows any | The choice when a hero is made, and later for those that are there. On the sheet. For the DM: who speaks what, in Party, in Talk, and beside the languages of a foe |
| N9 | Players: individual dice rolls | A press on an attack rolls to hit and damage at once. A player has no free die but the one the DM sends | Roll to hit, then the damage as a second press. A tray with any die. Real dice can be typed in |
| N10 | Players: hold an action during the turn | Ready is in the rules text alone | "Ready": what sets it off, and what they do. It stands with the DM in sight, one press lets it happen, and it takes the Reaction. It ends at their next turn. A spell held so uses its slot at once and needs Concentration |
| N11 | The ElevenLabs voice for lines has to be fixed | The code from the key to the recording was read and no fault was found. It was not tried, for it uses credits | What did it say, or not do? Then the cause can be found |
| N12 | Balance all spells and everything | Spells and classes of one's own can be measured against the book's | To agree first what it means, see below |

One line, on disguise and its material, was crossed out. That one is right as it is: Disguise Self has no material.

**The order:** first N3, N4 and N5, which are small and help the DM at once. Then N1 and N2 together, the way through the evening.
Then N6 and N8. Then N9 and N10. Then N7. N11 as soon as it is known what went wrong. N12 last, for the steps before it change what spells cost.

**What to watch.** N1 must not change pages the DM has written in, and a scene that was played keeps its marks. N6 starts as "ask" in a
campaign that is going on, or heroes made before it lose their spells in the middle of a fight. N9 changes the press that every player
knows, so it is a choice of the table.

**Decided by the DM, on 2027-01-01:**
1. N11: the voice works again. Nothing to build.
2. N12: what is official is the yardstick for homebrew, and is never changed itself.
3. N6: shut the button, and the DM can let one through.
4. N9: yes, the damage is a second press for everybody, with a switch.

**Built, all of it, for the release after 3.34.0.** Where it went another way than the table above says:
- N6: a campaign that is going on is asked, and a new one shuts. Under Mechanics it is "What a spell needs".
- N7: the card opens from the lists of a hero, from what somebody concentrates on, from a cast that waits for the DM, and from a
  stat block. A player who can cast it has Cast on it. Names inside longer texts are still plain words.
- N9: "The hit first, then the damage" under Mechanics turns it off. The DM hears the roll at once, and the damage when it is rolled.
- N10: "Ready" under Mechanics turns it off.
- N12: "All of them beside the book's" stands over the list of your own spells. Classes and subclasses had theirs. Monsters and magic
  items of your own are not measured yet.

**Answered, yes to both, and built.** The DM's screen knows the Armor Class and the cover, and sends the phone one word. The number
stays with the DM. With no foe tapped the DM presses whom it was for, and the DM can always say "Hits after all" or "It missed".
"Who says if it hits", under "The hit first, then the damage" in Mechanics, leaves it to the DM's press. Divine Smite is a button on
the card of a melee hit: which slot, and then the damage. A miss spends nothing. Where the damage is rolled at once, the box to tick
beforehand is still there.

## 1. What I checked, and what it changed

| Checked | Found | What the design does about it |
|---|---|---|
| Every file and function your notes name | All of them are there at 3.15.2. Only `app/core/arena.js` is new | Nothing. The joins in section 6 are real |
| Your sample rules, run against your own test cases | All of them come out as written but one: a hero with a 10 foot reach who strikes a foe that a friend already fights is counted as walking 5 feet and as close | Fixed in the rules: whoever strikes from reach does not become close |
| How a player's attack reaches the DM today | The DM hears only attacks that may have hit. A miss or a natural 1 never arrives. A hit moves nobody until the DM presses a foe | The player's aim goes out with every attack, hit or miss. The DM's page moves the hero when it hears it. Only the DM's page writes places, as the server already demands |
| Speeds of the 330 foes | 43 walk 10 feet or less, and 37 of those swim or fly. 107 can fly, 16 hover | "The first number is the walk" would strand a shark. The setup asks once whether the fight is in water or in the air, and suggests the right speed for those foes |
| Reaches of the foes' attacks | 271 reach 5 feet, 81 reach 10, 17 reach 15, 3 reach 30, 1 reaches 60 | The rules take any reach, not only 5 and 10 |
| Spell ranges | Your split holds: 150 reach 10 feet or less (72 of them are Self), 48 reach 15 to 30, 65 reach 60, 75 reach more | The four words stay |
| Spell areas | The app knows the area of 69 spells: 28 spheres, 20 cubes, 11 emanations, 6 cones, 2 lines, 2 cylinders. 20 of them start at the caster. 183 spells are marked as ones the app cannot run | Emanations and cylinders get a rule (section 3). For a spell the app cannot run, the DM gets its words and decides |
| What a phone is sent | Before initiative: a short list of allowed fields, so new ones stay secret by themselves. After initiative: everything except a list of named secrets | Everything of the arena that is the DM's alone lives under one name, `arenaDm`, so one line keeps it from the players, with a test |
| Foes hidden until initiative (3.15.2) | A setup such as Surrounded, or who is surprised, would give the foes away | Before the roll a phone draws only the heroes in their two places. The setup's name and the surprise ticks are in `arenaDm` |
| The book on strikes in passing | A strike is allowed only when somebody leaves a reach by their own move. A push or a teleport gives none | As in your notes. A strike is offered, never made, and the DM says no when the runner went round |
| Other games without a board | 13th Age lets an ally step in front of a runner. Tables that tried five or more distance words gave up on them, and say two distances matter most: 10 and 30 feet | Four words, used only for reading. The feet decide |
| A photo over home wifi | Nothing I found says a phone's own camera button is refused on a plain home address, and nothing proves it works | Still the first thing to try on a real iPhone and a real Android phone, before any code |
| The tag reader for photos | One package page lists it as free to use. The older project it was made from has no clear licence | It would be a new library, so it needs your word. The plan is a small reader of our own, or to wait |
| The balance simulator | Its standard is being moved to your written test campaign, with a band of 5 points | The same bar as "within 5 points of today". The measuring is agreed with that work before step 4 starts |

## 2. Two looks

The app already has two: the hero's own book for a player, and a working desk for the DM
(`docs/DESIGN.md`). The arena and the talk screen each get one of each, and never a mix.

| | The players' look: a stage in the book | The DM's look: the desk |
|---|---|---|
| Made for | A phone in one hand, 360 pixels wide | A laptop, 1366 by 680 |
| A fight is | A scene: the land, the ground, figures standing in four places | Four lanes of rows, one line for each toon |
| A talk is | The person in the middle of a room, the party at the edge | One row of numbers, and who has not spoken yet |
| Pictures | Pixel art for the scene. Line drawings for everything pressed | None. A circle is a hero, a square is a foe |
| Numbers | Only the player's own, and the feet to the foe they aim at | All of them: hit points, speed, feet left, reactions, roles |
| Words | One line of plain words under the scene | A list of what the app did, each with Undo |
| Sounds | For what happens to this player's hero, and the big moments | None new |
| Movement | A step forward, a shake when hit. Off when the phone asks for less | None |
| Fits | "Your turn" and the four attack buttons on the first screen | A fight with 4 heroes and 6 foes with no scrolling |

How the rows of the players' screens are ordered, and why, is in `docs/ACTION-PLAN-PHONE.md`.

The pictures the players' look will want are listed in `docs/ART-HANDOFF.md`, part 6: 35 to make
first, 42 after. The sounds are in `docs/SFX-HANDOFF.md`, set E: 25. The stage works before any
of them is made, with the class emblems and the land strips the app has.

## 2a. The fight screen

Drawings 1 and 3. The fight room that opens by itself stays, with its turn order on top. Under it
the plain list of faces becomes the stage.

**Four places, drawn from the feet.** A toon stands in the place whose starting line is nearest
to its feet. So a wolf that walked up to Borin is drawn in Your front beside him, with a small
mark joining the two. A fifth strip, Behind you, shows only while a foe is there.

**On a 360 pixel phone** each place is 82 pixels wide and a face is 56. Three faces fit in a
place. A fourth and more of the same kind fold into one face with a number, which opens on a tap.

**Tap a foe to aim.** The foe keeps a ring until the player taps another. One line under the stage
says what the tap means, in the book's words:

- "Wolf 2 is 55 feet away, far. Shortbow reaches. Dagger: Disadvantage, past 20 feet."
- "Goblin is 80 feet away. Half cover, +2 to its AC. Borin and Mira are in the way."
- "A foe is on you: Disadvantage on ranged attacks."

**The attack buttons say it too.** Each carries one small word: reaches, step up 10 feet,
Disadvantage, or 15 feet short. A button that falls short offers Dash. Nothing is locked: a player
can roll anyway, and the DM decides.

**Guesses are marked.** Where the app does not know the exact distance (friends in the same
place, a foe you are not fighting, who a blast catches) the number carries "about".

**The DM's desk** (drawing 3) shows the same four places as lanes of rows, with more on them: each foe's speed and feet
left, who has a reaction, the strikes that are offered, and Undo on every move the app made.
Dragging is never needed. A tap on a toon and then on a place moves it by hand.

**Starting a fight** (drawing 5). One sheet on the Combat tab:

1. A setup: the eight in your notes, each with a word on how it changes the fight, such as
   "easier for the party" or "harder".
2. How far apart: 30 feet, or tap to change, or roll it by the kind of land.
3. Who is surprised: nobody ticked at first.
4. A goal, if wanted, and whether the players see it.
5. Roles: the app's guess on every foe and hero, one tap to change.

Two taps start a prepared fight in any setup. An old prepared fight starts as it does today.

## 3. The rules under it

One new file, `app/core/arena.js`, with no screen in it. It follows the sample in your notes,
with these changes.

| Change | Why |
|---|---|
| Striking from reach never makes two people close | The one failing case in section 1 |
| A reach is any number of feet | 21 foes reach 15 feet or more |
| A foe's speed is picked by where the fight is: on land the walk, in water the swim, in the air the fly speed | 37 foes would otherwise stand still |
| An emanation counts feet from its caster. A cylinder counts as a sphere of its radius | 13 spells have these shapes |
| A spell that starts at the caster needs no range check, only who is inside | 20 spells |
| Every move returns what it was before | Back and Undo can put it right |
| A hero's move is made when the DM's page hears the attack, with its aim, hit or miss | Misses never reach the DM today |

**What is stored.** As in your notes: `at`, `on` and `walked` on each row, `arena` and `gap` on
the fight, `homeLine` on the hero, `aim` on a player's attack. Added: `where` on the fight (land,
water or air), and `arenaDm` on the fight for what only the DM may know.

**What stays the DM's, in `arenaDm`:** the setup's name, who is surprised, a goal until it is
shown, every foe's role, speed and feet walked, and the strikes on offer.

**What a player's phone works out by itself:** the distance to the foe it aims at, what its own
weapons and spells reach, and half cover. It has every hero's feet and, after initiative, every
foe's. It never has a foe's speed.

## 4. The talk screen

Drawings 2 and 4. As in your notes: the person in the middle, their objection between you and them, five
steps of Interest only where you show it, whoever speaks stepping forward, and Take them aside.
It draws what the talk rules already keep and changes no number.

Three new things go to phones, each named in the list of what a player may get, each with a test:
which hero spoke last, the portrait of a person the players may see, and whether the talk is
aside.

**Setups and roles for talks** are as in your notes: six setups that only fill in the form, five
hero roles that only sort the ways to speak, three roles for the people. The talk's test numbers
must come out the same with roles on and off.

When a talk turns into a fight, the room cuts to the arena: the hero who spoke last starts in
front.

## 5. Wiring

Who writes what, from the screen to the server. The full diagram, every connection with the test
that proves it, and six flows are in [ARENA-WIRING.html](ARENA-WIRING.html).

| What happens | On the phone | On the DM's page | On the server |
|---|---|---|---|
| A player taps a foe | Keeps the aim, shows distance, reach and cover | Nothing | Nothing |
| A player attacks | The roll goes into the Story with `aim` | Hears it, moves the hero, fills in the foe for a hit | Drops an aim that is not at a row this player was sent, and keeps the attack |
| The DM's foe attacks | Sees the new places | Moves the foe, offers strikes, writes the fight | Sends places to all, and nothing of `arenaDm` |
| A turn starts | Sees it | Sets `walked` back to 0 for that toon | As above |
| Back or Undo | Sees the old places | Puts `at`, `on` and `walked` back | As above |
| Before initiative | Draws only the heroes | Shows all, and says the players do not see it | Sends no foe, no place of a foe, no setup |
| The switch is off | The plain list of today | The fight desk of today | No arena field goes out |

Files a build would touch. The ones marked * are shared with the other work on this app and are
agreed before anybody starts.

| Step | Files |
|---|---|
| Rules | `app/core/arena.js` (new), `app/sw.js`, tests |
| Filling in | `app/modes/dm/fightdesk.js`, `app/modes/dm/runner.js` *, `app/core/fight.js`, `app/modes/sheet/extras.js`, `tools/table.py` * |
| Stage | `app/modes/fight/room.js`, `app/ui/design.css`, `app/data/table-rules.json` |
| Distance counts | `app/core/conditions.js`, `app/core/given.js`, `app/modes/dm/fightdesk.js`, and the simulator in `app/sim` * |
| Talk screen | `app/ui/components/sceneside.js`, `app/modes/dm/social.js`, `app/core/social.js`, `tools/table.py` *, `tools/shape.py` |
| Setups and roles | `app/core/prep.js`, `app/modes/dm/prep.js`, `app/modes/dm/generators.js`, `tools/table.py` * |

`docs/ACTION-PLAN-MECHANICS.md` says in section 9 that the app never knows where creatures stand.
That line changes in the same work as step 2.

## 6. Steps

Each step is a version that can be played by itself, and the switch stays off until you turn it
on. The numbers this table had were used for other work. **The order that counts is in section 0a**: what this
table calls next comes there as step 7, after the screens are easier.

| Step | What | Done when |
|---|---|---|
| Later | The talk screen, with setups and roles for talks. It needs nothing of the arena | The talk numbers come out the same. A hidden Interest cannot be read off the picture. A whole talk plays on a 360 pixel phone |
| **Built, 3.30.0** | The rules, the filling in, and the stage. People stand and move, and nothing counts yet | All of today's tests pass with the switch off. No phone gets a foe's place before initiative. 4 heroes and 6 foes fit a 360 pixel phone. A whole round needs no drag |
| Next | Distance counts: speed, range, Disadvantage, strikes in passing, half cover, blasts, and the abilities that change them | The simulator shows fights within 5 points of today, or you have chosen a bigger change. Every ability is tested with a hero who has it and one who does not |
| Then | Setups, goals and roles for fights | Any prepared fight starts in any setup with two taps. The same fight with the same dice gives the same result with roles on or off |
| Then | A real board, copied by hand | 10 toons are set in 20 taps. Every distance matches the book's grid rule. A fight with no board plays as before |
| Later | A photo of the board, then a phone on a tripod | First 20 real photos at your table, before any code |

Sprites and motion come after the stage and can wait for the art. The stage works with the portraits
and class emblems the app has. Foes start as plain shapes.

## 7. What could go wrong

- **The phone and the DM's page disagree for a moment.** A player rolls with the places they see,
  and a foe moved a second before. The roll stands, the DM's page shows what it would have been,
  and the DM can overrule it.
- **More taps for the DM than promised.** Your count was one or two a round. The stage step counts
  them in a played round with 4 heroes and 6 foes, and the step is not done above three.
- **A secret leaks through a picture.** A foe drawn before initiative, a goal, a role. Each has a
  test that reads what a player's phone is sent, not what it draws.
- **Fights get harder without anybody choosing it.** Your own test showed up to 4 wins fewer in
  100. The next step measures it in the app's simulator before it goes out.
- **Words from a read-in book mean something else here.** The rule from your notes holds: the
  book's feet, reach, range, area and cover, and no arena-only meaning for any of them.

## 8. For you to decide

1. **Which comes first: the talk screen, or the arena?** The plan puts the talk screen first,
   because it is small and changes no number.
2. **Strikes at a runner in open ground.** The plan offers one to each front fighter, and the DM
   says no. The other way is to offer them only in a hall or at a door, where nobody can go
   round. That is fewer taps and a little less by the book.
3. **How much new art before the first build.** The plan builds with the pictures the app has,
   and orders set E (35 pictures, about $25) once the stage has been played. The other way is to
   order set E first.
4. **The tag reader for photos** needs your word before any library comes in. It can wait until
   the photo step.
