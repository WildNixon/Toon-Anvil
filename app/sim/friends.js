/**
 * Help for the friends of a hero, in the written campaign: what a rule gives them,
 * read into numbers. written.js plays it, and counts only what came of it: damage
 * that would not have been done, and harm that would have landed.
 *
 *   { gives, amount, to, feet, lasts, when, cost, react, once, types, conc, shared, self, name }
 *
 *   gives   strike   a friend strikes now, with a Reaction (`amount`: damage on top)
 *           hit      added to attack rolls         edge   Advantage on them
 *           damage   added to a hit                ac     added to armour class
 *           save     added to saves                sure   Advantage on them, or on those of the `abilities` alone
 *           roll     a die for one roll that failed
 *           again    a save that failed is rolled once more
 *           temp     temporary Hit Points          heal   Hit Points back
 *           foil     taken off a foe's roll that hit
 *           less     taken off the harm of a friend, or half of it without an amount; `mine`: the hero takes the rest
 *           half     Resistance, to the `types`    ward   Disadvantage on attacks against them
 *   to      how many friends, or 'all'; `feet` when an area says it
 *   lasts   'next' roll, 'round' until the hero's next turn, 'fight'; `conc` while the hero concentrates on it
 *   when    'always' there, or it takes a part of the turn: 'action', 'magic', 'bonus', 'forgo' (one of
 *           the hero's attacks), or it comes of itself: 'hit', 'turn', 'cantrip', 'healing', 'slot',
 *           'initiative', 'rest', or when something befalls a friend: 'miss', 'theirhit', 'failed',
 *           'struck', 'hurt' (with `types`, by that damage alone). `react`: it takes the hero's Reaction. In the campaign's file `action` says it
 *           Which `gives` is played with which `when`: HELP_PLAYED in executable.js
 *   cost    { resource, amount }: without the pool, or with it empty, nothing is given
 *   once    only on the first hit of each friend in a round, and where `when` is 'hit' on the hero's first hit of a turn
 *   min     the least the amount comes to, "minimum of 1"
 *   amount  may name `slot`, the level of the slot, where `when` is 'slot'
 *
 * The three friends have no sheet: each is the middle one of the twelve standard
 * heroes, and a strike of theirs is one of the swings in `allies`.
 */

import { atSteps, classFormula } from '../core/rules2024.js';
import { resolveFormula } from '../core/formula.js';
import { sumWords } from '../core/dice.js';
import { economyOf, forFriend, helpPlays } from './executable.js';
import { dice, reachOf } from './foes.js';

const DICE = /\b\d*d\d+\b/g;
/** What needs no amount: it is there, or it is not. */
const PLAIN = new Set(['strike', 'edge', 'sure', 'again', 'less', 'half', 'ward']);
/** The part of a turn a `when` takes, or undefined. */
const TAKES = { action: 'action', magic: 'magic', bonus: 'bonus', forgo: 'action' };
/** What holds till the hero's next turn at least: a foe strikes in between. */
const GUARDS = new Set(['ac', 'half', 'ward']);

/** "1d6 + cha", "level", 4 or [[1, '1d6'], [5, '1d8']] at this level: dice as the fight throws them, or null for what has no number. */
export function amountOf(said, { level, sheet, columns = null, min = null }) {
  if (said === undefined || said === null) return null;
  let v = Array.isArray(said) ? atSteps(said, level) : said;
  v = classFormula(v, level, columns) ?? v;
  const words = String(v).replace(/[a-z_]+/gi, (w) => (/^d$/i.test(w) ? w : String(classFormula(w, level, columns) ?? w)));
  const thrown = words.match(DICE) || [];
  const flat = resolveFormula(words.replace(DICE, '0'), { level, proficiencyBonus: sheet.proficiencyBonus, abilities: sheet.abilities, columns });
  const out = dice(sumWords(thrown, flat));
  return min !== null && out.mean < min ? dice(String(min)) : out;
}

/** One rule with its numbers, or null when it gives nothing that is played. */
export function lendOf(h, at) {
  if (!h || !helpPlays(h)) return null;
  const here = { ...at, min: h.min ?? null };
  const slots = h.when === 'slot' && h.amount ? Array.from({ length: 9 }, (_, i) => amountOf(String(h.amount ?? '').replace(/\bslot\b/g, i + 1), here)) : null;
  const amount = slots ? slots[0] : amountOf(h.amount || undefined, here);
  if (!amount && !PLAIN.has(h.gives)) return null;
  if (amount && !(amount.mean > 0) && h.gives !== 'strike') return null;
  const feet = Array.isArray(h.feet) ? atSteps(h.feet, at.level) : h.feet;
  // How many an area reaches is the same rule of thumb as for a spell. There is no map.
  const to = h.to === 'all' ? (feet ? reachOf({ size: feet, shape: 'emanation' }) : 3) : amountOf(h.to ?? 1, at).mean;
  return { ...h, amount, ...(slots ? { slots } : {}), to: Math.min(3, Math.max(1, Math.round(to))), lasts: GUARDS.has(h.gives) && h.lasts !== 'fight' ? 'round' : h.lasts || (h.gives === 'save' ? 'round' : 'next') };
}

/** What stands on the features of this hero beside their actions, and what the campaign says of the standard classes: { acts, rules }. */
export function friendsOf({ classDef, sub, own, sources, campaign, level, sheet }) {
  const at = { level, sheet, columns: own?.columns || null };
  const acts = [];
  const rules = [];
  const take = (h, name) => {
    const got = { ...h, name };
    if (TAKES[h.when]) {
      // Two things that one button gives are given with one press.
      const { when, cost, ...gift } = h;
      const help = { ...gift, ...(when === 'forgo' ? { forgo: true } : {}) };
      const same = acts.find((a) => a.name === name && a.when === when && a.cost?.resource === cost?.resource);
      if (same) same.helps.push(help);
      else acts.push({ name, when, action: economyOf({ action: TAKES[when] }), magic: when === 'magic', cost: cost || null, helps: [help] });
      return;
    }
    if (h.action) { acts.push({ name, action: economyOf(h), magic: h.action === 'magic', cost: h.cost || null, helps: [].concat(h.helps) }); return; }
    const lend = lendOf(got, at);
    if (lend) rules.push(lend);
  };
  const said = campaign.friends?.classes?.[classDef?.id] || {};
  for (const f of [...(classDef?.features || []), ...(sub?.features || [])]) {
    if ((f.level || 1) > level) continue;
    const effects = f.effects?.length ? f.effects : sources.srdEffects?.[classDef.id]?.[f.name] || [];
    for (const e of effects) if (e.type === 'friend_help' && (e.minLevel || 1) <= level) take(e, f.name);
    // Not twice: a homebrew subclass may have a feature of that name with rules of its own.
    if (!effects.some((e) => e.type === 'friend_help' || e.helps || forFriend(e))) for (const h of said[f.name] || []) take(h, f.name);
  }
  return { acts, rules, at };
}
