# The road from 3.7 to 3.12

This is the roadmap the Shiro Foundry's tools read. It holds the four releases
`docs/ACTION-PLAN-3.7.md` put in an order, and a fifth, 3.12, which
`docs/ACTION-PLAN-3.12.md` plans (D7), and nothing else: those plans say why
each thing is wanted and what the code has today, and are the place to read
first. `docs/ROADMAP.md` stays the project's own record of what each release
was for.

Its decisions were answered on 2026-12-24. **All of it is built and released: every
row reads PASS.** This roadmap is closed.

## The goal

Toon Anvil 3.12 is out: the five releases of the two plans are each built,
each proved by a measure somebody other than its builder wrote, and each
released with its version, changelog and checks in step.

It is reached when every row below reads PASS, and for each release:

- `python tools/run_tests.py`, `python tools/gym.py` and `python run.py --check` are green;
- the release's lane says PASS on a counted run;
- the changelog says what a person at the table will notice, in plain words.

Out of scope: containers and the Bag of Holding, coin weight, a speed penalty
for a heavy pack, alignment on heroes. A check of what players post to the
Story (a made-up haggle or purchase) is a separate piece of work.

## Stages

| Stage | Theme | Exit (requirement IDs) | Milestones | Now |
|---|---|---|---|---|
| **R1 Items** | 3.8: an item that is worn does what it says | ITEM-01–06 | M1 | released |
| **R2 Market** | 3.9: prices and shelves move with the days | MKT-01–05 | M2 | released |
| **R3 Casting** | 3.10: a cast is checked, and reaches the DM | CAST-01–07 | M3 | released |
| **3.11 Forge** | 3.11: the DM makes items and hands them out | every P0 | M4 | released |
| **3.12 Talk** | 3.12: a talk that matters is settled by rules | SOC-01–06 | M5 | released |

## Milestones

**Lanes** (each milestone's gym lane): M1 G1, M2 G2, M3 G3, M4 G4, M5 G5.

| Milestone | Theme | Closes | Why here |
|---|---|---|---|
| M1 | 3.8, items that do things | ITEM-01–06 | First: an Equipped tick that does nothing is what a player notices next |
| M2 | 3.9, a market that moves | MKT-01–05 | After M1: its shelf editing is what restocking fills |
| M3 | 3.10, casting, checked | CAST-01–07 | After M2: one release at a time on one branch |
| M4 | 3.11, a forge for items | FORGE-01–03 | After M1, whose effects a made item carries, and M3 |
| M5 | 3.12, social scenes | SOC-01–06 | Last (D7). After M2, whose ripples a scene's end sets off, and M4, whose new kind of record it stands beside |

## Requirements and where they stand

| ID | P | Status | Where | Note |
|---|---|---|---|---|
| ITEM-01 | P0 | PASS | M1 | A Cloak of Protection, equipped and attuned, raises AC and saves on the sheet and on the DM's party table. Gauntlets of Ogre Power set Strength to 19. Two of one named item count once (G1 20261225-031759-bb84) |
| ITEM-02 | P0 | PASS | M1 | The effect editor opens on a DM's own item (G1 20261225-031759-bb84) |
| ITEM-03 | P1 | PASS | M1 | An item that asks for a paladin says so and refuses a rogue (G1 20261225-031759-bb84) |
| ITEM-04 | P0 | PASS | M1 | A wand counts its charges and gets them back at dawn. A potion is drunk from the pack (G1 20261225-031759-bb84) |
| ITEM-05 | P0 | PASS | M1 | The DM changes price, count and "kept for friends" on a draft shelf, and removes or adds a thing by name (G1 20261225-031759-bb84) |
| ITEM-06 | P1 | PASS | M1 | The DM hands one item to one hero, not a whole hoard (G1 20261225-031759-bb84) |
| MKT-01 | P0 | PASS | M2 | A shop's shelf fills again as days pass, by settlement size, and no shop record is rewritten to do it. The DM can price a shop opened before 3.7 again with one tap (D6) (G2 20261225-044303-f26a) |
| MKT-02 | P0 | PASS | M2 | What the party buys up gets dearer in that region and eases back. Buying then selling never makes coin. Good custom raises a shop's regard by a step at most, unless the DM switches that off for the shop (D4) (G2 20261225-044303-f26a) |
| MKT-03 | P1 | PASS | M2 | Haggling by Persuasion, Intimidation or Deception, with the keeper's stubbornness set by the DM (G2 20261225-044303-f26a) |
| MKT-04 | P0 | PASS | M2 | A standing change suggests changes to tied factions, one hop, which the DM accepts or not (G2 20261225-044303-f26a) |
| MKT-05 | P1 | PASS | M2 | A faction's standing says Hostile to Revered wherever it is shown (G2 20261225-044303-f26a) |
| CAST-01 | P0 | PASS | M3 | A second concentration spell asks before the first is dropped (G3 20261225-135137-22a9) |
| CAST-02 | P1 | PASS | M3 | A ritual is cast with no slot, and the DM is told ten minutes pass (G3 20261225-135137-22a9) |
| CAST-03 | P1 | PASS | M3 | Hold Person at 3rd level says two targets (G3 20261225-135137-22a9) |
| CAST-04 | P0 | PASS | M3 | Revivify with no diamond warns and does not refuse, and uses the diamond up when cast (G3 20261225-135137-22a9) |
| CAST-05 | P1 | PASS | M3 | In a fight, a second spell slot on the same turn is questioned (the 2024 rule, not the 2014 one) (G3 20261225-135137-22a9) |
| CAST-06 | P1 | PASS | M3 | Sorcery points to slots and back, at the book's rates (G3 20261225-135137-22a9) |
| CAST-07 | P0 | PASS | M3 | A cast reaches the DM's fight: the DM's foes are asked for the save, with the DC (G3 20261225-135137-22a9) |
| FORGE-01 | P0 | PASS | M4 | A made item: a base, one or two properties and a quirk, priced by the rarity they add up to (G4 20261225-175531-d961) |
| FORGE-02 | P0 | PASS | M4 | Made items wait where only the DM can read them, to be changed, opened in a shop, handed to one hero, or thrown away. The server does not send them to a player (G4 20261225-175531-d961) |
| FORGE-03 | P1 | PASS | M4 | A thing handed over can keep its words back until the DM says what it is (G4 20261225-175531-d961) |
| SOC-01 | P0 | PASS | M5 | A turn in a social scene moves Interest and Patience by the settled rules, the same way for the same seed. With every extra off, one roll decides at the 2024 DC. The DM can do any of it by hand and take it back (G5 20261225-210200-5183) |
| SOC-02 | P0 | PASS | M5 | What a hero did in the Story is played as a token: one that fits an objection answers it with no roll. A lie that is shown up raises Suspicion by 2 (G5 20261225-210200-5183) |
| SOC-03 | P1 | PASS | M5 | In every state the person has an answer to give and a line to say it with, and no AI model is needed for it (G5 20261225-210200-5183) |
| SOC-04 | P0 | PASS | M5 | The engine that ships, played by seed, comes to the band of `research/3.12-band.md` (G5 20261225-210200-5183) |
| SOC-05 | P0 | PASS | M5 | A phone is sent the allowed fields of a live scene and no others, by any route: no feeling, no Suspicion, no unsaid objection, and Interest only where the DM ticked it. It can post no move but its own hero's (G5 20261225-210200-5183) |
| SOC-06 | P0 | PASS | M5 | A scene ends once: a person's regard moves by at most 1, a faction tied to them by 1, and one rumour line opens a thread (G5 20261225-210200-5183) |

### Count

| P | PASS | Part | Planned | Decided | Open | Total |
|---|---|---|---|---|---|---|
| **P0** | 17 | 0 | 0 | 0 | 0 | 17 |
| **P1** | 10 | 0 | 0 | 0 | 0 | 10 |
| **P2** | 0 | 0 | 0 | 0 | 0 | 0 |

## Decisions

D3 to D6 are the open questions of the action plan's section 5. Its fifth, the
order, is D2.

| # | Decision | Where it stands | Owner | Needed before |
|---|---|---|---|---|
| D1 | The crew's limits: how many at once, the usage stop, whether the crew may push | **Decided:** "6 at once, stop at 90%". The crew does not push; the manager pushes to the session's one branch, and 3.8 to 3.11 stack on it ("Stack on the same branch") | the user | — |
| D2 | The order of the four releases | **Decided:** 3.8, then 3.9, 3.10 and 3.11, on the user's words "build 3.8 to 3.11" (2026-12-24) | the user | — |
| D3 | Should a stocked shop hold goods back for friends by default (ITEM-05) | **Decided:** "Keep as default, DM can untick" | the user | — |
| D4 | Should buying change a shop's regard by itself (MKT-02) | **Decided:** "Yes, a little, DM can override": good custom raises a shop's regard by a step at most, and the DM can set it or switch this off for a shop | the user | — |
| D5 | Regard for the party, or for each hero (MKT-04) | **Decided:** "The party, as now" | the user | — |
| D6 | A "price it again" button for shops opened before 3.7 (MKT-01) | **Decided:** "Yes, add the button" | the user | — |
| D7 | The social update: its version, whether players see Interest, which rules, and Composure | **Decided:** "go with those four, keep going through 3.12". It ships as 3.12; players see Interest only where the DM ticks it for that scene; the 2024 rules; Composure stays out | the user | — |

## Change log

- 2026-12-24: first draft, from `docs/ACTION-PLAN-3.7.md` section 4.
- 2026-12-24: D1 and D3 to D6 answered by the user, each picked from a list in the founding session; the words quoted are the user's. MKT-01 and MKT-02 gained what D6 and D4 ask for. My reading, not the user's words: "a little" in D4 is one step of the five at most.
- 2026-12-25: D7, on the user's words. 3.12 follows 3.11; its milestone and rows are written when its plan is.
- 2026-12-25: M5, lane G5 and SOC-01 to SOC-06, from `docs/ACTION-PLAN-3.12.md` and `research/3.12-design.md`. The Count table is as it was made, before any PASS, with the six new rows added.
- 2026-12-25: `research/3.12-design.md` and contract G5 brought into line with 3.11.0 (`b4a1865`), before any lane or builder. SOC-01 to SOC-06 stand as written; the band is untouched.
