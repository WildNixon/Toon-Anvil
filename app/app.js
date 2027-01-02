/**
 * Toon Anvil shell: boot, mode routing, chrome.
 *
 * Modes are lazily imported so opening the app doesn't parse the DM screen or
 * the shop generator. Each mode module exports `render(container)` and may
 * export `title`.
 */

import { initDb, db, changeRecord, compendia, compendium as book, openRealStore, again, dataFile, keepDmsFiles, listTogether,
  compendiumWithCustom, ownComputer } from './core/db.js';
import { getState, setState, sources, subscribe, watch, esc, el, $, toast, onListenerTime,
  classNamed, listsHere, notHere, saveJson, captureFields, restoreFields, refocus, giveBack, sendTyped, drafts, FOCUS }
  from './core/store.js';
import { seatWith, setContext, subscribe as onEvent } from './core/events.js';
import { sendWaiting, waiting as linesThatWait } from './core/outbox.js';
import { activeCampaign, heardCounts, heardOwnRules, pickActive, placeRules, readCampaigns, rulesMoved } from './core/campaign.js';
import { derive, hpInLine } from './core/derive.js';
import { settleDeathSaves } from './core/engine.js';
import * as session from './core/session.js';
import { BACKUP_KINDS, contentsOf, countOf, keepIn, sandboxFile } from './core/transfer.js';
import * as live from './core/live.js';
import * as theme from './ui/theme.js';
import { CLASSES, classOf, crest, wearClass } from './ui/classes.js';
import * as audio from './core/audio.js';
import * as sfx from './core/sfx.js';
import * as moments from './ui/moments.js';
import * as deedsDesk from './ui/deeds-desk.js';
import * as perf from './core/perf.js';
import { deepIn, leadsTo, menuOf, partIn, placeOf, screenIn } from './core/places.js';
import { icon } from './ui/icons.js';
import { onTurned } from './ui/layers.js';
import { watchPresses } from './ui/press.js';
import { askForServer, askToCloseTab, offerAwayHeroes, serverAdvice, watchForServer } from './ui/noserver.js';

/**
 * TWO SHELLS. `shell` decides which app a mode belongs to, and the seat
 * decides which shell exists - the DM's app is the captain's screens and
 * nothing else, the player's app is about what they control. The seat
 * plaque in the top bar is the switch (solo) and the lock (at a table).
 * `tableOnly` / `soloOnly` refine within a shell; the gear serves both.
 *
 * This is navigation, not security. A player who types a hash reaches
 * nothing the server would not refuse anyway.
 */
// Each `blurb` is the one sentence under the screen's name - what it is and
// what it is for, in plain words. RULES: no digits (the phone gym counts
// numeric tokens on screen) and nothing that needs updating when a feature
// lands, or fourteen sentences become fourteen small lies.
const MODES = [
  // First: an app that is opened at the table opens on what is going on.
  { id: 'now',       label: 'Now',       shell: 'player',
    blurb: 'What you can do this moment: your turn, a talk, or the place you are in.',
    load: () => import('./modes/now/now.js') },
  // In the menu only while the DM's fight is on, in the place of Now (core/places.js).
  { id: 'fight',     label: 'Fight',     shell: 'player', tableOnly: true,
    blurb: 'The encounter room: whose turn it is, how you are, and everything you can do.',
    load: () => import('./modes/fight/fight.js') },
  { id: 'sheet',     label: 'Hero',      shell: 'player',
    blurb: 'Your character: every number to roll, every spell, and what your class can do.',
    load: () => import('./modes/sheet/sheet.js') },
  { id: 'build',     label: 'Build',     shell: 'player',
    blurb: 'Make and grow characters: abilities, class, species, background, and gear.',
    load: () => import('./modes/build/build.js') },
  { id: 'combat',    label: 'Combat',    shell: 'player',
    // The solo tracker. At a table the DM's runner IS the fight; a second,
    // unsynced initiative list is clutter that disagrees with the real one.
    soloOnly: true,
    blurb: 'A solo fight tracker: line up combatants, roll initiative, and keep every hit point straight.',
    load: () => import('./modes/combat/combat.js') },
  { id: 'rp',        label: 'Roleplay',  shell: 'player',
    blurb: 'Log the story as it happens: promises made, people met, and moments worth keeping.',
    load: () => import('./modes/rp/rp.js') },
  { id: 'pack',      label: 'Pack',      shell: 'player',
    blurb: 'What you carry: use it, wear it, give it away, or put down something you found.',
    load: () => import('./modes/pack/pack.js') },
  { id: 'shop',      label: 'Market',    shell: 'player',
    blurb: 'Browse the shops the DM has opened, buy kit, and sell your loot.',
    load: () => import('./modes/shop/shop.js') },
  { id: 'chronicle', label: 'Chronicle', shell: 'player',
    blurb: 'The full record of your adventures: every roll, purchase, and story beat, kept by day.',
    load: () => import('./modes/chronicle/chronicle.js') },
  { id: 'table',     label: 'Party',     shell: 'player', tableOnly: true,
    blurb: 'Everyone at the table: who is playing, how the party is doing, and the world you are in.',
    load: () => import('./modes/table/table.js') },

  // The DM shell: an entirely different app. Same solo as at a table.
  // First: the DM's app opens here. Its five parts are the five places of the rail.
  { id: 'dm-screen', label: 'Screen', shell: 'dm',
    blurb: 'The whole evening on one screen: the numbers, the fight, the scene, the talk, and the campaign.',
    load: () => import('./modes/dm/screen-mode.js') },
  // The same fight as on the Screen's Combat, with the party and the prep sheet on one long page. In the Workshop.
  { id: 'dm-stage',  label: 'Stage', shell: 'dm',
    blurb: 'Run the session live: the fight, the party board, and the levers only you hold.',
    load: () => import('./modes/dm/stage-mode.js') },
  // An address and no screen of its own any more: it leads to the world on Campaign (core/places.js).
  // Asked for with that address, the rest comes with it. Else a browser finds one after the other, inside each other.
  { id: 'dm-deck',   label: 'Deck',  shell: 'dm',
    blurb: 'The campaign dashboard: the calendar, the sky, regions, factions, clocks, and the map.',
    load: () => {
      for (const get of [() => import('./modes/dm/timeline.js'), () => import('./ui/timeline.js'), () => import('./core/quests.js'),
        () => import('./ui/find-data.js'), () => import('./core/calendar-text.js')]) get().catch(() => {});
      return import('./modes/dm/deck.js');
    } },
  { id: 'dm-prep',   label: 'Prep',  shell: 'dm',
    blurb: 'Get ready for the next session: the prep sheet, the recap, and who is coming.',
    load: () => import('./modes/dm/prep.js') },
  { id: 'dm-world',  label: 'World', shell: 'dm',
    blurb: 'Prep and reference: the bestiary, encounter building, treasure, and the rules.',
    load: () => import('./modes/dm/world-mode.js') },
  { id: 'dm-book',   label: 'World book', shell: 'dm',
    blurb: 'Everybody and everything you have written down: people, regions, factions, and pages.',
    load: () => import('./modes/dm/book.js') },
  { id: 'dm-story',  label: 'Story', shell: 'dm',
    blurb: 'How the campaign is going: pacing, spotlight, and what the record says between sessions.',
    load: () => import('./modes/dm/story-mode.js') },
  { id: 'dm-mechanics', label: 'Mechanics', shell: 'dm',
    blurb: 'The rules this table plays by: read one, see what it would change, then change it.',
    load: () => import('./modes/dm/mechanics.js') },
  { id: 'dm-setup',  label: 'Setup', shell: 'dm',
    blurb: 'Get ready to play: forge a ready party, open the forge, and accept homebrew and books.',
    load: () => import('./modes/dm/setup-mode.js') },

  // Where a session starts and where everyone waits. Belongs to BOTH shells,
  // because hosting and joining are one room seen from two sides. Listed
  // LAST on purpose: the boot mode falls back to visibleModes()[0], and
  // putting the lobby earlier would quietly move the DM's home screen.
  { id: 'lobby',     label: 'Lobby',     always: true,
    blurb: 'Where a session starts: set the campaign, host the table, and watch everyone arrive.',
    load: () => import('./modes/lobby/lobby.js') },

  // No shell: the gear serves both.
  { id: 'settings',  label: 'Settings',  gear: true,
    blurb: 'This device: theme, seat, where your work is kept, and the optional connectors.',
    load: () => import('./modes/settings/settings.js') },
];

/** Which modes belong in the nav for whoever is using this browser. */
function visibleModes() {
  return session.navFor({
    tableOpen: session.isOpen(),
    seat: session.isDm() ? 'dm' : 'player',
    forgeOpen: session.forgeOpen(),
    hasGrant: session.hasAnyGrant(),
  }, MODES);
}

/* ------------------------------------------------------------------ */
/* derived character - recomputed whenever the character changes       */
/* ------------------------------------------------------------------ */

/**
 * Save something worked out from the sheet: a cast, a rest, a slot got back.
 *
 * `work(hero, sheet)` runs when the save's turn comes, on the hero as the
 * save before it left them, and again if somebody else got there first. So a
 * second quick cast sees the first one's slot gone, and a rest keeps the hit
 * that landed beside it. It changes the hero it is given. One that cannot be
 * done throws, and its message is what the player reads. "No slot left" is an
 * answer and not a fault, so the caller gets null and stops there.
 * `how` is what saveCharacter takes besides, such as `sure`.
 */
export async function saveWorked(work, how) {
  try {
    return await saveCharacter((c) => { work(c, derive(c, sources())); return c; }, how);
  } catch (err) {
    if (err.told) return null;
    throw err;
  }
}

export function recompute() {
  const { character } = getState();
  return setState({ derived: character ? derive(character, sources()) : null });
}

// The DM's fight and a homebrew rule both change the hero in hand without
// passing through saveCharacter.
watch('character', () => { recompute(); });
watch('homebrew', () => { recompute(); nameSpells(); });

/**
 * A subclass may name a spell otherwise than it is called here, and the DM has
 * said which one is meant (core/spellshelf.js). Everything goes by a spell's own
 * name, so it is put into the homebrew this page holds. Nothing is saved.
 */
async function nameSpells() {
  const { homebrew } = getState();
  const gives = (parts) => [].concat(parts || []).some((f) => [].concat(f?.effects || []).some((e) => e?.type === 'always_prepared_spells' || gives(e?.options)));
  if (!homebrew?.some((h) => gives(h.features) || gives(Object.values(h.options || {}).flat()))) return;
  try {
    const [names, { withNames }] = await Promise.all([db.list('custom-spells'), import('./core/spellshelf.js')]);
    const spells = names.some((r) => r.sameAs) ? await compendiumWithCustom('spells') : [];
    const said = withNames(getState().homebrew, names, spells);
    if (said === getState().homebrew) return;
    setState({ homebrew: said });
    if (getState().ready && HERO_SCREENS.includes(getState().mode)) await renderMode();
  } catch { /* read again with the next change of the homebrew or the spells */ }
}
watch('tableRules', () => { recompute(); });
watch('ruleCounts', () => { recompute(); });
// Picked up, levelled, or changed by the DM: the page follows the hero.
for (const key of ['character', 'homebrew', 'ready']) watch(key, () => wearLook());

/**
 * Damage or heal the active character. Negative is damage.
 *
 * Shell-level on purpose: the sheet's Damage button and the hero ribbon's
 * quick adjust both call THIS, so there is exactly one rule for what 7 damage
 * does - temp HP spent first, the floor at 0, concentration prompted. It runs
 * through the same engine the simulator uses.
 */
export async function adjustHp(delta, damageType, from = `${getState().characterId}:amount`, { crit = false } = {}) {
  if (!delta || !getState().derived) return null;
  const { strikeHero } = await import('./modes/dm/runner.js');
  let res = null;
  // Worked out inside the save, from the hero it is given: when the DM's hit
  // lands in the same moment this runs again on what that hit left.
  await saveCharacter((c) => {
    const out = strikeHero(c, sources(), delta, damageType, null, { crit });
    res = out.res;
    return out.hero;
  }, { sure: ['hp'], failed: () => {
    giveBack(from, Math.abs(delta));
    if (damageType) giveBack(from.replace(/amount$/, 'kind').replace(/^ribbon:/, 'ribbon-kind:'), damageType);
  } });
  const { log } = await import('./core/events.js');
  for (const ev of res.events) await log(ev.type, ev.payload);
  const took = res.events.find((e) => e.type === 'damage_taken')?.payload;
  if (took?.mitigation) {
    toast(took.mitigation === 'immune' ? `Immune to ${damageType} - nothing lands`
      : `${damageType} resisted - ${took.amount} of ${took.raw} lands`, 'ok');
  }
  if (res.killed) toast(res.killed, 'bad');
  if (res.concentrationDc) {
    toast(`Concentration save: DC ${res.concentrationDc}`, 'warn');
  }
  return res;
}

/** Counts this browser's own saves, so a re-read knows it was overtaken. */
let saves = 0;

/**
 * Persist the active character and refresh its derived sheet.
 *
 * Saves of one hero wait their turn (changeRecord), so a function gets the
 * hero as the save before it left them. Anything that adds to a list or a
 * number has to be a function: a plain object is what this screen saw.
 * `failed` runs when it was not saved, before the redraw: the moment to put
 * back what was typed (giveBack in store.js). `sure`: see changeRecord.
 */
export async function saveCharacter(patch, { failed = null, sure = [] } = {}) {
  const { character, mode } = getState();
  if (!character) return null;
  let next;
  try {
    saves += 1;
    next = await changeRecord('characters', character, (c) => {
      const edited = typeof patch === 'function' ? patch(c) : { ...c, ...patch };
      // Reconcile on every save, not just on load. Levelling up in Build is an
      // edit, and without this the character keeps its old current HP against
      // its new maximum - a level 5 fighter reading 10 of 34 and looking
      // wounded when it has never been hit.
      return settleDeathSaves(reconcileHp(edited));
    }, { sure });
  } catch (err) {
    // The server said no - the level gate, a frozen field, somebody else's
    // sheet. Its reason is written for a person; show it and keep the
    // stored state untouched rather than pretending the save happened.
    toast(String(err.message || err), 'bad');
    failed?.();
    if (err.stored && getState().character?.id === character.id) {
      setState({ character: err.stored });
    }
    renderMode();
    // And stop whoever asked. Carrying on wrote hits that never landed into
    // the Story, and put "Bought Longsword" over the top of the reason.
    throw Object.assign(new Error(`not saved: ${err.message || err}`), { told: true });
  }
  saves += 1;
  // Unless another hero was picked up while this one was being saved.
  if (getState().character?.id === next.id) setState({ character: next });
  // From what was just saved, not by asking for every hero again. Whoever
  // called writes the Story next, and a phone that reloaded during that extra
  // trip kept the damage and lost the line about it.
  const { characters = [] } = getState();
  setState({ characters: characters.some((c) => c.id === next.id)
    ? characters.map((c) => (c.id === next.id ? next : c)) : [...characters, next] });
  // Who saved draws their own screen. One opened while this was on its way was
  // drawn from the hero as they were, and hears no news of our own saves.
  const now = getState().mode;
  if (now !== mode && HERO_SCREENS.includes(now) && getState().character?.id === next.id) renderMode();
  return next;
}

/**
 * Bring a character's stored HP into line with its derived maximum.
 *
 * Max HP is derived from class, level and Constitution, but `current` is play
 * state and stays stored. Whenever the maximum MOVES - levelling up, taking a
 * Constitution boost, respeccing - the stored pair goes stale and has to be
 * reconciled:
 *
 *   at full before  -> at full after. Levelling from 1 to 5 must read 34 of
 *                      34, not 10 of 34. Anything else means every character
 *                      looks wounded the moment it levels, which is exactly
 *                      what happened before this ran on save as well as load.
 *   wounded before  -> still wounded. You do not heal by gaining a level.
 *
 * Deliberately NOT inside derive(): this is a write, and the same test there
 * would compare against a stale stored max, so a damaged character would read
 * as full and heal itself on every render.
 */
function reconcileHp(character, state = getState()) {
  const { compendium, homebrew } = state;
  if (!character?.classes?.length || !compendium?.classes) return character;
  // A damaged homebrew file may be what this hero's hit points rest on.
  if (homebrew?.some((h) => h._error)) return character;
  // So may a species or a feat that this screen does not have.
  if (notHere(character, listsHere(state), homebrew).length) return character;
  const hp = hpInLine(character, derive(character, sources(state)).hp);
  return hp === character.hp ? character : { ...character, hp };
}

/**
 * Bring an old HP shape up to date - and never die trying.
 *
 * This runs during boot, for a cosmetic normalisation nobody asked for. A
 * player arriving at an open table without a join code is a READ-ONLY
 * visitor: the server correctly refuses their write, and until this catch
 * existed that 401 propagated out of boot() and painted a dead "could not
 * start" panel instead of the join gate. The thing that would have let them
 * in was the thing that failed to render. (BOOT-1.)
 *
 * Only a REFUSAL is swallowed. A refused write is a fact about who you are,
 * not a fault; reconcileHp is idempotent, so the record migrates on the next
 * boot after you join. Any other failure still throws, because a broken
 * server must not be quietly absorbed by a migration.
 */
async function migrateHp(character) {
  const next = reconcileHp(character);
  if (next !== character) {
    try {
      await db.put('characters', next);
    } catch (err) {
      if (!err?.refused) throw err;
    }
  }
  return next;
}

export async function selectCharacter(id) {
  if (!id) {
    setContext({ characterId: null });
    setState({ characterId: null, character: null, derived: null });
    await showWhoIsInHand();
    return null;
  }
  const character = await migrateHp(
    await db.get('characters', id).catch(() => getState().characters
      ?.find((c) => c.id === id)),   // the list just read has the same record
  );
  setContext({ characterId: id,
    ...(character?.campaignId ? { campaignId: character.campaignId } : {}) });
  setState({ characterId: id, character });
  recompute();
  // Who was in hand in a sandbox is gone with it, and must not take the place of who was before.
  if (!getState().ephemeral) localStorage.setItem('toonanvil.lastCharacter', id);
  await showWhoIsInHand();
  return character;
}

/**
 * Draw again when the screen shows another hero than the one in hand. A press
 * goes to the one in hand, and whoever asked for the change may be a screen
 * that was left while the hero was still being read. So it is done here, once.
 */
async function showWhoIsInHand() {
  if (!glass || glass.who === whoseScreen() || ![...HERO_SCREENS, 'rp'].includes(glass.mode)) return;
  const drawn = renderMode();
  // Build scrolls and writes on what was drawn. Nobody else waits for a screen that may be left.
  if (glass?.mode === 'build' || getState().mode === 'build') await drawn;
}

/** The seat and the hero a screen is drawn for. */
const whoseScreen = () => `${session.isDm() ? 'dm' : 'player'}:${getState().characterId || ''}`;

/* ------------------------------------------------------------------ */
/* routing                                                             */
/* ------------------------------------------------------------------ */

let currentMode = null;
let renderSeq = 0;
// The last mode that actually reached the screen. NOT currentMode, which is
// assigned before the awaits and is therefore also set by renders that lose
// the sequence race and paint nothing - at boot that is the common case, and
// classifying by it filed the app's very first paint as a repaint.
let paintedMode = null;
// Which mode modules have been imported at least once, so a sample can
// say whether its moduleMs paid for a fetch or hit the module map.
const loadedModes = new Set();

// The node the newest render draws in. Every render gets its own.
//
// Modes await their data and then draw, and a mode that was left while it
// waited still draws when the data lands. When every mode shared #view, that
// late draw landed on top of the screen that had replaced it: the nameplate
// said Setup, the glass said Lobby, and pressing Setup again did nothing,
// because as far as the state knew it was already there. A left mode now
// holds a root that is off the page and no longer carries its name, so what
// it paints is seen by nobody and its live listener lets go.
let modeRoot = null;
let glass = null;  // { mode, who, root } that somebody is looking at: not modeRoot while that one still reads
let kept = null;   // { mode, fields } on their way from one repaint to the next

// Words that wait for a button and not for the field to be left. The journal keeps
// its own, by hero (modes/chronicle/phone.js).
const FORMS = '.beat-form [data-keep], '
  + '[data-keep^="suggest:"], [data-keep^="fold:suggest:"], [data-keep^="prep:add:"], [data-keep^="next:"]';
const waiting = new Map();   // mode -> the fields of a form it was left with

/** What stands half written in a form on the screen. */
function halfWritten() {
  const forms = new Set([...(glass?.root.querySelectorAll(FORMS) || [])].map((n) => n.dataset.keep));
  const fields = [...captureFields(glass?.root)].filter(([k, f]) => forms.has(k) && !f.untouched);
  return new Map(fields.map(([k, f]) => [k, { ...f, focused: false }]));
}

/** A screen is left by any road: its fields save, and its forms are kept. */
function leaveMode() {
  if (!glass) return;
  sendTyped(glass.root);
  const fields = halfWritten();
  if (fields.size) waiting.set(glass.mode, fields);
}

function newModeRoot(id) {
  if (modeRoot) {
    delete modeRoot.dataset.rendered;
    if (modeRoot !== glass?.root) modeRoot.remove();
  }
  modeRoot = document.createElement('div');
  modeRoot.dataset.rendered = id;
  return modeRoot;
}

/**
 * The nameplate itself: crest, name, the class's one line of voice, blurb.
 * The voice sits on the heading's own line because height here is paid for by
 * every control below it.
 */
function paintNameplate(entry) {
  const head = $('#modehead');
  if (!head) return;
  const look = CLASSES[document.documentElement.dataset.class];
  head.hidden = false;
  head.dataset.for = entry.id;
  head.innerHTML = `<div class="head"><h2>${esc(entry.label)}</h2>`
    + (look ? `<span class="voice">${esc(look.voice)}</span>` : '')
    + '<div class="bar"></div></div>'
    + `<p class="lens-sub">${esc(entry.blurb || '')}</p>`;
  if (look) head.firstChild.prepend(crest(look.id, { size: 30 }));
}

/**
 * Dress the page: the DM's desk wears no class, and a player wears the class
 * of the hero in hand. Called for everything that can change the answer - the
 * seat, the hero, a level gained, the switch in Settings.
 */
export function wearLook() {
  const root = document.documentElement;
  const before = root.dataset.class;
  const { character, ready } = getState();
  root.dataset.seat = session.isDm() ? 'dm' : 'player';
  keepDmsFiles(session.isDm() ? 'dm' : session.isOpen() ? 'player' : 'alone');
  // Until the heroes are read, the look from last time is the best guess.
  if (!ready && !session.isDm()) return;
  wearClass(!session.isDm() && theme.classColours() ? classOf(character) : null);
  theme.paintBrowserBar();
  const entry = MODES.find((m) => m.id === currentMode);
  if (entry && root.dataset.class !== before) paintNameplate(entry);
}

let newest = null;         // the render a change of mode began
async function renderMode() {
  // Renders await module imports, and two calls can be in flight when the
  // seat resolves mid-boot. Only the NEWEST call may paint - a stale async
  // render finishing last must not win the screen.
  const seq = ++renderSeq;
  const { mode } = getState();
  const view = $('#view');
  // A hash can point at a mode this browser should not be on - a player who
  // joined while sitting on the DM screen, or one who typed #dm. Fall back to
  // the first mode they DO have rather than rendering a screen full of
  // controls the server will refuse.
  const allowed = visibleModes();
  let entry = allowed.find((m) => m.id === mode);
  if (!entry) {
    entry = allowed[0] || MODES[0];
    setState({ mode: entry.id });
    if (screenIn(location.hash.slice(1)) !== entry.id) location.hash = `#${entry.id}`;
    // That drew it already. Going on would take the word that it is on the
    // screen off the one that is, and it would hear no news from then on.
    if (seq !== renderSeq) return newest;
  }
  // Arriving at a screen you were not on is a different thing from
  // repainting the one you are looking at, and they are timed apart.
  const kind = paintedMode === entry.id ? 'repaint' : 'mount';
  const warm = loadedModes.has(entry.id);
  const t0 = performance.now();
  currentMode = entry.id;
  view.dataset.rendered = entry.id;
  // The screen's own nameplate: the nav label again, plus one sentence on
  // what the screen is for. Painted OUTSIDE <main> on purpose - modes wipe
  // and repaint their container freely, and the gym's text probes read main,
  // so the header must be neither casualty nor contaminant. Dumb text only:
  // no controls, ever.
  paintNameplate(entry);
  document.title = `${entry.label} · Toon Anvil`;
  // A repaint of the same screen keeps what somebody is typing on it, and the
  // screen itself until the new one is drawn: on a busy machine a sheet stood
  // empty for a second because somebody else had sat down. `kept` is held
  // outside this call because a repaint can itself be overtaken by another.
  // Only for the same hero in the same seat. A press goes to the hero in hand,
  // so the last one's sheet left standing would hurt or heal the next one.
  const who = whoseScreen();
  const redrawn = kind === 'repaint' && (glass ? glass.mode : kept?.mode) === entry.id;
  const stays = redrawn && glass?.who === who;
  if (redrawn) {
    if (kept?.mode !== entry.id) kept = { mode: entry.id, fields: new Map() };
    if (glass && !stays) kept.fields = new Map([...kept.fields, ...captureFields(glass.root)]);
  } else {
    leaveMode();
    kept = waiting.has(entry.id) ? { mode: entry.id, fields: waiting.get(entry.id) } : null;
    waiting.delete(entry.id);
  }
  const root = newModeRoot(entry.id);
  if (!stays) {
    glass = null;
    view.innerHTML = '<div class="empty">Loading&hellip;</div>';
  }
  try {
    const mod = await again(entry.load, [300, 900]);
    if (seq !== renderSeq) return;
    const moduleMs = performance.now() - t0;
    loadedModes.add(entry.id);
    const t1 = performance.now();
    // Before the old one, and empty: whatever looks for a thing on the screen
    // finds the new one's from the moment it is drawn.
    if (stays) view.prepend(root);
    else {
      // Asked now: the hero may have changed while the screen's file was on its way.
      view.replaceChildren(root);
      glass = { mode: entry.id, who: whoseScreen(), root };
    }
    const swap = () => {
      if (glass?.root === root) return;
      kept.fields = new Map([...kept.fields, ...captureFields(glass.root)]);
      glass.root.remove();
      glass = { mode: entry.id, who, root };
    };
    // Put back the moment there is somewhere to put it, not when the render
    // is over. An action that ends while this render waits draws the screen
    // early, and a tap then took the damage box's starting 5 for the number
    // typed. An observer runs before the next tap can.
    const putBack = () => {
      if (seq !== renderSeq || !kept) return;
      swap();
      const { fields } = kept;
      const here = [...root.querySelectorAll('[data-keep]')].map((n) => n.dataset.keep);
      restoreFields(root, new Map([...fields].filter(([k]) => here.includes(k))));
      const lost = fields.get(FOCUS);
      if (lost && refocus(root, lost.called)) fields.delete(FOCUS);
      here.forEach((k) => fields.delete(k));   // once: what is typed next is newer
    };
    const early = new MutationObserver(putBack);
    early.observe(root, { childList: true, subtree: true });
    // Paint is WATCHED, not awaited. A mode may put its screen up in one frame
    // and resolve seconds later - settings paints, then probes every connector
    // - so the watcher starts here, before the render, and stops at the first
    // frame with content on it. Timing to the resolve instead would report
    // that paint as three seconds, and would hide the whole point of making a
    // screen paint before its data arrives.
    //
    // The converse is not a flaw: a mode that appends nothing until its data
    // lands - today that is every DM screen except settings - reports the whole
    // wait as paint, because that is exactly what the DM sits through.
    const alive = () => seq === renderSeq;
    const paint = perf.watchPaint(root, alive, t1);
    try { await mod.render(root); } finally { early.disconnect(); }
    if (seq !== renderSeq) { paint.stop(); return; }
    putBack();
    kept = null;
    // This render won, so this mode is now the one on the screen. Set here and
    // nowhere earlier: a render that returned above put nothing on the glass.
    paintedMode = entry.id;
    // Not awaited, so nothing below waits on a frame; both callbacks re-check
    // the sequence, so a render superseded before the frame is dropped.
    requestAnimationFrame(() => requestAnimationFrame(() => {
      if (seq !== renderSeq) { paint.stop(); return; }
      const painted = paint.ms ?? paint.seen;
      paint.stop();
      perf.record({
        mode: entry.id,
        kind,
        warm,
        moduleMs: Math.round(moduleMs),
        // null means the screen was still empty when its render resolved -
        // rare, real, and not something to paper over with a zero.
        paintMs: painted === null ? null : Math.round(painted),
        settleMs: Math.round(performance.now() - t1),
      });
    }));
  } catch (err) {
    // A screen that fails after it was left has nothing to say on this one.
    if (seq !== renderSeq) return;
    console.error(`[app] mode "${entry.id}" failed`, err);
    glass = null;
    view.innerHTML = `<div class="panel accent rivets">
      <span class="lvl accent">Error</span>
      <h3>${esc(entry.label)} did not open</h3>
      <p>${err.detail ? esc(err.message) : err instanceof TypeError && /fetch|import|load/i.test(err.message)
    ? 'Part of the app did not arrive. Check the connection, then try again.'
    : 'Something in this screen went wrong. Your heroes are safe.'}</p>
      <p class="muted">The rest of the app still works. Pick another screen above.</p>
      <button type="button" class="act">Try again</button>
    </div>`;
    // The whole page: a browser remembers a file that failed to arrive.
    view.querySelector('button').addEventListener('click', () => location.reload());
  }
  renderNav();
}

/** `to` is a screen, a part of one, "dm-screen/talk", or something in a part: "dm-screen/campaign/world". */
export function go(address) {
  const to = leadsTo(address);
  const [mode, part, deep] = [screenIn(to), partIn(to), deepIn(to)];
  const { mode: at, part: seen, deep: deeper } = getState();
  if (at === mode && (!part || (part === seen && (!deep || deep === deeper)))) return;
  setState(at === mode ? { part, deep } : { mode, part, deep });
  location.hash = `#${to}`;
}

/** The same for one thing on that screen, which may be the screen already open. */
export function goTo(address) {
  const to = leadsTo(address);
  if (getState().mode !== screenIn(to)) { go(to); return; }
  paintedMode = null;      // arriving, so what is typed there is not put back
  renderMode();
  // Afterwards: the drawing that stands is let go by then, and does not take what the new one is opened for.
  if (partIn(to)) go(to);
}

/**
 * Say it when the server has gone.
 *
 * The failure this replaces: with the server stopped the app looked entirely
 * healthy - full nav, full lobby, every button present - and pressing one did
 * nothing at all. No error, no toast, no change. From the outside that is
 * indistinguishable from "the app is broken", which is exactly what it gets
 * reported as.
 *
 * The banner names the fix, because "connection lost" tells somebody sitting
 * at their own machine nothing they can act on. A player gets no command to
 * type: only the DM's computer can start it again.
 */
function renderServerDown(reachable) {
  const box = $('#serverdown');
  if (!box) return;
  box.hidden = Boolean(reachable);
  if (reachable) return;
  box.replaceChildren(el('strong', {}, ownComputer() ? 'The server stopped' : 'The game is not answering'),
    el('span', {}, 'Nothing will save until it is back. ', ...serverAdvice(),
      'This page carries on by itself.'));
}

/**
 * Rebuild everything above <main> after something changed which modes exist -
 * a seat flip in Settings, joining a table. If the mode on screen just
 * stopped existing for this browser, renderMode's own guard bounces to one
 * that does.
 */
export async function refreshChrome() {
  renderNav();
  renderWho();
  if (!visibleModes().some((m) => m.id === getState().mode)) await renderMode();
}

/**
 * The seat plaque: which app this is, always on screen.
 *
 * Solo it IS the switch - one click flips the whole shell. At a table it is
 * a lock, because the table decides the seat. Lives OUTSIDE nav#modes on
 * purpose (the tests sweep nav labels), and its text is never the exact
 * string 'DM' (a nav label the tests assert about).
 */
function renderSeatPlaque() {
  const host = $('#seat');
  if (!host) return;
  const dm = session.isDm();
  const locked = session.isOpen() || session.waiting();
  host.dataset.seat = dm ? 'dm' : 'player';
  host.textContent = dm ? 'Dungeon Master' : 'Hero';
  host.title = session.waiting() ? 'Waiting for the DM to open the table' : locked
    ? 'A table is open - your seat there decides'
    : `Switch to the ${dm ? 'Hero' : "Dungeon Master's"} seat`;
  host.setAttribute('aria-disabled', String(locked));
  host.onclick = locked ? null : async () => {
    session.setLocalRole(dm ? 'player' : 'dm');
    await refreshChrome();
    // A shell switch is a mode switch too: the mode you were on does not
    // exist over here. refreshChrome's visibility re-check handles it.
  };
  wearLook();
}

/**
 * Set up or Run, beside the title and nowhere else. It is about the DM's one
 * screen, so a press from any other place opens that screen. It is this
 * device's: two screens of one DM may differ.
 */
const RUN = 'toonanvil.dmrun';
setState({ run: (() => { try { return (localStorage.getItem(RUN) ?? String(JSON.parse(localStorage.getItem('toonanvil.dmscreen'))?.run)) === 'true'; } catch { return false; } })() });
/** Starting a session turns it to Run, and closing the table to Set up (modes/lobby). */
export function runScreen(run) {
  setState({ run });
  try { localStorage.setItem(RUN, String(run)); } catch { /* it starts in Set up the next time */ }
}
function stand(run) {
  runScreen(run);
  if (getState().mode !== 'dm-screen') go('dm-screen');
}
/** The DM holds the evening for a moment. */
function renderPaused() {
  const host = $('#paused');
  const on = session.paused() && !session.isDm();
  if (host.hidden === !on) return;
  host.hidden = !on;
  host.replaceChildren(...(on ? [el('strong', {}, 'Paused'), el('span', {}, 'The DM goes on in a moment. Everything stays as it is.')] : []));
}

function renderStanding() {
  const host = $('#standing');
  const { run } = getState();
  host.hidden = !session.isDm();
  document.documentElement.toggleAttribute('data-run', run && !host.hidden);
  if (!host.firstChild) {
    host.append(...[[false, 'Set up', 'scr:setup', 'Everything, with what is still open to fill'], [true, 'Run', 'scr:run', 'Only what you play with']]
      .map(([on, words, keep, title]) => el('button', { type: 'button', title, 'data-keep': keep, onClick: () => stand(on) }, words)));
  }
  [...host.children].forEach((b, i) => b.setAttribute('aria-pressed', String(Boolean(i) === run)));
  renderMeter();
  deedsDesk.seatChanged();
}
watch('run', renderStanding);

/**
 * Where the campaign stands and the one thing to do next: a row under the bar on
 * the DM's five places. Neither the row nor its file comes to a player's page.
 */
let lifeRow = null;
function renderLife(shown) {
  let host = $('#life');
  if (host) host.hidden = !shown;
  if (!shown) return;
  if (!host) {
    host = el('div', { id: 'life', class: 'life', role: 'region', 'aria-label': 'Where the campaign stands' });
    $('.topbar').after(host);
  }
  lifeRow ||= again(() => import('./ui/life-row.js'));
  lifeRow.then((m) => m.show(host), () => { lifeRow = null; });
}

/** What the helper cost this evening. Like the row, it is no part of a player's page. */
let meter = null;
function renderMeter() {
  let host = $('#meter');
  const shown = session.isDm();
  if (host) host.hidden = !shown;
  if (!shown) { host?.replaceChildren(); return; }
  if (!host) {
    host = el('div', { id: 'meter', class: 'meter' });
    $('#standing').after(host);
  }
  meter ||= again(() => import('./ui/meter.js'));
  meter.then((m) => m.show(host), () => { meter = null; });
}

let navShows = '';         // what the menu was last built for
let workshopOpen = false;

const labelOf = (id) => MODES.find((m) => m.id === id)?.label || id;

/** A button of the menu. `data-mode` is where it goes, which the tests and the marks look for. */
function navButton(address, label, { pic = null, cls = '' } = {}) {
  const b = el('button', { type: 'button', class: cls || null, 'data-mode': address, onClick: () => { workshopOpen = false; go(address); renderNav(); } });
  if (pic) b.append(icon(pic));
  b.append(el('span', {}, label));
  return b;
}

let awake = null;          // core/awake.js, once a DM has a table open here

/**
 * The menu: five places, always in sight. At the foot of a phone, in the bar
 * at the top on a wide screen, and down the left side of the DM's desk, with
 * the Workshop under them for what is done between sessions.
 *
 * It is built when the screens there are change, and only marked otherwise, so
 * a finger or the keyboard stays on the button it is on.
 */
function renderNav() {
  if (session.isDm() && session.isOpen()) awake ||= import('./core/awake.js').catch(() => null);
  awake?.then((m) => m?.keepAwake());
  renderSeatPlaque();
  renderStanding();
  renderPaused();
  const nav = $('#modes');
  const dm = session.isDm();
  const { mode, part, marks = {} } = getState();
  const ids = visibleModes().map((m) => m.id).filter((id) => id !== 'fight' || getState().fight);
  const { places, more } = menuOf(dm ? 'dm' : 'player', ids);
  const shows = JSON.stringify([dm, places, more]);
  if (shows !== navShows) {
    navShows = shows;
    nav.replaceChildren(...places.map((p) => {
      const b = navButton(p.parts[0].address, p.label, { pic: p.pic || p.id, cls: 'place' });
      b.dataset.place = p.id;
      b.dataset.modes = p.parts.map((x) => x.address).join(' ');
      return b;
    }));
    if (dm) {
      nav.append(el('button', { type: 'button', class: 'place is-quiet', id: 'workshop', 'aria-controls': 'workshop-list',
        title: 'What is done between sessions', onClick: () => { workshopOpen = !workshopOpen; renderNav(); } }, icon('workshop'), el('span', {}, 'Workshop')),
      el('div', { id: 'workshop-list', class: 'workshop', role: 'group', 'aria-label': 'Between sessions' },
        more.map((id) => {
          const b = navButton(id, labelOf(id));
          b.append(el('small', { 'aria-hidden': 'true', 'data-says': MODES.find((m) => m.id === id).blurb.split(':')[0] }));
          return b;
        })));
    }
    nav.append(navButton('settings', 'Settings', { pic: 'settings', cls: 'place is-quiet gearbtn' }));
  }
  const here = placeOf(places, mode, part);
  renderLife(dm && Boolean(here));
  for (const b of nav.querySelectorAll('[data-place]')) {
    b.setAttribute('aria-current', String(b.dataset.place === here?.id));
    const n = marks[b.dataset.place];
    if (n) { b.dataset.mark = n.n || ''; b.setAttribute('aria-label', `${b.textContent}, ${n.words}`); } else { delete b.dataset.mark; b.removeAttribute('aria-label'); }
  }
  nav.querySelector('.gearbtn')?.setAttribute('aria-current', String(mode === 'settings'));
  const list = $('#workshop-list');
  if (list) {
    list.hidden = !workshopOpen;
    const shut = $('#workshop');
    shut.setAttribute('aria-expanded', String(workshopOpen));
    shut.setAttribute('aria-current', String(more.includes(mode) && !here));      // the Stage is Combat's, and one place is marked
    for (const b of list.children) b.setAttribute('aria-current', String(b.dataset.mode === mode));
  }
  // The parts of a place that has more than one.
  const parts = $('#parts');
  parts.hidden = !here || here.parts.length < 2;
  parts.replaceChildren(...(parts.hidden ? [] : here.parts.map((x) => {
    const b = navButton(x.address, x.label);
    const on = screenIn(x.address) === mode;
    b.setAttribute('aria-current', String(on));
    return b;
  })));
}

// The fold of the Workshop closes as a menu does.
document.addEventListener('pointerdown', (e) => {
  if (workshopOpen && !e.target.closest?.('#workshop, #workshop-list')) { workshopOpen = false; renderNav(); }
});
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape' || !workshopOpen) return;
  workshopOpen = false;
  renderNav();
  $('#workshop')?.focus();
});
watch('part', () => renderNav());
watch('marks', () => renderNav());
watch('fight', () => renderNav());

// The corner readout became the hero ribbon (ui/ribbon.js), mounted at boot.
// This stays as the one call site the rest of the shell knows about.
let ribbonModule = null;

function renderWho() { ribbonModule?.refresh(); }

async function mountRibbon() {
  ribbonModule = await again(() => import('./ui/ribbon.js'));
  ribbonModule.mount($('#ribbon'), {
    shown: () => !session.isDm(),
    behind: () => menuOf('player', visibleModes().map((m) => m.id)).more.map((id) => ({ id, label: labelOf(id) })),
    seat: () => (session.isOpen() || session.waiting() ? null : () => $('#seat')?.click()),
    find: openFind,
    describeClasses,
    adjustHp,
    selectCharacter,
    go,
    startSandbox,
    // A ribbon heal repaints only the modes that display vitals; anything
    // else keeps its half-typed state.
    rerenderVitals: () => {
      if (['now', 'fight', 'sheet', 'combat', 'table'].includes(getState().mode)) renderMode();
    },
    rerenderMode: () => renderMode(),
  });
}

function describeClasses(ch) {
  const parts = (ch.classes || []).map((c) => `${classNamed(c.class)} ${c.level}`);
  return parts.length ? parts.join(' / ') : 'Level 0';
}


/* ------------------------------------------------------------------ */
/* live updates                                                        */
/* ------------------------------------------------------------------ */

/**
 * A seated player's own heroes. Without this a phone opened on whichever hero
 * came first in the list, and every tap on it was refused.
 */
function ownHeroes(characters) {
  return session.isOpen() && session.me() && !session.isDm()
    ? characters.filter((c) => session.mayEdit(c)) : [];
}

const HERO_SCREENS = ['now', 'fight', 'sheet', 'pack', 'build', 'combat', 'shop', 'table'];

/** "No" and "that file is damaged" are answers: asking again changes nothing. */
const isAnswer = (err) => Boolean(err?.refused || err?.damaged);
/**
 * A read that was lost is asked for until it lands, and then the screens are
 * woken to look again. The news that made us ask has been heard already, so
 * without this a phone kept the old hit points until somebody was hit again.
 */
const owed = new Map();   // kind -> the read that was lost
let owedTimer = null;
let owedTries = 0;
function askAgainFor(kind, read = () => db.list(kind)) {
  owed.set(kind, read);
  if (owedTimer) return;
  owedTimer = setTimeout(async () => {
    owedTimer = null;
    const asked = [...owed];
    const got = await Promise.allSettled(asked.map(([, fn]) => fn()));
    const landed = [];
    got.forEach(({ status, reason }, i) => {
      const [name, fn] = asked[i];
      if (status === 'rejected' && !isAnswer(reason)) return;
      if (owed.get(name) === fn) owed.delete(name);
      if (status === 'fulfilled') landed.push(name);
    });
    owedTries = owed.size ? owedTries + 1 : 0;
    if (owed.size) askAgainFor(...owed.entries().next().value);
    landed.forEach(live.wake);
  }, Math.min(500 * 2 ** owedTries, 5000));
}

/**
 * The rules of the table, read again: true when they are others than the last
 * time this was asked, whoever read them first. The table is asked after the
 * campaign, for the stamp of just these rules.
 */
let rulesDrawn;
let countsDrawn = null;
async function readRules() {
  try {
    const c = await pickActive(await again(readCampaigns));
    if (rulesMoved(c) || getState().tableRules !== rulesDrawn) await session.refresh();
    await placeRules(c);
  } catch (err) {
    if (!isAnswer(err)) askAgainFor('campaigns');
  }
  const was = [rulesDrawn, countsDrawn];
  ({ tableRules: rulesDrawn, ruleCounts: countsDrawn } = getState());
  return was[0] !== rulesDrawn || was[1] !== countsDrawn;
}

/** The feed asks one question before it starts, and that can be lost too. */
async function startListening() {
  await live.start();
  if (db.mode !== 'server') return;
  const check = async () => {
    if (live.status().mode !== 'off') return;
    await live.start();
    if (live.status().mode === 'off') { setTimeout(check, 2000); return; }
    ['characters', 'table', 'homebrew', 'campaigns'].forEach(live.wake);
  };
  setTimeout(check, 2000);
}

async function watchTheTable() {
  await startListening();

  // My own snapshot of "was this browser seated at an open table", for the
  // close signal below. A snapshot rather than reading session before the
  // refresh, because mode subscriptions share the session cache and whichever
  // callback refreshes first would blind the others to what just changed.
  const seatNow = () => ({
    open: session.isOpen(), seated: Boolean(session.me()), started: session.started(),
  });
  let seat = seatNow();
  const sayIfClosed = () => {
    if (!seat.open || !seat.seated || session.isOpen()) return;
    toast('The table was closed', 'warn');
    sfx.play(seat.started ? 'session-end' : 'table-closed');
  };

  // What this browser did itself: joined, left, hosted, closed. The feed below
  // does not carry those, and the next one it does carry is judged by them.
  session.onOwnChange(async () => {
    // Our own read can be the first to find that the DM closed the table. Who
    // closes it or leaves it themselves has given the token up by now.
    if (session.token()) sayIfClosed();
    seat = seatNow();
    sfx.packAgain();
    // A seat can see heroes that a stranger at the door could not.
    const heroes = await listTogether('characters').catch(() => null);
    if (heroes) setState({ characters: heroes });
    const others = await readRules();     // a seat reads a campaign that a stranger may not
    // Nobody else draws them: whoever asks next hears that nothing has changed.
    if (others && HERO_SCREENS.includes(getState().mode)) await renderMode();
    renderNav();
    if (!getState().ephemeral) await mountGates();
  });

  // Re-read what somebody else changed. The stream says only WHAT changed, so
  // this asks the store rather than trusting a pushed copy: one source of
  // truth. Modes render once and do not watch the store, so the screen is
  // drawn again too, but only when the change touches the hero being looked
  // at. Our own writes never reach here: live.js drops them by client id.
  live.subscribe(['characters', 'table'], async ({ changes, gap }) => {
    const mine = getState().characterId;
    const touchedMe = gap || changes.some(
      (c) => c.kind === 'characters' && (c.id === mine || !c.id),   // no id: a late read landed
    );
    const tableChanged = gap || changes.some((c) => c.kind === 'table');

    // The roster changes when anybody's character does.
    const heroes = await listTogether('characters').catch(() => null);
    if (heroes) setState({ characters: heroes });
    else askAgainFor('characters');

    if (tableChanged) {
      // Joining or leaving changes which modes exist, so the nav is rebuilt
      // and the current mode re-checked - a player who joined while on the DM
      // screen should not be left sitting on it.
      await session.refresh();

      // The one thing a closing table owes every seat it strands: a word.
      // Found at a real table: a player parked on her sheet learned nothing
      // when the DM closed - the rail just quietly emptied. Only OTHER
      // people's closes arrive here (live.js drops this client's own writes),
      // so the DM who pressed Close keeps their button's local toast and
      // never hears this one.
      const open = session.isOpen();
      const seated = Boolean(session.me());
      sayIfClosed();
      // The session beginning, on every OTHER seat. This client's own start
      // never arrives here (live.js drops its own writes), so the DM fires
      // the same moment from the Start button in the lobby.
      if (open && seated && !seat.started && session.started()) {
        moments.show(moments.SESSION_MOMENT);
        sfx.play('session-start');
      }
      seat = seatNow();
      // The DM just handed this seat a hero: open that one.
      const own = ownHeroes(getState().characters);
      const handed = own.length > 0 && !own.some((c) => c.id === getState().characterId);
      if (handed) await selectCharacter(own[0].id);
      renderNav();
      if (!visibleModes().some((m) => m.id === getState().mode)) await renderMode();
      // A table change can be a grant or the forge - the sheet's banner and
      // Build's locks read them, so the visible mode repaints. Rare events;
      // nothing worth protecting is typed on those screens.
      // Another hero in hand is every hero screen's business.
      else if ((handed ? [...HERO_SCREENS, 'rp'] : ['now', 'fight', 'sheet', 'pack', 'build']).includes(getState().mode)) await renderMode();
      // And it can be the table opening or closing around a browser that
      // never joined - the gate appears and disappears live.
      await mountGates();
    }

    if (touchedMe && mine) {
      let fresh;
      let before;
      do {
        // A read our own save overtook is the hero from before that save, and
        // showing it hands the next tap an old number to start from.
        before = saves;
        fresh = await db.get('characters', mine).catch((err) => {
          if (!isAnswer(err)) askAgainFor('characters', () => db.get('characters', mine));
          return null;
        });
      } while (before !== saves);
      if (fresh && getState().characterId === mine) {
        const was = getState().character;
        // In the list too, which was read before it: what counts a Help down looks there, and the two must agree.
        setState({ character: fresh, characters: (getState().characters || []).map((c) => (c.id === fresh.id ? fresh : c)) });
        import('./ui/cards-live.js').then((m) => m.heroMoved(was, fresh), () => {});
        if (JSON.stringify(was?.effects || []) !== JSON.stringify(fresh.effects || [])) {
          import('./ui/components/effects.js').then((m) => m.tellMoved([was, fresh]), () => {});
        }
        // Only the screens this character is ON. The DM's screens listen for
        // themselves, and World promises a half-typed search is never wiped.
        if (HERO_SCREENS.includes(getState().mode)) await renderMode();
      }
    }
    renderWho();
  });

  // A spell the DM made or changed: whoever has it reads and casts the new one.
  live.subscribe(['custom-spells'], async () => {
    // A class may list one that the DM kept back until now: the server sends a player its name only with the spell.
    if (db.mode === 'server' && !session.isDm()) {
      const homebrew = await db.list('homebrew').catch(() => null);
      if (homebrew) setState({ homebrew }); else askAgainFor('homebrew');
    }
    await nameSpells();
    if (['now', 'fight', 'sheet', 'build'].includes(getState().mode)) await renderMode();
  });

  // Homebrew the DM accepts changes heroes that are already open.
  live.subscribe(['homebrew'], async () => {
    const homebrew = await db.list('homebrew').catch(() => null);
    if (!homebrew) { askAgainFor('homebrew'); return; }
    setState({ homebrew });
    if (HERO_SCREENS.includes(getState().mode)) await renderMode();
    renderWho();
  });

  // A rule of the table moves numbers on every sheet. Most of what changes in a
  // campaign does not, and then nothing is drawn again.
  // The stream never says that the DM's own record of the rules was saved: it cannot know who listens. So that
  // record is read again with every campaign, and when the DM comes back to this window from another of theirs.
  const rulesAgain = async () => {
    await heardOwnRules();
    await heardCounts();
    const counts = getState().ruleCounts;
    if (!await readRules()) return;
    // A count of their own that the DM moved is told to whoever plays: what stands at a height may have to be played.
    if (counts !== getState().ruleCounts && session.isOpen() && !session.isDm() && getState().characterId) {
      const said = (await import('./ui/counts.js')).movedSays(getState().characterId, counts, getState().ruleCounts);
      if (said) toast(said);
    }
    if (HERO_SCREENS.includes(getState().mode)) await renderMode();
    renderWho();
  };
  // A count may fall at a rest or with a new day: the DM's screen lets it. It looks by itself whether there is one.
  const falls = () => { if (session.isDm() && getState().tableRules?.list.some((r) => r.lowers?.length)) import('./core/falls.js').then((m) => m.letFall(), () => {}); };
  live.subscribe(['events', 'campaigns'], falls);
  onEvent((e) => { if (e?.type === 'rest_long' || e?.type === 'day_advanced') falls(); });
  watch('tableRules', falls);
  falls();
  // A hidden hero who attacks or casts aloud is hidden no more: the DM's screen sees to it, and tells the DM.
  let hides = null;
  const hiding = () => {
    if (!session.isDm() || !(hides || getState().characters?.some((c) => c.effects?.some?.((e) => e?.key === 'own:hidden' && !e.over)))) return;
    hides ||= import('./modes/dm/hidden.js');
    hides.then((m) => m.hearHiding(), () => { hides = null; });
  };
  live.subscribe(['events', 'characters'], hiding);
  watch('characters', hiding);
  hiding();
  // A count that moved can also bring a height nobody had reached, and its words are in the campaign.
  live.subscribe(['campaigns', 'rules-dm', 'rule-counts'], rulesAgain);
  window.addEventListener('focus', () => { if (db.mode === 'server' && session.isDm()) rulesAgain(); });
}

/**
 * Mount whichever body-level overlay this browser's situation calls for.
 *
 * Called at boot and again on every table change, so a table opening while
 * somebody browses solo invites them in live, and a table closing takes the
 * gate away again.
 */
// A join code carried in from a ?code= link, held until the join gate mounts
// and consumed by the first mount. Module state, not store state: it is a
// boot-time fact about how this tab was opened, not something to render.
let deepLinkCode = null;

/** A new hero, open in Build. Asked for once is enough. */
export async function newHero() {
  setState({ mode: 'build' });
  location.hash = '#build';
  await renderMode();
  const build = await import('./modes/build/build.js');
  await build.createCharacter();
}

/** Heroes made here while the server was away, for a seat that may save them. */
function offerAway() {
  return offerAwayHeroes({
    mine: async (hero) => {
      if (session.isOpen() && !session.isDm()) await session.claim(hero.id);
    },
    onCopied: async (copied) => {
      setState({ characters: await db.list('characters') });
      if (copied.length) await selectCharacter(copied[0].id);
      await renderMode();
    },
  });
}

/** What was written while the table could not be reached: core/outbox.js. */
async function sendOutbox(heard = true) {
  if (!heard || !linesThatWait().length || db.mode !== 'server' || session.waiting()) return;
  const [me, open] = [session.me(), session.isOpen()];
  const may = ({ dm, table, ev }) => (!open ? session.isDm() || !dm : me?.role === 'dm' ? dm : Boolean(me) && !dm && (!table || table === session.current()?.campaignId) && (!ev.characterId || (me.characterIds || []).includes(ev.characterId)));
  const n = await sendWaiting(db, may, (ev, err) => toast(`A line that waited was not taken: ${err.message}. It said: ${String(ev.payload?.text || ev.payload?.what || ev.summary || '').slice(0, 160)}`, 'bad'));
  if (n) toast(`${n === 1 ? 'A line that waited is' : `${n} lines that waited are`} in the Story now`, 'ok');
}

async function mountGates() {
  const { ephemeral } = getState();
  const gate = await again(() => import('./ui/joingate.js'));
  const welcome = await again(() => import('./ui/welcome.js'));

  if (!ephemeral && session.waiting()) {
    welcome.unmount();
    gate.unmount();
    gate.mountWaiting();
    return;
  }
  gate.unmountWaiting();
  if (!ephemeral && !session.needsJoin()) offerAway().catch(() => {});

  if (!ephemeral && session.isOpen() && session.needsJoin()) {
    welcome.unmount();
    gate.mount({
      prefillCode: deepLinkCode,
      onDone: async (picked) => {
        const from = getState().mode;
        await session.refresh();
        await refreshChrome();
        if (picked === 'new') return newHero();
        if (picked === 'pdf') return go('lobby');
        if (picked) {
          await selectCharacter(picked);
          // Say where to go rather than inheriting whatever the boot mode
          // happened to be. This used to rely on the player shell's first
          // mode already being the sheet, so adding the lobby silently left
          // a player who had just picked a character sitting in the queue
          // looking at it. You chose someone - here they are. The door is shut by
          // now, though: who pressed a screen of their own meanwhile stays on it.
          const at = getState().mode;
          if (at === from || at === visibleModes()[0]?.id) go('now');
        }
        return renderMode();
      },
    });
    deepLinkCode = null;
    return;
  }
  // Only a CLOSED table removes a mounted gate. Joining flips needsJoin
  // mid-conversation - the join itself bumps the table, this function runs,
  // and tearing the overlay down here would rip the claim step out from
  // under the person using it. The gate unmounts itself when they finish.
  if (!session.isOpen()) gate.unmount(); else gate.look();

  if (session.needsSeat()) {
    welcome.mount({ onChoose: () => refreshChrome() });
  } else {
    welcome.unmount();
  }
}

/* ------------------------------------------------------------------ */
/* sandbox - a session that keeps nothing                              */
/* ------------------------------------------------------------------ */

/**
 * Try things without saving them.
 *
 * The whole app runs against an in-memory store: characters, homebrew, NPCs
 * and the event log all live for exactly as long as the tab does. It exists so
 * you can take a subclass apart, roll a dozen characters, or hand the app to
 * somebody else without any of it reaching your real library.
 *
 * Two things make it safe rather than a trap:
 *   - the bar is always visible and says plainly that nothing is being saved;
 *   - there is a way OUT that does not silently throw the work away. "Download"
 *     saves everything as one file, which Restore in Settings reads back and
 *     Build's Import JSON takes the heroes from. A sandbox you can only lose things in would be
 *     worse than no sandbox.
 */
export function startSandbox() {
  const url = new URL(location.href);
  if (url.searchParams.has('as')) { toast('You are only looking. Nothing is changed here.', 'warn'); return; }
  url.searchParams.set('storage', 'memory');
  location.href = url.toString();
}

function leaveSandbox(count, keep) {
  if (count > 0) {
    const ok = window.confirm(
      (sandboxKept ? 'What you made or changed here since you last saved is lost when you leave.\n\n'
        : `Leaving the sandbox discards ${count} unsaved item${count === 1 ? '' : 's'}.\n\n`)
      + `Use "${keep}" first if you want to bring any of it with you.\n\n`
      + 'Leave anyway?',
    );
    if (!ok) return;
  }
  const url = new URL(location.href);
  url.searchParams.delete('storage');
  // Skip the beforeunload guard: the user has just answered this exact
  // question, and asking twice teaches people to click through warnings.
  sandboxLeaving = true;
  location.href = url.toString();
}

// Not the running fight: it is one shared record, and a copy of it is nobody's.
const SANDBOX_KINDS = BACKUP_KINDS.filter((k) => k !== 'encounters');

/** Everything made in this session: { records, events, total }. The Story is part of it. */
async function sandboxContents() {
  const { records, events } = await contentsOf(db, SANDBOX_KINDS);
  return { records, events, total: Object.values(records).reduce((n, rows) => n + rows.length, events.length) };
}

/** What this sandbox put in the library before, so that saving again does not make a second one. */
const landed = new Map();

/**
 * Write this session's work into the real library. How it stays clear of what
 * is there already is keepIn's, in core/transfer.js. It asks first: this is a
 * write to real data from a session whose promise was that it writes nothing.
 */
async function keepSandbox() {
  const { records, events, total } = await sandboxContents();
  if (!total) { toast('Nothing made yet', 'warn'); return; }

  const summary = [...Object.entries(records).map(([kind, rows]) => `${rows.length} ${kind}`),
    ...(events.length ? [countOf('events', events.length)] : [])].join(', ');
  const ok = window.confirm(
    `Save to your library?\n\n${summary}\n\n`
    + 'These are copied into your real saved data. Nothing already there is '
    + 'replaced - anything with a clashing id is saved as a copy.'
    + (landed.size ? ' What you saved from this sandbox before is brought up to date.' : ''),
  );
  if (!ok) return;

  let done;
  try {
    done = await keepIn(await openRealStore(), { records, events }, landed);
  } catch (err) {
    toast(`${err.onlyStory ? 'Saved to your library, but not the Story' : 'Not everything was saved to your library'}: `
      + `${err.why || err.message}. Save again to finish it.`, 'bad');
    return;
  }
  sandboxKept = total;
  await refreshSandboxBar();
  const n = done.records + done.events;
  toast(!n ? 'All of it was in your library already' : `Saved ${n} item(s) to your library`
    + (done.copies ? ` (${done.copies} kept as a copy to avoid overwriting)` : ''), 'ok');
}

/** The same work as a file, for moving it to another machine. */
async function downloadSandbox() {
  const { records, events, total } = await sandboxContents();
  if (!total) { toast('Nothing made yet', 'warn'); return; }
  const bundle = sandboxFile({ records, events });
  saveJson(`toon-anvil-sandbox-${new Date().toISOString().slice(0, 10)}.json`, bundle);
  sandboxKept = total;
  await refreshSandboxBar();
  toast(`Downloaded ${total} item(s)`, 'ok');
}

let sandboxKept = 0;       // how many there were when they were last saved
let sandboxLeaving = false;

async function refreshSandboxBar() {
  const bar = $('#sandbox-bar');
  if (!bar) return;
  const { total: n } = await sandboxContents();
  bar.querySelector('.detail').textContent = n
    ? `${n} item${n === 1 ? '' : 's'} made here. Nothing is written to disk — `
      + 'it all disappears when you close or reload this tab.'
    : 'Nothing is written to disk. Build, break and throw away as much as you like.';
  bar.querySelector('.keep').disabled = n === 0;
  bar.querySelector('.keep').textContent = sandboxKept && n
    ? 'Save again' : 'Save to my library';
  const dl = bar.querySelector('.download');
  if (dl) dl.disabled = n === 0;
  bar.dataset.count = String(n);
}

function mountSandboxBar() {
  document.body.classList.add('sandbox');
  const bar = document.createElement('div');
  bar.id = 'sandbox-bar';
  bar.className = 'sandbox-bar';
  bar.innerHTML = '<span class="label">Sandbox</span>'
    + '<span class="detail"></span>';

  const keep = document.createElement('button');
  keep.className = 'keep';
  keep.textContent = 'Save to my library';
  keep.addEventListener('click', keepSandbox);

  // Kept alongside the direct save because a file is still the only way to
  // move work to another machine, and removing a working capability to add
  // one is not an upgrade.
  const dl = document.createElement('button');
  dl.className = 'download';
  dl.textContent = 'Download';
  dl.title = 'Save as a file instead - Restore in Settings reads it back';
  dl.addEventListener('click', downloadSandbox);

  const leave = document.createElement('button');
  leave.textContent = 'Leave sandbox';
  leave.addEventListener('click',
    () => leaveSandbox(Number(bar.dataset.count || 0), keep.textContent));

  bar.append(keep, dl, leave);
  document.body.append(bar);

  // Keep the count honest as things are made, without polling hard.
  subscribe(() => { refreshSandboxBar(); });
  onEvent(() => { refreshSandboxBar(); });
  refreshSandboxBar();

  // Closing the tab is the other way to lose everything, and the browser will
  // not let us explain why - but it will ask.
  window.addEventListener('beforeunload', (e) => {
    const n = Number(bar.dataset.count || 0);
    if (sandboxLeaving || !n || n === sandboxKept) return;
    e.preventDefault();
    e.returnValue = '';
  });
}

/* ------------------------------------------------------------------ */
/* toast                                                               */
/* ------------------------------------------------------------------ */

watch('toast', (state) => {
  const node = $('#toast');
  if (!node) return;                         // the gym's page has none
  if (!state.toast) { node.hidden = true; return; }
  node.hidden = false;
  node.className = state.toast.kind;
  node.textContent = state.toast.message;
});

// The ribbon watches the store itself; nothing else needs these hooks now.
watch('mode', () => { newest = renderMode(); });
// A phone and a wide screen have layouts of their own, and somebody may turn a tablet or drag a window.
// Build and Combat are one screen for both, so there it is left as it stands, with what is typed.
const TWO_LAYOUTS = ['now', 'fight', 'sheet', 'pack', 'shop', 'chronicle', 'rp', 'table'];
onTurned(() => { if (!session.isDm() && TWO_LAYOUTS.includes(getState().mode)) renderMode(); });

/* ------------------------------------------------------------------ */
/* the level-up moment                                                 */
/* ------------------------------------------------------------------ */

// Every moment - the level-up card, going down, a natural twenty on a
// death save, the sound of a die landing - has one listener, in
// ui/moments.js. The level-up card used to be wired right here as a
// one-off; now it is one row in a table the next ceremony can join.
moments.install();
deedsDesk.install();

/* ------------------------------------------------------------------ */
/* boot                                                                */
/* ------------------------------------------------------------------ */

/** Tells the watcher in index.html that the page is alive. */
const started = () => window.__toonStarted?.();

// The texts of the spells are a sixth of what a start downloads, and only these
// screens show them. The others open without.
for (const m of MODES.filter(({ id }) => ['now', 'fight', 'sheet', 'build', 'dm-setup'].includes(id))) {
  const { load } = m;
  m.load = () => Promise.all([load(), withSpells()]).then(([mod]) => mod);
}
export async function withSpells() {
  const spells = await book('spells');
  const { compendium } = getState();
  if (compendium.spells !== spells) setState({ compendium: { ...compendium, spells } });
}

/** One lost answer read as "no table", and offered the DM's seat. So it is asked again. */
async function findSeat() {
  await session.refresh();
  for (let i = 0; db.mode === 'server' && session.current()?.offline && i < 3; i += 1) {
    // eslint-disable-next-line no-await-in-loop
    await new Promise((r) => { setTimeout(r, 400 * 2 ** i); });
    // eslint-disable-next-line no-await-in-loop
    await session.refresh();
  }
}

/** The rules of the table before the first sheet is drawn. Lost for good after a few tries, the page opens without them and asks again. */
async function findRules(seat) {
  try {
    const list = await again(readCampaigns);
    await seat;                // it brings the stamp of the rules
    await placeRules(await activeCampaign(list));
    ({ tableRules: rulesDrawn, ruleCounts: countsDrawn } = getState());
  } catch (err) { if (!isAnswer(err)) askAgainFor('campaigns'); }
}

async function boot() {
  // The DM looking at the game as a player has it: ui/lookas.js, in a frame.
  const as = new URLSearchParams(location.search).get('as');
  if (as !== null && !(await again(() => import('./ui/lookas.js'))).install(as)) {
    location.replace(location.pathname + location.hash);
    return;
  }
  // Theme first: everything below renders under it.
  theme.init();
  // Sound: off until this device says otherwise, and never from a frame.
  audio.install();

  // ?storage=memory boots an ephemeral session: nothing is written to disk or
  // to the server, and everything is gone on reload. The UI test tier uses it
  // so that driving the real app cannot touch real characters or append to a
  // real chronicle. It is per-load and never stored as a preference.
  const params = new URLSearchParams(location.search);
  const prefer = params.get('storage') === 'memory' ? 'memory' : undefined;

  // The render ring is always on - it is a read-only diagnostic and the gym
  // drives fourteen frames. ?perf=1 adds the console voice and the store's
  // listener tap, which costs two clock reads per listener and is therefore
  // never on by default.
  perf.install();
  if (params.get('perf')) {
    perf.setLoud(true);
    onListenerTime(perf.noteListener);
  }

  // ?code= arrives from the join link/QR on the DM's Setup screen. Remember
  // it for the join gate, then scrub it from the address bar straight away
  // so a reload or a bookmark does not carry a stale code. Only the CODE
  // ever rides in a URL - never a token.
  if (params.has('code')) {
    deepLinkCode = (params.get('code') || '').trim();
    // The lobby's own join face reads this stash, so a player who dismisses
    // the overlay gate ("Not now") has not thrown away the code they
    // arrived with. sessionStorage on purpose: it dies with the tab, like
    // the code it carries dies with the table.
    try { sessionStorage.setItem('toonanvil.joincode', deepLinkCode); }
    catch { /* storage denied - the overlay prefill still works */ }
    params.delete('code');
    const qs = params.toString();
    history.replaceState({}, '',
      location.pathname + (qs ? `?${qs}` : '') + location.hash);
  }

  const adapter = await initDb({ prefer,
    onLost: as !== null ? null : (tryOnce) => { started(); return askForServer(tryOnce); },
    onWait: () => { started(); askToCloseTab(); } });
  // Only the server knows what a player sees. This device's own store does not.
  if (as !== null && adapter.mode !== 'server') throw new Error('The server is not answering.');
  setState({ dataSource: adapter.mode, ephemeral: prefer === 'memory' });

  if (prefer === 'memory') mountSandboxBar();
  // Asked together, because every trip to the server is a wait on a phone. Only
  // the mark goes before the records: a change that lands after it is news.
  const marked = db.mode === 'server' ? again(live.mark).catch(() => {}) : Promise.resolve();
  const [compendium, srdEffects, [characters, homebrew]] = await Promise.all([
    compendia('classes', 'species', 'backgrounds', 'feats', 'equipment'),
    // The mechanical overlay for SRD class features lives outside compendium/,
    // which srd_convert.py owns and overwrites on every run.
    // Lost is not missing: without it Rage, Defense and the rest count nothing.
    dataFile('srd-effects.json'),
    marked.then(() => {
      const seat = findSeat();
      // The rules before the first sheet is worked out, and so that the first roll knows its campaign.
      return Promise.all([again(() => db.list('characters')), again(() => db.list('homebrew')), seat, findRules(seat)]);
    }),
  ]);
  compendium.srdEffects = srdEffects;
  setState({ compendium });
  setState({ characters, homebrew, ready: true });

  // Who am I at this table? With none open the answer is "the only person
  // here". The seat has landed by now (findSeat), BEFORE the boot mode is
  // chosen: which shell exists depends on it, and it is not knowable from stale
  // local state - a device remembered as DM booting into an open table is a
  // player. And before selectCharacter, which WRITES: the app used to decide to
  // save an HP migration before it knew whether it was even allowed to.
  const last = localStorage.getItem('toonanvil.lastCharacter');
  const mine = ownHeroes(characters);
  const from = mine.length ? mine : characters;
  const first = from.find((c) => c.id === last) || from[0];

  // Legacy hash: the DM screen used to be one mode with lens tabs.
  const rawHash = location.hash.replace('#', '');
  const hash = rawHash === 'dm' ? 'dm-screen' : leadsTo(rawHash);
  // A table that is open but not started means everyone is still gathering,
  // and the lobby is where gathering happens - so that is where a boot lands
  // rather than dropping someone onto a character sheet with no sense that
  // anyone else is there. An explicit hash still wins: somebody who
  // bookmarked their sheet gets their sheet.
  const gathering = session.waiting() || (session.isOpen() && !session.started());
  const mode = visibleModes().some((m) => m.id === screenIn(hash))
    ? screenIn(hash)
    : gathering ? 'lobby'
      : (visibleModes()[0]?.id || 'build');
  // On its way while the hero is read. renderMode asks again, and says so if it fails.
  for (const id of new Set([mode, ...(hash === rawHash ? [] : [screenIn(rawHash)])])) MODES.find((m) => m.id === id)?.load().catch(() => {});
  if (first) await selectCharacter(first.id);
  if (leadsTo(rawHash) !== rawHash && mode === screenIn(hash)) history.replaceState(history.state, '', `#${hash}`);
  setState({ mode, part: mode === screenIn(hash) ? partIn(hash) : null, deep: mode === screenIn(hash) ? deepIn(hash) : null });

  // Watch BEFORE anything renders. The watcher baselines on the current
  // revision the moment it starts; putting it after the first paint left a
  // window where a change landing mid-boot - a forge closing, a grant - was
  // never delivered, because the baseline was taken after it. A screen that
  // exists must already be listening.
  await watchTheTable();

  // One watcher for the whole shell: the poll already knew the server had
  // gone, it simply never said so.
  renderServerDown(live.serverReachable());
  live.onReachChange(renderServerDown);
  seatWith(() => ({ dm: session.isDm(), table: session.current()?.campaignId || null }));
  live.onReachChange(sendOutbox);
  session.onOwnChange(() => { sendOutbox(); });
  setInterval(sendOutbox, 20000, true);      // one request can be lost while nothing says that the line is down
  sendOutbox();

  renderNav();
  await mountRibbon();
  await renderMode();
  started();
  watchForServer();
  // The first blow is worked out by the DM's fight (adjustHp). It is fetched now
  // that the screen is up, so that the blow need not wait for it.
  (window.requestIdleCallback || setTimeout)(() => {
    again(() => import('./modes/dm/runner.js')).catch(() => {});
  }, window.requestIdleCallback ? { timeout: 1000 } : 200);
  if (db.mode === 'server') {
    again(() => import('./modes/table/heard.js')).then((m) => m.listen()).catch(() => {});
    again(() => import('./ui/trade.js')).then((m) => m.listen()).catch(() => {});
    again(() => import('./ui/handin.js')).then((m) => m.listen()).catch(() => {});
    again(() => import('./ui/quick.js')).then((m) => m.listen()).catch(() => {});
    again(() => import('./ui/cards-live.js')).then((m) => m.listen()).catch(() => {});
    again(() => import('./ui/cast-live.js')).then((m) => m.listen()).catch(() => {});
  }

  // Overlays, in rank order. A table being open outranks the seat question:
  // the table decides the seat, so asking "player or DM?" under a join gate
  // would be noise. Neither appears in a sandbox - its whole point is being
  // free of ceremony.
  await mountGates();

  // Register the service worker last so a failure here never blocks boot.
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('./sw.js')
      .then((reg) => console.info('[toon-anvil] offline cache ready', reg.scope))
      .catch((err) => console.warn('[toon-anvil] service worker not registered', err));
  }

  console.info(
    `[toon-anvil] ready - storage: ${adapter.mode} (${adapter.label}), `
    + `${characters.length} characters`,
  );
}

watchPresses();
window.addEventListener('hashchange', async () => {
  const said = location.hash.replace('#', '');
  const hash = leadsTo(said);
  const mode = screenIn(hash);
  if (!visibleModes().some((m) => m.id === mode)) {
    // The DM may have opened it this moment, and the news is still on its way: ask before it is refused.
    if (!MODES.some((m) => m.id === mode)) return;
    await session.refresh().catch(() => {});
    if (location.hash.replace('#', '') !== said || !visibleModes().some((m) => m.id === mode)) return;
  }
  if (hash !== said) history.replaceState(history.state, '', `#${hash}`);
  setState({ mode, ...(partIn(hash) || getState().mode !== mode ? { part: partIn(hash), deep: deepIn(hash) } : {}) });
});

// The page itself can go: a reload, a closed tab, a phone that puts the app
// away. What is typed is sent, and the browser asks only while some is unsaved.
document.addEventListener('visibilitychange', () => { if (document.hidden) sendTyped(glass?.root); });
window.addEventListener('beforeunload', (e) => {
  sendTyped(glass?.root);
  const forms = [halfWritten(), ...waiting.values()];
  if (!drafts.size && !forms.some((f) => [...f].some(([k, v]) => v.value && k !== 'chronicle:readers'))) return;
  e.preventDefault();
  e.returnValue = '';
});

/* ------------------------------------------------------------------ */
/* find anything                                                       */
/* ------------------------------------------------------------------ */

// Fetched the first time somebody asks, and then opened in the same breath: a
// phone shows its keyboard only for a box that opens inside the tap.
let find = null;

async function openFind() {
  if (!getState().ready || document.querySelector('[aria-modal="true"]')) return;
  if (find) { find.open(); return; }
  try {
    const mod = await again(() => import('./ui/find.js'), [300, 900]);
    await mod.ready();
    find = mod;
  } catch {
    toast('Find did not open. Check the connection, then try again.', 'bad');
    return;
  }
  if (!document.querySelector('[aria-modal="true"]')) find.open();
}

const typingIn = (n) => Boolean(n?.isContentEditable
  || n?.matches?.('textarea, select, input:not([type=checkbox], [type=radio], [type=button], [type=range])'));

$('#find')?.addEventListener('click', openFind);
// A name in a text opens what it stands for (ui/links.js says how it is written). Heard here and not there: any
// screen can show such a text, and only a few of them read that file.
document.addEventListener('click', (e) => {
  const at = e.target.closest?.('.ref[data-link]')?.dataset.link;
  if (!at || !session.isDm()) return;
  again(() => import('./modes/dm/shared.js')).then((m) => m.openEntry(at.slice(0, at.indexOf('/')), at.slice(at.indexOf('/') + 1)),
    () => toast('That could not be opened. Press it again.', 'warn'));
});
window.addEventListener('keydown', (e) => {
  // The DM's desk has "/" in its own list of keys (modes/dm/desk-keys.js), and has pressed it by now.
  if (e.defaultPrevented || e.isComposing || e.altKey || e.repeat) return;
  const combo = (e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === 'k';
  if (!combo && (e.key !== '/' || e.ctrlKey || e.metaKey || typingIn(e.target))) return;
  e.preventDefault();
  openFind();
});

// Surface real failures instead of a blank page.
window.addEventListener('error', (e) => console.error('[toon-anvil]', e.error || e.message));
window.addEventListener('unhandledrejection', (e) => {
  if (e.reason?.told) { e.preventDefault(); return; }   // already on screen
  if (e.reason?.unsaved) {
    // Somebody pressed a button, and what they did was not kept. Whatever
    // screen it was, silence is the one wrong answer.
    e.preventDefault();
    console.warn('[toon-anvil]', e.reason.detail || e.reason);
    toast(e.reason.message, 'bad');
    return;
  }
  console.error('[toon-anvil]', e.reason);
  // Part of the app is fetched when it is first used. Lost on the way, the
  // press that asked for it did nothing.
  if (e.reason instanceof TypeError && /import|module/i.test(e.reason.message)) {
    toast('That did not work, because part of the app did not arrive. Try again. If it happens twice, reload the page.', 'bad');
  }
});

/**
 * A locked door and a broken one need different voices.
 *
 * Anything this browser is REFUSED during boot means "you have no seat
 * here yet", and the join gate already knows how to say that. Painting a
 * dead panel instead strands the visitor with no way forward - the control
 * that would let them in is the one that failed to render. So a refusal
 * tries the gate first, and only a genuine fault gets the panel.
 *
 * migrateHp already swallows the specific refusal that caused BOOT-1; this
 * is the general case, so the next write added to boot cannot resurrect it.
 */
// Only on the app's own page. The gym's page (sim/gym.html) loads screens too, and
// they name this file: the app that started in there took its storage in memory away.
if ($('#view')) boot().catch(async (err) => {
  console.error('[toon-anvil] boot failed', err);
  started();
  if (err?.refused) {
    try {
      await session.refresh();
      if (session.isOpen() && session.needsJoin()) {
        await mountGates();
        renderNav();
        renderWho();
        return;
      }
    } catch (gateErr) {
      // The gate could not be raised either - fall through and say so
      // plainly rather than leaving a blank page behind a caught error.
      console.error('[toon-anvil] the join gate could not be raised', gateErr);
    }
  }
  const missing = err?.status === 404 && ownComputer();
  $('#view').replaceChildren(el('div', { class: 'panel accent rivets' },
    el('h3', {}, 'Toon Anvil could not start'),
    el('p', {}, missing ? 'A rules file is missing. Make it again with '
      : 'Part of it was lost on the way here. Nothing you saved is gone.',
    missing ? el('code', {}, 'python tools/srd_convert.py') : null),
    el('div', { class: 'btnrow' }, el('button', { class: 'act',
      onClick: () => window.location.reload() }, 'Try again')),
    el('p', { class: 'mono muted' }, String(err?.message || err))));
});

export { MODES };
