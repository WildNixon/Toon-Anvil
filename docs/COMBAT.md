# The fight: what was found, and what Toon Anvil does about it

Written 2026-12-24 against 3.6.0. It starts from the research notes the user
brought (prompt fatigue, turn flow, players who drift off, DM controls, phone
and laptop together, and the mathematics underneath) and sets each finding
beside what the app has today. The plan that follows from it is in
`docs/ROADMAP.md`, and as a chart in `docs/flow/v37.plan.toml`.

## What Toon Anvil is, and is not

A virtual tabletop resolves the fight itself: it knows where everybody stands
and plays the rules. Toon Anvil is the other kind. People sit at one table.
The DM has a laptop, each player a phone, and the dice are often real. So the
app is a **shared tracker with a good memory**, and four rules decide what any
finding may become here:

1. **The DM decides, the app proposes.** Nothing changes hit points until
   somebody presses. A number the app worked out can always be typed over.
2. **Real dice count.** Wherever the app can roll, a person can say what they
   rolled instead.
3. **One fight, written by the DM.** A phone never writes the fight. A player
   speaks through the Story (an event), and the DM's screen takes it in. The
   server enforces this, and it stays.
4. **What a player may not know is not sent.** A foe's hit points and
   Armor Class (each has a switch), its saves and what it has left are taken
   out by the server, not hidden by a screen.

## What there was in 3.6

| Part | Had | Did not have |
|---|---|---|
| Order | One list of heroes and foes, initiative rolled or typed, players roll their own, Next and Back | Moving somebody in the order; one roll for a group; dead foes were given turns |
| Hit points | A bar to drag or type, Hit and Heal with a damage type, resistance worked out, temporary hit points | One blow on many at once |
| Conditions | Six on a tap, exhaustion by level | Any end. "Until the end of her next turn" was the DM's to remember |
| Concentration | Asked on every hit, answered by player or DM | (finished in 3.6) |
| Saves | Nothing | Asking four players for a Dexterity save meant asking aloud and typing four numbers |
| Monsters | Name, AC, hit points, defences | Their attacks. The stat block was in another window |
| Bosses | Nothing | Legendary actions, and breath that comes back on a 5 or 6 |
| Player's phone | The order, "Your turn" with a buzz, attacks and spells on the turn, End turn | Any warning before the turn; a way to say "wait, I react"; anything to do when a save is asked |
| Mathematics | How hard the fight is, by XP | What a swing is likely to do |

## The findings, one by one

**Build** means now. **Later** is named in the roadmap. **No** says why.

### 1. Fewer interruptions

| Finding | Here | |
|---|---|---|
| Rules set beforehand ("cast Shield if a hit is within 4") | Needs the app to know every attack roll against every hero. This plan gives it that for a monster's one-tap attack, which is the first half | Later |
| A short window that closes by itself | The table is in one room: silence is the window. What is missing is the way to break it | — |
| A way to break in | **Reaction!** on the phone. It puts a line on the DM's screen with the hero's name, and stays until the DM answers it | **Build** |
| Ask only who can answer | A save is asked only of the heroes the DM named. The button for a reaction is dimmed once the player has marked theirs as used | **Build** |

### 2. A faster turn

| Finding | Here | |
|---|---|---|
| One tap to attack, with the odds worked out | A monster's attacks are read out of its stat block. One tap rolls it against the chosen target and says hit or miss and how much. The chance to hit and the usual damage stand beside it | **Build** |
| Many at once | **Call for a save**: one DC, many targets. Foes roll at once, heroes answer from their phones, and one press applies full, half or nothing to each | **Build** |
| Multiattack in one go | "Three Rend attacks" is read from the stat block and rolled together | **Build** |
| Try a move before making it | Needs squares and distances on the board. The board has tokens and no scale | Later |
| Take a step back | Back undoes what Next did: timers, uses and all | **Build** |

### 3. Players who are not up

| Finding | Here | |
|---|---|---|
| A nudge for whoever is next | "You are next", with a short buzz, when the turn before yours begins | **Build** |
| Show what the monster is about to do | The DM writes a **tell** on a foe ("draws a deep breath"), and every phone shows it in the order | **Build** |
| Pings and arrows on the map | The board is the DM's to write. A ping needs a small channel of its own | Later |
| Something to hold between turns | The phone keeps what you have left: action, bonus action, movement, reaction. The reaction stays spent until your next turn begins | **Build** |

### 4. Feel

| Finding | Here | |
|---|---|---|
| The camera follows the turn | The board does not zoom by itself yet | Later |
| Heavy hits feel heavy | The amount rises off the bar when hit points change, on both screens. Moments, sounds and the flash at "bloodied" and "down" were there already | **Build** |
| Dice that tumble | Real dice are on the table. Not worth its weight | No |

### 5. The machinery

| Finding | Here | |
|---|---|---|
| The turn as a strict loop | `core/fight.js`: end of turn, then round, then start of turn, each with what it ends, gives back and rolls. Every screen and the tests use the one loop | **Build** |
| Order kept sorted, ties broken the same way every time | It was. Added: a place given by hand outranks the tie-break, and a group rolls once | **Build** |
| Things listen for what happens | The phones already hear every change. A save asked, an answer, a call for a reaction: all travel that way | **Build** |
| Squares, paths, cover by ray | The map is a picture with pins, sized 0 to 1. A grid with a scale comes first | Later |
| Chance to hit is a straight line | `hitChance()`: 5% to 95%, advantage as 1 − (1 − p)², with the natural 20 | **Build** |
| Damage as a sum of dice, exactly | `spread()` adds the dice one at a time and keeps every total with its chance. No thousand throws | **Build** |
| Monsters that choose well | The app shows the odds for each attack against the target. Since 3.13 the Screen says who hits whom. It does not choose for the DM | Partly |
| The chance that everybody dies | The simulator in `app/sim/` plays whole fights already. Since 3.13 the Screen works out who wins, in how many rounds and at what cost. It gives no chance in percent | Partly |

### 6. The DM's hands

| Finding | Here | |
|---|---|---|
| Change a number where it stands | There since 3.5: drag the bar or type on it | — |
| Move somebody in the order | **Earlier** and **Later** on each line, besides typing the number | **Build** |
| Rolls nobody sees | **Behind the screen**: a d20 with a bonus, kept off the Story and off every phone | **Build** |
| Effects that end themselves | A condition or any named effect can end at the start or end of somebody's turn, some turns on. It goes then, and the top of the fight says so | **Build** |
| Concentration asked by itself | Done in 3.6 | — |
| Legendary and lair reminders | Pips for legendary actions, filled again when its own turn starts. Recharge is rolled at the start of its turn and the answer shown to the DM only | **Build** |
| Players keep their own numbers | They always did: a hero's sheet is the one truth | — |
| A screen for the television | A view with no numbers, for a shared screen | Later |
| Many of one kind as one card | A group rolls initiative once and can be picked as one in a save. Folding them into one card | Later |
| Foes out of nowhere | **Quick foe**: six ready shapes from "weak" to "brute", two taps | **Build** |

### 7. Phone and laptop together

| Finding | Here | |
|---|---|---|
| Push a save to the players | The heart of it. See "Many at once" | **Build** |
| The phone changes with the turn | Off turn: you are next, your reaction, a save to answer. On turn: what you have left, attacks, spells, End turn | **Build** |
| A buzzer for reactions | See "A way to break in" | **Build** |
| Whispers and loot cards | Notes and handouts to one player exist (3.5). Since 3.14 words to one person and what is given come as cards | **Build** |
| "I rolled a 19" | Every save the DM asks for takes a typed total beside "Roll it" | **Build** |

**Since this was written.** 3.15 gave the phone one room for the fight
(`app/modes/fight/room.js`), which opens by itself when initiative is rolled. Some rules
of a fight can be changed on the page Mechanics: initiative, flanking, opportunity
attacks, critical hits, dying, instant death and system shock. "Later" above is still
open, and stands in `docs/PROPOSAL-UNFINISHED.md`.

## Decisions worth knowing

- **Who sees the DC.** By default a phone is told "Dexterity save" and no
  number, as at most tables. The DM can say the DC, and then it is sent.
- **Who decides a save.** The total decides, against the DC, on the DM's
  screen. The DM can turn any answer over with one tap before applying, which
  is also how a natural 20 house rule is played. Legendary Resistance has its own button.
- **Damage is applied once, by one press.** Until then the call can be
  changed or dropped and nobody has lost a hit point. While it is under way
  the button says Applying, and a second press does nothing. The fight goes to
  the table first and the sheets are written after it. A hero whose sheet could
  not be saved stays asked, and the DM is told why. A fight that is read again
  from the server in the middle hurts nobody twice.
- **A foe's rolls stay with the DM.** A phone is sent which heroes are asked
  and what they answered, and nothing of the foes.
- **Back.** The last twenty turns are kept on the DM's screen. Each Back takes one
  of them back, and leaves what was done since. Before those, or after a reload, it
  moves the marker only. Before the first turn of a fight there is nothing.
- **Dead foes are passed over.** A foe at 0 hit points gets no turn. A hero
  at 0 does: that is when death saves are made.

## A cast asks through the same save (3.10)

A spell that asks for a save uses the one the DM already has. The player's
phone writes the cast in the Story with what it asks for: which save, the DC,
the damage by kind. It names no foe and changes nothing in the fight.

- **On the DM's screen** one line waits above the order for each such cast:
  "Mira cast Hold Person: WIS save DC 15, 2 targets". **Ask for the save**
  opens the usual form, filled in, and everything can be typed over.
  **Nothing to ask** puts it away. One save is asked at a time. A save that
  is dropped before anything landed waits again.
- **With no fight running** nobody is asked. A fight begun within ten minutes
  takes the cast with it, marked "before the fight". The DM's page counts the ten
  minutes from when it heard the cast, because a phone's clock may be wrong. What
  was there when the page was opened is not taken: nobody can say how old it is.
  The fight keeps the ids in `early`. A cast that the server had before the fight and
  that the DM's page hears only after Start is added to them, until a minute after
  the table has the fight (`hearsLate()` in `core/fight.js`).
- **Seen to, and still open on the caster's sheet.** A line on the desk says what
  became of it: the save put a condition on somebody, nobody failed, or somebody
  failed and has nothing yet (`owedCasts()` in `core/fight.js`). The fight keeps that
  in `casts`, which no phone is sent. The DM can put the line away.
- **A Ritual** is said above the fight, "10 minutes pass", until the DM puts it
  away. No clock moves by it.

**What the app settles, for every save**, also one called by hand: Evasion, a
foe's or a hero's; each kind of damage by itself, halved and then resisted;
Petrified; a golem that regains hit points from its own kind; Undead Fortitude;
Bloodied Frenzy; and Aura of Authority, where the DM says who stands within
10 feet. That is said once and holds for the fight, for saves and attacks alike. With
several captains it holds while all of those named stand and are able.
It stays in the DM's page: it is not in the fight's record, so no phone can be
sent it. **For a spell only:** Magic Resistance, and the few spells whose own words favour or doom some
kind of creature.

**What it leaves to the DM and names on the foe's line**, "Yours to settle":
Greater Magic Resistance, Misty Escape, a troll at 0 hit
points, an aura nobody was put in, and Magic Resistance in a save called by hand.
For Enthrall, Animal Messenger, Geas and Scrying the card shows the spell's own
words, and nothing is rolled until the DM presses.

**What the server sees to.** A player never writes the fight. An `ask` is
rebuilt from what is known, and one without a real save and DC is taken off. It
is refused (403) for a hero another player holds, for no hero at all, and, when
the server has that hero's sheet and can tell, with a DC that hero could not
have. That last is a range: the sheet's own number is worked out in the browser,
so the DM's line also says when the caster's sheet has another DC. A Ritual is
refused too for a hero another player holds. The other players hear of the cast
without its save DC, and no phone is sent who among the foes was asked, how they rolled or why, which casts
are settled and how their saves ended, or the damage waiting.

## What a player does reaches the fight (3.13)

**A hit.** The line of an attack in the Story has its damage by kind (`parts`),
and a cast that needs no save has its `hits`, one for each ray or dart.
`openHits()` in `core/fight.js` says which wait for the DM: of this fight, at
most ten minutes old, not a natural 1, not taken back, not seen to. The fight
keeps the ids it has seen to in `struck`, which no player is sent. The DM says who
it was for. Hits or misses against the Armor Class is a hint, and either can be
pressed: cover and Shield are the DM's to know. A hit in the name of a hero another
player holds is refused.

**Healing** goes through the same door as an effect (`/api/give`, `do: "heal"`),
under the same rules: with your own hero, to a hero of this table, unless the DM has
turned giving off. It happens once however often it is asked. The browser works out
the maximum and sends it; the server never goes over it and never lowers anybody.
An ally of the DM's without a sheet can be healed at a table. A foe is not offered.
Who gets it is asked before anything is spent. When the healing cannot be delivered
after that, the player is told what to tell the DM.

**A condition on a failed save.** `failureDoes()` reads it out of a monster's own
text, with its end. What hangs on something ("If the target is Large or smaller")
is left empty for the DM. It lands with Apply, on whoever failed, and ends by itself
like any other timer. Who cannot have it is said on their line before they roll.

**A spell that is all in its save.** Marked `onFail` in `effects.json` by hand from each spell's words:
a failed save is the effect, and nothing is left to pick. A made spell that is laid on a foe counts as well.
The cast's line has its `act`, and the save keeps it (`call.lays`). The effect goes in the same request as the blow
(`lay` of `/api/land`), with that same `act`, so it is given once whoever is first, and it hangs on the caster's
Concentration. Only with no table open are the foes' rows laid after it, by `layFailed()`: they are on that one screen. What cannot be given is said, and then the cast stays open on their sheet. `only` names
the kind of creature a spell is for. For every other spell the caster says on the phone who has it: the form says so
and fills nothing in.

**The save made again.** A timer can carry `again`: { id, label, ability, dc, next }. As the turn of the one it is on
ends, `savesDueAgain()` puts it with the DM's notes (`notes.again`), where it waits until it is asked or let be. `next` is
what a second failure puts on them. `redact_encounter` takes `again` off every timer it sends. An effect that says "Save
again at the end of each of your turns" is due the same way, with the DC of its caster's sheet or stat block; where the
app cannot tell the DC the form opens instead. Contagion and Flesh to Stone count three saves and are the DM's.

**A save inside an attack.** `saveInside()` reads it after the "Hit:" of an attack, and the line of the roll has the button.

**So often a day, and a foe's spells.** `core/foemagic.js` reads both out of the stat
block. What was used is a count on the foe's row (`used`), so it is saved with the fight
and `redact_encounter` sends no player a word of it. The maximum is not kept: it is read
again. "3/Day, or 4/Day in Lair" is three, and the DM presses for the fourth. A use of
Legendary Resistance is taken when its button is pressed beside a failed save, and is back
when that answer is turned over again. A spell of theirs goes by `planSpell()`, the caster's
own, with the DC and the bonus of the stat block and at the level it names. Its use is taken
when the save is asked or the attack rolled, not when the form is opened.

**Not in it:** Goodberry, Mass Heal and Power Word Heal have no dice to roll and are
still played from their text. Lay On Hands does not end Poisoned by itself. A weapon's
mastery is not laid on whoever was hit.
