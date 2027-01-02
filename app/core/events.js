/**
 * The event log - the spine of the app.
 *
 * Every mode is a producer or a consumer of this one append-only stream.
 * Combat writes `crit` and `kill`; Shop writes `purchase`; RP writes
 * `promise_made`. The Chronicle is not a diary the player remembers to fill
 * in, it is a *view* over what the other modes already recorded.
 *
 * That inversion is what makes the DM export worth reading: because promises,
 * secrets and NPC meetings are typed events rather than free text, the export
 * can compute OPEN THREADS - the promise with no matching `promise_kept`, the
 * NPC met once and never revisited - which is exactly the hook list a DM wants.
 *
 * Events are immutable. Corrections are new events, never edits.
 */

import { aThing } from './crafting.js';
import { givenWords } from './given.js';
import { db, HAS_READERS, READERS_CHANGED, SUGGESTED } from './db.js';
import { standingWords } from './regard.js';
import { fromCopper } from './rules2024.js';
import { classNamed, getState, inWords, toast } from './store.js';
import { putBy } from './outbox.js';
import { ruleLine } from './tablerules.js';

/* ------------------------------------------------------------------ */
/* taxonomy                                                            */
/* ------------------------------------------------------------------ */

export const EVENT_TYPES = {
  // --- session / progression
  session_start:      { cat: 'session',     label: 'Session began' },
  session_end:        { cat: 'session',     label: 'Session ended' },
  session_answer:     { cat: 'session',     label: 'Said whether they come' },
  level_up:           { cat: 'progression', label: 'Levelled up' },
  // The DM's word that a hero has a deed (ui/deeds-desk.js).
  deed_awarded:       { cat: 'progression', label: 'Earned a deed', notable: true },
  feature_gained:     { cat: 'progression', label: 'Gained a feature' },
  rest_short:         { cat: 'progression', label: 'Short rest' },
  rest_long:          { cat: 'progression', label: 'Long rest' },
  inspiration_gained: { cat: 'progression', label: 'Gained Heroic Inspiration' },
  inspiration_spent:  { cat: 'progression', label: 'Spent Heroic Inspiration' },

  // --- combat
  encounter_start:    { cat: 'combat', label: 'Encounter began' },
  encounter_end:      { cat: 'combat', label: 'Encounter ended' },
  initiative:         { cat: 'combat', label: 'Rolled initiative' },
  // Deliberately NOT notable: twenty of these land per session, and the
  // Chronicle's job is the story, not the arithmetic. The dice rail is the
  // reader of this type.
  roll:               { cat: 'combat', label: 'Rolled the dice' },
  attack:             { cat: 'combat', label: 'Attacked' },
  attack_damage:      { cat: 'combat', label: 'Rolled damage' },
  hit_told:           { cat: 'combat', label: 'Hit or missed' },
  crit:               { cat: 'combat', label: 'Critical hit', notable: true },
  fumble:             { cat: 'combat', label: 'Natural 1' },
  damage_dealt:       { cat: 'combat', label: 'Dealt damage' },
  damage_taken:       { cat: 'combat', label: 'Took damage' },
  healed:             { cat: 'combat', label: 'Healed' },
  kill:               { cat: 'combat', label: 'Defeated a foe', notable: true },
  downed:             { cat: 'combat', label: 'Dropped to 0 HP', notable: true },
  death_save:         { cat: 'combat', label: 'Death saving throw', notable: true },
  spell_cast:         { cat: 'combat', label: 'Cast a spell' },
  // A slot into Sorcery Points or points into a slot: core/sorcery.js.
  magic_converted:    { cat: 'combat', label: 'Turned magic about' },
  resource_spent:     { cat: 'combat', label: 'Spent a resource' },
  condition_gained:   { cat: 'combat', label: 'Gained a condition' },
  condition_cleared:  { cat: 'combat', label: 'Lost a condition' },
  concentration_broken: { cat: 'combat', label: 'Concentration ended' },
  concentration_back: { cat: 'combat', label: 'Concentration held after all' },
  effect_given:       { cat: 'combat', label: 'Gave an effect' },
  effect_gained:      { cat: 'combat', label: 'Got an effect' },
  effect_ended:       { cat: 'combat', label: 'An effect ended' },
  effect_back:        { cat: 'combat', label: 'An effect held after all' },
  homebrew_trigger:   { cat: 'combat', label: 'Homebrew feature fired', notable: true },
  // A player saying "I'm done" out loud, in a form the DM's screen can see.
  // The server refuses player writes to the shared encounter and that is
  // deliberate, so this does NOT advance the turn - it tells the table.
  turn_done:          { cat: 'combat', label: 'Ended their turn' },
  // What a player says into the DM's fight, which a phone may not write: the
  // total of a save that was asked for, and "I react". The DM's screen takes
  // both in (takeWords in modes/dm/runner.js). Like turn_done they are not notable.
  save_rolled:        { cat: 'combat', label: 'Answered a save' },
  readied:            { cat: 'combat', label: 'Readied an action' },
  ready_goes:         { cat: 'combat', label: 'A readied action happens' },
  reaction_called:    { cat: 'combat', label: 'Called a reaction' },
  // Where a hero walks on the squares of the fight (core/grid.js). The DM's page moves them.
  stepped:            { cat: 'combat', label: 'Walked' },

  // --- shop / wealth
  purchase:           { cat: 'shop', label: 'Bought something' },
  sale:               { cat: 'shop', label: 'Sold something' },
  haggle:             { cat: 'shop', label: 'Haggled' },
  gold_change:        { cat: 'shop', label: 'Wealth changed' },
  // Both heroes get one, from whoever did the trade: tools/trading.py.
  traded:             { cat: 'shop', label: 'Traded' },
  item_gained:        { cat: 'shop', label: 'Gained an item' },
  item_known:         { cat: 'shop', label: 'Learned what a thing is' },
  item_lost:          { cat: 'shop', label: 'Lost an item' },
  attuned:            { cat: 'shop', label: 'Attuned to an item' },
  item_used:          { cat: 'shop', label: 'Used an item' },
  // Making a thing with a tool (core/crafting.js): paid for at the start, and
  // in the pack when its days are done.
  making_begun:       { cat: 'shop', label: 'Began making something' },
  making_done:        { cat: 'shop', label: 'Finished making something', notable: true },

  // --- roleplay  (the thread-bearing types)
  npc_met:            { cat: 'rp', label: 'Met someone', thread: 'npc', notable: true },
  npc_relationship:   { cat: 'rp', label: 'Relationship shifted', thread: 'npc' },
  dialogue_beat:      { cat: 'rp', label: 'Conversation' },
  choice_made:        { cat: 'rp', label: 'Made a choice', notable: true },
  promise_made:       { cat: 'rp', label: 'Made a promise', thread: 'open', notable: true },
  promise_kept:       { cat: 'rp', label: 'Kept a promise', thread: 'close', notable: true },
  promise_broken:     { cat: 'rp', label: 'Broke a promise', thread: 'close', notable: true },
  secret_learned:     { cat: 'rp', label: 'Learned a secret', thread: 'open', notable: true },
  secret_used:        { cat: 'rp', label: 'Used a secret', thread: 'close' },
  quest_step:         { cat: 'rp', label: 'Quest progressed', thread: 'open' },
  quest_complete:     { cat: 'rp', label: 'Quest completed', thread: 'close', notable: true },
  location_visited:   { cat: 'rp', label: 'Visited somewhere' },

  // --- manual
  journal:            { cat: 'journal', label: 'Journal entry' },
  // What a player suggests to the DM (core/suggestions.js), in no feed.
  suggestion:         { cat: 'journal', label: 'Suggested something to the DM' },
  // From one to one, or from the DM: core/words.js. The server gives it to nobody else.
  word:               { cat: 'journal', label: 'A word to somebody' },
  suggestion_answered: { cat: 'journal', label: 'The DM read a suggestion' },
  // Never handed to a screen: the store reads it and answers with the line.
  readers_changed:    { cat: 'journal', label: 'Changed who reads a line' },

  // --- the world (campaign state the DM drives from the Deck)
  day_advanced:       { cat: 'world', label: 'A day passed', notable: true },
  // Notable because the app only logs a clock STRIKING, never every
  // segment - the Chronicle wants the moment the ritual completes, not
  // the arithmetic that got there.
  clock_advanced:     { cat: 'world', label: 'A clock struck', notable: true },
  // What a striking clock did, or that it was taken back. The DM's alone, with
  // ids and no names: core/strikes.js.
  clock_effect:       { cat: 'world', label: 'A clock did its work' },
  faction_standing:   { cat: 'world', label: 'Faction standing shifted' },
  region_moved:       { cat: 'world', label: 'The party moved', notable: true },
  campaign_founded:   { cat: 'world', label: 'A campaign began', notable: true },
  section_filed:      { cat: 'world', label: 'Filed from a book' },
  price_changed:      { cat: 'world', label: 'Prices turned' },
  // The DM's alone, in no feed: that the game runs or stands, and a deed that was not given.
  play_marked:        { cat: 'world', label: 'The DM began or stopped running the game' },
  deed_passed:        { cat: 'world', label: 'A deed was not given' },
  // Written with the quest's id and never its name: see _quest_line in
  // tools/table.py, which gives the name to whoever may see the quest.
  quest_state:        { cat: 'world', label: 'A quest changed', notable: true },
  // `for` says who was told: 'party', or the heroes. See core/reveal.js.
  note_shown:         { cat: 'world', label: 'Told by the DM', notable: true },
  // A talk (core/scenes.js). Only the DM reads how a turn went, and only that a
  // talk is over goes to the others, by its title. A rumour is a loose end.
  social_turn:        { cat: 'world', label: 'A turn in a talk' },
  social_end:         { cat: 'world', label: 'A talk is over', notable: true },
  rumour_heard:       { cat: 'world', label: 'Word is going round', thread: 'open', notable: true },
  // The rules of the table (core/tablerules.js), with the rule's id and never its
  // name. A secret one writes no line. A count and a table's roll are the DM's alone.
  rule_changed:       { cat: 'world', label: 'A rule of the table changed', notable: true },
  rule_step:          { cat: 'world', label: 'A count moved' },
  rule_roll:          { cat: 'world', label: 'Rolled for a rule of the table' },
  // What a phone sends the DM in a talk, in no feed: it is asked for by its type.
  social_move:        { cat: 'social', label: 'Made a move in a talk' },
  // A check the DM asks the phones for (core/checks.js), in no feed: one line
  // for each hero asked, read by the DM and that hero's own player. They are
  // told by their labels alone: no DC and no total is in what is said of them.
  check_called:       { cat: 'social', label: 'The DM asked for a check' },
  check_answered:     { cat: 'social', label: 'Answered a check' },
  check_closed:       { cat: 'social', label: 'A check is over' },
};

export const CATEGORIES = {
  session: 'Session', progression: 'Progression', combat: 'Combat',
  shop: 'Wealth', rp: 'Roleplay', journal: 'Journal', world: 'The World',
};

/** Who may read a secret or a journal line, and how that is said. */
export const READERS = [['dm', 'You and the DM'], ['party', 'The whole party'], ['me', 'Only me']];
export const hasReaders = (ev) => HAS_READERS.includes(ev.type);

/* ------------------------------------------------------------------ */
/* writing                                                             */
/* ------------------------------------------------------------------ */

const subscribers = new Set();
let context = {
  characterId: null, campaignId: null, sessionId: null, fightId: null,
};

/**
 * Set the ambient character/campaign/session/fight stamped onto later events.
 * At an open table the server has the last word (stamp_events in table.py).
 */
export function setContext(patch) {
  context = { ...context, ...patch };
  return context;
}
export function getContext() { return { ...context }; }

/** On these lines a screen says which rules of the table it played by: whoseIsBehind() in core/ruledesk.js. */
export const RULE_STAMPED = ['roll', 'rest_short', 'rest_long', 'death_save'];
export const OF_A_RULE = ['rule_changed', 'rule_step', 'rule_roll'];

// Random, and not counted on from the last line: a player is sent the DM's lines
// with their ids, and a gap in the numbers is a line they may not know of.
// Digits: no letters that could spell something a test looks for.
const uid = () => `e-${[...crypto.getRandomValues(new Uint8Array(16))].map((b) => b % 10).join('')}`;

function makeEvent(type, payload, opts) {
  const unmet = [...(context.unmet?.() || []), ...(opts.unmet ? ['giver'] : [])];
  return {
    id: opts.id || uid(),
    ts: new Date().toISOString(),
    type,
    cat: EVENT_TYPES[type]?.cat || 'journal',
    // 2: written since events say where they belong. A 2 without a campaign
    // was played outside one; anything older simply did not record it.
    v: 2,
    characterId: opts.characterId === undefined ? context.characterId : opts.characterId,
    campaignId: opts.campaignId ?? context.campaignId,
    sessionId: opts.sessionId ?? context.sessionId,
    fightId: opts.fightId ?? context.fightId,
    actor: opts.actor || null,
    summary: opts.summary || describe(type, payload),
    tags: opts.tags || [],
    ...(opts.for ? { for: opts.for } : {}),
    // Who is lined up that no player has met. The server says if this line tells of one: stamp_events().
    // 'giver': who laid the effect is one of them, whether or not they are lined up still.
    ...(db.mode === 'server' && unmet.length ? { unmet } : {}),
    ...(context.rules && RULE_STAMPED.includes(type) ? { rules: context.rules } : {}),
    payload,
  };
}

/**
 * Change who reads a line already written. The words of a secret are repeated
 * by the line that used it, so those go along, in one request.
 */
export async function setReaders(line, to) {
  const lines = [line];
  if (line.type === 'secret_learned') {
    const key = line.payload?.threadKey || line.payload?.what;
    const used = await db.queryEvents({ type: 'secret_used', characterId: line.characterId, own: line.characterId });
    lines.push(...used.filter((e) => (e.payload?.threadKey || e.payload?.what) === key));
  }
  await db.appendEvents(lines.map((e) => makeEvent(READERS_CHANGED, { id: e.id, ts: e.ts, for: to },
    { characterId: e.characterId, campaignId: e.campaignId })));
}

/**
 * Append one event.
 *
 * @param {string} type  a key of EVENT_TYPES
 * @param {object} payload  type-specific detail
 * @param {object} [opts]  {summary, tags, characterId, campaignId, actor, for, id}.
 *   characterId null means nobody's; left out, it is the hero in hand.
 *   `for` says who reads it, on the few types that have readers (READERS).
 *   `unmet`: the effect it tells of was laid by a foe no player has met.
 */
const AIMED = ['attack', 'spell_cast'];
let aimFor = null;
let lastBlow = null;           // the last attack this page rolled in a fight: { id, who, fight, at }
const RIDES_MS = 90 * 1000;
/** Who says whom this player's next roll is for, in the fight with that id: modes/fight/stage.js. */
export function aimsWith(fn) { aimFor = fn; }

let seat = () => ({});
/** Who says which seat this is, { dm, table }: app.js. A line with `now` in its opts does not wait for a connection. */
export function seatWith(fn) { seat = fn; }

export async function log(type, payload = {}, opts = {}) {
  if (!EVENT_TYPES[type]) {
    console.warn(`[events] unknown type "${type}" - add it to EVENT_TYPES`);
  }
  const ev = makeEvent(type, payload, opts);
  // On the stage an attack says whom it is for, hit or miss: the foe the player tapped. `target` is another thing:
  // an attack that has one is settled, and the DM is not asked about it.
  const aim = AIMED.includes(type) && ev.fightId && ev.payload && !ev.payload.target ? aimFor?.(ev.fightId) : null;
  if (aim) ev.payload = { ...ev.payload, aim };
  // Extra dice "when you hit" say which attack they go with, so that the DM is asked once for both.
  if (ev.payload?.rider) {
    const { rider, ...rest } = ev.payload;
    const mine = lastBlow && ev.fightId && lastBlow.fight === ev.fightId && lastBlow.who === ev.characterId && Date.now() - lastBlow.at < RIDES_MS;
    ev.payload = { ...rest, ...(mine ? { rides: lastBlow.id } : {}) };
  }
  // Before it is saved: on a slow line the extra dice may be pressed while the attack is still on its way.
  if (type === 'attack' && ev.fightId && ev.characterId) lastBlow = { id: ev.id, who: ev.characterId, fight: ev.fightId, at: Date.now() };
  try { await db.appendEvents([ev]); } catch (err) {
    // No answer at all, and a line that can wait: it is kept here and goes by itself (outbox.js).
    if (db.mode !== 'server' || err.status || opts.now || !putBy(ev, seat())) throw err;
    toast('The table cannot be reached. This is kept on this device, and goes into the Story when it can.', 'warn');
  }
  for (const fn of subscribers) {
    try { fn(ev); } catch (err) { console.error('[events] subscriber threw', err); }
  }
  return ev;
}

/** For this device alone: the server wrote this line itself, as part of what was asked of it. */
export function heard(type, payload, opts) {
  const ev = makeEvent(type, payload, opts);
  for (const fn of subscribers) {
    try { fn(ev); } catch (err) { console.error('[events] subscriber threw', err); }
  }
}

/**
 * Append several events at once: all of them are kept, or none. `lines` are
 * [[type, payload, opts]], each as log() takes them. A call for a check is
 * written so (callLines() in core/checks.js): one line for each hero asked.
 */
export async function logAll(lines) {
  const made = linesOf(lines);
  if (!made.length) return made;
  await db.appendEvents(made);
  tellLines(made);
  return made;
}

/** Those lines made and not written, for an act of the server's that writes them; tellLines() is for when it has. */
export const linesOf = (lines) => lines.map(([type, payload = {}, opts = {}]) => {
  if (!EVENT_TYPES[type]) console.warn(`[events] unknown type "${type}" - add it to EVENT_TYPES`);
  return makeEvent(type, payload, opts);
});
export function tellLines(made) {
  for (const ev of made) {
    for (const fn of subscribers) {
      try { fn(ev); } catch (err) { console.error('[events] subscriber threw', err); }
    }
  }
}

/**
 * Write down what a save has already made true. The purse is lighter whether
 * or not the Story could be told, so a screen that stopped here would show the
 * old number and be pressed again. The person is told what is missing.
 */
export async function logAfter(type, payload, opts) {
  try { return await log(type, payload, opts); } catch (err) {
    toast(err.message, 'bad');
    return null;
  }
}

/** The names of what a hero can do now and could not before. */
export function newFeatures(was, now) {
  const had = (was?.features || []).map((f) => f.name);
  return (now?.features || []).map((f) => f.name).filter((name) => {
    const i = had.indexOf(name);
    if (i >= 0) had.splice(i, 1);
    return i < 0;
  });
}

/** Subscribe to newly logged events. Returns an unsubscribe function. */
export function subscribe(fn) {
  subscribers.add(fn);
  return () => subscribers.delete(fn);
}

const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

/** How a held spell ended, for the Story and the sheet alike. */
function endedWords({ spell = 'a spell', why, dc, roll, condition, to }) {
  const lost = `Lost Concentration on ${spell}`;
  return {
    save: `${lost}: ${roll === undefined ? 'failed a save of' : `rolled ${roll} against`} DC ${dc}`,
    down: `${lost} at 0 hit points`,
    condition: `${lost}: ${condition}`,
    dead: `${lost} by dying`,
    rest: `${spell} ran out during a rest`,
    time: `The time of ${spell} is over`,
    'let go': `Let go of ${spell}`,
    changed: `Stopped concentrating on ${spell}, now on ${to}`,
    cast: to === spell ? `The first ${spell} ended when it was cast again` : `Stopped concentrating on ${spell} to cast ${to}`,
  }[why] || lost;
}

/**
 * A casting. With no `spell` it is a slot somebody tapped away: "Cast
 * undefined" once reached the Chronicle verbatim.
 */
function castLine({ spell, level, ritual, minutes, used, without, feature, result }) {
  if (feature) return `Used ${spell || 'a feature'}${result ? `: ${result}` : ''}`;
  const said = (list, words) => (Array.isArray(list) && list.length ? list.map(words).join(' and ') : '');
  const gone = said(used, (u) => (u?.qty > 1 ? `${u.qty} x ${u.name}` : u?.name || 'a material'));
  const lacked = said(without, (what) => what);
  return `Cast ${spell || 'a spell'}${ritual ? ` as a Ritual${minutes ? `, ${plural(minutes, 'minute')}` : ''}` : level ? ` at level ${level}` : ''}`
    + `${gone ? `, using up ${gone}` : ''}${lacked ? `${gone ? ' and' : ''} without ${lacked}` : ''}`;
}

// The names of `deals` in data/social.json, by how much was agreed to.
const DEALS = ['A no that costs you', 'A no', 'A small thing', 'Yes, at a price', 'Yes', 'Yes, and more'];
const TURNS = { won5: 'a great success', won: 'it worked', lost: 'it did not work', lost5: 'it went badly wrong' };

/** One turn of a talk, for the DM. */
function turnLine({ n, back, approach, stance, result, dc, total }) {
  const which = `Talk${Number.isInteger(n) ? `, turn ${n}` : ''}`;
  if (back) return `${which}: taken back`;
  const said = [approach, stance].filter((x) => typeof x === 'string' && x).join(', ') || 'by hand';
  if (result === 'token') return `${which}: ${said}. It answered them, with no roll`;
  const rolled = Number.isFinite(total) && Number.isFinite(dc) ? `. ${total} against DC ${dc}` : '';
  return `${which}: ${said}${rolled}${TURNS[result] ? `, ${TURNS[result]}` : ''}`;
}

/** A short human sentence for an event, used when no summary is supplied. */
export function describe(type, p = {}) {
  switch (type) {
    case 'rule_changed': case 'rule_step': case 'rule_roll':
      return ruleLine(type, p, getState().tableRules, (getState().characters || []).find((c) => c.id === p.hero)?.name);
    case 'day_advanced':     return p.back ? `Back to day ${p.day}` : `Day ${p.day} dawns`;
    case 'faction_standing': return `${p.name || 'A faction'}: ${standingWords(p.value)}`;
    case 'region_moved':     return `The party crossed into ${p.regionName || 'a new region'}`;
    case 'campaign_founded': return `${p.name || 'A campaign'} begins${p.source ? `, from ${p.source}` : ''}`;
    case 'section_filed':    return `${p.title || 'A section'} filed as ${p.as}`;
    case 'note_shown':       return `From the DM: ${p.name || 'a note'}`;
    case 'social_end':       return `The talk is over: ${p.title}${DEALS[p.deal] ? `. ${DEALS[p.deal]}` : ''}`;
    case 'social_turn':      return turnLine(p);
    case 'rumour_heard':     return p.what || 'Word is going round';
    case 'price_changed':    return `${p.name || 'A region'}: prices x${p.value}`;
    case 'attack':      return `Attacked ${p.target || 'a target'}${p.hit === false ? ' and missed' : ''}`;
    case 'crit':        return `Critical hit on ${p.target || 'a target'}`;
    case 'fumble':      return `Rolled a natural 1${p.on ? ` on ${p.on}` : ''}`;
    case 'encounter_end': {
      const how = { won: 'won', lost: 'lost' }[p.outcome] || 'ended';
      return `Encounter ${how}${p.rounds ? ` after ${plural(p.rounds, 'round')}` : ''}`
        + (p.standing ? `, ${plural(p.standing, 'foe')} still standing` : '');
    }
    case 'kill':        return `Defeated ${p.target || 'a foe'}`;
    case 'attack_damage': return p.missed ? `${p.weapon || 'The attack'} missed` : `${p.damage} damage with ${p.weapon || 'an attack'}`;
    case 'hit_told':    return `${p.weapon || 'The attack'} ${p.hit ? 'hits' : 'misses'}${p.name ? ` ${p.name}` : ''}`;
    case 'damage_dealt':return `Dealt ${p.amount} ${p.damageType || ''} damage to ${p.target || 'a foe'}`.replace(/\s+/g, ' ');
    case 'damage_taken':return `Took ${p.amount} ${p.damageType || ''} damage${p.from ? ` from ${p.from}` : ''}`.replace(/\s+/g, ' ');
    case 'healed':      return `Healed ${p.amount}${p.from ? `, by ${p.from}` : ''}${p.with ? ` with ${p.with}` : ''}`;
    case 'spell_cast':  return castLine(p);
    case 'magic_converted': return p.from === 'slot'
      ? `Turned a level ${p.level}${p.pact ? ' pact' : ''} slot into ${plural(p.points, 'Sorcery Point')}`
      : `Made a level ${p.level} slot for ${plural(p.points, 'Sorcery Point')}`;
    case 'resource_spent': return `Spent ${p.amount} ${p.resource}`;
    case 'death_save':  return `Death save: ${p.result}`;
    case 'downed':      return 'Dropped to 0 hit points';
    case 'concentration_broken': return endedWords(p);
    case 'concentration_back': return `Still concentrating on ${p.spell || 'a spell'} after all`;
    case 'level_up':    return `Reached level ${p.level}${p.class ? ` (${classNamed(p.class)})` : ''}`;
    case 'purchase':    return `Bought ${p.item}${p.price ? ` for ${p.price}` : ''}`;
    case 'sale':        return `Sold ${p.item}${p.price ? ` for ${p.price}` : ''}`;
    case 'haggle':      return `Haggled with ${p.vendor || 'a merchant'}`;
    case 'npc_met':     return `Met ${p.name}${p.where ? ` in ${p.where}` : ''}`;
    case 'promise_made':return `Promised ${p.to || 'someone'}: ${p.what}`;
    case 'promise_kept':return `Kept a promise to ${p.to || 'someone'}`;
    case 'promise_broken': return `Broke a promise to ${p.to || 'someone'}`;
    case 'secret_learned': return `Learned: ${p.what}`;
    case 'choice_made': return p.what || 'Made a choice';
    case 'location_visited': return `Visited ${p.name}`;
    case 'quest_step':  return `${p.quest || 'A quest'}: ${p.step || 'a step further'}`;
    case 'deed_awarded': return `Earned a deed: ${p.title || 'one with no name'}`;
    case 'quest_complete': return `Finished: ${p.quest || 'a quest'}${p.how ? ` - ${p.how}` : ''}`;
    case 'quest_state': return { rumour: 'A quest is a rumour', open: 'A quest is open', done: 'A quest is done',
      failed: 'A quest has failed' }[p.state] || 'A quest changed';
    case 'feature_gained': return `Gained ${(p.features || []).join(', ') || 'a feature'}`;
    case 'traded': {
      const [gave, got, who] = [inWords(p.gave || []), inWords(p.got || []), p.with || 'somebody'];
      if (p.back) return `Trade with ${who} taken back: ${[got && `got ${got}`, gave && `gave ${gave}`].filter(Boolean).join(', ')}`;
      if (gave && got) return `Traded ${gave} to ${who} for ${got}`;
      return gave ? `Gave ${gave} to ${who}` : `Got ${got} from ${who}`;
    }
    case 'word':        return p.closed ? 'A word between two players, for them alone' : `${p.to === 'dm' ? 'To the DM: ' : ''}${p.text || ''}`;
    case 'item_gained': return `Gained ${(p.items || []).join(', ') || 'an item'}`;
    case 'item_known':  return `${p.was || 'Something'} is ${p.item || 'a thing with a name now'}`;
    case 'item_lost':   return `Lost ${p.item || 'an item'}`;
    case 'attuned':     return `Attuned to ${p.item || 'an item'}`;
    case 'item_used':   return `Used ${p.item || 'an item'}${p.usedUp ? ', and it is gone'
      : Number.isFinite(p.charges) ? `, ${p.charges} charge${p.charges === 1 ? '' : 's'}` : ''}`;
    case 'gold_change': return `${p.delta < 0 ? 'Lost' : 'Gained'} ${Math.abs(p.delta || 0) / 100} GP`;
    case 'homebrew_trigger': return `${p.feature} triggered${p.result ? ` - ${p.result}` : ''}`;
    case 'turn_done':   return `${p.who || 'Someone'} is done${p.round ? ` (round ${p.round})` : ''}`;
    case 'save_rolled': return `${p.who || 'Someone'} rolled ${p.total} on a save${p.by === 'hand' ? ', with real dice' : ''}`;
    case 'readied': return `Ready: when ${p.when}, ${p.what}`;
    case 'ready_goes': return `${p.who || 'Someone'}'s readied action happens: ${p.what}`;
    case 'stepped': return `${p.who || 'Someone'} walked${Number.isFinite(p.feet) ? ` ${p.feet} feet` : ''}`;
    case 'reaction_called': return `${p.who || 'Someone'} called a reaction${p.what ? `: ${p.what}` : ''}`;
    case 'rest_short':  return 'Took a short rest';
    // The DM's hand: a hero who gets or spends it by themselves has the label.
    case 'inspiration_gained': return p.by === 'dm' ? 'Got Heroic Inspiration from the DM' : EVENT_TYPES[type].label;
    case 'inspiration_spent':  return p.by === 'dm' ? 'The DM took Heroic Inspiration back' : EVENT_TYPES[type].label;
    case 'effect_given':  return `Gave ${p.name} to ${inWords(p.to || [])}`;
    case 'effect_gained': return p.from ? givenWords({ name: p.name, from: { name: p.from } }) : `${p.name}`;
    case 'effect_ended':  return `${p.name} ${{ concentration: `ended: ${p.from || 'the giver'} stopped concentrating`,
      hand: 'was taken off', used: 'was used', day: 'ran out with the day', rest: 'ran out during a rest' }[p.why] || 'has ended'}`;
    case 'effect_back':   return `${p.name} is still there`;
    case 'rest_long':   return 'Took a long rest';
    case 'journal':     return p.text ? String(p.text).slice(0, 120) : 'Journal entry';
    case 'making_begun': {
      // A Candle costs 1 CP: half of that, rounded down, is no price to name.
      const facts = [p.priceCp > 0 && fromCopper(p.priceCp), Number.isFinite(p.days) && plural(p.days, 'day')].filter(Boolean).join(', ');
      return `Began making ${aThing(p.name || 'thing')}${facts && `: ${facts}`}`;
    }
    case 'making_done':  return `Finished ${aThing(p.name || 'thing')}`;
    default:            return EVENT_TYPES[type]?.label || type;
  }
}

/* ------------------------------------------------------------------ */
/* reading                                                             */
/* ------------------------------------------------------------------ */

/**
 * Every event there is, for a screen that totals them.
 *
 * Kept between calls and topped up with only what is new, so the DM's Story
 * can count a two-year campaign exactly and still redraw on every roll. The
 * store says when to start over: another seat, or another log.
 *
 * `own` is the hero in hand, on a player's screen: with no table open the
 * store cannot know whose lines marked "only me" to hand over. A DM's screen
 * never says it, and so never has them.
 */
export const wholeLog = ({ own = null } = {}) => readBook('', own);

/** The newest lines of the same, for a screen that has nothing to show yet. Null when all of it was read before. */
export const newestLines = async (n, { own = null } = {}) => (books.get(`|${own || ''}`)?.read ? null
  : (await db.queryEvents({ limit: n, ...(own ? { own } : {}) })).map(worded));

/**
 * How many lines the last whole read left out because only their writer may
 * read them. A campaign's, or everybody's when none is given.
 */
export function heldBack(campaignId = null) {
  const held = books.get('|')?.held || {};
  return campaignId ? held[campaignId] || 0 : Object.values(held).reduce((a, b) => a + b, 0);
}

/**
 * The same, for a screen that needs only some types. A phone in the Market
 * should not carry two years of dice to count a shelf. Once some screen has
 * read the whole log, this is chosen from that and there is one copy.
 */
export async function logOf(types, { own = null } = {}) {
  // What is said to the DM beside the Story is not in the whole log: it is asked for by its type.
  if (books.get(`|${own || ''}`)?.read && !types.some((t) => SUGGESTED.includes(t))) {
    return (await wholeLog({ own })).filter((e) => types.includes(e.type));
  }
  return readBook(types.join(','), own);
}

/** A player is sent a rule's line without words, for its name is only theirs who have the rule. */
const worded = (ev) => (OF_A_RULE.includes(ev.type) && !ev.summary ? { ...ev, summary: describe(ev.type, ev.payload) } : ev);

const books = new Map();   // '<types>|<own>'; no types is the whole log

/**
 * The first reading of a book goes through the whole log. A desk opens half a dozen of them
 * in one moment, and each went through it again. So those that are asked for together are
 * read together, and every book takes its own types out of it.
 */
let together = null;
function firstRead(types, own) {
  if (!together || together.own !== own) {
    const mine = { own, types: new Set() };
    mine.got = new Promise((done) => { setTimeout(done, 20); }).then(() => {
      if (together === mine) together = null;
      return db.eventsAfter('', { type: [...mine.types], own });
    });
    together = mine;
  }
  types.forEach((t) => together.types.add(t));
  return together.got.then((got) => ({ ...got, events: got.events.filter((e) => types.includes(e.type)).map((e) => ({ ...e })) }));
}

function readBook(name, own) {
  const id = `${name}|${own || ''}`;
  if (!books.has(id)) books.set(id, { events: [], cursor: '', held: {}, reading: null, read: false });
  const book = books.get(id);
  // One read at a time: two in flight would both append the same lines.
  book.reading = (book.reading || Promise.resolve()).catch(() => {}).then(async () => {
    const got = name && !book.cursor ? await firstRead(name.split(','), own)
      : await db.eventsAfter(book.cursor, { ...(name ? { type: name.split(',') } : {}), own });
    if (got.reset) { book.events = []; book.held = {}; }
    for (const ev of got.events) book.events.push(worded(ev));
    for (const [c, n] of Object.entries(got.held || {})) book.held[c] = (book.held[c] || 0) + n;
    book.cursor = got.cursor;
    book.read = true;
    // One copy: the parts are chosen from the whole, and another hero's is done with.
    for (const other of books.keys()) {
      const [types, whose] = other.split('|');
      if ((!name && types && whose === (own || '')) || (own && whose && whose !== own)) books.delete(other);
    }
    return [...book.events];
  });
  return book.reading;
}

/** Events that match, oldest first. All of them unless `limit` says fewer. */
export async function query(filter = {}) {
  const events = (await db.queryEvents(filter)).map(worded);
  let out = events;
  if (filter.type) {
    const types = Array.isArray(filter.type) ? filter.type : [filter.type];
    out = out.filter((e) => types.includes(e.type));
  }
  if (filter.cat) {
    const cats = Array.isArray(filter.cat) ? filter.cat : [filter.cat];
    out = out.filter((e) => cats.includes(e.cat));
  }
  if (filter.sessionId) out = out.filter((e) => e.sessionId === filter.sessionId);
  if (filter.since) out = out.filter((e) => e.ts >= filter.since);
  if (filter.notableOnly) out = out.filter((e) => EVENT_TYPES[e.type]?.notable);
  return out;
}

/** Group a flat event list into sessions, newest last. */
export function bySession(events) {
  const sessions = new Map();
  for (const ev of events) {
    const key = ev.sessionId || 'unsessioned';
    if (!sessions.has(key)) sessions.set(key, { id: key, events: [], start: ev.ts });
    const s = sessions.get(key);
    s.events.push(ev);
    s.end = ev.ts;
  }
  return [...sessions.values()];
}

/* ------------------------------------------------------------------ */
/* open threads - the reason the log is typed                          */
/* ------------------------------------------------------------------ */

/**
 * Derive unresolved narrative hooks from the stream.
 *
 * A thread is opened by an event (a promise, a secret) and closed by a later
 * one that references the same `threadKey`. Whatever is still open is what the
 * DM can pull on. NPCs are threaded separately: someone met once and never
 * mentioned again is a dangling introduction.
 *
 * `quests` are the DM's quest pages, as this reader has them. A thread that is
 * one of them is not a second thing to finish: it is said once, by the name of
 * the quest, and is over when the quest is, or the step it stands for. `all`
 * adds the quests nobody has written about, for the DM.
 */
export function openThreads(events, quests = [], { all = false } = {}) {
  const opened = new Map();
  const closed = new Set();
  const npcs = new Map();

  for (const ev of events) {
    const meta = EVENT_TYPES[ev.type];
    const key = ev.payload?.threadKey
      || ev.payload?.what
      || ev.payload?.name
      || ev.id;

    if (meta?.thread === 'open') {
      if (!opened.has(key)) opened.set(key, { key, event: ev, count: 0 });
      opened.get(key).count += 1;
      // A quest is as far along as its last step.
      if (ev.type === 'quest_step') opened.get(key).event = ev;
    } else if (meta?.thread === 'close') {
      closed.add(key);
      if (ev.payload?.threadKey) closed.add(ev.payload.threadKey);
    }

    if (ev.type === 'npc_met' || ev.type === 'npc_relationship'
        || ev.type === 'dialogue_beat') {
      const name = ev.payload?.name || ev.payload?.npc;
      if (name) {
        if (!npcs.has(name)) {
          npcs.set(name, { name, first: ev.ts, last: ev.ts, mentions: 0, where: ev.payload?.where });
        }
        const n = npcs.get(name);
        n.mentions += 1;
        n.last = ev.ts;
      }
    }
  }

  const threads = [...opened.values()]
    .filter((t) => !closed.has(t.key))
    .map((t) => ({
      kind: { secret_learned: 'secret', quest_step: 'quest', rumour_heard: 'rumour' }[t.event.type] || 'promise',
      key: t.key,
      summary: typeof t.event.summary === 'string' ? t.event.summary : '',
      since: t.event.ts,
      for: t.event.for,
      payload: t.event.payload,
      characterId: t.event.characterId,
    }));
  const mine = questOfThread(quests);
  const said = new Set();
  const once = threads.flatMap((t) => {
    const { quest, over } = mine(t.key) || {};
    if (!quest) return [t];
    if (all || over || said.has(quest.id)) return [];
    said.add(quest.id);
    return [{ ...t, ...asThread(quest), key: t.key, since: t.since, payload: { ...t.payload, quest: quest.name } }];
  });
  if (all) once.push(...quests.filter((q) => !questIsOver(q)).map(asThread));

  const dangling = [...npcs.values()]
    .filter((n) => n.mentions === 1)
    .map((n) => ({
      kind: 'npc',
      key: n.name,
      summary: `${n.name} was met once and hasn't come up since`,
      since: n.first,
      payload: n,
    }));

  // Sort defensively. `since` comes from an event's timestamp, and the event
  // log is JSON Lines on disk that a person can edit, hand-merge or carry over
  // from an older schema. One row without a ts must not take the whole
  // Chronicle tab down with a TypeError - an undated thread sorts first and
  // stays visible, which is far better than showing nothing at all.
  return [...once, ...dangling]
    .sort((a, b) => String(a.since || '').localeCompare(String(b.since || '')));
}

export const questIsOver = (q) => q.state === 'done' || q.state === 'failed';
const stepsIn = (q) => (Array.isArray(q.steps) ? q.steps : []).filter((s) => s && typeof s === 'object');

/** The key a player's own quest line has: see quest_step in modes/rp/rp.js. */
export const questKey = (name) => `quest:${String(name || '').trim().toLowerCase()}`;

/**
 * Asks which quest a thread is: { quest, step, over }, or null. One the player
 * called by the quest's own name is that quest, adopted or not. A quest whose
 * state the reader is not told is nobody's thread.
 */
export function questOfThread(quests) {
  const found = new Map();
  for (const quest of quests) {
    if (!quest.state) continue;
    const over = questIsOver(quest);
    found.set(questKey(quest.name), { quest, over });
    for (const t of Array.isArray(quest.threads) ? quest.threads : []) {
      const step = t?.stepId ? stepsIn(quest).find((s) => s.id === t.stepId) : null;
      if (t?.key) found.set(t.key, { quest, step, over: over || Boolean(step?.done) });
    }
  }
  return (key) => found.get(key) || null;
}

function asThread(quest) {
  const next = stepsIn(quest).find((s) => !s.done && s.text);
  return { kind: 'quest', key: quest.id, questId: quest.id, for: undefined, since: quest.createdAt,
    summary: `${quest.name || 'A quest'}${next ? `: ${next.text}` : ''}`,
    payload: { quest: quest.name, ...(next ? { step: next.text } : {}) } };
}

/** Written before events recorded their campaign, so nobody can say whose. */
export const isUntracked = (ev) => !ev.campaignId && !(ev.v >= 2);

/**
 * One campaign's part of the log: its own events, and the untracked ones,
 * which may be its own. What belongs elsewhere is only counted.
 */
export function forCampaign(events, campaignId) {
  const mine = [];
  let untracked = 0;
  for (const ev of events) {
    const old = isUntracked(ev);
    if (old) untracked += 1;
    if (old || ev.campaignId === campaignId) mine.push(ev);
  }
  return { events: mine, untracked, elsewhere: events.length - mine.length };
}

/**
 * Damage, with a blow counted once. At a table the same one is written twice:
 * by the player who rolled it (or took it off their own sheet) and by the DM
 * pressing Hit on the Stage. Where the Stage kept a fight's score, that is
 * the score; `whose` says how finely the two are matched up.
 */
function damage(events, type, whose) {
  const books = new Map();
  let total = 0;
  for (const e of events) {
    if (e.type !== type) continue;
    const n = Number(e.payload?.amount) || 0;
    if (!e.fightId) { total += n; continue; }
    const key = `${e.fightId}|${whose(e)}`;
    if (!books.has(key)) books.set(key, { stage: null, sheet: 0 });
    const b = books.get(key);
    if (e.payload.via === 'stage') b.stage = (b.stage || 0) + n; else b.sheet += n;
  }
  for (const b of books.values()) total += b.stage ?? b.sheet;
  return total;
}

/** Did somebody play here? What the DM writes about the world is no evening, nor is a move of a talk. */
/** What the DM's own screens write down for themselves. No Story shows it. */
export const isAside = (e) => e.type === 'play_marked' || e.type === 'deed_passed';
export const isPlay = (e) => e.cat !== 'world' && e.cat !== 'social' && e.type !== 'session_end';
/** Steps of a talk. They are read there, and are no moment of a campaign. */
const UNCOUNTED = ['social_turn', 'social_move', 'check_called', 'check_answered', 'check_closed'];

/**
 * Nights played: every session with more in it than the DM preparing, plus
 * the starts marked before sessions had an id. Numbered in the order they
 * began: { count, of: Map(sessionId -> number) }.
 */
export function numberSessions(events) {
  const of = new Map();
  let count = 0;
  for (const e of events) {
    if (e.sessionId) {
      if (isPlay(e) && !of.has(e.sessionId)) of.set(e.sessionId, count += 1);
    } else if (e.type === 'session_start') count += 1;
  }
  return { count, of };
}

/** Headline counts for a set of events - used by the Chronicle and the export. */
export function summarise(whole) {
  const events = whole.filter((e) => !UNCOUNTED.includes(e.type));
  const byType = {};
  for (const ev of events) byType[ev.type] = (byType[ev.type] || 0) + 1;

  const damageDealt = damage(events, 'damage_dealt', () => '');
  const damageTaken = damage(events, 'damage_taken', (e) => e.characterId || '');
  const spent = events
    .filter((e) => e.type === 'purchase')
    .reduce((n, e) => n + (Number(e.payload?.priceCp) || 0), 0);

  return {
    total: events.length,
    byType,
    sessions: numberSessions(events).count,
    fights: byType.encounter_end || 0,
    kills: byType.kill || 0,
    crits: byType.crit || 0,
    spellsCast: events.filter((e) => e.type === 'spell_cast' && !e.payload?.feature).length,
    damageDealt,
    damageTaken,
    copperSpent: spent,
    npcsMet: new Set(
      events.filter((e) => e.type === 'npc_met').map((e) => e.payload?.name)
    ).size,
    first: events[0]?.ts || null,
    last: events[events.length - 1]?.ts || null,
  };
}
