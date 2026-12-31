# Sound handoff: custom sounds with an ElevenLabs key

For whoever makes the sounds and whoever puts them in. Written against 3.14.0. This was the plan before it was built in.

> **Status, 27 December 2026: built.** Unzip the pack so that the files stand in `data/sounds/` on the computer that runs the app, then open the app again on each phone. Settings, Ambience, "Your own sounds" lists all of A, B and C. Trimming is done when a sound plays (`start`, `length` and `volume` in the list), so the file stays as it was made. Set D is not built.

> **To buy them, use [SFX-SHOPPING-LIST.md](SFX-SHOPPING-LIST.md)**: every sound with its words ready to paste, what it costs, and which ones the app can play today. It adds set F, 20 sounds for newer features.

## Decide first: where the files live

**Do not put ElevenLabs sounds in this repo.** Their sound effects terms (read 26 December 2026) allow the sounds only "combined with other material", and forbid making them "available as isolated audio files or samples, or as part of any sound, sample, effects, or music library". This repo is public and Apache 2.0: anybody could take `crit.mp3` out and pass it on. That is our reading, not legal advice.

**Recommended: your own sound pack, on your own computer.**

- The 17 free (CC0) sounds stay in the app for everybody.
- Your sounds go in `data/sounds/`, which git already leaves out. Where one is there, the app plays it; where not, it plays the free one.
- Everybody at your table hears them, because their phones load the app from your computer.
- Others who use the app can make their own pack with their own key, from this same list.

To ship them to everybody instead, get ElevenLabs' permission in writing first.

**Your plan matters.** On the free plan you may use the sounds only for non-commercial purposes. If the app will ever earn money, make them on a paid plan.

## 1. Rules every sound follows

| Rule | Why |
|---|---|
| One family: wood, leather, iron, parchment, small bells, a room with a fire | It should sound like a table in a tavern, not a phone or a game machine |
| Short. Things that happen every turn last 0.7 s or less; big moments up to 2.5 s | Dice fall a hundred times an evening |
| The sound starts at once, with no silence before it | A late sound feels like a fault |
| Clear on a phone speaker: no meaning carried only by deep bass | Phones cannot play it |
| No voices with words, no music from a known film or game, no "in the style of" | Same rule as all our content |
| Mono, MP3, 64 kbps, under 60 KB for a short sound | They load on every phone |
| All equally loud (about -16 LUFS, as the present ones are) | The app sets each one's own volume on top |
| Never the only sign that something happened | Sound is off until a person turns it on, and some cannot hear it |

**Who hears it.** Only the device it concerns, never all five phones at once. "Phone" below means that player's phone, "DM" means the DM's computer.

> **A sound must not give a secret away.** No sound for a check passed or failed when the DM keeps the DC. No sound on a phone for a hidden foe, a curse, or an item nobody knows yet: it plays the plain one.

## 2. The places

"Length" is the finished file. Generate a little longer and trim, because ElevenLabs makes nothing under 0.5 s.

### A. Replace what is there: 17 sounds

All 17 already play today. Same name, new file, no other change to the screens. The present ones are general free clips, and several are thin.

| File name | When it plays | Who hears | Now | Length | Prompt |
|---|---|---|---|---|---|
| `dice` | Any roll | Roller | Dice throw | 0.6 s | A handful of resin dice tumbling onto a thick oak table, close, dry, quick stop |
| `crit` | A natural 20 | Roller | Heavy bell | 1.5 s | Bright bronze bell struck once with a sharp steel ring on top, triumphant, short shimmer tail |
| `fumble` | A natural 1 | Roller | Soft thump | 0.7 s | Single die wobbling and dropping off a table edge onto floorboards, dull final thud |
| `hit` | Damage taken; the DM presses Hit | Phone, DM | Punch | 0.5 s | Heavy blow on leather armour, tight low thud with a little buckle rattle, dry |
| `heal` | Hit points back | Phone, DM | Menu blip | 0.8 s | Soft warm chime with a gentle breath of air rising, soothing, clean ending |
| `downed` | A hero at 0 | Phone, DM | Metal plate | 1.2 s | Sword and shield dropped on stone, then a low muffled drum hit, sudden quiet |
| `death-tick` | A death save | Phone | Soft thump, slowed | 0.8 s | One slow, deep human heartbeat, muffled, close, dark room |
| `revive` | A 20 on a death save | Phone | Plucked jingle | 1.6 s | Sharp gasp of air, then a rising warm shimmer of small bells, hopeful |
| `your-turn` | Your turn begins | Phone | Question blip | 0.7 s | Two short knocks on a wooden shield followed by one clear small bell, inviting |
| `round` | A new round | DM | Pot, as a gong | 1.4 s | Medium bronze gong struck once with a soft mallet, warm, fades quickly |
| `session-start` | The session begins | Everybody | Plucked jingle | 2.2 s | Heavy tavern door opens, fire crackle inside, one short lute strum of welcome |
| `table-closed` | The table is closed | Phone | Menu blip | 1.0 s | Large old book closed firmly, soft puff of dust, wooden latch click |
| `level-up` | A level gained | Phone | Plucked jingle | 2.5 s | Short heroic rise of strings and horn ending on a bright bell chord, fantasy, no drums |
| `clock-tick` | A clock moves one step | DM | Latch | 0.4 s | Single heavy tick of a large iron tower clock, dry mechanical clack |
| `clock-strike` | A clock is full | DM | Heavy bell | 2.0 s | Distant tower bell tolls once, ominous, cold night air, long low decay |
| `spell-cast` | A spell is cast | Phone | Glass | 0.9 s | Quick swirl of energy gathering then releasing with a soft glassy burst, airy |
| `rest-long` | A long rest | Phone | Door | 2.2 s | Campfire settling to embers, night crickets, one distant early morning bird |

### B. New places: 25 sounds

Silent today, or borrowing the dice sound. Best first.

| # | File name | When it would play | Who hears | Length | Prompt | Where it goes in |
|---|---|---|---|---|---|---|
| B1 | `dm-asks` | The DM asks for a save or a check (now the dice sound) | Phone | 0.9 s | Three quick firm raps of a wooden gavel on an oak table, commanding, dry | `savePanels()` in `ui/components/fightside.js`; `ui/components/checkside.js` |
| B2 | `letter` | A letter, note or word arrives | Phone | 0.7 s | Folded parchment sliding across a wooden table, soft wax seal tap | `offer()` in `ui/cards.js` |
| B3 | `coins` | Something bought or sold | Phone | 0.7 s | Small pouch of gold coins poured into a palm, bright, close | `modes/shop/shop.js`, `modes/shop/market.js` |
| B4 | `item` | Something comes into your pack | Phone | 0.7 s | Object dropped into a leather backpack, canvas rustle, buckle closing | `heroMoved()` in `ui/cards-live.js` |
| B5 | `fight-starts` | Initiative is rolled | Everybody | 1.8 s | Swords drawn from scabbards one after another, then one deep war drum hit | `encounter_start` in `modes/dm/runner.js`; phones on the first live round |
| B6 | `fight-won` | A fight ends as won | Everybody | 2.2 s | Weapons lowered, relieved breath, short warm horn call of victory | `encounter_end` in `runner.js` |
| B7 | `foe-falls` | A foe drops to 0 | DM | 0.9 s | Large body in armour collapsing on dirt, short grunt without words | `kill` in `runner.js` |
| B8 | `offer` | Another player offers a trade | Phone | 0.7 s | Two coins clinked together twice, questioning, light | `ui/trade.js` |
| B9 | `blessing` | A good effect lands on you | Phone | 1.0 s | Soft choir-like shimmer without words, warm light settling, gentle | `effect_gained`, in `ui/moments.js` |
| B10 | `condition` | A condition lands on you | Phone | 0.8 s | Low sour string slide downward with a faint hiss, unsettling | `condition_gained`, in `ui/moments.js` |
| B11 | `focus-lost` | Concentration breaks | Phone | 0.8 s | Thin glass thread snapping, magical hum cuts off suddenly | `concentration_broken`, in `ui/moments.js` |
| B12 | `inspired` | Heroic Inspiration gained | Phone | 1.0 s | Spark catching into a small bright flame, rising sparkle | `inspiration_gained`, in `ui/moments.js` |
| B13 | `rest-short` | A short rest | Phone | 1.2 s | Pack set down, water flask uncorked, small campfire crackle | `rest_short`, in `ui/moments.js` |
| B14 | `potion` | A potion is drunk | Phone | 1.0 s | Cork pulled from a glass vial, two quick gulps, faint magical fizz | `item_used`, potions only |
| B15 | `made` | A craft is finished | Phone | 1.2 s | Three hammer taps on an anvil, then hot metal quenched in water | `making_done` |
| B16 | `attuned` | Attuned to a magic item | Phone | 1.2 s | Deep resonant hum locking into tune, one soft pulse, metallic glow | `modes/sheet/sheet.js` |
| B17 | `talk` | A talk opens | Phone | 1.0 s | Tavern murmur hushes, chair pulled closer on wooden floor | talks in `ui/cards-live.js` |
| B18 | `quest-done` | A quest is finished | Everybody | 1.8 s | Quill makes a firm check mark on parchment, then a warm brass chord | `quest_complete` |
| B19 | `day-turns` | The DM moves the day on | DM | 1.5 s | Rooster far away, soft morning wind, wooden shutters opening | `modes/dm/strikes.js` |
| B20 | `secret` | A secret or rumour is heard | Phone | 1.0 s | Unintelligible whisper passing from left to right, candle flicker | `secret_learned`, `rumour_heard` |
| B21 | `reaction` | A player calls a reaction | DM | 0.6 s | Quick steel parry, two blades meet once, sharp and short | `modes/dm/fightdesk.js` |
| B22 | `turn-done` | You end your turn | Phone | 0.4 s | One wooden game piece set down softly on a board | `turn_done` in `ui/components/liveside.js` |
| B23 | `joined` | A player sits down at the table | DM | 0.8 s | Wooden chair pulled up to a table, mug set down | `modes/lobby/lobby.js` |
| B24 | `page` | "Show it to them": the DM shows a handout or a place | Phone | 0.8 s | Old map unrolled on a table, thick paper, brief | `ui/handout.js` |
| B25 | `deed` | The DM sends a deed (the free `level-up` plays without one) | Phone | 3.0 s | A medal struck on an anvil, then a bright brass flourish rising and ringing out | `showDeeds()` in `ui/moments.js` |

### C. Loops for the DM's Ambience: 20 beds

They play only on the DM's computer, one at a time, from "Ambience". Today there are six, made by the browser itself: rain, wind, tavern, cave, fire, sea. Make each 25 s, with **loop on**, and load it only when it is pressed.

| Bed | New? | Prompt |
|---|---|---|
| `rain` | replace | Steady rain on leaves and a wooden roof, calm, no thunder |
| `wind` | replace | Low steady wind across open hills, grass moving |
| `tavern` | replace | Busy medieval tavern at night, murmuring crowd without clear words, mugs, hearth fire |
| `cave` | replace | Dark cave, slow echoing water drips, faint air movement |
| `fire` | replace | Close campfire crackling steadily, soft pops, quiet night |
| `sea` | replace | Waves rolling onto a pebble shore, distant gulls |
| `forest` | new | Deep pine forest by day, scattered birds, light wind in branches |
| `forest-night` | new | Forest at night, crickets, an owl far away, leaves |
| `swamp` | new | Swamp at dusk, frogs, insects, slow bubbling water |
| `town` | new | Medieval market street, carts on cobbles, distant hammering, crowd without clear words |
| `underground` | new | Vast underground hall, deep low rumble, distant stone settling |
| `desert` | new | Dry desert wind, sand hissing over dunes, empty |
| `snow` | new | Blizzard wind over snow, muffled and cold |
| `graveyard` | new | Night graveyard, thin wind, creaking iron gate, one crow far off |
| `other-plane` | new | Strange shimmering drone, slow shifting tones, unearthly, no melody |
| `battle` | new | Low steady war drums and distant clash of steel, tense, no melody |
| `storm` | new | Heavy thunderstorm, driving rain and gusting wind, thunder rolling far away, no sudden loud strikes. Seamless background ambience, even level, no music, no speech |
| `ship` | new | Below deck on a wooden sailing ship, hull creaking slowly, water against the planks, ropes straining. Seamless background ambience, even level, no music, no speech |
| `temple` | new | Vast stone temple, quiet air, faint echoes, a distant low bell now and then, candles, no voices. Seamless background ambience, even level, no music, no speech |
| `dungeon` | new | Stone dungeon corridor, torches fluttering, a chain moving far off, faint draught. Seamless background ambience, even level, no music, no speech |

The last four came with set F. These match the ten kinds of land in `docs/ART-HANDOFF.md` (mountain uses `wind`, coast uses `sea`), so the picture and the sound of a place can go in together.

### D. By damage, by school, and more of the same: 27 sounds

**Built.** Without a file of yours the plain `hit`, `spell-cast`, `dice`, `coins` and `letter` play as before.

| Set | Count | How the app chooses |
|---|---|---|
| Spells by school: abjuration (a shield hum), conjuration (a pop of air), divination (a clear glass tone), enchantment (a soft lullaby bell), evocation (a burst), illusion (a backwards shimmer), necromancy (a cold exhale), transmutation (a grinding shift) | 8 | The school of the spell that you cast on your own sheet. One without a school is the plain one |
| Hits by damage: slash, pierce, bludgeon, fire, cold, lightning, thunder, acid and poison, necrotic, radiant, psychic, force | 12 | The kind of the blow, and the largest part where it has several. The Story does not carry it to the other players |
| Second and third versions: `dice` x2, `hit` x2, `spell-cast` x1, `coins` x1, `letter` x1 | 7 | One of those you have is picked at random each time |

### E. The arena and the talk screen: 25 sounds

Added 2026-12-29, for `docs/ACTION-PLAN-ARENA.md`. **A list of places. No sound has been made, and none is in the app's list yet.** The rules in part 1 and the settings in part 3 hold. About 3.3 minutes of tries, $0.40 at the price in part 3.

**Who hears it** matters more here than anywhere, because a fight moves somebody every turn. "Yours" plays only on the phone of the player whose hero it happens to. "All" plays on every phone. The DM's laptop plays none of them.

| Name | When | Who hears | Length | Words for the prompt |
|---|---|---|---|---|
| `step` | Your hero walks up to somebody | Yours | 0.4 s | Two quick boot steps on packed earth, close |
| `dash` | Your hero Dashes | Yours | 0.6 s | Five fast boot steps on earth, leather creaking, stopping short |
| `closes-in` | A foe is now on your hero | Yours | 0.6 s | A short blade drawn fast from a leather sheath, very close |
| `falls-short` | Your attack cannot reach | Yours | 0.3 s | One dull knock of knuckles on a thick wooden table |
| `shot` | Your hero shoots or throws | Yours | 0.5 s | A bowstring released and an arrow leaving, dry, no impact |
| `slips-away` | Your hero leaves a foe with no strike | Yours | 0.5 s | Three light quick steps on stone, a cloak snapping once |
| `blink` | Your hero teleports | Yours | 0.5 s | A soft pop of air and a short glassy shimmer |
| `friend-inside` | A friend stands in your blast, before the save | Yours | 0.5 s | A small brass hand bell rung twice, quick and urgent |
| `breaks-through` | A foe runs past the front line | All | 0.8 s | Heavy feet rushing past with a gust of air and a shield scraped aside |
| `blast` | An area spell goes off | All | 1.0 s | A deep thump of air with a dry crackle on top, short tail |
| `front-down` | Nobody is left standing in your front | All | 1.0 s | A wooden shield splitting and dropping on stone |
| `ambush` | A fight begins with the party surprised or surrounded | All | 1.5 s | A hunting horn cut off short, then brush rustling on all sides |
| `sprung` | A fight begins with the foes surprised | All | 1.2 s | Two fast hits on a small hand drum, then several blades drawn together |
| `goal-shown` | The DM shows a goal | All | 1.0 s | Parchment unrolled on a table, then a wax seal pressed down |
| `goal-met` | The DM says the goal is met | All | 1.5 s | Three small bronze bells rising, warm, with a short ring |
| `objection` | The person says an objection | All | 0.5 s | Two firm knocks of knuckles on an oak table |
| `objection-answered` | An objection is crossed out | All | 0.7 s | A quill scratching one firm line across parchment, then one soft bell |
| `interest-up` | Interest rises, **only where the DM shows Interest** | All | 0.4 s | Two small chimes, the second higher |
| `interest-down` | Interest falls, **only where the DM shows Interest** | All | 0.4 s | Two muffled chimes, the second lower |
| `patience-thin` | Patience goes from plenty to thin | All | 0.8 s | Fingers drumming on a wooden table, four taps, impatient |
| `patience-last` | Patience is at its last | All | 0.8 s | A heavy wooden chair pushed back across a stone floor |
| `aside` | The DM takes them aside | All | 0.8 s | A thick door closing softly, the room going quiet |
| `talk-won` | The talk ends well | All | 1.5 s | A seal pressed into warm wax, then one warm bronze bell |
| `talk-lost` | The talk ends badly | All | 1.0 s | A heavy door shut firmly, a bolt sliding |
| `to-arms` | A talk turns into a fight | All | 1.2 s | A wooden table shoved over, cups falling, blades drawn |

- **A sound may not tell a secret.** The two Interest chimes play only where Interest is shown, and `ambush` plays at "A fight begins!", never while the fight is only lined up.
- `fight-starts`, `reaction`, `hit`, `foe-falls`, `talk` and the loops of the lands are in the app and are used as they are.
- Tapping a foe, a hero's place, and every button stay silent, as below.
- Each name goes into `app/data/sound-prompts.json` in the same work that first plays it, because the app's test asks that every sound it can play has its prompt there.

### F. For the world, the table rules and the evening: 16 sounds

**Built**, with four more loops in set C.

| Name | When | Who hears | Length | Words for the prompt |
|---|---|---|---|---|
| `spend-point` | One of the table's luck, fate or action points is spent on the sheet | Phone | 0.5 s | One heavy coin flicked into the air with a thumb, bright ringing flick |
| `wild-magic` | The table for wild magic is rolled | DM | 1.2 s | Magical energy crackling out of control, three quick unstable pops, then a wobbling glassy hum cut short |
| `card-drawn` | A card is drawn from any pile | DM | 0.7 s | One stiff old card slid off a deck and turned face up on a wooden table |
| `injury` | A lasting injury is given to somebody | DM | 0.8 s | Leather strap pulled tight, a dull crack of wood splitting, one short pained breath without words |
| `worsens` | An affliction gets worse by a step | DM | 0.9 s | Slow wet bubbling and a low sour creak sinking downward, unwell, close |
| `mends` | An affliction gets better by a step, or is over | DM | 1 s | Clean water poured into a bowl, then one soft clear bell and a relaxed breath out |
| `effect-ends` | Something that lay on your hero has run out | Phone | 0.6 s | Small candle flame pinched out, a soft hiss, a thin wisp of air |
| `chase` | The first roll of a chase. The next ones are dice | DM | 1.2 s | Running boots on cobblestones, a wooden crate knocked over, quick and urgent |
| `travel` | The party moves to another region | DM | 1.5 s | Cart wheels starting to roll on a gravel road, harness jingling, two horse steps |
| `world-turns` | "The world moves" is worked out | DM | 1.2 s | Large old globe turning on a brass stand, a slow wooden creak and one soft click |
| `known` | The DM says what a thing in your pack is | Phone | 1 s | Dust blown off metal, then a clear thin ring as a blade is tapped with a fingernail |
| `breaks` | A thing has its last mark of wear, or is dropped | Phone | 0.7 s | Metal blade snapping, one short bright crack, the piece dropping on stone |
| `promise` | A promise is written down | Phone | 0.63 s | Two hands clasped firmly in leather gloves, then one light tap on wood |
| `promise-broken` | A promise is marked as broken | Phone | 0.8 s | Thick parchment torn in half in one slow pull, close |
| `hero-ready` | "Open the sheet" at the end of Build, for a new hero with nothing left open | Phone | 1.8 s | Sword slid into its scabbard, cloak thrown over shoulders, one proud ringing anvil strike |
| `session-end` | The DM closes the table after a session | Everybody | 2 s | Chairs pushed back from a wooden table, candle blown out, a tavern door closing gently |

- **A sound may not tell a secret.** A rule that only the DM knows of rolls like any other dice, and a step of an affliction that only the DM
  knows of makes no sound: the whole room hears the DM's computer. A phone plays `known` and `effect-ends` only for what its own sheet shows.
- An effect that gives way to the next step of the same thing does not sound as ended.

### Leave silent

- **Buttons, tabs and menus.** The app makes no click sounds, and a table of six would hear all of them.
- **A check passed or failed**, for the reason above.
- **Hit points going down by hand on the sheet's own box**, beyond the one `hit`.
- **Spoken words.** Voices for people in the story are a different job, with different terms.

## 3. Settings for ElevenLabs

| Setting | Short sounds | Loops |
|---|---|---|
| Model | `eleven_text_to_sound_v3` | `eleven_text_to_sound_v2`, or v3 if its loops are clean |
| Duration | Finished length plus about 0.5 s, and at least 1 s | 25 s (30 is the most) |
| `prompt_influence` | 0.6 (the default is 0.3) | 0.4 |
| `loop` | off | on |
| `output_format` | `mp3_44100_128`, made smaller after trimming | same |

Add to the end of every short prompt: *single sound effect, dry close recording, starts immediately, no music, no speech.* Leave out "no music" for `level-up`, `fight-won`, `session-start` and `quest-done`.

- Say what happens and with what. "Coins poured into a palm" works; "reward sound" does not.
- Exact counts ("three raps") are not always followed. Try again, or cut the clip.
- One request gives one sound. Plan on four tries for each short sound and three for each loop.
- ElevenLabs says v2 goes away on **1 March 2027**. Keep every prompt with its settings, so a sound can be made again. The result will not be identical.

**What it costs**, at their API price of $0.12 a minute (about 40 credits a second):

| Set | Sounds | Tries | About |
|---|---|---|---|
| A | 17 | 4 each, 2 s | 2.3 minutes, $0.30 |
| B | 25 | 4 each, 2 s | 3.2 minutes, $0.40 |
| C | 16 | 3 each, 25 s | 20 minutes, $2.40 |
| D | 27 | 4 each, 2 s | 3.6 minutes, $0.45 |

About $3.50 for everything. On a monthly plan it comes out of the plan's credits, about 70,000 in all. Check their price page first; prices change.

## 4. What the app needs first

**Built since, in 3.15.0.** What follows is as it was before.

The key itself is ready: Settings, Sound, ElevenLabs. It stays on your computer. Today it makes one-off sounds for the DM's soundboard, and nothing can be put in place of a built-in sound. Missing:

1. **A place for your pack.** `data/sounds/<name>.mp3`, one small list beside it with prompt, settings, date and volume, and a way for the phones to load them. Only the DM may write there.
2. **`app/core/sfx.js` looks in your pack first**, then in the free sounds. A broken file falls back to the free one.
3. **A list in Settings, Sound: "Your own sounds".** Every row from part 2, with its prompt filled in and open to change, and four buttons: **Hear it**, **Make one**, **Keep it**, **Back to the free one**. The price is shown before each press, as it is for every other paid thing.
4. **Trimming in the browser.** Cut the silence at the start, stop at the finished length, fade the last 60 ms, make it as loud as the others. No extra program to install.
5. **`generate_sound` in `tools/connectors.py`** sends only words, length and model. It needs `prompt_influence` and `loop`, and its limit raised from 22 to 30 seconds.
6. **The new places of set B** each need one line where they happen. They stay silent when there is no file, so nothing changes for anybody without a pack.
7. **Loops** need one player that loads on demand and repeats without a gap. The six made by the browser stay for everybody else.

**Tests to write:** a phone cannot save a sound or see the prompts; a missing or broken file falls back; no sound says how a kept check went; nothing from `data/sounds/` is in git or in the offline list; the free pack still passes its own licence test.

## 5. Order of work

1. **Pilot in ElevenLabs itself, about 20 minutes:** `dice`, `your-turn`, `dm-asks`, `crit`, `letter`, `coins`. Play them on a phone, on a table, with people talking.
2. Keep the family or change the recipe before making more.
3. Build part 4, steps 1 to 5.
4. Set A, then B1 to B6, then the rest of B, then the loops.
5. Play one evening. Take out whatever people turn off.

## Sources

Read on 26 December 2026.

- [Create sound effect, ElevenLabs API](https://elevenlabs.io/docs/api-reference/text-to-sound-effects/convert)
- [Sound effects overview, ElevenLabs](https://elevenlabs.io/docs/overview/capabilities/sound-effects)
- [Sound effects terms (Exhibit 4), ElevenLabs](https://elevenlabs.io/sound-effects-terms)
- [Terms of use, ElevenLabs](https://elevenlabs.io/terms-of-use)
- [API prices, ElevenLabs](https://elevenlabs.io/pricing/api)

## Spoken lines

Sounds have no words in them; spoken lines are a set of their own. The words are in `app/data/dm-lines.json` and are ours. `tools/voicelines.py` records them in the DM's ElevenLabs voices, into `data/lines`. The same rule holds: the recordings are not put in this repo.

A line's name is speaker, kind and number, so a new one goes at the end of its list. Words in square brackets tell the voice how to say it; the app does not show them.
