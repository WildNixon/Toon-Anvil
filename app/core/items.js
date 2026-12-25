/**
 * What the things a hero carries do.
 *
 * An item's rules are `effects`, the same rules a feature has (homebrew/effects.js
 * lists them), written on the item itself when it is given out. They are a copy
 * on purpose: an adventure's items are the DM's alone, so a player's phone could
 * not look them up. derive() takes them in like every other source.
 *
 * Pure: a pack in, a pack out. Nothing here draws or saves.
 */

const dict = (x) => Boolean(x) && typeof x === 'object' && !Array.isArray(x);
const list = (x) => Array.isArray(x);
const line = (x) => typeof x === 'string' && x.trim() !== '';
const number = (x) => typeof x === 'number' && Number.isFinite(x);
const DICE = /^[1-9]\d?d[1-9]\d{0,2}(?:\s*[+-]\s*\d+)?$/i;
const amount = (e) => number(e.value) || line(e.value);

/** Rules about the weapon they are written on, and about no other. */
export const OF_WEAPON = ['attack_bonus', 'damage_bonus', 'damage_rider', 'crit_range', 'weapon_change', 'hit_save'];

/**
 * What each rule needs for derive() to survive it. A pack can come from
 * anywhere, and one odd item must not take the whole sheet down. What is not
 * named here does nothing on an item.
 */
const NEEDS = {
  ac_bonus: amount, save_bonus: (e) => amount(e) && (!e.abilities || list(e.abilities)), check_bonus: amount, attack_bonus: amount, damage_bonus: amount,
  spell_dc: amount, spell_attack: amount, speed_bonus: amount, hp_max: amount, initiative_bonus: amount,
  skill_bonus: (e) => amount(e) && list(e.skills),
  ability_set: (e) => line(e.ability) && number(e.value),
  ability_change: (e) => line(e.ability) && number(e.value) && (e.limit === undefined || e.limit === null || number(e.limit)),
  ac_formula: (e) => number(e.base), unarmed_strike: (e) => line(e.die),
  resistance: (e) => list(e.types), immunity: (e) => list(e.types), vulnerability: (e) => list(e.types),
  condition_immunity: (e) => list(e.conditions),
  speed_grant: (e) => line(e.mode) && (number(e.value) || e.value === 'equal'),
  proficiency: (e) => line(e.kind) && list(e.values) && e.values.every(line),
  advantage_rule: (e) => line(e.on),
  toggle: (e) => line(e.key) && list(e.options) && e.options.every(dict),
  damage_rider: (e) => DICE.test(e.dice),
  crit_range: (e) => number(e.range) && e.range >= 2,
  weapon_change: () => true, hit_save: (e) => line(e.text) || line(e.ability),
  resource: (e) => line(e.name) && amount({ value: e.max }),
  action_option: (e) => line(e.name) && (!e.heals || DICE.test(e.heals)) && (!e.cost || (dict(e.cost) && line(e.cost.resource) && number(e.cost.amount)))
    && (!e.lays || (dict(e.lays) && list(e.lays.effects))),
  reaction_option: (e) => line(e.name),
  roll_table: (e) => line(e.name) && list(e.entries) && e.entries.every(dict),
};

/** The rules on it that can be read. */
export const rulesOn = (item) => (list(item?.effects) ? item.effects : [])
  .filter((e) => dict(e) && Object.hasOwn(NEEDS, e.type) && NEEDS[e.type](e));

const isWeapon = (item) => item.kind === 'weapon';
/** A staff that says it is a weapon as well. */
const AS_WEAPON = /\b(?:wielded|functions) as a magic (?:quarterstaff|club|greatclub|mace|spear|dagger|javelin|handaxe|flail|warhammer|battleaxe|shortsword|longsword)\b/i;
/** A magic weapon nobody has yet said the make of: its rules have nothing to be on. */
export const needsMaking = (item) => Boolean(item) && !isWeapon(item) && item.kind !== 'armor'
  && (/^weapon\b/i.test(item.itemKind || '') || AS_WEAPON.test(item.text || ''));

/** 'equip', 'attune' or 'on': what is still to be done before its rules count. */
export function itemState(item) {
  if (item.attunement && !item.attuned) return item.equipped ? 'attune' : 'equip';
  return item.equipped ? 'on' : 'equip';
}

/** What is eaten, drunk or broken is used out of the pack: nobody wears a potato. */
const fromPack = (rules) => {
  const uses = rules.filter((e) => e.type === 'action_option' && e.consumes);
  const paid = new Set(uses.map((e) => e.cost?.resource).filter(Boolean));
  return rules.filter((e) => uses.includes(e) || (e.type === 'resource' && paid.has(e.name)));
};

const canon = (e) => JSON.stringify(Object.keys(e).sort().map((k) => [k, e[k]]));

/** Every thing with rules: {item, id, every, pools, called}, `called` the name a pool of it goes by on the sheet. */
function withRules(inventory) {
  const names = new Map();
  return (list(inventory) ? inventory : []).flatMap((item, at) => {
    const every = dict(item) && line(item.name) ? rulesOn(item) : [];
    if (!every.length) return [];
    const copy = (names.get(item.name) || 0) + 1;
    names.set(item.name, copy);
    const pools = every.filter((e) => e.type === 'resource').map((e) => e.name);
    return [{ item, id: item.id || `at-${at}`, every, pools,
      called: (pool) => (pools.includes(pool) ? `${item.name}${copy > 1 ? ` (${copy})` : ''}: ${pool}` : pool) }];
  });
}

/**
 * The hero after a change to the pack, with every thing's charges still its own.
 * They are kept by name, and a name can pass to another: the first of two wands
 * is dropped, or a wand gets a new name. What has left takes its count along,
 * so that the next one of that name is full. tools/trading.py does the same.
 */
export function settleCharges(before, after) {
  if (!dict(after?.resourceState) || !dict(before)) return after;
  const [was, now] = [withRules(before.inventory), withRules(after.inventory)];
  const keys = (things) => JSON.stringify(things.map((t) => [t.id, t.pools.map(t.called)]));
  if (keys(was) === keys(now)) return after;
  const state = { ...after.resourceState };
  const left = new Map(was.map((t) => [t.id, t.pools.map((p) => {
    const n = state[t.called(p)];
    delete state[t.called(p)];
    return [p, n];
  })]));
  for (const t of now) {
    const had = left.get(t.id) || [];
    t.pools.forEach((p, i) => {
      const own = had.find(([name]) => name === p) || (had.length === t.pools.length && !t.pools.includes(had[i][0]) ? had[i] : null);
      if (own && own[1] !== undefined) state[t.called(p)] = own[1];
    });
  }
  return { ...after, resourceState: state };
}

/**
 * Things that change hands take what is left in them along, or an empty wand
 * would be full after a visit to the chest. `from` is the giver as they were,
 * `left` as they are now, `pairs` what each thing was called and is called.
 */
export function chargesAlong(from, left, to, pairs) {
  if (!dict(from?.resourceState) || !dict(to)) return to;
  const [was, now] = [withRules(from.inventory), withRules(to.inventory)];
  const stays = new Set((list(left?.inventory) ? left.inventory : []).map((i) => i?.id));
  const state = {};
  for (const [a, b] of pairs) {
    const [t, n] = [was.find((x) => x.id === a), now.find((x) => x.id === b)];
    if (stays.has(a) || !t || !n) continue;       // one off a stack is a full one
    for (const p of t.pools) if (n.pools.includes(p) && from.resourceState[t.called(p)] !== undefined) state[n.called(p)] = from.resourceState[t.called(p)];
  }
  return Object.keys(state).length ? { ...to, resourceState: { ...(to.resourceState || {}), ...state } } : to;
}

/** The pool of the thing itself that a price is paid from: {recharge}, or null. */
export function ownPool(inventory, id, resource) {
  const t = withRules(inventory).find((x) => x.id === id);
  return t?.every.find((e) => e.type === 'resource' && t.called(e.name) === resource) || null;
}

/**
 * The things whose rules count now, in the shape derive() collects from.
 *
 * The same thing twice does not add up, but a second blade of one name still
 * has its own dice, and a second wand its own charges. Charges are kept by
 * name, so each pool is called after its item: two wands are two pools.
 * `all` is every thing in the pack, worn or not, for what a night gives back.
 */
export function wornItems(inventory, { all = false } = {}) {
  const seen = new Set();
  const out = [];
  for (const { item, id, every, called } of withRules(inventory)) {
    const on = all || itemState(item) === 'on';
    const thing = { id, weapon: isWeapon(item) };
    const effects = (on ? every : fromPack(every))
      .filter((e) => !(needsMaking(item) && OF_WEAPON.includes(e.type)) && (thing.weapon || !['weapon_change', 'hit_save'].includes(e.type)))
      .filter((e) => {
        if (e.type === 'resource' || (thing.weapon && OF_WEAPON.includes(e.type))) return true;
        const key = `${item.name}|${canon(e)}`;
        return seen.has(key) ? false : Boolean(seen.add(key));
      })
      .map((e) => ({ ...e,
        ...(e.type === 'resource' ? { name: called(e.name) } : {}),
        ...(e.cost ? { cost: { ...e.cost, resource: called(e.cost.resource) } } : {}) }));
    if (effects.length) out.push({ id: `item:${thing.id}`, name: item.name, origin: 'Item', item: thing, effects });
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* eaten, drunk, and still working                                     */
/* ------------------------------------------------------------------ */

/** What they took that still works: {id, name, minutes, effects}, with rules like an item's. */
export const takenNow = (hero) => (list(hero?.taken) ? hero.taken : []).filter((t) => dict(t) && line(t.name) && number(t.minutes) && t.minutes > 0);

export const asTaken = (hero) => takenNow(hero).map((t) => ({ id: `taken:${t.id}`, name: t.name, origin: 'Taken',
  item: { id: null, weapon: false }, effects: rulesOn(t) }));

/** Another one of the same: the longer time counts, or with `adds` the two together. */
export function take(hero, name, { minutes, adds = false, effects }) {
  // Two powers of one ring are two things. The same one again goes on longer.
  const same = (list(effects) ? effects : []).map(canon).join();
  const had = takenNow(hero).find((t) => t.name === name && rulesOn(t).map(canon).join() === same);
  const time = Math.max(1, Math.trunc(Number(minutes)) || 1);
  const now = { id: had?.id || `t-${Math.random().toString(36).slice(2, 9)}`, name, effects,
    minutes: had ? (adds ? had.minutes + time : Math.max(had.minutes, time)) : time };
  return [...takenNow(hero).filter((t) => t !== had), now];
}

/** After so many minutes: what still works. */
export const later = (hero, minutes) => takenNow(hero).map((t) => ({ ...t, minutes: t.minutes - minutes })).filter((t) => t.minutes > 0);

/** "3 hours", "1 minute" */
export function howLong(minutes) {
  const [n, word] = minutes >= 1440 && minutes % 1440 === 0 ? [minutes / 1440, 'day']
    : minutes >= 60 ? [Math.round(minutes / 6) / 10, 'hour'] : [minutes, 'minute'];
  return `${n} ${word}${n === 1 ? '' : 's'}`;
}

/** One fewer in the pack; the last one is gone from it. */
export const usedOne = (inventory, id) => inventory.flatMap((i) => (i.id !== id ? [i]
  : (Number(i.qty) || 1) > 1 ? [{ ...i, qty: i.qty - 1 }] : []));

/* ------------------------------------------------------------------ */
/* dawn                                                                */
/* ------------------------------------------------------------------ */

/**
 * The charges after a night, for longRest(). The app has no clock for dawn, so
 * a long rest brings it. "Regains 1d3" is rolled; a pool with no dice is full;
 * one that takes days is left for somebody to put back by hand.
 * {state, back: [{name, n}]}, where `state` holds only the pools not yet full.
 */
export function atDawn(hero, rollDice) {
  const state = {};
  const back = [];
  for (const e of wornItems(hero.inventory, { all: true }).flatMap((f) => f.effects).filter((x) => x.type === 'resource')) {
    const now = hero.resourceState?.[e.name];
    if (!Number.isFinite(now)) continue;
    const max = Number(e.max);
    if (e.recharge === 'days') { state[e.name] = now; continue; }
    if (!e.regain || !DICE.test(e.regain) || !Number.isFinite(max)) continue;
    const after = Math.min(max, now + Math.max(0, rollDice(e.regain)));
    if (after < max) state[e.name] = after;
    if (after > now) back.push({ name: e.name, n: after - now });
  }
  return { state, back };
}

/* ------------------------------------------------------------------ */
/* from the library into a pack                                        */
/* ------------------------------------------------------------------ */

/**
 * The book's magic items with their rules. The words are as printed, in a file
 * of their own that is made anew from the book; the rules (item-effects.json)
 * were read from them one by one. `inBook` says which entry a thing in a pack is.
 */
export const withBookRules = (items, rules) => items.map((m) => {
  const curse = /(?:^|\n)(_Curse\._[\s\S]*)$/.exec(m.text || '')?.[1];
  const effects = rules?.[m.id];
  return { ...m, inBook: m.id, ...(curse ? { curse } : {}), ...(list(effects) && effects.length ? { effects } : {}) };
});

/** Which entry of the book a thing in a pack is, or null. One of the DM's own is none. */
export function bookEntry(item, items) {
  if (!item || item.from || item.homebrew) return null;
  const book = items.filter((m) => m.inBook && !m.custom);
  return book.find((m) => m.inBook === item.inBook) || (item.inBook ? null : book.find((m) => m.name === (item.magic || item.name))) || null;
}

/** Given out before the app knew what the book's items do: it has neither words nor rules. */
export const isBare = (item) => (item?.kind === 'magic' || Boolean(item?.magic) || /^potion of healing\b/i.test(item?.name || '')) && !item.text && !item.effects;

/** The thing in the pack with the words and rules of its entry; `told` with those of the curse too. */
export function asInBook(item, entry, { told = false } = {}) {
  const { text, effects, ...rest } = item;
  return { ...rest, ...ruled({ ...entry, curseTold: told }) };
}

/**
 * What goes along from a library entry when it is given out. A curse stays
 * behind unless the DM has said it: everybody at the table can read a hero's
 * pack. `itemKind` keeps "Weapon (longsword)", since a pack's own `kind` is a code.
 */
export function ruled(entry) {
  const rules = rulesOn(entry);
  // `from`: it is a copy already, as a shop has it on the shelf.
  if (!entry?.custom && !entry?.from && !entry?.inBook && !rules.length && !entry?.itemKind) return {};
  const told = !entry.curse || entry.curseTold;
  const plain = entry.itemKind || entry.kind;
  // The book says "Weapon" and, beside it, "Longsword".
  const kind = entry.qualifier && plain && !plain.includes('(') ? `${plain} (${entry.qualifier})` : plain;
  // In a book the curse is a part of the words. In an entry of the DM's it stands apart.
  const inside = Boolean(entry.curse) && String(entry.text || '').includes(entry.curse);
  const words = !entry.curse || told === inside ? entry.text : told ? `${entry.text}\n${entry.curse}` : inside ? entry.text.replace(entry.curse, '').trim() : entry.text;
  return structuredClone({
    // Which entry it was, so that a change to the entry finds its copies.
    // By the id it is saved under: the list calls it "-custom" when a book has that id.
    ...(entry.from || (entry.custom && entry.id) ? { from: entry.from || entry.shadowed || entry.id } : {}),
    ...(entry.inBook && !entry.custom ? { inBook: entry.inBook } : {}),
    ...(words ? { text: words } : {}),
    ...(entry.attunementNote ? { attunementNote: entry.attunementNote } : {}),
    ...(/^(?:weapon|armou?r)\b/i.test(kind || '') && !/^(?:weapon|armor)$/.test(kind) ? { itemKind: kind, ...(number(entry.bonus) ? { bonus: entry.bonus } : {}) } : {}),
    ...(rules.length ? { effects: rules.filter((e) => told || !e.curse) } : {}),
  });
}
