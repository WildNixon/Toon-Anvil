/**
 * What an item changes for one hero, worked out exactly from their sheet with
 * it and without it. No dice are rolled here, and nothing is said of a rule
 * that changes no number of a fight: that is what the `left` list is for.
 */

import { average, parse } from '../core/dice.js';
import { derive } from '../core/derive.js';
import { ruled } from '../core/items.js';
import { extrasFor } from '../core/heroacts.js';
import { carry } from '../modes/shop/stock.js';
import { forge, madeOn } from '../modes/shop/magic.js';

/** The armour class and the bonus to hit of a usual foe, by the level of the hero. Ours: about the middle of the official monsters of that challenge. */
const foeAt = (level) => (level < 5 ? { ac: 13, hits: 5 } : level < 9 ? { ac: 15, hits: 7 } : level < 13 ? { ac: 17, hits: 10 } : level < 17 ? { ac: 18, hits: 11 } : { ac: 19, hits: 14 });

const clamp = (n) => Math.min(1, Math.max(0, n));

/** {hit, crit}: the chances of one attack against an armour class. */
export function chancesOf(atk, ac) {
  const crit = (21 - (atk.critRange || 20)) / 20;
  const hit = Math.max(crit, clamp((21 + atk.attackBonus - ac) / 20));
  const one = Math.min(0.95, hit);         // a 1 always misses
  const up = atk.advantage && !atk.disadvantage;
  const down = atk.disadvantage && !atk.advantage;
  const of = (p) => (up ? 1 - (1 - p) ** 2 : down ? p ** 2 : p);
  return { hit: of(one), crit: of(crit) };
}

/** The mean of dice and a bonus that cannot go below nothing. */
function meanOf(dice, bonus) {
  const mean = average(dice);
  return bonus < 0 ? Math.max(0, mean + bonus) : mean + bonus;
}

/** The damage of one attack, misses and critical hits counted. Extra dice that wait for a tick are not in it. */
export function perAttack(atk, d, ac) {
  const { hit, crit } = chancesOf(atk, ac);
  const extra = extrasFor(d).filter((x) => x.always && x.fits(atk));
  const dice = (x) => { try { return average(x); } catch { return 0; } };
  // A critical hit rolls the dice again, and adds nothing else twice.
  const again = (x) => { try { return average(x) - parse(x).flat; } catch { return 0; } };
  return hit * (meanOf(atk.damage, atk.damageBonus || 0) + extra.reduce((n, x) => n + dice(x.dice), 0))
    + crit * (again(atk.damage) + extra.reduce((n, x) => n + again(x.dice), 0));
}

const perRound = (atk, d, ac) => perAttack(atk, d, ac) * (atk.perAction || 1);
const best = (d, ac) => [...d.attacks].sort((a, b) => perRound(b, d, ac) - perRound(a, d, ac))[0];

/** The hero with it on, and as they are. A weapon or armour is compared with the plain one it is made of. */
function pair(record, hero, sources, equipment) {
  const made = madeOn(record, equipment);
  const pack = (hero.inventory || []).map((i) => ({ ...i }));
  // One they have already is not worn twice.
  const same = (i) => (i.from ? i.from === (record.shadowed || record.id) : i.inBook ? i.inBook === record.inBook : i.magic === record.name || i.name === record.name);
  const others = pack.filter((i) => !same(i));
  if (made) {
    const fits = (i) => i.equipped && made.bases.some((b) => b.name === (i.base || i.name));
    const own = pack.find((i) => same(i) && fits(i)) || others.find(fits);
    const base = made.bases.find((b) => b.name === (own?.base || own?.name)) || made.bases[0];
    const plain = { ...base, kind: made.what === 'weapon' ? 'weapon' : 'armor', id: 'measured', equipped: true };
    const shield = /^shield/i.test(base.category || '');
    // One suit, one shield: the measured one takes the place of theirs.
    const rest = others.filter((i) => i !== own && !(i.equipped && i.kind === 'armor' && plain.kind === 'armor' && /^shield/i.test(i.category || '') === shield));
    const magic = { ...forge({ ...record, inBook: undefined }, base, made), id: 'measured', equipped: true, attuned: true };
    return { before: derive({ ...hero, inventory: [...rest, plain] }, sources), after: derive({ ...hero, inventory: [...rest, magic] }, sources),
      weapon: made.what === 'weapon' && base.name, plain: made.what !== 'weapon' && { name: base.name, now: derive(hero, sources).ac } };
  }
  const item = { ...carry({ ...record, kind: 'magic', itemKind: record.kind }), ...ruled({ ...record, custom: true }), id: 'measured', equipped: true, attuned: true };
  return { before: derive({ ...hero, inventory: others }, sources), after: derive({ ...hero, inventory: [...others, item] }, sources), weapon: null };
}

const NAMES = { str: 'Strength', dex: 'Dexterity', con: 'Constitution', int: 'Intelligence', wis: 'Wisdom', cha: 'Charisma' };
const percent = (n) => `${Math.round(n * 100)}%`;
const signed = (n) => (n > 0 ? `+${n}` : String(n));

/**
 * {lines: words[], hit?, damage?, hurt?}: what changes in a fight, `lines` as
 * they are read out. `damage` is the share that is added, 0.16 for 16%.
 */
export function measure(record, hero, { sources, equipment }) {
  const { before, after, weapon, plain } = pair({ ...record, curseTold: true }, hero, sources, equipment);
  const foe = foeAt(before.level || (hero.classes || []).reduce((n, c) => n + (c.level || 0), 0));
  const out = { lines: [], foe };
  const mine = (d) => (weapon ? d.attacks.find((a) => a.itemId === 'measured') : best(d, foe.ac));
  const [a, b] = [mine(before), mine(after)];
  if (a && b) {
    const [was, now] = [chancesOf(a, foe.ac).hit, chancesOf(b, foe.ac).hit];
    const [d0, d1] = [perRound(a, before, foe.ac), perRound(b, after, foe.ac)];
    if (Math.abs(was - now) > 0.004 || Math.abs(d0 - d1) > 0.01) {
      Object.assign(out, { hit: [was, now], damage: d0 ? d1 / d0 - 1 : 0, round: [d0, d1] });
      const more = Math.round(out.damage * 100);
      out.lines.push(`${b.name} hits ${percent(now)}${Math.abs(was - now) > 0.004 ? ` instead of ${percent(was)}` : ' of the time, as before'}${more ? `, about ${Math.abs(more)}% ${more > 0 ? 'more' : 'less'} damage` : ''}`);
    }
  }
  if (before.ac !== after.ac) {
    const struck = (ac) => clamp(Math.min(0.95, Math.max(0.05, (21 + foe.hits - ac) / 20)));
    out.hurt = [struck(before.ac), struck(after.ac)];
    const [was, now] = out.hurt.map(percent);
    const than = plain ? ` with a plain ${plain.name}${plain.now === before.ac || plain.now === after.ac ? '' : ` (${plain.now} as they are now)`}` : '';
    out.lines.push(`armour class ${after.ac} instead of ${before.ac}${than}, ${was === now ? `and a usual foe still hits ${now}` : `so a usual foe hits ${now} instead of ${was}`}`);
  }
  if (before.hp.max !== after.hp.max) out.lines.push(`${after.hp.max} hit points instead of ${before.hp.max}`);
  const saves = Object.keys(NAMES).map((k) => [k, after.saves[k].mod - before.saves[k].mod, after.saves[k].advantage && !before.saves[k].advantage]);
  const flat = saves[0][1];
  if (flat && saves.every(([, n]) => n === flat)) out.lines.push(`${signed(flat)} to every saving throw`);
  else for (const [k, n] of saves) if (n) out.lines.push(`${signed(n)} to ${NAMES[k]} saves`);
  for (const [k, , up] of saves) if (up) out.lines.push(`advantage on ${NAMES[k]} saves`);
  const [s0, s1] = [before.spellcasting, after.spellcasting];
  if (s0 && s1 && s1.saveDc !== s0.saveDc) out.lines.push(`spell save DC ${s1.saveDc} instead of ${s0.saveDc}`);
  if (s0 && s1 && s1.attackBonus !== s0.attackBonus) out.lines.push(`${signed(s1.attackBonus)} instead of ${signed(s0.attackBonus)} to spell attacks`);
  for (const [word, key] of [['resistance to', 'resistances'], ['immunity to', 'immunities'], ['vulnerability to', 'vulnerabilities']]) {
    const more = (after[key] || []).filter((x) => !(before[key] || []).includes(x));
    if (more.length) out.lines.push(`${word} ${more.join(', ')}`);
  }
  return out;
}

/** Two heroes for whoever has none yet, plainly built. */
export const SAMPLES = {
  fighter: (level) => ({ id: 'sample-fighter', name: `a level ${level} fighter`, classes: [{ class: 'fighter', level }], hp: {}, abilities: { str: level > 7 ? 20 : level > 3 ? 18 : 17, dex: 12, con: 14, int: 10, wis: 12, cha: 10 },
    inventory: [{ id: 's1', name: 'Longsword', kind: 'weapon', category: 'Martial Melee Weapons', damage: '1d8 Slashing', properties: 'Versatile (1d10)', equipped: true }] }),
  wizard: (level) => ({ id: 'sample-wizard', name: `a level ${level} wizard`, classes: [{ class: 'wizard', level }], hp: {}, abilities: { str: 8, dex: 14, con: 14, int: level > 7 ? 20 : level > 3 ? 18 : 17, wis: 12, cha: 10 },
    inventory: [{ id: 's1', name: 'Quarterstaff', kind: 'weapon', category: 'Simple Melee Weapons', damage: '1d6 Bludgeoning', properties: 'Versatile (1d8)', equipped: true }] }),
};
