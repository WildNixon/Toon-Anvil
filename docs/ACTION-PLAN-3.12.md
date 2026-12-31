# Action plan: a talk that matters

Written 2026-12-25, against 3.9.0 (`1bda952`). It starts from your two documents, the social plan
and the wiring page, and from your four decisions: it ships as 3.12, players see Interest only where
you tick it, the 2024 rules, and no Composure. Where your two documents differ, this follows the
wiring page. **Built and released as 3.12.0.** Still open: two real talks at a real table. It came after 3.10 (casting) and 3.11 (the forge).

*Looked over again on 2026-12-25 against 3.11.0 (`b4a1865`), before the start. The rules, the target and
your decisions are as they were. New: what a hero's own magic does to a roll (end of section 1), two
rows in section 6 and four in section 7. Those four were not in what you were first shown. Later the same day:
players see it when a faction's standing moves, so section 2 says so and the faction's row in section 7 has changed.*

## 1. What a social scene is

Most talk at a table needs no rules, and this changes nothing about it. A social scene is for the
talk where something hangs on the answer: will the captain open the gate, will the witness speak. It
is on the Stage, under the fight, and you start one when you want one.

Two small clocks carry it. **Interest** (0 to 5) is how far they are willing to go. **Patience** (0
to 5) is how much longer they will listen. The person has **objections**: one said aloud when the
talk opens, and at least one they keep back. They have something that moves them, and something that
puts them off.

A turn is what a player already does. They speak. Then they pick one of six ways (Appeal, Bargain,
Threaten, Deceive, Present evidence, Probe) and one of three manners (Guarded, Sincere, Pressing),
and roll the skill. The DC is the 2024 rule: 15, or the person's Intelligence if that is higher.
Five sentences are all the rest:

1. While what they said stands unanswered, everything is 2 harder.
2. Beat it by 5 and you have answered it; then they say the next thing.
3. Fail badly and out comes something they were holding back. If there was nothing, you lose ground.
4. What you found out is worth 5. What you stumble on is worth 2.
5. Push hard only where you know it matters.

What the party has done counts. A secret they learned, a promise they kept, a handout or a fight
they won can be played as a **token**. One that fits an objection answers it with no roll and brings
them a step nearer, but never the last step: somebody still has to ask. The talk
ends when Patience is gone, when Interest is full, or when the party stops. Interest then says what
they get, in six steps from "a no that costs you" to "yes, and more".

What lies on a hero counts as it does on the sheet since 3.7.0: Guidance adds its d4, *Enhance Ability* gives
Advantage, a Frightened or Poisoned hero has Disadvantage. A Bardic Inspiration die is offered after the
throw. What lies on the *person* you tick yourself: "Charmed by Ann" is Advantage for Ann, and after *Charm
Person* they count as Friendly to her.

## 2. What each side sees

| | You, on the Stage | A player, on the phone |
|---|---|---|
| Before | Pick who it is, one of six kinds of person, and what they object to. All of it can be left as it comes | Nothing. Not even that it is there |
| During | Both clocks, every objection, the DC of each way and what a failure would cost, before the roll counts. How they feel, in words: "a little suspicious, afraid". One line on how they react, and three things they might do | Who it is, how much patience is left (plenty, wearing thin, last chance), what was said aloud, what the party found out, six ways, three manners, their own tokens |
| Only if you tick it | | Interest, for that scene |
| Never | | Feelings, Suspicion, the DC, objections not said, how many are left, what would move them until the party finds it, your notes |
| After | What it changes, each with a tick you can take off | That the talk is over, how the person regards them now if they know who it is, the rumour, and the new standing with a faction they know of, each if you left its tick on |

**You always have the last word.** A roll from a phone waits until you press. You can change the
number, skip the roll, move a clock, answer an objection by hand, take the last turn back, or end it
at any step. All of it works with no phones, no network and no AI model. If you run a model on your
own computer, it can say the one line another way. The line is built from a person's secrets, so it
can never go to a paid service.

## 3. Does it play well

The target was written first and has not been touched. All five parts of it are met, worked out
exactly and not sampled.

| Win % at level 1 (a yes is Interest 4 or 5) | A party with a good talker | A party without |
|---|---|---|
| Just talks | 46 | 26 |
| Holds one token that fits | 67 | 45 |
| Holds two that fit | 82 | 62 |
| Finds out first, then asks | 53 | 36 |
| Always pushes | 29 | 18 |

A scene is about three rolls. A draft of the engine, played 20,000 times for each case for this
plan, came within a point of these numbers, and the six kinds of person all came within two points
of each other: they differ in what moves them and how they answer, not in how hard they are.
**Nobody has played it at a table yet.**

Two things a second reading found, and what was done:

- **Two tokens that fit were a sure yes with no roll**, for anybody, against anybody. Now a token
  takes Interest no further than 3. The table's other numbers did not change.
- **Lying is best done Guarded, nearly always.** With Deception +5 it wins 46 in 100, and 37 when
  Sincere. So for a careful liar Suspicion is mainly the price of a lie that comes out. Your plan
  gives Guarded that shield, so it stays; see section 7.

## 4. The order of the work

Your eight steps are kept, and the first is done. Three builders share the rest. Each step has a
check that somebody other than its builder wrote.

| # | Step | Passes when |
|---|---|---|
| 1 | The rules and the target | **Done.** The target is in the repo, unedited since |
| 2 | The engine | The same seed and the same words give the same scene twice. With every extra off, one roll decides at the 2024 DC: a +5 wins 55 in 100 |
| 3 | Six kinds of person, eight answers, the one line | Every state a scene can reach has an answer to give and a line to say |
| 4 | Tokens, and one prepared thing for each player a session | A token that fits answers its objection with no roll. A lie shown up raises Suspicion by 2 |
| 5 | The simulator | 10,000 scenes for each case land within 2 points of the table above, with the engine that ships |
| 6 | Your panel | A browser plays a whole scene. No feeling is shown as a number |
| 7 | The phone, and what it is not sent | The raw answers of the server hold no feeling, no Suspicion and no unsaid objection, on any route. A leak put in on purpose is caught |
| 8 | The end, and the release | The person's regard moves by at most 1, a faction tied to them by 1, and one rumour line opens a thread. **Two real scenes are played, one prepared and one made up on the spot** |

The last check needs you or your table. It is the only one no program can do.

## 5. What is left out, and why

- **Composure.** Your decision. It answers the same question as Patience.
- **More than three people at once.** With two or three, one speaks and has the clocks; the others
  only react. The numbers for a real council were not worked out.
- **The argument solver from the paper.** With one objection standing at a time it comes to "it
  stands until it is answered", so that is what is built.
- **The Hostile person's token against the party** when a Sincere try fails. It made hard people
  harder and was never felt otherwise.
- **Voice logging, tokens read out of notes by a model, and gossip spreading through a town.** As
  your plan had it. One rumour line is written, which you may change or leave.

## 6. What could go wrong

| Risk | What stands against it |
|---|---|
| Dice push out the talking | The phone asks what they say first. The roll can be skipped. The app's one line tells you how they react, never what they decide |
| Too much to handle in the middle of play | A scene starts with one person and one press. Everything else has a default |
| A secret reaches a phone | The server sends a fixed list of fields and drops all others, as it does for people since 3.7.0 |
| Two of your windows, or an answer lost on the way | Every press has a mark that is saved with it. Pressed again, it is seen and not done twice |
| A talk fills a phone in the middle of a fight | It stands under "Your turn", "You are next" and "Reaction!", as one line until it is opened |
| **A Hostile person nearly always says no at level 1** (18 in 100, 6 without a good talker) | That is the 2024 Disadvantage. The panel says so before you open the scene. Patience 4 or Interest 3 makes it fairer |
| **From about level 9 a DC of 15 is no contest** for a good talker | As in the book. Turn Patience or Interest down, or give a higher DC |
| More objections look harder and are not | The panel says it: patience and interest are what make somebody hard |

## 7. What needs deciding

Built as the first column says unless you say otherwise. None of these holds up the start.

| As planned | Your other choice | Why it matters |
|---|---|---|
| **One Help a scene** | No limit | With Help on every roll a good talker wins 79 to 89 in 100, and the numbers above stop being true |
| A person's Suspicion stays with them after the scene | It fades | Two points of it take a good talker from 46 to 32 |
| DC from Intelligence, with a "flat 15" tick for each scene | Always 15 | A very clever person is harder to persuade, which some find odd |
| A yes lifts a tied faction by 1, a no that costs lowers it by 1 | Never, or only when you say | You see it with a tick before it happens. Players see a known faction's standing move. So when they don't know who the person is, or that the two are tied, the tick starts off |
| **A token never gives the yes by itself** | It always adds a step | Then two that fit win every talk with no roll, a Hostile person's too |
| **Only kept promises are tokens, not open ones.** The wiring page says "Open promises" | Open ones too | An open promise is what the party still owes. As a token it would pay for making promises and not for keeping them. The list is made in one place, `handOf()` |
| A failed lie told Guarded adds no Suspicion, as in your plan | It adds 1 | Guarded is still the best way to lie then (56 against 51 in 100 with +7), but a liar would feel Suspicion more often |
| One roll alone, with no steps, ends in a yes or a no | The six steps there too | A lost roll would come out as "Yes, at a price" |
| The rumour line is told to everybody when you leave its tick on | Off to begin with | It is a thread the players can follow |
| You ask the model for its words with a press | None at all | It is off unless you have one |
| **A hero's own magic counts on every roll** (new) | Once in a talk, as Help does | It is the 2024 rule. But Guidance on every roll takes a good talker from 46 to 63 in 100, and *Enhance Ability* to 79 |
| **Charms on a person are your tick** (new), for one hero and one talk | The app reads them off a cast | It does not know what lies on a person outside a fight. *Charm Person* on somebody Hostile takes a good talker from 18 to 79 |
| **A player's dice stay as they fell** when they send another move before you answered (new) | New dice each time | Else one could throw until it is good |
| **During a fight the talk is one line on a phone** (new) | Always open | "You are next" and "Reaction!" must stay on the first screen |
