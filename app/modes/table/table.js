/**
 * The party screen - what a player sees of the shared game.
 *
 * Side by side: every hero in their own class's colours, your own first, with
 * whoever is up marked. Then the fight, the map or everyone's numbers, and
 * last whatever charts the DM has chosen to show.
 *
 * The fight is rendered by the SAME function the DM uses, in read-only mode.
 * Writing a second renderer for players is how two views of one initiative
 * order end up disagreeing about whose turn it is.
 *
 * Nothing here can write. That is not politeness - the server refuses a
 * player's write to `encounters` regardless of what this screen offers, and
 * this screen simply does not offer it.
 */

import { classNamed, getState, sources, el, keeping, toast } from '../../core/store.js';
import * as session from '../../core/session.js';
import * as live from '../../core/live.js';
import { wholeLog } from '../../core/events.js';
import { derive } from '../../core/derive.js';
import { currentRegion } from '../../core/campaign.js';
import { standingTone, standingWords } from '../../core/regard.js';
import { nextPanel, readAnswers } from './next.js';
import { timelinePanel, todayWords, wholeTimeline } from './timeline.js';
import { weatherFor } from '../../core/weather.js';
import { dataFile } from '../../core/db.js';
import { tabs } from '../../ui/kit.js';
import { classOf, otherClasses, crest } from '../../ui/classes.js';
import { flask } from '../../ui/charts/index.js';
import { partyPanel } from '../dm/party.js';
import { mapView, mapIdle, mapTrail, openPin } from '../../ui/map.js';
import { boardPanel, claimedIds } from './board.js';
import { standsOn } from '../dm/runner.js';
import { knownPanel, readKnown } from './known.js';
import { wordsPanel } from '../../ui/words.js';
import { notesPanel, questsPanel, readNotes, shownEvents, wantedOnTable, whereShown } from './notes.js';
// The fight and the dice live in one place, because the sheet carries them
// too - see components/liveside.js.
import {
  LIVE_KINDS, refreshLive, liveMap, liveRecord, liveCampaign, turnBanner,
  fightPanel, dicePanel, refreshFeeds, fightIsOn, lookAt, liveMaps, tableMapId, fightAsks, talkPanel,
} from '../../ui/components/liveside.js';
import { conditionArt, landScene, scene } from '../../ui/art.js';
import { isPhone, openPage } from '../../ui/frame.js';
import { partyPhone } from './phone.js';

export const title = 'Table';

let container = null;
let tab = null;       // null until somebody picks: the fight, or else the map
let unsubscribe = null;
let events = [];
let skies = null;

let drawn = null;           // the last root render() finished drawing
let wanted = null;          // a pin or note to open, until a render has opened it

export async function render(root) {
  container = root;
  // Re-read when the DM changes the fight. Subscribing on every render would
  // stack listeners - each mode is re-rendered on mode switches and on live
  // updates - so the previous one is dropped first. And before the first read:
  // what changed while this one read was told to nobody (see sheet.js).
  if (unsubscribe) unsubscribe();
  unsubscribe = live.subscribe([...LIVE_KINDS, 'pages', 'notes'],
    async (news) => {
    // Only redraw if this screen still OWNS the view. The container is #view
    // itself, which is always connected - the honest check is the mode stamp,
    // or a stale listener paints the Party screen over whatever replaced it.
    if (container.dataset.rendered !== 'table') {
      unsubscribe?.(); unsubscribe = null; return;
    }
    if (live.onlyEvents(news)) {
      refreshFeeds(container);
      await refreshBoard();
      return;
    }
    if (news.changes.length && news.changes.every((c) => c.kind === 'notes')) {
      if (container === drawn) draw();
      return;
    }
    // The DM writes in a hidden page and every phone hears that pages changed.
    if (!news.gap && news.changes.every((c) => c.kind === 'pages')) {
      if (!await readNotes()) return;
      await refreshLive(news);           // a pin may open it
      await readLog();
    } else await refresh(news);
    await mapIdle();
    // A render still on its way draws this itself.
    if (container === drawn && container.dataset.rendered === 'table') draw();
  });

  wanted = wantedOnTable() || wanted;
  await refresh();
  if (container !== root) return;        // a newer render took over
  const want = wanted;
  wanted = null;
  if (want?.map) {
    await lookAt(want.map).catch(() => {});
    openPin(`table:${want.map}`, want.pin || null);
    tab = 'map';
  }
  // On a phone it stands behind a door, which is opened first.
  const behind = want && isPhone() && (want.map ? 'map' : whereShown(want.page));
  if (behind) openPage('table', behind, draw);
  else draw();
  drawn = root;
  if (want) showWanted(want);
}

async function refresh(news = null) {
  // A hero may be somebody else's now, and with it what is written for them.
  // A person or a map shown now has a name in the texts that link to it.
  const notes = !news || news.gap || news.changes.some((c) => ['pages', 'table', 'campaigns', 'npcs', 'maps'].includes(c.kind));
  await Promise.all([refreshLive(news), notes && readNotes({ first: !news }), readKnown(news)]);
  if (!skies) skies = await dataFile('dm-tables.json', null);
  await Promise.all([readLog(), readAnswers(liveCampaign())]);
}

/** The log is only read for a board or a timeline that has something on it. */
async function readLog() {
  if (liveCampaign()?.board?.length || shownEvents(liveCampaign()).length) events = await wholeLog().catch(() => events);
}

/** A die was rolled: the charts that count it move, and nothing else does. */
async function refreshBoard() {
  const old = container.querySelector('[data-board]');
  if (!old) return;
  await readLog();
  if (!old.isConnected || container.dataset.rendered !== 'table') return;
  const fresh = boardPanel({ campaign: liveCampaign(), events, hpOf: (c) => sheet(c).hp });
  if (fresh && fresh.says !== old.says) keeping(old.parentNode, () => old.replaceWith(fresh));
}

/* ------------------------------------------------------------------ */

// derive() is not cheap, and one draw asks for each hero more than once.
let sheets = new Map();
function sheet(character) {
  if (!sheets.has(character)) sheets.set(character, derive(character, sources()));
  return sheets.get(character);
}

function draw() { if (container) keeping(container, paint); }

/** What the phone's layout shows, drawn by the same hands (phone.js). */
const parts = () => ({ redraw: draw, sheet, lineOf, playerOf, stateOf, whoIsHere, worldPanel, upNow, mapPanel, numbersPanel, nobodyYet, waitingLine,
  board: () => boardPanel({ campaign: liveCampaign(), events, hpOf: (c) => sheet(c).hp }), days: () => timelinePanel(liveCampaign(), events, draw) });

function paint() {
  sheets = new Map();
  container.innerHTML = '';
  if (isPhone()) { container.append(partyPhone(parts())); return; }
  const world = worldPanel();
  if (world) container.append(world);
  const next = nextPanel(liveCampaign(), draw);
  if (next && !liveRecord()?.started) container.append(next);

  const banner = turnBanner();
  const up = banner ? null : upNow();
  if (banner || up) container.append(banner || up);
  // A save the DM asks for, and "you are next": here too, for whoever is
  // looking at the party and not at their own sheet.
  // The banner above already says who is next: the buzz is kept, the words are not said twice.
  container.append(...fightAsks(draw).filter((n) => !n.classList.contains('on-deck')));

  // While it lasts the fight comes before the heroes: on a phone the order of
  // turns is what everybody is waiting on. A wide screen shows both at once.
  const talk = talkPanel(draw);
  if (talk) container.append(talk);
  const cols = el('div', { class: 'party-cols' });
  const heroes = heroesPanel();
  const side = el('div', { class: 'party-side' }, sidePanels());
  const dice = side.querySelector(':scope > .party-dice');
  if (liveRecord()?.started) cols.append(side, heroes);
  else cols.append(heroes, side);
  if (dice) cols.append(dice);
  const board = boardPanel({ campaign: liveCampaign(), events, hpOf: (c) => sheet(c).hp });
  if (board) cols.append(board);
  const quests = questsPanel(liveCampaign());
  if (quests) cols.append(quests);
  const days = timelinePanel(liveCampaign(), events, draw);
  if (days) cols.append(days);
  if (next && liveRecord()?.started) cols.append(next);
  const known = knownPanel(liveCampaign());
  if (known) cols.append(known);
  const notes = notesPanel(liveCampaign(), draw);
  if (notes) cols.append(notes);
  if (session.isOpen() && !session.isDm()) cols.append(el('div', { class: 'panel rivets' }, el('h3', {}, 'Words'), wordsPanel()));
  container.append(cols);
}

/* ------------------------------------------------------------------ */
/* where and when                                                      */
/* ------------------------------------------------------------------ */

/**
 * The day, the place, the sky, and the pressure the DM has chosen to show.
 * The server sent only the public clocks and factions, so all of them are.
 */
function worldPanel() {
  const campaign = liveCampaign();
  if (!campaign) return null;
  const region = currentRegion(campaign);
  const sky = region && weatherFor(skies, { seed: campaign.seed, day: campaign.day, region });
  const [date, known] = todayWords(campaign);
  const box = el('div', { class: 'world' }, landScene(region?.terrain));
  box.append(el('div', { class: 'world-where' },
    el('strong', { class: 'world-place' }, region?.name || campaign.name),
    el('span', {}, `${date}${sky ? `. ${sky.summary}` : ''}`), known ? el('span', { class: 'world-known' }, known) : null,
    sky?.event ? el('em', {}, sky.event) : null));

  const clocks = (campaign.clocks || []).filter((c) => c.public);
  if (clocks.length) {
    box.append(el('ul', { class: 'world-clocks', 'aria-label': 'Clocks' }, clocks.map((c) => {
      const pie = el('span', { class: 'pie', 'aria-hidden': 'true' });
      pie.style.setProperty('--part', Math.min(1, (Number(c.filled) || 0) / (Number(c.size) || 1)));
      pie.style.setProperty('--cut', `${360 / (Number(c.size) || 1)}deg`);
      return el('li', {}, pie, el('span', {}, c.label,
        el('small', {}, c.filled >= c.size ? 'It has struck' : `${c.filled} of ${c.size}`)));
    })));
  }
  const factions = campaign.factions || [];
  if (factions.length) {
    box.append(el('ul', { class: 'world-factions', 'aria-label': 'How they regard the party' }, factions.map((f) => {
      const tone = standingTone(f.standing);
      return el('li', { class: tone && `is-${tone}` }, `${f.name}: `, el('strong', {}, standingWords(f.standing)));
    })));
  }
  return box;
}

/** Whose turn it is, when it is somebody else's. */
function upNow() {
  const fight = liveRecord();
  const list = fight?.combatants || [];
  if (!fight?.started || !list.length) return null;
  const at = Number(fight.turn) || 0;
  const mine = session.ownedCharacterIds();
  const away = list.findIndex((_, i) => mine?.has(list[(at + i) % list.length].characterId));
  return el('p', { class: 'up-now', role: 'status' },
    el('strong', {}, `${list[at]?.name || 'Somebody'} is up`),
    away > 0 ? el('span', {}, away === 1 ? 'You are next. Get ready.' : `You are ${away} turns away.`) : null);
}

/* ------------------------------------------------------------------ */
/* the heroes                                                          */
/* ------------------------------------------------------------------ */

/** Who is at the table or in the fight, your own first, and who is not. Before anybody has picked, everyone on the shelf might come. */
function whoIsHere() {
  const characters = getState().characters || [];
  const claimed = claimedIds();
  const fight = liveRecord();
  const fighting = new Set((fight?.combatants || []).map((c) => c.characterId).filter(Boolean));
  const mine = session.ownedCharacterIds() || new Set();
  const here = characters.filter((c) => claimed.has(c.id) || fighting.has(c.id));
  return { party: (here.length ? here : characters).map((c) => [c, mine.has(c.id)]).sort((a, b) => b[1] - a[1]),
    waiting: here.length ? characters.filter((c) => !here.includes(c)) : [],
    up: fight?.started ? fight.combatants?.[fight.turn || 0]?.characterId : null };
}

const nobodyYet = () => el('div', { class: 'panel rivets' }, scene('empty', 'no-party'), el('h3', {}, 'No heroes yet'),
  el('p', { class: 'muted' }, 'Each one appears here as its player picks it.'));

function waitingLine(waiting) {
  if (!waiting.length) return null;
  const names = waiting.slice(0, 6).map((c) => c.name || 'Unnamed').join(', ');
  return el('p', { class: 'party-waiting' }, `Not at the table: ${names}${waiting.length > 6 ? ` and ${waiting.length - 6} more` : ''}.`);
}

function heroesPanel() {
  const { party, waiting, up } = whoIsHere();
  const box = el('section', { class: 'party-heroes', 'aria-label': 'The party' });
  if (!party.length) { box.append(nobodyYet()); return box; }
  box.append(el('div', { class: 'hero-grid', 'data-many': party.length > 4 ? '' : null },
    party.map(([c, own]) => heroCard(c, { own, up: up === c.id }))));
  const line = waitingLine(waiting);
  if (line) box.append(line);
  return box;
}

const lineOf = (c) => (c.classes || []).map((k) => `${classNamed(k.class)} ${k.level}`).join(' / ');

const playerOf = (character) => (session.current()?.profiles || []).find((p) => (p.characterIds || []).includes(character.id));
/** What is on them now. */
const stateOf = (character, d) => [
  ...(d.conditions || []),
  d.exhaustion ? `Exhaustion ${d.exhaustion}` : null,
  character.concentration ? `Concentrating${typeof character.concentration === 'string' ? `: ${character.concentration}` : ''}` : null,
].filter(Boolean);

function heroCard(character, { own, up }) {
  const d = sheet(character);
  const id = classOf(character);
  const player = playerOf(character);
  const state = stateOf(character, d);
  const hp = character.classes?.length && d.hp?.max > 0 ? flask({ id: `party:${character.id}`, title: '', value: d.hp.current, max: d.hp.max, temp: d.hp.temp }) : null;
  const card = el('article', {
    class: `class-card hero-card${own ? ' is-mine' : ''}${up ? ' is-up' : ''}`, 'data-class': id,
  },
  el('header', {}, crest(id, { size: 34 }),
    el('div', {}, el('h3', { title: character.name || null }, character.name || 'Unnamed'),
      el('p', {}, lineOf(character), ' ', otherClasses(character).map((o) => crest(o, { size: 14 }))))),
  up ? el('span', { class: 'hero-up' }, 'Up now') : null,
  hp || el('p', { class: 'hero-new' }, 'Still being made.'),
  el('footer', {},
    el('span', { class: 'hero-ac' }, 'AC ', el('strong', {}, String(d.ac))),
    player ? el('span', { class: 'hero-player' }, own ? 'You' : player.name) : null),
  state.length ? el('ul', { class: 'hero-state' }, state.map((s) => el('li', {}, conditionArt(s), s))) : null);
  if (player?.colour) card.querySelector('.hero-player').style.setProperty('--seat', player.colour);
  return card;
}

/* ------------------------------------------------------------------ */
/* the fight, the map, the numbers                                     */
/* ------------------------------------------------------------------ */

function numbersPanel() {
  const claimed = claimedIds();
  const all = getState().characters || [];
  const here = all.filter((c) => claimed.has(c.id));
  return partyPanel(here.length ? here : all, sources());
}

function sidePanels() {
  const map = liveMap();
  const items = [{ id: 'fight', label: 'The fight' }];
  if (map) items.push({ id: 'map', label: 'The map' });
  items.push({ id: 'numbers', label: 'Everyone\'s numbers' });
  const auto = !fightIsOn() && map ? 'map' : 'fight';
  const open = items.some((i) => i.id === tab) ? tab : auto;
  const bar = tabs({ items, active: open, onSelect: (id) => { tab = id; draw(); } });
  if (open === 'map') return [bar, mapPanel(map)];
  if (open === 'numbers') return [bar, numbersPanel()];
  return [bar, fightPanel(draw), el('div', { class: 'party-dice' }, dicePanel())];
}

/** Opened from Find for one page, map or pin: that is in sight and has the focus. */
function showWanted({ page, pin }) {
  const event = () => container.querySelector(`[data-event="${CSS.escape(page)}"]`);
  // A long timeline does not draw all of it.
  if (page && isPhone() && whereShown(page) === 'world' && !event()) { wholeTimeline(); draw(); }
  const at = page ? container.querySelector(`[data-keep="${CSS.escape(`note:${page}`)}"]`) || (isPhone() && event()) : container.querySelector('.map-frame');
  if (!at) return;
  if (page && at.matches('details')) at.open = true;
  at.scrollIntoView({ block: page ? 'start' : 'center' });
  (page ? at.querySelector('summary') : pin && at.querySelector(`.map-pin[data-id="${CSS.escape(pin)}"]`))?.focus({ preventScroll: true });
}

async function goToMap(id) {
  try { await lookAt(id); } catch (err) { toast(err.message || String(err), 'bad'); return; }
  if (container.dataset.rendered !== 'table') return;
  draw();
  container.querySelector('.map-name')?.focus();
}

function mapPanel(mapRecord) {
  const panel = el('div', { class: 'panel rivets' });
  const maps = liveMaps();
  const table = tableMapId();
  const here = mapRecord.id === table;
  if (maps.length > 1) {
    panel.append(el('h3', { class: 'map-name', tabindex: '-1' }, mapRecord.name || 'The map'));
    const trail = mapTrail(maps, mapRecord.id, goToMap);
    if (trail) panel.append(trail);
  }
  if (!here) {
    const at = maps.find((m) => m.id === table)?.name || 'another map';
    panel.append(el('div', { class: 'strip map-away' }, el('span', { class: 'grow' }, `The table is on ${at}.`),
      el('button', { class: 'act small', onClick: () => goToMap(table) }, 'Back to the table')));
  }
  const host = el('div', {});
  panel.append(host);
  // Read-only: what the server sent is already only what was revealed.
  // Battle tokens ride the redacted encounter - only PLACED fighters show
  // (the DM's bench is the DM's mess), and the players watch the same
  // board the DM is dragging on the Stage.
  const tokens = (liveRecord()?.combatants || [])
    .filter((c) => here && standsOn(c, mapRecord.id))
    .map((c) => ({
      id: c.id,
      label: c.name,
      x: c.x,
      y: c.y,
      side: c.side,
      colour: c.kind === 'pc' ? session.colourOf(c.characterId) : null,
    }));
  mapView(host, {
    record: mapRecord, editable: false, tokens, viewKey: `table:${mapRecord.id}`,
    campaign: liveCampaign(), maps, onGo: goToMap,
  });
  panel.append(el('p', { class: 'welcome-fine' },
    `Scroll to zoom, drag to look around, tap a pin to read it. You see what has been revealed${
      tokens.length ? ', and the fight as the DM moves it' : ''}.`));
  return panel;
}
