# Action plan: helpers for the DM, from the smallest model to the largest, and free tools

Written 2026-12-29, against 3.17.0. It follows [ACTION-PLAN-DM-LIFE.md](ACTION-PLAN-DM-LIFE.md)
and puts the helpers into that layout. **Nothing here is built.** Drawings 10 to 12 of
[DM-LAYOUT.html](DM-LAYOUT.html).

The aim in one line: at each step of a campaign's life the DM is offered **the few things a model
or a free program can do right now**, with the price and what leaves the computer said before
anything is sent.

## 1. What the app has already

More than the screen shows. This plan builds on it and replaces none of it.

| There today | What it does |
|---|---|
| Keys in Settings | Anthropic, OpenAI, OpenRouter, ElevenLabs, Retro Diffusion, Freesound, and Ollama with no key |
| A list of works | Fifteen kinds of work, each with the services that may do it |
| Two kinds of content | Work on your own or a book's words goes only to a model on this computer. Work on nothing of yours may go to a service |
| A price before the press, a ledger after | Every call is counted, with a spending cap |
| The list of models | Asked from the service, so a new model shows without a new version of the app |
| Drafts | What a model writes is marked and waits until the DM keeps it |

What is missing: **one model does every work**, whichever was typed into Settings. The work on a
book's words can only use a model on this computer. And the offers are scattered over buttons on
six screens.

## 2. Five rungs, and what each is for

One ladder. The DM sees the names on the left; the model behind each can be changed in Settings.

| Rung | Model at the start | For a million words in / out | Good for | Not for |
|---|---|---|---|---|
| **Here** | The model in Ollama on this computer | Free | Anything, when nothing may leave the computer | Speed, and long books on a small computer |
| **Quick** | Claude Haiku 5.5 | $0.10 / $0.50 | The middle of play: an answer in a breath | Judging a whole chapter |
| **Steady** | Claude Sonnet 5.6 | $2 / $10 | Preparing: filling what is open, ideas, the recap | The middle of a fight |
| **Deep** | Claude Opus 5.6 | $4 / $20 | Hard reading: pages that are pictures, a messy book | Small things. It costs forty times Quick |
| **Deepest** | Claude Fable 5.2 | $8 / $40 | The whole campaign at once, a few times in its life | Anything with a player waiting. One answer can take minutes |

Prices are per million tokens, a token being about three quarters of a word, as listed on
2026-12-10. The app shows its own, newer list at each press.

**What a press costs, roughly.** Worked out from those prices.

| Work | Goes in | Quick | Steady | Deep | Deepest |
|---|---|---|---|---|---|
| A line for a person | A page of notes | under a tenth of a cent | a third of a cent | under 1¢ | 1¢ |
| Fill one open thing | The scene | under a tenth of a cent | half a cent | 1¢ | 2¢ |
| The recap of a session | The evening's record | a fifth of a cent | 3¢ | 5¢ | 10¢ |
| Read a book of 100 pages | The book | 1¢ | 16¢ | 32¢ | 64¢ |
| Ask again about the same book | The book, remembered | a tenth of a cent | 2¢ | 3¢ | 6¢ |

Two things follow. **Quick is nearly free**, so in play the app can offer it without a second
thought. And **a book asked about twice costs a tenth the second time**, if it is sent the same
way each time. So the book is sent first and whole, and the question after it.

## 3. The works, by the step of the campaign

Each has a rung to start on. The DM may move any one a rung up or down for a single press.

| Step | Work | Rung | Leaves the computer |
|---|---|---|---|
| Bring in | Find entries the reader missed | Quick | Lines of the book |
| Bring in | Read pages that are pictures of text | Deep, or a free program (section 5) | Pictures of pages |
| Bring in | Sort a messy book into chapters and scenes | Deep | The book |
| Get ready | Fill what a scene leaves open | Steady | The scene |
| Get ready | Fill a whole chapter | Steady | The chapter |
| Get ready | Read the whole book for holes: a person never named, a door that leads nowhere | Deep | The book |
| Get ready | Fit the book to this party: their level, their number | Steady, checked by the app's own sums | The scene's fights |
| Play | What a person says next | Quick | Their notes, the last lines |
| Play | A name, a rumour, a shop sign | Quick | Nothing of yours |
| Play | A rule in plain words | Here or Quick | Nothing of yours |
| Play | The party did what the book did not plan: three ways on | Steady | The scene |
| After a session | The recap | Steady | The evening's record |
| After a session | What changed: who knows what now, which clocks moved | Steady | The record |
| Wind down | What became of each person and faction, a first try | Steady | The record |
| Wind down | Every session checked against the book, and the last word written from it | Deepest | The book and the record |
| Any | A picture of a person, a scene, a map | Retro Diffusion or a model on this computer | A few typed words |
| Any | A sound, a voice | ElevenLabs, Freesound, or the browser's own voices | A few typed words |

**What no model is asked.** Whether a fight is fair: the app works that out itself. A roll.
Anything a player sees without the DM having kept it.

## 4. The rules, which stay as they are

| Rule | In practice |
|---|---|
| Always a press | Nothing is sent when a page opens, a book lands or a session starts |
| Terms first | Which model, about how much, what leaves the computer. The server works the price out again and compares |
| A draft until kept | Marked as from a model, in the place it belongs, with Keep, Another and Throw away |
| Only the DM | Players get no helper and see no draft. The server refuses them |
| A book stays here unless you say so | One switch in Settings, off at the start. With it off, every work on a book's words uses the rung Here |
| A cap | An evening's limit, and a smaller one for a single press. Over it, there is no send button |
| The numbers are the app's | A model may word a thing. Hit points, DCs and prices come from the app or the book, and a draft that changes one is refused |

**One thing to know before the switch is turned on.** Two of the models, the ones behind Deep and
Deepest, are only offered where the company keeps what is sent for up to 30 days. The screen says
so beside the switch. Many books may not be passed on; whether you may send yours is for you to
know.

## 5. Free programs and what the browser gives for nothing

The app downloads nothing and ships none of these. It looks whether a program is there, as it
does for Ollama, and offers its work if so.

| What | For | Free how | How it joins | Take it |
|---|---|---|---|---|
| Ollama | Every rung "Here"; also finding a thing by its meaning, not its letters | Open, MIT | Already joined. One more small model for the finding | Yes |
| The browser's own voices | Reading aloud, a voice for a person | Part of every browser | Already there | Yes |
| The browser's second window | The window for the players of the DM plan | Part of every browser | Nothing to install | With that step |
| The browser keeping the screen awake | The laptop does not go dark at the table | Part of every browser | Nothing to install | Yes |
| The browser writing into a folder you pick | The file of one campaign, saved where you say, each night | Part of some browsers | Nothing to install. A plain download elsewhere | Yes |
| whisper.cpp | The DM speaks a note and it is written down | Open, MIT | A program beside the app, found if running | Yes, for the DM's own voice only |
| Kokoro | Better voices with no service | Open, Apache 2.0 | A program beside the app | Later |
| Piper | The same | Its old form is MIT and no longer kept up. Its new form is GPL | Only as a program beside the app, never inside it | No, Kokoro instead |
| Tesseract | Reading pages that are pictures, with no model | Open, Apache 2.0, to be checked | In the book reader, which is the other session's work | Ask that session |
| A fantasy map maker that runs in the browser | A world made there becomes the top height of the Campaign tab: regions, who holds them, towns | Open, MIT by its own pages, to be checked | The DM saves its file and drops it on the Screen | Yes |
| A one-page dungeon maker | A map for a place | Its pictures may be used freely. Its data file has no written terms | The picture as a map. The rooms from the file, if they read | The picture, yes |
| A notes program that reads folders of text | The world, read and searched outside the app | Free to use | The app's export already fits it | Nothing to build |
| A model for pictures on this computer | Portraits and scenes with no service | Open | Already joined | Yes |

**Left out, and why.**

- Sites with monsters and spells beyond the free rules. The app holds only the free rules, by
  your own rule.
- Sites that make things but offer no way in for a program.
- Music sites. Their sound is not ours to pass on, and sound stays out of the app.
- Recording the table to write the recap. It can be done with the same free program, but it
  records people, so it is a choice for you in section 9.

## 6. Where it is on the screen

**One card, one place.** "The helper" stands at the top of the side column on every tab, and in
the third column on a wide screen. `A` puts the hand in it.

| Part | What it is |
|---|---|
| Three offers at most | The works of section 3 that fit this step, this tab and this scene. Each line says the rung, about what it costs and what leaves the computer |
| The box | A question in the DM's own words, about what is on the screen |
| Under the card | The ways with no service: the model on this computer, and the app's own lines |
| In the top bar | What was spent tonight, and the limit |

**In a session** only Quick and Here are offered, so nothing takes longer than a breath. The
other rungs are one press away under "More" and say how long they take. **Out of a session** all
rungs are offered.

**What comes back** stands where it belongs, not in the card: an open thing is filled in its
scene, a line is beside the talk, a fate is in the list of fates. It is marked as a draft, says
which rung made it, in how long, for how much, and from what. Three keys: `Enter` keeps,
`R` asks again, `Esc` throws away.

**A long work** runs in the server, not in the page. The life row says "The helper is reading:
chapter 3 of 4", the DM goes on working, and a notice says when it is done. Stop is always there.
Big works that are in no hurry can be sent overnight at half the price.

**Settings, Helpers** (drawing 12): the five rungs and the model behind each, the limits, the
switch for books, the keys, and the free programs found on this computer.

| Step of the campaign | The three offers, for example |
|---|---|
| Bring in | Read the 2 pages that are pictures. Find entries the reader missed. Sort the book into scenes |
| Get ready | Fill the 2 open things. Fill the whole chapter. Read the whole book for holes |
| Play, a talk | What she says next. A name. A rule in plain words |
| Play, a fight | What this foe does next. A rule in plain words. A cry or a taunt |
| Play, on the road | What they meet. A name for the inn. Three ways on |
| After a session | The recap. What changed. What to prepare next |
| Wind down | What became of them. The last word. The whole campaign checked |

## 7. For whoever builds it

- **The calls stay as they are made today**, plain web requests from `tools/connectors.py`. The
  app installs no packages, and its checks run with none. Using the company's own library would
  be a new dependency and is a choice in section 9.
- **A rung is a row in the catalogue**, not code: a list of services and models in order, the
  first that has a key wins. A work names its rung. The DM's choice for one press overrides it.
- **How hard a model thinks is set for each work.** Today every call asks for the least. Quick
  works keep that. Reading a book for holes asks for more. The newest models cannot have thinking
  turned off, and the smallest and the two middle ones start at a middle setting unless told.
- **A book is sent first and marked to be remembered**, the question last. The count of
  remembered words in the answer says whether it worked; the ledger prices them apart. Nothing
  that changes, no clock and no id, goes before the book.
- **An answer that picks is asked for as a pick**: a line number, a kind, one of a list. The
  service can hold the model to a form. An answer cut short, refused, or not in the form is
  thrown away whole and said so.
- **Pages that are pictures go as the pages themselves**, up to 600 pages or 32 megabytes a
  call.
- **Long answers are read as they come**, so a work of minutes does not time out, and Stop
  ends it.
- **Overnight works go as one batch** at half the price and are matched back by a name the app
  gave each, never by their order.
- **A model that declines** is a normal answer, not a fault. The app says so, charges what the
  service charged, and offers the next rung down.
- **Every new work is refused to players** on the server, and every new field on a campaign is
  taken out of the players' copy, each with a test.

## 8. The order to build it

It joins the steps of the DM plan. H1 can be built before any of them.

| Step | What | With |
|---|---|---|
| H1 | The five rungs in the catalogue and in Settings. How hard a model thinks, by work. The two limits. The ledger pricing remembered words | Before D1 |
| H2 | The helper card and the meter in the top bar. Drafts with Keep, Another, Throw away and their keys | D1 |
| H3 | Bring in and Get ready: fill a scene, a chapter; read the book for holes. The switch for books. The book sent to be remembered | D2 |
| H4 | Play: a line, a name, a rule, three ways on. After a session: the recap, what changed | D4, D5 |
| H5 | Long works in the server, overnight works, the whole campaign checked, the fates and the last word | D6 |
| H6 | Free things: the screen kept awake, the folder for the campaign's file, the map maker's file dropped in, the DM's spoken notes | D3, D6 |

## 9. For you to decide

1. **Who picks the model.** Planned: the app by the kind of work, you may change any one press.
2. **Books to a service.** Planned: off at the start, one switch, and the screen says what is
   kept and for how long.
3. **The limits at the start.** Planned: one dollar an evening, 25 cents a press.
4. **Recording the table for the recap.** Planned: no. Only the DM's own spoken notes.
5. **Which free programs.** Planned: those marked Yes in section 5.
6. **The company's own library for the calls.** Planned: no, the app stays without packages.

## Sources

Licences and terms of the free programs were looked up on 2026-12-29. Those marked "to be
checked" were not confirmed from the program's own pages.

- [Piper, the new form](https://github.com/OHF-Voice/piper1-gpl/releases) and
  [its voices](https://huggingface.co/rhasspy/piper-voices/blob/main/README.md)
- [The fantasy map maker](https://github.com/Azgaar/Fantasy-Map-Generator) and
  [what it can save](https://github-wiki-see.page/m/Azgaar/Fantasy-Map-Generator/wiki/GIS-data-export)
- [The one-page dungeon maker](https://watabou.itch.io/one-page-dungeon)
- [A list of speech programs with their licences](https://d-central.tech/local-voice-ai-models/)
