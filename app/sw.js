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
const VERSION = 'toon-anvil-v3.14.0';

/** Immutable between releases: safe to serve from cache without asking. */
const IMMUTABLE = new RegExp('/(data/fonts|data/compendium|icons|assets/sfx)/');
const SHELL = [
  './',
  './index.html',
  './app.js',
  './manifest.webmanifest',
  './icons/icon.svg',
  './ui/design.css',
  './ui/class-themes.css',
  './ui/classes.js',
  './ui/theme.js',
  './ui/kit.js',
  './ui/prose.js',
  './ui/map.js',
  './ui/web.js',
  './ui/web.css',
  './ui/handout.js',
  './ui/suggest.js',
  './ui/charts/charts.css',
  './modes/sheet/sheet.css',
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
  './ui/icons.js',
  './ui/beside.js',
  './ui/words.js',
  './ui/cards-live.js',
  './ui/quick.js',
  './ui/cards.js',
  './core/places.js',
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
  './core/items.js',
  './core/conditions.js',
  './core/tilts.js',
  './core/given.js',
  './core/laid.js',
  './core/checks.js',
  './core/trade.js',
  './core/social.js',
  './core/scenes.js',
  './modes/dm/social.js',
  './ui/components/sceneside.js',
  './data/social.json',
  './core/veil.js',
  './ui/trade.js',
  './modes/dm/trades.js',
  './core/giving.js',
  './core/hand.js',
  './core/owed.js',
  './data/effects.json',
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
  './core/session.js',
  './core/live.js',
  './core/rng.js',
  './core/campaign.js',
  './core/charges.js',
  './core/adventure.js',
  './core/pages.js',
  './core/ties.js',
  './core/quests.js',
  './core/calendar.js',
  './core/calendar-text.js',
  './core/timeline.js',
  './core/strikes.js',
  './core/reveal.js',
  './core/regard.js',
  './core/ripples.js',
  './core/suggestions.js',
  './core/weather.js',
  './core/shelf.js',
  './homebrew/effects.js',
  './homebrew/ingest.js',
  './homebrew/mapping.js',
  './homebrew/live.js',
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
  './homebrew/levels.js',
  './homebrew/blocks.js',
  './homebrew/rules.js',
  './homebrew/rule-form.js',
  './homebrew/balance.js',
  './homebrew/balance-ui.js',
  './homebrew/balance-lanes.js',
  './homebrew/balance-worker.js',
  './homebrew/spell-power.js',
  './homebrew/spell-power-numbers.js',
  './homebrew/homebrew.css',
  './modes/build/build.js',
  './modes/now/now.js',
  './modes/pack/pack.js',
  './modes/sheet/sheet.js',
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
  './modes/dm/soundboard.js',
  './core/portraits.js',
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
  './modes/dm/strikes.js',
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
  './modes/dm/deck.js',
  './modes/dm/screen-mode.js',
  './modes/dm/desk-keys.js',
  './modes/dm/side.js',
  './modes/dm/row-menu.js',
  './modes/dm/screen-parts.js',
  './modes/dm/screen-main.js',
  './modes/dm/screen-scene.js',
  './modes/dm/screen-campaign.js',
  './modes/dm/screen.css',
  './core/screen.js',
  './core/scene-things.js',
  './modes/dm/screen-things.js',
  './modes/dm/screen-model.js',
  './modes/dm/adventure.js',
  './modes/dm/adventure-pages.js',
  './modes/table/known.js',
  './modes/dm/suggested.js',
  './modes/dm/prep.js',
  './modes/dm/tonight.js',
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
  './core/fight.js',
  // The balance measure of the Homebrew screen fights with it.
  './sim/encounter.js',
  // "Measure balance & playstyle" in Homebrew, which has to work on a train too.
  './sim/campaign.js',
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
  './sim/engine.js',
  './sim/corpus.js',
  './modes/dm/runner.js',
  './modes/dm/fightdesk.js',
  './modes/dm/party.js',
  './modes/dm/callit.js',
  './modes/dm/hidden.js',
  './modes/dm/loot.js',
  './modes/dm/panels.js',
  './modes/dm/whose-people.js',
  './modes/dm/generators.js',
  './modes/settings/settings.js',
  './modes/table/table.js',
  './modes/table/board.js',
  './modes/table/notes.js',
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
  './core/speak.js',
  './core/deeds.js',
  './core/export.js',
  './core/transfer.js',
  './core/pregen.js',
  './version.js',
  './audio/voice-worklet.js',
  './ui/soundtoggle.js',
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
  './modes/settings/connectors-panel.js',
  './modes/settings/keys.js',
  './modes/settings/jobs.js',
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
  './data/dm-tables.json',
  './data/srd-effects.json',
  './data/feat-effects.json',
  './data/item-effects.json',
  './data/spell-mechanics.json',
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
];

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(VERSION);
    // addAll is atomic - one 404 would reject the whole install and leave the
    // app permanently uninstallable, so add individually and tolerate misses.
    await Promise.all(SHELL.map(async (url) => {
      // Asked for three times: one lost file here was a screen that would not
      // open offline, and nobody hears of it until they are on the train.
      // no-cache asks the server about every file, so an old one cannot stay,
      // and what the page has just loaded is not sent a second time.
      for (let left = 3; left; left -= 1) {
        try { await cache.add(new Request(url, { cache: 'no-cache' })); return; } catch (err) {
          if (left === 1) console.warn('[sw] could not precache', url, err);
          else await new Promise((r) => { setTimeout(r, 700); });
        }
      }
    }));
    self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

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
        const fresh = await fetch(request);
        if (fresh.ok) {
          // Store under the bare URL so the next plain request gets the new file.
          (await caches.open(VERSION)).put(new Request(url.pathname), fresh.clone());
        }
        return fresh;
      } catch {
        const fallback = await caches.match(url.pathname);
        if (fallback) return fallback;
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
      const cached = await caches.match(request, { ignoreSearch: true });
      if (cached) return cached;
      const response = await fetch(request);
      if (response.ok) (await caches.open(VERSION)).put(request, response.clone());
      return response;
    })());
    return;
  }

  // Everything else - all app source - is network-first.
  event.respondWith((async () => {
    try {
      const response = await fetch(request);
      if (response.ok) {
        (await caches.open(VERSION)).put(request, response.clone());
      }
      return response;
    } catch (err) {
      const cached = await caches.match(request, { ignoreSearch: true });
      if (cached) return cached;
      // Navigation offline with nothing cached: serve the shell.
      if (request.mode === 'navigate') {
        const shell = await caches.match('./index.html');
        if (shell) return shell;
      }
      throw err;
    }
  })());
});
