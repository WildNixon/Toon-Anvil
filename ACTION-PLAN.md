# Action plan: holes, improvements and speed

Written 2026-12-23, from three audits of the whole code base at `37a37c3`. Every
item was made to happen or measured unless it says "read". Ranked by the harm
it does at a real game night. S is under an hour, M half a day, L more.

The hero arithmetic itself is sound: 1,799 class checks, levels 1 to 20, none
wrong. Most of the harm is in lost work, and in rules the app knows but no
screen can reach.

**Built, 2026-12-23.** Every item below is done and has a test, except where its
line says what is left. Each wave was reviewed by somebody who built none of it.

## Wave 1: nobody loses anything, and the numbers are right

### A. The server and the saved files

| # | What goes wrong today | Done when | Size |
|---|---|---|---|
| A1 | After the DM closes the table, any phone can take the DM's seat, read the secrets and delete a campaign | With no table open, another device gets no secrets and cannot write, delete or restore; this computer still can | M |
| A2 | A player who presses Leave or changes phone can never get their hero back | Leaving frees the hero, and the DM can hand a hero over | S |
| A3 | One damaged file can stop the app for everyone, and no older copy is kept | A damaged file of each kind harms only itself, is never saved over, and a daily copy can be restored | M |
| A4 | After a cut-off line in the Story file, the next entry vanishes. A full disk is not explained | Both cases are tests | S |
| A5 | A laptop that sleeps through dinner can stop the server | A jump in the clock no longer stops it | S |
| A6 | A phone that slept through a restart can miss changes, and late in the night phones reload everything | A restart is noticed; a quiet reconnect reads nothing | S |
| A7 | `--lan` does nothing when the app is already running | The DM is told what to do | S |
| A8 | Phones arriving together wait up to two seconds | None waits over 0.9 s | S |
| A9 | A device with no seat can write in the Story | It is refused | S |
| A10 | The whole campaign log is sent, uncompressed, to every phone | Answers are compressed, and can be asked for by time or session | M |

### B. The phone's connection, and the first minutes

| # | What goes wrong today | Done when | Size |
|---|---|---|---|
| B1 | Hosting a table covers the DM's own join code with the player's join box | Ten hosts in a row, none covered | S |
| B2 | One lost request at start moves a phone to its own empty storage, silently, and heroes made there are lost | It retries, then asks | M |
| B3 | One lost read leaves a phone on old hit points | It keeps asking until it knows | S |
| B4 | One lost file at start leaves a dead page | It retries, and offers "Try again" | S |
| B5 | A page left open on Play fills memory: 520,000 parts after 200 updates | It stays level | S |
| B6 | Two players tap one hero and the loser is let in | The loser is told, and picks again | S |
| B7 | A hit on one hero redraws every phone's whole sheet | Only the side panels redraw | M |
| B8 | First load takes 6.3 s on a slow phone | Under 5.5 s | S |
| B9 | A new player is not told to wait for the DM, and must press "New character" twice | Both fixed | S |

### C. The hero's rules

| # | What goes wrong today | Done when | Size |
|---|---|---|---|
| C1 | A short rest heals nobody, and Hit Dice cannot be spent | Dice are spent, by class, and heal | M |
| C2 | A long rest returns half the Hit Dice and clears every condition | All dice back, conditions stay | S |
| C3 | Exhaustion cannot be recorded | Levels 0 to 6, applied to rolls and speed | M |
| C4 | Temporary hit points cannot be entered | They can, and the higher value stays | S |
| C5 | Solo Combat has weaker rules and undoes damage taken on Play | One set of rules, one set of hit points | M |
| C6 | Monks and multiclass casters lack or share a save DC | One for each class | M |
| C7 | Small wrong numbers: concentration cap, Brooch of Shielding, a stack's weight, carrying as a Goliath, rage in heavy armour, no proficiency with weapon or armour | The audit's table is a test | M |

### D. The DM's fight, homebrew and the item data

| # | What goes wrong today | Done when | Size |
|---|---|---|---|
| D1 | Monster vulnerability is ignored: a Skeleton takes 5 from a club, not 10 | Skeleton shows 3 of 13 | S |
| D2 | A player's own initiative roll never reaches the DM, and no number can be changed | The DM can type it, and a phone's roll arrives | M |
| D3 | One entry stands for +1, +2 and +3, so a +1 weapon costs 50,000 gp, not 500 | One entry for each | M |
| D4 | Importing a subclass can silently weaken a hero, and 47 spell names break | Never worse, all 339 names survive | M |
| D5 | Data slips: 12 spells without components, dragons without XP, 80 items without weight, starting kits naming nothing | A data test, for what the repo's own text can settle | M |

## Wave 2: less to do by hand, and tidy screens

| # | What | Done when | Size |
|---|---|---|---|
| E1 | Cast rolls the spell, or names its save and damage | Fireball from a level 5 slot rolls 10d6 and names the DC | M |
| E2 | Tick-boxes beside an attack for Sneak Attack, Smite and Rage | A critical hit doubles them; Rage spends one | M |
| E3 | Magic weapons and armour count: a base item and +1 to +3 | A +1 longsword shows +7 and 1d8+4 | M |
| F1 | Every failed save says so, in plain words, and typed text stays | One check for each screen in the audit's table | S |
| F2 | "Met someone" no longer wipes a person already known | Standing, note and portrait stay | S |
| F3 | Selling takes one and shows the count | 8 javelins, one tap, 7 left | S |
| F4 | Two DM screens no longer undo each other | Both changes stay. *Left: map pins, where the last save wins* | M |
| F5 | Market, Roleplay, Chronicle and Tonight stop reading the whole log each time | Under 1 MB at 50,000 events, under 50 KB the second time. *Left: the Chronicle's first visit is up to 1.5 MB* | M |
| F6 | Leftovers of the new look: long names, heroes with only zeros on charts, what was dropped | Listed and closed | S |
| G1 | The screen tests run side by side | Same checks, less time | M |
| G2 | Tests for lost reads, lost start files, and the controls nothing touches | Each named control is pressed | M |

## Not in this plan

- Undo in the fight, and the same blow entered by both DM and player.
- About twenty class features that are still text only.
- Real phones, Safari, a real power cut and the real picture and sound services:
  these need a person.
- A long night with real people. `ROADMAP.md`, step 5.
