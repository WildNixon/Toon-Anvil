# Action plan for 3.5: the world book

Written 2026-12-24, against 3.0.0 (`1a5c3c4`). It compares Toon Anvil with World
Anvil, Kanka, LegendKeeper and Obsidian Portal. What is built is marked as it lands.

**In one line:** 3.0.0 runs the night well. It is weak at what those four are
built for: writing the world down, finding it again, and showing it to players a
piece at a time.

Sizes compare the items with each other: S, M or L.

## What was found in our own app

Tried on 2026-12-24 with a real server, a DM, two players and a browser, on
throwaway data. These are faults in 3.0.0, not missing extras, so they come
first.

| # | What happens today | How it was seen |
|---|---|---|
| 1 | A person the DM files from a book, or saves from the generator, can be read by every player at once, with their name and what they want | A player's request returned "Baron Vex, the traitor" |
| 2 | A secret or journal line one player writes can be read by every other player | A second player's request returned both |
| 3 | Text filed as lore is saved and never shown again. So are a region's note and a person's notes | Looked for on all five DM screens: nowhere |
| 4 | The DM has no list of people. "Add to People" puts them on Roleplay, which only players have | The DM's Roleplay address opens Stage |
| 5 | Every blow in a fight sends the whole map again to each phone showing it | Six blows, a 3 MB map: 18.6 MB to one phone |
| 6 | A map pin has a note and a link in its record, and no screen can fill in either. A player who taps a pin sees only its name | Pin editor has a name, a kind and a region |
| 7 | People belong to no campaign, so two campaigns share one cast | Read in `app/core/campaign.js` |

## What the others do that we do not

"Yes" means a page we could read says so. "?" means we could not confirm it,
which is not the same as no.

| Feature | World Anvil | Kanka | LegendKeeper | Obsidian Portal | Toon Anvil 3.0.0 |
|---|---|---|---|---|---|
| Pages for lore, places and people | Yes, with templates | Yes | Yes, with templates | Yes, a wiki | No. Filed text cannot be read |
| Typing a name links to its page | `@` | `@` | `@`, `[[ ]]`, and automatic | `[[ ]]` | No |
| "What links here" | ? | ? | ? | Asked for by users | No |
| Secret parts inside a page | Yes, for chosen players too | Private relations and pins | Yes, for the DM | Yes. Player secrets are paid | Faction agendas and hidden pins only |
| See it as a player sees it | ? | Yes | ? | ? | No |
| Maps inside maps | Yes | ? | Yes, any depth | ? | No. One map for each campaign |
| Pins that open a page | Yes | Yes | Yes | ? | No |
| Quests the DM keeps | ? | Yes | ? | ? | Only what players log |
| Months, moons and festivals | Paid | Yes, free | Moon phases | ? | A day number |
| Timeline of the world | Yes | Yes | Yes | ? | Only of what was played |
| Recap posted for players | ? | Journals | ? | Yes, the adventure log | Charts and an export, nothing to edit |
| Date of the next session | ? | ? | ? | Paid calendar | No |
| Search everything | Yes | ? | Yes, offline too | ? | The Story feed and rules lists only |
| Whiteboard | Yes | ? | Yes | ? | No |
| Brings notes in from other tools | ? | Paid | Markdown, Obsidian, World Anvil | ? | Books and homebrew only |

**Prices found.** World Anvil: from $4.50 a month paid yearly. Kanka: from $4.99
a month. LegendKeeper: $9 a month, and its free plan only views, exports and
joins other people's projects. Obsidian Portal: not found. It has a paid
Ascendant plan, so it is not simply free, as our notes had it.

**What reviewers complain about** is as useful as the features. World Anvil is
called dense and slow to learn. General note apps are faulted for giving no
structure. One reviewer's test is finding a person **in under ten seconds**
mid-game.

**Where we should stay different.** Our world sits beside the live fight, the
heroes and the record of play, on the DM's own computer, with no account or
fee. So 3.5 should not become a big wiki. It should fill itself in from play,
and be quick at the table.

## Wave 1: close the holes

**Built, 2026-12-24, as 3.0.1.** Every item is done with a test, and somebody who
built none of it reviewed it. All eleven things they found are fixed.

| # | What | Done when | Size |
|---|---|---|---|
| A1 | People start hidden, and the DM shows them | A newly filed person is absent from a player's answer until shown. People already saved stay as they are, and the DM is told which can be seen | M |
| A2 | A player chooses who reads a secret or journal line: only me, me and the DM, or the party | A second player's answer lacks it, in the Story, the Chronicle and every export. Old lines stay shared, and the screen says so | M |
| A3 | A **World book** screen for the DM: people, places, factions and lore, each opened, read and edited | All seven texts used in the test can be found and changed. Long text is no longer cut at 500 letters without saying so | L |
| A4 | The map picture is sent once, and kept until it changes | Six blows on a 3 MB map send under 0.1 MB. A pin moved by the DM sends no picture | M |
| A5 | Pins can hold a note and open a person, place or map | The DM types a note and picks a link. A player tapping a shown pin sees only what is shown | S |
| A6 | People belong to a campaign | Two campaigns, two casts. Older people ask once where they belong | S |
| A7 | A test that every kind of record has a rule for what players see | Adding a kind without a rule fails the tests | S |

A7 matters most for later: wave 2 adds new kinds of record, and today a new
kind is open to every player unless somebody remembers to close it.

## Wave 2: a world you can use mid-game

**Built, 2026-12-24, as 3.5.0.** Every item is done with a test. Two people who built
none of it reviewed it, one for secrets and one for lost work and old data, and
what they found is fixed.

| # | What | Borrowed from | Done when | Size |
|---|---|---|---|---|
| B1 | One kind of page for lore, places, quests and handouts, hidden until shown | All four | Lore moves out of the campaign record with nothing lost, and an older backup still restores | L |
| B2 | Typing `@` or `[[` links a name, and each page lists what links to it, the Story included | LegendKeeper, Kanka | Renaming a page keeps its links. A player never sees a link to something hidden, or its name | M |
| B3 | **Find anything**: one box, one key, on every DM screen | The ten-second test | A person, rule, monster, page or old event found from Stage in two steps, among 2,000 pages, offline | M |
| B4 | Secret blocks inside a page, each with a Reveal button | World Anvil, LegendKeeper | The server removes hidden blocks. Can be shown to everyone or to chosen heroes | M |
| B5 | "See it as Kim": the DM looks through a player's eyes | Kanka | Shows exactly what the server would send that player | S |
| B6 | Handouts: put a letter, picture or page on the phones now | Our own strength | Shown on two phones within two seconds, and kept in their Chronicle | M |
| B7 | Quests the DM keeps: giver, place, steps, reward | Kanka | A step ticked by the DM closes the players' open thread, and is not counted twice | M |
| B8 | More than one map, and a pin that opens the next one down | LegendKeeper, World Anvil | World to town to cellar and back. The players' screen follows the DM | M |
| B9 | A player can suggest a note to the DM, who makes it a page or lets it go | Decided above | It reaches the DM and nobody else, and becomes a hidden page in one tap | S |

"Chosen heroes" means the hero and not the seat. A player gets a new seat each
time they join, so a secret tied to a seat would be lost.

## Wave 3: before and after the night

**Built, 2026-12-24, as 3.5.0.** Every item is done with a test and reviewed like wave 2.
One gap in C1: heroes have no field for their goals, so the DM writes them on the
sheet. Not tried yet: real phones, the calendar file in a calendar app, and the
notes in Obsidian itself.

| # | What | Borrowed from | Done when | Size |
|---|---|---|---|---|
| C1 | A prep sheet for the next session: strong start, scenes, secrets and clues, people, places, monsters, treasure | Sly Flourish's eight steps | Every step can be skipped. Clues not revealed carry over. Monsters go to the fight in one tap | M |
| C2 | A recap drafted from the record, edited by the DM, shown to players | Obsidian Portal's adventure log | The draft holds no secret. It opens the next session on every phone | M |
| C3 | A real calendar: named months, weekdays, moons, festivals, and reminders tied to clocks | Kanka | Day 1 of older campaigns stays the same day. Weather does not change | M |
| C4 | A timeline of the world: history, what was played, and what is coming | World Anvil, LegendKeeper | Players see only shown events | M |
| C5 | Clocks that move factions | Our roadmap | A clock that strikes changes the standing it names | S |
| C6 | Next session: a date, and who is coming | Obsidian Portal | Each player answers on their phone. Exports a calendar file, with no account | S |
| C7 | Bring in Markdown notes, an Obsidian folder included, and take the whole world out again | LegendKeeper | Out and back in gives the same pages and links. Everything arrives hidden | M |
| C8 | Who knows whom: people and factions as a web | Kanka, World Anvil | Readable on a phone, with a plain list beside it | M |

## If it has to be smaller

Build wave 1, B1 to B6 and B9. That closes every hole and gives a DM pages, links,
search, secrets and handouts. C8 goes first, then C4, then C6.

## How to build it

1. **Wave 1 can ship on its own as 3.0.1.** It repairs what 3.0.0 already does,
   and A1, A2 and A4 are felt at the first real session.
2. **Hold the real session before wave 3.** Prep and recap are best designed
   after watching a DM try to do them.
3. B1 comes first in wave 2 and is built alone, because B2 to B9 stand on it.
4. A1, A2, A7, B1 and B4 decide what players may see, so somebody who built none
   of them reviews them, with hand-made requests as well as the screens.
5. Every "done when" becomes a test. All present suites stay green.

**Limits to keep:** still no packages to install, still works offline, the first
load gets no slower, and a file from 3.0.0 always opens.

## Decided on 2026-12-24

| Question | Answer |
|---|---|
| Ship wave 1 early, as 3.0.1? | Yes |
| Who reads a player's new secret, before they choose? | Only that player and the DM |
| May the DM read a line marked "only me"? | Not on screen. The file is on the DM's computer, so the app says it is private, not locked |
| May players write pages? | Not in 3.5. They keep their journal, and can suggest a note to the DM |

## Not copying

- A whiteboard: large to build, and hard to use on a phone at a table.
- Public websites, accounts, forums and page themes. The app lives in one room.
- Family trees. C8 covers what a game night needs.
- Fog painted on the map. Worth a look after B8, since hidden pins do part of it.
- An AI that writes the world.

## Where this comes from

Read on 2026-12-24. **Read in full:** [Kanka's features](https://kanka.io/features)
and [calendar guide](https://docs.kanka.io/en/latest/entries/calendars.html),
[LegendKeeper](https://www.legendkeeper.com/) and
[its prices](https://legendkeeper.com/pricing),
[Loreteller's comparison](https://loreteller.com/learn/best-dnd-campaign-tools/),
[Cannibal Halfling's comparison (2023)](https://cannibalhalflinggaming.com/2023/03/29/system-split-campaign-managers/),
[GeekDad on Obsidian Portal (2015)](https://geekdad.com/2015/01/obsidian-portal-campaign-wiki/) and
[Sly Flourish's eight steps](https://slyflourish.com/eight_steps_2023.html).

**Not read in full:** World Anvil's and Obsidian Portal's own pages refused us, so
their columns rest on search extracts and those reviews, some of them old:
[World Anvil](https://www.worldanvil.com/features/dnd-campaign-manager),
[Obsidian Portal's paid plan](https://help.obsidianportal.com/article/81-what-new-features-do-i-get-with-an-ascendant-membership),
[its 2020 update](https://blog.obsidianportal.com/update-post-june-25-2020/).
We found no good first-hand account of why DMs give these tools up.
