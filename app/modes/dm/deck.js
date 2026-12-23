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

import { getState, setState, el, toast, keeping, whenTyped } from '../../core/store.js';
import * as session from '../../core/session.js';
import * as live from '../../core/live.js';
import { log, wholeLog } from '../../core/events.js';
import {
  listCampaigns, activeCampaign, saveCampaign, setActive,
  newRegion, newFaction, currentRegion,
  newClock, tickClock, advanceDayClocks,
} from '../../core/campaign.js';
import {
  campaignStartBlock as foundingBlock, deckBooks, cleanTitle,
} from './founding.js';
import { weatherFor, forecastFor } from '../../core/weather.js';
import { statTile, sheetPrompt } from '../../ui/kit.js';
import { draw as drawChart, dial } from '../../ui/charts/index.js';
import { buildMetric, boardOf } from '../../core/chartdata.js';
import { mapView, mapIdle, PIN_KINDS } from '../../ui/map.js';
import { db } from '../../core/db.js';
import { detect, parse } from '../../homebrew/adapters.js';
import {
  uploadPdf, listShelf, getSections, refileBook, removeBook, verdictLine,
  CATEGORIES as SHELF_CATEGORIES, CATEGORY_LABELS,
} from '../../core/shelf.js';
import { dmData, chartHeroes } from './shared.js';
import { boardPanel, boardWanted } from './board.js';
import { state as fight, pull } from './runner.js';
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
  // A book may have come or gone since the last visit.
  shelfListing = null;
  container = root;
  ({ tables } = await dmData());
  // Entering the mode re-reads the shelf: it is server state another surface
  // (the workshop drop, the CLI) may have grown since the Deck last looked.
  shelfListing = null;
  try {
    highlightSlug = sessionStorage.getItem('toonanvil.deckOpenBook');
    sessionStorage.removeItem('toonanvil.deckOpenBook');
  } catch { highlightSlug = null; }
  await refresh();
  draw();
  if (boardWanted()) showBoard();

  if (unsubscribe) unsubscribe();
  unsubscribe = live.subscribe(['campaigns', 'maps', 'table', 'events', 'characters'], async (news) => {
    const left = () => container.dataset.rendered !== 'dm-deck';
    if (left()) {
      unsubscribe?.(); unsubscribe = null; return;
    }
    if (live.onlyEvents(news)) {
      // Somebody rolled. Only the charts can say anything new about that.
      events = await wholeLog().catch(() => events);
      if (!left()) redrawCharts();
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
  all = await listCampaigns();
  campaign = await activeCampaign();
  mapRecord = campaign?.mapId
    // Unreadable is not absent: keep the map already on screen.
    ? await db.get('maps', campaign.mapId)
      .catch(() => (mapRecord?.id === campaign.mapId ? mapRecord : null))
    : null;
  // Read before the draw, so every chart comes with its numbers and nothing
  // on the page moves when they arrive.
  events = await wholeLog().catch(() => events);
  encounter = fight.combatants.length ? fight : await pull().catch(() => null);
}

function draw() { keeping(container, paint); }

function paint() {
  container.innerHTML = '';
  if (!campaign) {
    container.append(newCampaignPanel());
    return;
  }
  container.append(dialsPanel());
  // A review in progress is THE current work - it jumps to the top rather
  // than living six panels down where nobody found it. A fresh book-founded
  // campaign that has not been ingested yet gets a one-line nudge instead.
  if (ingest) container.append(ingestPanel());
  else if (campaign.sourceSlug && !(campaign.regions || []).length) {
    container.append(bookNudge());
  }
  container.append(el('div', { class: 'desk-pair' },
    el('div', {}, clocksPanel(), regionsPanel()), el('div', {}, factionsPanel(), coinPanel())));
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
 * Change the campaign and save it. The change is made to the campaign as it
 * is NOW: a phone's news may have replaced it since the button was drawn. A
 * save that fails puts all of it back, so nothing goes out with the next one.
 */
async function amend(change) {
  const now = campaign;
  const was = structuredClone(now);
  if (change(now) === false) return false;
  try { await saveCampaign(now); } catch (err) {
    if (campaign === now) campaign = was;
    throw err;
  }
  return true;
}

/** The same, for a button: the screen says so when it did not save. */
async function amendAndDraw(change) {
  try { await amend(change); } catch (err) { toast(`That was not saved: ${err.message || err}`, 'bad'); }
  draw();
}

const faction = (c, id) => (c.factions || []).find((x) => x.id === id);

// The id carries the standing; the NAME does not travel. A faction the DM has
// not made public is absent from redact_campaign entirely, so writing its name
// here would publish the one thing that redaction exists to hide - that it
// exists at all.
async function setStanding(id, value) {
  if (!await amend((c) => {
    if (!faction(c, id)) return false;
    faction(c, id).standing = value;
    return true;
  })) return false;
  const f = faction(campaign, id);
  if (!f) return moved();
  await log('faction_standing', { factionId: f.id, public: !!f.public, value, day: campaign.day },
    { campaignId: campaign.id });
  return moved();
}

async function setPrice(id, value) {
  const region = campaign.regions.find((x) => x.id === id);
  if (!region) return false;
  await amend((c) => { c.regions.find((x) => x.id === id).priceMod = value; });
  await log('price_changed', { regionId: region.id, name: region.name, value, day: campaign.day },
    { campaignId: campaign.id });
  return moved();
}

async function setClock(id, filled) {
  const c = (campaign.clocks || []).find((x) => x.id === id);
  if (!c) return false;
  const strikes = filled >= c.size && c.filled < c.size;
  await amend((now) => { now.clocks = now.clocks.map((x) => (x.id === id ? tickClock(x, filled - x.filled) : x)); });
  sfx.play('clock-tick');
  if (strikes) {
    // The id, not the label. The event log is read by every seat, and "the
    // ritual completes" is the whole spoiler. The MOMENT names the clock,
    // because it is drawn on this screen and nowhere else.
    showMoment(strikeMoment(c.label));
    sfx.play('clock-strike');
    await log('clock_advanced', { clockId: c.id, public: !!c.public, filled, size: c.size, struck: true },
      { campaignId: campaign.id });
  }
  return moved();
}

/** Saved and told: the charts read the log again, and the page is redrawn. */
async function moved() {
  events = await wholeLog().catch(() => events);
  if (container.dataset.rendered === 'dm-deck') draw();
  return true;
}

const EDITS = {
  standing: { min: -10, max: 10, step: 1, label: (r) => `${r.label} standing`, onCommit: (r, v) => setStanding(r.id, v) },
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

/** Only what the log feeds: the board and the two charts of days gone by. */
function redrawCharts() {
  if (!campaign) return;
  const swap = (sel, make) => {
    const host = container.querySelector(sel);
    if (host) keeping(host, () => host.replaceChildren(make()));
  };
  swap('[data-board]', theBoard);
  swap('[data-chart-of=coin]', coinChart);
  swap('[data-chart-of=standings]', standingsOverTime);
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

  const save = (make) => amendAndDraw((c) => { c.clocks = make(c.clocks || []); });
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
      label.value = '';
      save((list) => [...list, newClock(name)]);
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
    onClick: () => ingestFromShelf(campaign.sourceSlug, campaign.sourceName),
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
  dials.append(statTile('Day', campaign.day, 'of the campaign'));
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
      () => ingestFromShelf(campaign.sourceSlug, campaign.sourceName)));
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
      }, `${i === 0 ? 'Today' : `Day ${f.day}`} — ${f.summary}${f.event ? ' !' : ''}`));
    });
    panel.append(week);
  }

  const row = el('div', { class: 'btnrow today-do' });
  row.append(el('button', {
    class: 'act',
    title: 'End the day. Tomorrow has its own sky.',
    onClick: async () => {
      campaign.day += 1;
      // The day carries the clocks with it: pressure that only moves when
      // somebody remembers is not pressure.
      const ticked = advanceDayClocks(campaign.clocks || []);
      campaign.clocks = ticked.clocks;
      await saveCampaign(campaign);
      await log('day_advanced', { day: campaign.day },
        { campaignId: campaign.id });
      for (const struck of ticked.struck) {
        // One moment per clock that struck - advanceDayClocks already
        // hands back only the ones that crossed to full THIS tick.
        showMoment(strikeMoment(struck.label));
        // eslint-disable-next-line no-await-in-loop
        await log('clock_advanced', {
          clockId: struck.id, public: !!struck.public,
          filled: struck.filled, size: struck.size,
          struck: true, day: campaign.day,
        }, { campaignId: campaign.id });
      }
      if (ticked.struck.length) sfx.play('clock-strike');
      toast(ticked.struck.length
        ? `Day ${campaign.day}: ${ticked.struck.map((s) => s.label).join(', ')}`
        : `Day ${campaign.day} dawns`, ticked.struck.length ? 'warn' : 'ok');
      moved();
    },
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
      jump.value = '';
      campaign.day = d;
      await saveCampaign(campaign);
      await log('day_advanced', { day: d, jumped: true },
        { campaignId: campaign.id });
      toast(`Day ${d} dawns`, 'ok');
      draw();
    },
  }, 'Go to that day'));
  panel.append(row);
  return panel;
}

/* ------------------------------------------------------------------ */
/* the map                                                             */
/* ------------------------------------------------------------------ */

async function saveMap() {
  if (mapRecord) await db.put('maps', mapRecord);
}

function mapPanel() {
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'The map'));

  if (!mapRecord) {
    panel.append(el('p', { class: 'muted fine' },
      "Drop the setting's map - the one from the book, or exported from any "
      + 'map tool. Pan, zoom, pin the places and the party; reveal pins to '
      + 'the players one by one.'));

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
      reader.onload = () => adoptImage(String(reader.result), f.name);
      reader.readAsDataURL(f);
    });
    panel.append(file);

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
        adoptImage(v, campaign.name);
        return null;
      },
    }, 'Use this image'));
    panel.append(row);
    return panel;
  }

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
  bar.append(el('button', {
    class: 'act ghost small',
    onClick: async () => {
      if (!window.confirm('Remove the map and every pin on it?')) return;
      await db.del('maps', mapRecord.id).catch(() => null);
      campaign.mapId = null;
      await saveCampaign(campaign);
      mapRecord = null;
      draw();
    },
  }, 'Remove map'));
  panel.append(bar);

  const host = el('div', {});
  panel.append(host);
  mapHandle = mapView(host, {
    record: mapRecord,
    viewKey: `deck:${mapRecord.id}`,
    editable: true,
    regions: campaign.regions,
    onChange: () => saveMap(),
    onPartyMoved: async (regionId) => {
      if (campaign.currentRegionId === regionId) return;
      const region = campaign.regions.find((r) => r.id === regionId);
      campaign.currentRegionId = regionId;
      await saveCampaign(campaign);
      await log('region_moved',
        { regionId, regionName: region?.name, day: campaign.day },
        { campaignId: campaign.id });
      toast(`The party crossed into ${region?.name || 'a new region'}`, 'ok');
      draw();
    },
  });
  // The map at a glance, without opening a single pin.
  const pins = mapRecord.pins || [];
  panel.append(el('p', { class: 'muted fine' },
    `${pins.length} pin${pins.length === 1 ? '' : 's'} · `
    + `${pins.filter((p) => !p.revealed).length} hidden from players · `
    + `party in ${currentRegion(campaign)?.name || 'no region'}`));
  panel.append(el('p', { class: 'muted fine' },
    'Wheel to zoom, drag to pan. Dim pins are hidden from players; the '
    + 'server never sends them what you have not revealed. Drop the party '
    + 'flag near a regioned pin and the party moves there.'));
  return panel;
}

async function adoptImage(src, name) {
  const probe = new Image();
  probe.onload = async () => {
    mapRecord = {
      id: `map-${campaign.id}`,
      name: name || campaign.name,
      image: src,
      w: probe.naturalWidth, h: probe.naturalHeight,
      pins: [],
    };
    await db.put('maps', mapRecord);
    campaign.mapId = mapRecord.id;
    await saveCampaign(campaign);
    toast('The map is on the table', 'ok');
    draw();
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
      name.value = '';
      campaign.factions.push(newFaction(n, campaign.factions.length));
      await saveCampaign(campaign);
      draw();
      return null;
    },
  }, 'Add faction')));

  if (campaign.factions.length) {
    panel.append(el('div', { 'data-chart-of': 'standings' }, standingsOverTime()));
  }
  return panel;
}

const standingsOverTime = () => chart('standings', 'lines', 'deck-standings-days', { title: 'Standing over the days' });

/** Who knows of them, what they are after, and their name. */
function factionRow(f) {
  const row = el('div', { class: 'desk-row faction-row' });
  const dot = el('span', { class: 'faction-dot', 'aria-hidden': 'true' });
  dot.style.background = f.colour;
  row.append(dot, el('strong', { class: 'grow' }, f.name));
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
      await amendAndDraw((c) => { c.factions = c.factions.filter((x) => x.id !== f.id); });
    },
  }, '×'));

  const agenda = el('textarea', {
    placeholder: 'What they are actually doing...', 'aria-label': `${f.name} agenda`,
    'data-keep': `agenda:${f.id}`,
  }, f.agenda || '');
  whenTyped(agenda, async (text) => {
    try { await amend((c) => { if (faction(c, f.id)) faction(c, f.id).agenda = text; }); } catch (err) {
      agenda.defaultValue = '';   // so that leaving it again tries again
      toast(`The agenda was not saved: ${err.message || err}`, 'bad');
    }
  });
  row.append(el('details', { class: 'desk-fold is-wide', 'data-keep': `agenda-fold:${f.id}`, 'data-opened': 'false' },
    el('summary', {}, 'Agenda', el('span', { class: 'muted fine' },
      f.agenda ? ` ${f.agenda.slice(0, 70)}${f.agenda.length > 70 ? '...' : ''}` : ' none written')),
    agenda, el('p', { class: 'muted fine' }, 'Secret: the server never sends an agenda to a player.')));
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
    row.append(el('strong', { class: 'grow' }, region.name,
      here ? el('span', { class: 'chip accent' }, 'the party pays this') : null));
    row.append(el('button', {
      class: 'act ghost small', 'aria-pressed': String(here),
      title: here ? 'The party is here' : 'Move the party here',
      onClick: async () => {
        if (here) return;
        campaign.currentRegionId = region.id;
        await saveCampaign(campaign);
        await log('region_moved',
          { regionId: region.id, regionName: region.name, day: campaign.day },
          { campaignId: campaign.id });
        toast(`The party crossed into ${region.name}`, 'ok');
        draw();
      },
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
      name.value = '';
      campaign.regions.push(newRegion(n));
      if (!campaign.currentRegionId) {
        campaign.currentRegionId = campaign.regions[0].id;
      }
      await saveCampaign(campaign);
      draw();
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
    } else {
      for (const [kind, act] of [
        ['region', fileAsRegion], ['faction', fileAsFaction],
        ['npc', fileAsNpc], ['lore', fileAsLore],
      ]) {
        head.append(el('button', {
          class: 'act ghost small',
          onClick: async () => { await act(s); s.filedAs = kind; draw(); },
        }, kind));
      }
    }
    row.append(head);
    row.append(el('p', { class: 'muted fine' }, s.body.slice(0, 180) + (s.body.length > 180 ? '…' : '')));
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
  await ingestFromShelf(res.slug, res.name || f.name);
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

  const cats = shelfListing.categories || {};
  const books = SHELF_CATEGORIES.flatMap((c) => cats[c] || []);
  if (shelfListing.status !== 200 || !books.length) {
    box.append(el('p', { class: 'muted fine' },
      shelfListing.status !== 200
        ? 'The shelf needs serve.py running.'
        : 'Empty. Drop a .pdf book above and it files itself.'));
    return box;
  }

  for (const b of books) {
    const row = el('div', { class: 'desk-row' });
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
    if (b.category === 'settings' || b.category === 'adventures') {
      row.append(el('button', {
        class: 'act ghost small',
        onClick: () => ingestFromShelf(b.slug, b.name),
      }, 'Ingest'));
    } else {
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
    if (brew.flavor?.lede) {
      sections.unshift({ title: brew.name || 'Preamble',
        body: brew.flavor.lede, filedAs: null });
    }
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

// Ingested text lands where the DM points it. Bodies are clipped - a
// campaign record is an instrument panel, not an archive; the source
// document remains the archive.
async function fileAsRegion(s) {
  const region = newRegion(s.title, guessTerrain(s.body));
  region.note = s.body.slice(0, 500);
  campaign.regions.push(region);
  if (!campaign.currentRegionId) campaign.currentRegionId = region.id;
  await saveCampaign(campaign);
  await logFiled(s, 'region');
  toast(`${s.title} is a region`, 'ok');
}

async function fileAsFaction(s) {
  const f = newFaction(s.title, campaign.factions.length);
  // The ingested text becomes the SECRET agenda, private by default.
  f.agenda = s.body.slice(0, 500);
  campaign.factions.push(f);
  await saveCampaign(campaign);
  await logFiled(s, 'faction');
  toast(`${s.title} is a faction (agenda private)`, 'ok');
}

async function fileAsNpc(s) {
  await db.put('npcs', {
    id: `npc-${s.title.toLowerCase().replace(/\W+/g, '-').slice(0, 30)}`,
    name: s.title, where: '', want: '', disposition: 0,
    firstMet: new Date().toISOString(),
    notes: [s.body.slice(0, 500)],
  });
  await logFiled(s, 'npc');
  toast(`${s.title} is an NPC`, 'ok');
}

async function fileAsLore(s) {
  campaign.lore = campaign.lore || [];
  campaign.lore.push({ title: s.title, text: s.body, source: 'ingest' });
  await saveCampaign(campaign);
  await logFiled(s, 'lore');
  toast(`${s.title} kept as lore`, 'ok');
}

/** The Story feed sees the setup happen - quiet rows, but on the record. */
function logFiled(s, as) {
  return log('section_filed', { title: s.title, as, source: ingest?.source },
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
    books: deckBooks(shelfListing).filter((b) => b.extractedOk),
    shelfPending: shelfListing === null,
    all,
    highlightSlug,
    onHighlight: () => { highlightSlug = null; },
    onNeedShelf: ensureShelfListing,
    onFound: async (c, { book }) => {
      await refresh();
      if (book) {
        // Straight into the review rows: founding from a book IS the
        // setup flow - here. The Lobby deliberately does not do this.
        await ingestFromShelf(book.slug, book.name);
        if (!ingest) draw();
      } else {
        draw();
      }
    },
  });
}
