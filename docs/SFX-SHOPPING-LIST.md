# Sound shopping list for ElevenLabs

Every sound the app can use, with the words to paste. Written against `main` at 3.23.0, with the features of
3.24.0 and 3.25.0 looked at too. The same list as a spreadsheet: [SFX-SHOPPING-LIST.csv](SFX-SHOPPING-LIST.csv).
Why each sound is as it is, and the rules they follow: [SFX-HANDOFF.md](SFX-HANDOFF.md).

**No sound on this list has been made yet.**

## What to buy

| Cart | What | Sounds | Does the app play it today? | Credits | API price |
|---|---|---|---|---|---|
| **1a** | Short sounds (sets A and B) | 42 | **Yes** | 11,200 | $0.56 |
| **1b** | Ambience loops (set C) | 16 | **Yes** | 48,000 | $2.40 |
| 2 | Arena and talks (set E) | 25 | No, the arena is not built | 5,300 | $0.26 |
| 3 | Newer features (set F, new here) | 16 short, 4 loops | **Yes**, since 3.27 | 16,000 | $0.80 |
| 4 | Variety (set D) | 27 | **Yes**, since 3.27 | 5,200 | $0.26 |
| | **All** | **130** | | **85,600** | **$4.28** |

Buy **cart 1a first**, then 1b, 4 and 3. Leave 2 until the app can play it: a file whose name the app does not
know is ignored.

The numbers count four tries for each short sound and three for each loop, at 40 credits a second or $0.12 a
minute. With one try for each loop, 1b is 16,000 credits.

**Which plan.** Prices read on 31 December 2026; check them before you pay.

| Plan | A month | Credits | Good for |
|---|---|---|---|
| Free | $0 | 10,000 | The pilot below. Not for commercial use |
| **Starter** | $6 | 30,000 | All of 1a, and each loop of 1b once |
| Creator | $22 | 121,000 | The whole list in one month |

## Settings

| Setting | Short sounds | Loops |
|---|---|---|
| Model | `eleven_text_to_sound_v3` | The same, or v2 if a loop of v3 has a seam |
| Duration | "Ask for" in the list | 25 s |
| Prompt influence | 0.6 (60%) | 0.4 (40%) |
| Loop | off | **on** |
| Format | MP3, 44.1 kHz, 128 kbps | same |

ElevenLabs removes v2 on **1 March 2027**. Its API still uses v2 when no model is named, so choose v3 yourself.

## How to get them in

**The easy way, in the app.** Put your ElevenLabs key in Settings. Then under Ambience open "Your own sounds":
each sound of cart 1 is there with its words filled in. Press **Make one**, listen, **Keep it**. The app cuts the
silence, sets the length and makes it as loud as the others.

**By hand, from the ElevenLabs site.** Save each file under the name in the list, in `data/sounds/` on the computer
that runs the app, then open the app again on each phone. The app does not cut or level files put in this way: cut
them to "Keep" first, with no silence at the start.

**Do not put these files in this repository or share the folder.** The ElevenLabs terms do not let single sounds be
passed on. `data/` is left out of git already.

## Start with six

Make these first and play them on a phone on the table while people talk: `dice`, `your-turn`, `dm-asks`, `crit`,
`letter`, `coins`. If the family sounds right, make the rest. With four tries each they come to about 1,300 credits.

## Cart 1a: in place of the free ones (17)

| ☐ | Save as | Plays when | Who hears | Ask for | Keep | Prompt to paste |
|---|---|---|---|---|---|---|
| ☐ | `dice.mp3` | Any roll | Roller | 1.1 s | 0.6 s | A handful of resin dice tumbling onto a thick oak table, close, dry, quick stop. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `crit.mp3` | A natural 20 | Roller | 2 s | 1.5 s | Bright bronze bell struck once with a sharp steel ring on top, triumphant, short shimmer tail. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `fumble.mp3` | A natural 1 | Roller | 1.2 s | 0.7 s | Single die wobbling and dropping off a table edge onto floorboards, dull final thud. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit.mp3` | Damage taken; the DM presses Hit | Phone, DM | 1 s | 0.5 s | Heavy blow on leather armour, tight low thud with a little buckle rattle, dry. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `heal.mp3` | Hit points back | Phone, DM | 1.3 s | 0.8 s | Soft warm chime with a gentle breath of air rising, soothing, clean ending. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `downed.mp3` | A hero at 0 | Phone, DM | 1.7 s | 1.2 s | Sword and shield dropped on stone, then a low muffled drum hit, sudden quiet. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `death-tick.mp3` | A death save | Phone | 1.3 s | 0.8 s | One slow, deep human heartbeat, muffled, close, dark room. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `revive.mp3` | A 20 on a death save | Phone | 2.1 s | 1.6 s | Sharp gasp of air, then a rising warm shimmer of small bells, hopeful. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `your-turn.mp3` | Your turn begins | Phone | 1.2 s | 0.7 s | Two short knocks on a wooden shield followed by one clear small bell, inviting. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `round.mp3` | A new round | DM | 1.9 s | 1.4 s | Medium bronze gong struck once with a soft mallet, warm, fades quickly. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `session-start.mp3` | The session begins | Everybody | 2.7 s | 2.2 s | Heavy tavern door opens, fire crackle inside, one short lute strum of welcome. Single sound effect, dry close recording, starts immediately, no speech. |
| ☐ | `table-closed.mp3` | The table is closed | Phone | 1.4 s | 0.92 s | Large old book closed firmly, soft puff of dust, wooden latch click. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `level-up.mp3` | A level gained | Phone | 3 s | 2.5 s | Short heroic rise of strings and horn ending on a bright bell chord, fantasy, no drums. Single sound effect, dry close recording, starts immediately, no speech. |
| ☐ | `clock-tick.mp3` | A clock moves one step | DM | 1 s | 0.4 s | Single heavy tick of a large iron tower clock, dry mechanical clack. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `clock-strike.mp3` | A clock is full | DM | 2.5 s | 2 s | Distant tower bell tolls once, ominous, cold night air, long low decay. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `spell-cast.mp3` | A spell is cast | Phone | 1.4 s | 0.9 s | Quick swirl of energy gathering then releasing with a soft glassy burst, airy. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `rest-long.mp3` | A long rest | Phone | 2.7 s | 2.2 s | Campfire settling to embers, night crickets, one distant early morning bird. Single sound effect, dry close recording, starts immediately, no music, no speech. |

## Cart 1a: silent today, or a free one stands in (25)

| ☐ | Save as | Plays when | Who hears | Ask for | Keep | Prompt to paste |
|---|---|---|---|---|---|---|
| ☐ | `dm-asks.mp3` | The DM asks for a save or a check | Phone | 1.4 s | 0.9 s | Three quick firm raps of a wooden gavel on an oak table, commanding, dry. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `letter.mp3` | A letter, note or word arrives | Phone | 1.2 s | 0.7 s | Folded parchment sliding across a wooden table, soft wax seal tap. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `coins.mp3` | Something bought or sold | Phone | 1.2 s | 0.7 s | Small pouch of gold coins poured into a palm, bright, close. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `item.mp3` | Something comes into your pack | Phone | 1.2 s | 0.7 s | Object dropped into a leather backpack, canvas rustle, buckle closing. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `fight-starts.mp3` | Initiative is rolled | Everybody | 2.3 s | 1.8 s | Swords drawn from scabbards one after another, then one deep war drum hit. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `fight-won.mp3` | A fight ends as won | Everybody | 2.7 s | 2.2 s | Weapons lowered, relieved breath, short warm horn call of victory. Single sound effect, dry close recording, starts immediately, no speech. |
| ☐ | `foe-falls.mp3` | A foe drops to 0 | DM | 1.4 s | 0.9 s | Large body in armour collapsing on dirt, short grunt without words. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `offer.mp3` | Another player offers a trade | Phone | 1.2 s | 0.7 s | Two coins clinked together twice, questioning, light. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `blessing.mp3` | A good effect lands on you | Phone | 1.5 s | 1 s | Soft choir-like shimmer without words, warm light settling, gentle. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `condition.mp3` | A condition lands on you | Phone | 1.3 s | 0.8 s | Low sour string slide downward with a faint hiss, unsettling. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `focus-lost.mp3` | Concentration breaks | Phone | 1.3 s | 0.8 s | Thin glass thread snapping, magical hum cuts off suddenly. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `inspired.mp3` | Heroic Inspiration gained | Phone | 1.5 s | 1 s | Spark catching into a small bright flame, rising sparkle. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `rest-short.mp3` | A short rest | Phone | 1.7 s | 1.2 s | Pack set down, water flask uncorked, small campfire crackle. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `potion.mp3` | A potion is drunk | Phone | 1.5 s | 1 s | Cork pulled from a glass vial, two quick gulps, faint magical fizz. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `made.mp3` | A craft is finished | Phone | 1.7 s | 1.2 s | Three hammer taps on an anvil, then hot metal quenched in water. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `attuned.mp3` | Attuned to a magic item | Phone | 1.7 s | 1.2 s | Deep resonant hum locking into tune, one soft pulse, metallic glow. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `talk.mp3` | A talk opens | Phone | 1.5 s | 1 s | Tavern murmur hushes, chair pulled closer on wooden floor. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `quest-done.mp3` | A quest is finished | Everybody | 2.3 s | 1.8 s | Quill makes a firm check mark on parchment, then a warm brass chord. Single sound effect, dry close recording, starts immediately, no speech. |
| ☐ | `day-turns.mp3` | The DM moves the day on | DM | 2 s | 1.5 s | Rooster far away, soft morning wind, wooden shutters opening. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `secret.mp3` | A secret or rumour is heard | Phone | 1.5 s | 1 s | Unintelligible whisper passing from left to right, candle flicker. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `reaction.mp3` | A player calls a reaction | DM | 1.1 s | 0.6 s | Quick steel parry, two blades meet once, sharp and short. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `turn-done.mp3` | You end your turn | Phone | 1 s | 0.4 s | One wooden game piece set down softly on a board. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `joined.mp3` | A player sits down at the table | DM | 1.3 s | 0.8 s | Wooden chair pulled up to a table, mug set down. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `page.mp3` | "Show it to them": the DM shows a handout or a place | Phone | 1.3 s | 0.8 s | Old map unrolled on a table, thick paper, brief. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `deed.mp3` | The DM sends a deed | Phone | 3.5 s | 3 s | A medal struck on an anvil, then a bright brass flourish rising and ringing out. Single sound effect, dry close recording, starts immediately, no speech. |

## Cart 1b: loops for the Ambience (16)

| ☐ | Save as | Plays when | Who hears | Ask for | Keep | Prompt to paste |
|---|---|---|---|---|---|---|
| ☐ | `rain.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Steady rain on leaves and a wooden roof, calm, no thunder |
| ☐ | `wind.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Low steady wind across open hills, grass moving |
| ☐ | `tavern.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Busy medieval tavern at night, murmuring crowd without clear words, mugs, hearth fire |
| ☐ | `cave.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Dark cave, slow echoing water drips, faint air movement |
| ☐ | `fire.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Close campfire crackling steadily, soft pops, quiet night |
| ☐ | `sea.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Waves rolling onto a pebble shore, distant gulls |
| ☐ | `forest.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Deep pine forest by day, scattered birds, light wind in branches |
| ☐ | `forest-night.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Forest at night, crickets, an owl far away, leaves |
| ☐ | `swamp.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Swamp at dusk, frogs, insects, slow bubbling water |
| ☐ | `town.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Medieval market street, carts on cobbles, distant hammering, crowd without clear words |
| ☐ | `underground.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Vast underground hall, deep low rumble, distant stone settling |
| ☐ | `desert.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Dry desert wind, sand hissing over dunes, empty |
| ☐ | `snow.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Blizzard wind over snow, muffled and cold |
| ☐ | `graveyard.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Night graveyard, thin wind, creaking iron gate, one crow far off |
| ☐ | `other-plane.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Strange shimmering drone, slow shifting tones, unearthly, no melody |
| ☐ | `battle.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Low steady war drums and distant clash of steel, tense, no melody |

## Cart 2: the arena and talks (25). Wait

| ☐ | Save as | Plays when | Who hears | Ask for | Keep | Prompt to paste |
|---|---|---|---|---|---|---|
| ☐ | `step.mp3` | Your hero walks up to somebody | That player | 1 s | 0.4 s | Two quick boot steps on packed earth, close. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `dash.mp3` | Your hero Dashes | That player | 1.1 s | 0.6 s | Five fast boot steps on earth, leather creaking, stopping short. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `closes-in.mp3` | A foe is now on your hero | That player | 1.1 s | 0.6 s | A short blade drawn fast from a leather sheath, very close. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `falls-short.mp3` | Your attack cannot reach | That player | 1 s | 0.3 s | One dull knock of knuckles on a thick wooden table. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `shot.mp3` | Your hero shoots or throws | That player | 1 s | 0.5 s | A bowstring released and an arrow leaving, dry, no impact. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `slips-away.mp3` | Your hero leaves a foe with no strike | That player | 1 s | 0.5 s | Three light quick steps on stone, a cloak snapping once. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `blink.mp3` | Your hero teleports | That player | 1 s | 0.5 s | A soft pop of air and a short glassy shimmer. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `friend-inside.mp3` | A friend stands in your blast, before the save | That player | 1 s | 0.5 s | A small brass hand bell rung twice, quick and urgent. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `breaks-through.mp3` | A foe runs past the front line | Every phone | 1.3 s | 0.8 s | Heavy feet rushing past with a gust of air and a shield scraped aside. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `blast.mp3` | An area spell goes off | Every phone | 1.5 s | 1 s | A deep thump of air with a dry crackle on top, short tail. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `front-down.mp3` | Nobody is left standing in your front | Every phone | 1.5 s | 1 s | A wooden shield splitting and dropping on stone. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `ambush.mp3` | A fight begins with the party surprised or surrounded | Every phone | 2 s | 1.5 s | A hunting horn cut off short, then brush rustling on all sides. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `sprung.mp3` | A fight begins with the foes surprised | Every phone | 1.7 s | 1.2 s | Two fast hits on a small hand drum, then several blades drawn together. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `goal-shown.mp3` | The DM shows a goal | Every phone | 1.5 s | 1 s | Parchment unrolled on a table, then a wax seal pressed down. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `goal-met.mp3` | The DM says the goal is met | Every phone | 2 s | 1.5 s | Three small bronze bells rising, warm, with a short ring. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `objection.mp3` | The person says an objection | Every phone | 1 s | 0.5 s | Two firm knocks of knuckles on an oak table. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `objection-answered.mp3` | An objection is crossed out | Every phone | 1.2 s | 0.7 s | A quill scratching one firm line across parchment, then one soft bell. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `interest-up.mp3` | Interest rises, only where the DM shows Interest | Every phone | 1 s | 0.4 s | Two small chimes, the second higher. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `interest-down.mp3` | Interest falls, only where the DM shows Interest | Every phone | 1 s | 0.4 s | Two muffled chimes, the second lower. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `patience-thin.mp3` | Patience goes from plenty to thin | Every phone | 1.3 s | 0.8 s | Fingers drumming on a wooden table, four taps, impatient. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `patience-last.mp3` | Patience is at its last | Every phone | 1.3 s | 0.8 s | A heavy wooden chair pushed back across a stone floor. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `aside.mp3` | The DM takes them aside | Every phone | 1.3 s | 0.8 s | A thick door closing softly, the room going quiet. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `talk-won.mp3` | The talk ends well | Every phone | 2 s | 1.5 s | A seal pressed into warm wax, then one warm bronze bell. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `talk-lost.mp3` | The talk ends badly | Every phone | 1.5 s | 1 s | A heavy door shut firmly, a bolt sliding. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `to-arms.mp3` | A talk turns into a fight | Every phone | 1.7 s | 1.2 s | A wooden table shoved over, cups falling, blades drawn. Single sound effect, dry close recording, starts immediately, no music, no speech. |

## Cart 3: newer features (20). Wait

New on this list. These things are in the app, or in 3.24.0 and 3.25.0, and have no sound of their own.

| ☐ | Save as | Plays when | Who hears | Ask for | Keep | Prompt to paste |
|---|---|---|---|---|---|---|
| ☐ | `wild-magic.mp3` | A spell surges and the table is rolled | DM | 1.7 s | 1.2 s | Magical energy crackling out of control, three quick unstable pops, then a wobbling glassy hum cut short. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `card-drawn.mp3` | A card is drawn from the deck of odd results | DM | 1.2 s | 0.7 s | One stiff old card slid off a deck and turned face up on a wooden table. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `injury.mp3` | A lasting injury is given to a hero | That player | 1.3 s | 0.8 s | Leather strap pulled tight, a dull crack of wood splitting, one short pained breath without words. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `worsens.mp3` | An affliction on the sheet gets worse by a step | That player | 1.4 s | 0.9 s | Slow wet bubbling and a low sour creak sinking downward, unwell, close. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `mends.mp3` | An affliction gets better by a step, or is over | That player | 1.5 s | 1 s | Clean water poured into a bowl, then one soft clear bell and a relaxed breath out. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `effect-ends.mp3` | An effect on a hero runs out | That player | 1.1 s | 0.6 s | Small candle flame pinched out, a soft hiss, a thin wisp of air. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `chase.mp3` | A chase begins | Everybody | 1.7 s | 1.2 s | Running boots on cobblestones, a wooden crate knocked over, quick and urgent. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `travel.mp3` | The party moves to another region | Everybody | 2 s | 1.5 s | Cart wheels starting to roll on a gravel road, harness jingling, two horse steps. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `world-turns.mp3` | The world moves and has news | DM | 1.7 s | 1.2 s | Large old globe turning on a brass stand, a slow wooden creak and one soft click. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `known.mp3` | A hero learns what a thing is | That player | 1.5 s | 1 s | Dust blown off metal, then a clear thin ring as a blade is tapped with a fingernail. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `breaks.mp3` | A thing is worn out or lost | That player | 1.2 s | 0.7 s | Metal blade snapping, one short bright crack, the piece dropping on stone. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `spend-point.mp3` | A luck, fate or action point is spent | That player | 1 s | 0.5 s | One heavy coin flicked into the air with a thumb, bright ringing flick. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `promise.mp3` | A promise is made | That player | 1.3 s | 0.8 s | Two hands clasped firmly in leather gloves, then one light tap on wood. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `promise-broken.mp3` | A promise is broken | That player | 1.3 s | 0.8 s | Thick parchment torn in half in one slow pull, close. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hero-ready.mp3` | A new hero is finished in Build | That player | 2.3 s | 1.8 s | Sword slid into its scabbard, cloak thrown over shoulders, one proud ringing anvil strike. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `session-end.mp3` | The evening is over | Everybody | 2.5 s | 2 s | Chairs pushed back from a wooden table, candle blown out, a tavern door closing gently. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `storm.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Heavy thunderstorm, driving rain and gusting wind, thunder rolling far away, no sudden loud strikes. Seamless background ambience, even level, no music, no speech. |
| ☐ | `ship.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Below deck on a wooden sailing ship, hull creaking slowly, water against the planks, ropes straining. Seamless background ambience, even level, no music, no speech. |
| ☐ | `temple.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Vast stone temple, quiet air, faint echoes, a distant low bell now and then, candles, no voices. Seamless background ambience, even level, no music, no speech. |
| ☐ | `dungeon.mp3` | A loop for the Ambience | DM | 25 s | 24 s | Stone dungeon corridor, torches fluttering, a chain moving far off, faint draught. Seamless background ambience, even level, no music, no speech. |

**A sound may not tell a secret.** `worsens` plays only for a step the player can see on the sheet. `injury` and
`card-drawn` never say what came. `known` plays only when the player is told what the thing is.

## Cart 4: variety (27). Wait

| ☐ | Save as | Plays when | Who hears | Ask for | Keep | Prompt to paste |
|---|---|---|---|---|---|---|
| ☐ | `spell-abjuration.mp3` | A spell of that school is cast | That player | 1.4 s | 0.9 s | Low protective hum swelling into a solid round thump, like a shield of air closing. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `spell-conjuration.mp3` | A spell of that school is cast | That player | 1.4 s | 0.9 s | Air sucked inward quickly, then a soft pop as something appears, light dust settling. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `spell-divination.mp3` | A spell of that school is cast | That player | 1.4 s | 0.9 s | Wet finger circling the rim of a crystal glass, one pure clear tone. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `spell-enchantment.mp3` | A spell of that school is cast | That player | 1.4 s | 0.9 s | Tiny music box bell, two gentle notes with a sleepy shimmer. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `spell-evocation.mp3` | A spell of that school is cast | That player | 1.4 s | 0.9 s | Burst of raw energy released forward, sharp crackle and a rush of hot air. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `spell-illusion.mp3` | A spell of that school is cast | That player | 1.4 s | 0.9 s | Shimmering chimes played backwards, swelling and vanishing suddenly. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `spell-necromancy.mp3` | A spell of that school is cast | That player | 1.4 s | 0.9 s | Long cold exhale over dry bones rattling faintly, hollow. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `spell-transmutation.mp3` | A spell of that school is cast | That player | 1.4 s | 0.9 s | Stone grinding and turning into flowing liquid, one smooth shift. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit-slash.mp3` | Damage of that type is taken | That player | 1 s | 0.5 s | Sharp blade slicing through leather, fast and thin. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit-pierce.mp3` | Damage of that type is taken | That player | 1 s | 0.5 s | Spear point punching through leather, short tight stab. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit-bludgeon.mp3` | Damage of that type is taken | That player | 1 s | 0.5 s | Heavy wooden club striking a padded shield, blunt deep knock. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit-fire.mp3` | Damage of that type is taken | That player | 1.1 s | 0.6 s | Burst of flame igniting with a quick searing hiss. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit-cold.mp3` | Damage of that type is taken | That player | 1.1 s | 0.6 s | Ice cracking fast across a surface, brittle and sharp. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit-lightning.mp3` | Damage of that type is taken | That player | 1.1 s | 0.6 s | Single electric arc snapping, bright and dry. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit-thunder.mp3` | Damage of that type is taken | That player | 1.2 s | 0.7 s | Short booming clap of air pressure, close, cut off quickly. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit-acid-poison.mp3` | Damage of that type is taken | That player | 1.2 s | 0.7 s | Liquid splashing and sizzling on metal, bubbling. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit-necrotic.mp3` | Damage of that type is taken | That player | 1.2 s | 0.7 s | Dry withering crackle like leaves crushed, with a cold low breath. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit-radiant.mp3` | Damage of that type is taken | That player | 1.1 s | 0.6 s | Bright pure chime flaring with a hot sizzle on the end. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit-psychic.mp3` | Damage of that type is taken | That player | 1.1 s | 0.6 s | High warped ringing bending downward inside the head, short. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit-force.mp3` | Damage of that type is taken | That player | 1 s | 0.5 s | Dense invisible impact, tight whump with a glassy edge. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `dice-2.mp3` | A second version, picked at random | That player | 1.1 s | 0.6 s | Two resin dice rolling across an oak table, light, quick stop. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `dice-3.mp3` | A third version, picked at random | That player | 1.1 s | 0.6 s | One heavy metal die bouncing twice on an oak table and settling. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit-2.mp3` | A second version, picked at random | That player | 1 s | 0.5 s | Fist in a leather glove striking chainmail, short jingling thud. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `hit-3.mp3` | A third version, picked at random | That player | 1 s | 0.5 s | Wooden shield taking a hard knock, dull crack, dry. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `spell-cast-2.mp3` | A second version, picked at random | That player | 1.4 s | 0.9 s | Soft rush of air spiralling upward, ending in a sparkle of tiny glass chimes. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `coins-2.mp3` | A second version, picked at random | That player | 1.2 s | 0.7 s | Five gold coins counted quickly onto a wooden counter. Single sound effect, dry close recording, starts immediately, no music, no speech. |
| ☐ | `letter-2.mp3` | A second version, picked at random | That player | 1.2 s | 0.7 s | Wax seal cracked open and parchment unfolded, close. Single sound effect, dry close recording, starts immediately, no music, no speech. |

## Left silent on purpose

Buttons, tabs and menus, whether a check was passed, and spoken words.

## Sources

Read on 31 December 2026: [sound effects](https://elevenlabs.io/docs/overview/capabilities/sound-effects),
[API](https://elevenlabs.io/docs/api-reference/text-to-sound-effects/convert),
[API prices](https://elevenlabs.io/pricing/api), [plans](https://elevenlabs.io/pricing),
[terms for sound effects](https://elevenlabs.io/sound-effects-terms).
