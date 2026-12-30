/**
 * What the simulator can actually execute.
 *
 * The mapper reports "live" effects - ones it understood well enough to turn
 * into structured mechanics. That is NOT the same as effects the combat
 * simulator runs, and conflating the two inflates every coverage number: a
 * subclass whose only mechanics are reactions maps at 100% live and then
 * measures identically to a subclass with no mechanics at all.
 *
 * This module is the simulator's honest statement about itself. It is the same
 * discipline as the spell coverage gate: suppress or flag what cannot be
 * measured rather than quietly scoring it as measured.
 *
 * Keep it in sync by hand when the engine gains a capability. A registry that
 * silently drifts optimistic is worse than none.
 */

import { readRolls } from '../core/tilts.js';
import { isWritten } from './measured.js';

/** Effect types the combat simulator resolves at run time. */
export const EXECUTABLE = new Set([
  'action_option',      // chosen by policy.js, resolved in campaign.js
  'damage_rider',       // added to attack damage via riderDice()
  'ac_formula',         // derive() -> AC -> monster hit rolls
  'crit_range',         // widened crit threshold on attack rolls
  'unarmed_strike',     // becomes a real attack option
  'resource',           // pool exists, spent by costed action options
  'always_prepared_spells', // enters the policy's prepared list
  'resistance',         // applied in applyDamage()
  'immunity',           // applied in applyDamage()
  'vulnerability',      // applied in applyDamage()
  'extra_attack',       // multiplies weapon swings per action
  // reaction_option is NOT in this set: reactions are judged one at a time
  // by reactionVerdict() below, because the model is bounded - a halve-on-
  // hit runs; a Cutting Words does not - and a type-level yes would smuggle
  // every unsupported reaction into "measured".
]);

/**
 * The bounded reaction model: which trigger buckets the campaign loop
 * actually dispatches, and which responses it can resolve.
 */
export const SUPPORTED_REACTION_TRIGGERS = new Set([
  'hit_by_attack', 'takes_damage',
]);

/** A Reaction that lessens the harm of somebody else: only the written campaign plays it. */
export const forFriend = (e) => e.trigger === 'ally_damaged' && e.response?.kind === 'reduce_damage' && !(e.damageTypes || []).includes('chosen');

/** Instance-level verdict for one reaction_option effect. */
export function reactionVerdict(e) {
  if (!e.trigger || e.trigger === 'other') {
    return { executable: false, reason: 'trigger phrasing not recognised' };
  }
  if (!SUPPORTED_REACTION_TRIGGERS.has(e.trigger)) {
    return { executable: false, reason: `trigger "${e.trigger}" not modelled` };
  }
  const k = e.response?.kind;
  if (k !== 'reduce_damage' && k !== 'counterattack') {
    return { executable: false,
      reason: 'response is not a damage reduction or counterattack' };
  }
  if ((e.damageTypes || []).includes('chosen')) {
    return { executable: false,
      reason: 'damage-type condition is a player choice the sim cannot resolve' };
  }
  return { executable: true, reason: null };
}

/**
 * Mapped, but inert in combat - with the reason, so the report can say WHY
 * rather than just marking it absent. (reaction_option is absent here on
 * purpose: its reasons are per-instance, built by executableSplit.)
 */
export const NOT_EXECUTED = {
  proficiency: 'skill and tool proficiencies do not affect simulated combat',
  condition_immunity: 'monsters in the corpus rarely apply conditions',
  speed_grant: 'movement is abstracted; positioning is not simulated',
  advantage_rule: 'no roll of a simulated fight is made with it',
  temp_hp: 'derive() gives no feature\'s temporary hit points to the hero',
  narrative_only: 'flavour, by definition not mechanical',
};

/**
 * What derive() turns into a number a fight reads, beside EXECUTABLE. Whatever is
 * in neither does nothing there, and tests/test_balance_sign.py plays each kind
 * a homebrew feature can have to see that this is so.
 */
export const FELT = new Set(['ac_bonus', 'ac_floor', 'save_bonus', 'ability_set', 'ability_increase', 'ability_substitution', 'hp_bonus', 'hp_max',
  'attack_bonus', 'damage_bonus', 'extra_attacks', 'initiative_bonus', 'check_bonus', 'spell_dc']);

/**
 * Split a brew's effects into what will be measured and what will not. The
 * written campaign plays more than the first: who asks for it says in `plays`
 * whether a rule is in a fight there (inFight() of ownhero.js).
 */
export function executableSplit(brew, plays = null) {
  const executed = {};
  const unrun = {};
  const reactionNotes = [];
  const moved = (brew.features || []).some((f) => (f.effects || []).some((e) => e.type === 'friend_help' && e.gives === 'move'));
  for (const f of brew.features || []) {
    for (const e of f.effects || []) {
      let runs;
      if (e.type === 'reaction_option') {
        const v = reactionVerdict(e);
        runs = v.executable;
        if (!v.executable) {
          reactionNotes.push(`"${e.name || f.name}" (${v.reason})`);
        }
      } else if (plays) {
        runs = plays(e);
      } else {
        runs = EXECUTABLE.has(e.type) && inert(e) !== 'all';
      }
      const bag = runs ? executed : unrun;
      bag[e.type] = (bag[e.type] || 0) + 1;
    }
  }
  const nExec = Object.values(executed).reduce((a, b) => a + b, 0);
  const nInert = Object.values(unrun).reduce((a, b) => a + b, 0);
  const reasons = Object.fromEntries(
    Object.keys(unrun)
      .filter((t) => NOT_EXECUTED[t])
      .map((t) => [t, NOT_EXECUTED[t]]),
  );
  if (unrun.action_option) reasons.action_option = `no fight shows what they do${plays ? '' : '; only damage to one foe is counted'}`;
  if (unrun.friend_help) reasons.friend_help = plays ? (moved ? 'there is no map, so a move given to a friend counts for nothing' : 'no fight gives a friend that at that moment') : 'no friend is helped in these fights';
  if (unrun.hit_effect) reasons.hit_effect = plays ? 'no fight shows what that condition does' : 'no foe of these fights is asked for a save on a hit';
  if (unrun.self_help) reasons.self_help = 'what heroes give themselves is not played in these fights';
  if (plays && unrun.condition_immunity) reasons.condition_immunity = 'no foe in these fights lays that condition on a hero';
  if (unrun.reaction_option) {
    // Per-instance honesty in the same {type: reason} shape the play
    // guide already renders.
    reasons.reaction_option = `${executed.reaction_option || 0} of ${
      (executed.reaction_option || 0) + unrun.reaction_option} modelled; `
      + `inert: ${reactionNotes.join('; ')}`;
  }
  return {
    executed,
    inert: unrun,
    counts: { executed: nExec, inert: nInert, total: nExec + nInert },
    // The number that should be quoted next to any simulated result.
    executableCoverage: nExec + nInert ? nExec / (nExec + nInert) : 0,
    reasons,
  };
}

/**
 * What a condition does in a fight of the written campaign, which has no map:
 * `lost` the turn is gone, `weak` attacks have Disadvantage, `open` attacks
 * against it have Advantage. Those not here do nothing that can be played
 * (Charmed, Deafened, Grappled). In the first campaign none does anything.
 */
export const STATES = {
  stunned: { lost: true, open: true }, paralyzed: { lost: true, open: true }, unconscious: { lost: true, open: true },
  petrified: { lost: true, open: true }, incapacitated: { lost: true }, blinded: { weak: true, open: true },
  restrained: { weak: true, open: true }, prone: { weak: true, open: true }, poisoned: { weak: true }, frightened: { weak: true },
};
const stateNamed = (n) => STATES[String(n).toLowerCase()];

/** The hardest of some conditions that `immune` does not stop: { lost, weak, open }, or null. */
export function stateOf(names, immune = null) {
  let worst = null;
  for (const n of names || []) {
    const s = stateNamed(n);
    if (!s || immune?.has(String(n).toLowerCase())) continue;
    if (!worst || (s.lost && !worst.lost) || (!worst.lost && s.weak && s.open && !worst.open)) worst = s;
  }
  return worst;
}

const GIFTS = ['strike', 'hit', 'edge', 'damage', 'ac', 'save', 'sure', 'roll', 'temp', 'heal', 'half', 'ward'];
const without = (...some) => GIFTS.filter((g) => !some.includes(g));
/**
 * What a rule can give a friend, by when: every pair that the written campaign plays, and no other
 * (friends.js says what each is). The form, what is wrong with a rule, what is named as not weighed
 * and the fight itself all go by this one table. A move is in none of it: there is no map.
 */
export const HELP_PLAYED = {
  bonus: GIFTS, action: GIFTS, magic: GIFTS, forgo: GIFTS, hit: GIFTS, turn: GIFTS, cantrip: GIFTS, slot: GIFTS, initiative: GIFTS,
  // Nobody fights at a rest, and what is healed there the rest heals.
  rest: without('strike', 'heal'), always: [...without('strike', 'heal'), 'foil'], healing: ['heal'],
  hurt: ['less', 'half'], struck: ['foil'], miss: ['roll'], theirhit: ['damage'], failed: ['roll', 'again'],
};
/** Every gift that is played at some moment. */
export const GIVES = new Set(Object.values(HELP_PLAYED).flat());
/** Is this gift played? One of a button has no `when`: the button says it. */
export const helpPlays = (h) => Boolean(HELP_PLAYED[h?.when || 'action']?.includes(h?.gives));
/** What a spell gives friends for as long as it is held, by its mechanics (Bless, Heroism), or null. */
export function lendsOfSpell(mech) {
  const more = mech?.upcast?.kind === 'targets' ? mech.upcast.perLevel : 0;
  if (!mech?.concentration || mech.damage || mech.healing) return null;
  if (mech.modifier?.applies === 'attack_and_save' && mech.modifier.sign > 0) return { to: 3, more, list: ['hit', 'save'].map((gives) => ({ gives, amount: mech.modifier.dice, lasts: 'fight' })) };
  if (mech.tempHp === 'mod') return { to: 1, more, list: [{ gives: 'temp', amount: 'mod', each: true, lasts: 'fight' }] };
  return null;
}

/** Is this spell ever cast in a fight of the written campaign? `notCast`: the list in its file. */
export function castable(spell, mech, notCast = [], friends = false) {
  const when = spell?.castingTime || '';
  if (!mech?.executable || /minute|hour|Reaction/.test(when) || notCast.includes(spell.id)) return false;
  if (friends && lendsOfSpell(mech)) return true;
  return Boolean(mech.damage || mech.healing || (mech.rider && /Bonus/.test(when)) || (stateOf(mech.condition) && mech.save));
}

/** Is the hero in the stance this rule asks for before the fight begins? */
const stands = (e, brew) => (brew?.features || []).flatMap((f) => f.effects || []).some((t) => t.type === 'toggle' && t.default && `${t.key}:${t.default}` === e.requiresToggle);

/** What the written campaign weighs before a hero enters a stance: one that gives none of these is never entered there. */
export const STANCE_FELT = new Set(['damage_rider', 'attack_bonus', 'damage_bonus', 'extra_attacks', 'crit_range', 'unarmed_strike', 'spell_dc',
  'ac_bonus', 'ac_formula', 'save_bonus', 'resistance', 'immunity', 'hit_effect', 'self_help']);
/**
 * What a stance gives too late: a hero enters it on a turn of the fight, when Initiative is rolled, the spells are
 * chosen and the hit points are what they are.
 */
const TOO_LATE = new Set(['hp_bonus', 'initiative_bonus', 'condition_immunity', 'always_prepared_spells']);
const tooLate = (e) => Boolean(e.requiresToggle) && (TOO_LATE.has(e.type) || (e.type === 'self_help' && e.when === 'initiative')
  || (e.type === 'advantage_rule' && !(readRolls(e.on) || []).some((k) => /^(save|attack)/.test(k) && !/spell/.test(k))));

/** Which part of a turn it takes: 'action', 'bonus' or null. A Magic or a Utility action is the action. What takes neither is never used in a fight here. */
export const economyOf = (e) => ({ action: 'action', magic: 'action', utility: 'action', bonus: 'bonus' }[e.action || 'action'] || null);

/**
 * Of one rule: 'all' when no fight weighs what it does, 'more' when a part of it
 * is weighed, else null. `book`, { spells, mechanics }, tells which spells heal;
 * without it nothing is said of spells. `campaign` is the one that is asked, or
 * its id; without it the first. The written one plays damage to several foes,
 * healing, conditions, an action in place of an attack and dice that are paid for, but no push.
 */
export function inert(e, book = null, campaign = null) {
  if (isWritten(campaign) && tooLate(e)) return 'all';
  if (e.type === 'reaction_option') return reactionVerdict(e).executable || (isWritten(campaign) && forFriend(e)) ? null : 'all';
  if (e.type === 'friend_help') return isWritten(campaign) && helpPlays(e) ? null : 'all';
  // A save on a hit is played for what its condition does, and nothing of the two in the first campaign.
  if (e.type === 'hit_effect') return !isWritten(campaign) || !stateOf(e.conditions) ? 'all' : e.conditions.some((c) => !stateNamed(c)) ? 'more' : null;
  if (e.type === 'self_help') return isWritten(campaign) ? null : 'all';
  if (isWritten(campaign)) {
    if (e.type !== 'action_option') return null;
    const lends = [].concat(e.helps || []);
    const lent = lends.some(helpPlays);
    if (!economyOf(e) || !(e.expectedDamage || stateOf(e.conditions) || lent)) return 'all';
    if (lends.some((h) => !helpPlays(h))) return 'more';
    return e.forcedMove || e.conditions?.some((c) => !stateNamed(c)) ? 'more' : null;
  }
  if (e.type === 'always_prepared_spells') {
    const names = Object.values(e.byLevel || {}).flat();
    const heal = book ? names.filter((n) => isHealing(n, book)).length : 0;
    return !heal ? null : heal === names.length ? 'all' : 'more';
  }
  // Neither is anything paid for a blow in the first campaign, nor is a stance ever entered there.
  if (e.cost && (e.type === 'damage_rider' || e.type === 'toggle')) return 'all';
  if (e.type !== 'action_option') return null;
  if (!e.expectedDamage || e.aoe || !economyOf(e)) return 'all';
  return e.conditions?.length || e.forcedMove || economyOf(e) === 'action' ? 'more' : null;
}

/** A spell that heals and does no damage. It is not cast for a balance: in these fights it heals nobody. */
export function isHealing(name, { spells, mechanics }) {
  const m = mechanics[spells.find((s) => s.name.toLowerCase() === String(name).toLowerCase())?.id];
  return Boolean(m?.healing && !m.damage && !m.rider);
}

/** Why it is not weighed, where that is not simply that no fight shows it. */
const whyInert = (e, campaign) => (isWritten(campaign) ? (inert(e, null, campaign) === 'more' ? 'part' : null) : e.type === 'always_prepared_spells' ? 'heals'
  : e.type !== 'action_option' || !e.expectedDamage || !economyOf(e) ? null
    : e.aoe ? 'area' : e.conditions?.length || e.forcedMove ? null : 'turn');

/**
 * What a thing brings that no fight weighs, by the name of the feature: an
 * action or a reaction that does no damage in the simulator, or that does more
 * than its damage; damage to an area, for only damage to one foe is in the
 * number; an action that takes the whole turn; and healing spells. A foe that is
 * Frightened, held or pushed fights on here just as before, so such an action
 * is not worth nothing: it is not known what it is worth. It is named, and it is
 * no part of the number. In the written campaign most of that is played, and
 * what is left is a push, a condition that does nothing there, and a reaction
 * nobody can play.
 *
 * `beside` is what the thing is compared with: what that has too is left out.
 * Returns [{ name, more, why? }], `more` when a part is weighed and the rest is
 * not, `why` 'area', 'turn', 'heals' or 'part'.
 */
export function notWeighed(thing, beside = null, book = null, campaign = null) {
  // The button of a feature whose help for friends is played says the same thing over again.
  const again = (f, e) => /^(?:action|reaction)_option$/.test(e.type) && f.effects.some((h) => h.type === 'friend_help' && !inert(h, book, campaign));
  const found = (x) => (x?.features || []).flatMap((f) => (f.effects || []).filter((e) => inert(e, book, campaign) && !again(f, e) && !(e.requiresToggle && !inert({ ...e, requiresToggle: undefined }, book, campaign) && stands(e, x)))
    .map((e) => ({ name: f.name || e.name, is: inert(e, book, campaign), why: whyInert(e, campaign),
      what: whyInert(e, campaign) === 'heals' ? Object.values(e.byLevel).flat().filter((n) => isHealing(n, book)).map((n) => n.toLowerCase()) : [JSON.stringify(e)] })));
  const theirs = new Set(found(beside).flatMap((r) => r.what));
  const out = new Map();
  for (const { name, is, why, what } of found(thing)) {
    if (what.every((w) => theirs.has(w))) continue;
    const had = out.get(name);
    if (had && (had.why || null) !== why) out.set(`${name}|${why}`, { name, more: is === 'more', ...(why ? { why } : {}) });
    else out.set(name, { name, more: is === 'more' && (had?.more ?? true), ...(why ? { why } : {}) });
  }
  return [...out.values()];
}

/** "Not weighed: Lamp Dance, Quiet Step. No fight shows what they do.", or '' when there is nothing. */
export function notWeighedWords(list) {
  const of = (why) => (list || []).filter((x) => (x.why || null) === why);
  const names = (some) => some.map((x) => x.name).join(', ');
  const [plain, area, heals, words, turn, part] = [null, 'area', 'heals', 'words', 'turn', 'part'].map(of);
  return [
    plain.length && `Not weighed: ${plain.map((x) => (x.more ? `${x.name} beyond its damage` : x.name)).join(', ')}. No fight shows what ${
      plain.length > 1 ? 'they do' : plain[0].more ? 'else it does' : 'it does'}.`,
    area.length && `Not weighed: ${names(area)}. Only damage to one foe is in the number, and not damage to an area.`,
    heals.length && `Not weighed: the healing in ${names(heals)}. No spell heals anybody in these fights.`,
    words.length && `Not weighed: ${names(words)}. ${words.length > 1 ? 'They have' : 'It has'} no rule yet, only words.`,
    turn.length && `Weighed only in part: ${names(turn)}. ${turn.length > 1 ? 'Each takes' : 'It takes'} the place of an attack, and its damage is counted but not taken off the foe, so the number can come out far too low.`,
    part.length && `Weighed only in part: ${names(part)}. No fight shows that a foe is moved, nor what every condition does.`,
  ].filter(Boolean).join(' ');
}

/** Does a fight of the written campaign roll with it? Its attacks with a weapon, its saves and its Initiative do. */
export const leansInWritten = (e) => !e.when && (readRolls(e.on) || []).some((k) => /^(save|attack|initiative)/.test(k) && !/spell/.test(k));
/** Is one of these a condition its foes can lay on a hero? */
export const stopsState = (e) => (e.conditions || []).some(stateNamed);

/** A bundled class or subclass with its rules on it, as a homebrew one has them. */
export const ruled = (thing, id, srdEffects) => ({ ...thing, custom: false,
  features: (thing.features || []).map((f) => ({ ...f, effects: f.effects?.length ? f.effects : srdEffects?.[id]?.[f.name] || [] })) });

/**
 * Actions that cost a resource nothing grants.
 *
 * This is the quietest failure in the whole pipeline. canAfford() returns
 * false for a pool that does not exist, so the action never fires, contributes
 * nothing to any metric, and the subclass still reports healthy coverage - it
 * simply measures as if its signature mechanic were not there.
 *
 * It happens two ways, and BOTH are worth telling the user about:
 *   - the mapper failed to recognise the sentence declaring the pool;
 *   - the homebrew genuinely forgot to define it, which is a real design bug.
 *
 * Takes a derived character, so base-class pools (Rage, Focus Points) count as
 * granted and only genuinely missing ones are reported.
 */
export function danglingCosts(derived) {
  const pools = new Map(
    (derived.resources || []).map((r) => [String(r.name).toLowerCase(), r]),
  );
  const out = [];
  for (const action of [...(derived.actions || []), ...(derived.damageRiders || []).map((r) => ({ ...r, name: r.source })), ...(derived.toggles || [])]) {
    const name = action.cost?.resource;
    if (!name) continue;
    const pool = pools.get(String(name).toLowerCase());
    // A pool that resolves to 0 is exactly as unspendable as one that does not
    // exist - canAfford() fails either way - so checking only for existence
    // let an empty pool through. Ask the question that matters: can this
    // action ever actually be paid for?
    if (pool && pool.max >= (action.cost.amount || 1)) continue;
    out.push({
      action: action.name,
      resource: name,
      reason: pool ? `pool resolves to ${pool.max}` : 'no such resource',
      from: action.from || action._from?.name || null,
      granted: [...pools.keys()],
    });
  }
  return out;
}
