/**
 * The live table, as a set of panels either player screen can mount.
 *
 * The fight, the dice, and the state of the world used to live only on the
 * Party screen, while everything a player DOES lived on their sheet. So the
 * cause of a thing and its effect were never on screen together: you rolled
 * on one screen and went to another to find out what it did.
 *
 * These panels are the fight half, extracted so the sheet can carry them in
 * a rail beside the character. Extracted rather than copied, because two
 * renderers for one initiative order is exactly how two views end up
 * disagreeing about whose turn it is - the same reason the fight itself is
 * drawn by the DM's own runnerPanel in read-only mode.
 *
 * Nothing here writes. The server refuses a player's write to `encounters`
 * whatever a screen offers, and these panels do not offer it.
 */

import { getState, setState, sources, el, sign, toast } from '../../core/store.js';
import { rollHistory, onRoll } from './rollcard.js';
import * as session from '../../core/session.js';
import * as live from '../../core/live.js';
import * as sfx from '../../core/sfx.js';
import { diceRail } from './dicerail.js';
import { activeCampaign, currentRegion, listMaps } from '../../core/campaign.js';
import { calendarOf, dayWords } from '../../core/calendar.js';
import { weatherFor } from '../../core/weather.js';
import { hourWords } from '../../core/worldtime.js';
import { standingTone, standingWords } from '../../core/regard.js';
import { again, db, dataFile, listTogether } from '../../core/db.js';
import * as fightside from './fightside.js';
import * as checkside from './checkside.js';

// One copy of the world, shared by every screen showing it. Two modules
// each holding their own would drift the moment one refreshed and the
// other did not.
let campaign = null;      // the REDACTED campaign - the server stripped it
let mapRecord = null;     // likewise: revealed pins only, no notes
let maps = [];            // the maps the players know of, by name
let looking = null;       // the one this player went to, or null: the table's
let tableMap = null;
let mapLost = false;      // it could not be read, so the next news asks again
let dmTables = null;
let record = null;        // the redacted encounter, kept for the turn nudge
let wasMyTurn = false;
let staleSince = null;    // when the fight stopped being readable, or null
let asking = null;

// The DM's fight runner, which draws the fight here too. It is most of the
// weight of these panels, so it is fetched for a table and not for every phone.
let runner = null;
const getRunner = async () => {
  runner ??= await again(() => import('../../modes/dm/runner.js'));
  return runner;
};

/** Keep asking quietly, and wake the screens once when an answer comes. */
function askAgain() {
  if (asking) return;
  asking = setInterval(async () => {
    try { await session.sharedFight(); } catch { return; }
    clearInterval(asking);
    asking = null;
    live.wake('encounters');
  }, 3000);
}

/**
 * Renew the panels that show the event log, and nothing else on the screen.
 * For a delivery that is onlyEvents(): nobody's half-typed number should pay
 * for somebody else's die.
 */
export function refreshFeeds(root) {
  for (const node of root.querySelectorAll('[data-feed]')) {
    const fresh = node.dataset.feed === 'dice'
      ? diceRail(getState().characters || []) : doneStrip(Number(node.dataset.round), node.dataset.fight || null);
    if (fresh) node.replaceWith(fresh);
  }
}

/** The kinds a screen showing this must re-read on. */
export const LIVE_KINDS = ['encounters', 'table', 'characters', 'campaigns',
  'maps', 'npcs', 'events', 'scenes'];

// What the talk a phone is shown is made of: the names in it go by who is shown.
const TALK_NEWS = ['scenes', 'table', 'npcs', 'campaigns'];

// What a map answer is made of. A blow in the fight is none of it. A person is:
// a pin that opens one says so only while the DM shows them.
const MAP_NEWS = ['maps', 'campaigns', 'npcs', 'pages', 'table'];

/** `news` is the delivery that asked, so only what it names is read again. */
export async function refreshLive(news = null) {
  // The heroes in the fight show their own records, so those are read too.
  // Failing leaves the last ones: the fight below says when touch was lost,
  // and the shell goes on asking.
  const heroes = listTogether('characters')
    .then((list) => setState({ characters: list }), () => {});
  // A check the DM asks for, before anything below ends this early. It says
  // itself which news is worth a read, and never throws.
  const checks = checkside.readChecks(news);
  // A hero alone changes nothing below. A table can: it decides who may see.
  if (news && !news.gap && news.changes?.length && !staleSince
    && news.changes.every((c) => ['characters', 'events'].includes(c.kind))) { await Promise.all([heroes, checks]); return; }
  // A turn of the talk is no news of the fight, the world or the map.
  if (news && !news.gap && news.changes?.length && !staleSince
    && news.changes.every((c) => ['characters', 'events', 'scenes'].includes(c.kind))) { await Promise.all([heroes, checks, readTalk()]); return; }
  // Lost is not gone: the last world stays, and is asked for again.
  const lost = (err) => { if (!err?.refused) askAgain(); };
  // Together, because none of them needs the answer of another.
  const talks = !news || news.gap || !news.changes?.length || news.changes.some((c) => TALK_NEWS.includes(c.kind));
  await Promise.all([heroes, checks, readFight(), talks ? readTalk() : null,
    activeCampaign().then((c) => { campaign = c; }, lost),
    dmTables ? null : dataFile('dm-tables.json', null).then((t) => { dmTables = t; }, () => {})]);
  // The DM put another map on the table: everybody goes there.
  if (tableMap !== (campaign?.mapId || null)) looking = null;
  tableMap = campaign?.mapId || null;
  if (!tableMap) { mapRecord = null; maps = []; return; }
  if (news && !news.gap && news.changes?.length && !mapLost && mapRecord?.id === (looking || tableMap)
    && !news.changes.some((c) => MAP_NEWS.includes(c.kind))) return;
  try {
    await readMap();
    mapLost = false;
  } catch (err) {
    lost(err);
    mapLost = true;
    if (mapRecord?.id !== (looking || tableMap)) mapRecord = null;
  }
}

// A save applied to six is six changes in a second, and each is read. An
// answer that was asked for earlier and came back later is the older fight:
// the last read asked for is the one that is kept.
let fightReads = 0;

async function readFight() {
  const coming = session.isOpen() ? getRunner() : null;
  coming?.catch(() => {});       // it is only missed when there is a fight
  fightReads += 1;
  const mine = fightReads;
  try {
    const now = await session.sharedFight();
    const { adopt } = now ? await coming : runner || {};
    if (mine !== fightReads) return;
    record = now;
    // A cleared encounter comes back as null. Adopting an empty snapshot
    // rather than leaving the last one on screen is the honest answer: the
    // fight ended.
    adopt?.(record || { combatants: [], round: 0, turn: 0, started: false });
    staleSince = null;
  } catch {
    if (mine !== fightReads) return;
    // Not read is not ended. One dropped request used to make the whole
    // fight vanish from a phone; the last one stays, and says how old it is.
    staleSince = staleSince || new Date();
    askAgain();
  }
}

/* ---- the talk that is on ---- */

let talk = null;          // what the server sent of it, or null
let talkReads = 0;
let sceneside = null;     // its card, fetched for the first talk and not for every phone

async function readTalk() {
  talkReads += 1;
  const mine = talkReads;
  if (!session.isOpen() || session.isDm()) { talk = null; return; }
  try {
    // Two can be on for a moment: the one that opened first is the one.
    const now = (await db.list('scenes')).filter((s) => !s._error && s.state === 'live')
      .sort((a, b) => String(a.liveAt || '').localeCompare(String(b.liveAt || '')))[0] || null;
    if (now && !sceneside) {
      const card = await again(() => import('./sceneside.js'));
      await card.ready();
      sceneside = card;
    }
    if (mine !== talkReads) return;
    if (talk && !now) toast('The talk is over.');
    talk = now;
  } catch { /* the last one stays, as the fight does */ }
}

/** The card for the talk, or null. In a fight it is one line. */
export const talkPanel = (redraw) => (session.isOpen() && !session.isDm()
  ? sceneside?.scenePanel(talk, redraw, { fight: fightIsOn() }) || null : null);

/** On a phone: the talk with the whole screen, or null, and then the line that opens it. `how` is { back, asks }. */
export const talkScreen = (redraw, how) => (session.isOpen() && !session.isDm()
  ? sceneside?.talkFrame(talk, redraw, { ...how, fight: fightIsOn() }) || null : null);
export const talkDoor = (redraw) => (session.isOpen() && !session.isDm()
  ? sceneside?.talkDoor(talk, redraw, { fight: fightIsOn() }) || null : null);

async function readMap() {
  const id = looking || tableMap;
  const [rec, list] = await Promise.all([db.get('maps', id), listMaps(campaign)]);
  if (id !== (looking || tableMap)) return;      // somewhere else by now
  maps = list;
  // Hidden or removed while it was looked at.
  if (!rec && looking) { looking = null; await readMap(); return; }
  mapRecord = rec || null;
}

/** Look at another map. It moves nobody else, and the DM can still call back. */
export async function lookAt(id) {
  const was = looking;
  looking = id === tableMap ? null : id;
  try { await readMap(); } catch (err) { looking = was; throw err; }
}
export const liveMaps = () => maps;
export const tableMapId = () => tableMap;

export const liveCampaign = () => campaign;
export const liveMap = () => mapRecord;
/** The redacted encounter itself, for screens that need its combatants. */
export const liveRecord = () => record;
/**
 * The same with each hero as they are saved. A hit on a hero is saved in the
 * hero and does not send the fight again, so the fight itself is behind.
 */
export const fightAsItIs = () => (runner && record ? { ...record, combatants: (record.combatants || [])
  .map((c) => ({ ...c, ...runner.savedNumbers(c, getState().characters, sources()) })) } : record);
/** Is there a fight worth showing at all? */
export const fightIsOn = () => !!(record?.started
  || (record?.combatants || []).length);

/** Is the active combatant one of THIS seat's claimed characters? */
export function isMyTurn() {
  if (!record?.started || !Array.isArray(record.combatants)) return false;
  const current = record.combatants[record.turn || 0];
  const mine = session.ownedCharacterIds();
  return !!(current && mine && mine.has?.(current.characterId || current.id));
}

/**
 * The "your turn" banner, and the buzz that goes with it.
 *
 * The buzz fires on the TRANSITION into your turn, not on every redraw -
 * and `wasMyTurn` lives in this module rather than in each screen, so a
 * player with the sheet's rail open does not get buzzed twice for one turn
 * just because two panels drew it.
 */
export function turnBanner() {
  const mine = isMyTurn();
  if (mine && !wasMyTurn) {
    try { navigator.vibrate?.(160); } catch { /* not on this device */ }
    // The same edge, for ears and for laptops: a sting where sound is on,
    // and the tab title carries the cue until the next screen paints it.
    sfx.play('your-turn');
    try { document.title = '● Your turn · Toon Anvil'; } catch { /* fine */ }
  }
  wasMyTurn = mine;
  if (!mine) return null;
  return el('div', { class: 'your-turn', role: 'status' }, 'Your turn!');
}

/**
 * Does the table want this player's hands now: their turn, a save the DM
 * asked of them in the fight, or a check the DM asked for, fight or none? A
 * narrow screen puts that above the hero.
 */
export const fightWantsYou = () => isMyTurn() || fightside.isAsked(record) || checkside.wantsCheck();

/**
 * What the DM asks of this seat, for a screen with no rail: a check, fight or
 * none, and in a fight a save that is asked and that they are next. Empty
 * when nothing is asked.
 */
export function fightAsks(redraw) {
  if (!session.isOpen() || session.isDm()) return [];
  return [...checkside.checkPanels(redraw),
    ...(fightIsOn() ? [...fightside.savePanels(record, redraw), fightside.onDeck(record)] : [])].filter(Boolean);
}

export function fightPanel(redraw) {
  if (!runner) return el('div', { class: 'panel rivets' }, el('p', { class: 'muted' }, 'The fight is on its way.'));
  const panel = runner.runnerPanel({
    readOnly: true,
    characters: getState().characters || [],
    sources: sources(),
    mine: session.ownedCharacterIds(),
    redraw,
  });
  if (staleSince) {
    const at = staleSince.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    panel.prepend(el('p', { class: 'stale-note', role: 'status' },
      `Lost touch with the table at ${at}. This is the fight as it last stood.`));
  }
  return panel;
}

export function dicePanel() {
  return diceRail(getState().characters || []);
}

/** The day, the place and the sky, as { day, place, sky }, or null with no campaign. */
export function worldNow() {
  if (!campaign) return null;
  const region = currentRegion(campaign);
  const sky = region && weatherFor(dmTables, { seed: campaign.seed, day: campaign.day, region });
  return { day: `${dayWords(calendarOf(campaign), campaign.day)}${hourWords(campaign)}`, place: region?.name || campaign.name, terrain: region?.terrain, sky: sky?.summary?.toLowerCase() || '' };
}

/**
 * The day and the sky: in-world facts everyone at a real table feels, so
 * they are always shared. Computed client-side from the campaign's seed -
 * the same pure function the DM's Deck runs.
 */
export function worldStrip() {
  if (!campaign) return null;
  const region = currentRegion(campaign);
  const strip = el('div', { class: 'strip' });
  const factions = () => {
    for (const f of campaign.factions || []) {
      strip.append(el('span', {
        class: `chip ${standingTone(f.standing)}`,
        title: 'How they currently regard the party',
      }, `${f.name}: ${standingWords(f.standing)}`));
    }
  };
  if (!region) {
    // A campaign fresh off a book has a name and a day before it has any
    // region - the players should still see the world exists.
    strip.append(el('span', { class: 'grow' },
      `${dayWords(calendarOf(campaign), campaign.day)}${hourWords(campaign)} — ${campaign.name}`));
    factions();
    // It has clocks before it has regions too, and the pressure is world
    // state either way, so both branches show it.
    const early = clockStrip();
    if (early) strip.append(early);
    return strip;
  }
  const sky = weatherFor(dmTables,
    { seed: campaign.seed, day: campaign.day, region });
  strip.append(el('span', { class: 'grow' },
    `${dayWords(calendarOf(campaign), campaign.day)}${hourWords(campaign)} — ${region.name}`
    + (sky ? `: ${sky.summary.toLowerCase()}` : '')));
  if (sky?.event) {
    strip.append(el('span', { class: 'mono', style: 'font-size:11px' },
      sky.event));
  }
  factions();
  const clocks = clockStrip();
  if (clocks) strip.append(clocks);
  return strip;
}

/**
 * The pressure the DM has chosen to show. Read-only, and only ever the
 * public ones - the server stripped the rest before this client saw the
 * record, so there is nothing here to filter.
 */
export function clockStrip() {
  const shown = (campaign?.clocks || []).filter((c) => c.public);
  if (!shown.length) return null;
  const wrap = el('span', { class: 'clock-strip' });
  for (const c of shown) {
    wrap.append(el('span', { class: 'mono', style: 'font-size:11px' }, c.label));
    const segs = el('span', {
      class: 'clock-segs',
      'aria-label': `${c.label} — ${c.filled} of ${c.size} filled`,
    });
    for (let i = 0; i < c.size; i += 1) {
      segs.append(el('span', {
        class: `clock-seg${i < c.filled ? ' on' : ''}`, 'aria-hidden': 'true',
      }));
    }
    wrap.append(segs);
  }
  return wrap;
}

/**
 * The rail: the whole live table, folded, for the side of a sheet.
 *
 * Returns elements in the order of the document. `now`: for the Now screen,
 * where the place they are in stands open while nobody fights.
 */
export function railPanels(redraw, { act = null, now = false } = {}) {
  const out = [];
  // The table panels exist only when there is a table. Solo play still gets
  // the rail for its own roll history: that panel needs no server, and the
  // commonest way this app is used should not be the one that loses the
  // feature. A fold labelled "The fight" with nothing behind it, though, is
  // worse than no fold - hence the gate here rather than empty furniture.
  const atTable = session.isOpen() && !session.isDm();
  if (atTable) {
    const banner = turnBanner();
    if (banner) out.push(banner);
    // What the DM asks for comes before everything: the whole table is
    // waiting on it. A check, fight or none; a save; then, a turn early, that you are next.
    out.push(...fightAsks(redraw));
    // The act bar goes directly under the banner and ABOVE the initiative
    // order: the banner says it is your turn, so the next thing on the
    // screen should be how to take it. Not folded - a turn you have to open
    // a disclosure to take is the friction this was built to remove.
    if (act && isMyTurn() && fightIsOn()) {
      const left = fightside.leftPanel(record, redraw);
      if (left) out.push(left);
      const bar = act();
      if (bar) out.push(bar);
    }
    // Between turns: the one thing a player may want to do is react.
    if (fightIsOn()) out.push(...fightside.betweenTurns(record, redraw));
    const said = talkPanel(redraw);
    if (said) out.push(said);
    const world = worldStrip();
    if (world) out.push(fold('The world', world, now && !fightIsOn()));
    if (fightIsOn()) {
      out.push(fold('The fight', fightPanel(redraw), true));
      out.push(fold('Dice', dicePanel(), true));
      const done = doneStrip(record?.round || 0, record?.fightId);
      if (done) out.push(done);
    }
  }
  // Open when there is room. In a fight the rail already carries two open
  // folds and your card is on screen right now anyway; out of a fight the
  // rail is nearly empty and history is the thing you want, because "what
  // did I roll for that" gets asked about thirty seconds later - by which
  // time the card has gone.
  out.push(fold('Your rolls', myRollsPanel(), !(atTable && fightIsOn())));
  return out;
}

/**
 * This seat's own recent rolls, with what each total was made of.
 *
 * The dice rail beside it is the TABLE's rolls - everyone's, newest first,
 * totals only. This is yours, with the arithmetic, because the question it
 * answers is different: not "what did Kim get" but "wait, why was mine +7".
 *
 * It updates itself on a push rather than waiting for a redraw. A skill tap
 * does not redraw the sheet - nothing about the character changed - so a
 * panel that only repainted on draw() would show the roll before last.
 */
let offRoll = null;   // the one panel on the page has the one listener

function myRollsPanel() {
  const box = el('div', { class: 'panel rivets' });
  const list = el('div', {});
  box.append(list);

  const paint = () => {
    list.innerHTML = '';
    const rolls = rollHistory().slice(-8).reverse();
    if (!rolls.length) {
      list.append(el('p', { class: 'muted', style: 'font-size:13px;margin:0' },
        'Your rolls land here, with the sums.'));
      return;
    }
    for (const r of rolls) {
      const row = el('div', {
        class: `dice-row${r.crit ? ' crit' : ''}${r.fumble ? ' fumble' : ''}`,
      });
      row.append(el('span', { class: 'dice-who' }, r.label));
      row.append(el('span', { class: 'dice-label' },
        r.why || (r.mod ? sign(r.mod) : '')));
      row.append(el('span', { class: 'dice-total mono' }, String(r.total)));
      list.append(row);
    }
  };
  paint();

  // The panel this one replaces lets go now. Waiting for the next roll to
  // notice kept every sheet the page had ever drawn.
  offRoll?.();
  offRoll = onRoll(paint);
  return box;
}

/**
 * Who has said they are done, this round.
 *
 * The other half of End turn. A player cannot advance the shared encounter -
 * the server refuses it and that stays - so "I'm done" is an event, and this
 * is the thing that makes the event worth logging. Without a screen showing
 * it, End turn would be a button that writes to a file nobody opens.
 *
 * Scoped to the CURRENT round on purpose. The event log is append-only and
 * outlives the session, so an unscoped read would show everyone as done
 * from the moment round two began - the same trap that had the dice rail
 * showing last session's dice.
 *
 * Mounted by both sides: the player rail, and the DM's Stage. The round is
 * an ARGUMENT rather than read from this module's `record`, because only the
 * player side populates that - the DM's Stage holds the authoritative fight
 * in runner.js. A shared component reading one side's private state is a
 * component that silently shows nothing on the other.
 */
export function doneStrip(round = 0, fightId = null) {
  if (!round) return null;
  const strip = el('div', { class: 'strip', 'data-feed': 'done', 'data-round': round,
    'data-fight': fightId });
  strip.append(el('span', { class: 'mono', style: 'font-size:11px' },
    `Round ${round}`));
  const list = el('span', { class: 'grow' });
  strip.append(list);

  // The timestamp field is `ts` - the same one rollRows() parses. Reading
  // `at` here would silently disable the session scope and let a previous
  // session's "done" marks through, which is the exact bug this scoping is
  // here to avoid.
  const from = session.current()?.createdAt
    ? Date.parse(session.current().createdAt) : null;
  db.queryEvents({ type: 'turn_done', limit: 60 }).then((events) => {
    const seen = new Set();
    for (const e of events || []) {
      if (e.type !== 'turn_done') continue;
      if (from && Date.parse(e.ts) < from) continue;
      if ((e.payload?.round || 0) !== round) continue;
      // Round two of the last fight is not round two of this one.
      if (fightId && e.fightId !== fightId) continue;
      const who = e.payload?.who;
      if (who) seen.add(who);
    }
    if (!seen.size) {
      list.append(el('span', { class: 'muted', style: 'font-size:11px' },
        'Nobody has called their turn yet.'));
      return;
    }
    for (const who of seen) {
      list.append(el('span', { class: 'chip ok', title: 'Said they are done' },
        `${who} ✓`));
    }
  }).catch(() => { /* the strip simply stays empty */ });
  return strip;
}

/** A rail section that remembers nothing and folds away when ignored. */
function fold(label, body, open) {
  const box = el('details', {
    class: 'rail-fold', open: open || null, 'data-keep': `fold:${label}`,
    'data-opened': String(Boolean(open)),
  });
  box.append(el('summary', {}, label));
  box.append(body);
  return box;
}
