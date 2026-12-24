# Roadmap to the finished release

This is the "1.0" everyone means by it: the first version a stranger can
install, build a legal hero in, and run a campaign on without losing anything.
The version numbers have already passed 1.0, so it ships as **3.0.0**.

Written 2026-12-23. Sizes compare the steps with each other: S, M or L.

## Where it stands

Working today: the fight, the campaign screens, the shared table, the Story
record, homebrew import, and offline play. The three security findings in
`SOAK-REPORT.md` are fixed in the code, though the report still lists them as
open.

The gaps in the way when this was written are closed: an import could destroy a
hero, another app's file was accepted as one, heroes could not take feats,
warlocks could not spend spell slots, and setup refused to start without 118 MB
of packages the app does not use. What is left is step 5, which needs people.

## Must have for 3.0.0

### 1. Release what is finished (S)

- [x] Merge the current branch to `main`.
- [x] Tag 2.4.0. Skipped: it all went into 3.0.0.

Done when: `main` holds the work and its checks are green.

### 2. Never lose a hero (S to M)

- [x] When an imported hero already exists, ask: keep both, replace, or cancel.
- [x] Check a file before saving it, and say what is wrong with it.
- [x] Save and restore everything as one file: heroes, campaigns, homebrew, Story.

Done when: importing old, foreign and damaged files never changes an existing
hero without a yes, and a full copy restores on a clean machine.

### 3. Heroes that follow the rules (L)

- [x] Feat picker, with ability increases and epic boons at the right levels.
      A fighter gets extra ones at 6 and 14, which the data only says in prose.
- [x] Origin feat and ability bonuses from the background, quick-party heroes
      included.
- [x] The remaining choices: fighting style, weapon mastery, expertise,
      invocations and metamagic.
- [x] Pact Magic slots that can be spent, and that return on a short rest.
- [x] Go through the class features that are only text. 24 of our 232 class and
      subclass features carry rules data, against 175 of 232 in Borealis. Some
      of ours are handled in code instead, so list the real gaps first. Now 108;
      about twenty that carry a number are still text, listed below under
      "After 3.0.0".
- [x] A level-up guide that shows what changed and what is left to choose.

Done when: all 12 classes can be built to level 20 with no choice left
unasked, and the numbers match heroes worked out by hand.

### 4. Easy to install (S to M)

- [x] numpy and matplotlib become optional, with a note on what they add.
- [x] Checks run on Windows and macOS as well as Linux.
- [x] Install steps rewritten for someone who has never used Python.

Done when: a clean Windows, macOS and Linux machine each start the app from the
README alone.

### 5. Prove it at a real table (M)

- [ ] One real session: a DM and at least two players on their own phones.
- [ ] One person installs it from the README with no help.
- [x] An independent review of permissions and the fight screen. It said no at
      first: a second Stage tab could turn the fight back, monsters sent to the
      fight vanished, and any website could open a table. All three are fixed.
- [x] Tag 3.0.0. Done on 2026-12-24, before the two items above, which are
      still to do.
- [ ] Fix what those two find, in a 3.0.x.

Done when: nobody lost data, nobody was stuck, and no serious finding is open.

## What the other projects offer

Read on 2026-12-23, from their own repositories.

| Project | Licence | Use for us |
|---|---|---|
| [Heroquill](https://github.com/Mystikal91/heroquill) | MIT | **Closest to us.** Its level-up flow, warlock slots and keep-both import rule are good models for steps 2 and 3. |
| [Borealis](https://github.com/TeamBorealis/borealis) | MIT or Apache-2.0 | **Best rules data.** 16 of its 17 feats are already written as rules. Its file reader is the guide for `.dnd5e` import. |
| [Charnik](https://github.com/FernDragonborn/charnik) | MIT code, CC-BY-4.0 data | A second opinion when two sources disagree on a rule. |
| [Brainstorm builder](https://github.com/Brainstorm-Club/dnd-character-builder) | MIT code | Example of filling a PDF form. Do not copy its data: it says some comes from the *Player's Handbook*. |
| [DiceCloud](https://github.com/ThaumRystra/DiceCloud) | GPL-3.0 | Ideas only, such as showing where each number comes from. Its code cannot go into an MIT app without changing our licence. |
| [PCGen](https://github.com/PCGen/pcgen) | LGPL-2.1 | Nothing for now. It is a large Java program aimed at many older systems. |

None of them can be plugged in whole. They use Rust, React, Preact, Svelte, Vue,
Meteor or Java, and Toon Anvil has no build step. What moves across is rules
data and file formats, checked against the SRD, with credit in `ATTRIBUTION.md`.

## After 3.0.0

**Next is 3.5, the world book:** pages, links, secrets, handouts and search, and
first the faults found while planning it. The plan is `ACTION-PLAN-3.5.md`. It
takes in row 3 below, and the prep half of row 5.

| Order | Feature | Size | Why it waits |
|---|---|---|---|
| 1 | Import `.dnd5e` heroes from Aurora and Borealis | M | Needs feats first, or an imported hero would lose them |
| 2 | Fight forecast using your real party | M | Needs correct heroes to be believable |
| 3 | Clocks that move factions | S | Nothing depends on it |
| 4 | Fillable PDF character sheet | S to M | The printed sheet already works |
| 5 | Pacing notes, then a clue checker | M | Best designed after real sessions |
| 6 | 2014 rules, chosen for each hero | L | Touches every class, spell and test |
| 7 | Class features with a number that are still text | S to M | Relentless Rage, Indomitable Might, Brutal Strike; Superior Inspiration; Disciple of Life, Preserve Life, Sear Undead, Blessed Healer, Supreme Healing; Land's Aid, Nature's Sanctuary; Deflect Attacks, Slow Fall, Perfect Focus, Quivering Palm; Aura Expansion; Superior Hunter's Prey, Foe Slayer; Reliable Talent, Thief's Reflexes; Dark One's Blessing; Evocation Savant, Empowered Evocation. Metamagic spending Sorcery Points. |
| 8 | A hit and its Story line in one request | S | A phone reloaded in the instant after a hit keeps the damage but can lose the line about it |
| 9 | More languages | L | Every screen's text has to be moved first |

## Not planned

- Rewriting in Rust, React or Tauri.
- Anything that reads D&D Beyond, or a built-in 5etools download.
- An AI that runs the game.
- The Chrome extension in 3.0.0.
