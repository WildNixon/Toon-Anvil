/**
 * WHAT A TABLE COUNTS: stress, standing with a guild, a doom that comes nearer.
 *
 * A count is a rule of the table (tablerules.js) with a `range`. Where it stands
 * is not in the rule: the counts players may see are in a record of the kind
 * `rule-counts` with the campaign's id, the secret ones in the DM's `rules-dm`:
 *
 *   counts   { <rule>: { table: n, heroes: { <hero>: n } } }
 *
 * Nobody writes here. The DM's press is stepCount() in ruledesk.js; what is on
 * the screens comes out of the store, `tableRules` and `ruleCounts`.
 */

import { COUNT_MOST, countOf, effectsFor, reaches } from './tablerules.js';

export { COUNT_MOST };

const list = (x) => (Array.isArray(x) ? x : []);

/** The most it goes to. */
export const topOf = (rule) => Math.min(COUNT_MOST, Math.max(0, list(rule.range)[1] ?? COUNT_MOST));

/** Points that a player spends: a pool on the sheet, and no count of the DM's. */
export const isPool = (rule) => Array.isArray(rule?.range) && rule.on !== 'item' && rule.whose === 'player';
/** Something that grows: its height is on the thing, `item.marks[<rule>]`. */
export const isGrowth = (rule) => Array.isArray(rule?.range) && rule.on === 'item' && rule.own;

/** Is this a count that the DM moves, of a hero or of the whole table? What sits on a thing and what a player spends are not. */
export const isCount = (rule) => Array.isArray(rule?.range) && rule.on !== 'item' && rule.whose !== 'player';

/** Where a step leads. One that stands over a top that was lowered since goes down, and not up. */
export const stepped = (rule, n, by) => (by > 0 ? Math.max(n, Math.min(topOf(rule), n + by)) : Math.max(0, n + by));

/** The heights in their order. */
export const heights = (rule) => list(rule.steps).filter((s) => Number.isFinite(s?.from)).sort((a, b) => a.from - b.from);
/** The highest one that is reached, or null. */
export const heightAt = (rule, n) => heights(rule).filter((s) => s.from <= n).at(-1) || null;
/** The words of every height that is reached, for a thing that has grown. */
export const gone = (rule, n) => heights(rule).filter((s) => s.from <= n && s.says).map((s) => s.says).join('\n\n');
/**
 * The things that can become more, for their bearer has the level the next
 * height asks for: [{ rule, hero, item, level, height }]. `own` are the records
 * the DM made: the rules in play have no height that is not reached.
 */
export const readyThings = (rules, own, heroes) => list(own).filter((r) => isGrowth({ ...r, own: true }) && rules?.get(r.id)?.state.on)
  .flatMap((rule) => heroes.flatMap((hero) => {
    const level = list(hero.classes).reduce((n, c) => n + (Number(c.level) || 0), 0);
    return list(hero.inventory).filter((it) => hasMark(it, rule.id)).flatMap((item) => {
      const height = heights(rule).find((s) => s.from > standOf(item, rule.id));
      return height?.level && level >= height.level ? [{ rule, hero, item, level, height }] : [];
    });
  }));
/** What a height is called: its words up to the colon. "Trusted: they lend you a boat" is "Trusted". */
export const calledAt = (step) => String(step?.says || '').split(':')[0].trim().replace(/\.$/, '');

/* ---------- marks on a thing: item.marks[<rule>] ---------- */

/** What stands on a thing for this rule: 0 for nothing, or for what is no number. */
export const standOf = (item, id) => (Number.isInteger(item?.marks?.[id]) && item.marks[id] > 0 ? item.marks[id] : 0);
/** Does this rule speak of this thing? A height of 0 is written down too, so that the thing is known. */
export const hasMark = (item, id) => Number.isInteger(item?.marks?.[id]);

/**
 * Write a mark on one thing of a pack; the hero given is changed. Of a stack
 * one is taken off first and gets an id of its own. `to` is given what stood
 * there and says what shall. The thing that was marked, or null.
 */
export function markOne(hero, itemId, id, to, freshId) {
  const at = (hero.inventory || []).findIndex((x) => x.id === itemId);
  if (at < 0) return null;
  let thing = hero.inventory[at];
  const n = to(standOf(thing, id));
  if (hasMark(thing, id) && n === thing.marks[id]) return thing;
  if ((thing.qty || 1) > 1) {
    const one = { ...structuredClone(thing), id: freshId, qty: 1 };
    // One that is worn stays in the hand, and the rest go back to the pack.
    if (thing.equipped) one.equipped = true;
    hero.inventory[at] = { ...thing, qty: thing.qty - 1, ...(thing.equipped ? { equipped: false } : {}) };
    hero.inventory.splice(at, 0, one);
    thing = one;
  }
  thing.marks = { ...thing.marks, [id]: n };
  return thing;
}

const ended = (words) => (!words || /[.!?]$/.test(words) ? words : `${words}.`);
/** "6 of 20. Trusted: they lend you a boat." */
export function countWords(rule, n) {
  const at = heightAt(rule, n)?.says?.trim();
  return `${n} of ${topOf(rule)}.${at ? ` ${ended(at)}` : ''}`;
}

/* ------------------------------------------------------------------ */
/* what a height does                                                  */
/* ------------------------------------------------------------------ */

/** What a count may do, and no more: the menu of the form. `step` is what one of it is worth. */
export const MENU = [
  { type: 'attack_bonus', says: 'Attack rolls', words: 'attack rolls', least: -5, most: 5, step: 1 },
  { type: 'damage_bonus', says: 'Damage', words: 'damage', least: -5, most: 5, step: 1 },
  { type: 'ac_bonus', says: 'Armor Class', words: 'Armor Class', least: -5, most: 5, step: 1 },
  { type: 'save_bonus', says: 'Saving throws', words: 'saving throws', least: -5, most: 5, step: 1 },
  { type: 'check_bonus', says: 'Checks', words: 'checks', least: -5, most: 5, step: 1 },
  { type: 'speed_bonus', says: 'Speed, in feet', words: 'Speed', least: -30, most: 30, step: 5 },
];
const signed = (n) => (n < 0 ? `-${Math.abs(n)}` : `+${n}`);

/** An effect in words: "-3 to checks", "Speed -10 feet", "resistance to fire damage". Null for one that is not in the menu. */
export function effectSays(e) {
  if (e.type === 'resistance') return `resistance to ${list(e.types).join(' and ')} damage`;
  const m = MENU.find((x) => x.type === e.type);
  if (!m || !Number.isFinite(e.value)) return null;
  return m.type === 'speed_bonus' ? `Speed ${signed(e.value)} feet` : `${signed(e.value)} to ${m.words}`;
}

/** What it does at this number, in words, each kind once: ["-3 to checks"]. */
export function doesAt(rule, n) {
  const sums = new Map();
  for (const e of effectsFor(rule, n)) {
    const had = sums.get(e.type);
    if (had && e.type !== 'resistance') had.value += e.value;
    else sums.set(e.type === 'resistance' ? `${e.type}:${e.types}` : e.type, { ...e });
  }
  return [...sums.values()].filter((e) => e.type === 'resistance' || e.value).map(effectSays).filter(Boolean);
}

const AT = { long: 'at a long rest', day: 'with each new day' };
/** "Falls by 1 at a long rest." or nothing. */
export const fallsSays = (rule) => list(rule.lowers).filter((x) => x?.by > 0 && AT[x.at]).map((x) => `Falls by ${x.by} ${AT[x.at]}.`).join(' ');

/* ------------------------------------------------------------------ */
/* where they stand                                                    */
/* ------------------------------------------------------------------ */

const at = (rule, heroId, counts) => {
  const n = countOf(rule, heroId, counts);
  return { rule, n, top: topOf(rule), height: heightAt(rule, n), says: countWords(rule, n), does: doesAt(rule, n) };
};

/** The counts this hero has, and those of the whole table: [{ rule, n, top, height, says, does }]. Secret ones only for the DM. */
export const countsOn = (rules, heroId, counts, { secret = false } = {}) => (rules?.list || [])
  .filter((r) => isCount(r) && r.state.on && (secret || !r.secret) && reaches(r, heroId))
  .map((r) => at(r, heroId, counts));

/** The heights a hero stands at, by their names, for a line beside that hero: ["Shaken"]. The table's own counts are nobody's. */
export const standingAt = (rules, heroId, counts) => countsOn(rules, heroId, counts).filter((c) => c.rule.on !== 'table' && c.height).map((c) => calledAt(c.height)).filter(Boolean);

/** Every count in use, with a line for each hero it is for, or one for the table: [{ rule, rows: [{ hero, n, ... }] }]. */
export const countsHere = (rules, heroes, counts, { secret = false } = {}) => (rules?.list || [])
  .filter((r) => isCount(r) && r.state.on && (secret || !r.secret))
  .map((r) => ({ rule: r, rows: r.on === 'table' ? [{ hero: null, ...at(r, null, counts) }]
    : heroes.filter((h) => reaches(r, h.id)).map((h) => ({ hero: { id: h.id, name: h.name || 'Unnamed' }, ...at(r, h.id, counts) })) }));

/** Move a count in a record that holds `counts`: { from, to }. The record is changed, and is as it is saved when this runs. */
export function moveIn(record, rule, heroId, by) {
  const from = countOf(rule, heroId, record);
  const to = stepped(rule, from, by);
  putIn(record, rule, heroId, to);
  return { from, to };
}
export function putIn(record, rule, heroId, n) {
  record.counts = { ...record.counts };
  const had = record.counts[rule.id] || {};
  record.counts[rule.id] = rule.on === 'table' ? { ...had, table: n } : { ...had, heroes: { ...had.heroes, [heroId]: n } };
}
