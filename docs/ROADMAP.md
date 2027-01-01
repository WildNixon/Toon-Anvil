# Roadmap

**What is not finished stands in one place:** [PROPOSAL-UNFINISHED.md](PROPOSAL-UNFINISHED.md),
one list with a number, a size and a state for each row. This page says what each release was for.

## 3.15: checks, rules of the table, and things of your own

**Built and released as 3.15.0**, on its branch; it is not on `main` yet. 3.15.1 mended what an
outside look found. Since 3.15.2 players do not see the foes until initiative is rolled.

- **Checks.** A check for one hero, a group or every phone at once, with a DC that is
  kept or told. Hiding, Help, and "Call it" beside each check of a scene. Making things
  with a tool. Planned in `docs/ACTION-PLAN-3.13.md`, under an older number.
- **Mechanics.** A page that lists 215 rules. Nine can be changed. Planned in
  `docs/ACTION-PLAN-MECHANICS.md`: P0 to P2 of seventeen packets are built.
- **Things of your own.** Species, backgrounds, feats, whole classes and spells.
- **PDFs.** Big books, and a reader that finds more: `docs/ACTION-PLAN-LIBRARY.md`.
- **The encounter room**, which opens by itself on each phone, and new deeds.

**Next:** an evening at a real table, with `docs/PLAYTEST.md`.

## 3.14: a desk for the DM, a phone for the player

**Built and released as 3.14.0.** Five places on each, one stack of cards for everything
that comes to a player, words to one person, a quick button, and a right side of the desk
with what waits for the DM on every tab. Planned in `docs/ACTION-PLAN-UI.md`.

**Not in it:** a level-up in steps. It is built on the branch
`claude/test-coverage-analysis-669thc`, which is not joined. The card for an ability
check came with 3.15.0.
**Next:** one evening with real phones, before anything is moved again.

## 3.13: one screen for the evening

- **The Screen**: five tabs for any campaign (six since Party), Set up and Run. What the book leaves
  open is offered by the app or drafted by a model on the DM's computer.
- **Monsters, magic items, maps and sounds** have a place in each scene, and a key in
  Settings can make them.
- **The wiring** is read out of the code: `python tools/wiring.py` writes
  [WIRING.html](WIRING.html). What is coming, and where it joins, stands there too.
- **What a player does reaches the fight.** Hits wait for the DM to say who they were
  for, healing heals others, and a called save carries its condition. `docs/COMBAT.md`,
  last section, and `tests/test_v37_reach.py`.
- Not tried yet: a real key at Retro Diffusion, and a whole evening on real books.

## 3.12: social scenes

**Built and released as 3.12.0.** A talk with Interest and Patience, objections, six
ways and three manners, tokens from the Story, and an end the person remembers.
Planned in `docs/ACTION-PLAN-3.12.md`; the design is
`docs/foundry/research/3.12-design.md`; the rows are SOC-01 to 06 in
`docs/foundry/ROADMAP.md`.

**Next:** two real talks at a real table, before anything is changed or added. The
script for that evening is `docs/PLAYTEST.md`: talks, checks and a fight, and
`tools/tried.py` counts afterwards what was tried.

## 3.11: a forge for items

**Built and released as 3.11.0.** The DM makes a thing from a base, properties and
a quirk, keeps it in a drawer nobody else sees, and hands it over as what it
looks like until they say what it is. The design is
`docs/foundry/research/3.11-design.md`; the rows are FORGE-01 to 03 in
`docs/foundry/ROADMAP.md`.


## 3.10: casting, checked

**Built and released as 3.10.0.** A casting asks before it is paid for, Rituals
and Font of Magic are on the sheet, and a spell that asks for a save reaches the
DM's fight. Main's 3.7.0 (effects, trading, adventures) is joined in here. The
design is `docs/foundry/research/3.10-design.md`; the rows are CAST-01 to 07 in
`docs/foundry/ROADMAP.md`.

## 3.9: a market that moves

**Built and released as 3.9.0.** Shelves fill again, what is bought up gets dearer, good
custom counts, haggling goes three ways, and a faction's standing ripples when
the DM says so. Planned in `docs/ACTION-PLAN-3.7.md`; the rows are MKT-01 to 05
in `docs/foundry/ROADMAP.md`.

## 3.9: the fight keeps the turn

**Built and released with 3.9.0.** Written 2026-12-24 as 3.7, against 3.6.0,
before the market took that number. All thirteen rows
are in and tested (`tests/test_v37_fight.py`). No table of people has played a
night on them yet. The research and the
reasons are in `docs/COMBAT.md`; the chart is `docs/flow/v37.plan.toml`.

The fight was a list with hit points. This makes it keep the turn: what ends,
what comes back, who is asked, who is next. For the DM and for the players.

| # | What | Today | Done when |
|---|---|---|---|
| 1 | **One loop for the turn** | Next moves a marker and nothing else | `core/fight.js` plays end of turn, round and start of turn. Every screen uses it, and Back undoes one step whole |
| 2 | **Effects that end** | The DM remembers "until the end of her next turn" | A condition or a named effect is given an end. It goes at that moment, and the fight says so |
| 3 | **Call for a save** | Asked aloud, typed in one by one | One DC and many targets. Foes roll at once, phones are asked, one press applies full, half or none to all |
| 4 | **A monster's actions** | In another window | Its attacks are on its line with the odds. One tap rolls against a target, Multiattack together, and the DM presses to apply |
| 5 | **Bosses** | Nothing | Legendary actions as pips that come back on its turn. Recharge rolled on its turn, for the DM only |
| 6 | **The order by hand** | A number can be typed | Earlier and Later on each line. A group rolls once. A dead foe gets no turn |
| 7 | **What a foe is about to do** | Said aloud, or not | The DM writes a tell, and every phone shows it |
| 8 | **Quick foes, hidden dice** | A name, AC and hit points typed in | Six ready shapes in two taps. A d20 behind the screen that no phone and no Story sees |
| 9 | **You are next** | The phone buzzes when the turn is yours | It says so a turn earlier too |
| 10 | **A save on the phone** | Nothing | "Dexterity save" with Roll it, or the total of real dice. The DM's screen has it at once |
| 11 | **Reaction!** | Shouted | A button on the phone, a line on the DM's screen until it is answered |
| 12 | **What you have left** | Kept in the head | Action, bonus action, movement and reaction on the phone. The reaction comes back when your turn does |
| 13 | **Numbers that move** | A bar changes length | The amount rises off the bar on both screens. Still under "reduce motion" |

**Order.** 1 first: everything stands on it. Then the server learns what may
be sent (3, 5, 7 carry secrets). Then the DM's desk, 2 to 8, then the phone,
9 to 13. Then tests for each row, the whole round, and the words: changelog
and README.

**Kept as it is.** Every button's words, the order of the fields and the
`data-` hooks the tests use. A phone still never writes the fight.

**Not in it, and why**

- **The board with a scale**: squares, distances, a path tried before it is
  taken, areas drawn, cover, pings from players, a view that follows the turn.
  The map is a picture with pins today. It is not planned: the README says so
  too, under "Honest limits".
- **Reactions set beforehand** ("Shield when a hit is within 4"). Possible
  once every attack on a hero goes through the app. Row 4 is the first half.
- **A forecast for the fight** from the simulator, and a hint for which
  attack a monster should use.
- **A screen for the television**, **loot as cards**, **a group as one
  card**, and solo Combat moved onto the same fight as the table's.
- **Dice that tumble.** Real dice are on the table.

## 3.8: items that do things

**Built and released as 3.8.0.** Planned in `docs/ACTION-PLAN-3.7.md`, section 4, and built
by a crew on the Shiro Foundry: `docs/foundry/ROADMAP.md` holds each thing it
had to do, and `foundry-gym` the measure that decided it was done.

## 3.7: the market put right

**Released with 3.8.0.** It was made as 3.7 on its own branch, and that number
went to effects, trades and adventures (below). The plan, the research behind it and the
phases after it are in `docs/ACTION-PLAN-3.7.md`.

Three notes from people who used the app. All are built.

| # | Note | Done when |
|---|---|---|
| 1 | Shop prices are calculated wrongly | A price is round and in gold, magic costs what the SRD says, and a small place has no rare magic |
| 2 | The DM needs rarity and a description for what is on sale | The DM's shelf shows kind, rarity, book price, asked price and what each thing does |
| 3 | Items in a pack need a description for players and DM | Every item folds open to say what it is. The DM reads each hero's pack |
| 4 | The DM should limit haggling | For each shop: on or off, tries a day, most percent off |
| 5 | Reputation in the shop generator, under the DM | A shop regards the party from -10 to 10, by itself or following a faction, and prices, service and the reserved shelf follow |

## 3.6: finish what was begun, and a place for keys

**Built, reviewed, and released as 3.6.0.**

Written 2026-12-24, against 3.5.1 (`702d088`). The cleanup found six features
that were started and never finished: the code or the data is there, and no
screen uses it. 3.6 finishes all six. 7 to 9 were added when
the user found them missing or wrong.

| # | What | Today | Done when |
|---|---|---|---|
| 1 | **Effect editor** | Homebrew guesses what a feature does. A wrong guess can only be switched off | A guess can be changed, a missing rule added from a list in plain words, and a saved subclass opened again to do so. The sheet follows |
| 2 | **Keep this version** | Auto-balance finds better numbers and then forgets them | One button keeps them, and one goes back to your own numbers |
| 3 | **Weapon words** | The sheet says "Vex" and not what Vex does | A tap on a weapon's mastery or property shows its words, offline too |
| 4 | **Tool proficiencies** | A Rogue is never told of Thieves' Tools | The sheet lists them with where they come from. Those with a choice are chosen in Build |
| 5 | **Lost concentration** | The Story has a line for it that nothing writes | After damage the player is asked for the save. Losing it ends the spell and is told in the Story, from the sheet and from the DM's fight |
| 6 | **Volume** | Sound is on or off | A slider in Settings, kept on the device, heard at once |
| 7 | **A place for keys** | A key for writing, pictures or sound must be written into a file by hand | It is pasted in Settings on the DM's own computer, tried, replaced and removed there. No screen and no answer ever shows it again |
| 8 | **Choose who does each job** | One local program draws, and the app picks the writer by itself | OpenRouter is added, for writing and pictures with one key. Settings has a choice of service and model for each job that exists, with its price. Your own writing still stays on your computer |
| 9 | **Ambient sounds that differ** | All six are the same noise, a little brighter or duller. The cave does not drip and the fire does not crackle | Six sounds that can be told apart: drops, gusts, voices, echoing drips, crackle, waves |

**Order.** Four builders work side by side: 1 and 2, then 3 and 4, then 5, 6
and 9, then 7 and 8. Their work is joined, somebody who built none of it reviews it, every check
runs, and it ships as 3.6.0. The chart is `docs/flow/v36.plan.toml`.

A person has listened to the six ambient sounds: each sounds like its name.

**Not in 3.6.** New screens, new rules, and anything that changes what an older
hero has on the sheet without somebody choosing it.

## 3.6.1

- Bringing in your own homebrew works for ordinary files: web pages, Markdown,
  text, JSON and PDF, dropped or pasted, with everything correctable before it
  is saved.
- Conditions change the rolls, and death saves can have advantage.
- Rules that give advantage count in the roll and are not only listed.
- A switch, off at the start, lets a recap go to a service the DM chose.
- The Chrome side panel is gone.

## 3.7.0: effects, trades and adventures

**Built, reviewed and released on 2026-12-25.**

- **Effects from the party and the DM.** A buff is given to a hero, is listed on
  their sheet, counts by itself, and runs out in rounds during a fight.
- **Trading between heroes.** Items and coins, both sides agree, and the DM
  approves each trade (the default), only watches, or switches it off. Every
  trade is logged for the DM in all three. A party chest.
- **Adventures.** A PDF becomes pages in the World book, monsters, items and
  people, and only the DM sees them until they are shown.
- **Skills from a species** are a question of their own in Build.

## After 3.6

- A real evening on real phones. Only simulated ones have been played.
- Known and small: no sign that numbers are old while a read hangs; Undo of the
  first of two quick reveals is refused; Settings keeps the DM's buttons after a
  change of seat.
- Known and small, from the review of 3.6: on the sheet, an answer about
  concentration or a tool choice whose save gets no reply says nothing; the app
  forgets the cost of a paid call when it is closed in the middle of one; a
  player's phone is sent the saves other heroes owe, with their DC.
- Paid services were tried against stand-ins only, never with a real key.
