/**
 * Help for the friends of a hero, in the written campaign: what a rule gives them,
 * read into numbers. written.js plays it, and counts only what came of it: damage
 * that would not have been done, and harm that would have landed.
 *
 *   { gives, amount, to, feet, lasts, when, cost, reaction, forgo, self, name }
 *
 *   gives   strike   a friend strikes now, with a Reaction (`amount`: damage on top)
 *           hit      added to attack rolls         edge   Advantage on them
 *           damage   added to a hit                ac     added to armour class
 *           save     added to saves                roll   a die for one roll that failed
 *           temp     temporary Hit Points          heal   Hit Points back
 *           foil     taken off a foe's roll that hit
 *   to      how many friends, or 'all'; `feet` when an area says it
 *   lasts   'next' roll, 'round' until the hero's next turn, 'fight'
 *   when    'always' there, or 'hit', 'initiative', 'turn', 'cantrip'. Without it an action gives it
 *
 * The three friends have no sheet: each is the middle one of the twelve standard
 * heroes, and a strike of theirs is one of the swings in `allies`.
 */

import { atSteps, classFormula } from '../core/rules2024.js';
import { resolveFormula } from '../core/formula.js';
import { economyOf, forFriend, GIVES } from './executable.js';
import { dice, reachOf } from './foes.js';

const DICE = /\b\d*d\d+\b/g;

/** "1d6 + cha", "level", 4 or [[1, '1d6'], [5, '1d8']] at this level: dice as the fight throws them, or null for what has no number. */
export function amountOf(said, { level, sheet, columns = null, min = null }) {
  if (said === undefined || said === null) return null;
  let v = Array.isArray(said) ? atSteps(said, level) : said;
  v = classFormula(v, level, columns) ?? v;
  const words = String(v).replace(/[a-z_]+/gi, (w) => (/^d$/i.test(w) ? w : String(classFormula(w, level, columns) ?? w)));
  const thrown = words.match(DICE) || [];
  const flat = resolveFormula(words.replace(DICE, '0'), { level, proficiencyBonus: sheet.proficiencyBonus, abilities: sheet.abilities, columns });
  const out = dice([...thrown, String(Math.max(0, flat))].join(' + '));
  return min !== null && out.mean < min ? dice(String(min)) : out;
}

/** One rule with its numbers, or null when it gives nothing that is played. */
export function lendOf(h, at) {
  if (!h || !GIVES.has(h.gives)) return null;
  const amount = amountOf(h.amount, at);
  if (!amount && !/^(strike|edge)$/.test(h.gives)) return null;
  if (amount && !amount.mean && h.gives !== 'strike') return null;
  const feet = Array.isArray(h.feet) ? atSteps(h.feet, at.level) : h.feet;
  // How many an area reaches is the same rule of thumb as for a spell. There is no map.
  const to = h.to === 'all' ? (feet ? reachOf({ size: feet, shape: 'emanation' }) : 3) : amountOf(h.to ?? 1, at).mean;
  return { ...h, amount, to: Math.min(3, Math.max(1, Math.round(to))), lasts: h.gives === 'ac' && h.lasts !== 'fight' ? 'round' : h.lasts || (h.gives === 'save' ? 'round' : 'next') };
}

/** What stands on the features of this hero beside their actions, and what the campaign says of the standard classes: { acts, rules }. */
export function friendsOf({ classDef, sub, own, sources, campaign, level, sheet }) {
  const at = { level, sheet, columns: own?.columns || null };
  const acts = [];
  const rules = [];
  const take = (h, name) => {
    const got = { ...h, name };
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
