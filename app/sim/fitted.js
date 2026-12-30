/**
 * The hero as the balance plays it.
 *
 * The campaign plays every hero alike and presses what it finds, whether or not
 * anything comes of it. For a balance that is wrong in two ways: a button that
 * frightens somebody empties its pool, the party rests for that, and the hero
 * falls less often; and an action that does less than the hero's own attacks is
 * used in place of them, though nobody has to. So wherever a balance number is
 * made, both sides go in without what no fight weighs, and what is left is used
 * when it is of use. The days, the foes and the dice are those of campaign.js.
 *
 * The written campaign (written.js) plays conditions, healing and damage to
 * several, its rests are written, and it takes an action only when that does
 * more. So nothing is taken off a hero there (`priced`).
 *
 * Not touched in the first campaign: that a foe loses no hit points to the damage of a feature. It is
 * added up, and the fight goes on as if it had not been done.
 */

import { runCampaign } from './campaign.js';
import { expectedDamage } from './engine.js';
import { economyOf, inert } from './executable.js';
import { riderDice } from './policy.js';

/** The armour class the policy reckons with too. */
const TYPICAL_AC = 14;
/** What the hero's own attacks do in a turn. */
const ownTurn = (sheet) => Math.max(0, ...sheet.attacks.map((a) => expectedDamage(a, TYPICAL_AC, riderDice(sheet)) * (a.perAction || 1)));

/** The sheet without what no fight weighs. The best action stands first, for the campaign takes the first it can pay. */
export function fitted(sheet) {
  const own = ownTurn(sheet);
  const actions = (sheet.actions || []).filter((a) => inert(a) !== 'all')
    .map((a) => ({ ...a, action: economyOf(a), worth: a.expectedDamage }))
    .filter((a) => a.action === 'bonus' || a.worth > own)
    .sort((a, b) => b.worth - a.worth);
  // No pool is a reason for a rest but the one its magic is paid from, as pact
  // slots are: a blow with a price came out three times as strong as the same for
  // nothing, because everybody rested more. A pool that holds nothing at all, of
  // a hero whose modifier is 0, reads as used up, and sent them after every fight.
  const magic = (sheet.saveDcs || []).map((x) => x.points?.pool);
  const resources = (sheet.resources || []).map((r) => (magic.includes(r.name) && r.max > 0 ? r : { ...r, quiet: true }));
  return { ...sheet, actions, reactions: pricedReactions(sheet), resources };
}

/** A reaction saved before it had its price is paid from the uses of its own feature. */
function pricedReactions({ reactions = [], resources = [] }) {
  const its = (e) => resources.find((r) => r.name === e.name && r.source === e.from);
  return reactions.map((e) => (!e.cost && its(e) ? { ...e, cost: { resource: e.name, amount: 1 } } : e));
}

/** The sheet for the written campaign: a Magic action is the action there too, and says that it is one; a reaction has its price. */
export const priced = (sheet) => ({ ...sheet, reactions: pricedReactions(sheet),
  actions: (sheet.actions || []).map((a) => ({ ...a, action: economyOf(a), magic: a.action === 'magic' })).filter((a) => a.action || a.hits || a.mends) });

/** Healing spells take the turn and the slot, and nobody is healed: the hero fights on instead. */
const stripped = new WeakMap();
export function withoutHealing(mechanics) {
  if (!stripped.has(mechanics)) {
    stripped.set(mechanics, Object.fromEntries(Object.entries(mechanics).map(([id, m]) => [id, m?.healing ? { ...m, healing: null } : m])));
  }
  return stripped.get(mechanics);
}

/** runCampaign() for a balance number, in the first campaign or in the one `cfg.campaign` is. */
export const playFitted = (cfg) => (cfg.campaign ? runCampaign({ ...cfg, fit: priced })
  : runCampaign({ ...cfg, mechanics: withoutHealing(cfg.mechanics), fit: fitted }));
