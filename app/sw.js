/**
 * Service worker - makes Toon Anvil work with no server and no network.
 *
 * Strategy differs by what is being fetched:
 *   app source (js/css/html)  network-first, cache fallback
 *   data + fonts              cache-first   (immutable between releases)
 *   /api/*                    network-only  (live data; must never be stale)
 *
 * Source is network-FIRST on purpose. Cache-first is the obvious choice for a
 * PWA and it is wrong here: after `git pull` the browser keeps serving the old
 * modules until some later load happens to refresh them, so a user reports a
 * bug that was already fixed and nothing you tell them to do resolves it.
 * Costing one conditional request per module while online is a good trade for
 * never running yesterday's code. Offline still works - the cache is the
 * fallback, not the primary.
 *
 * The compendium is ~1.7 MB of SRD JSON. Precaching it is the difference
 * between "installed" and "actually usable on a train".
 */

// The cache name IS the release version, mirrored from /VERSION at the repo
// root (this is a classic worker, so it cannot import app/version.js; module
// workers are still missing on older Android WebViews, and the pitch is
// phones on the couch). Bumping the release busts the cache. run.py --check
// and the gym's release suite refuse a sw.js that disagrees with VERSION.
//
// History: this used to be a hand-bumped counter (it reached nine, when the
// compendium went IMMUTABLE and spell-mechanics.json joined the shell).
const VERSION = 'toon-anvil-v3.34.1';

/** Immutable between releases: safe to serve from cache without asking. */
const IMMUTABLE = new RegExp('/(data/fonts|data/compendium|icons|assets/sfx|assets/art|assets/logo)/');
const SHELL = [
  './',
  './index.html',
  './app.js',
  './manifest.webmanifest',
  './icons/forge-32.png',
  './icons/forge-180.png',
  './icons/forge-192.png',
  './ui/design.css',
  './ui/class-themes.css',
  './ui/classes.js',
  './ui/theme.js',
  './ui/kit.js',
  './ui/layers.js',
  './ui/frame.js',
  './ui/forecast.js',
  './ui/commands.js',
  './ui/checks.js',
  './ui/art.js',
  './ui/logo.js',
  './core/itemkind.js',
  './core/life.js',
  './ui/prose.js',
  './ui/life-row.js',
  './ui/clock-row.js',
  './core/passing.js',
  './core/worldtime.js',
  './ui/meter.js',
  './ui/map.js',
  './core/living-map.js',
  './core/map-shape.js',
  './core/map-play.js',
  './core/cast.js',
  './ui/living-map.js',
  './core/grid.js',
  './core/arena-map.js',
  './core/lay.js',
  './core/place-map.js',
  './core/trace.js',
  './modes/dm/scan-guide.js',
  './core/arena-view.js',
  './modes/dm/grid-desk.js',
  './modes/dm/lay-ask.js',
  './modes/dm/lay-tab.js',
  './modes/fight/arena.js',
  './ui/map-drawings.js',
  './ui/living-map.css',
  './tv.html',
  './tv.css',
  './tv.js',
  './ui/cast-live.js',
  './ui/web.js',
  './ui/web.css',
  './ui/handout.js',
  './ui/suggest.js',
  './ui/charts/charts.css',
  './modes/sheet/sheet.css',
  './modes/fight/fight.css',
  './ui/frame.css',
  './ui/frame-story.css',
  './ui/frame-party.css',
  './ui/frame-pack.css',
  './modes/sheet/phone.js',
  './modes/chronicle/phone.js',
  './modes/chronicle/kept.js',
  './modes/rp/phone.js',
  './modes/table/phone.js',
  './modes/pack/phone.js',
  './modes/shop/phone.js',
  './modes/build/build.css',
  './modes/combat/combat.css',
  './ui/charts/index.js',
  './ui/charts/frame.js',
  './ui/charts/edit.js',
  './ui/charts/rows.js',
  './ui/charts/plots.js',
  './ui/charts/things.js',
  './core/chartdata.js',
  './core/formula.js',
  './ui/ribbon.js',
  './ui/crit-tick.js',
  './ui/seats.js',
  './ui/remove-hero.js',
  './ui/backup.js',
  './core/backup-due.js',
  './core/outbox.js',
  './ui/icons.js',
  './ui/beside.js',
  './ui/words.js',
  './ui/cards-live.js',
  './ui/fight-begins.js',
  './ui/quick.js',
  './ui/cards.js',
  './ui/buzz.js',
  './ui/press.js',
  './core/places.js',
  './core/heights.js',
  './core/words.js',
  './core/cards.js',
  './ui/welcome.js',
  './ui/find.js',
  './ui/find-data.js',
  './ui/find-index.js',
  './ui/links.js',
  './ui/find.css',
  './ui/lookas.js',
  './core/store.js',
  './core/db.js',
  './core/events.js',
  './core/derive.js',
  './core/castgear.js',
  './core/twostep.js',
  './core/ready.js',
  './ui/readying.js',
  './ui/spell-links.js',
  './ui/damage-step.js',
  './ui/dice-tray.js',
  './core/tongues.js',
  './ui/tongues.js',
  './core/items.js',
  './core/conditions.js',
  './core/tilts.js',
  './core/given.js',
  './core/laid.js',
  './core/checks.js',
  './core/trade.js',
  './core/social.js',
  './core/scenes.js',
  './core/talkhelp.js',
  './modes/dm/social.js',
  './ui/components/sceneside.js',
  './data/social.json',
  // The DM's: at an open table it is refused here, and a DM's page brings it (keepDmsFiles in core/db.js).
  './data/social-dm.json',
  './core/veil.js',
  './ui/handin.js',
  './ui/scan-steps.js',
  './ui/trade.js',
  './modes/dm/trades.js',
  './core/giving.js',
  './core/hand.js',
  './core/owed.js',
  './data/effects.json',
  './data/words.json',
  './data/made-items.json',
  './core/feats.js',
  './core/levelup.js',
  './core/dice.js',
  './core/rules2024.js',
  './core/engine.js',
  './core/heroacts.js',
  './core/spellcast.js',
  './core/spellread.js',
  './core/spellshelf.js',
  './core/spellwork.js',
  './core/casting.js',
  './core/materials.js',
  './core/sorcery.js',
  './modes/sheet/rollmode.js',
  './modes/sheet/extras.js',
  './modes/sheet/craft.js',
  './core/crafting.js',
  './modes/sheet/agree.js',
  './modes/sheet/cast.js',
  './modes/sheet/heal.js',
  './ui/taps.js',
  './modes/sheet/words.js',
  './modes/sheet/use.js',
  './modes/sheet/marks.js',
  './core/session.js',
  './core/live.js',
  './core/rng.js',
  './core/campaign.js',
  './core/campaign-file.js',
  './core/campaign-works.js',
  './core/campaign-folder.js',
  './core/world-file.js',
  './core/awake.js',
  './core/spoken.js',
  './core/tablerules.js',
  './core/trackers.js',
  './core/bookrules.js',
  './core/falls.js',
  './ui/counts.js',
  './core/ruledesk.js',
  './core/ruletables.js',
  './core/afflictions.js',
  './core/dangers.js',
  './core/charges.js',
  './core/adventure.js',
  './core/pages.js',
  './core/party.js',
  './core/lacking.js',
  './core/ties.js',
  './core/quests.js',
  './core/calendar.js',
  './core/calendar-text.js',
  './core/timeline.js',
  './core/world-history.js',
  './core/history-use.js',
  './core/realm.js',
  './core/world-land.js',
  './core/strikes.js',
  './core/book-world.js',
  './core/people-found.js',
  './core/book-answers.js',
  './core/read-aloud.js',
  './core/crossrefs.js',
  './core/spellings.js',
  './core/misread.js',
  './core/moves.js',
  './core/moves-words.js',
  './core/reveal.js',
  './core/regard.js',
  './core/ripples.js',
  './core/suggestions.js',
  './core/weather.js',
  './core/shelf.js',
  './core/books-read.js',
  './homebrew/effects.js',
  './homebrew/ingest.js',
  './homebrew/friend-words.js',
  './homebrew/mapping.js',
  './homebrew/live.js',
  './homebrew/ask-check.js',
  './homebrew/ask-place.js',
  './homebrew/ask-rules.js',
  './homebrew/ask-ui.js',
  './homebrew/scraper.js',
  './homebrew/shallow.js',
  './homebrew/homebrew-ui.js',
  './homebrew/door.js',
  './homebrew/correct.js',
  './homebrew/origin.js',
  './homebrew/class.js',
  './homebrew/class-review.js',
  './homebrew/read-file.js',
  './homebrew/read-json.js',
  './homebrew/reader.js',
  './homebrew/leftovers.js',
  './homebrew/levels.js',
  './homebrew/blocks.js',
  './homebrew/rules.js',
  './homebrew/rule-form.js',
  './homebrew/balance.js',
  './homebrew/talk-score.js',
  './homebrew/addall.js',
  './homebrew/spell-in.js',
  './homebrew/stands.js',
  './homebrew/book-page.js',
  './homebrew/balance-ui.js',
  './homebrew/balance-lanes.js',
  './homebrew/balance-worker.js',
  './homebrew/spell-power.js',
  './homebrew/spell-power-numbers.js',
  './homebrew/homebrew.css',
  './modes/build/build.js',
  './modes/build/steps.js',
  './modes/build/second-class.js',
  './modes/now/now.js',
  './modes/fight/fight.js',
  './modes/fight/room.js',
  './modes/fight/stage.js',
  './modes/fight/phone.js',
  './core/forecast.js',
  './core/commands.js',
  './core/foemagic.js',
  './core/foeodds.js',
  './modes/pack/pack.js',
  './modes/sheet/sheet.js',
  './modes/sheet/houserules.js',
  './modes/sheet/houserules.css',
  './modes/combat/combat.js',
  './modes/combat/focus.js',
  './modes/shop/shop.js',
  './modes/shop/describe.js',
  './modes/shop/pricing.js',
  './modes/shop/stock.js',
  './modes/shop/market.js',
  './modes/shop/magic.js',
  './modes/shop/making.js',
  './modes/dm/shops.js',
  './modes/dm/drawer.js',
  './modes/dm/drawer-panel.js',
  './modes/dm/spell-maker.js',
  './modes/dm/lines.js',
  './modes/dm/made-here.js',
  './modes/dm/studio.js',
  './modes/dm/map-room.js',
  './modes/dm/map-room.css',
  './modes/dm/map-desk.js',
  './modes/dm/studio-scene.js',
  './core/studio.js',
  './modes/dm/soundboard.js',
  './core/portraits.js',
  './homebrew/picture-ui.js',
  './ui/subclass.js',
  './ui/subclass.css',
  './modes/rp/rp.js',
  './modes/chronicle/chronicle.js',
  './modes/dm/shared.js',
  './modes/dm/stage-mode.js',
  './modes/dm/world-mode.js',
  './modes/dm/book.js',
  './modes/dm/book-data.js',
  './modes/dm/quests.js',
  './modes/dm/calendar.js',
  './modes/dm/days.js',
  './modes/dm/timeline.js',
  './modes/dm/realm.js',
  './modes/dm/realm-here.js',
  './modes/dm/worldhistory.js',
  './modes/dm/history-lines.js',
  './modes/dm/region-history.js',
  './modes/dm/strikes.js',
  './modes/dm/moves.js',
  './modes/dm/news.js',
  './modes/dm/lost-words.js',
  './modes/dm/notes-io.js',
  './modes/dm/notes-io.css',
  './core/markdown.js',
  './core/notes-merge.js',
  './core/zip.js',
  './modes/dm/reveal.js',
  './modes/dm/landing.js',
  './modes/dm/look.js',
  './modes/dm/story-mode.js',
  './modes/dm/setup-mode.js',
  './modes/dm/dm.css',
  './modes/dm/mechanics.js',
  './modes/dm/met.js',
  './modes/dm/rule-form.js',
  './modes/dm/rules-found.js',
  './modes/dm/counting.js',
  './modes/dm/ruletables.js',
  './modes/dm/afflictions.js',
  './modes/dm/dangers.js',
  './modes/dm/marks.js',
  './modes/dm/mechanics.css',
  './modes/dm/deck.js',
  './modes/dm/heights.js',
  './modes/dm/region.js',
  './modes/dm/screen-mode.js',
  './modes/dm/desk-keys.js',
  './modes/dm/draft-keys.js',
  './modes/dm/helper-offers.js',
  './modes/dm/after.js',
  './modes/dm/long-work.js',
  './modes/dm/lots.js',
  './modes/dm/voice.js',
  './modes/dm/helper.js',
  './modes/dm/side.js',
  './modes/dm/row-menu.js',
  './modes/dm/picked.js',
  './modes/dm/fighter.js',
  './modes/dm/herodesk.js',
  './modes/dm/scene-list.js',
  './modes/dm/pause.js',
  './modes/dm/dm-dice.js',
  './modes/dm/fight-bar.js',
  './modes/dm/talk-web.js',
  './modes/dm/screen-parts.js',
  './modes/dm/screen-main.js',
  './modes/dm/bench.js',
  './modes/dm/bring-in.js',
  './modes/dm/world-bring.js',
  './modes/dm/spoken-note.js',
  './modes/dm/get-ready.js',
  './modes/dm/wind-down.js',
  './modes/dm/campaign-acts.js',
  './modes/dm/next-form.js',
  './modes/dm/screen-out.js',
  './modes/dm/tell.js',
  './modes/dm/screen-scene.js',
  './modes/dm/screen-campaign.js',
  './modes/dm/screen.css',
  './modes/dm/desk-fit.css',
  './modes/dm/desk-fit.js',
  './modes/dm/desk-read.js',
  './modes/dm/columns.js',
  './modes/dm/pointing.js',
  './core/book-voice.js',
  './core/book-works.js',
  './core/play-works.js',
  './core/fit.js',
  './core/dice-asks.js',
  './core/screen.js',
  './core/scene-things.js',
  './modes/dm/screen-things.js',
  './modes/dm/screen-model.js',
  './modes/dm/adventure.js',
  './modes/dm/adventure-pages.js',
  './modes/dm/adventure-stands.js',
  './modes/dm/lacking-box.js',
  './modes/dm/crossrefs.js',
  './modes/dm/names-check.js',
  './modes/table/known.js',
  './modes/dm/suggested.js',
  './modes/dm/prep.js',
  './modes/dm/tonight.js',
  './modes/dm/whole-check.js',
  './core/prep.js',
  './core/recap.js',
  './core/nextsession.js',
  './modes/dm/handing.js',
  './modes/dm/board.js',
  './modes/dm/stage.js',
  './modes/dm/world.js',
  './modes/dm/story.js',
  './modes/dm/setup.js',
  './ui/joingate.js',
  './ui/noserver.js',
  './core/combatant.js',
  './core/featurecards.js',
  './core/fight.js',
  './core/arena.js',
  // The balance measure of the Homebrew screen fights with it.
  './sim/distance.js',
  './sim/encounter.js',
  // "Measure balance & playstyle" in Homebrew, which has to work on a train too.
  './sim/campaign.js',
  './sim/newhero.js',
  './sim/written.js',
  './sim/hero.js',
  './sim/foes.js',
  './sim/friends.js',
  './sim/owncampaign.js',
  './sim/tryout.js',
  './sim/tune.js',
  './sim/judge.js',
  './sim/closest.js',
  './sim/ownhero.js',
  './sim/across.js',
  './sim/playguide.js',
  './sim/vectors.js',
  './sim/policy.js',
  './sim/invariants.js',
  './sim/executable.js',
  './sim/measured.js',
  './sim/scales/how-good.js',
  './sim/scales/index.js',
  './sim/scales/subclass.js',
  './sim/scales/subclass-numbers.js',
  './sim/fitted.js',
  './sim/engine.js',
  './sim/corpus.js',
  './sim/social.js',
  './sim/social-worth.js',
  './modes/dm/runner.js',
  './modes/dm/fightdesk.js',
  './modes/dm/lanes.js',
  './modes/dm/party.js',
  './modes/dm/packdesk.js',
  './core/packhand.js',
  './modes/dm/callit.js',
  './modes/dm/hidden.js',
  './modes/dm/loot.js',
  './modes/dm/panels.js',
  './modes/dm/whose-people.js',
  './modes/dm/generators.js',
  './modes/settings/settings.js',
  './modes/settings/credits.js',
  './modes/settings/lines.js',
  './modes/settings/sounds.js',
  './modes/table/table.js',
  './modes/table/board.js',
  './modes/table/notes.js',
  './modes/table/bounce.js',
  './modes/table/timeline.js',
  './ui/timeline.js',
  './modes/table/heard.js',
  './modes/table/recap.js',
  './modes/table/next.js',
  './modes/table/shared.css',
  './modes/chronicle/recap.js',
  './modes/chronicle/marks.js',
  './modes/chronicle/readers.js',
  './core/providers.js',
  // The runtime modules that had grown up unlisted - found by diffing every
  // app/**/*.js import against this shell, the same way chart.js and
  // pricing.js were found missing when the Deck landed. Network-first like
  // all source (see the header): a pulled fix must be the code that runs on
  // the next load, so none of these is IMMUTABLE.
  './core/audio.js',
  './core/beds.js',
  './core/sfx.js',
  './core/ownbeds.js',
  './core/speak.js',
  './core/deeds.js',
  './core/export.js',
  './core/sheetread.js',
  './core/sheetwords.js',
  './core/sheetplaces.js',
  './core/fitrules.js',
  './core/handins.js',
  './core/transfer.js',
  './core/pregen.js',
  './version.js',
  './audio/voice-worklet.js',
  './ui/soundtoggle.js',
  './ui/deeds-desk.js',
  './ui/moments.js',
  './ui/qr.js',
  './ui/vendor/qrcodegen.js',
  './ui/components/dicerail.js',
  './ui/components/liveside.js',
  './ui/components/checkside.js',
  './ui/components/fightside.js',
  './ui/components/rollcard.js',
  './ui/components/effects.js',
  './ui/components/effects.css',
  './modes/dm/founding.js',
  './modes/lobby/lobby.js',
  './modes/lobby/close.js',
  './modes/lobby/begin.js',
  './modes/lobby/invite.js',
  './modes/settings/connectors-panel.js',
  './modes/settings/keys.js',
  './modes/settings/jobs.js',
  './modes/settings/helpers.js',
  './modes/settings/free.js',
  './homebrew/parse-content.js',
  // Found by the gym's import-graph walk the first time it ran: perf.js is
  // a STATIC import of app.js, so an install that had never loaded it would
  // not boot offline at all, and the three workshop modules are what the
  // Deck and the homebrew screens import. The list is graded against the
  // import graph now, so the next one cannot be forgotten.
  './core/perf.js',
  './homebrew/adapters.js',
  './homebrew/emit-html.js',
  './homebrew/sheet.js',
  './data/dm-lines.json',
  './data/dm-tables.json',
  './data/srd-effects.json',
  './data/table-rules.json',
  './data/rule-tables.json',
  './data/afflictions.json',
  './data/dangers.json',
  './data/feat-effects.json',
  './data/item-effects.json',
  './data/spell-mechanics.json',
  './data/test-campaign.json',
  './data/compendium/classes.json',
  './data/compendium/species.json',
  './data/compendium/backgrounds.json',
  './data/compendium/feats.json',
  './data/compendium/spells.json',
  './data/compendium/monsters.json',
  './data/compendium/equipment.json',
  './data/compendium/magic-items.json',
  './data/compendium/item-charges.json',
  './data/compendium/spell-materials.json',
  './data/compendium/conditions.json',
  './data/compendium/glossary.json',
  './data/compendium/_meta.json',
  './data/fonts/cinzel-700.woff2',
  './data/fonts/alegreya-400.woff2',
  './data/fonts/alegreya-600.woff2',
  './data/fonts/alegreya-italic-400.woff2',
  './data/fonts/plex-mono-400.woff2',
  './data/fonts/plex-mono-600.woff2',
  './data/fonts/alegreya-sans-400.woff2',
  './data/fonts/alegreya-sans-500.woff2',
  './data/fonts/alegreya-sans-700.woff2',
  // One heading face per class look. A page only asks for the face of the
  // class it wears, but a hero can be switched on a train.
  './data/fonts/almendra-700.woff2',
  './data/fonts/grenze-gotisch-600.woff2',
  './data/fonts/im-fell-english-sc-400.woff2',
  './data/fonts/metamorphous-400.woff2',
  './data/fonts/modern-antiqua-400.woff2',
  './data/fonts/new-rocker-400.woff2',
  './data/fonts/pirata-one-400.woff2',
  // The sound-effects pack: seventeen short MP3s and their manifest,
  // under 400 KB together - smaller than one compendium file, and the
  // difference between a table that chimes offline and one that does not.
  './assets/sfx/manifest.json',
  './assets/sfx/dice.mp3',
  './assets/sfx/crit.mp3',
  './assets/sfx/fumble.mp3',
  './assets/sfx/hit.mp3',
  './assets/sfx/heal.mp3',
  './assets/sfx/downed.mp3',
  './assets/sfx/death-tick.mp3',
  './assets/sfx/revive.mp3',
  './assets/sfx/your-turn.mp3',
  './assets/sfx/round.mp3',
  './assets/sfx/session-start.mp3',
  './assets/sfx/table-closed.mp3',
  './assets/sfx/level-up.mp3',
  './assets/sfx/clock-tick.mp3',
  './assets/sfx/clock-strike.mp3',
  './assets/sfx/spell-cast.mp3',
  './assets/sfx/rest-long.mp3',
  './assets/art/backgrounds/acolyte.png',
  './assets/art/backgrounds/criminal.png',
  './assets/art/backgrounds/sage.png',
  './assets/art/backgrounds/soldier.png',
  './assets/art/cards/check.png',
  './assets/art/cards/item.png',
  './assets/art/cards/letter.png',
  './assets/art/cards/level.png',
  './assets/art/cards/note.png',
  './assets/art/cards/save.png',
  './assets/art/cards/talk.png',
  './assets/art/cards/trade.png',
  './assets/art/cards/turn.png',
  './assets/art/cards/word.png',
  './assets/art/class/barbarian.png',
  './assets/art/class/bard.png',
  './assets/art/class/cleric.png',
  './assets/art/class/druid.png',
  './assets/art/class/fighter.png',
  './assets/art/class/monk.png',
  './assets/art/class/paladin.png',
  './assets/art/class/ranger.png',
  './assets/art/class/rogue.png',
  './assets/art/class/sorcerer.png',
  './assets/art/class/warlock.png',
  './assets/art/class/wizard.png',
  './assets/art/coins/copper.png',
  './assets/art/coins/electrum.png',
  './assets/art/coins/gold.png',
  './assets/art/coins/platinum.png',
  './assets/art/coins/silver.png',
  './assets/art/conditions/blinded.png',
  './assets/art/conditions/charmed.png',
  './assets/art/conditions/deafened.png',
  './assets/art/conditions/exhaustion.png',
  './assets/art/conditions/frightened.png',
  './assets/art/conditions/grappled.png',
  './assets/art/conditions/incapacitated.png',
  './assets/art/conditions/invisible.png',
  './assets/art/conditions/paralyzed.png',
  './assets/art/conditions/petrified.png',
  './assets/art/conditions/poisoned.png',
  './assets/art/conditions/prone.png',
  './assets/art/conditions/restrained.png',
  './assets/art/conditions/stunned.png',
  './assets/art/conditions/unconscious.png',
  './assets/art/deeds/book.png',
  './assets/art/deeds/boot.png',
  './assets/art/deeds/campfire.png',
  './assets/art/deeds/chest.png',
  './assets/art/deeds/coins.png',
  './assets/art/deeds/crown.png',
  './assets/art/deeds/die.png',
  './assets/art/deeds/dragon.png',
  './assets/art/deeds/hands.png',
  './assets/art/deeds/heart.png',
  './assets/art/deeds/key.png',
  './assets/art/deeds/moon.png',
  './assets/art/deeds/mountain.png',
  './assets/art/deeds/scroll.png',
  './assets/art/deeds/shield.png',
  './assets/art/deeds/skull.png',
  './assets/art/deeds/star.png',
  './assets/art/deeds/sword.png',
  './assets/art/empty/empty-pack.png',
  './assets/art/empty/no-hero.png',
  './assets/art/empty/no-party.png',
  './assets/art/empty/no-record.png',
  './assets/art/empty/no-shop.png',
  './assets/art/empty/no-spells.png',
  './assets/art/empty/no-words.png',
  './assets/art/empty/nobody-met.png',
  './assets/art/first/hero-door.png',
  './assets/art/first/waiting.png',
  './assets/art/first/welcome.png',
  './assets/art/items/amulet.png',
  './assets/art/items/armor-heavy.png',
  './assets/art/items/armor-light.png',
  './assets/art/items/armor-medium.png',
  './assets/art/items/arrows.png',
  './assets/art/items/axe.png',
  './assets/art/items/book.png',
  './assets/art/items/bottle.png',
  './assets/art/items/bow.png',
  './assets/art/items/cloak.png',
  './assets/art/items/clothes.png',
  './assets/art/items/crossbow.png',
  './assets/art/items/dagger.png',
  './assets/art/items/greatsword.png',
  './assets/art/items/hammer.png',
  './assets/art/items/instrument.png',
  './assets/art/items/lantern.png',
  './assets/art/items/pack.png',
  './assets/art/items/potion.png',
  './assets/art/items/rations.png',
  './assets/art/items/ring.png',
  './assets/art/items/rod.png',
  './assets/art/items/rope.png',
  './assets/art/items/scroll.png',
  './assets/art/items/shield.png',
  './assets/art/items/sling.png',
  './assets/art/items/spear.png',
  './assets/art/items/staff.png',
  './assets/art/items/sword.png',
  './assets/art/items/tools.png',
  './assets/art/items/trinket.png',
  './assets/art/items/wand.png',
  './assets/art/fights/hall.png',
  './assets/art/fights/swamp.png',
  './assets/art/fights/town.png',
  './assets/art/lands/arctic.png',
  './assets/art/lands/coast.png',
  './assets/art/lands/desert.png',
  './assets/art/lands/forest.png',
  './assets/art/lands/graveyard.png',
  './assets/art/lands/mountain.png',
  './assets/art/lands/planes.png',
  './assets/art/lands/swamp.png',
  './assets/art/lands/town.png',
  './assets/art/lands/underground.png',
  './assets/art/moments/back-up.png',
  './assets/art/moments/down.png',
  './assets/art/moments/level-up.png',
  './assets/art/moments/long-rest.png',
  './assets/art/moments/session-begins.png',
  './assets/art/moments/short-rest.png',
  './assets/art/pins/faction.png',
  './assets/art/pins/party.png',
  './assets/art/pins/person.png',
  './assets/art/pins/place.png',
  './assets/art/pins/quest.png',
  './assets/art/rolls/inspiration.png',
  './assets/art/rolls/natural-1.png',
  './assets/art/rolls/natural-20.png',
  './assets/art/schools/abjuration.png',
  './assets/art/schools/conjuration.png',
  './assets/art/schools/divination.png',
  './assets/art/schools/enchantment.png',
  './assets/art/schools/evocation.png',
  './assets/art/schools/illusion.png',
  './assets/art/schools/necromancy.png',
  './assets/art/schools/transmutation.png',
  './assets/art/shops/alchemist.png',
  './assets/art/shops/arcane.png',
  './assets/art/shops/general.png',
  './assets/art/shops/smith.png',
  './assets/art/species/dragonborn-female.png',
  './assets/art/species/dragonborn-male.png',
  './assets/art/species/dwarf-female.png',
  './assets/art/species/dwarf-male.png',
  './assets/art/species/elf-female.png',
  './assets/art/species/elf-male.png',
  './assets/art/species/gnome-female.png',
  './assets/art/species/gnome-male.png',
  './assets/art/species/goliath-female.png',
  './assets/art/species/goliath-male.png',
  './assets/art/species/halfling-female.png',
  './assets/art/species/halfling-male.png',
  './assets/art/species/human-female.png',
  './assets/art/species/human-male.png',
  './assets/art/species/orc-female.png',
  './assets/art/species/orc-male.png',
  './assets/art/species/tiefling-female.png',
  './assets/art/species/tiefling-male.png',
  './assets/logo/forge-mark-dm.svg',
  './assets/logo/forge-mark-player.svg',
  './assets/logo/forge-stacked-player-light.svg',
  './assets/logo/forge-stacked-player.svg',
  './assets/logo/forge-words-dm-light.svg',
  './assets/logo/forge-words-dm.svg',
  './assets/logo/forge-words-player-light.svg',
  './assets/logo/forge-words-player.svg',
];

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(VERSION);
    // What the page has just loaded lies in the browser under the mark of this version,
    // and what an older worker kept says what it is by its ETag. So neither is sent again.
    const page = await fetch('./index.html', { cache: 'no-cache' }).then((r) => r.text()).catch(() => '');
    const mark = /\/~[0-9a-f]{12}\//.exec(page)?.[0] || '';
    const get = async (url) => {
      const old = await caches.match(new URL(url, self.location).href);
      const tag = old?.headers.get('ETag');
      if (tag) {
        const now = await fetch(url, { cache: 'no-store', headers: { 'If-None-Match': tag } });
        return now.status === 304 ? old : now;
      }
      const marked = mark && !/^\.\/((index\.html)?$|icons\/|assets\/)/.test(url);      // pictures are named from the page, without the mark
      return fetch(marked ? url.replace('./', `.${mark}`) : url, { cache: marked ? 'default' : 'no-cache' });
    };
    // addAll is atomic - one 404 would reject the whole install and leave the
    // app permanently uninstallable, so add individually and tolerate misses.
    await Promise.all(SHELL.map(async (url) => {
      // Asked for three times: one lost file here was a screen that would not
      // open offline, and nobody hears of it until they are on the train.
      for (let left = 3; left; left -= 1) {
        try {
          const got = await get(url);
          if (!got.ok) throw new Error(`${got.status}`);
          await cache.put(new URL(url, self.location).href, got);
          return;
        } catch (err) {
          if (left === 1) console.warn('[sw] could not precache', url, err);
          else await new Promise((r) => { setTimeout(r, 700); });
        }
      }
    }));
    self.skipWaiting();
    // Asked again once it is installed. Now and then, on a busy machine, the
    // browser forgets the first one: the old worker stays, the new one waits
    // behind it, and a reload hangs. Not awaited, or it would never be installed.
    for (const ms of [1000, 4000, 12000]) setTimeout(() => self.skipWaiting(), ms);
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

// The server puts a mark of the version in front of a file's address (marked_page in
// serve.py), and the browser keeps what it got there. Here a file has one name, the
// plain one: with the mark, each version would leave a whole app behind.
const plain = (url) => url.href.split(/[?#]/)[0].replace(/\/~[0-9a-f]{12}\//, '/');

// Kept, it still says under which mark it came, and the browser would look for what a
// module imports beside that. An update leaves most files as they were, so that is an
// older mark than the page's. Without an address of its own it has the one it is asked by.
const bare = (r) => new Response(r.body, { status: r.status, statusText: r.statusText, headers: r.headers });

// A request that is never answered holds the page that asked, and the browser does not let
// the next version take over while one is open. So after a while the kept copy will do, and
// a file that is not kept is a lost one, which whoever wants it asks for again.
const SLOW = 20000;
const LOST = 40000;
async function fromServer(request) {
  const asked = fetch(request);
  // A module of this version is never answered with that of another: the two would not fit together.
  const markOf = (at) => /\/~([0-9a-f]{12})\//.exec(at || '')?.[1];
  const mark = markOf(request.url);
  if (mark && markOf((await caches.match(plain(new URL(request.url))))?.url) !== mark) return asked;
  const after = (ms) => new Promise((done) => { setTimeout(done, ms, null); });
  const soon = await Promise.race([asked, after(SLOW)]);
  if (soon) return soon;
  const kept = await caches.match(plain(new URL(request.url)), { ignoreSearch: true });
  const late = kept ? null : await Promise.race([asked, after(LOST - SLOW)]);
  if (late) return late;
  asked.catch(() => {});
  throw new Error(`no answer for ${request.url}`);
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // Live data must never come from cache, or you would edit a character and
  // watch the old one come back.
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/samples/')) {
    return;
  }

  // An explicit cache-buster must actually bust the cache. Matching with
  // ignoreSearch:true strips the query string, so "?v=123" would silently
  // return the stale entry - which makes it impossible to load an updated
  // module without unregistering the worker entirely.
  if (url.search) {
    event.respondWith((async () => {
      try {
        const fresh = await fromServer(request);
        if (fresh.ok) {
          // Store under the bare URL so the next plain request gets the new file.
          (await caches.open(VERSION)).put(plain(url), fresh.clone());
        }
        return fresh;
      } catch {
        const fallback = await caches.match(plain(url));
        if (fallback) return bare(fallback);
        throw new Error(`offline and ${url.pathname} is not cached`);
      }
    })());
    return;
  }

  // Fonts, icons, sfx and the compendium do not change except at release, so
  // here the cache IS the answer: no request goes out at all, not even a
  // conditional one.
  //
  // This used to return the cached copy and then re-fetch the file in the
  // background to "stay fresh". That was ~1.7 MB of SRD JSON and fonts pulled
  // on EVERY load, forever, to overwrite bytes with identical bytes. It could
  // not have found anything: the cache name IS the release version and
  // `activate` deletes every cache that is not the current one, so a hit here
  // provably came from this release. There was nothing to refresh.
  //
  // If one of these files really does change without a release, there are two
  // ways back and both already exist: any query string skips this branch and
  // re-fetches (see the cache-buster above), and bumping VERSION drops the
  // whole cache on the next activate.
  if (IMMUTABLE.test(url.pathname)) {
    event.respondWith((async () => {
      const cached = await caches.match(plain(url), { ignoreSearch: true });
      if (cached) return bare(cached);
      const response = await fromServer(request);
      if (response.ok) (await caches.open(VERSION)).put(plain(url), response.clone());
      return response;
    })());
    return;
  }

  // Everything else - all app source - is network-first.
  event.respondWith((async () => {
    try {
      const response = await fromServer(request);
      if (response.ok) {
        (await caches.open(VERSION)).put(plain(url), response.clone());
      }
      return response;
    } catch (err) {
      const cached = await caches.match(plain(url), { ignoreSearch: true });
      if (cached) return bare(cached);
      // Navigation offline with nothing cached: serve the shell.
      if (request.mode === 'navigate') {
        const shell = await caches.match('./index.html');
        if (shell) return bare(shell);
      }
      throw err;
    }
  })());
});
