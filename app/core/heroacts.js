/**
 * What a hero does on their turn, worked out once for every screen.
 *
 * Play and solo Combat each had their own copy of these, and the copies had
 * drifted: a Champion scored a critical hit on 19 on one screen and not on
 * the other. Nothing here shows or saves anything. Each function returns what
 * happened, with the `events` to log, and the screen tells it in its own way.
 */

import { namesFor, readRolls } from './tilts.js';
import {
  resolveAttack, fireTriggers, gainTemp, rollOnTable, spendResource, deathSave, keeps, pickSlot, upAgain, useSlot,
} from './engine.js';
import { roll } from './dice.js';

/**
 * What one attack roll is made of: [the attack, how it is rolled], as resolveAttack
 * takes them. The roll below and the forecast (forecast.js) both start here, so what
 * is promised before the dice fall and what the dice are asked is one thing.
 *
 * `extraDamage` is [{dice, type, source}]: dice that ride on a hit, and that a
 * critical hit doubles. `target` is {ac, name} when somebody knows it.
 *
 * `crits` is what a critical hit does at this table (roll() in dice.js), and
 * `flank` is what flanking gives this attack (flankGives() in fight.js).
 */
export function attackTerms(atk, d, {
  advantage = false, disadvantage = false, extraDamage = [], target = null, flank = null, crits, rng,
} = {}) {
  return [flank?.plus ? { ...atk, attackBonus: atk.attackBonus + flank.plus } : atk, {
    attackerName: d.name, critRange: d.critRange || 20,
    advantage: advantage || Boolean(atk.advantage) || Boolean(flank?.advantage), disadvantage: disadvantage || Boolean(atk.disadvantage),
    extraDamage, target, crits, rng, dice: atk.dice || [],
  }];
}

/**
 * Roll one attack with everything the sheet knows about it: `how` is what
 * attackTerms() takes. Returns resolveAttack's answer and `told`, what homebrew set off.
 */
export function rollAttack(atk, d, how = {}) {
  const res = resolveAttack(...attackTerms(atk, d, how));
  if (how.flank) res.events[0].payload.flank = how.flank.words;
  const set = natTriggers(d, res.roll.nat, how.rng);
  return { ...res, told: set.told, events: [...res.events, ...set.events] };
}

const weapon = (a) => a.kind === 'weapon';

/**
 * The extra dice whose words matter: what each is called on the box, when it
 * counts, and which attacks it goes with. `type: null` is the weapon's own.
 * `always` needs no box: it is in every such hit.
 */
const RIDERS = {
  'Sneak Attack': { type: null, when: 'once a turn, with advantage or an ally near',
    fits: (a) => weapon(a) && (a.ranged || /finesse/i.test(a.properties || '')) },
  Frenzy: { type: null, when: 'once a turn, after a Reckless Attack', fits: (a) => a.ability === 'str' },
  'Blessed Strikes': { name: 'Divine Strike', when: 'once a turn', fits: weapon },
  'Elemental Fury': { name: 'Primal Strike', when: 'once a turn', fits: weapon },
  "Hunter's Prey": { name: 'Colossus Slayer', type: null, when: 'once a turn, on a foe already hurt', fits: weapon },
  'Radiant Strikes': { always: true, when: 'on every melee hit', fits: (a) => a.melee || a.kind === 'unarmed' },
  'Eldritch Invocations': { name: 'Lifedrinker', when: 'once a turn', fits: (a) => a.source === 'Pact weapon' },
};

/** Spells that add dice to every hit on one foe, for as long as they are held. */
const MARKS = {
  "Hunter's Mark": { type: 'force', when: 'on the foe you marked' },
  Hex: { type: 'necrotic', when: 'on the foe you cursed' },
};

/**
 * The dice this hero can add to a hit, besides Divine Smite, which is paid for
 * (smites() in spellcast.js): [{key, name, dice, type, when, once, always, fits}].
 * `key` is of one box alone, `name` can stand on two.
 * One with a price has `cost` too, and `off` when nothing is left to pay it with.
 */
export function extrasFor(d) {
  const keys = new Set();
  const out = (d.damageRiders || []).filter((r) => r.dice).map((r) => {
    const known = Object.hasOwn(RIDERS, r.source) ? RIDERS[r.source] : null;
    const name = known?.name || r.source || 'Extra damage';
    // One feature can have dice for nothing and dice with a price: each is a box of its own.
    let key = [name, r.dice, r.cost ? JSON.stringify(r.cost) : ''].join('|');
    while (keys.has(key)) key += '|';
    keys.add(key);
    return { key, name, dice: r.dice, type: r.damageType || null, once: Boolean(r.oncePerTurn),
      when: r.oncePerTurn ? 'once a turn' : 'on a hit',
      // What somebody laid on them is in every hit it is for.
      always: r.given, fits: r.weapons === 'any' ? weapon : () => true, ...known,
      // Its price goes with one hit, and it is never in a hit nobody ticked it for.
      ...(r.cost ? { cost: r.cost, once: true, always: false, ...priceOf(d, r.cost) } : {}) };
  });
  const mark = MARKS[d.concentration];
  if (mark) {
    const big = d.concentration === "Hunter's Mark" && d.features.some((f) => f.name === 'Foe Slayer');
    out.push({ key: d.concentration, name: d.concentration, dice: big ? '1d10' : '1d6', once: false,
      always: false, fits: () => true, ...mark });
  }
  return out;
}

/** The app does not know the foe's Armor Class when the dice fall, so only a natural 1 is surely a miss (swing() in extras.js). */
const ALSO = 'also when the total misses. Only a natural 1 spends nothing';
/** What a price is just now: { when, off }. A pool this hero does not have is not charged, as in useAction(). */
function priceOf(d, cost) {
  if (cost.slot) {
    const slot = pickSlot(d.spellcasting, cost.slot);
    return { off: !slot, when: slot ? `after a hit. Rolling with it spends a level ${slot.level} slot, ${ALSO}` : `no slot of level ${cost.slot} or higher left` };
  }
  const pool = d.resources.find((r) => r.name === cost.resource);
  const n = cost.amount || 1;
  return !pool ? { off: false, when: `after a hit. It costs ${n} ${cost.resource}, which this sheet does not count` }
    : pool.current < n ? { off: true, when: `${pool.current ? `needs ${n} ${cost.resource}, and only ${pool.current} is left` : `no ${cost.resource} left`}` }
      : { off: false, when: `after a hit. Rolling with it spends ${n} of the ${pool.current} ${cost.resource} left, ${ALSO}` };
}

/** Pay for the extra dice of one hit: {patch, events}, or {error}. */
export function payExtras(hero, d, extras) {
  let now = hero;
  const events = [];
  const patch = {};
  for (const { cost, name } of extras) {
    if (!cost || (!cost.slot && !d.resources.some((r) => r.name === cost.resource))) continue;
    const slot = cost.slot && pickSlot({ ...d.spellcasting, slotState: now.slotState || {}, ...(d.spellcasting?.pact ? { pact: { ...d.spellcasting.pact, used: now.pactUsed || 0 } } : {}) }, cost.slot);
    const got = !cost.slot ? spendResource(now, d, cost.resource, cost.amount || 1) : slot ? useSlot(now, d, slot.level, { pact: slot.pact }) : { error: 'none' };
    if (got.error) return { error: cost.slot ? `No slot left for ${name}` : `Not enough ${cost.resource} for ${name}` };
    const { events: more, ...spent } = got;
    events.push(...more);
    Object.assign(patch, spent);
    now = { ...now, ...spent };
  }
  return { patch, events };
}

/** Extra dice as rollAttack takes them; without a type of its own, the weapon's. */
export const asDamage = (atk, extras) => extras.map((x) => ({
  dice: x.dice, type: x.type || atk.damageTypes?.[0], source: x.name }));

/** Stances that cost something to enter. Leaving one gives nothing back. */
const STANCE_COST = { rage: { on: 'raging', resource: 'Rage', amount: 1 } };

/** Change a stance: {patch, events}, or {error} when it cannot be paid for. */
export function setStance(hero, d, key, value) {
  const t = d.toggles.find((x) => x.key === key);
  const now = d.toggleState[key] ?? t?.default;
  // One of homebrew says its own price. It is paid for entering it, and not for changing about within it.
  const cost = (Object.hasOwn(STANCE_COST, key) && STANCE_COST[key]) || (t?.cost && { ...t.cost, on: now === t.default ? value : null });
  let paid = { events: [] };
  if (cost && value === cost.on && now !== value && d.resources.some((r) => r.name === cost.resource)) {
    paid = spendResource(hero, d, cost.resource, cost.amount);
    if (paid.error) return { error: d.resources.find((r) => r.name === cost.resource).current > 0 ? `Not enough ${cost.resource}` : `No ${cost.resource} left` };
  }
  return { events: paid.events, patch: { toggles: { ...(hero.toggles || {}), [key]: value },
    ...(paid.resourceState ? { resourceState: paid.resourceState } : {}) } };
}

const TAKES = { bonus: 'a Bonus Action', action: 'an action', magic: 'a Magic action' };
/** What a stance of homebrew asks and when it ends, for under its buttons, or null. The app counts no minutes, and says so. */
export function stanceSays(t) {
  if (!t.cost && !t.action) return null;
  const price = [TAKES[t.action], t.cost && `${t.cost.amount || 1} ${t.cost.resource}`].filter(Boolean).join(' and ');
  return [price && `Entering it takes ${price}.`, t.endsOnRest && 'Switch it off when its time is over. The app counts no minutes, and only a rest ends it by itself.'].filter(Boolean).join(' ') || null;
}

/** Homebrew that a die face sets off: {told: [{text, tone}], events}. */
export function natTriggers(d, nat, rng) {
  const { fired, events } = fireTriggers(d, nat, rng);
  return { events, told: fired.map((f) => (f.unmapped
    ? { text: `${f.trigger.from} triggered (no table mapped)`, tone: 'warn' }
    : { text: `${f.table.name} (${f.n}): ${f.entry?.text}`, tone: 'ok' })) };
}

/** Roll on a homebrew table because somebody pressed its button. */
export function rollTable(table, rng) {
  const res = rollOnTable(table, rng);
  return { ...res, told: [{ text: `${table.name} (${res.n}): ${res.entry?.text}`, tone: 'ok' }] };
}

/**
 * Use a feature's action. Returns {patch, events, told}, or {error} when its
 * price cannot be paid. A price in something this hero has no pool of is not
 * charged: homebrew may name one the app never learned to count.
 */
export function useAction(a, hero, d, rng) {
  let paid = { events: [] };
  if (a.cost?.resource && d.resources.some((r) => r.name === a.cost.resource)) {
    paid = spendResource(hero, d, a.cost.resource, a.cost.amount);
    if (paid.error) return { error: `Not enough ${a.cost.resource}` };
  }
  if (a.mends) return mend(a, hero, d, paid, rng);
  const save = a.save
    ? `: ${String(a.save.ability || 'a').toUpperCase()} save, DC ${a.saveDc ?? 'from the DM'}${a.hits ? `, or ${(a.conditions || []).join(' and ')}` : ''}` : '';
  return {
    patch: paid.resourceState ? { resourceState: paid.resourceState } : {},
    events: [...paid.events, { type: 'homebrew_trigger', payload: { feature: a.name, result: 'used' } }],
    told: [{ text: `${a.name} used${save}`, tone: 'info' }],
  };
}

/** What the hero gives themselves: rolled, written down and said. Temporary Hit Points do not add up. */
function mend(a, hero, d, paid, rng) {
  const got = Math.max(Number(a.min) || 0, roll(a.mends, { rng }).total);
  // Who has no Hit Points written down has all of them: derive() says so, and the sheet shows it.
  const [now, had] = [d.hp.current, Number(hero.hp?.temp) || 0];
  if (a.gives !== 'temp' && now >= d.hp.max) return { error: 'You are at full Hit Points, so nothing was used' };
  const back = Math.min(got, d.hp.max - now);
  const hp = a.gives === 'temp' ? gainTemp(hero, got).hp : { ...hero.hp, current: now + back };
  return {
    patch: { hp, ...(paid.resourceState ? { resourceState: paid.resourceState } : {}), ...(a.gives !== 'temp' && !now && back ? { deathSaves: { successes: 0, failures: 0 } } : {}) },
    events: [...paid.events, { type: 'homebrew_trigger', payload: { feature: a.name, result: 'used' } },
      ...(a.gives === 'temp' ? [] : [{ type: 'healed', payload: { target: d.name, amount: back } }])],
    told: [{ tone: 'ok', text: a.gives === 'temp' ? (had >= got ? `${a.name}: ${got}, and you keep the ${had} you have. Temporary Hit Points do not add up` : `${a.name}: ${got} temporary Hit Points`)
      : `${a.name}: ${back} Hit ${back === 1 ? 'Point' : 'Points'} back` }],
  };
}

const WHEN = { hit: 'After a hit', kill: 'When you bring a foe to 0 Hit Points', turn: 'At the start of your turn', initiative: 'When you roll Initiative',
  bonus: 'As a Bonus Action', action: 'As an action', magic: 'As a Magic action' };
/** What a button of these two kinds does and when, for beside it, or null for any other: its feature has the words. */
export function actionSays(a) {
  if (a.hits) return `After a hit${a.once === false ? '' : ', once a turn'}: ${String(a.save?.ability || '').toUpperCase()} save, DC ${a.saveDc ?? 'from the DM'}, or ${(a.conditions || []).join(' and ')}${(a.conditions || []).every((c) => /^prone$/i.test(c)) ? '' : ' until the end of your next turn'}`;
  return a.mends ? `${WHEN[a.when] || ''}${a.once ? ', once a turn' : ''}: ${a.mends}${a.min && /d/.test(a.mends) ? `, at least ${a.min},` : ''} ${a.gives === 'temp' ? 'temporary Hit Points' : 'Hit Points back'}` : null;
}

/** Who says so: {up, down}, the names for the card. */
export const deathTilt = (d) => ({ up: namesFor(d.advantages, 'save', 'death'), down: namesFor(d.disadvantages, 'save', 'death') });

/** What a hero's rules say of their death saves. `twenty` is the lowest face that counts as a 20. */
export function deathEdge(d) {
  const about = (list) => (list || []).filter((e) => !e.when && readRolls(e.on)?.some((k) => k === 'death' || k === 'save'));
  const [good, bad] = [about(d.advantages), about(d.disadvantages)];
  return { advantage: good.length > 0, disadvantage: bad.length > 0,
    twenty: Math.min(20, ...good.map((e) => Number(e.twentyOn) || 20)) };
}

/**
 * Roll a death save. Exhaustion counts against it like any d20 test, and what
 * is added to every save is added. `mode` is what somebody chose for this roll,
 * on top of the hero's own rules.
 * `rule` is the rule of the table, settingsOf(rules, 'dying'), or nothing for the book.
 */
export function rollDeathSave(d, rng, mode = {}, rule = undefined) {
  const edge = deathEdge(d);
  return { ...(keeps(rule) ? { keep: rule.keep } : {}), ...deathSave(rng, { dc: rule?.dc ?? 10, mod: (d.d20Penalty || 0) + (d.saves?.con?.bonus || 0), twenty: edge.twenty, dice: d.deathDice || [],
    advantage: Boolean(mode.advantage) || edge.advantage,
    disadvantage: Boolean(mode.disadvantage) || edge.disadvantage }) };
}

/**
 * Put a rolled death save on the hero as they are now. `counted` is false
 * when somebody healed them while the die was rolling: there is nothing left
 * to save from, and a natural 20 must not put them back on 1.
 */
export function takeDeathSave(hero, res) {
  if (Number(hero.hp?.current ?? 1) > 0) return { hero, counted: false };
  const ds = hero.deathSaves || {};
  const keep = res.keep ? { keep: res.keep } : {};
  if (res.outcome === 'revive') {
    return { counted: true, hero: { ...hero, hp: { ...hero.hp, current: 1 },
      deathSaves: upAgain({ failures: ds.failures, ...keep }) } };
  }
  return { counted: true, hero: { ...hero, deathSaves: { ...keep,
    successes: Math.min(3, (ds.successes || 0) + res.successes),
    failures: Math.min(3, (ds.failures || 0) + res.failures) } } };
}

/**
 * A die turned a failed death save round: {hero, counted}. Not when somebody's
 * healing has wiped that save out in the meantime.
 */
export function turnDeathSave(hero) {
  const ds = hero.deathSaves || {};
  if (Number(hero.hp?.current ?? 1) > 0 || !(ds.failures > 0)) return { hero, counted: false };
  return { counted: true, hero: { ...hero, deathSaves: { ...ds, failures: ds.failures - 1, successes: Math.min(3, (ds.successes || 0) + 1) } } };
}

/**
 * The class a spell is cast as, with its save DC and attack bonus.
 *
 * The class that granted it, or the one whose list it is on. On the lists of
 * two, the better number: a spell in the book does not say which class
 * prepared it, and a player would prepare it with the better one.
 *
 * A spell from a feat goes by the ability picked for it, unless the hero also
 * has it in their own book.
 */
export function castingFor(d, spell) {
  const casters = (d.saveDcs || []).filter((x) => x.spells);
  const granted = (d.grantedSpells || []).find((s) => s.name === spell.name);
  const from = granted?.className;
  const sc = d.spellcasting;
  if (granted?.ability && ![...(sc?.known || []), ...(sc?.prepared || [])].includes(spell.id)) {
    const gift = sc?.gifts?.find((x) => x.ability === granted.ability);
    if (gift) return gift;
  }
  const mine = casters.filter((x) => x.name === from);
  const listed = mine.length ? mine : casters.filter((x) => (spell.classes || []).includes(x.name) || x.on?.includes(spell.name));
  return listed.sort((a, b) => b.saveDc - a.saveDc)[0] || d.spellcasting;
}

/* ------------------------------------------------------------------ */
/* rests by the rules of the table                                     */
/* ------------------------------------------------------------------ */

/** How many short rests this hero took since the day turned or they last took a long one, out of a log in its order. */
export function shortRestsToday(events, heroId, campaignId = null) {
  let n = 0;
  let before = 0;            // a midnight the DM took back: what was counted until then counts again
  for (const e of events || []) {
    const day = e.type === 'day_advanced' && (!campaignId || !e.campaignId || e.campaignId === campaignId);
    if (day && e.payload?.back) [n, before] = [n + before, 0];
    else if (day) [n, before] = [0, n];
    else if (e.type === 'rest_long' && e.characterId === heroId) [n, before] = [0, 0];
    else if (e.type === 'rest_short' && e.characterId === heroId) n += 1;
  }
  return n;
}

const LASTS = { slow: { short: 'a night', long: 'a week' }, quick: { short: '10 minutes', long: '1 hour' } };

/** What a player is told before such a rest, where the table differs from the book: a list of sentences. */
export function restWords(rest, kind) {
  const lasts = LASTS[rest?.length]?.[kind];
  return [...(lasts ? [`A ${kind} rest takes ${lasts} at this table.`] : []),
    ...(kind === 'long' && rest?.safe ? ['A long rest needs a safe place here. Ask the DM if this is one.'] : [])];
}
