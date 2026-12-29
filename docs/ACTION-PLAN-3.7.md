# Action plan: magic and money

**Status at 3.15.0: built.** Section 2 was made as 3.7 and released with 3.8.0; the
phases after it went out as 3.8.0 to 3.11.0. Not built: what stands under "Later".

Written 2026-12-24, against 3.6.0 (`3d5b2b6`). It starts from two things the
user handed over:

- **Three notes from people who used the app.** Items in a pack need a
  description that players and the DM can both read. The DM's shop generator
  prices things wrongly, "maybe confusing values to amount", and should show
  rarity and a description. Haggling is good but the DM should limit it, and a
  reputation system the DM controls should be part of the shop generator.
- **A research paper, "Magic and money"**, on eight areas: a market engine, an
  inventory graph, reputation networks, two-axis alignment, a spellcasting
  engine, procedural items, a DM approval drawer, and declarative item effects.

The notes are built, made as 3.7 and released with 3.8.0. The research is checked against the code and
the 2024 rules below, widened where it was thin, and put in an order.

## 1. What was wrong with the prices

The note was right, and there were four faults, not one. Thirty generated shops
were read line by line.

| Fault | Before | Now |
|---|---|---|
| A price was the book price times a markup times a random swing, never rounded | Forgery Kit "13 GP, 5 SP, 6 CP" | "14 GP" |
| From 100 GP up, prices were said in platinum | Plate Armor "150 PP", a rare item "500 PP" | "1,500 GP", "4,000 GP" |
| Magic used the wrong table, with no half price for things used up | 100 / 500 / 5,000 / 50,000 / 500,000 GP | 100 / 400 / 4,000 / 40,000 / 200,000 GP, half for potions and ammunition, and a Spell Scroll at twice its scribing cost |
| A place with fewer than five things it could afford sold from every shelf | A hamlet's dealer with a Ring of Three Wishes | A hamlet sells common magic and has a short shelf |

"Values confused with amount" is most likely the second: "20 PP" beside a
"Left" column of small numbers reads like a count. The arcane dealer's markup
also fell from 50% to 15%, because 50% on top of the book made every magic
price look wrong even when it was computed as written.

The rarity values are the SRD 5.2.1 table "Magic Item Rarities and Values",
with its note: "Halve the value for a consumable item other than a Spell
Scroll". They were checked against a published copy of that table, not
against the SRD file itself. Two limits. A wondrous item that is used up, such
as Dust of Disappearance, says so only in its prose, so it is priced whole. And
the scroll prices above level 1 (200, 300, 2,000, 3,000, 20,000, 25,000, 30,000
and 100,000 GP) are twice the scribing costs as remembered: the data carries
only the first two, 30 and 50 GP, which agree.

## 2. What 3.7.0 builds

| # | Note | Built | Where |
|---|---|---|---|
| 1 | Prices are wrong | Round prices in gold, SRD values, a rarity cap for each settlement, rarer things drawn less often | `app/modes/shop/pricing.js`, `stock.js` |
| 2 | The DM needs rarity and a description | The DM's shelf shows kind, rarity, book price, asked price, and what each thing does | `app/modes/dm/shops.js` |
| 3 | Items need a description for players and DM | "What it is" on every item in a pack, at a counter and on the shelf. A player's own note on things no book has. A "What they carry" fold in the DM's party panel | `app/modes/shop/describe.js`, `sheet.js`, `dm/party.js` |
| 4 | The DM limits haggling | For each shop: on or off, tries for each hero a day, most percent off. The counter says what is left and why it ended. The DM sees each hero's standing | `pricing.js` (`haggleRules`, `haggled`), `shop.js`, `dm/shops.js` |
| 5 | Reputation in the shop generator, under the DM | Each shop has a regard for the party, -10 to 10, in five steps. The DM sets it or makes it follow a faction. It changes prices, whether the shop serves or haggles, and whether the goods kept under the counter are shown | `pricing.js` (`REPUTE`), `stock.js` (`onShelf`), `core/campaign.js` (`shopsFollow`), `tools/table.py` (`redact_shop`) |

How the research shaped these:

- **Bounded price.** The paper's price is `base × (1 + α·tanh((D−S)/K)) × M_reputation`.
  3.7 builds the last factor and keeps the DM's region dial in place of the
  middle one. Every factor is clamped, so no price runs away. The middle
  factor is phase 3.9.
- **Weighted stock.** The paper asks for the alias method. A shelf is drawn
  without repeats from a few hundred things, so weighted sampling without
  replacement (a random key raised to `1/weight`, largest first) is the right
  tool, and it is six lines.
- **Haggling as a bounded challenge.** The paper's "annoyance that locks the
  price" is the count of tries: when they are spent, the keeper has heard
  enough for the day.
- **Threshold tiers.** Hostile to -6, unfriendly to -2, neutral to 1, friendly
  to 5, revered above. The scale is the one factions already have, so a shop
  can follow one without converting anything.
- **Hidden at the source.** The app's rule is that a secret is not sent, not
  merely not drawn. Reserved goods are dropped by the server until the party
  is a friend, and the faction a shop follows is never sent, because its id is
  made from its name.

Not changed on purpose: a shop opened before 3.7 keeps its written prices
(shown round) and haggles under the usual limits of three tries and 20%.
Haggling done there before 3.7 keeps the price it won and counts as no try
today.

## 3. The research, checked against the app and the rules

"Exists" means it is in 3.6.0 already. File and line are from that version.

### Two places where the paper describes the 2014 rules

The app plays the 2024 rules, so these must not be built as written.

- **Multiclass slots.** The paper floors a half caster's levels. In 2024 a
  paladin's and a ranger's levels are halved and rounded up. The app already
  does that (`rules2024.js:65`). Leave it.
- **The bonus-action spell rule.** 2024 replaced it with a simpler one: only
  one spell slot may be spent on a turn. Build that instead. It needs no
  record of what kind of action each spell took.

### Area by area

| Area | Exists | Absent | Judgment |
|---|---|---|---|
| **Market engine** | Region dial, haggling, stock counted from the Story, and now regard and weighted stock | Supply and demand, restocking, stock that changes with the day | Worth building, from events and the day, never by rewriting a shop |
| **Item effects** | `+N` weapons, armour and shields (`derive.js:1104`). A rich effect vocabulary for features (`ac_bonus`, `save_bonus`, `skill_bonus`, `speed_bonus`, `resistance`, ...) | Any effect from any other equipped item. A cloak's Equipped tick does nothing. No "set a score to 19" | The most valuable next step. Most of the engine is there |
| **Attunement** | Limit of 3, raised by effects, enforced | Class restrictions in `attunementNote` | Small |
| **Encumbrance, containers** | Capacity and bands, shown | Speed penalty, nested packs, Bag of Holding, coin weight | Low value for the cost. Last |
| **Charges, consumables** | Feature resource pools with recharge on rests | Item charges, dawn recharge, a Use or Drink button | Goes with item effects |
| **Reputation** | Faction standing -10 to 10, logged, charted, moved by clocks. Ties between factions with a feeling of -2 to 2, drawn only | Ripple along ties, step names on factions, decay | Ripple as a suggestion the DM accepts |
| **Alignment** | On monsters only | On heroes | Optional. See below |
| **Spell slots** | Multiclass table, separate pact slots, pact or normal choice, upcast picker with scaled dice, cantrip scaling | Sorcery points to and from slots | Mostly done |
| **Casting checks** | Concentration, one at a time, silently replaced | A confirm before dropping, ritual casting, target count on upcast (the data is there, unused), costly materials, one slot a turn | Several small wins |
| **Cast to the DM** | The cast is logged with its result | The DM's fight never reads it. No save prompts on targets | The largest piece of the casting work |
| **Procedural items** | Homebrew import makes custom items with no review | Base plus affix generation, a hand-made item form | Depends on item effects |
| **Approval drawer** | "Give to hero" hands over a whole hoard at once. Whisper exists for pages | Per-item give, staging, unidentified loot | Depends on the generator |

### What the research left out or got thin

**Item effects need no graph.** The paper proposes a dependency graph with a
topological sort. The four passes it then lists (base, set, add, hooks) are
already that sort, written out, and `derive.js` runs in a fixed order today. A
cycle cannot happen while a "set" reads only base values. What is needed is
smaller:

1. One new effect, `ability_set` (the highest of several wins, applied before
   any bonus).
2. `ac_bonus` counted with no armour on. Today it needs armour, which is wrong
   for a Cloak of Protection.
3. `collectFeatures` reading items that are equipped, and attuned when they
   ask for it.
4. A data file of effects keyed by item id, for the SRD's passive items. About
   forty carry most of play: the protection items, the strength belts and
   gauntlets, the headband, the amulet, bracers, boots.
5. The 3.6 effect editor offered on a DM's own item, so nobody writes code for
   one.
6. The stacking rule: two of the same named item count once.

**The market from the Story.** A shop is written once and never changed, which
is why two phones cannot undo each other. Supply and demand must keep that.
Supply is what the shelf holds less what was bought; demand is what was bought
and sold in the region over the last days, which every purchase already
records with its day. So the middle factor is a pure function of events and
the day, like the stock count is now. Three guards: demand fades with a
half-life of some days, so one spree is not a permanent famine; the factor is
clamped as tightly as the dial; and the price paid for a thing sold back stays
under the price asked for it, or a player can farm the difference. Restocking
is the same kind of function, seeded by the shop and the day.

**Reputation that ripples, by consent.** The paper's `ΔR_j = ΔR_i × w_ij × γ`
fits what exists: a tie's feeling divided by two is the weight. Three limits it
does not mention. One hop only, or a friend of a rival of a friend moves. A
standing is a whole number, so small ripples round to nothing and must be
allowed to. And the DM owns every standing, so a ripple should arrive as a
suggestion to accept, the way suggested quests do, not as a change that
happened by itself.

**Haggling beyond Persuasion.** Intimidation and Deception as other ways in,
each with its own cost on a loss: a threat that fails lowers the shop's
regard, a lie found out ends haggling there. The DM chooses how stubborn the
keeper is, which today is a random 12 to 16.

**Charges and use.** Fifty SRD items say "charges" in prose only. The text is
regular enough to read: how many, what comes back, and when. Dawn recharge
needs the day to turn, which the Deck already does. A potion needs a Use
button that rolls its dice and takes one from the stack.

**Unidentified things.** `describe.js` is one place now, so a flag that holds
the words back until the DM says what the thing is costs little, and it is
what makes "whisper as loot" worth having.

**Costly materials should warn, not block.** The table is where rules are
bent. A cast with no diamond in the pack should say so and ask, not refuse.
The same holds for verbal and somatic checks, which also need to know what is
in each hand, which the app does not track.

**Alignment.** The paper's two axes are easy to store and hard to justify.
The 2024 rules lean on alignment less than any edition before, and few SRD
items ask for one. If built, it should be a private note between a player and
the DM that nothing else reads, and the last thing on this list.

## 4. The order

Each phase is a release that stands by itself. Effort: S is a day, M a few,
L a week of the kind of work 3.6 was.

### 3.8: items that do things
| # | What | Done when | Effort |
|---|---|---|---|
| 1 | Effects on items | A Cloak of Protection, equipped and attuned, raises AC and saves on the sheet and on the DM's party table. Gauntlets set Strength to 19 | L |
| 2 | Effects for the DM's own items | The effect editor opens on a custom item | M |
| 3 | Attunement by class | An item that asks for a paladin says so and refuses a rogue | S |
| 4 | Charges and Use | A wand counts its charges and gets them back at dawn. A potion is drunk from the pack | M |
| 5 | The DM edits a shelf before opening | Price, count and "kept for friends" changed in the draft, a thing removed or added by name | M |
| 6 | Give one thing | The DM hands one item to one hero, not a whole hoard | S |

### 3.9: a market that moves
| # | What | Done when | Effort |
|---|---|---|---|
| 1 | Restocking | A shop's shelf fills again as days pass, by settlement size | M |
| 2 | Supply and demand | What the party buys up gets dearer in that region and eases back | M |
| 3 | Haggling three ways | Persuasion, Intimidation or Deception, with the keeper's stubbornness set by the DM | S |
| 4 | Ripples | A standing change suggests changes to tied factions, which the DM accepts or not | M |
| 5 | Step names on factions | A faction's standing says Hostile to Revered wherever it is shown | S |

### 3.10: casting, checked
| # | What | Done when | Effort |
|---|---|---|---|
| 1 | Ask before dropping concentration | A second concentration spell asks first | S |
| 2 | Ritual casting | A ritual is cast with no slot, and the DM is told ten minutes pass | S |
| 3 | Targets on upcast | Hold Person at 3rd level says two targets | S |
| 4 | Costly materials | Revivify with no diamond warns, and uses the diamond up when cast | M |
| 5 | One slot a turn | In a fight, a second slot on the same turn is questioned | S |
| 6 | Sorcery points | Points to slots and back, at the book's rates | M |
| 7 | A cast reaches the DM's fight | The DM's foes are asked for the save, with the DC | L |

### 3.11: a forge for items
| # | What | Done when | Effort |
|---|---|---|---|
| 1 | Made items | Base, one or two properties and a quirk, priced by the rarity they add up to | L |
| 2 | The drawer | Made items wait where only the DM can read them, to be changed, opened in a shop, handed to one hero, or thrown away | M |
| 3 | Unidentified loot | A thing handed over can keep its words back until the DM says | S |

### Later, if wanted
Containers and the Bag of Holding. Coin weight. A speed penalty for a heavy
pack. Alignment.

## 5. What needs deciding

1. **Should friendly shops hold goods back by default?** Today a shop the DM
   stocks with six things or more keeps its dearest few for friends. A shelf
   shorter than that, and a shop a player generates at a table, keeps nothing
   back. It could be a tick the DM sets.
2. **Should buying change a shop's regard by itself?** Today only the DM moves
   it. The note said "controlled by the DM", so it was left alone.
3. **Regard for the party, or for each hero?** Today the party. Haggling is
   already per hero.
4. **Old shops.** They keep their old prices. A "price it again" button is
   small if it is wanted.
5. **Is the order right?** 3.8 was put first because an Equipped tick that
   does nothing is the thing a player will notice next.

## 6. What has not been tried

Only simulated phones have used any of this. The rarity table was not read
from the SRD file itself. No shop has been followed through a real evening,
so the usual limits (three tries, 20%) are a guess at what feels fair.
