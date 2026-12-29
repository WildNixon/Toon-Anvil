# Action plan: a desk for the DM, a phone for the player

Written 2026-12-26, against 3.13.0 (`c06ab26`). Built as 3.14.0; what differs is at the end. It starts from your notes on cards, edge menus,
hub and spoke, links in the text, and step by step. **Not in it:** level up in steps, and the quick button by hold and flick. The working drawings,
the flows and the wiring are on the [design canvas](https://claude.ai/artifact/QBHmGr7AsbUHyguTNorDbX),
which is private to you.

## 1. What is wrong today

Measured in the running app: one level 1 wizard, a fight on, the table open.

| On the phone, 390 by 844 | Today | Aim |
|---|---|---|
| Places in the menu you can see on Play | 3 of 8 | 5 of 5 |
| Rows of the app before your own things start | 212 px | 56 px |
| Length of Play | 5.3 screens | Now: 1. Hero: 2 at most in each part |
| Way to a skill | Scroll 4.4 screens | 2 taps |
| Places to change hit points | 2 | 1, from every screen |
| Buttons within reach of the thumb on Play | 8 of the 27 you see | The menu, the quick button, and the answer on every card |

| On the laptop, 1366 by 680 | Today | Aim |
|---|---|---|
| Entries in the menu | 10 | 5, the Workshop and Settings |
| Width that is used | 1140 px | All of it |
| Length of Deck, Stage and Screen | 4, 1.6 and 2 screens | A fight fits on one |
| Two screens that do the same | Stage and Screen | None |
| Looking up a person in a fight | You leave the fight | It opens beside it |

A higher level hero makes Play longer still, so the aims are checked with one of level 1 and one of level 20.

## 2. What the research says, and where each idea goes

| Your note | What is known | What we do with it |
|---|---|---|
| **Cards and stacks** | A swipe is hidden, so it needs a button that does the same ([NN/g](https://www.nngroup.com/articles/contextual-swipe/), [WCAG 2.5.1](https://www.w3.org/WAI/WCAG22/Understanding/pointer-gestures), [2.5.7](https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements)). An interruption between two steps costs less than one in the middle ([Iqbal and Bailey](https://experts.illinois.edu/en/publications/effects-of-intelligent-notification-management-on-users-and-their/)) | Phone: **everything that comes to a player is a card**. Yes and no are buttons. A swipe only means later. During your turn cards wait, except a save or a check |
| **Edge and radial menus** | A pie is quicker than a list, with fewer mistakes, up to about eight things ([Callahan and others](https://sites.umiacs.umd.edu/node/16962)). Flicks need to be learned ([Buxton](https://billbuxton.com/MMUserLearn.html)) | Phone: one **quick button** at the thumb with five things. Tap it, or hold and flick. All five are also on a screen. Desk: a right click on a fighter |
| **Hub and spoke** | A menu you can see is used more than a hidden one ([NN/g](https://www.nngroup.com/articles/hamburger-menus/)). Three to five places in a bar on a phone, a rail on a wide screen ([Android](https://developer.android.com/develop/adaptive-apps/guides/build-adaptive-navigation)) | Five places at the foot of the phone, a rail on the desk. One thing (a spell, an item, a person) opens with one **Back** |
| **Links in the text** | They keep you where you are | The app has them already. On the desk they now open **beside** the work |
| **Step by step** | It suits what is done seldom and in order | Joining, level up, a rest, giving or trading. Never for a turn: that must be one tap |

Not known: nobody has measured whether three, four or five places is best at a game table. Five is your
own number for the desk, and the most the guides allow on a phone. A real evening will tell.

## 3. The phone

**The top, one row:** your hero (tap for another hero, Build, Lobby, Find, Settings), hit points (tap to change), AC, and the cards with their number.

**The foot, five places:**

1. **Now** changes by itself: your turn, who goes, a talk, or the place you are in.
2. **Hero** in three parts: Numbers, Spells, Features (with the rests).
3. **Pack:** what you carry, coins, giving and trading, and the shop while one is open.
4. **Story:** what happened, promises, people, and every card you ever got.
5. **Party:** everybody, the map, the party chest.

**Rules for cards**

- Order: what the table waits for (a save, a check), then what a person waits for (a trade, a question), then gifts, then words and pictures.
- A save or a check comes up at once. All others wait until your turn is over, or until you tap the number.
- Later puts it at the back. Nothing is lost: Story keeps it, answered or not.
- Something done on one phone goes away on the other. Two people cannot both take one gift: the server decides, as it does for trades now.
- Less movement on the phone means no flying cards. An iPhone does not buzz for a web page, so nothing depends on it.

## 4. The desk

- **Rail, left:** Main, Combat, Out of combat, Talk, Campaign. Keys 1 to 5. Below it the **Workshop** (Prep, World, World book, Story, Setup) and Settings. In Run the Workshop is folded.
- **Middle:** the work. In a fight, the order and the one you picked stand next to each other.
- **Right, the same on every tab:** *Waiting for you* (hits, saves, trades, words), the party with their passive numbers, dice and voices. A person or a monster you look up opens here, and Esc goes back.
- **From 1700 px on** a fourth column holds what you keep open: the map, a monster, a rule.
- **Keys:** N next turn, D damage, H heal, C condition, S save, E effect, / find. None of them works while you type. Every one stands on its button.
- On a tablet or a phone the DM gets the rail as a bar at the foot, and the right side as a drawer. It works, but it is not what this is drawn for.

## 5. Wiring

What comes to a player, from the button that sends it to the phone. All of it goes through one new file.

| What | Kept or sent by | Heard by today | Ends today as | Then |
|---|---|---|---|---|
| A save the DM calls | `encounters` | `ui/components/fightside.js` | a panel on Play | card, at once |
| A check the DM calls | `/api/events` (since 3.15.0) | `checkside.js` | nothing, before 3.15.0 | card, at once |
| A trade | `/api/trade` | `ui/trade.js` | a line at the foot | card |
| A picture or a letter | `pages`, given | `ui/handout.js` | over the whole screen | card, tap for the whole screen |
| A note from the DM | `pages`, shown | `modes/table/heard.js` | a line, gone in 4 seconds | card |
| An effect or healing | `/api/give` | `ui/components/effects.js` | a line, gone in 4 seconds | card |
| **An item from the DM** | `characters` and the Story | `app.js` | **nothing says so** | card |
| Leave to level up | `/api/table/grant` | `app.js` | a banner on Play | card, then step by step |
| A talk that opens | `scenes` | `ui/components/sceneside.js` | a panel on Play and Party | Now, and a card if you are elsewhere |
| **A word from the DM or a player** | a new kind of line in `/api/events` | nothing | **cannot be done** | card |

New files:

- `app/core/cards.js`: the list, the order, when a card may come up. No screen in it, so it can be tested alone.
- `app/ui/cards.js`: the stack and the number.
- `app/ui/quick.js`: the quick button, and the same menu for a right click on the desk.
- `app/ui/beside.js`: the right side of the desk, with what waits and what you looked up.

What stays: every door of the server but one, all records, all of the rules. The files that hear things today
go on hearing them, and hand them to `core/cards.js` instead of drawing their own line. The one new thing on the server
is the line for a word. The server gives it only to the one it is for (`redact_events` in `tools/table.py`)
and stamps who sent it, so nobody can write in another's name.

**Where the old screens go.** Phone: Play becomes Now, Hero and Pack. Market goes into Pack. Roleplay and Chronicle become
Story. Party stays. Build, Lobby and Settings are behind your name. Desk: Stage goes into Combat, Talk and the right side.
Screen becomes the rail. Deck becomes Campaign. Prep, World, World book, Story and Setup are the Workshop.
Old addresses open the new place, so links in notes go on working.

## 6. Steps

Each can be used without the next. Versions are given when a step is joined, because another branch is on its way too.

| Step | What | Done when |
|---|---|---|
| **A. The frame** | The bar at the foot, the rail, the thin top, the Workshop, old addresses. The screens inside stay as they are | All five places are in sight on 360 px. Nothing starts lower than 60 px. Every old address opens |
| **B. Cards** | `core/cards.js`, `ui/cards.js`, all ten kinds, words to one person | Every row of the table above has a test from the press to the phone. A word for one is on no other phone, in the page or on the wire |
| **C. Now, Hero, Pack, Story** | Play is taken apart. Hit points in one place | A turn needs no scrolling at level 1 or level 20. A skill is 2 taps away |
| **D. The desk** | The three columns, what waits, looking up beside the work, keys | A fight of 4 heroes and 6 foes fits 1366 by 768. No answer needs another tab |
| **E. Quick and step by step** | The quick button, right click, level up, rest and giving in steps | Everything in the quick button can be reached without it. It all works with a keyboard |

Before each step: the numbers of section 1 again, by the same script. After each step: the session walk, the whole gym,
the wiring map, and pictures at 360, 390, 768, 1366 and 1920 px.

## 7. What could go wrong

- **Muscle memory.** People know Play. So step A changes the frame only, and a short line on the first start says where things went.
- **Cards that nag.** So only a save or a check may come up in your turn, and several of one kind make one card ("3 things from the DM").
- **The gym knows the menu by name.** Its lists change in the same commit as the menu.
- **The other branch** changes the Stage and brings the check card. Step A touches the menu in `app.js` and `core/session.js`, so it starts after the two are joined, or that side is told first.
- **Two players on one phone,** and one player with two heroes: a card says which hero it is for.

## 8. For you to decide

1. **Words between players.** I would let the DM see that one was sent, and to whom, but not what it says, with a switch in Setup to turn them off. The other way is that the DM reads them all, and players are told so.
2. **Stage and Deck.** I would fold them into the five tabs, as drawn. The other way is to keep them as they are in the Workshop for a while.

## 9. What was built, and what differs

Built as 3.14.0. The two questions of section 8 were settled the way the first option says; the switch for
words stands under At the table, on the right of the desk, and not in Setup.

- **Your turn on a phone** ends at 634 px at level 20 and 582 px at level 1, on a phone of 360 by 740 whose menu
  starts at 676 px. So a turn needs no scrolling.
- **A fight of 4 heroes and 6 foes** ends at 746 px on 1366 by 768.
- **A word** says on the stream only what every save of a hidden page says. `tests/test_words_between.py` reads every
  road to the log as a third player and as the DM.
- **Healing, and an effect that is laid on you,** are said in a line that goes by itself and not as a card: nothing is
  asked of you. An effect stands on Now.
- **A check** has its place among the cards, and since 3.15.0 the DM's "Ask their phones" sends one.
- **Level up in steps** is not here. It is built on the branch `claude/test-coverage-analysis-669thc`, which is not joined. Resting and giving were sheets with their questions
  in order already, and stay as they are.
- **The day, the weather and how many are at the table** are not in the head of the desk. They stand on the Deck, the second part of Campaign.
