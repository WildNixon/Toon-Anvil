/**
 * THE DM'S SIDE OF THE RULES OF THE TABLE: changing one, seeing first what that
 * would move, taking it back, sets, and rules in a file. What a rule is and how
 * it stands is in tablerules.js. Only the DM's screens load this file.
 *
 * A DESK is what is on the DM's screen: { campaign, book, dm, counts, rules }.
 * `rules` is joinRules() with the secret ones in it. Every change takes a desk
 * and gives back a new one, read from what was saved.
 *
 * `dm` is the record `rules-dm` with the campaign's id, which no player is sent
 * or told of:
 *
 *   hidden   { set, own }     secret rules, whole. They win over the campaign
 *   counts   { id: { table, heroes } }   of secret trackers
 *   wait     { id: { fightId, to } }     changes that wait for a fight to end, only the parts that change
 *   sets     [{ id, name, set }]         the DM's own
 *   log      [{ id, at, day, who, round, fightId, name, outside,
 *              undone, undoes: id, waits: what it threw out of `wait`,
 *              moves: [{ id, name, secret, from, to, bare }] }], the newest first.
 *              `bare`: nothing was laid down of this rule before, and Undo leaves nothing.
 *              A rule the DM made, changed or removed has no moves, and
 *              `own`: { id, secret, was, now }, each { record, state, count } or null
 *   books    { key: { did, rule, book, title, page } }   what the DM said of a
 *            rule that a book of theirs brings: core/bookrules.js
 *   left     what the campaign's `set` was after the last change made here. When
 *            it is something else, a copy was put back: noticeOutside()
 *
 * A MOVE is { id, to } with `to` a part of { on, settings, only, not }.
 */

import { activeCampaign, changeCampaign, countsRecord, heardCounts, heardOwnRules } from './campaign.js';
import { changeRecord, dataFile, db } from './db.js';
import { derive } from './derive.js';
import { logAfter, logAll, RULE_STAMPED } from './events.js';
import * as session from './session.js';
import { getState, isObject, setState, toast } from './store.js';
import { bounded, changesAScore, isOwn, joinRules, mayBeSecret, ruleLine, RULE_FILE, valueSays, wordsMost } from './tablerules.js';
import { hasMark, heights, markOne, moveIn, standOf, topOf } from './trackers.js';

const LOG_MOST = 200;
const list = (x) => (Array.isArray(x) ? x : []);
const dict = (x) => (isObject(x) ? x : {});
const same = (a, b) => JSON.stringify(sorted(a)) === JSON.stringify(sorted(b));
/** The same thing with its keys in order: a server and a browser may keep them in different ones. */
function sorted(x) {
  if (Array.isArray(x)) return x.map(sorted);
  return isObject(x) ? Object.fromEntries(Object.keys(x).sort().map((k) => [k, sorted(x[k])])) : x;
}
const letters = (n) => [...crypto.getRandomValues(new Uint8Array(n))].map((b) => (b % 36).toString(36)).join('');
/** Never made out of the name: an id travels where a name may not. */
export const newOwnId = () => `own-${letters(10)}`;

/* ------------------------------------------------------------------ */
/* the desk                                                            */
/* ------------------------------------------------------------------ */

const deskOf = (campaign, book, dm, counts, kept = null) => ({ campaign, book, dm, counts, kept,
  rules: joinRules(book, campaign.tableRules, { dm: dm || {}, kept }) });

/**
 * Trading and giving are kept with the table and haggling with each shop. This
 * is how they stand, for joinRules(). With no table open the first two say so.
 */
export function keptElsewhere(shops = []) {
  const [open, trading] = [session.isOpen(), session.trading()];
  const mayHaggle = shops.filter((s) => s.haggle?.on !== false).length;
  const alone = open ? null : 'No table is open. This is set at a table.';
  return {
    giving: { on: open ? session.givingOpen() : true, says: alone },
    trading: { on: trading !== 'off', settings: { how: open ? trading : 'approve' }, says: alone },
    haggling: { on: !shops.length || mayHaggle > 0,
      says: shops.length ? `Players may haggle in ${mayHaggle} of ${shops.length} shops. Each shop has its own switch.` : 'There is no shop yet.' },
  };
}

/** Everything the page needs, read together, or null with no campaign. Throws what cannot be read. */
export async function readDesk(campaign = null) {
  const c = campaign || await activeCampaign();
  if (!c) return null;
  const [book, dm, counts, shops] = await Promise.all([dataFile(RULE_FILE), db.get('rules-dm', c.id), db.get('rule-counts', c.id),
    db.list('shops').catch(() => [])]);
  return deskOf(c, book, dm || null, counts || null, keptElsewhere(shops.filter((s) => s.campaignId === c.id)));
}

const again = (desk, more) => deskOf(...['campaign', 'book', 'dm', 'counts', 'kept'].map((k) => (k in more ? more[k] : desk[k])));

async function changeDm(desk, change) {
  const { id } = desk.campaign;
  const base = desk.dm || (await db.add('rules-dm', { id })).record;
  const dm = await changeRecord('rules-dm', base, change);
  await heardOwnRules(dm);
  return again(desk, { dm });
}

/** The campaign's part of the rules, there to be written in. */
function laidIn(c) {
  c.tableRules = { v: 1, ...dict(c.tableRules) };
  c.tableRules.set = dict(c.tableRules.set);
  c.tableRules.own = list(c.tableRules.own);
  return c.tableRules;
}

/* ------------------------------------------------------------------ */
/* before the press                                                    */
/* ------------------------------------------------------------------ */

/** How the rule stands, whole, after a move: every setting written out, and nothing out of bounds. */
export function stateAfter(rule, to = {}) {
  const settings = {};
  for (const s of rule.settings) {
    const v = s.press ? bounded(s, dict(to.settings)[s.key]) : undefined;
    settings[s.key] = v === undefined ? s.now : v;
  }
  const who = (k) => (k in to ? (to[k] === null ? null : [...new Set(list(to[k]).filter((h) => typeof h === 'string'))]) : rule.state[k]);
  const [only, not] = [who('only'), who('not') || []];
  return { on: rule.mayTurn && typeof to.on === 'boolean' ? to.on : rule.state.on,
    ...(rule.settings.length ? { settings } : {}), ...(only ? { only } : {}), ...(not.length ? { not } : {}) };
}

const asIs = (rule) => stateAfter(rule);

/** The move that puts a rule back to the book. */
export const toBook = (rule) => ({ id: rule.id, to: { ...(rule.own ? { on: false } : { on: rule.book?.on === true }),
  settings: Object.fromEntries(rule.settings.map((s) => [s.key, s.book])) } });

/** Only the moves that change something, each with the whole state before and after. */
function realMoves(rules, moves) {
  return moves.flatMap(({ id, to }) => {
    const rule = rules.get(id);
    if (!rule?.mayPress) return [];
    const [from, then] = [asIs(rule), stateAfter(rule, to)];
    // Offered, and answered with "leave it as it is": that is an answer, and it is kept.
    return same(from, then) && !rule.offer ? [] : [{ id, name: rule.name, secret: Boolean(rule.secret), from, to: then, ...(rule.offer ? { bare: true } : {}) }];
  });
}

/** The rules as they would stand after these moves. Nothing is saved. For whatMoves() and for the page. */
export function trial(desk, moves) {
  const [campaign, dm] = [structuredClone(desk.campaign), structuredClone(desk.dm || {})];
  for (const m of realMoves(desk.rules, moves)) put(m.secret ? hiddenIn(dm) : laidIn(campaign), m.id, m.to);
  return joinRules(desk.book, campaign.tableRules, { dm, kept: desk.kept });
}
const put = (place, id, state) => { place.set[id] = state; };
const layDown = (place, m) => { if (m.gone) delete place.set[m.id]; else put(place, m.id, m.to); };
function hiddenIn(dm) {
  dm.hidden = dict(dm.hidden);
  dm.hidden.set = dict(dm.hidden.set);
  dm.hidden.own = list(dm.hidden.own);
  return dm.hidden;
}

/** What stands in the way: { clash: [rules that are on and cannot be beside it], needs: [rules it needs that are off] }. */
export function standsInTheWay(rules, id) {
  const rule = rules.get(id);
  const named = (key) => list(rule?.[key]).map((x) => rules.get(x)).filter(Boolean);
  const against = rules.list.filter((r) => list(r.conflicts).includes(id));
  return { clash: [...new Set([...named('conflicts'), ...against])].filter((r) => r.state.on && r.id !== id),
    needs: named('needs').filter((r) => !r.state.on) };
}

export { heroesHere } from './session.js';

// Not a number of its own: the features and the pack are where the numbers come from, and are not compared.
const NOT_LEAVES = new Set(['id', 'key', 'back', 'says', 'use', 'wear', 'name', 'features', 'inventory', 'itemEffects', 'unmappedFeatures', 'text', 'effects', '_from', 'options',
  // Why a number is what it is. The number itself is compared.
  'castGear', 'languages', 'slowed', 'tilt', 'initiativeTilt', 'acOptions', 'acSource', 'parts', 'bonusFrom', 'extraToHit']);
const NAMES = { ac: 'Armor Class', 'hp.max': 'Most hit points', initiative: 'Initiative', attunementLimit: 'Items they may attune to',
  passivePerception: 'Passive Perception', capacity: 'The most they can carry', d20Penalty: 'Every d20 test', attacksPerAction: 'Attacks in an action',
  'speeds.walk': 'Speed', 'speeds.fly': 'Flying Speed', 'speeds.swim': 'Swimming Speed', 'speeds.climb': 'Climbing Speed',
  'speeds.burrow': 'Burrowing Speed', proficiencyBonus: 'Proficiency bonus', encumbrance: 'The load', initiativeAdvantage: 'Initiative: Advantage',
  initiativeDisadvantage: 'Initiative: Disadvantage', 'spellcasting.attackBonus': 'Spell attacks', 'spellcasting.saveDc': 'Spell save DC' };
const ABILITY = { str: 'Strength', dex: 'Dexterity', con: 'Constitution', int: 'Intelligence', wis: 'Wisdom', cha: 'Charisma' };
const FIELD = { mod: '', bonus: 'bonus', advantage: 'Advantage', disadvantage: 'Disadvantage', attackBonus: 'to hit', damageBonus: 'damage',
  damage: 'damage dice', saveDc: 'save DC', max: 'the most', current: 'left', dice: 'dice', fails: 'fails by itself' };
const UNIT = /^speeds\./;

const inPlain = (word) => word.replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase();

/** "saves.wis.mod" in words. What has none keeps the path, with its dots as spaces and no field name as the code has it. */
export function leafSays(path, names = {}) {
  if (NAMES[path]) return NAMES[path];
  const [group, key, ...rest] = path.split('.');
  const what = rest.map((r) => FIELD[r] ?? (/^\d+$/.test(r) ? '' : inPlain(r))).filter(Boolean).join(' ');
  const said = (head) => (what ? `${head}: ${what}` : head);
  if (group === 'saveDcs' && rest[0] === 'attackBonus' && names[`${group}.${key}`]) return `${names[`${group}.${key}`]} spell attacks`;
  if (group === 'saves' && ABILITY[key]) return said(`${ABILITY[key]} saves`);
  if (group === 'checks' && ABILITY[key]) return said(`${ABILITY[key]} checks`);
  if (group === 'skills') return said((names[`${group}.${key}`] || key).replace(/^./, (c) => c.toUpperCase()));
  return names[`${group}.${key}`] ? said(names[`${group}.${key}`]) : inPlain(path.replace(/\./g, ' ')).replace(/^./, (c) => c.toUpperCase());
}

/** Every leaf of a sheet, by its path. A list of named things goes by `keys`, so that one more shifts none. */
function leaves(x, path, out, names, seen, keys = new Map()) {
  if (typeof x === 'function' || x === undefined) return;
  if (x === null || typeof x !== 'object') { out.set(path, x); return; }
  if (seen.has(x)) return;
  seen.add(x);
  if (Array.isArray(x) && x.every((v) => v === null || typeof v !== 'object')) out.set(path, x.map(String).sort().join(', '));
  else if (Array.isArray(x)) {
    x.forEach((v, i) => {
      const at = `${path}.${keys.get(v) ?? i}`;
      if (typeof v?.name === 'string') names[at] = v.name;
      leaves(v, at, out, names, seen, keys);
    });
  } else {
    for (const [k, v] of Object.entries(x)) if (!NOT_LEAVES.has(k)) leaves(v, path ? `${path}.${k}` : k, out, names, seen, keys);
  }
  seen.delete(x);
}

const LISTS = ['attacks', 'tablePools'];
/**
 * Which attack, and which pool of the table, of two sheets is the same one: by
 * the name, and of two swords of one name first those that are alike. Gives the
 * key of each, and [{ list, key, one, there }] for those that only one sheet has.
 */
function pairUp(a, b) {
  const [keys, alone] = [new Map(), []];
  const looks = (x) => { const out = new Map(); leaves(x, '', out, {}, new Set()); return JSON.stringify([...out]); };
  let n = 0;
  for (const name of LISTS) {
    const theirs = [...list(b[name])];
    const left = [];
    const pair = (x, at) => { n += 1; keys.set(x, `n${n}`); keys.set(theirs[at], `n${n}`); theirs.splice(at, 1); };
    for (const x of list(a[name])) {
      const at = theirs.findIndex((y) => y.name === x.name && looks(y) === looks(x));
      if (at < 0) left.push(x); else pair(x, at);
    }
    for (const x of left) {
      const at = theirs.findIndex((y) => y.name === x.name);
      if (at >= 0) { pair(x, at); continue; }
      n += 1; keys.set(x, `n${n}`); alone.push({ list: name, key: `n${n}`, one: x, there: false });
    }
    for (const y of theirs) { n += 1; keys.set(y, `n${n}`); alone.push({ list: name, key: `n${n}`, one: y, there: true }); }
  }
  return { keys, alone };
}
/** What is said of one that only one of the two sheets has: one line, and none of its fields. */
const aloneSays = ({ list: name, one, there }) => (name === 'attacks' ? (there ? 'can be used' : 'of no use') : there ? `${one.max} to spend` : 'none to spend');

/** A sheet and what it answers when it is asked for a roll, as leaves. */
function wholeSheet(d, keys) {
  const [out, names] = [new Map(), {}];
  leaves(d, '', out, names, new Set(), keys);
  // Each check is worked out when it is asked for, so it is asked for.
  for (const skill of Object.keys(d.skills || {})) leaves(d.checkFor({ skill }), `skills.${skill}`, out, names, new Set());
  return { out, names };
}

/** A page shows the first few: the great numbers of a sheet, attacks, saves, checks, the others, and one skill after another. Then what is yes or no. */
const PLACE = ['attacks', 'saveDcs', 'saves', 'checks', null, 'skills'];
function rank({ path, was, now }) {
  const at = PLACE.indexOf(path.split('.')[0]);
  return (typeof (now ?? was) === 'boolean' ? 10 : 0) + (NAMES[path] ? 0 : 1 + (at < 0 ? PLACE.indexOf(null) : at));
}

const PARTS = /^(attacks|saves|checks|skills)\.(.+)\.([a-zA-Z]+)$/;
const ALL = { attacks: 'Every attack', saves: 'All saves', checks: 'All checks', skills: 'All skills' };
/**
 * One line where all of a kind move alike, and none that only says again what
 * another line has: the bonus in a save, the passive number of a skill, the
 * spell attacks of a class beside its own line.
 */
function together(moves, keys) {
  const at = new Map(moves.map((m) => [m.path, m]));
  const again_ = ({ path }) => {
    const [, group, one, field] = PARTS.exec(path) || [];
    const has = (f) => at.has(`${group}.${one}.${f}`);
    return (field === 'bonus' && has('mod')) || (field === 'passive' && ['mod', 'advantage', 'disadvantage'].some(has));
  };
  const spells = moves.filter((m) => m.path.startsWith('saveDcs.'));
  const left = moves.filter((m) => !again_(m) && !(m.path.startsWith('spellcasting.')
    && spells.some((s) => s.path.split('.').at(-1) === m.path.split('.').at(-1) && s.was === m.was && s.now === m.now)));
  const by = (m) => (typeof m.was === 'number' && typeof m.now === 'number' ? m.now - m.was : null);
  const alike = (a, b) => (by(a) === null ? a.was === b.was && a.now === b.now : by(a) === by(b));
  const groups = new Map();
  for (const m of left) {
    const [, group, , field] = PARTS.exec(m.path) || [];
    if (group) groups.set(`${group}.${field}`, [...(groups.get(`${group}.${field}`) || []), m]);
  }
  const lines = [];
  const said = new Set();
  for (const [id, all] of groups) {
    const [group, field] = id.split('.');
    const there = keys.filter((k) => { const p = PARTS.exec(k); return p && p[1] === group && p[3] === field; }).length;
    if (all.length < 2 || all.length < there || !all.every((m) => alike(all[0], m))) continue;
    for (const m of all) said.add(m);
    const what = field === 'mod' || (field === 'bonus' && group === 'checks') ? '' : FIELD[field] ?? inPlain(field);
    lines.push({ path: `${group}.*.${field}`, name: what ? `${ALL[group]}, ${what}` : ALL[group], was: all[0].was, now: all[0].now, ...(by(all[0]) === null ? {} : { by: by(all[0]) }) });
  }
  // The skills are checks: where both move alike, one line has them.
  const checks = lines.find((l) => /^checks\.\*\.(bonus|mod)$/.test(l.path));
  const skills = lines.find((l) => l.path === 'skills.*.mod');
  const twice = lines.filter((l) => (l === skills && checks && checks.by === l.by)
    || (l.path === 'skills.*.disadvantage' && lines.some((x) => x.path === 'checks.*.disadvantage' && alike(x, l))));
  return [...left.filter((m) => !said.has(m)), ...lines.filter((l) => !twice.includes(l))];
}

const worth = (v, feet) => (v === null || v === '' ? 'nothing' : typeof v === 'boolean' ? (v ? 'yes' : 'no') : `${v}${feet ? ' ft' : ''}`);
/** "Speed from 30 ft to 20 ft", "All checks: 3 lower". */
export const moveLine = (m) => (m.says ? `${m.name}: ${m.says}` : m.by !== undefined ? `${m.name}: ${Math.abs(m.by)} ${m.by < 0 ? 'lower' : 'higher'}`
  : `${m.name} from ${worth(m.was, m.feet)} to ${worth(m.now, m.feet)}`);

/**
 * What would move. Each hero is worked out twice, with the sources as they are
 * and as they would be, and EVERY number and word of the two sheets is
 * compared: [{ hero, moves: [{ path, name, was, now, feet, by }] }], only heroes
 * for whom something moves. `by` is in a line for all of a kind that move alike,
 * and `says` in one for a weapon or a pool that only one of the two sheets has. Foes are not counted, nor what happens to a roll.
 *
 *   whatMoves(heroes, sources(), { ...sources(), tableRules: trial(desk, moves) })
 */
export function whatMoves(heroes, was, will) {
  return heroes.flatMap((hero) => {
    const sheets = [derive(hero, was), derive(hero, will)];
    const { keys: which, alone } = pairUp(...sheets);
    const [a, b] = sheets.map((d) => wholeSheet(d, which));
    const only = alone.map((x) => ({ path: `${x.list}.${x.key}`, name: x.one.name, was: x.there ? null : x.one.max ?? null, now: x.there ? x.one.max ?? null : null, says: aloneSays(x) }));
    const keys = [...new Set([...a.out.keys(), ...b.out.keys()])].filter((k) => !only.some((x) => k.startsWith(`${x.path}.`)));
    const moves = only.concat(together(keys.filter((k) => (a.out.get(k) ?? '') !== (b.out.get(k) ?? ''))
      .map((path) => ({ path, name: leafSays(path, { ...a.names, ...b.names }), was: a.out.get(path) ?? null, now: b.out.get(path) ?? null,
        ...(UNIT.test(path) ? { feet: true } : {}) })), keys))
      .sort((x, y) => rank(x) - rank(y));
    return moves.length ? [{ hero: { id: hero.id, name: hero.name }, moves }] : [];
  });
}

/** Who is attuned to more things than they may be, as `sources` has it: [{ id, name, has, most }]. Nothing is taken off them. */
export const overAttuned = (heroes, sources) => heroes.map((h) => ({ h, d: derive(h, sources) }))
  .filter(({ d }) => d.attuned > d.attunementLimit).map(({ h, d }) => ({ id: h.id, name: h.name, has: d.attuned, most: d.attunementLimit }));

/**
 * Whom a rule is about, for one that moves no number: { heroes } who have what
 * it `asks` for, or { features: [{ feature, hero }] } that speak of it. Null
 * when it asks for nothing.
 */
export function whoItIsAbout(rule, heroes, sources) {
  const asks = dict(rule.asks);
  const who = (h) => ({ id: h.id, name: h.name });
  if (asks.attack) return { attack: asks.attack, heroes: heroes.filter((h) => derive(h, sources).attacks.some((a) => (asks.attack === 'any' ? true : asks.attack === 'ranged' ? a.ranged : !a.ranged))).map(who) };
  if (!asks.words) return null;
  const spoken = new RegExp(asks.words.replace(/[^a-z ]/gi, ''), 'i');
  return { features: heroes.flatMap((h) => derive(h, sources).features.filter((f) => spoken.test(f.text || ''))
    .map((f) => ({ feature: f.name, hero: who(h) }))) };
}

/** What a move changes, in words: ["turned on", "What flanking gives: +2 to hit, not Advantage"]. */
export function moveSays(rule, { from, to }) {
  const said = !from || from.on === to.on ? [] : [to.on ? 'turned on' : 'turned off'];
  for (const s of rule?.settings || []) {
    const [a, b] = [from?.settings?.[s.key], to.settings?.[s.key]];
    if (a !== b && b !== undefined) said.push(`${s.says}: ${valueSays(s, b)}${a === undefined ? '' : `, not ${valueSays(s, a)}`}`);
  }
  if (!same([from?.only ?? null, from?.not ?? []], [to.only ?? null, to.not ?? []])) said.push('for other heroes than before');
  return said;
}

/* ------------------------------------------------------------------ */
/* a change                                                            */
/* ------------------------------------------------------------------ */

/** The line of the Story for a move, or null: a secret rule writes none, nor does a setting that is the DM's own. */
function storyLine(rules, m, campaign, fight) {
  if (m.secret) return null;
  const rule = rules.get(m.id);
  const settings = Object.fromEntries((rule?.settings || []).filter((s) => !s.dm && m.from.settings?.[s.key] !== m.to.settings?.[s.key])
    .map((s) => [s.key, m.to.settings[s.key]]));
  const turned = m.from.on !== m.to.on;
  const who = !same([m.from.only, m.from.not], [m.to.only, m.to.not]);
  if (!turned && !who && !Object.keys(settings).length) return null;
  const payload = { rule: m.id, ...(turned ? { on: m.to.on } : {}), ...(Object.keys(settings).length ? { settings } : {}),
    day: campaign.day, ...(fight?.started ? { round: fight.round } : {}) };
  return ['rule_changed', payload, { campaignId: campaign.id, characterId: null, summary: ruleLine('rule_changed', payload, rules) }];
}

const whoIAm = () => session.me()?.name || 'The DM';

/**
 * Write moves that are whole ({ id, name, secret, from, to }). The rules are
 * saved first. The history and the Story come after, and when one of those is
 * lost the DM is told: the change itself stands. `tidy(d)` puts what waits in
 * order, in the DM's record, and `waits` is what it throws out.
 */
async function write(desk, moves, { fight = null, name = null, undoes = null, own = [], tidy = null, waits = null } = {}) {
  if (!moves.length && !own.length) return tidy ? changeDm(desk, (d) => { tidy(d); return d; }) : desk;
  const [shown, secret] = [moves.filter((m) => !m.secret), moves.filter((m) => m.secret)];
  let next = desk;
  if (secret.length || own.some((r) => r.secret)) {
    next = await changeDm(next, (d) => {
      const h = hiddenIn(d);
      addOwn(h, own.filter((r) => r.secret));
      for (const m of secret) layDown(h, m);
      return d;
    });
  }
  if (shown.length || own.some((r) => !r.secret)) {
    next = again(next, { campaign: await changeCampaign(next.campaign, (c) => {
      const laid = laidIn(c);
      addOwn(laid, own.filter((r) => !r.secret));
      for (const m of shown) layDown(laid, m);
    }) });
  }
  const entry = { id: letters(10), at: new Date().toISOString(), day: desk.campaign.day, who: whoIAm(),
    ...(fight?.started ? { round: fight.round, fightId: fight.fightId } : {}), ...(name ? { name } : {}), ...(undoes ? { undoes } : {}), ...(waits ? { waits } : {}),
    moves: moves.map(({ gone, ...m }) => m) };
  try {
    next = await changeDm(next, (d) => {
      if (moves.length) d.log = [entry, ...list(d.log).map((e) => (undoes && e.id === undoes ? { ...e, undone: true } : e))].slice(0, LOG_MOST);
      d.left = dict(next.campaign.tableRules?.set);
      tidy?.(d);
      return d;
    });
    await logAll(moves.map((m) => storyLine(next.rules, m, next.campaign, fight)).filter(Boolean));
  } catch (err) { toast(`The rule is changed. Its line in the history could not be saved: ${err.message}`, 'bad'); }
  return next;
}

function addOwn(place, records) {
  for (const { secret, ...r } of records) if (!place.own.some((x) => x.id === r.id)) place.own.push(r);
}

/**
 * Change one rule. `to` is what is to be different of { on, settings, only, not };
 * numbers are brought into their bounds. `fight` is the fight as it is, or null.
 * With `after` the change waits until that fight is over. What waits already goes
 * on waiting beside either, all but what `to` names itself.
 */
export async function changeRule(desk, id, to, { fight = null, after = false } = {}) {
  const moves = realMoves(desk.rules, [{ id, to }]);
  const waited = dict(desk.dm?.wait)[id];
  const tidy = (d, more = {}) => {
    const wait = dict(d.wait);
    const next = joinParts(without(dict(wait[id]?.to), to), more);
    if (Object.keys(next).length) wait[id] = { fightId: after ? fight.fightId : wait[id].fightId, to: next };
    else delete wait[id];
    d.wait = wait;
    return d;
  };
  if (after && fight?.started) return moves.length || waited ? changeDm(desk, (d) => tidy(d, moves.length ? partsOf(moves[0]) : {})) : desk;
  return write(desk, moves, { fight, tidy: waited ? tidy : null });
}

/** Only what is different of a move: { on, settings, only, not }, each when it is. */
function partsOf({ from, to }) {
  const settings = Object.fromEntries(Object.entries(dict(to.settings)).filter(([k, v]) => v !== from.settings?.[k]));
  const who = !same([from.only ?? null, from.not ?? []], [to.only ?? null, to.not ?? []]);
  return { ...(from.on !== to.on ? { on: to.on } : {}), ...(Object.keys(settings).length ? { settings } : {}),
    ...(who ? { only: to.only ?? null, not: to.not ?? [] } : {}) };
}
/** Those parts of `parts` that `to` says nothing of. */
function without(parts, to) {
  const settings = Object.fromEntries(Object.entries(dict(parts.settings)).filter(([k]) => !(k in dict(to.settings))));
  return { ...Object.fromEntries(['on', 'only', 'not'].filter((k) => k in parts && !(k in to)).map((k) => [k, parts[k]])),
    ...(Object.keys(settings).length ? { settings } : {}) };
}
function joinParts(a, b) {
  const settings = { ...a.settings, ...b.settings };
  return { ...a, ...b, ...(Object.keys(settings).length ? { settings } : {}) };
}

/** Asked "When this fight ends" first: these change who is up, or who is dying. */
export const mayWait = (rule) => ['initiative', 'dying', 'instant-death', 'system-shock'].includes(rule.id);

export const dropWaiting = (desk, id) => changeDm(desk, (d) => { if (d.wait) delete d.wait[id]; return d; });

/**
 * Changes that waited for a fight that is over now. `fight` is the one that
 * runs, or null. Called when a fight ends, when initiative is rolled for the
 * next, and when the page opens. Nothing is written when nothing waited.
 */
export async function applyWaiting(desk, fight = null) {
  const running = fight?.started ? fight.fightId : null;
  const due = Object.entries(dict(desk?.dm?.wait)).filter(([, w]) => isObject(w) && w.fightId !== running);
  if (!due.length) return desk;
  const moves = realMoves(desk.rules, due.map(([id, w]) => ({ id, to: dict(w.to) })));
  return write(desk, moves, { fight, tidy: (d) => { for (const [id] of due) if (d.wait) delete d.wait[id]; } });
}

/** The same for a screen that has no desk, such as the fight's. Costs one read when nothing waits. */
export async function rulesAfterFight(campaign, fight = null) {
  const dm = campaign && await db.get('rules-dm', campaign.id);
  if (!Object.keys(dict(dm?.wait)).length) return null;
  return applyWaiting(await readDesk(campaign), fight);
}

/* ------------------------------------------------------------------ */
/* history                                                             */
/* ------------------------------------------------------------------ */

/** The lines of history, the newest first; of one rule when `id` is given. `says` is what each did. */
export const history = (desk, id = null) => list(desk.dm?.log).filter((e) => isObject(e) && (!id || e.own?.id === id || list(e.moves).some((m) => m.id === id)))
  .map((e) => ({ ...e, moves: list(e.moves).map((m) => ({ ...m, says: moveSays(desk.rules.get(m.id), m) })) }));

/** The line that Undo would take back, or null. */
export const lastChange = (desk) => list(desk.dm?.log).find((e) => !e.undone && !e.undoes && (list(e.moves).length || e.own)) || null;

/**
 * Take the newest change back. What was done meanwhile stays done. A rule that
 * was removed since, or that somebody changed on another screen, is left alone.
 * A change that waited, and that a set threw out, waits again.
 */
export async function undo(desk, { fight = null, heroes = getState().characters || [] } = {}) {
  const last = lastChange(desk);
  if (!last) return desk;
  if (last.own) return undoOwn(desk, last, heroes);
  const moves = list(last.moves).filter((m) => desk.rules.get(m.id) && same(asIs(desk.rules.get(m.id)), m.to))
    .map(({ bare, ...m }) => ({ ...m, secret: Boolean(desk.rules.get(m.id).secret), from: m.to, to: m.from, ...(bare ? { gone: true } : {}) }));
  if (moves.length) {
    return write(desk, moves, { fight, undoes: last.id, name: last.name ? `Taken back: ${last.name}` : null,
      tidy: last.waits ? (d) => { d.wait = { ...last.waits, ...dict(d.wait) }; } : null });
  }
  return changeDm(desk, (d) => { d.log = list(d.log).map((e) => (e.id === last.id ? { ...e, undone: true } : e)); return d; });
}

/**
 * The rules players are shown are not what the last change here left: a copy of
 * the campaign was put back. It gets a line of history of its own.
 */
export async function noticeOutside(desk) {
  const [left, now] = [desk.dm?.left, dict(desk.campaign.tableRules?.set)];
  if (!isObject(left) || same(left, now)) return desk;
  const before = joinRules(desk.book, { ...dict(desk.campaign.tableRules), set: left }, { dm: desk.dm });
  const moves = [...new Set([...Object.keys(left), ...Object.keys(now)])].filter((id) => desk.rules.get(id) && !desk.rules.get(id).secret && before.get(id))
    .map((id) => ({ id, name: desk.rules.get(id).name, secret: false, from: asIs(before.get(id)), to: asIs(desk.rules.get(id)) }))
    .filter((m) => !same(m.from, m.to));
  return changeDm(desk, (d) => {
    d.left = now;
    if (moves.length) {
      d.log = [{ id: letters(10), at: new Date().toISOString(), day: desk.campaign.day, outside: true,
        name: 'Changed outside this page (a copy was put back).', moves }, ...list(d.log)].slice(0, LOG_MOST);
    }
    return d;
  });
}

/* ------------------------------------------------------------------ */
/* secret, and shown                                                   */
/* ------------------------------------------------------------------ */

/**
 * Keep a rule to yourself. Its record, its state and its count go to the DM's
 * own record first and leave the campaign after, so that at no moment does the
 * server show what is on its way to being hidden.
 */
export async function hideRule(desk, id) {
  const rule = desk.rules.get(id);
  if (!rule || rule.secret) return desk;
  if (!mayBeSecret(recordOf(desk, id))) throw new Error('This cannot be secret. It changes numbers on the heroes\' sheets, or a player presses it.');
  // A press on plus saves past the desk: the count is the one that is saved, and not the one this screen read last.
  const saved = await db.get('rule-counts', desk.campaign.id);
  const [record, state, count] = [recordOf(desk, id), asIs(rule), dict((saved || desk.counts)?.counts)[id]];
  let next = await changeDm(desk, (d) => {
    const h = hiddenIn(d);
    if (rule.own) addOwn(h, [record]);
    put(h, id, state);
    if (count) d.counts = { ...dict(d.counts), [id]: count };
    if (isObject(d.left)) delete d.left[id];
    return d;
  });
  next = again(next, { campaign: await changeCampaign(next.campaign, (c) => {
    const laid = laidIn(c);
    delete laid.set[id];
    laid.own = laid.own.filter((r) => r.id !== id);
  }) });
  if (count) {
    next = again(next, { counts: await changeRecord('rule-counts', saved || next.counts, (r) => { delete r.counts[id]; return r; }) });
    await heardCounts(next.counts);
  }
  return rule.lowers?.length ? unhear(next, id) : next;
}

/** Show it to the players: into the campaign first, and out of the DM's record last. Until then it stays hidden. */
export async function showRule(desk, id) {
  const rule = desk.rules.get(id);
  if (!rule?.secret) return desk;
  const saved = await db.get('rules-dm', desk.campaign.id);     // as in hideRule()
  const [record, state, count] = [recordOf(desk, id), asIs(rule), dict((saved || desk.dm)?.counts)[id]];
  let next = desk;
  if (count) {
    const base = next.counts || (await db.add('rule-counts', { id: desk.campaign.id, counts: {} })).record;
    next = again(next, { counts: await changeRecord('rule-counts', base, (r) => { r.counts = { ...dict(r.counts), [id]: count }; return r; }) });
    await heardCounts(next.counts);
  }
  next = again(next, { campaign: await changeCampaign(next.campaign, (c) => {
    const laid = laidIn(c);
    if (rule.own) addOwn(laid, [record]);
    put(laid, id, state);
  }) });
  next = await changeDm(next, (d) => {
    const h = hiddenIn(d);
    delete h.set[id];
    h.own = h.own.filter((r) => r.id !== id);
    if (d.counts) delete d.counts[id];
    unheard(d, id);
    d.left = dict(next.campaign.tableRules?.set);
    return d;
  });
  return next;
}

/** The record alone, as it is kept, without how it stands. */
export function recordOf(desk, id) {
  const from = isOwn(id) ? [...list(desk.dm?.hidden?.own), ...list(desk.campaign.tableRules?.own)] : list(desk.book.rules);
  return from.find((r) => r?.id === id) || null;
}

/* ---------- the rules of the DM's books ---------- */

/** What the DM said of one, or null. Of a rule that is gone nothing is said: then it is to be looked at again. */
export function saidOfBook(desk, key) {
  const x = dict(desk.dm?.books)[key];
  return isObject(x) && (x.did === 'not' || (['app', 'own'].includes(x.did) && desk.rules.get(x.rule))) ? x : null;
}

/** Say it, or with null take it back. No rule is switched and none is changed by it. */
export const sayOfBook = (desk, key, said) => changeDm(desk, (d) => {
  d.books = dict(d.books);
  if (said) d.books[key] = said; else delete d.books[key];
  return d;
});

/* ------------------------------------------------------------------ */
/* counting                                                            */
/* ------------------------------------------------------------------ */

/** Where the counts stand, the secret ones with them: what sources() has as `ruleCounts`. */
export const countsAt = (desk) => ({ counts: { ...dict(desk.counts?.counts),
  ...Object.fromEntries(Object.entries(dict(desk.dm?.counts)).filter(([id]) => desk.rules.get(id)?.secret)) } });

/**
 * One press on plus or minus: { from, to }. The step is taken from the count as
 * it is saved when its turn comes, and never from what the screen showed: two
 * quick presses, or two screens, are two steps. `rule` is one of joinRules().
 * A shown count writes a line of the Story. A secret one is in the DM's own
 * record, and nobody hears of it.
 */
export async function stepCount(campaign, rule, heroId, by, { fight = null } = {}) {
  const hero = rule.on === 'table' ? null : heroId;
  let went = null;
  const move = (r) => { went = moveIn(r, rule, hero, by); return r; };
  if (rule.secret) {
    const dm = await db.get('rules-dm', campaign.id);
    if (!dm) throw new Error('That count is not here any more.');
    await heardOwnRules(await changeRecord('rules-dm', dm, move));
    return went;
  }
  await heardCounts(await changeRecord('rule-counts', await countsRecord(campaign.id), move));
  if (went.from !== went.to) {
    const payload = { rule: rule.id, ...(hero ? { hero } : {}), ...went, day: campaign.day, ...(fight?.started ? { round: fight.round } : {}) };
    await logAfter('rule_step', payload, { campaignId: campaign.id, characterId: hero });
  }
  return went;
}

/* ---------- a thing that grows ---------- */

/** The things this rule is about, with their bearers: [{ hero, item, n }]. */
export const thingsOf = (rule, heroes) => heroes.flatMap((hero) => (hero.inventory || []).filter((it) => hasMark(it, rule.id))
  .map((item) => ({ hero, item, n: standOf(item, rule.id) })));

/** The next height up or down from where it stands. 0 is asleep. */
export const nextHeight = (rule, n, by) => (by > 0 ? heights(rule).find((s) => s.from > n)?.from ?? n : heights(rule).filter((s) => s.from < n).at(-1)?.from ?? 0);

/**
 * One height up or down, or 0 to say that this is the thing: { from, to }. The
 * height is a mark on the thing, so that it goes along with it. What a phone is
 * sent of the words goes by the counts of the table: the highest any thing with
 * this rule has. On the way up that is written first, and on the way down last,
 * so a phone never has a mark whose words it lacks.
 */
export async function raiseThing(campaign, rule, heroId, itemId, by, { fight = null } = {}) {
  let went = null;
  const high = async (say) => {
    const write_ = (r) => { r.counts = { ...dict(r.counts), [rule.id]: { table: say(dict(dict(r.counts)[rule.id]).table || 0) } }; return r; };
    if (rule.secret) await heardOwnRules(await changeRecord('rules-dm', await db.get('rules-dm', campaign.id), write_));
    else await heardCounts(await changeRecord('rule-counts', await countsRecord(campaign.id), write_));
  };
  const lost = () => new Error('That thing is not in the pack any more.');
  const now = await db.get('characters', heroId);
  const had = (now?.inventory || []).find((x) => x.id === itemId);
  if (!had) throw lost();
  if (by > 0) await high((n) => Math.max(n, nextHeight(rule, standOf(had, rule.id), by)));
  const freshId = `it-${letters(10)}`;
  const saved = await changeRecord('characters', { id: heroId }, (h) => {
    const at = (n) => { went = { from: n, to: by ? nextHeight(rule, n, by) : n }; return went.to; };
    if (!markOne(h, itemId, rule.id, at, freshId)) throw lost();
    return h;
  }, { read: () => db.get('characters', heroId) });
  // This tab does not hear its own saves.
  const { characters, characterId } = getState();
  setState({ characters: (characters || []).map((x) => (x.id === saved.id ? saved : x)), ...(characterId === saved.id ? { character: saved } : {}) });
  if (by < 0) {
    const most = Math.max(0, ...thingsOf(rule, await db.list('characters')).map((t) => t.n));
    await high(() => most);
  }
  if (!rule.secret && went.from !== went.to) {
    await logAfter('rule_step', { rule: rule.id, hero: heroId, ...went, day: campaign.day, ...(fight?.started ? { round: fight.round } : {}) },
      { campaignId: campaign.id, characterId: heroId });
  }
  return went;
}

/** The heroes whose number stands over a top: [{ id, n }]. */
export function overTop(desk, id, top) {
  const c = dict(countsAt(desk).counts[id]);
  return Object.entries(dict(c.heroes)).filter(([, n]) => n > top).map(([hero, n]) => ({ id: hero, n }));
}

/* ------------------------------------------------------------------ */
/* a rule of the DM's own: made, changed, removed                      */
/* ------------------------------------------------------------------ */

const asItIs = (desk, id) => {
  const [rule, record] = [desk.rules.get(id), recordOf(desk, id)];
  return rule && record ? { record, state: asIs(rule), count: dict(countsAt(desk).counts)[id] || null } : null;
};

/** Put `now` ({ record, state, count }) where the rule was, or nothing. The counts come first: a phone never sees a new height with an old number. */
async function layOwn(desk, id, now, secret, countToo) {
  let next = desk;
  // A count that is gone, or falls no more, is not listened for: put back later, it pays for none of the nights between.
  const stops = desk.rules.get(id)?.lowers?.length > 0 && !now?.record.lowers?.length;
  const put_ = (place) => {
    place.own = now ? (place.own.some((r) => r.id === id) ? place.own.map((r) => (r.id === id ? now.record : r)) : [...place.own, now.record]) : place.own.filter((r) => r.id !== id);
    if (now) place.set[id] = now.state; else delete place.set[id];
  };
  const count = (r) => { r.counts = { ...dict(r.counts) }; if (now?.count) r.counts[id] = now.count; else delete r.counts[id]; return r; };
  if (secret) return changeDm(next, (d) => { put_(hiddenIn(d)); if (stops) unheard(d, id); return countToo ? count(d) : d; });
  const counting = async () => {
    if (!countToo || (!now?.count && !dict(next.counts?.counts)[id])) return;
    const saved = await changeRecord('rule-counts', next.counts || await countsRecord(desk.campaign.id), count);
    next = again(next, { counts: saved });
    await heardCounts(saved);
  };
  if (now) await counting();
  next = again(next, { campaign: await changeCampaign(next.campaign, (c) => put_(laidIn(c))) });
  if (!now) await counting();
  return stops ? unhear(next, id) : next;
}

const unheard = (r, id) => { if (r.heard?.by) delete r.heard.by[id]; return r; };
/** The same in the record of the counts that players see. The DM's screen wrote there by itself since the desk was read. */
async function unhear(desk, id) {
  const rec = await db.get('rule-counts', desk.campaign.id);
  if (!rec?.heard?.by?.[id]) return desk;
  const counts = await changeRecord('rule-counts', rec, (r) => unheard(r, id));
  await heardCounts(counts);
  return again(desk, { counts });
}

async function writeOwn(desk, name, { id, secret, was, now }, { countToo = false, fight = null, undoes = null } = {}) {
  let next = await layOwn(desk, id, now, secret, countToo);
  const entry = { id: letters(10), at: new Date().toISOString(), day: desk.campaign.day, who: whoIAm(), name, moves: [],
    ...(fight?.started ? { round: fight.round, fightId: fight.fightId } : {}), ...(undoes ? { undoes } : {}), own: { id, secret, was, now } };
  next = await changeDm(next, (d) => {
    d.log = [entry, ...list(d.log).map((e) => (undoes && e.id === undoes ? { ...e, undone: true } : e))].slice(0, LOG_MOST);
    d.left = dict(next.campaign.tableRules?.set);
    if (!now && d.wait) delete d.wait[id];
    return d;
  });
  if (!secret && now?.state.on) {
    const payload = { rule: id, ...(was?.state.on ? {} : { on: true }), day: desk.campaign.day, ...(fight?.started ? { round: fight.round } : {}) };
    await logAfter('rule_changed', payload, { campaignId: desk.campaign.id, characterId: null, summary: ruleLine('rule_changed', payload, next.rules) });
  }
  return next;
}

/** The table's rules with this record in them, as it would stand when it is on: for the form, before anything is saved. */
export function trialOwn(desk, record, on = true) {
  const campaign = structuredClone(desk.campaign);
  const laid = laidIn(campaign);
  const state = dict(desk.rules.get(record.id) && asIs(desk.rules.get(record.id)));
  laid.own = [...laid.own.filter((r) => r.id !== record.id), record];
  laid.set[record.id] = { ...state, on };
  return joinRules(desk.book, campaign.tableRules, { dm: desk.dm || {}, kept: desk.kept });
}

/**
 * Make a rule of the DM's own, or change the one with that id. `on` and
 * `secret` are asked of a new one only: a rule that is there keeps how it
 * stands. With `lower`, who stands over the new top is put on it.
 */
export async function saveOwn(desk, record, { on = false, secret = false, lower = false, fight = null } = {}) {
  const id = record.id || newOwnId();
  const clean = cleanOwn({ kind: 'tracker', family: 'minds', carried: 'table', source: { from: 'own' }, ...record, id });
  clean.name = String(clean.name || '').trim();
  if (!clean.name) throw new Error('Give it a name first.');
  const why = whyNot(clean);
  if (why) throw new Error(`This cannot be saved: ${why}.`);
  const was = asItIs(desk, id);
  const hush = was ? Boolean(desk.rules.get(id).secret) : secret;
  if (hush && !mayBeSecret(clean)) throw new Error('This cannot be secret. It changes numbers on the heroes\' sheets, or a player presses it.');
  let count = was?.count || null;
  const over = lower && was ? overTop(desk, id, topOf(clean)) : [];
  if (over.length) count = { ...count, heroes: { ...count.heroes, ...Object.fromEntries(over.map((h) => [h.id, topOf(clean)])) } };
  return writeOwn(desk, `${was ? 'Changed' : 'Made'} "${clean.name}"`, { id, secret: hush, was, now: { record: clean, state: was?.state || { on }, count } },
    { countToo: over.length > 0, fight });
}

/** Take it away, with what was counted. One Undo brings both back. */
export function removeOwn(desk, id, { fight = null } = {}) {
  const was = isOwn(id) ? asItIs(desk, id) : null;
  if (!was) return desk;
  return writeOwn(desk, `Removed "${was.record.name}"`, { id, secret: Boolean(desk.rules.get(id).secret), was, now: null }, { countToo: true, fight });
}

/** Has anything been counted by this rule, here or on a thing that grows? `heroes` are all there are. */
export function isCounted(desk, id, heroes = []) {
  const [rule, c] = [desk.rules.get(id), dict(dict(countsAt(desk).counts)[id])];
  return Boolean(c.table) || Object.values(dict(c.heroes)).some(Boolean) || Boolean(rule) && thingsOf(rule, heroes).some((t) => t.n > 0);
}

/**
 * Back to what it was. What was counted since a rule was only changed stays,
 * unless that change moved it. A rule that was made and has counted since is
 * removed: that is a change of its own, and one more Undo brings both back.
 */
function undoOwn(desk, last, heroes) {
  const { id, secret, was, now } = last.own;
  const here = asItIs(desk, id);
  if (!was && here && isCounted(desk, id, heroes)) return removeOwn(desk, id);
  // Shown or hidden since: it is where it is now.
  const hush = here ? Boolean(desk.rules.get(id).secret) : secret;
  const back = was && { ...was, state: here?.state || was.state };
  const countToo = !was || !now || !same(was.count, now.count);
  return writeOwn(desk, `Taken back: ${last.name}`, { id, secret: hush, was: here, now: back }, { countToo, undoes: last.id });
}

/* ------------------------------------------------------------------ */
/* sets                                                                */
/* ------------------------------------------------------------------ */

/** The sets there are: the app's, and the DM's own (`mine`). */
export const setsOf = (desk) => [...desk.rules.sets, ...list(desk.dm?.sets).filter(isObject).map((s) => ({ ...s, mine: true }))];

/**
 * What taking a set would do: { name, moves, notYet, unknown, drops }. A set is a whole
 * table: a rule of the app that it does not name goes back to the book. Rules of
 * the DM's own that it does not name stay as they are, and so does every secret
 * one, and who a rule is for. `notYet` are rules and settings of the set that
 * the app does not have yet, by name. `drops` are rules a change waits for: the
 * set has said how they stand, so it does not wait any more.
 */
export function setPlan(desk, set) {
  const named = dict(set.set);
  const { rules } = desk;
  const moves = [];
  const notYet = [];
  const drops = [];
  for (const rule of rules.list) {
    const to = Object.prototype.hasOwnProperty.call(named, rule.id) ? dict(named[rule.id]) : null;
    if (to && !rule.kept) {
      if (rule.waits) notYet.push(rule.name);
      for (const s of rule.waits ? [] : rule.settings) {
        if (!s.press && dict(to.settings)[s.key] !== undefined && dict(to.settings)[s.key] !== s.now) notYet.push(`${rule.name}: ${s.says}`);
      }
    }
    if (!rule.mayPress || rule.secret || rule.kept || (rule.own && !to)) continue;
    const back = toBook(rule).to;
    if (rule.waiting) drops.push({ id: rule.id, name: rule.name });
    moves.push({ id: rule.id, to: to ? { on: typeof to.on === 'boolean' ? to.on : back.on, settings: { ...back.settings, ...dict(to.settings) } } : back });
  }
  return { name: set.name, moves: realMoves(rules, moves).filter((m) => !same(m.from, m.to)), notYet, drops,
    unknown: Object.keys(named).filter((id) => !rules.get(id)) };
}

/** Take it: one line of history, and one Undo. `plan` is a setPlan() or a filePlan() that was shown. */
export function takePlan(desk, plan, { fight = null } = {}) {
  const waits = Object.fromEntries(list(plan.drops).map(({ id }) => [id, dict(desk.dm?.wait)[id]]).filter(([, w]) => w));
  const any = Object.keys(waits).length > 0;
  return write(desk, plan.moves, { fight, name: plan.name, own: plan.own || [], waits: any ? waits : null,
    tidy: any ? (d) => { for (const id of Object.keys(waits)) if (d.wait) delete d.wait[id]; } : null });
}

/** Does this rule belong in a set or a file of the table? What stands as the book has it does not, what was never answered does. */
const isTheTables = (r) => r.mayPress && !r.kept && (r.differs || r.own || r.offer);

/** The table as it is, by a name. Secret rules are not in it. The same name writes over the older one. */
export function saveSet(desk, name) {
  const called = String(name || '').trim().slice(0, 60);
  if (!called) throw new Error('A set needs a name.');
  const set = Object.fromEntries(desk.rules.list.filter((r) => isTheTables(r) && !r.secret)
    .map((r) => [r.id, forAnybody(asIs(r))]));
  return changeDm(desk, (d) => {
    const others = list(d.sets).filter((s) => s?.name !== called);
    d.sets = [...others, { id: `set-${letters(8)}`, name: called, set }];
    return d;
  });
}
export const dropSet = (desk, id) => changeDm(desk, (d) => { d.sets = list(d.sets).filter((s) => s?.id !== id); return d; });

/** Without the heroes in it: a set goes from table to table. */
const forAnybody = ({ on, settings }) => ({ on, ...(settings ? { settings } : {}) });

/* ------------------------------------------------------------------ */
/* a file                                                              */
/* ------------------------------------------------------------------ */

const FILE = 'toon-anvil-rules';
const TEXT_MOST = 600;
const OWN_MOST = 200;

/**
 * The rules of this table for another: what differs from the book, and the DM's
 * own rules. No counts, no history, no hero, no name of a book's file. A secret
 * rule goes along only with `secret`, and is marked as one.
 */
export function rulesFile(desk, { name = '', secret = false } = {}) {
  const goes = desk.rules.list.filter((r) => (isTheTables(r) || (r.mayPress && r.secret)) && (secret || !r.secret));
  return { format: FILE, version: 1, rulesVersion: desk.rules.version, name: String(name).trim().slice(0, 60), exportedAt: new Date().toISOString(),
    set: Object.fromEntries(goes.map((r) => [r.id, { ...forAnybody(asIs(r)), ...(r.secret ? { secret: true } : {}) }])),
    own: goes.filter((r) => r.own).map((r) => cleanOwn(recordOf(desk, r.id))) };
}

const PLAIN = ['family', 'kind', 'scope', 'carried', 'shape', 'on', 'whose', 'back', 'like'];
const SAID = ['name', 'says', 'onSays', 'offSays', 'note'];

/** A rule of somebody's own, built up from known fields. The file and the page it was read from stay behind. */
function cleanOwn(r) {
  const out = { id: r.id };
  for (const k of PLAIN) if (typeof r[k] === 'string' && /^[A-Za-z0-9:_-]{1,60}$/.test(r[k])) out[k] = r[k];
  for (const k of SAID) if (typeof r[k] === 'string') out[k] = r[k].slice(0, k === 'name' ? 80 : k === 'says' ? wordsMost(r.kind) : TEXT_MOST);
  if (isObject(r.source)) out.source = { from: ['srd', 'house', 'book', 'own'].includes(r.source.from) ? r.source.from : 'own' };
  for (const k of ['settings', 'rules', 'steps', 'hooks', 'also', 'range', 'dice', 'raises', 'lowers', 'spend']) {
    if (Array.isArray(r[k])) out[k] = structuredClone(r[k]).slice(0, 40);
  }
  if (Number.isFinite(r.starts)) out.starts = r.starts;
  return out;
}

const NO_KEYS = ['__proto__', 'constructor', 'prototype'];
/** What may be nowhere in a rule: words for the DM, or null. */
export function whyNot(value) {
  const left = [value];
  while (left.length) {
    const here = left.pop();
    if (Array.isArray(here)) left.push(...here);
    else if (isObject(here)) {
      if (Object.keys(here).some((k) => NO_KEYS.includes(k))) return 'it has a name in it that cannot be';
      if (changesAScore(here)) return 'it would change an ability score, a spell save DC or the most hit points';
      left.push(...Object.values(here));
    }
  }
  return null;
}

const NOT_SECRET = 'it was secret, and it cannot be: it moves numbers on a sheet, or a player presses it';
const KINDS = ['variant', 'subsystem', 'gate', 'effect', 'tracker', 'words'];

/**
 * What a file would do, before anything is done: { name, moves, own, unknown,
 * refused: [{ name, why }], bounded: [says], notYet, drops }. `takePlan` does it. A rule
 * of the app that was secret there comes in secret, or not at all. A rule
 * of its own that is there already is not written over: the same one is left as
 * it is, and another by that id gets a new id. A new rule comes in switched off,
 * and is on only when the file says so and the DM has seen the plan. Throws when
 * it is no file of rules.
 */
export function filePlan(desk, file) {
  if (!isObject(file) || file.format !== FILE || !isObject(file.set) || !Array.isArray(file.own)) throw new Error('That is not a file of table rules.');
  if (!(file.version <= 1)) throw new Error('That file is from a newer Toon Anvil.');
  if (Object.keys(file.set).some((k) => NO_KEYS.includes(k))) throw new Error('That file has a name in it that cannot be.');
  const plan = { name: typeof file.name === 'string' && file.name.trim() ? file.name.trim().slice(0, 60) : 'Rules from a file',
    own: [], unknown: [], refused: [], bounded: [] };
  const bundled = new Set(list(desk.book.rules).map((r) => r.id));
  const calls = new Map();       // id in the file -> id here
  if (file.own.length > OWN_MOST) plan.refused.push({ name: `${file.own.length - OWN_MOST} more rules`, why: `a file can bring ${OWN_MOST} at most` });
  for (const r of file.own.slice(0, OWN_MOST)) {
    const name = typeof r?.name === 'string' ? r.name.slice(0, 80) : 'A rule with no name';
    const why = !isObject(r) || typeof r.name !== 'string' || !KINDS.includes(r.kind) ? 'it cannot be read'
      : bundled.has(r.id) ? 'it has the id of a rule of the app' : !isOwn(r.id) ? 'its id cannot be' : whyNot(r);
    if (why) { plan.refused.push({ name, why }); continue; }
    const clean = cleanOwn(r);
    const there = recordOf(desk, r.id);
    if (there && same(cleanOwn(there), clean)) { calls.set(r.id, r.id); continue; }
    const id = there || calls.has(r.id) ? newOwnId() : r.id;
    calls.set(r.id, id);
    // Whether it may be secret is worked out here. What the file says of it is only a wish.
    const wish = dict(file.set[r.id]).secret === true;
    if (wish && !mayBeSecret(clean)) { plan.refused.push({ name, why: NOT_SECRET }); calls.delete(r.id); continue; }
    plan.own.push({ ...clean, id, secret: wish });
  }
  const refused = new Set(file.own.filter((r) => isObject(r) && !calls.has(r.id)).map((r) => r.id));
  const left = new Set();        // rules of the app that stay as they are, whatever the file says
  const hides = new Set();
  for (const [id, to] of Object.entries(file.set)) {
    const rule = bundled.has(id) && desk.rules.get(id);
    if (!rule?.mayPress || rule.secret || dict(to).secret !== true) continue;
    const why = !mayBeSecret(recordOf(desk, id)) ? NOT_SECRET
      : dict(desk.campaign.tableRules?.set)[id] ? 'it was secret, and your players are shown it here. Keep it to yourself first, and take the file again' : null;
    if (why) { plan.refused.push({ name: rule.name, why }); left.add(id); } else hides.add(id);
  }
  // The rules as they would be with the new ones in: off, until the plan is taken.
  const [campaign, dm] = [structuredClone(desk.campaign), structuredClone(desk.dm || {})];
  addOwn(laidIn(campaign), plan.own.filter((r) => !r.secret));
  addOwn(hiddenIn(dm), plan.own.filter((r) => r.secret));
  for (const id of hides) put(hiddenIn(dm), id, asIs(desk.rules.get(id)));
  const then = deskOf(campaign, desk.book, dm, desk.counts, desk.kept);
  const set = {};
  for (const [was, to] of Object.entries(file.set)) {
    const rule = then.rules.get(calls.get(was) || was);
    if (left.has(was) || (refused.has(was) && !bundled.has(was))) continue;
    if (!rule) { plan.unknown.push(was); continue; }
    if (!isObject(to)) continue;
    set[rule.id] = to;
    for (const s of rule.settings) {
      const [asked, kept] = [dict(to.settings)[s.key], bounded(s, dict(to.settings)[s.key])];
      if (asked !== undefined && kept !== asked) plan.bounded.push(`${rule.name}: ${s.says}: ${valueSays(s, kept ?? s.now)}`);
    }
  }
  const asSet = setPlan(then, { set });
  // Secret rules are no part of a set, and one that is new here has to be told how it stands.
  const mine = realMoves(then.rules, Object.entries(set).filter(([id]) => then.rules.get(id).secret).map(([id, to]) => ({ id, to })))
    .map((m) => (hides.has(m.id) ? { ...m, bare: true } : m));
  const told = new Set([...asSet.moves, ...mine].map((m) => m.id));
  const off = plan.own.filter((r) => !told.has(r.id)).map((r) => then.rules.get(r.id))
    .map((r) => ({ id: r.id, name: r.name, secret: Boolean(r.secret), from: asIs(r), to: asIs(r) }));
  const stays = (x) => !left.has(x.id);
  return { ...plan, moves: [...asSet.moves.filter(stays), ...mine, ...off], notYet: asSet.notYet, drops: asSet.drops.filter(stays), rules: then.rules };
}

/* ------------------------------------------------------------------ */
/* whose phone is behind                                               */
/* ------------------------------------------------------------------ */

/**
 * The heroes whose newest roll or rest since `since` was made with other rules
 * than the table has now (`stamp`). A phone puts the stamp of the rules it has
 * on such a line. Who has written none since then is not known, and not named.
 */
export function whoseIsBehind(events, stamp, since = '') {
  const last = new Map();
  for (const e of events) if (e.characterId && e.ts > since && RULE_STAMPED.includes(e.type)) last.set(e.characterId, e.rules ?? null);
  return [...last].filter(([, had]) => had !== (stamp ?? null)).map(([id]) => id);
}
