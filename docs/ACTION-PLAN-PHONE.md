# Action plan: the player's phone, laid out from the research

Written 2026-12-29, against 3.15.2 (`d928533`). It starts from your research notes on how a small
screen is laid out, reached and read. **Designed, not built.** The drawings are in
[PHONE-LAYOUT.html](PHONE-LAYOUT.html). The fight and the talk screen come first, because they are
the next thing to be built (`docs/ACTION-PLAN-ARENA.md`). The other player screens follow the
same frame later, in the order of section 6.

## 1. What the research says, and what it means here

Your notes cover five kinds of model. Three of them tell us how to lay out a screen. Two describe
what the browser already does for us.

| In your notes | What it says | What I added | The rule we take |
|---|---|---|---|
| The thumb's reach | The easy targets lie in an arc around the thumb | In a count of 780 people using a phone in the street, 49 in 100 held it in one hand, 36 held it in one and touched with the other, 15 used two thumbs. The bottom corners and the far top are the least accurate | Three bands. The top is for reading, the middle for looking, the bottom for doing. Nothing a turn needs is in a corner or at the top |
| Fitts's law | A tap takes longer the farther and the smaller the target | For fingers a second thing counts: a finger is not exact, however near the target. Small targets cost errors, not only time | What is pressed on a turn is at least 48 pixels high and as wide as half the screen. Everything else is at least 44 |
| The steering law | A drag takes longer the longer and narrower its path | A swipe through a row of cards is such a path | Nothing a turn needs is reached by a swipe or a drag. A row that scrolls sideways may only show more of what is already there |
| Information foraging | People weigh what they will gain against the taps and scrolling it costs, and follow the "scent" of a label | A button that says what will happen is tapped once. One that does not is tapped, read, and left again | Every button on a turn says what it will do before the tap: reaches, Disadvantage, 15 feet short |
| Hub and spoke | On a phone, scrolling costs so much that people go back to a hub | A sheet that rises from the bottom is a spoke that keeps the hub in sight. Guidelines warn against a sheet on a sheet, and against a sheet as tall as the screen | The room is the hub of a fight. Details open in one sheet from the bottom, never two, with a button to close it |
| A scale for letters | Sizes that grow by one ratio read as an order | The app uses 16 sizes on the player's screens | Six sizes, each about 1.22 times the last: 13, 15, 18, 22, 27, 34 |
| Constraint solvers, box trees | How a layout engine places boxes | The browser's own grid and flex are such an engine | Nothing to build. We state the layout as rows with one row that stretches |
| Rubber bands, gliding scroll, tiles, hit testing | How a browser scrolls and draws | They work only if a page scrolls the browser's own way | Nothing to build, and one rule: no scrolling of our own making |
| Hyperbolic browsers | A way to show thousands of pages at once | The player has five places | Does not apply |

One thing your notes do not cover, and the measurements show: **a thing shown twice costs twice
the room.** Hit points stand at the top of the fight room and again in the middle of it.

## 2. Today, measured

The app as it is, in a browser 360 pixels wide and 740 tall, with a level 5 wizard and a fight on.

| Screen | Screens long | Things to press | Smaller than 44 pixels | Sizes of letters |
|---|---|---|---|---|
| Fight room | 1.8 | 38 | 0 | 8 |
| Now | 2.1 | 30 | 0 | 8 |
| Hero | 4.8 | 65 | 0 | 13 |
| Pack | 1.5 | 25 | 3 | 6 |
| Market | 1.5 | 18 | 1 | 5 |
| Story | 2.5 | 28 | 1 | 6 |
| Roleplay | 2.0 | 19 | 0 | 5 |
| Party | 1.7 | 11 | 0 | 9 |

**The sizes of the buttons are already right.** Five things in all are under 44 pixels.

**The order of the rows is what is wrong.** In the fight room, at "Your turn!", not one of the
wizard's nine attacks is on the first screen. The first starts under the menu. End turn is 214
pixels below the bottom of the screen. Before the first attack come the turn banner, the turn
order, a row of what is used, the hit points, the tabs and the roll mode.

## 3. The frame

Every player screen gets the same three bands.

| Band | Where | What goes there | What never goes there |
|---|---|---|---|
| **Read** | The top 100 pixels | Who you are, how you are, whose turn it is | Anything a turn needs pressed. Hit points are the one thing pressed here, and they are big |
| **Look** | The middle. The only band that stretches | The scene, or the page's own content | Small buttons |
| **Do** | The bottom, above the menu | What you can do now, largest and likeliest first | Reading matter longer than two lines |

- **One screen for one moment.** What a turn needs fits a phone 360 by 640 with no scrolling.
- **Four buttons, then More.** The three likeliest things and a fourth that opens the rest in a
  sheet. Which three: what the hero's role suggests, among what reaches.
- **Either hand.** The buttons run the width of the screen, so a left thumb reaches as well as a
  right one.
- **One sheet at a time**, never taller than three quarters of the screen, with a close button
  and the phone's own Back.

## 4. The fight room, row by row

Drawings 2 and 3 of the layout page. Heights are for a phone 640 tall; on a taller one only the
scene grows.

| Band | Row | Height | What it holds | What it replaces |
|---|---|---|---|---|
| Read | The hero's bar | 56 | Name, hit points, AC. A tap on hit points changes them | The same bar. The second hit points box in the room goes |
| Read | The turn | 44 | Round, whose turn, who comes next | The banner and the row of cards, 200 pixels today |
| Look | The scene | 212 and up | The four places | The row of cards |
| Do | The words | 48 | What a tap on a foe means. Any Advantage or Disadvantage, with "Change" | The roll mode row. It opens from "Change" |
| Do | Tabs | 44 | Act, Powers, Items, Checks | The same tabs |
| Do | Four buttons | 120 | Three likeliest, and More | A list of every attack and spell |
| Do | End turn | 56 | With what is left of the turn written on it | The row of what is used, and End turn at the foot |
| | The menu | 60 | Five places | The same |

**What moved out of sight, and where it went.** Speed and spell DC go to the Powers tab.
Conditions show as marks on the hero's own figure and open on a tap. "Everyone in the fight" is
the scene. The table's dice go to the Checks tab.

**Before and after, on a phone 360 by 740.**

| On "Your turn!" | Today | Planned |
|---|---|---|
| Attacks on the first screen | 0 of 9 | 3, and More for the rest |
| End turn | 214 pixels below the screen | On the first screen |
| Fits a phone 640 tall | No | Yes |
| Places for hit points | 2 | 1 |

## 5. The talk screen

Drawing 4. The same frame: the person, their patience and their objection are read and looked
at; the ways to speak are done. Three ways and More, the likeliest by the hero's role. It has no
tabs and no End turn, so the room it saves goes to the scene.

## 6. The rest of the phone, later

The same frame, screen by screen, worst first by the measurements above. Each is a piece of work
of its own and none is started.

| Order | Screen | What the measurement shows | What the frame asks |
|---|---|---|---|
| 1 | Hero | 4.8 screens long, 65 things to press, 13 sizes of letters | A hub of parts, each opening as its own page, none longer than two screens |
| 2 | Story | 2.5 screens | Newest first on one screen, older behind "Earlier" |
| 3 | Now | 2.1 screens | The same four buttons and More as the fight room |
| 4 | Roleplay | 2.0 screens | What you can say at the bottom, what was said above it |
| 5 | Party | 1.7 screens, 9 sizes of letters | One screen |
| 6 | Pack and Market | 1.5 screens, 4 things under 44 pixels | Make those four bigger |
| 7 | Every screen | 16 sizes of letters in all | The six sizes of section 1 |

## 7. How we will know it worked

The same measurement, run again on the built screens, as a test that fails when a screen slips
back:

- On "Your turn!" at 360 by 640, three actions, More and End turn are on the first screen.
- Nothing pressed on a turn is under 48 pixels, and nothing anywhere is under 44.
- No sideways scrolling at 360 pixels.
- No more than six sizes of letters on a player's screen.

## 8. For you to decide

1. **Four buttons and More, or the whole list?** The plan shows three likeliest and More, so a
   turn fits one screen. A hero with many spells then needs one more tap for the rarer ones. The
   other way keeps the whole list and lets the screen scroll, as today.
2. **Which three?** The plan lets the app choose by role and by what reaches. The other way is to
   let each player pin their own three.
