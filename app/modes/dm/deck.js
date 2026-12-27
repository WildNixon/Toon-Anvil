/**
 * DECK - the campaign as a control panel.
 *
 * Today first: the day, the sky, where the party is, the table. Then what the
 * DM moves - clocks, standings, prices - each a chart that is dragged, stepped
 * with the arrow keys or typed into (ui/charts/edit.js), and saved and logged
 * the one way there is. Then the chart board, the map and the books.
 *
 * The sky is computed, never stored, so every client derives the same weather
 * from the campaign's seed.
 */

import { getState, setState, plainLinks, el, toast, keeping, whenTyped, giveBack, bothWordings, savedField, sources } from '../../core/store.js';
import * as session from '../../core/session.js';
import * as live from '../../core/live.js';
import { forCampaign, logAfter, wholeLog } from '../../core/events.js';
import { playedOf } from '../../core/timeline.js';
import {
  listCampaigns, activeCampaign, changeCampaign, setActive, writePerson,
  newRegion, newFaction, currentRegion,
  newClock,
  listMaps, mapIsShown, changeMap, addMap, putOnTable, orderMaps, pinsInto, removeMap, logStanding,
} from '../../core/campaign.js';
import {
  campaignStartBlock as foundingBlock, deckBooks, cleanTitle,
} from './founding.js';
import { weatherFor, forecastFor } from '../../core/weather.js';
import { statTile, sheetPrompt } from '../../ui/kit.js';
import { draw as drawChart, dial } from '../../ui/charts/index.js';
import { buildMetric, boardOf } from '../../core/chartdata.js';
import { mapView, mapIdle, mapTrail, openPin, PIN_KINDS } from '../../ui/map.js';
import { changeRecord, db } from '../../core/db.js';
import { detect, parse } from '../../homebrew/adapters.js';
import {
  uploadPdf, listShelf, getSections, refileBook, removeBook, verdictLine,
  CATEGORIES as SHELF_CATEGORIES, CATEGORY_LABELS,
} from '../../core/shelf.js';
import { bookLink, dmTables, chartHeroes, wantedOnDeck } from './shared.js';
import { linkable } from '../../ui/links.js';
import { addPage, allPages } from '../../core/pages.js';
import { MOST_KEPT, keepText, mustFind } from './book-data.js';
import { boardPanel, boardWanted } from './board.js';
import { letGo, lostWords } from './lost-words.js';
import { openReview, reviewPanel, reviewing } from './adventure.js';
import { offered, questBoard, readQuests, repaintQuests } from './quests.js';
import { dmSay } from './timeline.js';
import { readSuggested, suggestedPanel } from './suggested.js';
import { state as fight, pull, tokensStayOn } from './runner.js';
import { fillClock, turnDay as passDay } from '../../core/strikes.js';
import { aThing, byTheBook, daysOf, isAside, isDone, jobFacts, land, manyOf, plainRow } from '../../core/crafting.js';
import { derive } from '../../core/derive.js';
import { craftsOf } from '../../core/feats.js';
import { slug } from '../../core/rules2024.js';
import { carry } from '../shop/stock.js';
import { tiesOf } from '../../core/ties.js';
import { calendarPanel } from './calendar.js';
import { deckDay, dueStrip, once, readEvents, repaintDays } from './days.js';
import { finishThem, strikePart, strikesSaved } from './strikes.js';
import { lookAtReady, readyList } from './reveal.js';
import { lookButton } from './look.js';
import { answering, ripplesOf } from '../../core/ripples.js';
import { standingStep, standingWords } from '../../core/regard.js';
import * as sfx from '../../core/sfx.js';
import { show as showMoment, strikeMoment } from '../../ui/moments.js';

export const title = 'Deck';

let container = null;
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
// Setting-ingest review state: sections awaiting the DM's filing.
let ingest = null;   // { source, sections: [{ title, body, filedAs }] }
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
    if (container?.dataset.rendered === 'dm-deck') draw();
  });
}

export async function render(root) {
  container = root;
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
  if (want?.map) viewing = want.map;
  // All of it at once, and the pages one time for everybody on this screen.
  const pages = allPages();
  [tables] = await Promise.all([dmTables(), refresh(), readQuests(true, pages), readEvents(true, pages), lookAtReady(pages)]);
  if (want?.pin) openPin(`deck:${want.map}`, want.pin);
  if (want?.adventure) openReview({ ...want.adventure, campaign, redraw: deckDraw });
  draw();
  if (want?.map && mapRecord?.id === want.map) showMap(want.pin);
  if (boardWanted()) showBoard();

  if (unsubscribe) unsubscribe();
  unsubscribe = live.subscribe(['campaigns', 'maps', 'table', 'events', 'characters', 'pages'], async (news) => {
    const left = () => container.dataset.rendered !== 'dm-deck';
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
  const [, , shared] = await rest;
  encounter = fight.combatants.length ? fight : shared;
  // Struck on another screen, which was closed before it had done the rest.
  if (campaign) {
    finishThem(campaign, (saved) => {
      adopt(saved);
      if (container.dataset.rendered === 'dm-deck') draw();   // it can be taken back now
    });
  }
}

function draw() { keeping(container, paint); }
const deckDraw = () => { if (container?.dataset.rendered === 'dm-deck') draw(); };

function paint() {
  container.innerHTML = '';
  if (reviewing()) {
    container.append(reviewPanel({ campaign, after: async () => { shelfListing = null; await refresh(); } }));
    return;
  }
  const fresh = freshAdventure();
  if (fresh) container.append(fresh);
  if (!campaign) {
    container.append(newCampaignPanel());
    return;
  }
  const lost = lostWords({ campaign, map: mapRecord, maps, redraw: draw });
  if (lost) container.append(lost);
  const desk = () => ({ campaign, log: events, keep: (saved) => { adopt(saved); draw(); }, goTo: (day) => turnDay(null, day) });
  container.append(dueStrip(desk));
  container.append(dialsPanel());
  container.append(readyList(campaign, { always: true }));
  const asked = suggestedPanel({ campaign, redraw: draw });
  if (asked) container.append(asked);
  // A review in progress is THE current work - it jumps to the top rather
  // than living six panels down where nobody found it. A fresh book-founded
  // campaign that has not been ingested yet gets a one-line nudge instead.
  if (ingest) container.append(ingestPanel());
  else if (campaign.sourceSlug && !(campaign.regions || []).length) {
    container.append(bookNudge());
  }
  // What moves during play stands above what is prepared between two nights.
  container.append(el('div', { class: 'desk-pair' }, el('div', {}, clocksPanel()),
    el('div', {}, questBoard({ campaign, events: () => events, onCampaign: adopt }))));
  container.append(el('div', { class: 'desk-pair' }, el('div', {}, regionsPanel()), el('div', {}, factionsPanel(), coinPanel())));
  container.append(calendarPanel(desk));
  container.append(el('div', { 'data-board': '' }, theBoard()));
  container.append(mapPanel());
  container.append(el('div', { class: 'desk-pair' }, ...(ingest ? [] : [ingestPanel()]), campaignPanel()));
}

/* ------------------------------------------------------------------ */
/* the charts, and the one way each number is changed                  */
/* ------------------------------------------------------------------ */

/** A chart of the campaign as it stands, for this screen. */
const chart = (metric, form, id, more = {}) => drawChart(
  buildMetric(metric, events, { campaign, seat: 'dm', form }), { id, ...more });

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
  const { clock: c, struck: strikes } = did;
  sfx.play('clock-tick');
  if (strikes) {
    // The id, not the label. The event log is read by every seat, and "the
    // ritual completes" is the whole spoiler. The MOMENT names the clock,
    // because it is drawn on this screen and nowhere else.
    showMoment(strikeMoment(c.label));
    sfx.play('clock-strike');
    await logAfter('clock_advanced', { clockId: c.id, public: !!c.public, filled, size: c.size, struck: true },
      { campaignId: campaign.id });
    await strikesSaved(campaign, [did], adopt);
  }
  return moved();
}

/** Saved and told: the charts read the log again, and the page is redrawn. */
async function moved() {
  events = await wholeLog().catch(() => events);
  if (container.dataset.rendered === 'dm-deck') draw();
  return true;
}

/** One day on, or straight to a day. False when it was not saved. */
async function turnDay(field = null, to = null) {
  let struck = [];
  let day = 0;
  if (!await amendAndDraw((c) => {
    // The day carries the clocks with it: pressure that only moves when
    // somebody remembers is not pressure.
    struck = passDay(c, to);
    day = c.day;
  }, field)) return;
  const drawn = campaign;
  const here = { campaignId: campaign.id };
  // One moment per clock that struck: advanceDayClocks hands back only the
  // ones that came to full on THIS tick.
  for (const s of struck) showMoment(strikeMoment(s.clock.label));
  if (struck.length) sfx.play('clock-strike');
  toast(struck.length ? `${deckDay(campaign, day)}: ${struck.map((s) => s.clock.label).join(', ')}` : `${deckDay(campaign, day)} dawns`,
    struck.length ? 'warn' : 'ok');
  await logAfter('day_advanced', to === null ? { day } : { day, jumped: true }, here);
  for (const { clock: s } of struck) {
    // eslint-disable-next-line no-await-in-loop
    await logAfter('clock_advanced', { clockId: s.id, public: !!s.public,
      filled: s.filled, size: s.size, struck: true, day }, here);
  }
  await strikesSaved(campaign, struck, adopt);
  const landed = await landMade();
  // The day is on the screen already. A strike changes the campaign once more.
  if (campaign === drawn && !landed) await hearLog(); else await moved();
}

/** The day of this campaign, as core/crafting.js counts by it. */
const dayNow = (c) => ({ campaignId: c.id, day: Number(c.day) || 1 });
/** The heroes who make something in this campaign. */
const makers = (heroes, c) => (heroes || []).filter((h) => h.making && h.making.campaignId === c.id);

/**
 * The day has turned: what is finished goes into its maker's pack, and the DM
 * is told. True when something landed. One that could not be saved is said by
 * name: the button on that hero's sheet is still there.
 */
async function landMade(only = null) {
  const here = campaign;
  const now = dayNow(here);
  // Read now, not from the screen: a job begun a moment ago is in no list here yet.
  const heroes = await db.list('characters').catch(() => null);
  const due = makers(heroes, here).filter((h) => isDone(h.making, now) && (!only || (h.id === only.hero && h.making.id === only.job)));
  let any = false;
  for (const hero of due) {
    const job = hero.making;
    const name = hero.name || 'Unnamed';
    // `making` is the player's own field to write. Only a job the book has is
    // landed by itself; another waits for the DM's word, on the line beside the day.
    const book = heldTo(hero);
    if (!book.made && !only) continue;
    const row = bookRow(job, book.made);
    let got = null;
    try {
      // Worked out again on the record as it is if somebody saved in between: a
      // press on the sheet in the same second finds no job here, and lands nothing.
      // eslint-disable-next-line no-await-in-loop
      await changeRecord('characters', hero, (c) => {
        // This runs again when the save was refused: what the first try landed never reached the disk.
        got = null;
        // Another job by now is another question: it is not landed on this answer.
        if (JSON.stringify(c.making) !== JSON.stringify(job)) return c;
        const res = land(c, now, row);
        got = res.landed;
        return res.hero;
      });
    } catch {
      toast(`${name}'s ${job.name} could not be put in their pack. The button on their sheet is still there`, 'warn');
      continue;
    }
    if (!got) continue;
    any = true;
    // eslint-disable-next-line no-await-in-loop
    await logAfter('making_done', { ...jobFacts(job), day: now.day }, { characterId: hero.id, campaignId: here.id });
    toast(`${name} has finished ${aThing(job.name, got.qty || 1)}. It is in their pack.`, 'ok');
  }
  if (any) setState({ characters: await db.list('characters').catch(() => getState().characters) });
  return any;
}

/**
 * Is this hero's job one the book has: this tool makes it, they are proficient
 * with the tool, and it paid the materials and takes the days the book says?
 * { made } or { why } (core/crafting.js byTheBook).
 */
function heldTo(hero) {
  const job = hero.making;
  const { equipment } = getState().compendium || {};
  let able = false;
  try {
    able = derive(hero, sources()).tools.some((t) => slug(t.name) === slug(String(job?.tool || '')));
  } catch { /* a hero that cannot be worked out is proficient with nothing */ }
  return byTheBook(job, craftsOf(String(job?.tool || ''), equipment), able);
}

/**
 * What goes into the pack for a job: the thing as the price list has it, in the
 * book's number, and nothing a browser wrote into the job's `item` but its id.
 * A thing the book does not make with that tool is found by its name. One that
 * is in no list at all is its name and no more.
 */
function bookRow(job, made = null) {
  const { equipment } = getState().compendium || {};
  for (const [list, kind] of [['weapons', 'weapon'], ['armor', 'armor'], ['gear', 'gear']]) {
    const thing = (equipment?.[list] || []).find((x) => (made ? x.id === made.id : x.name === job.item?.name || x.name === job.name));
    if (thing) return { ...carry({ ...thing, kind }), qty: made ? manyOf(made) : 1 };
  }
  return plainRow(job);
}

/** The DM lets a job stand that the book does not have, or drops it. */
async function settleJob(hero, job, allow) {
  if (allow) {
    if (await landMade({ hero: hero.id, job: job.id })) await moved();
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
  })) return;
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
  if (!campaign || container.dataset.rendered !== 'dm-deck') return;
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
  panel.append(el('span', { class: 'lvl' }, 'Clocks'));
  panel.append(el('h3', {}, 'Pressure'));
  const clocks = campaign.clocks || [];

  if (!clocks.length) {
    panel.append(el('p', { class: 'muted fine' },
      'No clocks yet. A clock is a promise with a countdown: the ritual '
      + 'completes, the siege lands, the debt comes due.'));
  }

  const save = (make, field) => amendAndDraw((c) => { c.clocks = make(c.clocks || []); }, field);
  const change = (c, patch) => save((list) => list.map((x) => (x.id === c.id ? { ...x, ...patch } : x)));

  const rows = el('div', { class: 'clock-cards' });
  for (const c of clocks) {
    const row = el('div', { class: 'clock-row', dataset: { id: c.id } });
    row.append(dial({ id: `deck-clock-${c.id}`, label: c.label, filled: c.filled, size: c.size,
      edit: { ...EDITS.clock, onCommit: (_, v) => setClock(c.id, v), label: () => `${c.label} filled` } }));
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
    row.append(strikePart(c, { campaign, keep: adopt, redraw: moved, change: (patch) => change(c, patch) }));
    rows.append(row);
  }
  if (clocks.length) panel.append(rows);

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
  return panel;
}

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
  if (region) {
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
    class: 'act',
    title: 'End the day. Tomorrow has its own sky.',
    onClick: () => turnDay(),
  }, 'Advance the day'));
  // The manual hand on the calendar: type a day, go there. Deterministic
  // weather makes any day recomputable, so jumping is honest time travel.
  // (An input's value never appears in textContent - the flow that reads
  // the number after 'Day' cannot see this control.)
  const jump = el('input', {
    type: 'number', min: '1', step: '1', placeholder: 'day...',
    'aria-label': 'Jump to day', class: 'is-short', 'data-keep': 'jump-day',
  });
  row.append(jump);
  row.append(el('button', {
    class: 'act ghost',
    title: 'Set the calendar to that day outright',
    onClick: async () => {
      const d = Math.max(1, Math.floor(Number(jump.value)));
      if (!Number.isFinite(d) || !jump.value || d === campaign.day) return;
      await turnDay(jump, d);
    },
  }, 'Go to that day'));
  const look = lookButton();
  if (look) row.append(look);
  panel.append(row);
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
  if (touched.some((t) => t.pin.kind === 'party' && (t.fresh || t.keys.includes('kind')))) await flagIsHere(map);
  const held = mapRecord;
  if (held?.id !== map.id || String(held.updatedAt || '') > String(saved.updatedAt || '')) return true;
  mapSaved.set(held, structuredClone(saved));
  // Kept as the same objects: the pin's own editor is holding one of them.
  if (mapSaves) return true;
  held.pins = (saved.pins || []).map((p) => Object.assign((held.pins || []).find((x) => x.id === p.id) || {}, p));
  if (held !== map) {
    await mapIdle();
    if (container.dataset.rendered === 'dm-deck') draw();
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
  if (container.dataset.rendered === 'dm-deck') draw();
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
  panel.append(el('span', { class: 'lvl' }, 'Factions'));

  if (!campaign.factions.length) {
    panel.append(el('h3', {}, 'Who holds power'));
    panel.append(el('p', { class: 'muted fine' },
      'Add who holds power, and how they feel about the party. Players see a '
      + 'faction when you make it public. What it is up to stays with you.'));
  } else {
    panel.append(rippleLines());
    panel.append(chart('standings', 'diverging', 'deck-standings', { edit: EDITS.standing }));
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

  if (campaign.factions.length) {
    panel.append(el('div', { 'data-chart-of': 'standings' }, standingsOverTime()));
  }
  return panel;
}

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
  panel.append(el('span', { class: 'lvl' }, 'Regions'));

  if (!campaign.regions.length) {
    panel.append(el('p', { class: 'muted fine' },
      'A region is a place with its own sky and its own prices. Add the '
      + 'first one and the dials wake up.'));
  }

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
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Ingest a setting'));

  if (!ingest) {
    panel.append(el('p', { class: 'muted fine' },
      'Drop a setting document (.md, .txt - or a whole .pdf book) or paste '
      + 'its text. A PDF is filed on the shelf and split server-side; text '
      + 'splits into sections by heading. Either way you file each section - '
      + 'as a region, a faction, an NPC, or campaign lore - with one click. '
      + 'Nothing is guessed on your behalf; you know your setting, the '
      + 'parser does not.'));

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

  panel.append(el('p', { class: 'muted fine' },
    `${ingest.sections.length} sections from ${ingest.source}. File what `
    + 'earns a place; skip the rest.'));

  // A whole book can be a thousand sections; the panel shows the first 200
  // and says so, rather than quietly hanging the tab on DOM weight.
  const shown = ingest.sections.slice(0, 200);
  if (shown.length < ingest.sections.length) {
    panel.append(el('p', { class: 'muted fine' },
      `Showing the first ${shown.length} of ${ingest.sections.length}.`));
  }

  for (const s of shown) {
    const row = el('div', { class: 'file-row' });
    const head = el('div', { class: 'desk-row' });
    head.append(el('strong', { class: 'grow' }, s.title));
    if (s.filedAs) {
      head.append(el('span', { class: 'chip ok' }, `filed as ${s.filedAs}`));
      if (s.ref) head.append(bookLink(...s.ref, 'Open in the World book'));
    } else {
      for (const [kind, act] of [
        ['region', fileAsRegion], ['faction', fileAsFaction],
        ['npc', fileAsNpc], ['lore', fileAsLore],
      ]) {
        head.append(el('button', {
          class: 'act ghost small',
          onClick: () => fileIt(s, kind, act),
        }, kind));
      }
    }
    row.append(head);
    row.append(el('p', { class: 'muted fine' }, s.body.slice(0, 180) + (s.body.length > 180 ? '…' : '')));
    if (s.cut) row.append(el('p', { class: 'fine', role: 'status' }, cutLine(s)));
    panel.append(row);
  }

  panel.append(el('div', { class: 'btnrow' },
    el('button', {
      class: 'act ghost small',
      onClick: () => { ingest = null; draw(); },
    }, 'Done - clear the bench')));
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

/** The reader found an adventure in it, wherever it was filed, or somebody filed it under Adventures. */
const holdsAdventure = (b) => Boolean(b.adventure) || b.category === 'adventures';
const onShelf = () => SHELF_CATEGORIES.flatMap((c) => (shelfListing?.categories?.[c] || []).map((b) => ({ category: c, ...b })));
const adventureOf = (slug) => onShelf().find((b) => (b.slug === slug || b.document === slug) && holdsAdventure(b));
/** The books a campaign can begin from. A setting stays one, also with an adventure in it. */
const booksToBegin = () => [...deckBooks(shelfListing), ...onShelf().filter((b) => b.adventure && !['settings', 'adventures'].includes(b.category))
  .map((b) => ({ ...b, category: 'adventures' }))];

/** An adventure is looked over as a whole. Any other book gives its sections one by one. */
async function openBook(slug, name, adventure = null) {
  if (adventure === null && !shelfListing) shelfListing = await listShelf();
  const found = adventure ?? adventureOf(slug);
  if (found && found.category !== 'settings') { await openReview({ book: slug, name, campaign, redraw: deckDraw }); window.scrollTo(0, 0); return; }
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

async function ingestFromShelf(slug, name) {
  const got = await getSections(slug);
  const rows = (got.sections || [])
    .filter((s) => s.title && s.body)
    .map((s) => ({ title: s.title, body: s.body, filedAs: null }));
  if (!rows.length) {
    toast('No prose sections came out of that book', 'warn');
    return;
  }
  ingest = { source: name, sections: rows };
  draw();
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

  const books = onShelf();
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
          else toast(`${b.name} is off the shelf. What you accepted from it stays.`, 'ok');
          shelfListing = null;
          draw();
        },
      }, 'Remove'));
    }
    box.append(row);
  }
  return box;
}

/** Reuse the homebrew section splitter: brew.features IS heading+body. */
function splitText(text, filename) {
  try {
    const brew = parse(detect(filename, text), text, { filename });
    const sections = (brew.features || [])
      .filter((f) => f.name && f.text)
      .map((f) => ({ title: f.name, body: f.text, filedAs: null }));
    // Paragraphs, and an empty list when nothing stands before the headings.
    const lede = [].concat(brew.flavor?.lede || []).join('\n\n');
    if (lede) sections.unshift({ title: brew.name || 'Preamble', body: lede, filedAs: null });
    if (!sections.length) {
      toast('No headed sections found - is there any # or Title-cased structure?', 'warn');
      return;
    }
    ingest = { source: filename, sections };
    draw();
  } catch (err) {
    toast(`Could not split that: ${err.message}`, 'bad');
  }
}

/** One section, once, and said when it was not saved or not all of it was. */
async function fileIt(s, kind, act) {
  if (s.filing) return;
  s.filing = true;
  try {
    const kept = keepText(s.body);
    s.ref = await act(s, kept.text);
    s.cut = kind !== 'lore' && kept.cut;
    s.filedAs = kind;
    if (s.cut) toast(cutLine(s), 'warn');
  } catch (err) { toast(err.message || String(err), 'bad'); }
  s.filing = false;
  draw();
}

const cutLine = (s) => `${s.title}: only the first ${MOST_KEPT.toLocaleString()} of ${
  s.body.length.toLocaleString()} letters were kept. Lore keeps all of a text.`;

// Ingested text lands where the DM points it, whole up to MOST_KEPT. Each of
// these resolves what bookLink() opens.
async function fileAsRegion(s, text) {
  const region = newRegion(s.title, guessTerrain(s.body));
  region.note = text;
  await amend((c) => {
    c.regions.push(region);
    if (!c.currentRegionId) c.currentRegionId = region.id;
  });
  await logFiled(s, 'region');
  toast(`${s.title} is a region`, 'ok');
  return ['places', region.id];
}

async function fileAsFaction(s, text) {
  const { id } = newFaction(s.title);
  await amend((c) => {
    // The ingested text becomes the SECRET agenda, private by default.
    c.factions.push({ ...newFaction(s.title, c.factions.length), id, agenda: text });
  });
  await logFiled(s, 'faction');
  toast(`${s.title} is a faction (agenda private)`, 'ok');
  return ['factions', id];
}

async function fileAsNpc(s, text) {
  // Hidden until shown. Somebody already known stays as they are.
  const person = await writePerson({ name: s.title, where: '', want: '', note: text, shown: false });
  await logFiled(s, 'npc');
  toast(`${s.title} is an NPC`, 'ok');
  return ['people', person.id];
}

async function fileAsLore(s) {
  const page = await addPage({ campaignId: campaign.id, name: s.title, text: s.body, source: 'ingest' });
  await logFiled(s, 'lore');
  toast(`${s.title} kept as lore`, 'ok');
  return ['pages', page.id];
}

/** The Story feed sees the setup happen - quiet rows, but on the record. */
function logFiled(s, as) {
  return logAfter('section_filed', { title: s.title, as, source: ingest?.source },
    { campaignId: campaign.id });
}

/** A light keyword nudge for the terrain select - a default, not a verdict. */
function guessTerrain(text) {
  const t = text.toLowerCase();
  const hints = [
    ['mountain', /mountain|peak|ridge|cliff|highland/],
    ['coast', /coast|harbou?r|port|shore|bay|island/],
    ['swamp', /swamp|marsh|bog|mire|fen/],
    ['desert', /desert|dune|sand|waste/],
    ['arctic', /ice|frozen|tundra|glacier|snow/],
    ['urban', /city|town|street|market|district/],
    ['underdark', /cave|cavern|underground|deep|tunnel/],
    ['grave', /grave|tomb|crypt|barrow|dead/],
  ];
  for (const [terrain, re] of hints) if (re.test(t)) return terrain;
  return 'forest';
}

/* ------------------------------------------------------------------ */
/* the campaign itself                                                 */
/* ------------------------------------------------------------------ */

function campaignPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Campaign'));

  for (const c of all) {
    const row = el('div', { class: 'desk-row' });
    row.append(el('strong', { class: 'grow' }, c.name));
    row.append(el('span', { class: 'muted fine' },
      `day ${c.day} · seed ${c.seed}`
      + (c.sourceName ? ` · from ${c.sourceName}` : '')));
    if (c.active) row.append(el('span', { class: 'chip accent' }, 'active'));
    else {
      row.append(el('button', {
        class: 'act ghost small',
        onClick: async () => { await setActive(c.id); await refresh(); draw(); },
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
  panel.append(el('span', { class: 'lvl accent' }, 'The Deck'));
  panel.append(el('h3', {}, 'Start a campaign'));
  panel.append(el('p', { class: 'muted fine' },
    'A campaign is the world the Deck drives: its calendar, its skies, its '
    + 'regions and prices, its factions. Begin from a book on your shelf - '
    + 'its sections open for filing the moment the campaign exists - or '
    + 'start blank and take the wheel.'));
  panel.append(campaignStartBlock({ hero: true }));
  return panel;
}

/**
 * A campaign is born in founding.js now, shared with the Lobby - this
 * wrapper just wires the Deck's own state and its after-founding move in.
 * `hero: true` (the empty Deck) leads with a full row per shelf book; the
 * compact form (campaign panel) offers a picker instead.
 */
function campaignStartBlock({ hero = false } = {}) {
  return foundingBlock({
    hero,
    books: booksToBegin().filter((b) => b.extractedOk),
    shelfPending: shelfListing === null,
    all,
    highlightSlug,
    onHighlight: () => { highlightSlug = null; },
    onNeedShelf: ensureShelfListing,
    onAdventure: (b) => openBook(b.document || b.slug, b.name, true),
    onFound: async (c, { book }) => {
      await refresh();
      if (book) {
        // Straight into the review rows: founding from a book IS the
        // setup flow - here. The Lobby deliberately does not do this.
        await openBook(book.document || book.slug, book.name);
        if (!ingest && !reviewing()) draw();
      } else {
        draw();
      }
    },
  });
}
