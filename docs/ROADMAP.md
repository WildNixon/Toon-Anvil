# Roadmap

## 3.8: items that do things

**Built and released as 3.8.0.** Planned in `docs/ACTION-PLAN-3.7.md`, section 4, and built
by a crew on the Shiro Foundry: `docs/foundry/ROADMAP.md` holds each thing it
had to do, and `foundry-gym` the measure that decided it was done.

**Next:** 3.9 a market that moves, 3.10 casting checked, 3.11 a forge for
items.

## 3.7: the market put right

**Built and released as 3.7.0.** The plan, the research behind it and the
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

## Planned, with no number yet

Written as 3.7 before the market took that number.

- **Effects from the party and the DM.** A buff is given to a hero, is listed on
  their sheet, counts by itself, and runs out in rounds during a fight.
- **Trading between heroes.** Items and coins, both sides agree, and the DM
  approves each trade (the default), only watches, or switches it off. Every
  trade is logged for the DM in all three. A party chest.
- **Adventures.** A PDF becomes pages in the World book, monsters, items and
  people, and only the DM sees them until they are shown.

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
