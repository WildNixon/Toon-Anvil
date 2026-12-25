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
  applyDamage, gainTemp, resolveAttack, fireTriggers, rollOnTable, spendResource, deathSave,
} from './engine.js';
import { roll } from './dice.js';
import { howLong, ownPool, take, usedOne } from './items.js';

/**
 * Roll one attack with everything the sheet knows about it.
 *
 * `extraDamage` is [{dice, type, source}]: dice that ride on a hit, and that a
 * critical hit doubles. `target` is {ac, name} when somebody knows it.
 *
 * Returns resolveAttack's answer and `told`, what homebrew set off.
 */
export function rollAttack(atk, d, {
  advantage = false, disadvantage = false, extraDamage = [], target = null, rng,
} = {}) {
  const res = resolveAttack(atk, {
    attackerName: d.name, critRange: atk.critRange || d.critRange || 20,
    advantage: advantage || Boolean(atk.advantage), disadvantage: disadvantage || Boolean(atk.disadvantage),
    extraDamage, target, rng, dice: atk.dice || [],
  });
  const set = natTriggers(d, res.roll.nat, rng);
  // "When you roll a 20 with it, the target must save": for this weapon only.
  const saves = res.hit === false ? [] : (atk.hitSaves || []).filter((s) => !s.nat || res.roll.nat >= s.nat)
    .map((s) => ({ text: `${s.from}: ${saveWords(s)}${s.text || ''}`, tone: 'info' }));
  return { ...res, told: [...set.told, ...saves], events: [...res.events, ...set.events] };
}

const saveWords = (s) => (s.ability ? `${s.ability.toUpperCase()} save, DC ${s.saveDc ?? 'from the DM'}. ` : '');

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
 */
export function extrasFor(d) {
  const out = (d.damageRiders || []).filter((r) => r.dice).map((r) => {
    // An item's dice go by the item: a sword called Frenzy is no barbarian.
    if (r.itemId !== undefined) {
      const left = r.cost ? d.resources.find((p) => p.name === r.cost.resource)?.current ?? 0 : null;
      const when = [r.when, r.oncePerTurn && 'once a turn', r.cost && `spends ${r.cost.amount} of the ${left} left`].filter(Boolean);
      return { key: [r.source, r.itemId, r.dice, r.damageType, r.when].join('|'), name: r.source, dice: r.dice, type: r.damageType || null,
        once: Boolean(r.oncePerTurn || r.cost), when: when.join(', ') || 'on every hit with it',
        always: !when.length, ...(r.cost ? { cost: r.cost, off: left < r.cost.amount } : {}),
        fits: (a) => (r.itemId ? a.itemId === r.itemId : r.attacks !== 'unarmed' || a.kind === 'unarmed') };
    }
    const known = RIDERS[r.source];
    const name = known?.name || r.source || 'Extra damage';
    return { key: name, name, dice: r.dice, type: r.damageType || null, once: Boolean(r.oncePerTurn),
      when: r.oncePerTurn ? 'once a turn' : 'on a hit',
      // What somebody laid on them is in every hit it is for.
      always: r.given, fits: r.weapons === 'any' ? weapon : () => true, ...known };
  });
  const mark = MARKS[d.concentration];
  if (mark) {
    const big = d.concentration === "Hunter's Mark" && d.features.some((f) => f.name === 'Foe Slayer');
    out.push({ key: d.concentration, name: d.concentration, dice: big ? '1d10' : '1d6', once: false,
      always: false, fits: () => true, ...mark });
  }
  return out;
}

/** Extra dice as rollAttack takes them; without a type of its own, the weapon's. */
export const asDamage = (atk, extras) => extras.map((x) => ({
  dice: x.dice, type: x.type || atk.damageTypes?.[0], source: x.name }));

/** Stances that cost something to enter. Leaving one gives nothing back. */
const STANCE_COST = { rage: { on: 'raging', resource: 'Rage', amount: 1 } };

/** Change a stance: {patch, events}, or {error} when it cannot be paid for. */
export function setStance(hero, d, key, value) {
  const now = d.toggleState[key] ?? d.toggles.find((t) => t.key === key)?.default;
  const cost = STANCE_COST[key];
  let paid = { events: [] };
  if (cost && value === cost.on && now !== value && d.resources.some((r) => r.name === cost.resource)) {
    paid = spendResource(hero, d, cost.resource, cost.amount);
    if (paid.error) return { error: `No ${cost.resource} left` };
  }
  return { events: paid.events, patch: { toggles: { ...(hero.toggles || {}), [key]: value },
    ...(paid.resourceState ? { resourceState: paid.resourceState } : {}) } };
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
  // A jar with doses left in it stays, and so does one that fills itself again.
  const jar = a.consumes && paid.resourceState && ownPool(hero.inventory, a.itemId, a.cost.resource);
  const stays = jar && (paid.resourceState[a.cost.resource] > 0 || jar.recharge !== 'days');
  const used = a.consumes || a.lays ? useThing(a, hero, stays) : { patch: {}, told: [] };
  if (used.error) return used;
  if (jar && !stays) paid.resourceState = Object.fromEntries(Object.entries(paid.resourceState).filter(([k]) => k !== a.cost.resource));
  // "If you expend the last charge, roll a d20. On a 1" it is gone. Said, and
  // left to the table: nobody's staff is thrown away by a button.
  const last = a.lastCharge && paid.resourceState?.[a.cost?.resource] === 0 ? roll('1d20', { rng }).total : null;
  // Drunk or used by whoever has it. For somebody else the DM gives the points by hand.
  let hp = null;
  const good = [];
  const got = [];
  if (a.heals) {
    const { total } = roll(a.heals, { rng });
    const res = applyDamage({ hp: d.hp, hpMax: d.hp.max, temp: d.hp.temp }, total, { name: d.name });
    hp = { ...hero.hp, current: res.hp };
    good.push(...res.events);
    got.push({ text: `${a.heals}: ${total} hit points back`, tone: 'ok' });
  }
  if (a.temp) {
    hp = gainTemp({ hp: hp || hero.hp }, a.temp).hp;
    got.push({ text: `${a.temp} temporary hit points. They do not add to others: the higher counts`, tone: 'ok' });
  }
  const save = a.save
    ? `: ${String(a.save.ability || 'a').toUpperCase()} save, DC ${a.saveDc ?? 'from the DM'}` : '';
  return {
    patch: { ...(paid.resourceState ? { resourceState: paid.resourceState } : {}), ...used.patch, ...(hp ? { hp } : {}) },
    events: [...paid.events, ...good, { type: 'homebrew_trigger', payload: { feature: a.name, result: 'used' } }],
    told: [{ text: `${a.name} used${save}`, tone: 'info' }, ...got, ...used.told,
      ...(last ? [{ text: `The last charge: a ${last} on the d20. ${last === 1 ? a.lastCharge : 'It holds'}`, tone: last === 1 ? 'bad' : 'ok' }] : [])],
  };
}

/** Eat it, break it, put it on: one fewer in the pack, and what it does for a time. */
function useThing(a, hero, stays = false) {
  const pack = hero.inventory || [];
  if (a.consumes && !pack.some((i) => i.id === a.itemId)) return { error: `No ${a.from || a.name} left` };
  const patch = a.consumes && !stays ? { inventory: usedOne(pack, a.itemId) } : {};
  if (!a.lays) return { patch, told: [] };
  patch.taken = take(hero, a.from || a.name, a.lays);
  const now = patch.taken.at(-1);
  return { patch, told: [{ text: `${now.name} works for ${howLong(now.minutes)}`, tone: 'ok' }] };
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
 */
export function rollDeathSave(d, rng, mode = {}) {
  const edge = deathEdge(d);
  return deathSave(rng, { mod: (d.d20Penalty || 0) + (d.saves?.con?.bonus || 0), twenty: edge.twenty, dice: d.deathDice || [],
    advantage: Boolean(mode.advantage) || edge.advantage,
    disadvantage: Boolean(mode.disadvantage) || edge.disadvantage });
}

/**
 * Put a rolled death save on the hero as they are now. `counted` is false
 * when somebody healed them while the die was rolling: there is nothing left
 * to save from, and a natural 20 must not put them back on 1.
 */
export function takeDeathSave(hero, res) {
  if (Number(hero.hp?.current ?? 1) > 0) return { hero, counted: false };
  if (res.outcome === 'revive') {
    return { counted: true, hero: { ...hero, hp: { ...hero.hp, current: 1 },
      deathSaves: { successes: 0, failures: 0 } } };
  }
  const ds = hero.deathSaves || {};
  return { counted: true, hero: { ...hero, deathSaves: {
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
  const listed = mine.length ? mine : casters.filter((x) => (spell.classes || []).includes(x.name));
  return listed.sort((a, b) => b.saveDc - a.saveDc)[0] || d.spellcasting;
}
