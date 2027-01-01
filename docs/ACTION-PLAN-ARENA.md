# Action plan: the arena, and a screen for talks

Written 2026-12-29, against 3.15.2 (`d928533`), and brought up to 3.29.0 on 2026-12-31. It starts
from your arena notes of 28 December: four places in a line, real feet underneath, people moved by
the attacks they make, and a screen of its own for talks. **The stage is built, in 3.30.0, and
distance counts on it since. The rest is a plan.** Section 0 says what is there and what comes next. The drawings of the screens, the flow
and the wiring are in [ARENA-DRAWINGS.html](ARENA-DRAWINGS.html). What joins to what, and how each
turn goes on the screens, is in [ARENA-WIRING.html](ARENA-WIRING.html).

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

### Built after 3.30.0: distance counts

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

### Next, in this order

1. **Setups, goals and roles for fights.**
2. **What is left of the talk screen.**
3. **A real board, copied by hand.** Then a photo.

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
on. The numbers this table had were used for other work: the order is in section 0.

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
