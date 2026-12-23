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

Four gaps stand between that and a finished release. Each was reproduced on a
throwaway copy.

| Gap | What happens now |
|---|---|
| **Importing a hero can destroy one** | An old copy of a level 5 hero replaced the current one. It became level 1 and its gold was lost, with no warning. |
| **Another app's file is accepted as a hero** | It creates an empty character and says "Imported". |
| **Heroes cannot take feats** | Build has no feat picker. A feat added by hand changes nothing: Defense gives no armour class and Alert gives no initiative. Ability increases go in a text box meant for origin bonuses. |
| **Warlocks cannot spend spell slots** | The app knows how many Pact Magic slots a warlock has, but refuses to cast with them. |

Setup also refuses to start without numpy and matplotlib. They take up 118 MB,
and only the offline reports and developer tools use them.

## Must have for 3.0.0

### 1. Release what is finished (S)

- [x] Merge the current branch to `main`.
- [ ] Tag 2.4.0.

Done when: `main` holds the work and its checks are green.

### 2. Never lose a hero (S to M)

- [x] When an imported hero already exists, ask: keep both, replace, or cancel.
- [x] Check a file before saving it, and say what is wrong with it.
- [x] Save and restore everything as one file: heroes, campaigns, homebrew, Story.

Done when: importing old, foreign and damaged files never changes an existing
hero without a yes, and a full copy restores on a clean machine.

### 3. Heroes that follow the rules (L)

- [ ] Feat picker, with ability increases and epic boons at the right levels.
      A fighter gets extra ones at 6 and 14, which the data only says in prose.
- [ ] Origin feat and ability bonuses from the background, quick-party heroes
      included.
- [ ] The remaining choices: fighting style, weapon mastery, expertise,
      invocations and metamagic.
- [ ] Pact Magic slots that can be spent, and that return on a short rest.
- [ ] Go through the class features that are only text. 24 of our 232 class and
      subclass features carry rules data, against 175 of 232 in Borealis. Some
      of ours are handled in code instead, so list the real gaps first.
- [ ] A level-up guide that shows what changed and what is left to choose.

Done when: all 12 classes can be built to level 20 with no choice left
unasked, and the numbers match heroes worked out by hand.

### 4. Easy to install (S to M)

- [ ] numpy and matplotlib become optional, with a note on what they add.
- [ ] Checks run on Windows and macOS as well as Linux.
- [ ] Install steps rewritten for someone who has never used Python.

Done when: a clean Windows, macOS and Linux machine each start the app from the
README alone.

### 5. Prove it at a real table (M)

- [ ] One real session: a DM and at least two players on their own phones.
- [ ] One person installs it from the README with no help.
- [ ] An independent review of permissions and the fight screen.
- [ ] Fix what those find, mark the fixed items in `SOAK-REPORT.md`, tag 3.0.0.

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

| Order | Feature | Size | Why it waits |
|---|---|---|---|
| 1 | Import `.dnd5e` heroes from Aurora and Borealis | M | Needs feats first, or an imported hero would lose them |
| 2 | Fight forecast using your real party | M | Needs correct heroes to be believable |
| 3 | Clocks that move factions | S | Nothing depends on it |
| 4 | Fillable PDF character sheet | S to M | The printed sheet already works |
| 5 | Pacing notes, then a clue checker | M | Best designed after real sessions |
| 6 | 2014 rules, chosen for each hero | L | Touches every class, spell and test |
| 7 | More languages | L | Every screen's text has to be moved first |

## Not planned

- Rewriting in Rust, React or Tauri.
- Anything that reads D&D Beyond, or a built-in 5etools download.
- An AI that runs the game.
- The Chrome extension in 3.0.0.
