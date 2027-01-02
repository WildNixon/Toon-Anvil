/**
 * THE CAMPAIGN TAB of the DM's one screen, which was a screen of its own, the
 * Deck. It has three heights (heights.js): the world is drawn here, a region in
 * region.js, a place in screen-campaign.js.
 *
 * The world: the day, the regions on the DM's map, what fills, who holds power
 * and what waits to be told. Each number is a chart that is dragged, stepped
 * with the arrow keys or typed into (ui/charts/edit.js), and saved and logged
 * the one way there is. What is changed now and then is folded, each part
 * behind its own button, and stays as the DM left it.
 *
 * screen-mode.js hangs this in its Campaign tab and gives it `desk`: the screen
 * as it stands, and where to say that the campaign was changed here. This file
 * draws itself, so a roll or a talk elsewhere does not draw the maps again.
 *
 * The sky is computed, never stored, so every client derives the same weather
 * from the campaign's seed.
 */

import { getState, setState, plainLinks, el, toast, keeping, captureFields, restoreFields, drafts, whenTyped, giveBack, bothWordings, savedField, sources, watch } from '../../core/store.js';
import * as sfx from '../../core/sfx.js';
import * as session from '../../core/session.js';
import * as live from '../../core/live.js';
import { forCampaign, logAfter, wholeLog } from '../../core/events.js';
import { playedOf } from '../../core/timeline.js';
import {
  listCampaigns, activeCampaign, changeCampaign, setActive, toPlay,
  newRegion, newFaction, currentRegion,
  newClock,
  listMaps, mapIsShown, changeMap, addMap, putOnTable, orderMaps, pinsInto, removeMap, logStanding,
} from '../../core/campaign.js';
import {
  booksToBegin, campaignStartBlock as foundingBlock, cleanTitle, holdsAdventure, onShelf,
} from './founding.js';
import { weatherFor, forecastFor } from '../../core/weather.js';
import { statTile, sheetPrompt } from '../../ui/kit.js';
import { draw as drawChart, dial } from '../../ui/charts/index.js';
import { buildMetric, boardOf } from '../../core/chartdata.js';
import { mapView, mapIdle, mapTrail, openPin, PIN_KINDS } from '../../ui/map.js';
import { changeRecord, db } from '../../core/db.js';
import {
  uploadPdf, listShelf, refileBook, removeBook, verdictLine,
  CATEGORIES as SHELF_CATEGORIES, CATEGORY_LABELS,
} from '../../core/shelf.js';
import { bookLink, dmTables, chartHeroes, wantedOnDeck } from './shared.js';
import { linkable } from '../../ui/links.js';
import { allPages, pagesOf } from '../../core/pages.js';
import { broughtIn } from '../../core/life.js';
import { heightPath, regionPins, regionsOf } from '../../core/heights.js';
import { worldButton } from './world-bring.js';
import { fits, listed, sideBySide, tuck, work } from './desk-fit.js';
import { setUpDone, studioBox, toSetUp } from './studio.js';
import { mapStrip } from './map-room.js';
import { allOpen, goHeight, heightNow, heightsBar, isOpen, setOpen, settle, allTogether, roomOpen, unfold, wayButton } from './heights.js';
import { pactLines, regionTab, regionsView } from './region.js';
import { comingBox, counterButtons, countsBox, houseBox, placeTab } from './screen-campaign.js';
import { fold } from './screen-parts.js';
import { mustFind } from './book-data.js';
import { boardPanel, boardWanted } from './board.js';
import { letGo, lostWords } from './lost-words.js';
import { openReview, reviewPanel, reviewing } from './adventure.js';
import { forgetBook } from '../../core/books-read.js';
import { bench, benchFirst, benchPanel, ingestFromShelf, splitText, useBench } from './bench.js';
import { offered, openQuests, questBoard, readQuests, repaintQuests } from './quests.js';
import { dmSay } from './timeline.js';
import { readSuggested } from './suggested.js';
import { state as fight, pull, tokensStayOn } from './runner.js';
import { fillClock, isFull, turnDay as passDay } from '../../core/strikes.js';
import { aThing, daysOf, isAside, isDone } from '../../core/crafting.js';
import { tiesOf } from '../../core/ties.js';
import { calendarPanel } from './calendar.js';
import { movesPanel } from './moves.js';
import { isOn as worldMoves, waitsOf } from '../../core/moves.js';
import { deckDay, once, readEvents, repaintDays } from './days.js';
import { readPacks } from './realm-here.js';
import { dayNow, heldTo, landMade, makers } from './landing.js';
import { clockSet, dayTurned, finishThem, strikePart } from './strikes.js';
import { lookAtReady, readyList } from './reveal.js';
import { lookButton } from './look.js';
import { answering, ripplesOf } from '../../core/ripples.js';
import { standingStep, standingWords } from '../../core/regard.js';

export const title = 'Deck';

let container = null;
let screen = null;       // what screen-mode.js gives: { stand(id), took(campaign), reread() }
let ready = false;       // read once, so there is something to draw
let painted = null;      // the height that is drawn
let unfolded = '';       // and what of it was unfolded
let unsubscribe = null;
let tables = null;
let campaign = null;
let all = [];
let mapRecord = null;
let mapHandle = null;
let maps = [];           // this campaign's, by name
let viewing = null;      // the one looked at, or null: the one on the table
let events = [];         // the log as this seat reads it, read before a draw
let encounter = null;    // the fight, for the one chart that shows it
let pagesHere = [];  // the pages as the Deck last read them, for what came in out of a book
// GET /api/shelf result; null means "fetch on next draw". The Deck reads it
// lazily so an offline solo Deck still renders everything else.
let shelfListing = null;
let shelfFetching = false;
// Book slug stashed by the workshop's "Open in the Deck" bridge - read once,
// used to highlight (never auto-open) the matching row.
let highlightSlug = null;
let freshSlug = null;    // the same book, for the strip that offers to open an adventure
let landOn = null;      // the same book, until the shelf was scrolled to

/** One in-flight shelf fetch, however many panels ask in a single draw. */
function ensureShelfListing() {
  if (shelfListing !== null || shelfFetching) return;
  shelfFetching = true;
  listShelf().then((r) => {
    shelfFetching = false;
    shelfListing = r;
    if (here()) draw();
  });
}

/** Is it on the screen? The Campaign tab takes the name off its host when it is left. */
const here = () => Boolean(container?.isConnected && container.dataset.rendered === 'dm-deck');

/** `read` is every page of the campaign when the screen has only just asked for them. True when it was opened for one thing, and stands at that. */
export async function render(root, desk, read = null) {
  container = root;
  const feed = live.fromHere();
  screen = desk;
  useBench({ campaign: () => campaign, amend, draw: deckDraw });
  // Entering the mode re-reads the shelf: it is server state another surface
  // (the workshop drop, the CLI) may have grown since the Deck last looked.
  shelfListing = null;
  try {
    highlightSlug = sessionStorage.getItem('toonanvil.deckOpenBook');
    sessionStorage.removeItem('toonanvil.deckOpenBook');
  } catch { highlightSlug = null; }
  freshSlug = highlightSlug;
  landOn = highlightSlug;
  const want = wantedOnDeck();
  if (want?.map) { viewing = want.map; setOpen('maps', true); }
  const board = boardWanted();
  if (board) setOpen('charts', true);
  // The book lies in the shelf, at the end of the world.
  if (landOn) setOpen('books', true);
  // All of it at once, and the pages one time for everybody on this screen.
  const pages = read || allPages();
  [tables, pagesHere] = await Promise.all([dmTables(), pages.catch(() => pagesHere), refresh(), readQuests(true, pages), readEvents(true, pages), readPacks(), lookAtReady(pages)]);
  if (root !== container || !here()) return;
  ready = true;
  if (want?.pin) openPin(`deck:${want.map}`, want.pin);
  if (want?.adventure) openReview({ ...want.adventure, campaign, redraw: deckDraw });
  draw();
  if (want?.book) await openBook(want.book.slug, want.book.name);
  const map = Boolean(want?.map) && mapRecord?.id === want.map;
  if (map) showMap(want.pin);
  if (board) showBoard();

  if (unsubscribe) unsubscribe();
  unsubscribe = feed.subscribe(['campaigns', 'maps', 'table', 'events', 'characters', 'pages'], async (news) => {
    const left = () => !here();
    if (left()) {
      unsubscribe?.(); unsubscribe = null; return;
    }
    if (!news.gap && news.changes.every((c) => c.kind === 'pages')) {
      // A suggestion is told as a page (serve.py). Nothing else here is one.
      if (await readSuggested() && !left()) { await mapIdle(); if (!left()) draw(); }
      return;
    }
    if (live.onlyEvents(news)) {
      // Somebody rolled. Only the charts can say anything new about that.
      await hearLog();
      return;
    }
    if (news.gap || news.changes.some((c) => c.kind === 'characters')) {
      setState({ characters: await db.list('characters') });
    }
    await refresh();
    await mapIdle();
    if (!left()) draw();
  });
  return map || Boolean(board || want?.book || want?.adventure || highlightSlug);
}

async function refresh() {
  // Read before the draw, so every chart comes with its numbers and nothing
  // on the page moves when they arrive.
  const rest = Promise.all([
    wholeLog().then((log) => { events = log; }, () => {}), readSuggested(),
    fight.combatants.length ? null : pull().catch(() => null),
  ]);
  all = await listCampaigns();
  const mine = campaign;
  campaign = await activeCampaign(all);
  // Asked for before our own last change and answered after it: nobody will
  // tell this screen again, because the change was its own.
  if (mine && campaign?.id === mine.id && String(mine.updatedAt || '') > String(campaign.updatedAt || '')) campaign = mine;
  await readMaps();
  if (campaign) screen.took(campaign);
  const [, , shared] = await rest;
  encounter = fight.combatants.length ? fight : shared;
  // Struck on another screen, which was closed before it had done the rest.
  if (campaign) {
    finishThem(campaign, (saved) => {
      adopt(saved);
      if (here()) draw();   // it can be taken back now
    });
  }
}

/**
 * What was typed and not sent at a height the DM left, or in a part they
 * folded, and the lists they had open there: it waits here until its field is
 * drawn again. Only then: a form that is gone because it was sent has nothing
 * to wait. A chart's own number is no words, and what whenTyped() holds waits there.
 */
const waiting = new Map();
const WAITS = 'details[data-keep], textarea[data-keep], input[data-keep]:not([type="checkbox"], [type="radio"], [type="file"])';

function draw() {
  if (!ready) return;
  const typed = captureFields(container);
  const mine = new Set([...container.querySelectorAll(WAITS)].filter((n) => !n.closest('.chart') && !drafts.has(n.dataset.keep)).map((n) => n.dataset.keep));
  const was = `${painted} ${unfolded}`;
  paint();
  const there = new Set([...container.querySelectorAll('[data-keep]')].map((n) => n.dataset.keep));
  restoreFields(container, new Map([...waiting, ...typed]));
  for (const key of there) waiting.delete(key);
  if (`${painted} ${unfolded}` === was) return;
  for (const key of mine) if (typed.has(key) && !there.has(key)) waiting.set(key, { ...typed.get(key), focused: false, untouched: false });
}
const deckDraw = () => { if (here()) draw(); };
// The counts of the table stand on the world, and a press on one moves no campaign.
watch('ruleCounts', () => mapIdle().then(deckDraw));
watch('tableRules', () => mapIdle().then(deckDraw));

/**
 * The screen around this one was drawn. `now` is its campaign. This is drawn
 * again when it has something new to say, and always when `all`: then it was
 * something of the tab itself that was pressed.
 */
export async function heard(now, { all = false } = {}) {
  if (!here() || !ready) return;
  if ((now?.id || null) !== (campaign?.id || null)) {
    await refresh();
    if (here()) draw();
    return;
  }
  const newer = now && String(now.updatedAt || '') > String(campaign.updatedAt || '');
  if (newer) campaign = now;
  if (all || newer || painted !== heightPath(at()) || painted !== 'world') draw();
}
/** The height that is drawn, as the address says it. */
export const standsAt = () => painted;
const at = () => heightNow(campaign, screen.stand());

/** Something came in out of a book, or went again: what offered to open it has had its answer. */
async function cameIn() {
  shelfListing = null;
  freshSlug = null;
  [pagesHere] = await Promise.all([allPages().catch(() => pagesHere), refresh(), readQuests(true)]);
  await screen.reread();
}

function paint() {
  const S = screen.stand();
  const now = heightNow(campaign, S);
  const moved = painted !== null && painted !== heightPath(now);
  painted = heightPath(now);
  unfolded = allOpen();
  const drawn = now.h === 'region' ? [regionTab(S, now.id, regionDesk(), draw)]
    : now.h === 'place' ? [placeTab(now.id === S.scene?.id ? S : screen.stand(now.id), { pinsTo, mapOf: (id) => maps.find((m) => m.id === id) || null })] : world(S);
  container.replaceChildren(...[campaign ? heightsBar(now, { campaign, pages: S.pages, scenes: S.scenes }) : null, ...drawn].filter(Boolean));
  settle(now, { campaign, scene: S.onStage });
  if (moved) arrive();
}

/** Another height: its beginning is in sight, and the keyboard is on the way back up. */
function arrive() {
  requestAnimationFrame(() => {
    const bar = container.querySelector('.heights');
    if (!bar || !here()) return;
    if (bar.getBoundingClientRect().top < 0) window.scrollTo(0, 0);
    if (document.activeElement === document.body) bar.querySelector('[aria-pressed="true"]')?.focus({ preventScroll: true });
  });
}

/* ------------------------------------------------------------------ */
/* the world                                                           */
/* ------------------------------------------------------------------ */

const pair = (...sides) => el('div', { class: 'desk-pair' }, sides.map((inside) => el('div', {}, inside)));

const roomKeys = (rooms) => el('div', { class: 'heights-rooms', role: 'group', 'aria-label': 'More of the world' }, roomOpen() ? el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'open:world',
  onClick: () => { rooms.forEach(([key]) => setOpen(key, false)); draw(); } }, 'The world') : null, rooms.filter(([key]) => key !== 'moves' && (key !== 'campaigns' || isOpen(key))).map(([key, words]) => unfold(key, key === 'quests' && openQuests(campaign) ? `${words} (${openQuests(campaign)})` : words, draw)), roomOpen() || allTogether() ? wayButton(draw) : null);
/** What the world waits for: an answer to its lines, or the turn whose days are over. */
function movesWait() {
  const { open, over } = waitsOf(campaign);
  return open ? ` (${open})` : over ? ' (a turn is over)' : '';
}

function world(S) {
  // A review in progress is the current work, and takes the whole of it.
  if (reviewing() && !benchFirst()) return [reviewPanel({ campaign, after: cameIn, redraw: deckDraw })];
  const fresh = freshAdventure();
  if (!campaign) return [fresh, newCampaignPanel()];
  const desk = () => ({ campaign, log: events, keep: (saved) => { adopt(saved); draw(); }, goTo: (day) => turnDay(null, day) });
  // The parts that are prepared between two nights, each behind its own button.
  const rooms = [
    ['quests', 'Quests', () => [questBoard({ campaign, events: () => events, onCampaign: adopt })]],
    ['moves', null, () => [movesPanel(desk)]],
    ['calendar', 'Calendar', () => [calendarPanel(desk)]],
    ['maps', 'Maps', () => [livingMaps(S), mapPanel()]],
    ['studio', 'Art, voices and sounds', () => [studioBox(S)]],
    ['charts', 'Charts', () => [el('div', { 'data-board': '' }, theBoard()), pair(coinPanel(), standingsPanel())]],
    ['house', 'House rules', () => [houseBox(S)]],
    // Campaigns has its key in here while it is shut: the list at the top changes from one to another, and a row holds seven.
    ['books', 'Books and campaigns', () => [bench() ? null : ingestPanel(), isOpen('campaigns') ? null : el('div', { class: 'btnrow' }, unfold('campaigns', 'Campaigns', draw))].filter(Boolean)],
    ['campaigns', 'Campaigns', () => [campaignPanel()]],
  ];
  // A campaign that came out of a book: what can be made of it stands open once, as soon as there are scenes to make it of.
  if (toSetUp(campaign) && S.scenes.length && !bench() && setUp !== campaign.id) { setUp = campaign.id; setOpen('studio', true); requestAnimationFrame(() => document.querySelector('[data-room="studio"]')?.scrollIntoView({ block: 'start' })); }
  const waiting = toSetUp(campaign) && S.scenes.length && !isOpen('studio') ? el('div', { class: 'strip', 'data-setup': '' }, el('span', { class: 'grow' }, 'Set up the campaign: its maps, pictures, voices and sounds, with what each costs.'),
    unfold('studio', 'Set it up', draw, { small: true }), el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'setup:later', onClick: () => setUpDone(S).then(draw) }, 'Not now')) : null;
  // A part that is open, or a book that is filed, is the work then, and takes the length it needs.
  if (fits(S) && !bench() && !rooms.some(([key]) => isOpen(key))) {
    return [work('world', { top: [fresh, waiting, lostWords({ campaign, map: mapRecord, maps, redraw: draw }), campaign.sourceSlug && !broughtIn(campaign, pagesOf(pagesHere, campaign)) ? bookNudge() : null, dialsPanel()],
      left: regionsPanel(), right: [sideBySide(clocksPanel(), comingBox(S)), countsBox(S), readyList(campaign, { always: true })],
      folds: [tuck('factions', 'Who holds power', listed((campaign.factions || []).map((f) => f.name || 'No name')) || 'Nobody yet', factionsPanel()), roomKeys(rooms)] })];
  }
  return [fresh, waiting, lostWords({ campaign, map: mapRecord, maps, redraw: draw }),
    // Filing a book is the current work too. A campaign founded on one that was not looked through yet has a line instead.
    bench() ? ingestPanel() : campaign.sourceSlug && !broughtIn(campaign, pagesOf(pagesHere, campaign)) ? bookNudge() : null,
    dialsPanel(),
    roomKeys(rooms),
    ...rooms.filter(([key]) => isOpen(key)).flatMap(([key, , make]) => make().map((panel) => { panel.dataset.room = key; return panel; })),
    ...(roomOpen() ? [] : [regionsPanel(),
      pair([clocksPanel(), countsBox(S)], [comingBox(S), readyList(campaign, { always: true })]), factionsPanel()])];
}

let setUp = null;              // the campaign whose setup was opened by itself. Once is enough
const movesKey = () => unfold('moves', `The world moves${movesWait()}`, draw, { small: true });

/** What a region is changed with: the ways this file has already. */
const regionDesk = () => ({ campaign, tables, change: amendAndDraw, moveParty,
  priceChart: (id) => chart('prices', 'bars', 'region-price', { edit: EDITS.price, title: 'What things cost here' }, { who: [id] }) });

/* ---- the map the regions stand on, and the pins that lead to a page ---- */

const whole = new Map();       // a map's id -> its whole record, or null while it is read
/** All the maps with their pins, as far as they are read. The rest comes, and the tab is drawn again. */
function mapsRead() {
  const wanted = maps.filter((m) => m.id !== mapRecord?.id && whole.get(m.id)?.stamp !== String(m.updatedAt || ''));
  for (const m of wanted) whole.set(m.id, { stamp: String(m.updatedAt || ''), map: whole.get(m.id)?.map || null });
  if (wanted.length) {
    Promise.all(wanted.map((m) => db.get('maps', m.id).then((map) => { whole.get(m.id).map = map; }, () => {})))
      .then(() => mapIdle()).then(deckDraw);
  }
  return maps.map((m) => (m.id === mapRecord?.id ? mapRecord : whole.get(m.id)?.map)).filter(Boolean);
}
/** The one with the most regions on it, and of two alike the one on the table. */
function worldMap() {
  const many = (m) => regionPins(m, campaign).length * 2 + (m.id === campaign.mapId ? 1 : 0);
  return mapsRead().sort((a, b) => many(b) - many(a))[0] || null;
}
const pinsTo = (pageId) => mapsRead().flatMap((map) => (map.pins || []).filter((pin) => pin.linkKind === 'page' && pin.linkId === pageId).map((pin) => ({ map, pin })));

/* ------------------------------------------------------------------ */
/* the charts, and the one way each number is changed                  */
/* ------------------------------------------------------------------ */

/** A chart of the campaign as it stands, for this screen. */
const chart = (metric, form, id, more = {}, ask = {}) => drawChart(
  buildMetric(metric, events, { campaign, seat: 'dm', form, ...ask }), { id, ...more });

/**
 * Change the campaign and save it: the only way this screen writes one. The
 * change is made to the campaign as it is NOW, which another of the DM's
 * screens may have changed since the button was drawn, and it may run twice.
 * So it works from what it is given. The one on screen is replaced only by
 * what was saved, so a save that fails leaves nothing behind.
 */
async function amend(change) {
  let did = true;
  const saved = await changeCampaign(campaign, (c) => { did = change(c) !== false; });
  adopt(saved);
  return did;
}

/** News may have brought a later one, or another campaign, meanwhile. */
function adopt(saved) {
  if (campaign?.id === saved.id && String(saved.updatedAt || '') >= String(campaign.updatedAt || '')) {
    campaign = saved;
    // The row at the top and the side go by it as well.
    screen.took(saved);
  }
}

/**
 * The same, for a button: true when it was saved, and the screen says so when
 * it was not. `field` is the input the words came from. It is emptied at once,
 * so a second tap adds nothing, and gets them back if they were not kept.
 */
async function amendAndDraw(change, field = null) {
  const typed = field?.value;
  if (field) field.value = '';
  let did = false;
  try { did = await amend(change); } catch (err) {
    toast(err.message || String(err), 'bad');
    if (field) giveBack(field.dataset.keep, typed);
  }
  draw();
  return did;
}

const faction = (c, id) => (c.factions || []).find((x) => x.id === id);

async function setStanding(id, value) {
  if (!await amend((c) => {
    if (!faction(c, id)) return false;
    faction(c, id).standing = value;
    return true;
  })) return false;
  const f = faction(campaign, id);
  if (!f) return moved();
  await logStanding(campaign, f, value);
  return moved();
}

/**
 * The DM's answer to one line of rippleLines(). The change goes to
 * changeCampaign() as it is: inside amend()'s it would ripple once more.
 */
async function answerRipple(line, yes) {
  const { change, done } = answering(line.id, line.by, yes);
  try { adopt(await changeCampaign(campaign, change)); } catch (err) { toast(err.message || String(err), 'bad'); return moved(); }
  const did = done();
  const f = did && faction(campaign, did.factionId);
  if (!did) toast('That has changed since', 'warn');
  else if (yes && f) await logStanding(campaign, f, did.value);
  return moved();
}

async function setPrice(id, value) {
  let region = null;
  if (!await amend((c) => {
    region = c.regions.find((x) => x.id === id);
    if (!region) return false;
    region.priceMod = value;
    return true;
  })) return false;
  await logAfter('price_changed', { regionId: region.id, name: region.name, value, day: campaign.day },
    { campaignId: campaign.id });
  return moved();
}

async function setClock(id, filled) {
  let did = null;
  await amend((now) => { did = fillClock(now, id, filled); });
  if (!did) return false;
  await clockSet(campaign, did, adopt);
  return moved();
}

/** Saved and told: the charts read the log again, and the page is redrawn. */
async function moved() {
  events = await wholeLog().catch(() => events);
  if (here()) draw();
  return true;
}

/** One day on, or straight to a day. False when it was not saved. */
async function turnDay(field = null, to = null) {
  let struck = [];
  if (!await amendAndDraw((c) => {
    // The day carries the clocks with it: pressure that only moves when
    // somebody remembers is not pressure.
    struck = passDay(c, to);
  }, field)) return;
  const drawn = campaign;
  const landed = await dayTurned(campaign, struck, adopt, { jumped: to !== null });
  // The day is on the screen already. A strike changes the campaign once more.
  if (campaign === drawn && !landed) await hearLog(); else await moved();
}

/** The DM lets a job stand that the book does not have, or drops it. */
async function settleJob(hero, job, allow) {
  if (allow) {
    if (await landMade(campaign, { hero: hero.id, job: job.id })) await moved();
    return;
  }
  try {
    await changeRecord('characters', hero, (c) => (c.making?.id === job.id ? { ...c, making: null } : c));
  } catch (err) {
    toast(`${hero.name || 'Unnamed'}'s ${job.name} is still there. ${err.message}`, 'warn');
    return;
  }
  setState({ characters: await db.list('characters').catch(() => getState().characters) });
  toast(`${hero.name || 'Unnamed'}'s ${job.name} is dropped`, 'ok');
  await moved();
}

/** "Being made: Kim, a Longsword, 1 of 2 days", or null: nobody makes anything here. */
function beingMade() {
  const now = dayNow(campaign);
  const jobs = makers(getState().characters, campaign);
  if (!jobs.length) return null;
  const line = el('p', { class: 'fine being-made' }, `Being made: ${jobs.map(({ name, making: job }) => `${name || 'Unnamed'}, ${
    aThing(job.name, job.item?.qty || 1)}, ${!isDone(job, now) && isAside(job, now) ? 'put aside at ' : ''}${daysOf(job, now)}`).join('; ')}`);
  // A job the book does not have is never landed by itself: the DM is told why, and says what becomes of it.
  const odd = jobs.map((hero) => ({ hero, job: hero.making, why: heldTo(hero).why })).filter((x) => x.why);
  if (!odd.length) return line;
  return el('div', {}, line, odd.map(({ hero, job, why }) => {
    const done = isDone(job, now);
    const press = (words, allow) => el('button', { class: 'act ghost small', type: 'button', 'data-keep': `unbooked:${hero.id}:${words}`,
      'aria-label': `${words}: ${hero.name || 'Unnamed'}'s ${job.name}`, onClick: () => once(`unbooked:${hero.id}:${words}`, () => settleJob(hero, job, allow)) }, words);
    return el('div', { class: 'desk-row', 'data-unbooked': hero.id },
      el('p', { class: 'fine grow' }, `${hero.name || 'Unnamed'}'s ${job.name} was not begun on the sheet as the book has it: ${why}. `,
        'It is not put in their pack by itself.'),
      el('span', { class: 'btnrow' }, done ? press('Put it in their pack', true) : null, press('Drop it', false)));
  }));
}

/** The party goes to a region: from its row, or from the flag on the map. */
async function moveParty(regionId) {
  let region = null;
  if (!await amendAndDraw((c) => {
    region = c.regions.find((r) => r.id === regionId);
    c.currentRegionId = regionId;
    // The players are there: from now on they know of it.
    if (region?.shown === false) delete region.shown;
  })) return;
  sfx.play('travel');
  toast(`The party crossed into ${region?.name || 'a new region'}`, 'ok');
  await logAfter('region_moved', { regionId, regionName: region?.name, day: campaign.day },
    { campaignId: campaign.id });
}

const EDITS = {
  standing: { min: -10, max: 10, step: 1, label: (r) => `${r.label} standing`, onCommit: (r, v) => setStanding(r.id, v),
    valueText: (_, v) => standingWords(v), note: standingStep },
  clock: { min: 0, step: 1, label: (r) => `${r.label} filled`, onCommit: (r, v) => setClock(r.id, v) },
  price: { min: 0.5, max: 2, step: 0.05, label: (r) => `${r.label} price dial`, onCommit: (r, v) => setPrice(r.id, v),
    valueText: (r, v) => `${v} times the usual price` },
};

/* The board's charts take the same hands. Their names say which chart, since
   the same faction may be on the page twice. */
function boardEdits(entry) {
  const how = { standings: entry.form === 'diverging' && EDITS.standing, clocks: EDITS.clock, prices: EDITS.price }[entry.metric];
  return how ? { ...how, label: (r) => `On the board, ${how.label(r)}` } : null;
}

const theBoard = () => boardPanel({ campaign, heroes: chartHeroes(), events, encounter, edits: boardEdits,
  save: (change) => amendAndDraw((c) => { c.board = change(boardOf(c, { seat: 'dm' })); }) });

/** What the quests and the calendar take out of the log. */
const outOfLog = () => (campaign ? [offered(events, campaign),
  playedOf(forCampaign(events, campaign.id).events, { today: Number(campaign.day) || 1, say: (ev) => dmSay(ev, campaign) })
    .map((x) => [x.id, x.at, x.text, x.mark])].map((x) => JSON.stringify(x)) : []);

/** Read the log again and draw what it feeds: the board, the two charts of
    days gone by, and the rest only when a new line is one it shows. */
async function hearLog() {
  const was = outOfLog();
  events = await wholeLog().catch(() => events);
  if (!campaign || !here()) return;
  const swap = (sel, make) => {
    const host = container.querySelector(sel);
    if (host) keeping(host, () => host.replaceChildren(make()));
  };
  swap('[data-board]', theBoard);
  swap('[data-chart-of=coin]', coinChart);
  swap('[data-chart-of=standings]', standingsOverTime);
  const [quests, days] = outOfLog();
  if (quests !== was[0]) repaintQuests();
  if (days !== was[1]) repaintDays();
}

function showBoard() {
  const at = container.querySelector('#chart-board h3');
  at?.scrollIntoView({ block: 'center' });
  at?.focus({ preventScroll: true });
}

/* ------------------------------------------------------------------ */
/* clocks                                                              */
/* ------------------------------------------------------------------ */

/**
 * Pressure that fills. Each clock is a dial with its own few switches beside
 * it: press a part, drag the hand, step it with the arrow keys or type.
 */
function clocksPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(headed('Clocks', 'clocks', 'Add or change', 'Add or change clocks'));
  const all = campaign.clocks || [];
  const tools = isOpen('clocks');
  // What struck today can still be taken back, so it is in sight. Then those that run, the fullest first: they are
  // what the DM must see. Those that are done stand last. With the tools all of them stand in their own order.
  const today = all.filter((c) => c.fired && !c.fired.undone && c.fired.day === campaign.day);
  const others = all.filter((c) => !today.includes(c)).sort((a, b) => isFull(a) - isFull(b) || b.filled / b.size - a.filled / a.size);
  const few = Math.max(1, FEW - today.length);
  const clocks = tools ? all : [...today, ...others.slice(0, few)];
  const rest = tools ? [] : others.slice(few);

  if (!clocks.length) {
    panel.append(el('p', { class: 'muted fine' },
      'No clocks yet. A clock is a promise with a countdown: the ritual '
      + 'completes, the siege lands, the debt comes due.'));
  }

  const save = (make, field) => amendAndDraw((c) => { c.clocks = make(c.clocks || []); }, field);
  const change = (c, patch) => save((list) => list.map((x) => (x.id === c.id ? { ...x, ...patch } : x)));

  const cards = () => el('div', { class: `clock-cards${tools ? '' : ' is-few'}` });
  const rows = cards();
  const more = cards();
  for (const c of [...clocks, ...rest]) {
    const row = el('div', { class: 'clock-row', dataset: { id: c.id } });
    row.append(dial({ id: `deck-clock-${c.id}`, label: c.label, filled: c.filled, size: c.size,
      edit: { ...EDITS.clock, onCommit: (_, v) => setClock(c.id, v), label: () => `${c.label} filled` } }));
    const strike = () => strikePart(c, { campaign, keep: adopt, redraw: moved, change: (patch) => change(c, patch) });
    if (!tools) {
      if (c.fired && !c.fired.undone) row.append(strike());
      (rest.includes(c) ? more : rows).append(row);
      continue;
    }
    row.append(el('div', { class: 'clock-tools' },
      el('button', {
        class: 'act small ghost', 'aria-pressed': String(!!c.public), 'data-keep': `clock:show:${c.id}`,
        title: c.public ? 'The players can see this one'
          : 'Hidden: the server strips it from what players receive',
        onClick: () => change(c, { public: !c.public }),
      }, c.public ? 'shown' : 'secret'),
      el('button', {
        class: 'act small ghost', 'aria-pressed': String(!!c.advanceOnDay), 'data-keep': `clock:daily:${c.id}`,
        title: 'Fill one part every time the day advances',
        onClick: () => change(c, { advanceOnDay: !c.advanceOnDay }),
      }, c.advanceOnDay ? 'ticks daily' : 'manual'),
      renameButton(c.label, 60, (label) => change(c, { label })),
      el('button', {
        class: 'act ghost small', 'aria-label': `Remove ${c.label}`, title: 'Remove this clock',
        onClick: () => {
          if (window.confirm(`Remove the clock ${c.label}?`)) save((list) => list.filter((x) => x.id !== c.id));
        },
      }, '×')));
    row.append(strike());
    rows.append(row);
  }
  if (clocks.length) panel.append(rows);
  if (!tools) {
    if (rest.length) panel.append(fold('clocks', `And ${rest.length} more`, more));
    return panel;
  }

  const label = el('input', {
    type: 'text', placeholder: 'The ritual completes',
    'aria-label': 'Clock name', 'data-keep': 'clock-name',
  });
  panel.append(el('div', { class: 'desk-add' }, label, el('button', {
    class: 'act ghost',
    onClick: () => {
      const name = label.value.trim();
      if (!name) return;
      const clock = newClock(name);
      save((list) => [...list, clock], label);
    },
  }, 'Start a clock')));
  panel.append(counterButtons(all, (name, size) => save((list) => [...list, newClock(name, size)])));
  return panel;
}

const FEW = 3;
/** The name of a part of the world, with the button that unfolds what changes it. */
const headed = (name, key, words, spoken) => el('div', { class: 'heights-head' }, el('span', { class: 'lvl' }, name), unfold(key, words, draw, { small: true, name: spoken }));

/** Rename in the small sheet every other one-word question uses. */
function renameButton(was, most, keep) {
  return el('button', {
    class: 'act ghost small', 'aria-label': `Rename ${was}`,
    onClick: async () => {
      const name = await sheetPrompt({ title: 'Rename', label: 'New name', value: was });
      if (name === null || !name.trim() || name.trim() === was) return;
      await keep(name.trim().slice(0, most));
    },
  }, 'Rename');
}

function bookNudge() {
  const strip = el('div', { class: 'strip' });
  strip.append(el('span', { class: 'grow' },
    `The book is on the shelf — ingest ${cleanTitle(campaign.sourceName)} `
    + 'to lay out regions and factions.'));
  strip.append(el('button', {
    class: 'act small',
    onClick: () => openBook(campaign.sourceSlug, campaign.sourceName),
  }, 'Open the book'));
  return strip;
}

/* ------------------------------------------------------------------ */
/* dials                                                               */
/* ------------------------------------------------------------------ */

function dialsPanel() {
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, campaign.name));

  const region = currentRegion(campaign);
  const sky = region
    ? weatherFor(tables, { seed: campaign.seed, day: campaign.day, region })
    : null;
  const status = session.current() || {};
  const players = (status.profiles || []).filter((p) => p.role === 'player');

  const dials = el('div', { class: 'grid stats today' });
  dials.append(statTile('Day', campaign.day, campaign.calendar ? deckDay(campaign, campaign.day) : 'of the campaign'));
  dials.append(statTile('The sky', sky ? sky.summary : '—',
    region ? region.name : 'add a region below'));
  dials.append(statTile('The party', region ? region.name : '—',
    region ? region.terrain : 'no region yet'));
  dials.append(statTile('Table', session.isOpen()
    ? `${players.length} joined` : 'solo',
  session.isOpen() ? `forge ${session.forgeOpen() ? 'open' : 'shut'}` : 'host from the Lobby'));
  if (campaign.sourceSlug) {
    // Last tile on purpose: the frozen flow regexes read the first 'Day'
    // and the first 'The sky' in text order, and those live above.
    dials.append(statTile('The book', cleanTitle(campaign.sourceName),
      'ingest it again any time',
      () => openBook(campaign.sourceSlug, campaign.sourceName)));
  }
  panel.append(dials);

  if (sky?.event) {
    panel.append(el('p', { class: 'today-event' }, `Today: ${sky.event}`));
  }

  // The week ahead, computed - never stored. Deterministic weather means
  // seven pure calls; players could derive the same week from the public
  // seed, which is the point. Tiles never say 'The sky' and sit below the
  // stats grid, so the flow regexes that read the first match stay true.
  if (region && isOpen('today')) {
    panel.append(el('div', { class: 'eyebrow' }, 'The week ahead'));
    const week = el('div', { class: 'week' });
    forecastFor(tables, {
      seed: campaign.seed, day: campaign.day, region,
    }, 7).forEach((f, i) => {
      if (!f) return;
      week.append(el('span', {
        class: `week-day${f.event ? ' is-event' : ''}`,
        ...(f.event ? { title: f.event } : {}),
      }, `${i === 0 ? 'Today' : deckDay(campaign, f.day, true)} — ${f.summary}${f.event ? ' !' : ''}`));
    });
    panel.append(week);
  }

  const made = beingMade();
  if (made) panel.append(made);

  const row = el('div', { class: 'btnrow today-do' });
  row.append(el('button', {
    class: 'act', 'data-keep': 'scr:day',
    title: 'End the day. Tomorrow has its own sky.',
    onClick: () => turnDay(),
  }, 'Advance the day'));
  row.append(unfold('today', 'The week, or another day', draw, { small: true }));
  // It is the days that bring it. A world that stands still is set moving from its factions.
  if (worldMoves(campaign)) row.append(movesKey());
  panel.append(row);
  if (!isOpen('today')) return panel;
  // The manual hand on the calendar: type a day, go there. Deterministic
  // weather makes any day recomputable, so jumping is honest time travel.
  // (An input's value never appears in textContent - the flow that reads
  // the number after 'Day' cannot see this control.)
  const jump = el('input', {
    type: 'number', min: '1', step: '1', placeholder: 'day...',
    'aria-label': 'Jump to day', class: 'is-short', 'data-keep': 'jump-day',
  });
  const far = el('div', { class: 'btnrow' });
  far.append(jump);
  far.append(el('button', {
    class: 'act ghost',
    title: 'Set the calendar to that day outright',
    onClick: async () => {
      const d = Math.max(1, Math.floor(Number(jump.value)));
      if (!Number.isFinite(d) || !jump.value || d === campaign.day) return;
      await turnDay(jump, d);
    },
  }, 'Go to that day'));
  const look = lookButton();
  if (look) far.append(look);
  panel.append(far);
  return panel;
}

/* ------------------------------------------------------------------ */
/* the map                                                             */
/* ------------------------------------------------------------------ */

// Each map read here, and how the server last had it. By the record and not in
// one place, because a pin can be moved after a newer copy was read and before
// the screen is drawn from it.
const mapSaved = new WeakMap();
let mapSaves = 0;

function holdMap(rec) {
  mapRecord = rec || null;
  if (rec) mapSaved.set(rec, structuredClone(rec));
}

/**
 * Save what was done to the pins here, and only that: another screen of the
 * DM's may have moved, added or removed one in the same moment. False when it
 * was not saved.
 */
async function saveMap(map) {
  const base = mapSaved.get(map) || map;
  const was = new Map((mapSaved.get(map)?.pins || []).map((p) => [p.id, p]));
  const now = structuredClone(map.pins || []);
  const gone = new Set([...was.keys()].filter((id) => !now.some((p) => p.id === id)));
  const touched = now.map((p) => {
    const old = was.get(p.id);
    return { pin: p, fresh: !old, keys: Object.keys(p).filter((k) => JSON.stringify(p[k]) !== JSON.stringify(old?.[k])) };
  }).filter((t) => t.fresh || t.keys.length);
  if (!gone.size && !touched.length) return true;
  mapSaves += 1;
  let saved = null;
  try {
    saved = await changeRecord('maps', base, (m) => {
      m.pins = (m.pins || []).filter((p) => !gone.has(p.id));
      for (const { pin, fresh, keys } of touched) {
        const there = m.pins.find((p) => p.id === pin.id);
        if (there) for (const k of keys) {
          there[k] = ['note', 'tell'].includes(k) ? bothWordings(there[k], was.get(pin.id)?.[k], pin[k]) : pin[k];
        }
        else if (fresh) m.pins.push(structuredClone(pin));
      }
      return m;
    });
  } catch (err) { toast(err.message || String(err), 'bad'); }
  mapSaves -= 1;
  if (!saved) return false;
  // The field these words were typed in says what is stored. It holds a pin of the map as that was when it was
  // opened, and the map on the screen may have been read again since.
  for (const { pin: sent, keys } of touched) {
    const [there, mine, known] = [saved, map, mapSaved.get(map)].map((m) => (m?.pins || []).find((p) => p.id === sent.id));
    for (const k of ['note', 'tell'].filter((x) => there && mine && keys.includes(x))) {
      if (mine[k] === sent[k]) mine[k] = there[k];      // not typed in again meanwhile
      if (known) known[k] = there[k];
    }
  }
  if (touched.some((t) => t.pin.kind === 'party' && (t.fresh || t.keys.includes('kind')))) await flagIsHere(map);
  const held = mapRecord;
  if (held?.id !== map.id || String(held.updatedAt || '') > String(saved.updatedAt || '')) return true;
  mapSaved.set(held, structuredClone(saved));
  // Kept as the same objects: the pin's own editor is holding one of them.
  if (mapSaves) return true;
  held.pins = (saved.pins || []).map((p) => Object.assign((held.pins || []).find((x) => x.id === p.id) || {}, p));
  if (held !== map) {
    await mapIdle();
    if (here()) draw();
  }
  return true;
}

/* ---- more than one ---- */

/** The map this screen looks at: the one the DM went to, or the table's. */
async function readMaps() {
  maps = campaign ? await listMaps(campaign).catch(() => maps) : [];
  const there = (id) => maps.some((m) => m.id === id);
  if (!there(viewing)) viewing = null;
  const id = viewing || (there(campaign?.mapId) ? campaign.mapId : campaign?.mapId || maps[0]?.id) || null;
  try {
    const read = id ? await db.get('maps', id) : null;
    // This may be from before the pin just moved.
    const known = mapRecord?.id === read?.id && mapSaved.get(mapRecord)?.updatedAt;
    if (!known || !(known > String(read.updatedAt || ''))) holdMap(read);
  } catch {
    // Unreadable is not absent: keep the map already on screen.
    if (mapRecord?.id !== id) mapRecord = null;
  }
}

/** Opened for one map, or a pin on it: that is what is in sight, and has the focus. */
function showMap(pin) {
  const on = (pin && container.querySelector(`.map-pin[data-id="${CSS.escape(pin)}"]`))
    || container.querySelector('.map-list [aria-pressed="true"]') || container.querySelector('.map-tools input');
  container.querySelector('.map-frame')?.scrollIntoView({ block: 'center' });
  on?.focus({ preventScroll: true });
}

/** Do something to the maps, say how it went, and show them as they are now. */
async function onMaps(work, done = '') {
  let say = done;
  try { await work(); } catch (err) { say = ''; toast(err.message || String(err), 'bad'); }
  await readMaps();
  if (here()) draw();
  // Not before: the name field was still the old map's, and "Added" sent people to it.
  if (say) toast(say, 'ok');
}

/** Look at another map. Nobody else moves. */
async function goToMap(id) {
  viewing = id;
  await onMaps(() => {});
  container.querySelector('.map-list [aria-pressed="true"]')?.focus();
}

/** The flag was put on this map, so it leaves the one it was on. */
async function flagIsHere(map) {
  const others = maps.filter((m) => m.id !== map.id && m.party);
  if (!others.length) return;
  await onMaps(async () => {
    for (const { id } of others) {
      let old = null;
      // eslint-disable-next-line no-await-in-loop
      await changeMap(id, (m) => {
        old = (m.pins || []).find((p) => p.kind === 'party');
        return { ...m, pins: (m.pins || []).filter((p) => p.kind !== 'party') };
      });
      // What the DM wrote on it goes along.
      // eslint-disable-next-line no-await-in-loop
      if (old) await changeMap(map.id, (m) => ({ ...m, pins: m.pins.map((p) => (p.kind !== 'party' ? p : {
        ...p, label: p.label === 'New party' ? old.label : p.label, note: p.note || old.note || '', tell: p.tell || old.tell || '' })) }));
    }
  }, `The party is on ${map.name} now`);
}

function mapList() {
  return el('div', { class: 'btnrow map-list', role: 'group', 'aria-label': 'Maps' }, maps.map((m) => el('button', {
    class: `act small${m.id === mapRecord?.id ? '' : ' ghost'}`, 'aria-pressed': String(m.id === mapRecord?.id),
    onClick: () => goToMap(m.id),
  }, m.name || 'No name', el('small', {}, m.id === campaign.mapId ? 'on the table' : mapIsShown(m) ? '' : 'hidden'))));
}

async function dropMap() {
  const { id, name } = mapRecord;
  let into = [];
  try { into = await pinsInto(maps, id); } catch (err) { toast(err.message || String(err), 'bad'); return; }
  const say = [maps.length > 1 ? `Remove ${name} and every pin on it?` : 'Remove the map and every pin on it?'];
  if (into.length) {
    say.push(`These pins lead here, and will open nothing: ${
      into.map(({ map, pin }) => `${pin.label || 'Unnamed pin'} (${map.name})`).join(', ')}.`);
  }
  if (maps.length > 1 && id === campaign.mapId) say.push('It is on the table. Players will see no map until you put another one there.');
  if (!window.confirm(say.join('\n\n'))) return;
  await onMaps(async () => {
    if (id === campaign.mapId) await amend((c) => { if (c.mapId === id) c.mapId = null; });
    await removeMap(maps, id);
    viewing = null;
  });
}

/** What can be done to the map being looked at. */
function mapTools() {
  const { id } = mapRecord;
  const at = maps.findIndex((m) => m.id === id);
  const onTable = id === campaign.mapId;
  const button = (text, onClick, more = {}) => el('button', { class: 'act ghost small', onClick, ...more }, text);
  const name = el('input', { type: 'text', value: mapRecord.name || '', maxlength: '80',
    'aria-label': 'Map name', 'data-keep': `map-name:${id}` });
  whenTyped(name, async (typed) => {
    const was = mapRecord?.name || '';
    if (!typed.trim()) { name.value = was; name.defaultValue = was; return; }
    try { await changeMap(id, (m) => ({ ...m, name: typed.trim() })); } catch (err) {
      toast(err.message || String(err), 'bad');
      giveBack(`map-name:${id}`, typed, was);
      return;
    }
    await onMaps(() => {});
  });
  const move = (by) => () => {
    const order = [...maps];
    order.splice(at + by, 0, ...order.splice(at, 1));
    return onMaps(() => orderMaps(order));
  };
  return el('div', { class: 'btnrow map-tools' }, name,
    onTable ? null : button('Put on the table', () => onMaps(async () => {
      if (campaign.mapId) await tokensStayOn(campaign.mapId);
      adopt(await putOnTable(campaign, maps, id));
      viewing = null;
    }, `Players see ${mapRecord.name} now`), { class: 'act small' }),
    !mapIsShown(mapRecord)
      ? button('Show to players', () => onMaps(() => changeMap(id, (m) => ({ ...m, shown: true })), 'Players can go to it now'))
      : onTable ? null : button('Hide from players', () => onMaps(() => changeMap(id, (m) => ({ ...m, shown: false })), 'Players cannot see it now')),
    at > 0 ? button('Move earlier', move(-1)) : null,
    at >= 0 && at < maps.length - 1 ? button('Move later', move(1)) : null,
    button('Remove map', dropMap));
}

/** The two ways in for a picture: a file, or an address. */
function mapPicker() {
  const file = el('input', {
    type: 'file', accept: 'image/*', 'aria-label': 'Map image file',
  });
  file.addEventListener('change', () => {
    const f = file.files?.[0];
    if (!f) return;
    if (f.size > 8 * 1024 * 1024) {
      toast('That image is over 8 MB - export it smaller', 'bad');
      return;
    }
    const reader = new FileReader();
    reader.onload = () => adoptImage(String(reader.result), f.name.replace(/\.[a-z0-9]{2,5}$/i, ''));
    reader.readAsDataURL(f);
  });

  // The paste fallback: also what an automated test can drive, since
  // nothing can populate a file input.
  const url = el('input', {
    type: 'text', placeholder: 'or paste an image / data: URL...',
    'aria-label': 'Map image URL', 'data-keep': 'map-url',
  });
  const row = el('div', { class: 'btnrow' });
  row.append(url);
  row.append(el('button', {
    class: 'act ghost small',
    onClick: () => {
      const v = url.value.trim();
      if (!v) return toast('Paste an image URL first', 'warn');
      adoptImage(v, maps.length ? `Map ${maps.length + 1}` : campaign.name, url);
      return null;
    },
  }, 'Use this image'));
  return [file, row];
}

/** The living maps: one of the world, and one of every scene that is open. */
function livingMaps(S) {
  return el('div', { class: 'panel rivets' }, el('span', { class: 'lvl' }, 'Living maps'),
    el('p', { class: 'muted fine' }, 'The world and every scene, drawn with everything in them. Press Play there, and it goes to the big screen and the phones.'), mapStrip(S));
}

function mapPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, maps.length > 1 ? 'Maps' : 'The map'));

  if (!mapRecord && !maps.length) {
    panel.append(el('p', { class: 'muted fine' },
      "Drop the setting's map - the one from the book, or exported from any "
      + 'map tool. Pan, zoom, pin the places and the party; reveal pins to '
      + 'the players one by one.'), ...mapPicker());
    return panel;
  }
  const more = el('details', { class: 'map-more', 'data-keep': 'map-more', 'data-opened': 'false' },
    el('summary', {}, 'Add another map'),
    el('p', { class: 'muted fine' }, 'A town, a cellar, the next floor. Players cannot see it until you show it '
      + 'or put it on the table. To open it from a pin, choose it under "Opens".'), ...mapPicker());
  if (maps.length > 1) panel.append(mapList());
  if (!mapRecord) {
    panel.append(el('p', { class: 'muted fine' }, 'That map did not load. Choose it again.'), more);
    return panel;
  }
  const trail = mapTrail(maps, mapRecord.id, goToMap);
  if (trail) panel.append(trail);
  panel.append(mapTools());

  const bar = el('div', { class: 'btnrow' });
  for (const kind of PIN_KINDS) {
    bar.append(el('button', {
      class: 'act ghost small',
      title: `Then click the map to place the ${kind} pin`,
      onClick: () => {
        mapHandle?.armPlacement(kind);
        toast(`Click the map to place the ${kind}`, 'ok');
      },
    }, `+ ${kind}`));
  }
  panel.append(bar);

  const host = el('div', {});
  panel.append(host);
  mapHandle = mapView(host, {
    record: mapRecord,
    viewKey: `deck:${mapRecord.id}`,
    editable: true,
    regions: campaign.regions,
    campaign,
    maps,
    onGo: goToMap,
    linkable,
    onChange: saveMap,
    onPartyMoved: async (regionId) => {
      if (campaign.currentRegionId !== regionId) await moveParty(regionId);
    },
  });
  // The map at a glance, without opening a single pin.
  const pins = mapRecord.pins || [];
  const flag = maps.find((m) => m.party);
  panel.append(el('p', { class: 'muted fine' },
    `${pins.length} pin${pins.length === 1 ? '' : 's'} · `
    + `${pins.filter((p) => !p.revealed).length} hidden from players · `
    + `party in ${currentRegion(campaign)?.name || 'no region'}`
    + `${flag && flag.id !== mapRecord.id ? `, and its flag is on ${flag.name}` : ''}`));
  panel.append(el('p', { class: 'muted fine' },
    'Wheel to zoom, drag to pan, arrow keys to move the pin you are on. Dim '
    + 'pins are hidden from players; the server never sends them what you '
    + 'have not revealed. Drop the party flag near a regioned pin and the '
    + `party moves there.${maps.length > 1 ? ' There is one flag for all your maps: put it on '
      + 'another and it leaves this one.' : ''}`));
  panel.append(more);
  return panel;
}

async function adoptImage(src, name, field = null) {
  const probe = new Image();
  probe.onload = async () => {
    const first = !maps.length;
    let map = null;
    await onMaps(async () => {
      map = await addMap(campaign, maps, { name: name || campaign.name, image: src,
        w: probe.naturalWidth, h: probe.naturalHeight });
      if (field) field.value = '';
      viewing = map.id;
      if (first) await amend((c) => { c.mapId = map.id; });
    }, first ? 'The map is on the table' : 'Added. Players cannot see it yet');
  };
  probe.onerror = () => toast('That does not load as an image', 'bad');
  probe.src = src;
}

/* ------------------------------------------------------------------ */
/* factions - the political dial                                       */
/* ------------------------------------------------------------------ */

function factionsPanel() {
  const panel = el('div', { class: 'panel rivets' });
  const tools = isOpen('factions') || !campaign.factions.length;
  panel.append(headed('Factions', 'factions', 'Add or change', 'Add or change factions'));

  if (!campaign.factions.length) {
    panel.append(el('h3', {}, 'Who holds power'));
    panel.append(el('p', { class: 'muted fine' },
      'Add who holds power, and how they feel about the party. Players see a '
      + 'faction when you make it public. What it is up to stays with you.'));
  } else {
    panel.append(rippleLines());
    panel.append(chart('standings', 'diverging', 'deck-standings', { edit: EDITS.standing }));
    panel.append(...[pactLines(campaign)].filter(Boolean), el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'factions:web',
      onClick: async () => { const { openWeb } = await import('../../ui/web.js'); await openWeb({ at: `factions/${campaign.factions[0].id}`, after: async () => { await refresh(); deckDraw(); } }); } }, 'Who knows whom')));
    if (!tools) return panel;
    const rows = el('div', { class: 'desk-list' });
    for (const f of campaign.factions) rows.append(factionRow(f));
    panel.append(rows);
  }

  const name = el('input', {
    type: 'text', placeholder: 'New faction name...',
    'aria-label': 'New faction name', 'data-keep': 'faction-name',
  });
  panel.append(el('div', { class: 'desk-add' }, name, el('button', {
    class: 'act ghost',
    onClick: async () => {
      const n = name.value.trim();
      if (!n) return toast('Name the faction first', 'warn');
      await amendAndDraw((c) => { c.factions.push(newFaction(n, c.factions.length)); }, name);
      return null;
    },
  }, 'Add faction')));
  if (!worldMoves(campaign)) panel.append(el('div', { class: 'btnrow' }, movesKey(), el('span', { class: 'muted fine' }, 'What the factions do while the heroes are elsewhere.')));
  return panel;
}

const standingsPanel = () => (campaign.factions.length ? el('div', { class: 'panel rivets' }, el('span', { class: 'lvl' }, 'Standing'),
  el('div', { 'data-chart-of': 'standings' }, standingsOverTime())) : null);

/** The words the ties between two factions were given: "friend of, owes". */
function tieWords(a, b) {
  const of = (x, y) => tiesOf(faction(campaign, x)).filter((t) => t.to.kind === 'factions' && t.to.id === y);
  return [...new Set([...of(a, b), ...of(b, a)].map((t) => String(t.words || '').trim()).filter(Boolean))].join(', ');
}

/** What the last changes would do to those tied to them. Nothing moves until the DM says so. */
function rippleLines() {
  const lines = ripplesOf(campaign);
  const box = el('div', { class: 'ripples', hidden: !lines.length });
  const sayOf = (line) => {
    const [from, to] = [faction(campaign, line.from), faction(campaign, line.to)];
    const words = tieWords(line.from, line.to);
    return [`${from.name} went ${line.moved > 0 ? 'up' : 'down'} ${Math.abs(line.moved)}. ${to.name} is tied to it${words ? ` (${words})` : ''}: `,
      el('strong', {}, `${standingWords(to.standing)} to ${standingWords(line.value)}`), '?'];
  };
  for (const line of lines) {
    const name = faction(campaign, line.to).name;
    const button = (yes, label, spoken) => el('button', { class: `act small${yes ? '' : ' ghost'}`, type: 'button',
      'aria-label': `${label}: ${spoken}`, 'data-keep': `ripple:${line.id}:${yes}`,
      onClick: () => once(`ripple:${line.id}`, () => answerRipple(line, yes), '') }, label);
    box.append(el('div', { class: 'desk-row ripple-row', 'data-ripple': line.id }, el('span', { class: 'grow' }, sayOf(line)),
      el('div', { class: 'btnrow' }, button(true, 'Do it', `${name} to ${standingWords(line.value)}`),
        button(false, 'Leave it', `${name} stays as it is`))));
  }
  return box;
}

const standingsOverTime = () => chart('standings', 'lines', 'deck-standings-days', { title: 'Standing over the days' });

/** Who knows of them, what they are after, and their name. */
function factionRow(f) {
  const row = el('div', { class: 'desk-row faction-row' });
  const dot = el('span', { class: 'faction-dot', 'aria-hidden': 'true' });
  dot.style.background = f.colour;
  row.append(dot, el('strong', { class: 'grow' }, bookLink('factions', f.id, f.name),
    el('small', { class: 'faction-step' }, standingWords(f.standing))));
  row.append(el('button', {
    class: 'act ghost small', 'aria-pressed': String(!!f.public), 'data-keep': `faction:public:${f.id}`,
    title: 'Whether players see this faction and its standing at all',
    onClick: () => amendAndDraw((c) => { if (faction(c, f.id)) faction(c, f.id).public = !f.public; }),
  }, f.public ? 'Public' : 'Unknown'));
  row.append(renameButton(f.name, 60,
    (name) => amendAndDraw((c) => { if (faction(c, f.id)) faction(c, f.id).name = name; })));
  row.append(el('button', {
    class: 'act ghost small', 'aria-label': `Remove ${f.name}`, title: 'Remove this faction',
    onClick: async () => {
      if (!window.confirm(`Remove ${f.name} and its agenda?`)) return;
      if (!await amendAndDraw((c) => { c.factions = c.factions.filter((x) => x.id !== f.id); })) return;
      letGo(`agenda:${f.id}`);
      draw();
    },
  }, '×'));

  const agenda = el('textarea', {
    placeholder: 'What they are actually doing...', 'aria-label': `${f.name} agenda`,
    'data-keep': `agenda:${f.id}`,
  }, f.agenda || '');
  savedField(agenda, async (text, was) => {
    let stored;
    await amend((c) => {
      const it = mustFind(c.factions, f.id);
      stored = bothWordings(it.agenda, was, text);
      it.agenda = stored;
    });
    return stored;
  });
  row.append(el('details', { class: 'desk-fold is-wide', 'data-keep': `agenda-fold:${f.id}`, 'data-opened': 'false' },
    el('summary', {}, 'Agenda', el('span', { class: 'muted fine' },
      f.agenda ? ` ${plainLinks(f.agenda).slice(0, 70)}${plainLinks(f.agenda).length > 70 ? '...' : ''}` : ' none written')),
    el('div', { class: 'link-field' }, agenda, linkable(agenda, { view: true, self: `factions:${f.id}` })), el('p', { class: 'muted fine' }, 'Secret: the server never sends an agenda to a player.')));
  return row;
}

/* ------------------------------------------------------------------ */
/* economy - the price dials                                           */
/* ------------------------------------------------------------------ */

const coinPanel = () => el('div', { class: 'panel rivets' }, el('span', { class: 'lvl' }, 'Economy'),
  el('div', { 'data-chart-of': 'coin' }, coinChart()));

const coinChart = () => chart('coin', 'columns', 'deck-coin');

/* ------------------------------------------------------------------ */
/* regions                                                             */
/* ------------------------------------------------------------------ */

function regionsPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(headed('Regions', 'regions', 'Add or change', 'Add or change regions'));

  if (!campaign.regions.length || isOpen('regions')) {
    panel.append(el('div', { class: 'btnrow' }, worldButton(() => screen.stand())), el('p', { class: 'muted fine' }, "The file of Azgaar's Fantasy Map Generator, with its picture if you have it. You can drop both here too."));
  }
  if (!campaign.regions.length) {
    panel.append(el('p', { class: 'muted fine' },
      'A region is a place with its own sky and its own prices. Add the '
      + 'first one and the dials wake up.'));
  }

  if (regionsOf(campaign).length) panel.append(...regionsView(campaign, worldMap()));
  if (!isOpen('regions') && campaign.regions.length) return panel;

  if (campaign.regions.length) {
    panel.append(chart('prices', 'bars', 'deck-prices', { edit: EDITS.price,
      note: 'The Market charges what the region the party is in charges. Low prices also buy what they sell for less.' }));
  }

  const terrains = Object.keys(tables?.terrain || {})
    .filter((k) => !k.startsWith('_'));

  for (const region of campaign.regions) {
    const row = el('div', { class: 'desk-row region-row' });
    const here = campaign.currentRegionId === region.id;
    row.append(el('strong', { class: 'grow' }, bookLink('places', region.id, region.name),
      here ? el('span', { class: 'chip accent' }, 'the party pays this') : null));
    row.append(el('button', {
      class: 'act ghost small', 'aria-pressed': String(here),
      title: here ? 'The party is here' : 'Move the party here',
      onClick: () => { if (!here) moveParty(region.id); },
    }, here ? 'Party is here' : 'Move party here'));

    const terr = el('select', {
      'aria-label': `Terrain of ${region.name}`,
    });
    for (const k of terrains) {
      terr.append(el('option', { value: k, selected: k === region.terrain }, k));
    }
    terr.addEventListener('change', () => amendAndDraw((c) => {
      const now = c.regions.find((x) => x.id === region.id);
      if (now) now.terrain = terr.value;
    }));
    row.append(terr);

    const sky = weatherFor(tables,
      { seed: campaign.seed, day: campaign.day, region });
    row.append(el('span', { class: 'muted fine is-wide' },
      sky ? sky.summary : ''));
    panel.append(row);
  }

  // Add row: a name field is fine here (no gym flow greps this screen's
  // inputs positionally).
  const name = el('input', {
    type: 'text', placeholder: 'New region name...',
    'aria-label': 'New region name', 'data-keep': 'region-name',
  });
  const add = el('div', { class: 'desk-add' });
  add.append(name);
  add.append(el('button', {
    class: 'act ghost',
    onClick: async () => {
      const n = name.value.trim();
      if (!n) return toast('Name the region first', 'warn');
      await amendAndDraw((c) => {
        c.regions.push(newRegion(n));
        if (!c.currentRegionId) c.currentRegionId = c.regions[0].id;
      }, name);
      return null;
    },
  }, 'Add region'));
  panel.append(add);
  return panel;
}

/* ------------------------------------------------------------------ */
/* setting ingest - split, then file it                                */
/* ------------------------------------------------------------------ */

function ingestPanel() {
  if (bench()) return benchPanel();
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Ingest a setting'));

  panel.append(el('p', { class: 'muted fine' },
    'Drop a setting document (.md, .txt - or a whole .pdf book) or paste '
    + 'its text. A PDF is filed on the shelf and split server-side; text '
    + 'splits into sections by heading. Either way you file each section - '
    + 'as a region, a faction, an NPC, a quest, or campaign lore - with one '
    + 'click. What its heading looks like is marked, and you decide. What a '
    + 'faction wants is read out of its text for "The world moves".'));

  const file = el('input', {
    type: 'file', accept: '.md,.markdown,.txt,.pdf',
    'aria-label': 'Setting document',
  });
  file.addEventListener('change', async () => {
    const f = file.files?.[0];
    if (!f) return;
    if (/\.pdf$/i.test(f.name)) ingestPdf(f);
    else splitText(await f.text(), f.name);
  });
  panel.append(file);

  const paste = el('textarea', {
    placeholder: 'or paste the setting text here...',
    'aria-label': 'Setting text', class: 'is-tall', 'data-keep': 'setting-text',
  });
  const row = el('div', { class: 'btnrow' });
  row.append(el('button', {
    class: 'act ghost small',
    onClick: () => {
      const v = paste.value.trim();
      if (!v) return toast('Paste some setting text first', 'warn');
      splitText(v, 'pasted text');
      return null;
    },
  }, 'Split the text'));
  panel.append(paste, row);
  panel.append(shelfBlock());
  return panel;
}

/* ---- the shelf: books already filed, one click from the review rows ---- */

async function ingestPdf(f) {
  toast(`Reading ${f.name} - a big book takes a minute or two...`, 'ok');
  const res = await uploadPdf(f);
  if (res.status !== 200) { toast(verdictLine(res), 'bad'); return; }
  toast(verdictLine(res), 'ok');
  shelfListing = null;
  await openBook(res.document || res.slug, res.name || f.name, holdsAdventure(res) && res.category !== 'settings');
}

const adventureOf = (slug) => onShelf(shelfListing).find((b) => (b.slug === slug || b.document === slug) && holdsAdventure(b));

/** An adventure is looked over as a whole. Any other book gives its sections one by one. */
async function openBook(slug, name, adventure = null) {
  if (adventure === null && !shelfListing) shelfListing = await listShelf();
  const found = adventure ?? adventureOf(slug);
  if (found && found.category !== 'settings') { await openReview({ book: found.document || slug, name, campaign, redraw: deckDraw }); window.scrollTo(0, 0); return; }
  await ingestFromShelf(slug, name);
}

/** The book somebody came here with from Setup. */
function freshAdventure() {
  if (!freshSlug) return null;
  if (!shelfListing) { ensureShelfListing(); return null; }
  const b = adventureOf(freshSlug);
  if (!b) return null;
  return el('div', { class: 'strip' }, el('span', { class: 'grow' }, `${cleanTitle(b.name)} is on the shelf.`),
    el('button', { class: 'act small', onClick: () => { freshSlug = null; openBook(b.document || b.slug, b.name, true); } }, 'Open this adventure'));
}

function shelfBlock() {
  const box = el('div', { class: 'shelf' });
  box.append(el('span', { class: 'eyebrow' }, 'On the shelf'));

  if (!shelfListing) {
    ensureShelfListing();
    box.append(el('p', { class: 'muted fine' },
      'Looking at the shelf...'));
    return box;
  }

  const books = onShelf(shelfListing);
  if (shelfListing.status !== 200 || !books.length) {
    box.append(el('p', { class: 'muted fine' },
      shelfListing.status !== 200
        ? shelfListing.error || 'The shelf could not be read.'
        : 'Empty. Drop a .pdf book above and it files itself.'));
    return box;
  }

  for (const b of books) {
    const row = el('div', { class: 'desk-row' });
    if (b.slug === landOn) {
      // Sent here by the import: the shelf is far down the screen.
      landOn = null;
      requestAnimationFrame(() => {
        (row.querySelector('button') || row).focus({ preventScroll: true });
        box.scrollIntoView({ block: 'center' });
      });
    }
    row.append(el('span', { class: 'grow' },
      b.name || b.slug));
    // What the book actually YIELDED - the DM's honest per-book report.
    // A bestiary that reads "3 monsters" is telling you the extraction
    // struggled, and that is worth knowing before session prep relies on it.
    const w = b.written || {};
    const n = (k, one, many) => (w[k]
      ? `${w[k]} ${w[k] === 1 ? one : many}` : '');
    const got = [n('monster', 'monster', 'monsters'),
      n('spell', 'spell', 'spells'), n('magic_item', 'item', 'items'),
      n('subclasses', 'subclass', 'subclasses'),
      n('species', 'species', 'species'), n('feat', 'feat', 'feats')]
      .filter(Boolean).join(' · ');
    row.append(el('span', { class: 'muted fine' },
      got || (b.extractedOk ? 'prose only - no records' : '')));
    // Settings and adventures are Deck material; the rest live in the
    // workshop. The select is the one-click rescue for a wrong guess.
    const open = (words, adventure) => el('button', {
      class: 'act ghost small', onClick: () => openBook(b.document || b.slug, b.name, adventure) }, words);
    if (holdsAdventure(b)) row.append(open('Open this adventure', true));
    else if (b.places) row.append(open('Open its places', true));
    if (b.category === 'settings') row.append(open('Ingest', false));
    else if (!holdsAdventure(b)) {
      row.append(el('span', { class: 'muted fine' },
        'in the workshop (Setup)'));
    }
    const sel = el('select', {
      'aria-label': `Category for ${b.name}`,
    });
    for (const c of SHELF_CATEGORIES) {
      sel.append(el('option', { value: c, selected: c === b.category },
        CATEGORY_LABELS[c]));
    }
    sel.addEventListener('change', async () => {
      const out = await refileBook(b.hash, sel.value);
      if (out.status !== 200) {
        toast(out.error || 'Could not refile that', 'bad');
      } else {
        toast(`${b.name} refiled under ${CATEGORY_LABELS[sel.value]}`, 'ok');
      }
      shelfListing = null;
      draw();
    });
    row.append(sel);
    // A book put on the shelf from a folder is the only copy, and the server
    // keeps it. One that was dropped here is still where it came from.
    if (b.origin === 'upload') {
      let sure = false;
      row.append(el('button', {
        class: 'act ghost small', 'aria-label': `Remove ${b.name}`,
        title: 'Your own copy of the file is not touched',
        onClick: async (e) => {
          if (!sure) { sure = true; e.target.textContent = 'Really remove?'; return; }
          const out = await removeBook(b.hash);
          if (out.status !== 200) toast(out.error || 'Could not remove that', 'bad');
          else {
            toast(`${b.name} is off the shelf. What you accepted from it stays.`, 'ok');
            // Nobody can look it through any more, so nothing offers it.
            forgetBook(b.document || b.slug);
            if (campaign?.sourceSlug === b.slug) await amend((c) => { c.sourceSlug = null; }).catch((err) => toast(err.message || String(err), 'bad'));
          }
          shelfListing = null;
          draw();
        },
      }, 'Remove'));
    }
    box.append(row);
  }
  return box;
}

/* ------------------------------------------------------------------ */
/* the campaign itself                                                 */
/* ------------------------------------------------------------------ */

function campaignPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Campaign'));

  for (const c of toPlay(all)) {
    const row = el('div', { class: 'desk-row' });
    row.append(el('strong', { class: 'grow' }, c.name));
    row.append(el('span', { class: 'muted fine' },
      `day ${c.day} · seed ${c.seed}`
      + (c.sourceName ? ` · from ${c.sourceName}` : '')));
    if (c.active) row.append(el('span', { class: 'chip accent' }, 'active'));
    else {
      row.append(el('button', {
        class: 'act ghost small',
        onClick: async () => { await setActive(c.id); await refresh(); draw(); await screen.reread(); },
      }, 'Make active'));
    }
    panel.append(row);
  }

  panel.append(campaignStartBlock());
  panel.append(el('p', { class: 'muted fine' },
    'The seed is public and predicts nothing but the sky - players compute '
    + 'the same weather you do. Agendas are the secrets, and those never '
    + 'leave this machine for a player.'));
  return panel;
}

function newCampaignPanel() {
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'Campaign'));
  panel.append(el('h3', {}, 'Start a campaign'));
  panel.append(el('p', { class: 'muted fine' },
    'A campaign is a world of its own: its calendar, its skies, its '
    + 'regions and prices, its factions. Begin from a book on your shelf - '
    + 'its sections open for filing the moment the campaign exists - or '
    + 'start blank and take the wheel.'));
  panel.append(campaignStartBlock({ hero: true }));
  return panel;
}

/**
 * A campaign is born in founding.js now, shared with the Lobby - this
 * wrapper just wires this tab's own state and its after-founding move in.
 * `hero: true` (the empty Deck) leads with a full row per shelf book; the
 * compact form (campaign panel) offers a picker instead.
 */
function campaignStartBlock({ hero = false } = {}) {
  return foundingBlock({
    hero,
    books: booksToBegin(shelfListing).filter((b) => b.extractedOk),
    shelfPending: shelfListing === null,
    all: toPlay(all),
    highlightSlug,
    onHighlight: () => { highlightSlug = null; },
    onNeedShelf: ensureShelfListing,
    onAdventure: (b) => openBook(b.document || b.slug, b.name, true),
    onFound: async (c, { book }) => {
      await refresh();
      await screen.reread();
      if (book) {
        // Straight into the review rows: founding from a book IS the
        // setup flow - here. The Lobby deliberately does not do this.
        await openBook(book.document || book.slug, book.name);
        if (!bench() && !reviewing()) draw();
      } else {
        draw();
      }
    },
  });
}
