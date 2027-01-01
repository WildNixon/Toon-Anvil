# Action plan: mechanics the DM can switch, adjust and see at work

**Status with 3.16.0: P0, P1 and P2 are released, with nine rules that can be changed. P3 and P4
are built, joined with 3.16.0 on the branch `mechanics-next` and read by two reviewers, and no
release has them yet. P5 to P16 are not begun, but for one part of P9. What is open and
what comes next: `docs/PROPOSAL-UNFINISHED.md`, PU-54 to PU-69.** "Today" in this text is 3.12.0, and so are the marks "has", "partly"
and "lacks" in the tables of section 6: rows of P1 and P2 that say "lacks" are built.
What P3, P10, P14 and P15 wait for (own species, own classes, the spell maker) is in
3.15.0. Still open of the work named as under way: LOOT-b, part of FIGHT-A1, and "every
feature live", which has no plan of its own in this repository.

Written 2026-12-26. It answers this ask: add mechanics from a wide pile of D&D PDFs, find what the app lacks, plan how to catch as many as possible, and give the DM a page where each mechanic can be switched and adjusted, with what on and off do and who it is affecting right now.

Read against the code at `f405e67` (3.12.0). **P0, P1 and P2 of section 7 are built since** (the server's guard, both pages, and nine rules that can be changed); each of the three says below what stays open. P3 and P4 are built on `mechanics-next`, and say the same. The rest is not. For the plan itself nothing was built and nothing was run: no test, no browser. The first draft of the design was read by two reviewers who had not written it, one trying to break it against the code and one trying to learn a secret as a player. What they found is worked in; section 10 says what nobody measured.

Your PDFs were not seen. They are on your own computer. What is known of them is a survey of counts and kinds (138 files). The checked research is `docs/research/MECHANICS-RESEARCH.md`. The drawings are `docs/MECHANICS-WIRING.html`.

Words used here: **the Story** is the app's log of what happened. **A seat** is one player's phone at the table. **`derive`** is the one function that works out every number on a sheet from the saved hero. **A hard rule** marks four files that somebody who did not write a change must review: `tools/table.py`, `serve.py`, `app/modes/shop/pricing.js`, `app/core/derive.js`.

## The answer first

1. **At 3.12.0 no rule of the game could be switched for a table.** The DM has three table switches that are about the table, not the game (who may build, giving, trading), and haggling limits for each shop.
2. **A mechanic becomes one small record with a switch**, and the rules of the book are records too. One page lists them all.
3. **The page can be honest because of how the app is built.** It works each hero out twice, with the rule and without, and shows what differs, before you press. No tool the research found has this.
4. **340 mechanics are listed.** Today the app has 59, has part of 97, and lacks 184. After every packet: 59 stay as they are, 49 would run by themselves, 107 by a press, 104 are tracked (the app keeps the words and the count; the table does the rest), 21 are not planned. 44 of the open ones belong to work already under way and are not redone here.
5. **Seventeen packets, P0 to P16.** The first is the server's guard and nothing else, so that no secret can leak through a field the app starts to write. The second gives you the page.
6. **Some things stay impossible**, and section 9 says so plainly: anything that needs squares on a board, a secret that moves a number on a player's own sheet, and the server holding a phone to a rest or a critical hit.

## 1. Where the app stands

### What can be switched or adjusted today

| What | Whose | A rule of the game? |
|---|---|---|
| Who may build and rebuild a hero (the forge), and a level granted to one hero | the DM, for the table | no: it is about the table |
| Giving, on or off | the DM | no |
| Trading: approved by the DM, free, or off | the DM | no |
| Haggling in one shop: on, how many tries, the most, the DC | the DM | the one thing shaped like a mechanic: a switch, bounded numbers, defaults. The plan copies its shape |
| Prices by region, a shop's regard, a faction's standing | the DM | no |
| An effect laid by hand, a condition, exhaustion, temporary hit points | the DM, on one creature | no: one creature, not a rule |
| A hero's own hit points, Armor Class, initiative and speed set by hand | for one hero | no |
| Stances, and the next roll with advantage or disadvantage | the player | no |
| Homebrew rules on a feature | the DM | for the heroes who have the feature |

A campaign has no field for rules. The settings page has no part for rules.

### What the app already does that makes this possible

- **Nothing worked out is ever saved** (with one exception, below). Every number on a sheet is worked out afresh from the saved hero each time it is read. Take a rule away and its number is gone on the next read, with nothing to undo.
- **Rules are data with a closed list of words** (about 45 kinds of effect), each with its own sum. A table rule can be one more layer in that same sum.
- **The DM is the one who decides.** There is no machinery that catches a roll and changes it behind anybody's back, and the plan adds none.
- **The exception: the most hit points.** When the worked-out number differs from the saved one, the app writes it into the hero. A table rule that moved it would leave a trace, and two presses could heal. So no table rule may reach it.

### What is written into the code today, and so cannot be switched

Critical hits double the dice. A natural 20 or 1 matters on attacks only. Death saves, with no instant death (the 2024 rules have it; the app never did). What a rest gives back. Initiative and ties. The attunement limit of three. Carrying has only "the most". The exhaustion table and the fifteen conditions. Each needs a small change in code before it can be a switch; section 7 says which packet does it.

## 2. The model

### One record for each mechanic

A mechanic has: a name; one line of what it is; what on does and what off does, in plain words; where it comes from (the 2024 rules, a common table rule, one of your books, your own); its state; its settings, each with "the book says" and bounds; how far the app carries it; and what it replaces, cannot be on with, or needs.

Six kinds:

| Kind | What it is | Turning it off |
|---|---|---|
| A variant | another way to do a core rule (what a rest gives back, critical hits) | the book's way is back |
| A subsystem | adds something a sheet holds (a pool, a rank) | hidden and not counted; what was entered is kept |
| A gate | what may be chosen (feats, a second class) | a hero who already chose keeps it |
| An effect | numbers laid on creatures (a blessing on the party) | gone from the numbers on the next read |
| A tracker | a named score, pool, clock or die | hidden; the count is kept |
| Words | a rule the table runs by hand; the app only says it | no longer on the players' page |

Settings are of four kinds only: on or off, one of a few, a number with a least and a most, one of a listed set of dice. Never typed text. Never a formula.

### How far the app carries a rule: five words, one for each setting

The same five the homebrew work uses: **Works by itself** · **Has a button** · **You and the DM do this** · **Nothing to count** · **Not live yet**. A rule with several parts shows a word for each part, and its own chip is the lowest of them. "Stress" lowers checks by itself but rises when you press: its chip is "Has a button".

### Three ways a rule is carried out, and only three

1. **A layer in the sheet's sums.** A rule written in the app's own effect words is one more source of features, beside species, class, items and homebrew. Off means the layer is not there on the next read.
2. **An argument to a rule that is hard-wired today.** The code for a rest takes "what comes back" as an argument. The default is the book, so everything that passes nothing plays as now.
3. **An offer at a moment.** Where a screen already stops for a person (a roll, a hit, a turn's start, a rest, a new day), it offers what the rule says and somebody presses. Where the app would need a map, the offer is a tick: "Flanking" on the attack card.

### What no table rule may do

- Change an ability score or a spell save DC. The server checks every DC a player's cast asks for against what that hero could have; a table rule that reached it would switch that check off for the whole table. A boon to a score is yours to write on the hero.
- Change the most hit points. See section 1. "Hit points on a new level" writes the number you or the player enters; harm that lowers the most is an effect you lay, which the server already books.

### Core rules are on the page too, in three groups

| Group | Which | On the page |
|---|---|---|
| **Always on** | the six abilities and the proficiency bonus; the d20 test; attacks against Armor Class; saves against a DC; damage with resistance, vulnerability and immunity; hit points; Armor Class from armour; spell slots; classes and levels; "of two effects with one name, one counts" (as far as the open rules say it) | a lock, no switch: "This cannot be switched off: the app would stop making sense." |
| **Can be changed, not removed** | rests, critical hits, dying, initiative, carrying, attunement, Heroic Inspiration, concentration, exhaustion, conditions | a setting for each part |
| **Can be off** | opportunity attacks, instant death; giving, trading and haggling (today's switches, shown here too) | a plain switch |

Rules the 2024 book has and the app does not do yet (surprise, cover, one spell with a slot a turn) have a row that says "Nothing to count: the app does not do this yet", and no switch, until their packet.

### Where the state is kept

- **What players are shown** is in the campaign: which rules are on, their settings, who a rule is not for.
- **What is yours alone** (secret rules, their counts, the history, your saved sets, a change that waits for a fight to end) is in a record of a kind that no player is sent, or told of.
- **Counts** of shown trackers have a small record of their own, so a press on plus does not send the whole campaign to every phone.
- **Points a player spends** are a pool on the hero, like a class's.
- A switch never touches a count. Stress 3 is still 3 when Stress comes back on.

### A campaign you already play

It plays exactly as it does today until you press something. Where the 2024 rules have a rule the app never did (instant death), your campaign keeps the way it played, and the page says once: "The 2024 rules have this. Your table has not used it." A new campaign starts from the book.

## 3. The page "Mechanics"

A new part of the DM's setup screens.

### What you see first

> **Mechanics**
> As the 2024 rules, with 3 changes · **Sets**
> [ Search ]
> **In use at this table** (5) · **All rules** · **From your books**

- The page opens on **In use at this table**: what you changed, your own rules, your trackers. Not on 340 rows.
- **All rules** is folded by family, each with its counts ("Fighting: 3 on, 1 changed"): The base of the game · Fighting · Dying and healing · Rest · Magic · Gear and loads · Building a hero · Minds, souls and standing · Journey and world · Between adventures · Monsters · The table.
- **From your books** is folded by book, with a picker for the book. Not a chip for each of 138 books.
- Filters: On · Off · Changed · Moves a number now · Secret · How far the app goes.
- With a fight on, the top says: "A fight is on: round 3, Borin's turn."

### A row, closed

Three things, on two lines on a phone: the name; its state ("On", "Off", "Changed", "Always on", "Waiting for the fight to end"); one chip for how far the app goes. **There is no switch on a closed row.** A stray touch while scrolling must not change how the table rests.

### A row, opened

On a phone it takes the whole screen, with **Back** at the top. Top to bottom:

1. **What it is**, and how far the app goes.
2. **If you turn it on** (or off, or "If you change this"): worked out before the press. Every hero whose numbers would move, as "from 30 ft to 20 ft", with the reason. Then what would be offered, and where. Then what it replaces. If nothing moves: "Nothing in what the sheets work out changes for any hero."
3. **Settings**, each with "The book says", its bounds, and "back to the book" where it differs. Changing one redraws part 2 before anything is saved.
4. **Who it touches right now.**
5. **Where it comes from.**
6. **For these heroes only**, where the kind allows.
7. **Who knows.**
8. **History**, with **Undo** on the newest line.
9. At the foot, under everything it has just told you: **Turn it on**, **Turn it off** or **Change**.

Under the figures, always: "Not counted here: foes, and what happens to a roll. A roll shows it on its own card."
With no table open: "No table is open. These are all the heroes on this computer."

### The exact words, eleven examples

The heroes, the numbers and the feature names are invented. Words in **bold** are buttons.

**1. Flanking** (Fighting; a common table rule; off)

> **Flanking** · Off · Has a button
> Two allies on opposite sides of a foe hit it more easily.
> A common table rule. It is not in the 2024 rules.
>
> **If you turn it on**
> Every melee attack card gains a tick, "Flanking: +2 to hit". The player ticks it when it applies. You see the tick on the roll.
> Nothing on any sheet changes until somebody ticks it.
> 5 heroes have a melee attack: Ann, Borin, Cass, Dov, Esme.
> The app has no map. It cannot know who stands where; the table says so.
>
> **What flanking gives**
> ( ) Advantage (•) +2 to hit ( ) +1 to hit
>
> Players see this on their page.
> **Turn it on**

**2. Opportunity attacks** (Fighting; the 2024 rules; on)

> **Opportunity attacks** · On · You and the DM do this
> A creature that leaves a foe's reach by its own movement can be struck as a Reaction.
> The 2024 rules, Playing the Game: Opportunity Attacks.
>
> **If you turn it off**
> The players' page says: "No opportunity attacks at this table."
> The line "Opportunity Attack" leaves every hero's Reactions.
> 3 features at your table speak of opportunity attacks: Gatewarden on Borin, Steady Hands on Cass, Long Reach on Dov. They keep their words and have nothing to act on. Tell those players.
> No number changes.
>
> **Turn it off**

**3. Hit points** (The base of the game)

> **Hit points** · Always on
> How much harm a creature can take.
> This cannot be switched off: the app would stop making sense. Every sheet and every fight is built on it.
> You can change how they are gained and lost: see **Hit points on a new level**, **Dying**, **Rests**.

**4. Rests** (Rest; the 2024 rules; changed)

> **Rests** · Changed
> What a short rest and a long rest give back.
>
> **A long rest gives back** · Works by itself
> Hit points: (•) all ( ) none · The book says: all
> Hit Dice: ( ) all (•) half ( ) none · The book says: all · back to the book
> Exhaustion eased by: [1] · The book says: 1 · 0 to 2
> **Short rests in a day** · Works by itself
> [2] · The book says: no limit · 1 to 5, or no limit · back to the book
> **How long a rest is** · Nothing to count
> ( ) 1 hour and 8 hours (•) a night and a week ( ) 10 minutes and 1 hour
> The app does not count hours. This is said on the rest's card.
>
> **If you change this**
> At tonight's long rest: Ann gets 3 of her 6 Hit Dice back, not 6. Borin 2 of 5, not 5. Cass 3 of 5 (she has spent only 3).
> After two short rests today, the sheet will not offer a third: "The table allows 2 short rests a day."
> Nothing changes on any sheet until the next rest.
> A rest is worked out on the player's phone. A phone that has not loaded this change rests the old way; you will see whose.
>
> **Change** · **Back to the book for all**

After the change, while a phone is behind:

> Dov's phone has not got this yet. It plays the rests as they were. Ask Dov to load the app again.

**5. Attunement** (Gear and loads; the 2024 rules)

> **Attunement** · On · Works by itself
> How many magic items one hero can be attuned to.
> Items a hero may attune to: [2] · The book says: 3 · 1 to 10
> A feature that gives a hero more still does.
>
> **If you change this**
> Ann is attuned to 3 things. She keeps all three, and her sheet says "1 more than the table allows". She cannot attune to another until she ends one. The app ends none for her.
> Borin (2), Cass (1), Dov (0): nothing changes.
>
> **Change**

**6. Carrying by steps** (Gear and loads; a common table rule; off)

> **Carrying by steps** · Off · Works by itself
> A heavy pack slows a hero before it stops them.
> A table rule from the older books. The 2024 rules have only the most a hero can carry.
>
> **If you turn it on**
> Borin carries 96 lb. That is over a third of what he can carry (240 lb): his Speed goes from 30 ft to 20 ft.
> Dov carries 171 lb, over two thirds of 225 lb: his Speed goes from 30 ft to 10 ft, and he has Disadvantage on rolls that use Strength, Dexterity or Constitution.
> Ann, Cass, Esme: nothing changes.
> The slowing is taken off before anything doubles a Speed, as exhaustion's is. A hero whose Speed is 0 stays at 0.
>
> Slowed from: [a third] of the most · by: [10] ft · Heavily from: [two thirds] · by: [20] ft
>
> **Turn it on**

**7. Stress** (Minds, souls and standing; made from one of your books; a tracker)

> **Stress** · On · Has a button · from "Your horror book.pdf", page 31
> A count on each hero that rises with horror and wears them down.
>
> **What it does**
> Each point takes 1 from the hero's ability checks. · Works by itself
> At 5 or more: Disadvantage on saving throws against being Frightened. · Works by itself
> It rises when you press +. · Has a button
> It falls by 1 at a long rest. The count moves when this screen hears the rest. · Works by itself
> From 0 to [10]. Your book says: 10.
>
> **Who it touches right now**
> Ann: 3 · checks −3 · **−** **+**
> Cass: 5 · checks −5, Disadvantage on saves against fear · **−** **+**
> Borin, Dov: 0
> Not for: Esme. **Change who**
>
> **If you turn it off**
> Ann's checks go back up by 3, Cass's by 5. The counts are kept and come back if you turn it on again.
>
> **Who knows**
> Everybody at the table sees this rule, every hero's count, and who it is not for. It cannot be secret: it changes numbers on their sheets, and their phones work those numbers out.
> Players are not sent the name of your book or its page.
>
> **Turn it off**

**8. The ritual** (your own; secret)

> **The ritual** · On · Secret · Nothing to count, with a count
> A count only you see.
> 4 of 8. It rises by 1 when you turn the day. **−** **+**
> At 6: "The sky over the city turns green." At 8: "The gate opens."
>
> **Secret.** Nothing of this leaves this computer: not its name, not its count, not that it exists, not that you pressed. It writes no line in the Story.
> It can be secret because it changes no number on anybody's sheet and no player can press it. The app worked that out; it is not a box you tick.
>
> **Show it to the players** · **Turn it off**

On a rule that may not be secret, in place of the last line but one:

> This cannot be secret. It changes numbers on the heroes' sheets.

**9. A second class** (Building a hero; the 2024 rules; a gate)

> **A second class (multiclassing)** · On · Works by itself
> A hero may take levels in more than one class.
>
> **If you turn it off**
> Build offers no second class. The table refuses one that a phone sends anyway: for a new hero, at the forge, and with a level you grant.
> Cass already has two classes (Rogue 3, Warlock 2). She keeps both and can go on in either. She cannot add a third.
> Nobody loses anything.
>
> **Turn it off**

**10. Minions** (Monsters; a common table rule; off)

> **Minions** · Off · Has a button
> A weak foe that falls to any hit and is never hurt by a miss.
> A table rule from other books. It is not in the 2024 rules.
>
> **If you turn it on**
> When you add a foe to a fight you can tick "Minion". A minion has 1 hit point. A save it passes for half damage costs it nothing.
> Its worth in the fight's budget: [a quarter] of the foe's own. Tables differ; this is a guess to set. Only you see this number.
> No foe in the fight now is changed. You tick each one.
>
> **Turn it on**

**11. Instant death** (Dying and healing; the 2024 rules; your table has not used it)

> **Instant death** · Off · Works by itself
> A hero dropped to 0 hit points dies at once if the damage left over is as much as their most hit points.
> The 2024 rules, Playing the Game: Instant Death. The app did not do this before. Your table has played without it, so it is off.
>
> **If you turn it on**
> When you strike a hero down on your screen, the app compares what is left over. Borin (most hit points 44): a blow that leaves 44 or more over kills him. Esme (most 18): 18 or more.
> No number on any sheet changes.
>
> **Turn it on** · **Leave it off and do not offer again**

The older table rule that many tables call "massive damage" (a blow of half the most hit points forces a save) is a separate row, named **System shock**. The 2024 rules use the words "Massive Damage" for instant death itself.

### A change in the middle of a fight

- Numbers that are worked out change at once for everybody. The dry run has shown them.
- Nothing already rolled is rolled again. No hit points are rewritten.
- For initiative and dying, two buttons: **When this fight ends** (the first) and **Now**. A change that waits shows "Waiting for the fight to end" on its row. It comes in when you end the fight, when you roll initiative for the next one, or when you open this page with no fight on.
- The Story gets a line with the round: "The DM turned Flanking on (+2 to hit), round 3." A secret rule writes none.
- **Undo** puts the old state back. What was done meanwhile stays done.
- On a card the app offers you at a moment (a call, a tilt): **Not this time** closes that one card. The rule stays on.

### Sets

- **As the 2024 rules**, **Gritty**, **Heroic**, and **Save this as a set**.
- Taking a set shows one dry run for all of it first: "This changes 6 rules and moves 9 numbers on 4 heroes", with every line. It is one line of history with one Undo.
- **Export** writes a file with the set and your own rules: no counts, no history, nothing of a hero, and no secret rule unless you tick "also the secret ones".
- **Import** names what it does not know ("2 rules in this file are not in this version of the app"), brings every number into its bounds, refuses a rule that carries a bundled rule's id, shows the dry run, and switches nothing until you press.

## 4. Who sees what

### The players' page: "House rules at this table"

Reached from the sheet and from Settings.

> **House rules at this table**
> Rules your DM has shown you: 3.
>
> **Flanking** · +2 to hit. Tick it on your attack when you and an ally stand on opposite sides of a foe.
> **Carrying by steps** · A heavy pack slows you. Over a third of what you can carry: −10 ft.
> **No opportunity attacks.**
>
> **What changed lately**
> Day 14: the DM turned Carrying by steps on.

With none: "Rules your DM has shown you: none." It never says "as written": a rule you keep secret may be at work on your own rolls.

On the sheet, a number a table rule moved names the rule where the sheet names a source today: "Speed 20 ft: Carrying by steps, −10 ft". When the rules change under an open sheet: "The table's rules changed. Load the app again."

### Who may do what

| | The DM | A player |
|---|---|---|
| Switch or adjust a rule | yes | no: the server refuses a player's write to a campaign, as today |
| See a shown rule | all of it | its words, its state, its settings, who it is not for. Not: a setting marked as yours (a minion's worth), your book's file name or page, a tracker's steps that nobody has reached yet |
| See a count | all | every hero's count of a shown tracker. A hero's record is read whole by every seat, today |
| See a secret rule | yes | nothing: no name, no count, no line, no notice that anything was saved |
| Change a count | yes | only a pool that is theirs to spend, as with a class pool. A player can also raise their own pool: that is so for every pool today, and the page says it |
| Write "the DM turned X on" into the Story | yes | no: refused |

### A secret mechanic

**A rule may be secret only if it changes no number on a hero's sheet and no player can press it.** A phone works its hero's numbers out itself from what it was sent; a rule the phone does not have cannot move them. The app works this out from the rule, on your screen and again on the server. Nobody ticks a box for it, and an imported file cannot claim it.

A secret rule's press may: step its count, roll dice on your screen, call a save (the call names the save, never the rule), tilt your own roll. If it would lay something on a hero, the page warns first: "This lays 'Marked' on Ann. Ann will see that name."

How the server keeps it, and fails closed:

- The secret is not in the campaign at all, so a mistake in what the campaign sends cannot leak it.
- What a player is sent of the shown rules is built up from a list of allowed fields, never passed on with parts taken out.
- Every line a rule writes in the Story carries the rule's id, and is checked when it is read against what is shown **now**. A rule you hide later takes its old lines with it.
- The test: with a secret rule on, counted and pressed, everything a player's seat can fetch is searched for its id, its name and its words, and none is found; and no notice at all reaches the seat.

### What the server cannot hold anybody to

Rests, critical hits, death saves and natural 20s are worked out on the player's phone. The server does not check them today and the plan does not make it. So the plan says "the sheet will not offer", not "will be refused", and tells you whose phone has not loaded a change.

## 5. Catching mechanics from your PDFs

### Where the PDFs are

On your own computer, and the app's reader runs there, so nothing has to be sent anywhere. For building this, only the survey is at hand. What it names: items that grow by tier, metals and materials, poisons in bulk, tool and gear variants, expanded environments and extra actions, mutations, cantrips that grow, wealth by level, shops and traders with stock, vehicles and crews, two books of points systems, expertise from a background. Each has a row in section 6.

### What the reader files

Today it files subclasses, monsters, spells and magic items. It gains one kind, "a rule of the table", found by cues that are to be graded on the test set of PDF kinds before any screen trusts them:

- a heading with "variant", "optional", "new rule", "house rule", or a sidebar set apart;
- a named score or pool that the text raises and lowers, and that is no class feature: a **tracker**;
- a table with a die column that follows "roll on", and is no treasure, name or encounter table: a **table**;
- a thing with stages, or a save at the end of each long rest: an **affliction**;
- an action any creature may take: **words with a call**;
- everything else under such a heading: **words**.

A section already filed as something else is not filed twice. Another game's rules (the survey found two) are named as such and not filed.

### What you see

Under the book in the library: **"This book brings 14 rules of its own. None is on."**

> **Flanking** (page 212) · looks like the app's **Flanking**
> Your book: advantage. The app's rule is off, set to +2.
> **It is the app's Flanking** · **Keep as its own rule** · **Not a rule** · **Read it**

1. **It is the app's rule.** Nothing is switched and no number is changed. The app's rule gains your book as a second source, and on the Mechanics page "Your book says: advantage" stands beside "The book says". You take it there, with the dry run, or not at all.
2. **Made into a rule of its own**, with menus and numbers in bounds, never typed code. The reader fills in what it found; you correct it. Made twice, it opens the one you made; a rule that is on is never overwritten.
3. **Kept as words the table runs by hand**, with a tracker when the rule has a count and a clock when it has a deadline. This is the floor: any rule can at least be said on the players' page and counted.
4. **Not a rule**: remembered, so the same book does not ask again.

**Nothing is ever switched on by reading a book.** Every rule a book brings starts off.

A book's words stay on your computer. A rule you make from them and show is sent to your table's phones, as homebrew is today, without the file's name or page. None goes into the app's own files or its tests.

### The tracker: what catches most of what the app cannot run

A named count with what raises and lowers it. Four shapes:

- **a score**: a number that means something at each height (stress, renown, piety, corruption). Each height can have words, and numbers the sheet then counts by itself;
- **points**: a pool that is spent (hero points, luck, food and water, arrows);
- **a clock**: parts that fill (a doom, a heat score, a chase). At the table's level this is the campaign clock the app has;
- **a die** that grows or shrinks (a torch, a quiver).

It can belong to each hero, to the party, to one item (an item that grows by tier is a tier count on the item) or to one foe in a fight (legendary resistances left).

Sanity or honour "as a seventh ability score" is a tracker with words and a tilt you give. The app's six abilities are fixed in the sheet and in the server's checks.

## 6. Every mechanic

**Today**: has, partly, lacks (the catalogue's judgement; for most "lacks" rows it rests on a word search of the code, not on reading every file). **Then**: *as now*; *runs itself* (switched on, the app does it); *press* (somebody presses, the app does the sum); *tracked* (the app keeps the words and the count, the table does the rest); *not planned*. A rule's word is the lowest of its parts. **Where**: the packet, or the work already under way that carries it. The choices are judgement, made row by row, not a measure.

**A. Core rules**

| # | Mechanic | Today | Then | Where |
|---|---|---|---|---|
| A1 | Six abilities, modifiers, proficiency bonus | has | as now | P1 (listed with a lock) |
| A2 | Ability score generation (array, point buy, rolled) | has | as now | P14 |
| A3 | d20 tests with advantage and disadvantage | has | as now | P1 (listed with a lock) |
| A4 | Skill and tool checks, another ability for a skill | has | as now | none |
| A5 | Passive scores | has | as now | none |
| A6 | Group checks, helping | has | as now | P14 |
| A7 | The DM asks every phone for a roll, DC kept back | has | as now | none |
| A8 | Saving throws and DCs | has | as now | P1 (listed with a lock) |
| A9 | Attack rolls, AC, critical hits (dice doubled) | has | as now | P2 |
| A10 | Damage types, resistance, vulnerability, immunity | has | as now | P1 (listed with a lock) |
| A11 | Hit points, temporary hit points, healing | has | as now | P1 (listed with a lock) |
| A12 | Dropping to 0: death saves, dying, stable | has | as now | P2 |
| A13 | Instant death (damage left over equals the maximum) | lacks | runs itself | P2 |
| A14 | Knocking a creature out instead of killing | lacks | press | P7 |
| A15 | Conditions (the fifteen) | has | as now | P6 |
| A16 | Exhaustion, 2024 form (a level takes 2 off d20 tests and 5 feet) | has | as now | P6 |
| A17 | Concentration, and the save to keep it | has | as now | P1 (listed with a lock) |
| A18 | Short and long rests, Hit Dice | has | as now | P2 |
| A19 | Heroic Inspiration | has | as now | P4 |
| A20 | Initiative and turn order, rounds, timers | has | as now | P1 |
| A21 | Surprise (disadvantage on initiative) | lacks | press | P7 |
| A22 | Standard actions: Dash, Disengage, Dodge, Help, Hide, Influence, Magic, Ready, Search, Study, Utilize | partly | tracked | P11 |
| A23 | Ready an action | lacks | tracked | P11 |
| A24 | Bonus actions and reactions, one of each | partly | tracked | P11 |
| A25 | Opportunity attacks | lacks | tracked | P1 |
| A26 | Cover (half, three-quarters, total) | lacks | press | P7 |
| A27 | Grapple and shove through the unarmed strike | partly | press | P7 |
| A28 | Two weapons (Light property, Nick) | partly | press | P11 |
| A29 | Weapon masteries (eight) | partly | press | in flight: every feature live, step 3 |
| A30 | Weapon properties, ranges, loading, ammunition | partly | tracked | P4 |
| A31 | Armour, shields, armour training, don and doff | has | as now | P1 (listed with a lock) |
| A32 | Movement, speed, other speeds (fly, climb, swim, burrow) | partly | not planned | none |
| A33 | Difficult terrain, crawling, squeezing, jumping | lacks | tracked | P5 |
| A34 | Falling damage | lacks | press | P7 |
| A35 | Suffocation, holding breath | lacks | press | P7 |
| A36 | Vision and light: bright, dim, dark; obscured; darkvision, blindsight, tremorsense, truesight | partly | press | P7 |
| A37 | Hiding and finding | has | as now | none |
| A38 | Carrying capacity, push, drag, lift | has | as now | P3 |
| A39 | Coins, buying, selling | has | as now | none |
| A40 | Tools: what each does, its DCs, what it makes | has | as now | none |
| A41 | Crafting, brewing potions, scribing scrolls (days and cost) | has | as now | none |
| A42 | Spellcasting: slots, prepared spells, pact slots, rituals, upcasting, components with a cost | has | as now | P1 (listed with a lock) |
| A43 | Spell effects carried out (damage, save, condition) | partly | press | in flight: the spell maker |
| A44 | Areas of effect | partly | not planned | none |
| A45 | Classes (12), one subclass each, level-up | has | as now | P1 (listed with a lock) |
| A46 | Multiclassing | has | as now | P14 |
| A47 | Species, backgrounds, origin feats, general feats, epic boons | has | as now | P14 |
| A48 | Languages | lacks | runs itself | in flight: every feature live, step 5b |
| A49 | Experience points and levelling by them | partly | press | P14 |
| A50 | Encounter building by XP budget | has | as now | P6 |
| A51 | Stat blocks: multiattack, recharge, legendary actions, traits | has | as now | none |
| A52 | Attunement (three items) | has | as now | P3 |
| A53 | Magic items with charges, consumables, potions | has | as now | none |
| A54 | Identifying a magic item | has | as now | P15 |
| A55 | Spell scrolls: cast from one | partly | press | P15 |
| A56 | Social interaction: attitudes, Influence | has | as now | none |
| A57 | Bloodied (half hit points or less) | partly | runs itself | P13 |
| A58 | Breaking objects, object AC and hit points, damage threshold | lacks | press | P7 |
| A59 | Hazards named in the glossary: burning, dehydration, malnutrition | lacks | press | P7 |
| A60 | Mounted combat | lacks | tracked | P10 |
| A61 | Underwater combat | lacks | press | P7 |
| A62 | Travel pace (fast, normal, slow), roads, vehicles' speed | lacks | press | P12 |
| A63 | Environmental effects (deep water, heat, cold, ice, wind, rain, height) | partly | press | P7 |
| A64 | Traps: trigger, effect, how to spot and disarm | partly | press | P7 |
| A65 | Poisons as goods (four ways in, a save, an effect) | partly | press | P7 |
| A66 | Curses and magical contagions | partly | tracked | designed: LOOT-b, P9 |
| A67 | Fear effects and mental stress (a save, psychic damage or a lasting mark) | lacks | press | P7 |
| A68 | Lifestyle expenses, food, lodging, hirelings, spellcasting for hire | lacks | press | P12 |
| A69 | Mounts and vehicles as goods (land, water, air), their speed and load | lacks | tracked | P10 |
| A70 | Firearms of the base list (two simple black-powder guns) | has | as now | none |
| A71 | Creating a background of one's own | partly | runs itself | designed: BREW-H1 |
| A72 | Random tables to roll on | has | as now | P8 |
| A73 | Treasure, loot, magic item prices and shops | has | as now | none |
| A74 | Calendar, days, moons, festivals | has | as now | none |
| A75 | Simultaneous effects, rounding down, "per day" | has | as now | none |

**B. Optional and variant rules**

| # | Mechanic | Today | Then | Where |
|---|---|---|---|---|
| B1.1 | Flanking (advantage, or a flat +2 in the common house form) | lacks | press | P1 |
| B1.2 | Facing | lacks | not planned | none |
| B1.3 | Diagonal movement counted 5-10-5 | lacks | not planned | none |
| B1.4 | Side initiative (each side rolls once) | lacks | runs itself | P1 |
| B1.5 | Speed factor (weapon and action change the roll, rolled each round) | lacks | tracked | P5 |
| B1.6 | Initiative rolled anew each round; popcorn (the one who acted names the next); cards; fixed scores | lacks | press | P16 |
| B1.7 | Group initiative for like monsters | partly | runs itself | P1 |
| B1.8 | Cleaving through (damage left over carries to the next foe) | lacks | press | P13 |
| B1.9 | Massive damage (a hit of half the maximum forces a save and a shock table) | lacks | press | P2 |
| B1.10 | Lingering injuries (a table on a crit, on 0 hit points, on a bad death save) | lacks | press | P8 |
| B1.11 | Critical hit variants: maximum dice plus a roll, crit tables or decks, exploding dice | lacks | runs itself | P2 |
| B1.12 | Fumbles on a natural 1 (tables, dropped weapons) | lacks | press | P8 |
| B1.13 | Morale (a save or a score; foes flee at a loss or at half strength) | lacks | press | P13 |
| B1.14 | Extra action options: disarm, mark, overrun, tumble through, shove aside, climb onto a bigger creature | lacks | tracked | P11 |
| B1.15 | Hitting cover (a miss by little strikes what stood between) | lacks | not planned | none |
| B1.16 | Ranged attacks into melee at a penalty | lacks | press | P7 |
| B1.17 | Bloodied as a rule switch (foes or heroes gain or lose something at half) | partly | runs itself | P13 |
| B1.18 | Death variants: hidden death saves, death saves that do not reset, exhaustion on dropping to 0, death at a negative total | lacks | runs itself | P2 |
| B1.19 | Armour as damage reduction; wounds and vigour in place of hit points | lacks | not planned | none |
| B1.20 | Minions (one hit point, never hurt by a miss) | lacks | press | P13 |
| B1.21 | Mobs (many attackers, hits read from a table and not rolled) | lacks | press | P13 |
| B1.22 | Potion as a bonus action | partly | runs itself | P15 |
| B1.23 | Action points, luck points, fate dice | lacks | press | P4 |
| B1.24 | Hero points (a pool by level, a d6 on a roll) | lacks | press | P4 |
| B1.25 | Plot points (a player changes the story once) | lacks | tracked | P4 |
| B1.26 | Inspiration variants (a party pool, more than one, given by players) | partly | press | P4 |
| B1.27 | Degrees of success, success at a cost, automatic success by score | lacks | tracked | P5 |
| B1.28 | Proficiency dice in place of the flat bonus | lacks | not planned | none |
| B1.29 | Skill variants: background proficiency, no skills, skills tied to no ability | partly | not planned | none |
| B1.30 | Skill challenge (so many passes before so many fails) | partly | press | P4 |
| B1.31 | Rolling hit points against fixed; maximum at each level | partly | press | P14 |
| B1.32 | A free feat at level 1; feats off; multiclassing off | lacks | runs itself | P14 |
| B1.33 | Levelling by milestone, by session, by XP | partly | press | P14 |
| B1.34 | Starting above level 1, starting gear and gold by level | partly | tracked | P14 |
| B2.1 | Gritty rests (a short rest is a night, a long rest a week) | lacks | tracked | P2 |
| B2.2 | Heroic rests (a short rest is minutes, a long rest an hour) | lacks | tracked | P2 |
| B2.3 | Long rest only in a safe place | lacks | tracked | P2 |
| B2.4 | Slow natural healing (no hit points on a long rest, Hit Dice only) | lacks | runs itself | P2 |
| B2.5 | Healing surges (spend Hit Dice in a fight) | lacks | press | P11 |
| B2.6 | Healer's kit needed to spend Hit Dice | lacks | tracked | P5 |
| B2.7 | Exhaustion, 2014 form (six steps with their own effects) | lacks | runs itself | P6 |
| B2.8 | Hit Dice back: all, half, by rest kind | partly | runs itself | P2 |
| B3.1 | Spell points in place of slots | lacks | runs itself | P15 |
| B3.2 | Wild magic surges for everybody, or in places | partly | press | P8 |
| B3.3 | Strict or loose components; a focus for all | partly | tracked | P15 |
| B3.4 | Scroll mishaps, casting from a scroll off one's list | lacks | press | P15 |
| B3.5 | Potion mixing table | lacks | press | P8 |
| B3.6 | Counterspell and dispel as checks (the 2014 way) | lacks | not planned | none |
| B3.7 | Identify by a short rest, or only by the spell | partly | runs itself | P15 |
| B3.8 | Magic zones: dead magic, wild magic, heightened schools | lacks | tracked | P5 |
| B4.1 | Encumbrance by steps (slowed at a third, more at two thirds) | partly | runs itself | P3 |
| B4.2 | Encumbrance by slots | lacks | not planned | none |
| B4.3 | Wear, breakage, repair of weapons and armour | lacks | tracked | P4 |
| B4.4 | Special materials (silvered, adamantine, cold iron and the like) | partly | runs itself | P6 |
| B4.5 | Ammunition counted shot by shot, half found again | partly | tracked | P4 |
| B4.6 | Firearms beyond the base two: later ages, reload counts, misfire, burst fire, explosives | lacks | tracked | P4 |
| B4.7 | Siege gear (rams, throwers, cannon) | lacks | press | P7 |
| B4.8 | Far-future or alien gear, charges of energy | partly | tracked | P5 |
| B4.9 | Magic item economy: prices, rarity, shops, haggling | has | as now | none |
| B4.10 | Crafting variants: harvested parts, recipes, quality grades, enchanting, sockets, upgrades | partly | tracked | P12 |
| B4.11 | Gathering herbs and brewing by recipe | lacks | press | P12 |
| B4.12 | Cooking and camp meals that give a small boon | lacks | press | P12 |
| B4.13 | Attunement variants (more or fewer slots, by proficiency bonus) | lacks | runs itself | P3 |
| B5.1 | Honor as a seventh score | lacks | tracked | P4 |
| B5.2 | Sanity as a seventh score | lacks | tracked | P4 |
| B5.3 | Madness (short, long, without end; tables) | lacks | press | P8 |
| B5.4 | Stress as a running score that takes from rolls | lacks | press | P4 |
| B5.5 | Fear seeds, dread, a hero's chosen fears | lacks | tracked | P5 |
| B5.6 | Corruption, taint, dark bargains with a price | lacks | tracked | P4 |
| B5.7 | Renown with a faction (a score that opens ranks and perks) | partly | press | P4 |
| B5.8 | Piety with a god (a score that opens gifts) | lacks | press | P4 |
| B5.9 | Reputation with places and people | partly | tracked | P4 |
| B5.10 | Bonds, rivals, contacts, relationship points with named people | partly | tracked | P4 |
| B5.11 | Group patron (the party serves a body that gives perks and jobs) | lacks | tracked | P5 |
| B5.12 | Supernatural gifts: blessings, charms | lacks | runs itself | P5 |
| B5.13 | Epic boons past level 20, and as rewards | partly | press | P14 |
| B5.14 | Marks of prestige: titles, land, medals, favours, training for a new skill or tongue | lacks | tracked | P5 |
| B5.15 | Alignment with teeth (items and effects that ask for it) | partly | tracked | P5 |
| B6.1 | Travel roles and journey rules (guide, scout, forager, lookout; a roll for each leg) | lacks | press | P12 |
| B6.2 | Navigation and getting lost | lacks | press | P12 |
| B6.3 | Foraging, food and water counted, starvation and thirst | lacks | tracked | P12 |
| B6.4 | Weather with effects by table, seasons, climate | partly | press | P7 |
| B6.5 | Hex crawl and point crawl: a map of cells, what is found in each | lacks | not planned | none |
| B6.6 | Dungeon turns, wandering monster checks | partly | press | P12 |
| B6.7 | Light sources counted (torches burn down) | lacks | tracked | P12 |
| B6.8 | Chases (a dash limit, a complication each round) | lacks | press | P8 |
| B6.9 | Complex traps (they act on initiative, have parts to beat) | lacks | press | P13 |
| B6.10 | Hazards as stat-like entries (moulds, slimes, quicksand, webs, lava) | lacks | press | P7 |
| B6.11 | Diseases, 2014 form (named, with stages and saves each day) | lacks | press | P9 |
| B6.12 | Poisons beyond the base list, addiction, antidotes | lacks | press | P9 |
| B6.13 | Planar effects (each plane bends rules) | lacks | tracked | P5 |
| B6.14 | Extreme places: vacuum, deep sea pressure, great heat, thin air | lacks | press | P7 |
| B6.15 | Clocks and fronts (a danger advances in parts) | has | as now | none |
| B6.16 | Mysteries: clues, leads, a board of who knows what | partly | tracked | P5 |
| B6.17 | Heists (a plan, a heat score, complications) | lacks | tracked | P4 |
| B6.18 | Factions at work (turns for factions, assets, wars between them) | partly | tracked | P5 |
| B6.19 | Quests and rewards kept | has | as now | none |
| B7.1 | Downtime kinds: carousing, research, training, work, crime, pit fighting, religious service, gambling, selling a magic item, buying one | lacks | press | P12 |
| B7.2 | Rivals and complications from downtime | lacks | tracked | P5 |
| B7.3 | Bastions (a base with rooms, hirelings and orders every few days) | lacks | tracked | P12 |
| B7.4 | Strongholds, 2014 and third-party (build cost and time, upkeep, followers, perks by class) | lacks | tracked | P12 |
| B7.5 | Running a business (a roll each period for profit) | lacks | press | P12 |
| B7.6 | Hirelings, followers, retainers with loyalty | lacks | tracked | P12 |
| B7.7 | Sidekicks (a simple class for a companion that levels with the party) | lacks | tracked | P10 |
| B7.8 | Trade goods, caravans, cargo prices by place | partly | tracked | P12 |
| B7.9 | Domains and kingdoms (turns, resources, unrest) | lacks | tracked | P4 |
| B7.10 | Mass combat (units with one number, battle rounds) | lacks | tracked | P4 |
| B7.11 | Aging, heirs, long years | lacks | tracked | P5 |
| B8.1 | Ships with stat blocks (hull, helm, sails, weapons, crew, officers' roles) | lacks | tracked | P10 |
| B8.2 | Crew quality and mutiny, voyage hazards | lacks | tracked | P4 |
| B8.3 | Land war machines (action stations, fuel, mishaps) | lacks | tracked | P10 |
| B8.4 | Airships and ships between worlds (their own combat range and air supply) | lacks | tracked | P10 |
| B8.5 | Mounts with their own turn, barding, trained and wild | lacks | tracked | P10 |
| B9.1 | A natural 20 or 1 on a check always passes or fails | lacks | runs itself | P2 |
| B9.2 | Help needs proficiency; help only once | partly | runs itself | P14 |
| B9.3 | Flanking gives +2 and not advantage | lacks | press | P1 |
| B9.4 | Drinking a potion as an action gives the maximum | lacks | runs itself | P15 |
| B9.5 | Bonus-action spell rule loosened or kept strict | lacks | runs itself | P15 |
| B9.6 | Falling damage capped higher, or onto a creature | lacks | press | P7 |
| B9.7 | Rerolling ones on hit points; a floor on healing dice | lacks | tracked | P14 |
| B9.8 | Shared or rolled-in-the-open dice; the DM rolls death saves | partly | runs itself | P14 |
| B9.9 | Short rests limited to so many a day | lacks | runs itself | P2 |
| B9.10 | Resurrection with a price or a ritual of checks | lacks | tracked | P5 |
| B9.11 | Free object interactions widened or narrowed | lacks | tracked | P5 |
| B9.12 | Critical hits by foes are plain hits against low-level heroes | lacks | runs itself | P2 |

**C. Class-like systems**

| # | Mechanic | Today | Then | Where |
|---|---|---|---|---|
| C1 | A pool of uses that comes back on a rest (by level, by proficiency bonus, by a modifier) | partly | press | in flight: every feature live, step 3 |
| C2 | A button with a price, a save, dice, a target and a time | partly | press | in flight: every feature live, step 3 |
| C3 | Points spent on a menu (focus, sorcery, psi, grit, and the like) | partly | press | in flight: every feature live, step 3 |
| C4 | Psionics: a pool of dice or points, talents, disciplines | lacks | press | in flight: own classes |
| C5 | Manoeuvres with a die that is spent and added | lacks | press | in flight: every feature live, step 5b |
| C6 | Runes, tattoos, marks carved on gear, each with a passive and a press | partly | runs itself | in flight: every feature live, step 1 |
| C7 | Pact gifts and invocation menus | has | as now | none |
| C8 | Metamagic and other "change a spell as you cast it" menus | partly | press | in flight: every feature live, step 5b |
| C9 | A companion with its own numbers that grow with the hero | lacks | tracked | P10 |
| C10 | Shape-changing into a beast or another form (new numbers for a while) | partly | tracked | P10 |
| C11 | Summons from spells (a stat block that scales with the slot) | partly | tracked | P10 |
| C12 | Stances and states with a duration (rage and its kin) | partly | press | in flight: every feature live, step 5a |
| C13 | Auras around the hero | partly | tracked | in flight: every feature live, step 5a |
| C14 | Giving something to an ally (a die, temporary hit points, a condition lifted) | partly | press | in flight: every feature live, step 5a |
| C15 | Extra damage on a hit, once a turn, growing by level | has | as now | none |
| C16 | Reactions with a price and a number | partly | press | in flight: every feature live, step 3 |
| C17 | A die or bonus added after the roll is seen | partly | press | in flight: every feature live, step 5b |
| C18 | Changing another feature ("when you use X, also Y") | lacks | runs itself | in flight: every feature live, step 5b |
| C19 | A choice from a list, each with its own rules | partly | runs itself | in flight: every feature live, step 1 |
| C20 | Half-casters, third-casters, own slot tables | partly | runs itself | in flight: own classes |
| C21 | Spells from elsewhere, always prepared, at will, once a day | partly | runs itself | in flight: every feature live, step 1 |
| C22 | Crafting as a class feature (infusions, bombs, gadgets made each day) | lacks | not planned | none |
| C23 | A whole class not in the base twelve | lacks | runs itself | in flight: own classes |
| C24 | Species, lineage, background, feat of one's own | partly | runs itself | designed: BREW-H1 |
| C25 | Feat chains and prerequisites | partly | runs itself | designed: BREW-H1 |
| C26 | A spell of one's own | partly | press | in flight: the spell maker |
| C27 | Class features that differ between 2014 and 2024 | partly | tracked | in flight: the PDF reader |
| C28 | Size change, reach change, extra limbs | partly | tracked | P5 |
| C29 | Senses given by a feature | lacks | runs itself | in flight: every feature live, step 5b |
| C30 | Healing and temporary hit points from a feature | lacks | press | in flight: every feature live, step 3 |
| C31 | Area damage from a feature | lacks | press | in flight: every feature live, step 3 |
| C32 | What happens at 0 hit points (stand back up, strike back) | lacks | press | P11 |
| C33 | Reroll and keep; a low die counts as a number | partly | runs itself | in flight: every feature live, step 1 |

**D. Item systems**

| # | Mechanic | Today | Then | Where |
|---|---|---|---|---|
| D1 | Charges that come back at dawn by a die, and the roll when the last is spent | has | as now | none |
| D2 | Worn items that change numbers (AC, saves, a score set, resistance, immunity) | has | as now | none |
| D3 | A DM's own item with its own rules | has | as now | none |
| D4 | Attunement, with who may attune | has | as now | P3 |
| D5 | Items that cast a spell | partly | press | P15 |
| D6 | Consumables: potions, oils, dusts, one-use trinkets | has | as now | none |
| D7 | Cursed items (cannot be put down, a hidden cost) | partly | tracked | designed: LOOT-b |
| D8 | Sentient items (scores, a will, talk, a clash of wills) | lacks | tracked | P5 |
| D9 | Artifacts (random properties, how to destroy) | lacks | tracked | P5 |
| D10 | Items that grow with the bearer (sleeping, awake, exalted; by level or deed) | lacks | press | P4 |
| D11 | Item sets (more worn pieces, more gifts) | lacks | not planned | none |
| D12 | Magic ammunition, one use each | partly | tracked | P4 |
| D13 | Poisons and oils laid on a weapon for a time | lacks | press | P9 |
| D14 | Magic tattoos, grafts, implants (an item that is part of the body) | partly | runs itself | in flight: the PDF reader |
| D15 | Decks and wild items (draw a card, roll on a big table) | partly | press | P8 |
| D16 | Spellbooks as things (cost to copy, a lost book) | partly | tracked | none |
| D17 | Vehicles and mounts as owned things | lacks | tracked | P10 |
| D18 | Trinkets, art, gems, trade bars | has | as now | none |
| D19 | Selling loot, unnamed things, heaps of a material | partly | runs itself | designed: LOOT-a, designed: LOOT-c |
| D20 | Common magic items with a small trick | partly | tracked | in flight: the PDF reader |
| D21 | Item slots by body place | lacks | not planned | none |
| D22 | Recharge by a deed, not by dawn (a kill, a prayer, sunlight) | lacks | press | P4 |

**E. Monster systems**

| # | Mechanic | Today | Then | Where |
|---|---|---|---|---|
| E1 | A stat block read and fought | has | as now | none |
| E2 | Recharge on a die | has | as now | none |
| E3 | Legendary actions, more in the lair (2024) | has | as now | none |
| E4 | Legendary resistance | has | press | P13 |
| E5 | Lair actions on a fixed count (2014) | partly | press | P13 |
| E6 | Regional effects | partly | tracked | P5 |
| E7 | Mythic actions (a second phase with its own actions) | partly | press | P13 |
| E8 | Villain actions (one each on rounds one, two, three) | lacks | press | P13 |
| E9 | Phases and changes at bloodied | lacks | press | P13 |
| E10 | Minions and mobs | lacks | press | P13 |
| E11 | Swarms (many as one; halved when bloodied; cannot be healed) | partly | tracked | P13 |
| E12 | Monster auras and nearby-ally traits | partly | press | designed: FIGHT-A2 |
| E13 | Spellcasting monsters (2014 slot lists; 2024 uses a day) | partly | tracked | P13 |
| E14 | A failed save lays a condition by itself | has | as now | FIGHT-A1 |
| E15 | Templates laid on a stat block (undead, half-something, elite, weak) | lacks | press | P13 |
| E16 | Scaling a monster to a level or a party | lacks | not planned | none |
| E17 | Making a monster from scratch by a CR table | partly | not planned | none |
| E18 | Morale and tactics lines on a stat block | lacks | tracked | P13 |
| E19 | Harvesting parts from a slain monster | lacks | press | P12 |
| E20 | Lycanthropy, vampirism and other states a hero can catch | lacks | tracked | P9 |
| E21 | Possession, charm and control of a hero | partly | tracked | P5 |
| E22 | Shapechanger foes | lacks | press | P13 |
| E23 | NPC blocks with class-like features | has | as now | none |
| E24 | Monsters as playable species, or as a hero's form | lacks | runs itself | designed: BREW-H1 |
| E25 | Encounter tables by land and level | has | as now | none |
| E26 | Encounter difficulty, 2014 form (four steps, a multiplier by number) | lacks | runs itself | P6 |
| E27 | Damage that halves the maximum, drains a score, ages | lacks | press | P9 |
| E28 | Treasure by CR, a hoard for a lair | has | as now | none |

**F. Setting systems**

| # | Mechanic | Today | Then | Where |
|---|---|---|---|---|
| F1 | Inherited marks or bloodlines that give spells and a die on some checks | partly | runs itself | designed: BREW-H1 |
| F2 | Guilds, houses, colleges as backgrounds with renown and ranks | partly | press | P4 |
| F3 | Gods with piety ladders | lacks | press | P4 |
| F4 | Dark gifts and bargains (a boon with a lasting flaw) | lacks | tracked | P5 |
| F5 | A school year: exams, jobs, clubs, bonds with classmates | lacks | tracked | P4 |
| F6 | Ships between worlds, air running out, gravity rules | lacks | tracked | P4 |
| F7 | Travel between planes, each with its own rule | lacks | tracked | P5 |
| F8 | A doom track for the whole world (it rises, the world changes) | has | as now | none |
| F9 | Survivors or other weak hero kinds for one-night horror | lacks | not planned | none |
| F10 | Firearms and machines as the norm | lacks | tracked | P4 |
| F11 | Psionics as the setting's magic | lacks | press | in flight: own classes |
| F12 | Defiling or costly magic (casting harms the land or the caster) | lacks | tracked | P5 |
| F13 | Sanity, honor, taint as scores | lacks | tracked | P4 |
| F14 | New conditions (dazed, bleeding, staggered, cursed and so on) | lacks | runs itself | P6 |
| F15 | New damage types or new skills | lacks | runs itself | P6 |
| F16 | New tools, games, instruments, vehicles' proficiency | partly | runs itself | designed: BREW-H1 |
| F17 | Calendars, moons, seasons, festivals of a world | has | as now | none |
| F18 | Factions of a world with their standing to each other | has | as now | none |
| F19 | Languages and scripts of a world | lacks | runs itself | in flight: every feature live, step 5b |
| F20 | Coin and prices of a world, trade goods | partly | tracked | P6 |
| F21 | Heritage and culture chosen apart (two picks in place of species) | lacks | runs itself | designed: BREW-H1 |
| F22 | Level 0 starts, or a second class at once | lacks | not planned | none |
| F23 | A published adventure's own rules (a tracker for one thing the whole book long) | partly | tracked | P4 |
| F24 | Safety and session tools (lines, veils, a pause card) | lacks | tracked | P5 |

**G. Added by the review (families the first catalogue lacked)**

| # | Mechanic | Today | Then | Where |
|---|---|---|---|---|
| G1 | Mutations (changes of body a hero gains, good and bad) | lacks | tracked | P4 |
| G2 | Cantrips that grow another way (a cantrip with its own steps by level) | lacks | tracked | P15 |
| G3 | Tool and gear variants (new uses for a tool, gear with a small rule of its own) | partly | tracked | P5 |
| G4 | Expertise given by a background (modern settings) | partly | runs itself | designed: BREW-H1 |
| G5 | Called shots and hit locations | lacks | press | P7 |
| G6 | Duels (one against one, with steps of their own) | lacks | tracked | P5 |
| G7 | Fighting in the air (height, diving, falling when stopped) | lacks | tracked | P5 |
| G8 | Team or combined attacks | lacks | tracked | P5 |
| G9 | The players roll all the dice (a foe's attack becomes a defence roll) | lacks | not planned | none |
| G10 | Ranges as zones (near, far) in place of feet | lacks | tracked | P5 |
| G11 | Taking 10 or taking 20 | lacks | press | P7 |
| G12 | A check for what a hero knows of a monster | partly | tracked | P5 |
| G13 | Reaction rolls and the distance an encounter starts at | lacks | press | P8 |
| G14 | Roll to cast (a check in place of, or beside, a slot) | lacks | press | P15 |
| G15 | Casting at a cost in hit points | lacks | press | P15 |
| G16 | Ley lines and true names | lacks | tracked | P5 |
| G17 | Rituals anybody can do (a chain of checks) | lacks | tracked | P4 |
| G18 | Researching or inventing a spell | lacks | tracked | P12 |
| G19 | Familiars and taming a beast | partly | tracked | P10 |
| G20 | Wishes and their price | lacks | tracked | P5 |
| G21 | Levels past 20 | lacks | not planned | none |
| G22 | Prestige classes (a class with an entry price) | lacks | not planned | none |
| G23 | XP for gold, or by pillar of play | lacks | press | P14 |
| G24 | Training to gain a level (days and gold) | lacks | tracked | P12 |
| G25 | Personality traits that pay out (a flaw played earns a reward) | partly | press | P4 |
| G26 | Games of chance, contests, tournaments | lacks | press | P7 |
| G27 | Puzzles and riddles with hints by check | lacks | tracked | P5 |
| G28 | Solo play with an oracle (a yes-or-no table) | lacks | press | P8 |
| G29 | Organised-play counters (downtime days, treasure points) | lacks | tracked | P4 |
| G30 | Banking, loans, interest | lacks | tracked | P12 |
| G31 | Drink and its levels | lacks | press | P9 |
| G32 | Haunts (a place that acts like a trap with a mind) | lacks | press | P13 |
| G33 | Scars and replaced limbs | lacks | tracked | P9 |

Counts over the 340 rows (counted by a script over the rows): today has 59, partly 97, lacks 184. Then: as now 59, runs itself 49, press 107, tracked 104, not planned 21.

| Family | has | partly | lacks | as now | runs itself | press | tracked | not planned |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 39 | 18 | 18 | 39 | 4 | 21 | 9 | 2 |
| B | 3 | 30 | 92 | 3 | 23 | 42 | 48 | 9 |
| C | 2 | 21 | 10 | 2 | 10 | 14 | 6 | 1 |
| D | 6 | 8 | 8 | 6 | 2 | 5 | 7 | 2 |
| E | 6 | 10 | 12 | 6 | 3 | 11 | 6 | 2 |
| F | 3 | 5 | 16 | 3 | 6 | 3 | 10 | 2 |
| G | 0 | 5 | 28 | 0 | 1 | 11 | 18 | 3 |

## 7. The packets, in order

**Sizes**, as `docs/DESIGN-NOT-YETS.md` has them: *small* is one hand and a day or so; *middle* is one hand and several files; *large* is more than one step or more than one hand. **(H)** marks a file with a hard rule. Every new file under `app/` goes in the shell list of `app/sw.js`, and the preload hints of `app/index.html` follow the import graph. Every new test is shown failing first. Test texts are invented; no book's words go into a test. "Rows" is how many rows of section 6 that the app does not fully have today land in the packet.

**Names.** On screen the word is Mechanics. In code it is `tableRules`, because `rules` and `mechanics` both mean something else there already (`entry.rules` is a record's effects; `spell-mechanics.json` is the spell work's file; `"mechanic"` is a word the PDF classifier uses).

**The order for `app/core/derive.js` (H).** Three pieces of work edit it: own species (BREW-H1), step 1 of "every feature live", and P3 below. They join in that order. P0, P1 and P2 do not touch it and can start now.

**The order follows your pile** after the base is laid: materials and conditions (P6), poisons (P7, P9) and vehicles (P10) come before the monster's side and the magic variants.

### P0. The server's guard, alone · middle · rows: 0 · waits for nothing

Before the app writes a single rule, the server learns what a player may be sent of one.
- **Does:** what a player is sent of a campaign's rules is built from a list of allowed fields. Two new kinds of record: the DM's own (no player is sent it or told of it) and the counts (a player is sent the counts of shown rules only). The new Story lines can be written by the DM alone and are checked at reading against what is shown now. A table rule that reaches a score, a DC or the most hit points is refused when a campaign is saved.
- **Files:** `tools/table.py` **(H)**, `serve.py` **(H)**; new `tests/test_tablerules_secret.py`.
- **Tests:** everything a seat can fetch is searched for a secret rule's id, name and words; a field planted in a campaign with an unknown key is not sent; a broken one sends nothing; a player's "the DM turned X on" is refused; a rule hidden later takes its old lines with it; no notice reaches a seat when the DM's own record is saved.
- **Built.** Nothing of it is open. The words in `tests/test_tablerules_secret.py` are searched for in every kind a seat can fetch.

### P1. The registry and both pages · large (three hands: core, screens, fight) · rows: 5 · waits for P0

The page exists and four rules can be switched, none of which enters the sheet's sums.
- **Does:** the bundled records (the base with locks, and every rule of section 6 that has a packet, as rows that say how far they go); the Mechanics page with the dry run for heroes; the players' page; sets, export, import; history and Undo; a change that waits for the fight's end; the stamp that tells you whose phone is behind. Four switches: **Flanking** (a tick on the attack card), **Opportunity attacks** (said on the players' page), **Each side rolls initiative once**, **Who wins a tie**.
- **Files:** new `app/data/table-rules.json`, `app/core/tablerules.js`, `app/modes/dm/mechanics.js` with its styles, `app/modes/sheet/houserules.js`. Changed: `app/core/campaign.js`, `store.js`, `events.js`, `app/app.js` (the rules load with homebrew before the app is ready; the hit-point check waits for them), `app/modes/dm/runner.js`, `app/core/fight.js`, the roll card (`app/modes/sheet/rollmode.js`, `extras.js`), `app/sw.js`, `app/index.html`, `CHANGELOG.md`.
- **Tests:** with no rules, every test hero's sheet is the same as before, number for number; the screen's "what a player has" equals the server's; "may be secret" gives the same answer on both sides for the same rules; import refuses a bundled id, names what it does not know, switches nothing; a waiting change comes in when the fight ends, when the next begins, and when the page opens; in a browser: the dry run stands before the press, a closed row has no switch, the page at 360 px wide, and opening a row with eight heroes takes under 150 ms (the bar is set now, from an estimate; see section 10).
- **Built**, on the DM's screen and the players'. Changed from the plan after two reviews:
  - Some rules that change nothing on a sheet say so in words of their own ("The chances beside checks and saves do").
  - With a table open the page counts the heroes of the seats and of the fight, and names the heroes it does not count.
  - A secret rule in a file comes in secret, or it is refused and the plan says why.
- **Open:** tried in a browser only, not on a real phone at a real table. Whose phone is behind is known only after that phone has rolled or rested. The page's part "From your books" has nothing in it before P5.

### P2. The hard-wired rules, one at a time · middle (four hand-ins) · rows: 12 · waits for P1

- **Does:** **Rests** (hit points back, Hit Dice back, exhaustion eased, short rests a day, the length as words, "a safe place" as words); **Critical hits** (three ways; a foe's critical hit is a plain hit against low-level heroes); **Dying** (instant death, the number to beat, exhaustion on dropping to 0, failures that stay, System shock as a call you are offered); **Natural 20 and 1** on checks and saves.
- **Files:** `app/core/engine.js`, `dice.js`, `checks.js`, `fight.js`, `heroacts.js`, `app/modes/dm/runner.js`, the sheet's rest panel.
- **Tests:** each rule, on and off, changes what its dry run said and nothing else; every measure of the simulator is the same whatever the table's rules; a campaign from before has instant death off and is offered it once; a third short rest is not offered.
- **Built**, all of them. Two things are other than planned: Instant death cannot be secret, because the players' Damage button plays it, and the sixth level of exhaustion for dropping to 0 is said and counted as death.
- **Open:** the screen for playing Combat alone rolls initiative as before. Initiative, concentration by hand and haggling do not know the natural 20 and 1. A total typed from real dice has no face. What a failed System shock does is said by the DM. The switches that say so wait for the packet they name. The server holds nobody to a rest, a critical hit or a death save (section 9).

### P3. The layer in the sheet's sums · middle · rows: 2 · waits for P1, then own species, then step 1 of "every feature live"

- **Does:** a table rule's effects count on a sheet and are named there; **Carrying by steps**; **Attunement**; the line "Opportunity Attack" under Reactions follows its switch.
- **Files:** `app/core/derive.js` **(H)**, `rules2024.js`, `items.js`, `tablerules.js`, the sheet's "why".
- **Tests:** off after on gives the first sheet back, number for number; a hasted, loaded hero is slowed before the doubling; a hero held at Speed 0 stays there; a feature that raises attunement outlives a lower table number; a rule that names the most hit points never reaches the sums.
- **Built.** Other than planned: the line "Opportunity Attack" fell away, for the app draws no such line. "Heavily slowed" can also mean Disadvantage on Strength, Dexterity and Constitution, with a switch of its own. The family "Magic items" came with it, with the 52 rows found in the library (M-01 to M-52); of those M-31 is built, "The party chest has a limit".
- **Open:** a limit of attunement by proficiency bonus (the other half of B4.13). Counts came with P4. The limit of the chest is held on a player's screen, and the server does not check it.
- **Mended after two reviews:** what a rule would move is said in words and not in names of the code; all that move alike are one line, and attacks come before single skills.

### P4. Trackers · large · rows: 35 · waits for P3

- **Does:** the tracker and its form; counts on a hero, the party, an item, a foe's row; heights with words and numbers; pools a player spends; clocks tied to the campaign's clocks; a rest clears only the pools that come back on a rest.
- **Files:** new `app/core/trackers.js`; `tablerules.js`, `app/modes/dm/mechanics.js`, the sheet (a part "Counts"), `runner.js`, `app/core/engine.js` (the long rest), `items.js`.
- **Tests:** a count stays in bounds; a height's numbers count only from that height; a pool whose rule was off overnight is still spent; a count falls when the DM's screen hears the rest; pressing a secret count sends no notice; an item's tier moves its numbers; the simulator's measures are unchanged by the new long rest.
- **Built:** the form ("Make a count") for a count on each hero or the whole table, a thing in a pack that grows, and points a player spends; plus and minus on Mechanics and on the Screen under Campaign; what is reached on Now, Hero, in the encounter room, on the fight's rows, in the party, in House rules, in Find and in the Story; on the Screen, that a thing can become more because its bearer has the level; the marks of a worn thing, also where a trade or the party chest shows it; the fall at a long rest or with a new day; "Wear and repair"; "Action, luck and fate points"; renown, growing items and "once in a level" as forms that are ready to be made from. A height that is not reached is sent to no player.
- **Other than planned:** a player's points stand beside the class's own pools and not among them, so that no feature of a class meets them by name. The rows that only bring a form have no switch: what is made from them has one. A phone is sent by how much a count falls, so that it can say so.
- **How a count falls:** a night of the whole table is told by who rests, not by the day: everybody who rests until somebody rests again is one night, and two days further on it is another in any case. So two nights on which two different halves of the party sleep, one day apart, count as one. A count pays only for what came after its fall was set, also when it is removed, stopped or hidden and comes back. A new day moves no hero of another campaign.
- **Mended after two reviews:** a secret count that is shown reaches a slow phone (the server says so when the rule has left the DM's own record, and of two reads of a campaign the later one counts); Undo of "Made" asks when something was counted, and can be taken back; a half-filled form is kept; no more marks of wear count than the table has; a player can write a long rest for their own hero only.
- **Open:** counts on a foe's row (P13); a clock's shape and a tie to the campaign's clocks; a skill challenge as one card with its own end (P5); firearms and special ammunition (P10); once a day by a deed; mutations; a list with a count (M-30). The rows whose rule would roll or act by itself (B5.9, B6.17, B7.9 and their like) are counted by hand and say so. The server checks no limit of marks. The fall is worked out by a screen of the DM: with none open it waits until one is. A rule that is made and left off is sent to the phones with its name, though no page of a player shows it: whether it should be is not decided. Tried in one browser only, on no real phone.

### P5. Rules as words, and catching them from books · large · rows: 36 · waits for P1, the PDF reader under way, and the "workshop" of "every feature live"

- **Does:** a form for a rule of your own; the reader's new kind; "This book brings 14 rules"; the four roads of section 5.
- **Files:** `app/homebrew/reader.js`, `mapping.js`, new `app/homebrew/rules-found.js`, `homebrew-ui.js`, `tablerules.js`, `app/modes/dm/mechanics.js`.
- **Tests:** invented pages for each cue; a subclass is not also a rule; another game's page is named and not filed; "it is the app's rule" changes no switch and no number; made twice opens the first; a graded run over the test set of PDF kinds, outside the repository, where each false "this is a rule" is counted and a cue that fails is taken out.

- **Built:** the form ("Write a rule"); all 44 rows that waited for it, 37 as words that are ready to be changed, five as counts, and two that are played: "Better and worse passes" and "Hard ground" with the length of a leap; the reader's kind `rule` (`tools/pdf_rules.py`); the part "From your books" with the roads of section 5 (`app/core/bookrules.js`, `app/modes/dm/rules-found.js`).
- **Other than planned:** it stands on the page Mechanics and not in the library. What was said of a book's rule is in the DM's own record, by book, page and title, so it holds for one campaign and outlives a second reading. "Read it" is no button, for the text stands there. The app does not say what your book's settings are: it shows the book's words on the app's rule, and the DM sets it.
- **How well a title is recognised:** over the 102 different titles found in 38 books, 19 were matched to a rule of the app, read by eye: most are right and three or four are loose. A looser way matched 33, about a third of them wrong, and was dropped: a wrong guess costs more than none.
- **Open:** a rule of a book with a die table, an affliction or a call is kept as words until P8 and P9. A skill challenge as one card. Tried in one browser only.

### P6. Lists that are closed today · middle · rows: 6 · waits for P3

Conditions of the table's own; damage words such as "silvered" (the metals and materials of your books); the older six-step exhaustion; the older encounter difficulty; coin names.
- **Files:** `app/core/conditions.js`, `engine.js`, `rules2024.js`, `derive.js` **(H)**, `fight.js`, `tools/giving.py`.
- **Tests:** every place that lists the conditions lists the new one; the server's bounded effect knows it too.

### P7. The DM's presses · middle · rows: 23 · waits for P1; the half with dice waits for the press card of "every feature live"

A tick that tilts one roll for a named reason (flanked, behind cover, surprised, underwater, dim light, a called shot); a press that rolls a rule's dice and lands them (falling, a hazard, a trap, a poison bought as goods, an object's hit points).
- **Files:** `app/modes/dm/callit.js`, `fightdesk.js`, `runner.js`, `app/core/fight.js`, `weather.js`.
- **Tests:** a tilt counts once and is gone; cover is one laid effect, never two; a secret rule's press writes nothing a seat can read.
- **Built:** all 26 rules. 94 dangers and moves in the app's own words with a form for the DM's own (`app/data/dangers.json`, `app/core/dangers.js`, `app/modes/dm/dangers.js`), the marks on a line of the fight (`app/modes/dm/marks.js`), the ticks on one attack (`TICKS` in `app/core/fight.js`), taking 10 or 20 beside the odds of a check, and a bonus to some saves alone in an effect of the DM's own (`tools/giving.py`).
- **Other than planned:** `weather.js` was not changed: heat, cold and wind are dangers the DM presses, and today's weather does not press them. What a danger leaves on a hero stands on their sheet by its name, also when the rule is a secret, for the sheet has to count it. The box says so.
- **Open:** a hero's spell attack has no ticks. Two ticks that both take from a foe's attack show the bonus and not the odds. A foe has no Exhaustion. A thing that is broken is counted on one screen only.

### P8. Tables that do something · middle · rows: 9 · waits for P4 and step 1 of "every feature live"

A table rolled at a moment (a critical hit, a natural 1, dropping to 0, a cast). You see the row and press; nothing is laid by itself.
- **Files:** `app/data/rule-tables.json`, `app/core/ruletables.js`, `app/modes/dm/ruletables.js`, `runner.js`, `fightdesk.js`, `mechanics.js`.
- **Built:** 20 tables in the app's own words for 12 rules; the box "Tables" beside every tab of the Screen; the offer in a fight at a natural 1, a critical hit, 0 hit points and a cast; what a line does as a button under it, an effect or damage; tables of the DM's own, written on Mechanics and sent to no player; a pile that remembers what was drawn, with cards that can come upside down (M-49).
- **Open:** a hit that a player takes with the button on their own sheet, and a natural 1 rolled with real dice, are not heard; a rolled line may lie to anybody by a press, and what it costs (the small powers) the DM takes off. The pile of encounters (M-50) went to P13, a gear bonus rolled anew (M-23) to P11.

### P9. Afflictions · middle · rows: 8 · waits for P4, P8 and LOOT-b

A lasting thing with stages and a save at each rest or day: lasting poisons, diseases, a weapon's coating, a bite that changes the hero.
- **Files:** `app/core/trackers.js`, `strikes.js`, `tools/giving.py`.
- **Test:** a stage that lowers the most hit points is an effect that is laid, and the server books it.
- **Built early, of E27:** "Give an effect" can lower the most hit points. Bites of one name add up, a long rest gives the maximum back unless the DM says that it lasts, and it stays at 1 or more. What it could not take for that does not come back either. **Open of E27:** reading the amount out of a stat block.
- **Built:** ten rules, with 29 things in the app's own words and a form for the DM's own (`app/data/afflictions.json`, `app/core/afflictions.js`, `app/modes/dm/afflictions.js`). A thing has steps from mild to bad. When a new day or a long rest asks for a save, it stands under "Waiting for you"; the DM presses how it went, and the step is an effect on the hero's sheet that the server books. A step can be known to the DM alone.
- **Other than planned:** neither `trackers.js` nor `tools/giving.py` was changed: a step is one of the DM's own effects. It did not wait for LOOT-b: a curse here is on a hero, and that of an item stays in its words. A weakened score is Disadvantage on what is done with it, for no rule of a table reaches a score. Years are words.
- **Open:** a foe cannot have one. The app does not hear a potion drunk on a sheet, nor a natural bite: the DM gives it. The answer to a save that was called is read by the DM and pressed. More damage from a coated weapon counts for every weapon of that hero while it lasts. Tried in one browser only.

### P10. Creatures and vehicles tied to a hero · large · rows: 12 · waits for own classes

A kept card (a stat block you set) tied to a hero or the party: a companion, a mount, a hireling in a fight, a ship or a wagon with its crew as counts. The app keeps it and puts it in a fight. It does not grow it with the hero.

### P11. Turn and hit moments · middle · rows: 7 · waits for FIGHT-A1, FIGHT-C2 and the press card

At a turn's start or end: damage, a save again, a held Ready, a second swing with a Light weapon, Hit Dice spent in a fight.
- **Files:** `app/core/fight.js`, `heroacts.js`, `app/modes/dm/runner.js`, `fightdesk.js`.

### P12. Days that cost and days that pay · large · rows: 20 · waits for P4 and LOOT-c

At the day's turn: a lifestyle's cost, food and water, pace, a torch's hours, wandering checks, hirelings' pay, downtime, a business, a base's turn.
- **Files:** `app/core/strikes.js`, `calendar.js`, `crafting.js`, `app/modes/dm/days.js`, `deck.js`.
- **Test:** a day turned and turned back costs once.

### P13. The monster's side · large · rows: 19 · waits for P4 and FIGHT-A2

Minions, mobs, morale, legendary resistances as a count, a lair's turn, a villain's three rounds, a second phase, a template on a stat block. It gives the fight one door through which every place reads a foe's effects, and with it **foes join the dry run**.
- **Files:** `app/core/laid.js` and the places that read a row's effects (the break report counted 22), `fight.js`, `combatant.js`, `rules2024.js`, `app/modes/dm/runner.js`, `fightdesk.js`.
- **Test:** with no rule on, all those places give the numbers they give today.

### P14. Building a hero · middle · rows: 10 · waits for own species (it owns Build now)

Gates the server reads: feats, a second class, a free feat at level 1, ways to make scores. Hit points on a new level. XP.
- **Files:** `tools/table.py` **(H)**, `app/modes/build/build.js`, `app/core/levelup.js`.
- **Tests:** a phone that sends what a gate closes is refused for a new hero, at the forge and under a grant; a hero who already has it keeps it.

### P15. Magic and potions, the variants · middle · rows: 12 · waits for own classes, the spell maker and P8

Spell points, casting from a scroll and its mishap, a potion's cost in actions, roll to cast, a cost in hit points, how a thing is identified.

### P16. Initiative rolled anew each round · middle · rows: 1 · waits for P1 and decision 16

It asks every phone every round, Back across a round must give the old order back, and "until your next turn" can last from almost nothing to two rounds.

### Already under way or designed: not redone here (44 rows)

| Work | What it carries |
|---|---|
| "Every feature live", steps 1, 3, 5a, 5b | pools, the press card, points on a menu, reactions with a price, choices, amending a feature, senses, languages, giving to an ally |
| Own classes; own species and backgrounds (BREW-H1, BREW-H2) | a whole class, own slot tables, psionics, a species or feat of one's own, expertise from a background |
| The spell maker | a spell of one's own; spell effects carried out |
| The PDF reader | tattoos and grafts, common items with a trick, 2014 against 2024 features; P5 builds on it |
| `docs/DESIGN-NOT-YETS.md` | LOOT-a, LOOT-b (curses), LOOT-c, FIGHT-A1, FIGHT-A2 |
| Balance all | no row. Its measures do not move: every hard-wired rule defaults to the book |
| The checks (`CHANGELOG.md`, Unreleased) | in the tree; P2's naturals and P7's presses build on them |

## 8. Decisions that are yours

Each has a default the work goes by until you say otherwise.

| | Question | Default |
|---:|---|---|
| 1 | **Which switches come first?** | Flanking, opportunity attacks, side initiative, ties (P1). Rests, critical hits, dying, naturals (P2). Carrying by steps, attunement (P3). |
| 2 | **Instant death** is in the 2024 rules and the app never did it. | A campaign you already play stays without it and is offered it once. A new campaign starts with it on. |
| 3 | **What does Flanking give when first switched on?** | +2 to hit. Advantage is one press away. |
| 4 | **May concentration, exhaustion or death saves be switched off whole?** | No: changed, not removed. |
| 5 | **May a rule be for some heroes only?** | Yes for effects and trackers; no for a variant of a core rule. Who it is not for is seen by the table. |
| 6 | **A rule changed in a fight: now, or when the fight ends?** | Asked each time. "When this fight ends" for initiative and dying; "now" for the rest. |
| 7 | **Do players see rules that are off?** | Only book rules you switched off. Not the long list of variants nobody uses. |
| 8 | **May a secret rule change a hero's numbers?** | No. The app works out which rules may be secret. A hidden curse goes by LOOT-b. |
| 9 | **A rule made from your book and shown** sends its words to your table's phones. | Allowed, as homebrew is today. Never the file's name or page. |
| 10 | **Which sets ship?** | "As the 2024 rules", "Gritty", "Heroic". |
| 11 | **A count that only its own player sees.** It needs a new door in the server. | Not built. A count is seen by the table, or by you alone. |
| 12 | **Your PDFs.** The reader's cues for rules have to be tried on them, on your computer. | Asked of you when P5 is built. Nothing leaves your computer but the counts you choose to pass on. |
| 13 | **Effects of the same name.** | No switch. The app goes on as it does. |
| 14 | **A phone that still plays the old rule.** | It is told to load the app again, and you see whose it is. It is not locked out. |
| 15 | **Three pieces of work edit the sheet's sums.** | Own species, then "every feature live" step 1, then P3. |
| 16 | **Initiative each round:** does "until your next turn" then last as long as it falls? | Not decided. P16 waits for it. |

## 9. What stays impossible

- **Anything that needs squares.** Facing, diagonals, areas by shape, a hex map. Since 3.30 the app can know where creatures stand along one line, when the DM turns the stage on (`docs/ACTION-PLAN-ARENA.md`): feet between people, and who trades blows with whom. Flanking, Half Cover and strikes in passing come from there too. With the stage off they are a tick a person sets.
- **Anything that needs a judge.** Plot points, mysteries, heists, alignment. A count and words.
- **Another game underneath.** Armour that takes damage off, wounds in place of hit points, a proficiency die, skills with no ability, a seventh ability score that the sheet counts, the players rolling all the dice, levels past 20.
- **A table rule that changes a score, a spell save DC or the most hit points.** Section 2 says why.
- **A secret that moves a number on a player's own sheet.**
- **A count that only its own player sees** (decision 11).
- **The server holding a phone to a rest, a critical hit or a death save.** The app tells you whose phone is behind; it stops nobody.
- **"Not this once" for a rule that works by itself.** A number that is worked out on every read has no "next time".
- **Foes in the dry run** before P13.
- **What was already rolled.** A rule switched on does not reach back, and one switched off does not give back.
- **Growing a companion with its hero.**
- **Reading a rule out of a book and running it unasked.** A wrong rule that runs by itself is worse than one that waits.
- **A book's words in the app's own files.**
- **Saying that a house rule is balanced.** The simulator measures the book's rules.

## 10. What nobody measured

- Nothing was built or run. The dry run, the player's view and the layer are designs.
- The one timing is the break report's: one `derive` of a level 10 hero took 0.78 to 1.20 ms in node 22 on the build host. The 150 ms bar for the page is an estimate from it. A phone is slower by a factor nobody measured.
- The reviews' counts of 22 places that read a foe's effects and 33 files that call `derive` were not counted again.
- How a seat can report which rules it has loaded was not read in `serve.py`. That each roll and rest line can carry the stamp is sure, because the screen writes those lines.
- "Lacks" in section 6 rests on a word search for most rows; family G wholly so.
- "Then" in section 6 is a judgement for each row.
- Whether these are the rules your table wants, and how the page reads on a real phone on a real evening.
- Your PDFs were not seen.
