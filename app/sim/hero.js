/**
 * A hero who grows as heroes do, for the written campaign: higher abilities,
 * better armour, plain items of +1 to +3. The first campaign (campaign.js) has
 * a hero with starting kit and starting abilities for twenty levels, and stays
 * as it is.
 *
 * What is given is the same worth for every class. All of it stands in the
 * campaign's file, under `hero`.
 */

import { derive } from '../core/derive.js';
import { STANDARD_ARRAY } from '../core/rules2024.js';
import { makeCharacter, ownClass, PRIORITY } from './newhero.js';
import { chosen, pointsOf, priorityOf, takesShield, withOwnRules } from './ownhero.js';

const step = (table, level) => (table || []).filter(([from]) => from <= level).at(-1)?.[1] || 0;

/** The six scores at this level, for the order in which this hero cares for them. */
export function abilitiesAt(priority, level, grows, increaseAt = grows.increaseAt) {
  const scores = Object.fromEntries(priority.map((ab, i) => [ab, STANDARD_ARRAY[i]]));
  grows.background.forEach((n, i) => { scores[priority[i]] += n; });
  let left = increaseAt.filter((l) => l <= level).length * grows.increase + (level >= grows.epicAt ? grows.epic : 0);
  for (const ab of priority) {
    const more = Math.min(left, Math.max(0, grows.most - scores[ab]));
    scores[ab] += more;
    left -= more;
  }
  return scores;
}

/**
 * `fit` is given each sheet and gives back the one that is played (fitted.js).
 *
 * @returns {{ character, classDef, sources, own, to(level), sheet(), sync() }}
 *   to(level)   the hero grown to this level, whole and rested
 *   sheet()     the sheet as the stances stand. It is worked out once for each
 *               level and each set of stances; what is spent is written on it,
 *               so nobody else may keep it
 */
export function heroOf({ classId, subclassId, sources: rules, campaign, spells, mechanics, fit = (sheet) => sheet }) {
  const own = ownClass(classId, rules);
  const sources = own ? withOwnRules(rules, own) : rules;
  const classDef = (sources.classes || []).find((c) => c.id === classId);
  const sub = own && (sources.homebrew || []).find((h) => h.id === subclassId);
  const priority = own ? priorityOf(own, sub) : PRIORITY[classId];
  const grows = campaign.hero;
  const kit = (name) => (sources.equipment?.armor || []).find((a) => a.name === name);
  const character = makeCharacter(classId, subclassId, 1, sources);
  const wears = (a) => ({ id: `a-${a.id}`, name: a.name, kind: 'armor', qty: 1, equipped: true, ac: a.ac, category: a.category, weight: a.weight });
  // What the class lets them choose, and a weapon they are trained with where the first kit has another.
  character.choices = { ...character.choices, ...grows.choices?.[classId] };
  const arm = grows.weapon?.[classId] && (sources.equipment?.weapons || []).find((w) => w.name === grows.weapon[classId]);
  if (arm) character.inventory = character.inventory.map((i) => (i.kind === 'weapon' ? { ...i, id: `w-${arm.id}`, name: arm.name, damage: arm.damage, properties: arm.properties, mastery: arm.mastery, category: arm.category, weight: arm.weight } : i));
  const shield = (own ? takesShield(own, sub, character.inventory.find((i) => i.kind === 'weapon')) : grows.shield.includes(classId)) && kit('Shield');
  if (shield) character.inventory.push(wears(shield));
  const hasMageArmor = (classDef?.spellList || []).some((s) => s.name === 'Mage Armor');

  // A Fighter and a Rogue get more increases than the others: the class says at which levels.
  const said = derive({ ...character, classes: [{ ...character.classes[0], level: 18 }] }, sources).choices.map((c) => Number(/^feat:.*:(\d+)$/.exec(c.key)?.[1])).filter(Boolean);
  const increaseAt = said.length ? said : grows.increaseAt;

  let kept = new Map();
  let level = 1;
  const hero = { character, classDef, sources, own: null, mageArmor: false };

  const make = () => {
    const sheet = fit(derive(character, sources));
    // A plain item for whatever they fight with, and one that guards.
    const strike = step(grows.strike, level);
    const guard = step(grows.guard, level);
    for (const a of sheet.attacks) { a.attackBonus += strike; a.damageBonus = (a.damageBonus || 0) + strike; }
    if (sheet.spellcasting) { sheet.spellcasting.saveDc += strike; sheet.spellcasting.attackBonus += strike; }
    for (const a of sheet.actions) if (a.saveDc) a.saveDc += strike;
    const bare = !character.inventory.some((i) => i.kind === 'armor' && i.name !== 'Shield');
    // In place of what the armour class is worked out from; what is added to it stays.
    const mage = 13 + sheet.mods.dex + sheet.ac - Math.max(...sheet.acOptions.map((o) => o.value));
    hero.mageArmor = Boolean(bare && hasMageArmor && sheet.spellcasting?.slots?.[0] && mage > sheet.ac);
    if (hero.mageArmor) sheet.ac = mage;
    sheet.ac += guard;
    for (const s of Object.values(sheet.saves)) s.mod += guard;
    return sheet;
  };

  /** What was spent, written on a sheet that was worked out before it. */
  hero.sync = (sheet = hero.sheet()) => {
    for (const r of sheet.resources) r.current = Math.max(0, Math.min(r.max, character.resourceState?.[r.name] ?? r.max));
    if (sheet.spellcasting) {
      sheet.spellcasting.slotState = character.slotState;
      if (sheet.spellcasting.pact) sheet.spellcasting.pact.used = character.pactUsed || 0;
    }
    for (const p of sheet.hitDice.pools || []) p.left = Math.max(0, p.max - (character.hitDice?.spent?.[p.class] || 0));
    sheet.hp.current = character.hp.current;
    sheet.hp.temp = character.hp.temp || 0;
    return sheet;
  };
  hero.sheet = () => {
    const key = JSON.stringify(character.toggles || {});
    let sheet = kept.get(key);
    if (!sheet) kept.set(key, sheet = make());
    return sheet;
  };
  hero.to = (next) => {
    level = next;
    kept = new Map();
    Object.assign(character, { classes: [{ ...character.classes[0], level }], abilities: abilitiesAt(priority, level, grows, increaseAt),
      slotState: {}, resourceState: {}, pactUsed: 0, toggles: {}, hitDice: { die: classDef?.hitDie || 8, remaining: level, spent: {} } });
    character.inventory = character.inventory.map((i) => {
      let now = i;
      for (const [from, to, at] of grows.armor) if (now.name === from && level >= at && kit(to)) now = wears(kit(to));
      return now;
    });
    if (own) {
      character.choices = chosen(character, sources, own, { spells, mechanics, notCast: campaign.notCast?.spells }, campaign);
      hero.own = { points: pointsOf(own, level, derive(character, sources)) };
    }
    const sheet = hero.sheet();
    character.hp = { max: sheet.hp.max, current: sheet.hp.max, temp: 0 };
    return hero.sync(sheet);
  };
  return hero;
}
