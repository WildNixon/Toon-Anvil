/**
 * The derivation engine.
 *
 * ONE pure function: (character, sources) -> derived sheet.
 *
 * Nothing computed is ever stored on the character. AC, attack bonuses, save
 * DCs, resource maxima, speeds and resistances are all recalculated from the
 * contributing sources on every read. That is what lets a homebrew feature
 * legitimately override AC or swap the ability behind your save DC without the
 * engine special-casing it - the feature simply contributes an effect, and the
 * effect competes with every other source on equal terms.
 *
 * Store a computed number instead and homebrew can never be more than
 * decoration.
 */

import { gearFor } from './castgear.js';
import { spokenBy } from './tongues.js';
import {
  ABILITIES, SKILLS, abilityMod, proficiencyBonus, spellSlotsFor,
  PACT_SLOTS, listNames, toCopper, carryCapacity, encumbrance, loadStep, exhaustionPenalty,
  ATTUNEMENT_LIMIT, classFormula, castingOf, CASTING_ABILITY, spellBudget, atSteps, slug, spellName,
  SIZES, isExhaustion, exhaustionSlows, pounds, ABILITY_NAMES, trainingSaid,
} from './rules2024.js';
import { isActive, oddWord, resolveFormula } from './formula.js';
import { sumWords } from './dice.js';
import { conditionRules } from './conditions.js';
import { keysOf, readRolls, tiltsOf } from './tilts.js';
import { asFeatures, sound } from './given.js';
import { DAMAGE_TYPES } from './engine.js';
import { NEW_KINDS, notHere } from './store.js';
import {
  applyIncreases, backgroundGifts, brewSkills, capstones, castingNote, heroFeats, rulesHere, skillsDue, skillTrait, title, toolFacts, toolGrants, toolNames, toolsHeld,
} from './feats.js';
import { grownThings, hindersNobody, inUsableGear, wearOf, wornEffects } from './items.js';
import { poolsOnSheet, rulesOnSheet, settingsOf } from './tablerules.js';

/** The skills these features give outright, so that no pick offers them again. */
const givenSkills = (features) => features.flatMap((f) => (f.effects || [])
  .filter((e) => e.type === 'proficiency' && e.kind === 'skill').flatMap((e) => (e.values || []).map((v) => v.toLowerCase())));

/**
 * @param {object} character
 * @param {object} sources  {classes, species, backgrounds, feats, homebrew,
 *                           equipment} - compendium slices plus homebrew defs
 */
export function derive(character, sources = {}) {
  rulesHere();
  const ch = inUsableGear(character || {}, sources.tableRules);     // the table may say that a worn out thing is of no use
  let toggles = ch.toggles || {};
  const totalLevel = (ch.classes || []).reduce((n, c) => n + (Number(c.level) || 0), 0) || 1;
  const pb = proficiencyBonus(totalLevel);

  /* ---- 1. gather every contributing feature ------------------------ */
  // What is worn gives its rules as a feature does. Each named thing once.
  const itemEffects = wornEffects(ch);
  const features = collectFeatures(ch, sources, itemEffects);
  const kits = toolGrants(ch, sources, features);
  const picks = resolveChoices(features, ch, sources, kits);
  const tools = (more = () => []) => toolsHeld([...features, ...kits]
    .flatMap((f) => [...(f.effects || []), ...more(f)]), sources.equipment);
  // Feats and the background's gifts, with whatever they still ask.
  const feats = heroFeats(ch, sources, totalLevel,
    features.filter((f) => /^feat:/.test(f.id)), [...picks.skills, ...tools(picks.effectsOf).map((t) => t.name.toLowerCase())],
    [...givenSkills(features), ...tools().map((t) => t.name.toLowerCase())]);
  features.push(...feats.features);
  picks.settleOptions(feats.holds, new Set([...feats.skills, ...givenSkills(features)]), new Set(tools().map((t) => slug(t.name))));

  /* What is worn, which decides what may be used at all. */
  const shieldWorn = (ch.inventory || []).some((i) => i.equipped && isShield(i));
  // A shield shares kind:'armor' with body armour in the equipment list,
  // but it is NOT body armour: picking it here fed armorAc('+2') a base of
  // 2 and produced AC 4 for a hero holding nothing but a shield. The +2
  // arrives once, through shieldWorn above.
  const armorWorn = (ch.inventory || []).find(
    (i) => i.equipped && i.kind === 'armor' && !isShield(i),
  );
  // What the class forbids wearing, for the bonuses and stances that name it.
  const burdened = {
    heavy: Boolean(armorWorn) && isHeavy(armorWorn),
    armor: Boolean(armorWorn),
    'armor or shield': Boolean(armorWorn) || shieldWorn,
  };
  // Toggles are read from ALL features, not just active ones: a toggle gated on
  // itself could never be switched on. One that what they wear rules out
  // (Rage in heavy armour) stands at its default, whatever was pressed.
  const toggleDefs = features
    .flatMap((f) => (f.effects || []).filter((e) => e.type === 'toggle' && !(e.minLevel > totalLevel))
      .map((e) => ({ ...e, from: f.name, ...(e.cost ? { _from: f } : {}),
        ...(burdened[e.unless] ? { blocked: `Not in ${e.unless} armor` } : {}) })));
  for (const t of toggleDefs) if (t.blocked) toggles = { ...toggles, [t.key]: t.default };

  // A stance nobody has pressed stands where the sheet shows it: at its default.
  const stands = { ...Object.fromEntries(toggleDefs.filter((t) => t.default).map((t) => [t.key, t.default])), ...toggles };
  const ctx0 = { level: totalLevel, proficiencyBonus: pb, abilities: ch.abilities, toggles: stands };
  // What others laid on them counts like the rest, and is no feature of theirs.
  const given = asFeatures(ch.effects);
  const everyRule = [...features, ...kits, ...given]
    .flatMap((f) => [...(f.effects || []), ...picks.effectsOf(f)].map((e) => ({ ...e, _from: f })));
  const poolName = poolNames(everyRule);
  let effects = everyRule.map((e) => payingFrom(e, poolName)).filter((e) => isActive(e, ctx0));

  const byType = (t) => effects.filter((e) => e.type === t);

  /* ---- 2. abilities ------------------------------------------------ */
  const scores = {};
  for (const ab of ABILITIES) {
    scores[ab] = Number(ch.abilities?.[ab] ?? 10)
      + Number(ch.abilityBonuses?.[ab] ?? 0);
  }
  const grown = capstones(ch, byType('ability_increase'), scores);
  applyIncreases(scores, grown.effects);
  // "Your Strength is 19 while you wear these": the score becomes that number
  // when it was lower, and a higher one is left alone. After every increase,
  // and before any modifier is read, so it reaches saves, skills, AC and attacks.
  for (const e of byType('ability_set')) {
    if (ABILITIES.includes(e.ability)) scores[e.ability] = Math.max(scores[e.ability], Number(e.value) || 0);
  }
  const mods = Object.fromEntries(ABILITIES.map((a) => [a, abilityMod(scores[a])]));
  for (const f of features) if (f.castWith) f.text += castingNote(f.castWith, mods, pb);

  // Substitutions are resolved before anything consumes a modifier, because
  // "use Con in place of Wis" has to reach AC, save DC and everything after.
  const subs = {};
  for (const e of byType('ability_substitution')) {
    for (const scope of e.scope || ['all']) {
      // To attack with another ability is allowed and not demanded, so whoever is better without it goes on as before. A rule of the table is no choice.
      if (scope === 'attack' && e._from?.origin !== 'Table rule' && (mods[e.with] ?? 0) < (mods[subs.attack?.replace === e.replace ? subs.attack.with : e.replace] ?? 0)) continue;
      subs[scope] = { replace: e.replace, with: e.with };
    }
  }
  const modFor = (ability, scope) => {
    const s = subs[scope] || subs.all;
    if (s && s.replace === ability) return mods[s.with] ?? 0;
    return mods[ability] ?? 0;
  };

  const ctx = { level: totalLevel, proficiencyBonus: pb, abilities: scores, toggles };
  const exhaustion = Math.max(0, Math.min(6, Number(ch.exhaustion) || 0))
    || ((ch.conditions || []).some(isExhaustion) ? 1 : 0);
  const d20Penalty = exhaustionPenalty(exhaustion);
  const conditionImmunities = dedupe(byType('condition_immunity').flatMap((e) => e.conditions || []));
  const conditions = [...new Set([...(ch.conditions || []), ...byType('condition').map((e) => e.condition)])];
  const condition = conditionRules(conditions, conditionImmunities);

  // What a rule names and its class does not have, or has no more: a column of
  // the table's own that was taken away. Such a rule counts for nothing, and is said.
  const missing = [];
  const lacks = (e, word) => {
    if (word && !missing.some((m) => m.from === e._from.name && m.word === word)) missing.push({ from: e._from.name, word });
    return Boolean(word);
  };
  const odd = (e, v) => Boolean(e._from?.columns) && lacks(e, oddWord(v, e._from.columns));
  /** The die of an effect as "2d6". Null from a class of the table's own that has none (yet). */
  const dieOf = (e, said) => {
    const got = classFormula(said, e._from?.classLevel ?? totalLevel, e._from?.columns) ?? said;
    if (!e._from?.columns) return got;
    return lacks(e, /^(?:\d+ )?([a-z_]+)$/i.exec(got)?.[1]) ? null : got || null;
  };

  /** An effect's number: 2, "cha", "classLevel" or [[level, value], ...]. */
  const amount = (e, v = e.value) => {
    odd(e, v);
    const level = e._from?.classLevel ?? totalLevel;
    const n = Array.isArray(v) ? atSteps(v, level)
      : classFormula(v, level, e._from?.columns) ?? resolveFormula(v, { ...ctx, level, columns: e._from?.columns });
    return Math.max(Number(e.min ?? -Infinity), Number(n) || 0);
  };
  const totalOf = (list) => list.reduce((n, e) => n + amount(e), 0);
  // The same feature of their own and from somebody else: "a creature can
  // benefit from only one Aura of Protection at a time". The higher counts.
  for (const e of effects.filter((x) => x._from.given && x.type === 'save_bonus')) {
    const own = effects.filter((x) => !x._from.given && x.type === e.type && x._from.name === e._from.name);
    if (own.length) effects = effects.filter(totalOf(own) >= amount(e) ? (x) => x !== e : (x) => !own.includes(x));
  }
  const laid = (t) => byType(t).filter((e) => e._from.given);
  // What an effect or the table gives is no aura and no order of a class: beside a sum it says "bonus".
  const handed = (t) => byType(t).some((e) => e._from.given || e._from.origin === 'Table rule');

  /* ---- 3. armour class --------------------------------------------- */
  const training = trainingOf(ch, sources, features, byType('proficiency'));
  const bodyUntrained = Boolean(armorWorn) && !training.wears(armorWorn);
  const untrained = (ch.inventory || []).filter((i) => i.equipped
    && (i === armorWorn || isShield(i)) && !training.wears(i)).map((i) => i.name);
  // Body armour you are not trained in: disadvantage on whatever Strength or
  // Dexterity rolls, and no spells. An untrained shield just gives no AC.
  const hampers = (ability) => bodyUntrained && (ability === 'str' || ability === 'dex');
  const shieldCounts = (ch.inventory || []).some(
    (i) => i.equipped && isShield(i) && training.wears(i));

  // What a magic shield or armour adds: a "+1" is a base and a bonus.
  const worn = (i) => wearOf(i, sources.tableRules);               // marks of wear, or null: core/items.js
  const shieldAdds = Math.max(0, ...(ch.inventory || []).filter(
    (i) => i.equipped && isShield(i) && training.wears(i)).map((i) => 2 + magicBonus(i) - (worn(i)?.ac || 0)));

  const acOptions = [];
  if (armorWorn) {
    acOptions.push({
      label: armorWorn.name,
      // Worn armor never gives less than none.
      value: Math.max(armorAc(armorWorn, mods.dex) + magicBonus(armorWorn) - (worn(armorWorn)?.ac || 0), worn(armorWorn) ? 10 + mods.dex : -Infinity),
      shield: true,
    });
  } else {
    acOptions.push({ label: 'Unarmored', value: 10 + mods.dex, shield: true });
  }
  for (const e of byType('ac_formula')) {
    // An unarmored formula only applies when no armour is worn - the usual
    // "while you aren't wearing armor" clause.
    if (armorWorn && e.requiresNoArmor !== false) continue;
    if (shieldWorn && e.requiresNoShield) continue;
    let v = Number(e.base || 10) + modFor(e.ability || 'dex', 'unarmored_defense');
    if (e.secondAbility) v += modFor(e.secondAbility, 'unarmored_defense');
    acOptions.push({ label: e._from?.name || 'Feature', value: v,
                     shield: e.allowShield !== false });
  }
  const best = acOptions.reduce((a, b) => (b.value > a.value ? b : a));
  // A bonus to armour (Defense) needs armour on. A spell's does not, nor does
  // one that says so (a cloak, a ring), unless what is worn rules it out.
  const counts = (e) => (armorWorn || e.needsArmor === false || e._from.given) && !burdened[e.unless];
  const ac = Math.max(best.value + (shieldCounts && best.shield ? shieldAdds : 0)
    + totalOf(byType('ac_bonus').filter(counts))
    + Number(ch.acBonus || 0), ...byType('ac_floor').map((e) => amount(e)));

  /* ---- 4. hit points, speed, senses -------------------------------- */
  const speeds = { walk: Number(ch.speed || speciesSpeed(ch, sources)) };
  // The walk first, then what is added to it, then what is equal to it.
  const grants = byType('speed_grant');
  for (const e of grants.filter((x) => x.mode === 'walk')) speeds.walk = Number(e.value) || 0;
  for (const e of byType('speed_bonus')) if (!burdened[e.unless]) speeds.walk += amount(e);
  // "If an effect increases or decreases your Speed for a time, any special
  // speed you have increases or decreases by an equal amount."
  const forATime = totalOf(laid('speed_bonus'));
  for (const e of grants.filter((x) => x.mode !== 'walk')) {
    const v = e.value === 'equal' ? speeds.walk : (Number(e.value) || 0) + forATime;
    speeds[e.mode] = Math.max(speeds[e.mode] || 0, v);
  }
  // A cloud's "only method of movement" is this one, whatever else they have.
  for (const e of grants.filter((x) => x.only)) {
    for (const mode of Object.keys(speeds)) speeds[mode] = 0;
    speeds[e.mode] = (Number(e.value) || 0) + forATime;
  }
  // The table may let a heavy pack slow a hero before it stops them.
  const carried = (ch.inventory || []).reduce(
    (n, i) => n + pounds(i.weight) * (i.qty || 1), 0,
  );
  const carriesAs = SIZES[Math.min(SIZES.length - 1, SIZES.indexOf(speciesSize(ch, sources))
    + totalOf(byType('carry_size')))];
  const bySteps = settingsOf(sources.tableRules, 'carrying-by-steps');
  const steps = bySteps?.on ? bySteps : null;
  const load = steps && loadStep(carryCapacity(scores.str, carriesAs), carried, steps);
  const slowed = [
    { n: exhaustionSlows(exhaustion), why: 'exhaustion' },
    { n: armorWorn && scores.str < strengthNeeded(armorWorn) ? 10 : 0,
      why: `${armorWorn?.name} needs Str ${strengthNeeded(armorWorn)}` },
    ...(load ? [{ n: load.n, why: 'Carrying by steps', rule: 'carrying-by-steps', harder: Boolean(load.heavy && steps.harder) }] : []),
  ].filter((x) => x.n);
  for (const mode of Object.keys(speeds)) {
    speeds[mode] = condition.stop.length ? 0
      : Math.max(0, Math.floor((speeds[mode] - slowed.reduce((n, x) => n + x.n, 0))
        * byType('speed_times').reduce((n, e) => n * (Number(e.value) || 0), 1)));
  }

  /* ---- 5. saves and skills ----------------------------------------- */
  // Which way the dice lean, and by what. A rule whose words leave a doubt is
  // in the lists for the sheet to show, and changes no roll (tilts.js).
  const leans = byType('advantage_rule').filter((e) => !(e.unlessIdle && condition.idle.length))
    .map((e) => ({ ...e, from: e._from?.name }));
  const advantages = leans.filter((e) => e.mode !== 'disadvantage');
  const disadvantages = leans.filter((e) => e.mode === 'disadvantage');
  const rulesOn = tiltsOf(advantages, disadvantages);
  // Dice that others added to a roll. One that is spent by it is offered, and in no roll by itself.
  const thrown = byType('roll_die').map((e) => ({ from: e._from.name, dice: e.dice, less: Boolean(e.less),
    one: (e.one && e._from.given?.id) || null, keys: readRolls(e.on) || [] }));
  const dice = thrown.filter((x) => !x.one);
  // Help is for one check. Whatever fits it goes with it, also a second Help that adds nothing.
  const forNext = sound(ch.effects).filter((e) => !e.over).flatMap((e) => (e.rules || []).filter((r) => r.next)
    .map((r) => ({ id: e.id, name: e.name, keys: keysOf(r) || [] })));
  const NO_ARMOUR = ['armour without training'];
  const lean = (keys, up = [], down = []) => {
    const said = rulesOn(...keys);
    const tilt = { up: [...new Set([...said.up, ...up])], down: [...new Set([...said.down, ...down])] };
    return { advantage: tilt.up.length > 0, disadvantage: tilt.down.length > 0, tilt,
      dice: dice.filter((x) => x.keys.some((k) => keys.includes(k))).map(({ from, dice: die, less }) => ({ from, dice: die, less })) };
  };
  const heavy = load?.heavy && steps.harder ? ['str', 'dex', 'con'] : [];
  const badArmour = (ability) => [...(hampers(ability) ? NO_ARMOUR : []), ...(heavy.includes(ability) ? ['a heavy load'] : [])];
  const onAttack = (ability, kind, reach, whose = '') => lean(['attack', `attack:${kind}`, `attack:${reach}`,
    `attack:${reach}:${kind}`, `attack:spell:${whose}`],
    condition.attacksUp, [...badArmour(ability), ...condition.attacks]);
  const saveProfs = new Set(ch.savingThrows || classSaves(ch, sources));
  for (const e of byType('proficiency')) {
    if (e.kind === 'save') for (const v of e.values || []) saveProfs.add(v);
  }
  const saveBonusOf = (ab) => totalOf(byType('save_bonus').filter((e) => !e.abilities || e.abilities.includes(ab)));
  const checkBonus = totalOf(byType('check_bonus'));
  const saves = Object.fromEntries(ABILITIES.map((ab) => {
    const prof = saveProfs.has(ab);
    const saveBonus = saveBonusOf(ab);
    return [ab, {
      proficient: prof,
      bonus: saveBonus,
      bonusFrom: handed('save_bonus') ? 'bonus' : 'aura',
      ...lean(['save', `save:${ab}`], [], [...badArmour(ab), ...(ab === 'dex' ? condition.dexSave : [])]),
      fails: (ab === 'str' || ab === 'dex') && condition.fails.length > 0,
      mod: modFor(ab, 'save') + (prof ? pb : 0) + saveBonus + d20Penalty,
    }];
  }));

  const checks = Object.fromEntries(ABILITIES.map((ab) => [ab,
    { bonus: checkBonus, ...lean(['check', `check:${ab}`], [], [...badArmour(ab), ...condition.checks]) }]));

  const skillProfs = new Set((ch.skills || []).map((s) => s.toLowerCase()));
  const expertise = new Set((ch.expertise || []).map((s) => s.toLowerCase()));
  const skillFrom = {};       // who gave it, for those that nobody had to tick
  for (const e of byType('proficiency')) {
    if (e.kind === 'skill') for (const v of (e.values || []).map((x) => x.toLowerCase())) {
      skillProfs.add(v);
      // A feat taken by way of the species is the feat's.
      skillFrom[v] ||= (!/^feat:/.test(e._from.id) && /^Species \((.+)\)$/.exec(e._from.origin)?.[1]) || e._from.name;
    }
  }
  picks.settleExpertise(skillProfs, expertise);
  // Nothing left to name: the rules put nothing else in its place, so it is said.
  for (const c of picks.list) if (c.ticks && !c.value && !c.options.length) {
    c.problem = `${(c.from_.e.only || Object.keys(SKILLS)).map((s) => capital(s) + (skillFrom[s] ? ` from ${skillFrom[s]}` : ''))
      .join(', ')}: all there already. The rules give no other skill instead.`;
  }
  const skillBonus = Object.fromEntries(Object.keys(checkBonus ? SKILLS : {}).map((s) => [s, checkBonus]));
  const skillRules = byType('skill_bonus');
  for (const e of skillRules) {
    if (!e.ability) for (const s of e.skills || []) skillBonus[s] = (skillBonus[s] || 0) + amount(e);
  }
  // "A bonus to your Intelligence (Arcana or Religion) checks": with Wisdom it is not there.
  const tied = (skill, ab) => totalOf(skillRules.filter((e) => e.ability === ab && (e.skills || []).includes(skill)));
  const jack = byType('half_proficiency').length ? Math.floor(pb / 2) : 0;
  const ordered = handed('skill_bonus') || handed('check_bonus') ? 'bonus' : 'order';
  const loud = noisy(armorWorn) ? [armorWorn.name] : [];
  // What can still turn a check round and is in no chance: Luck, Indomitable Might.
  const asides = byType('chance_aside');
  // The least a d20 counts for on a check that uses a proficiency (Reliable Talent).
  const [floor] = byType('check_floor').map((e) => ({ at: amount(e), from: e._from?.name })).sort((a, b) => b.at - a.at);
  /**
   * One check, whole: the ability it is made with, and the skill and the tool
   * that go into it. The skills on the sheet and checkFor() both come from here.
   */
  const weigh = (ab, skill = null, tool = null, tried = null) => {
    const prof = Boolean(skill) && skillProfs.has(skill);
    const exp = Boolean(skill) && expertise.has(skill);
    const known = Boolean(tool) || prof || exp;
    // "Any ability check that uses a skill proficiency you lack and that doesn't
    // otherwise use your Proficiency Bonus": not beside a tool, not without a skill.
    const half = skill && !known ? jack : 0;
    const bonus = skill ? (skillBonus[skill] || 0) + tied(skill, ab) : checkBonus;
    // Once, however many proficiencies fit. Expertise in the skill doubles it for
    // "an ability check with a skill proficiency in which you have Expertise",
    // and a check with a tool that uses that skill is one.
    const mod = mods[ab] + (exp ? pb * 2 : known ? pb : half) + bonus + d20Penalty;
    // A rule for one tool (Help with a tool) is asked by the tool that is held, or
    // by one that is `tried` without proficiency: "that ally has Advantage on the
    // next ability check they make with the chosen skill or tool", proficient or
    // not. A tool that is only tried puts nothing in the number.
    const keys = ['check', `check:${ab}`, ...(skill ? [`check:${skill}`] : []),
      ...(tool || tried ? [`check:tool:${slug(tool || tried)}`] : [])];
    const next = forNext.filter((x) => x.keys.some((k) => keys.includes(k))).map(({ id, name }) => ({ id, name }));
    const leaning = lean(keys,
      // "If you have proficiency in a skill that's used with that check, you have Advantage on the check too."
      tool && (prof || exp) ? [`${title(skill)} too`] : [], [...badArmour(ab),
        // "Disadvantage on Dexterity (Stealth) checks": a raging barbarian's Strength is not hindered.
        ...(skill === 'stealth' && ab === 'dex' ? loud : []), ...condition.checks]);
    const unsaid = asides.filter((e) => !e.ability || e.ability === ab).map((e) => e._from.name);
    return {
      ability: ab,
      proficient: Boolean(tool) || prof,
      expertise: exp,
      half,
      bonus,
      bonusFrom: skill ? ordered : 'bonus',
      ...leaning,
      ...(floor && known ? { floor } : {}),
      ...(next.length ? { next } : {}),
      ...(unsaid.length ? { unsaid } : {}),
      mod,
      // A passive score is no roll, so what is there for the next roll is not in it.
      passive: 10 + mod + 5 * (Number(leaning.tilt.up.some((n) => !next.some((x) => x.name === n))) - Number(leaning.disadvantage)),
    };
  };
  // Skills that may be rolled with another ability, such as a raging barbarian's.
  const swaps = byType('skill_ability');
  const skills = Object.fromEntries(Object.entries(SKILLS).map(([skill, ab]) => {
    const swap = swaps.find((e) => (e.skills || []).includes(skill));
    return [skill, { ...weigh(ab, skill), from: skillFrom[skill] || null,
      ...(swap ? { other: { ability: swap.ability, from: swap._from?.name } } : {}) }];
  }));
  const passivePerception = skills.perception.passive;

  const heldTools = toolsHeld(effects, sources.equipment);
  /**
   * Any check at all, asked for when somebody wants to roll it: { skill, tool,
   * ability }, each of them optional. What it gives goes to rollOwn() and to
   * checkChance() as it is. Null for a tool not held and for a name nobody knows.
   *
   * `tried` names a tool the hero uses without being proficient with it. It is
   * asked beside the ability (and the skill) the check falls back on: nothing of
   * the tool is in the number or the label, and what lies on the next check with
   * that tool (a Help) goes with this one.
   */
  const checkFor = ({ skill, tool, ability, tried } = {}) => {
    const said = skill ? String(skill).toLowerCase() : null;
    const held = tool ? heldTools.find((t) => slug(t.name) === slug(tool)) : null;
    if ((said && !Object.hasOwn(SKILLS, said)) || (tool && !held)) return null;
    // A tool of their own making is in no book: the skill says the ability, or whoever asks.
    const usual = (held && toolFacts(held.name, sources.equipment)?.ability) || SKILLS[said];
    const ab = ability || usual;
    if (!ABILITIES.includes(ab)) return null;
    const own = weigh(ab, said, held?.name, !held && typeof tried === 'string' && slug(tried) ? tried : null);
    const beside = [held && said && title(said), usual && ab !== usual && ABILITY_NAMES[ab]].filter(Boolean).join(' and ');
    return { ...own,
      // One skill alone is written as the sheet has always logged it.
      label: held || said ? `${held?.name || (beside ? title(said) : capital(said))}${beside && ` with ${beside}`}` : `${ABILITY_NAMES[ab]} check`,
      skill: said, tool: held?.name || null,
      parts: [
        { n: mods[ab], what: ab.toUpperCase() },
        { n: own.expertise ? pb * 2 : own.proficient ? pb : 0, what: own.expertise ? 'expertise' : 'prof' },
        { n: own.half, what: 'half prof' },
        { n: own.bonus, what: own.bonusFrom },
        { n: d20Penalty, what: 'exhausted' },
      ].filter((x) => x.n) };
  };

  /* ---- 6. attacks --------------------------------------------------- */
  // Last writer wins, and collectFeatures emits class features before subclass
  // ones - so an ingested subclass's strike correctly supersedes Martial Arts.
  // Expanded crit range (Champion's Improved Critical). Lowest wins, since
  // effects that widen the range stack downward rather than replace.
  const critRange = byType('crit_range')
    .reduce((lo, e) => Math.min(lo, Number(e.range) || 20), 20);

  // The die and the ability are the best anything gives: another feature may
  // say what a fist does, but it does not take a monk's own away.
  const strikes = byType('unarmed_strike');
  const unarmedOverride = strikes.at(-1);
  const unarmedAbility = strikes.reduce((best, e) => (
    mods[e.ability] > mods[best] ? e.ability : best), 'str');
  const unarmedDie = strikes.length ? strikes.map((e) => {
    const die = dieOf(e, e.die);
    return die === null ? '1' : die;
  })
    .reduceRight((best, die) => biggerDie(best, die)) : '1';
  const attacks = [{
    name: 'Unarmed Strike',
    kind: 'unarmed',
    ability: unarmedAbility,
    attackBonus: modFor(unarmedAbility, 'attack') + pb + d20Penalty,
    damage: unarmedDie,
    damageBonus: modFor(unarmedAbility, 'attack'),
    damageTypes: strikes.filter((e) => e.types?.length).at(-1)?.types || ['bludgeoning'],
    magical: strikes.some((e) => e.magical),
    source: unarmedOverride?._from?.name || 'Base rules',
    proficient: true,
    ...onAttack(unarmedAbility, 'weapon', 'melee'),
  }];

  // Weapons a monk uses the Monk way, and the warlock's one pact weapon. The
  // app does not ask which weapon is bonded, so it takes the first in hand.
  const monkArts = burdened['armor or shield'] ? null
    : byType('unarmed_strike').find((e) => e.monkWeapons);
  let pactBond = byType('pact_weapon')[0] || null;

  for (const item of (ch.inventory || [])) {
    if (!item.equipped || item.kind !== 'weapon') continue;
    const finesse = /finesse/i.test(item.properties || '');
    // Whatever fires ammunition is ranged, also when an older purchase forgot
    // its category; a thrown one is only when the book lists it so.
    const ranged = /ammunition/i.test(item.properties || '')
      || (/thrown/i.test(item.properties || '') && /ranged/i.test(item.category || ''));
    let ab = ranged ? 'dex' : finesse && mods.dex > mods.str ? 'dex' : 'str';
    const melee = /melee/i.test(item.category || '');
    const monkish = monkArts && melee
      && (/simple/i.test(item.category) || /light/i.test(item.properties || ''));
    if (monkish && mods.dex > mods[ab]) ab = 'dex';
    const pactWeapon = Boolean(pactBond) && melee;
    if (pactWeapon) {
      pactBond = null;
      if (mods.cha > mods[ab]) ab = 'cha';
    }
    const proficient = pactWeapon || training.wields(item);
    const magic = magicBonus(item);
    const wear = worn(item);
    attacks.push({
      name: item.name,
      kind: 'weapon',
      ability: ab,
      attackBonus: modFor(ab, 'attack') + (proficient ? pb : 0) + d20Penalty + magic - (wear?.attack || 0),
      proficient,
      ...onAttack(ab, 'weapon', ranged ? 'ranged' : 'melee'),
      damage: biggerDie((item.damage || '').replace(/\s*[A-Za-z]+$/, '') || '1d4',
        monkish ? unarmedDie : null),
      damageBonus: modFor(ab, 'attack') + magic - (wear?.damage || 0),
      magic,
      ...(wear ? { wear } : {}),
      damageTypes: [(item.damage || '').match(/[A-Za-z]+$/)?.[0]?.toLowerCase() || 'bludgeoning'],
      properties: item.properties,
      mastery: item.mastery,
      masteryReady: picks.masters(item.base || item.name),
      melee,
      ranged,
      source: pactWeapon ? 'Pact weapon' : item.name,
    });
  }
  // Bonuses that belong to some attacks and not others: a bow for Archery,
  // anything swung with Strength for a raging barbarian.
  for (const atk of attacks) {
    const fits = (e) => (!e.weapons || (e.weapons === 'any' ? atk.kind === 'weapon' : atk[e.weapons])) && (!e.ability || e.ability === atk.ability);
    atk.extraToHit = totalOf(byType('attack_bonus').filter(fits));
    atk.attackBonus += atk.extraToHit;
    atk.damageBonus += totalOf(byType('damage_bonus').filter(fits));
  }

  // Rider dice may be a named class progression (Sneak Attack scales 1d6 ->
  // 10d6), so resolve them here rather than leaving "sneakAttackDice" to reach
  // the dice parser as a literal and silently roll nothing.
  const riders = byType('damage_rider').map((e) => ({
    ...e, given: Boolean(e._from.given),
    dice: dieOf(e, e.dice),
    source: e._from?.name || null,
  })).filter((e) => e.dice !== null || !e._from?.columns);

  // Extra Attack is a plain class feature with no effect attached, but it is
  // worth 2-4x a martial's entire damage output. Reading it off the feature
  // list keeps it in one place rather than special-cased in the simulator.
  const extra = (weapons) => Math.max(1, ...byType('extra_attacks')
    .filter((e) => e.weapons === weapons).map((e) => Number(e.value) || 1));
  let attacksPerAction = extra(undefined);
  for (const f of features) {
    if (f.origin !== 'Table rule' && /^((Two|Three) )?Extra Attacks?\b/i.test(f.name)) {
      const m = /(twice|three times|four times)/i.exec(f.text || '');
      const n = m ? ({ twice: 2, 'three times': 3, 'four times': 4 })[m[1].toLowerCase()] : 2;
      attacksPerAction = Math.max(attacksPerAction, n);
    }
  }

  // Thirsting Blade is for the pact weapon and no other.
  for (const atk of attacks) {
    atk.perAction = Math.max(attacksPerAction, atk.source === 'Pact weapon' ? extra('pact') : 1);
  }

  /* ---- 7. spellcasting ---------------------------------------------- */
  // One entry for each class that asks for saving throws. A cleric/wizard has
  // two DCs, and a monk has one without a spell to their name.
  const numbersFor = (id, className, ability) => ({
    class: id,
    name: className,
    ability,
    mod: modFor(ability, 'save_dc'),
    saveDc: 8 + pb + modFor(ability, 'save_dc') + totalOf(byType('spell_dc')
      .filter((e) => !className || !e._from?.className || e._from.className === className)),
    attackBonus: pb + modFor(ability, 'spell_attack') + d20Penalty
      + totalOf(byType('attack_bonus').filter((e) => !e.weapons && (e._from.given || e._from.origin === 'Table rule'))),
    leans: Object.fromEntries(['melee', 'ranged'].map((reach) => [reach,
      onAttack(null, 'spell', reach, String(className || '').toLowerCase())])),
  });
  /** The most a spell may take of its pool. A limit that is gone is no limit. */
  const mostOf = (most, entry, def) => {
    const e = { _from: { name: def.name, classLevel: entry.level, columns: def.columns } };
    return amount(e, most && !odd(e, most) ? most : 9);
  };
  const saveDcs = [];
  for (const entry of ch.classes || []) {
    const id = String(entry.class).toLowerCase();
    const def = (sources.classes || []).find((c) => c.id === id);
    const how = castingOf(entry, sources.classes, sources.homebrew);
    // A slot table of its own makes a caster of a class that borrows from nobody.
    const casts = how.as ? CASTING_ABILITY[how.as] : how.slots && !how.points ? how.ability : null;
    const name = def?.name || capital(id);
    const ability = casts ? ch.spellcastingAbility || how.ability || casts : how.ability || featureAbility(features, name, id);
    if (!ability || saveDcs.some((x) => x.class === id)) continue;
    saveDcs.push({ ...numbersFor(id, name, ability), spells: Boolean(casts || how.points),
      // The spells of the rules do not say that they are on the list of a class of the table's own.
      ...((casts || how.points) && def?.custom ? { on: (def.spellList || []).map((s) => s.name) } : {}),
      // A spell may be for the subclass alone.
      ...((casts || how.points) && def && entry.subclass ? { lists: listNames(entry, def, sources.homebrew) } : {}),
      ...(how.points ? { points: { ...how.points, pool: poolName(how.points.pool, name), most: mostOf(how.points.most, entry, def) } } : {}) });
  }
  // The first caster's, for a screen that has room for one.
  let casting = saveDcs.find((x) => x.spells)
    || (ch.spellcastingAbility ? numbersFor(null, null, ch.spellcastingAbility) : null);

  // Slots made of Sorcery Points stand beside the class's own (core/sorcery.js).
  // The list is copied: spellSlotsFor() hands out the shared table.
  const slots = [...spellSlotsFor(ch.classes || [], sources.classes)];
  const made = {};
  for (let lvl = 1; lvl <= 5; lvl += 1) {
    const n = ch.madeSlots?.[lvl];
    if (!Number.isInteger(n) || n < 1) continue;
    made[lvl] = n;
    while (slots.length < lvl) slots.push(0);
    slots[lvl - 1] += n;
  }
  const warlockLevel = (ch.classes || [])
    .filter((c) => String(c.class).toLowerCase() === 'warlock')
    .reduce((n, c) => n + c.level, 0);
  // Kept apart from the ordinary slots, because they come back on a short
  // rest: `pactUsed` on the character, `used` here.
  const pactRow = warlockLevel ? PACT_SLOTS[Math.min(20, warlockLevel)] : null;
  const pact = pactRow && { ...pactRow,
    used: Math.max(0, Math.min(pactRow.n, Number(ch.pactUsed) || 0)) };

  const alwaysPrepared = [];
  for (const e of byType('always_prepared_spells')) {
    for (const [lvl, names] of Object.entries(e.byLevel || {})) {
      // A class's list goes by that class's level; a species' by the hero's.
      if ((e._from?.classLevel ?? totalLevel) >= Number(lvl)) {
        // Whatever capitals an import gave them.
        for (const n of names.map(spellName)) {
          // Free at will, or free while its pool lasts; otherwise a slot. The
          // free casting may take another time, and a feature may waive the materials.
          const free = { ...(e.atWill ? { atWill: true } : {}), ...(e.pool ? { pool: e.pool } : {}),
            ...(e.castingTime ? { castingTime: e.castingTime } : {}), ...(e.noMaterial ? { noMaterial: true } : {}) };
          const had = alwaysPrepared.find((s) => s.name === n);
          if (had) Object.assign(had, free);
          else alwaysPrepared.push({ name: n, from: e._from?.name, atLevel: Number(lvl), ...free,
            ...(e._from?.castWith ? { ability: e._from.castWith } : {}),
            ...(e._from?.className ? { className: e._from.className } : {}) });
        }
      }
    }
  }

  // A feat or a species gives a spell its own ability, whatever the class casts
  // with, and gives a fighter a spell list. A species lets the hero choose
  // between three and the app does not ask, so the best of them stands.
  const bestMind = ['int', 'wis', 'cha'].sort((a, b) => mods[b] - mods[a])[0];
  const giftAbility = (s) => s.ability || saveDcs.find((x) => x.name === s.className)?.ability || bestMind;
  const gifts = [];
  for (const s of alwaysPrepared) {
    if (!s.ability && casting) continue;             // cast as the class does
    s.ability = giftAbility(s);
    if (!gifts.some((x) => x.ability === s.ability)) gifts.push({ ...numbersFor(null, null, s.ability), from: s.from });
  }
  casting ||= gifts[0] || null;

  /* ---- 8. resources -------------------------------------------------- */
  const resources = [];
  for (const e of byType('resource')) {
    // Class resources scale with THAT class's level, not the character's total.
    // Never below none: a negative Charisma modifier is not a debt.
    const max = Math.max(0, amount(e, e.max));
    if (Array.isArray(e.max) && max <= 0) continue;   // not at this level yet
    // A later feature can improve a pool rather than add one (Font of
    // Inspiration). Two classes' pools of one name are two pools: a
    // cleric/paladin has both Channel Divinities.
    const twin = resources.find((r) => r.name === e.name);
    if (twin && !e.replaces && twin.source === e._from?.name
      && twin.origin !== e._from?.origin) e.name = `${e.name} (${e._from.className})`;
    const current = ch.resourceState?.[e.name];
    const pool = {
      name: e.name,
      max,
      current: current === undefined ? max : Math.max(0, Math.min(current, max)),
      recharge: e.recharge || 'long',
      source: e._from?.name,
      origin: e._from?.origin,
    };
    // How many a short rest gives back, when it is not all of them.
    if (e.shortRest) pool.shortRest = e.shortRest;
    if (e.most && !odd(e, e.most)) pool.most = amount(e, e.most);
    const die = e.die ? dieOf(e, e.die) : null;
    if (die) pool.die = die;
    // What using it gives back: slots, or another pool.
    if (e.gives) pool.gives = { ...e.gives, amount: amount(e, e.gives.amount ?? 0) };
    if (twin && e.replaces) Object.assign(twin, pool);
    else resources.push(pool);
  }

  // Points of the table's own stand beside them, so that one called Rage is never a class's Rage.
  const tablePools = poolsOnSheet(sources.tableRules, ch, totalLevel);

  /* ---- 9. defences --------------------------------------------------- */
  const resistances = condition.stone ? [...DAMAGE_TYPES] : dedupe(byType('resistance').flatMap((e) => e.types || []));
  const immunities = dedupe(byType('immunity').flatMap((e) => e.types || []));

  /* ---- 10. things the combat screen can act on ------------------------ */
  // A DC of an ability is 8, the proficiency bonus and that ability; a number is itself.
  const dcOf = (dc, own) => (typeof dc === 'number' ? dc : mods[dc] !== undefined ? 8 + pb + mods[dc] : own?.saveDc ?? null);
  const actions = byType('action_option').map((e) => {
    // Its own class's DC; a feature of no class goes by the first there is.
    const own = saveDcs.find((x) => x.name === e._from?.className) || casting || saveDcs[0];
    return { ...e, from: e._from?.name, ...(e.save ? { saveDc: dcOf(e.save.dc, own) } : {}) };
  });
  // What follows a blow, and what the hero gives themselves, are buttons too: nobody but the table knows when.
  // `hits` and `mends` say which.
  for (const e of byType('hit_effect')) {
    const own = saveDcs.find((x) => x.name === e._from?.className) || casting || saveDcs[0];
    actions.push({ ...e, hits: true, name: e.name || e._from?.name, from: e._from?.name, action: 'free',
      saveDc: dcOf(e.save?.dc, own) });
  }
  for (const e of byType('self_help')) {
    const level = e._from?.classLevel ?? totalLevel;
    const said = String((Array.isArray(e.amount) ? atSteps(e.amount, level) : e.amount) || 0)
      .replace(/[a-z_]+/gi, (w) => (/^d$/i.test(w) ? w : classFormula(w, level, e._from?.columns) ?? w));
    const dice = said.match(/\d*d\d+/gi) || [];
    const flat = Math.floor(amount({ _from: e._from }, said.replace(/\d*d\d+/gi, '0')));
    // The least it gives holds for what the dice show, so it goes along as `min` (mend() in heroacts.js).
    const mends = dice.length ? sumWords(dice, flat) : String(Math.max(e.min ?? 0, flat));
    if (mends !== '0') actions.push({ ...e, mends, name: e.name || e._from?.name, from: e._from?.name, action: /^(?:bonus|action|magic)$/.test(e.when) ? e.when : 'free' });
  }
  // "1d10 + dex" off the damage, as a number the fight can throw. Plain dice stay as they are.
  const lessOf = (e) => { const said = e.response?.dice;
    if (typeof said !== 'string' || !/[a-z]{2,}/i.test(said)) return e;
    const dice = said.match(/\d*d\d+/gi) || [];
    return { ...e, response: { ...e.response, dice: sumWords(dice, amount({ _from: e._from }, said.replace(/\d*d\d+/gi, '0'))) } }; };
  const reactions = byType('reaction_option').map((e) => ({ ...lessOf(e), from: e._from?.name }));
  const rollTables = byType('roll_table').map((e) => ({ ...e, from: e._from?.name }));
  const triggers = byType('trigger').map((e) => ({ ...e, from: e._from?.name }));
  const choices = picks.list;
  choices.push(...feats.choices, ...grown.choices);

  /* ---- 11. inventory ------------------------------------------------- */
  const attuned = (ch.inventory || []).filter((i) => i.attuned);

  /* ---- 12. small rules the sheet asks about --------------------------- */
  // Initiative is a Dexterity check, and hard for somebody who cannot act.
  const first = lean(['initiative', 'check', 'check:dex'], condition.attacksUp,
    [...badArmour('dex'), ...condition.checks, ...condition.idle]);
  const spellDamage = byType('spell_damage').map((e) => ({
    spell: e.spell || null, cantripsOf: e.cantripsOf || null,
    bonus: amount(e), from: e._from?.name }));

  const sheet = {
    id: ch.id,
    name: ch.name,
    level: totalLevel,
    proficiencyBonus: pb,
    classes: ch.classes || [],
    abilities: scores,
    mods,
    substitutions: subs,
    exhaustion,
    d20Penalty,

    ac,
    acOptions,
    acSource: best.label,
    shieldWorn,
    initiativeAdvantage: first.advantage,
    initiativeDisadvantage: first.disadvantage,
    initiativeTilt: first.tilt,
    initiativeDice: first.dice,
    initiative: checkBonus + modFor('dex', 'initiative') + Number(ch.initiativeBonus || 0) + d20Penalty
      + totalOf(byType('initiative_bonus')),
    speeds,
    slowed,
    untrained,
    hampered: ABILITIES.filter(hampers),
    hp: hitPoints(ch, sources, modFor('con'), totalOf(byType('hp_bonus')), totalOf(byType('hp_max')), totalOf(laid('hp_less'))),
    hitDice: hitDicePools(ch, sources),
    deathSaves: ch.deathSaves || { successes: 0, failures: 0 },

    saves,
    checks,
    skills,
    passivePerception,
    languages: spokenBy(ch, choices),
    castGear: gearFor(ch, sources.tableRules, sources.classes),
    // [{ name, from: [who gave it] }]
    tools: heldTools,

    attacks,
    attacksPerAction,
    critRange,
    damageRiders: riders,

    saveDcs,
    spellcasting: casting ? {
      ability: casting.ability,
      mod: casting.mod,
      saveDc: casting.saveDc,
      attackBonus: casting.attackBonus,
      leans: casting.leans,
      gifts,
      slots,
      made,
      slotState: ch.slotState || {},
      pact,
      damageBonuses: spellDamage,
      alwaysPrepared,
      prepared: ch.spells?.prepared || [],
      known: ch.spells?.known || [],
      budget: spellBudgetFor(ch, sources),
    } : null,

    resources,
    resistances,
    immunities,
    conditionImmunities,
    conditions: conditions.filter((x) => !isExhaustion(x)),
    condition,
    deathDice: lean(['save', 'death']).dice,
    concentrationDice: lean(['save', 'save:con', 'concentration']).dice,
    // Dice they may add to one roll, and then have no more.
    offers: thrown.filter((x) => x.one),
    concentration: ch.concentration || null,

    actions,
    reactions,
    rollTables,
    triggers,
    advantages,
    disadvantages,
    toggles: toggleDefs.map((t) => (t.cost ? payingFrom(t, poolName) : t)),
    shortRestEasesExhaustion: byType('rest_exhaustion').length > 0,
    choices,
    grantedSpells: alwaysPrepared,
    toggleState: toggles,

    features,
    ...(missing.length ? { missing } : {}),
    inventory: character?.inventory || [],
    ...(tablePools.length ? { tablePools } : {}),
    currency: ch.currency || {},
    copper: toCopper(ch.currency || {}),
    carried: Math.round(carried * 100) / 100,
    capacity: carryCapacity(scores.str, carriesAs),
    encumbrance: encumbrance(scores.str, carried, carriesAs, steps),
    attuned: attuned.length,
    attunementLimit: Math.max(settingsOf(sources.tableRules, 'attunement')?.limit ?? ATTUNEMENT_LIMIT, ...byType('attunement').map((e) => e.value)),
    itemEffects,

    // Anything the ingest could not map still reaches the sheet as prose.
    unmappedFeatures: features.filter(
      (f) => !(f.effects || []).some((e) => e.type !== 'narrative_only'),
    ).length,
  };
  // A question and not a number: kept out of every copy and comparison of the sheet.
  return Object.defineProperty(sheet, 'checkFor', { value: checkFor });
}

/* ------------------------------------------------------------------ */
/* choices                                                             */
/* ------------------------------------------------------------------ */

/**
 * Everything the rules ask this hero to pick, one entry per pick. `quiet` are
 * features that ask too and are not listed.
 *
 * "Choose three" is three entries, not one entry holding a list. That way
 * each can be filled once and then kept (the server freezes a made choice,
 * see may_write in tools/table.py), a level that opens a fourth leaves the
 * first three alone, and any screen that can draw one choice can draw them
 * all.
 *
 * A `choice` effect is for the bundled rules only (srd-effects.json):
 *   key, name    what it is stored under and called
 *   options      written out, or `from`: where to find them (choiceOptions)
 *   count        [[level, how many], ...] by class level; one when absent
 *   pool         picks in one pool are never the same twice
 *   changes      'rest' when the rules let it change on a rest
 * An option may carry effects, and one of those may be a further choice.
 */
function resolveChoices(features, ch, sources, quiet = []) {
  const list = [];
  const effects = new Map();        // feature -> effects its picks brought
  const taken = new Map();          // pool -> Set of option keys
  const take = (pool) => taken.get(pool) || taken.set(pool, new Set()).get(pool);
  const asked = new Map();          // pool -> how many picks are drawn from it
  const offer = [];                 // fills in the options, once all is known
  for (const f of features) if (/^feat:/.test(f.id)) take('fighting-style').add(f.id.slice(5));
  for (const id of ch.feats || []) take('fighting-style').add(id);

  const visit = (f, e, prefix = '') => {
    const lvl = f.classLevel ?? 20;
    const of = e.count ? atSteps(e.count, lvl) : 1;
    const most = e.count ? e.count.at(-1)[1] : 1;
    const base = prefix + e.key;
    const pool = e.pool || base;
    const all = choiceOptions(e, f, ch, sources);
    const keyOf = (n) => (most > 1 ? `${base}-${n}` : base);
    const stored = (n) => ch.toggles?.[keyOf(n)] ?? ch.choices?.[keyOf(n)] ?? null;
    // Which of them still stand. An option can need another ("Thirsting
    // Blade" needs "Pact of the Blade"), so this runs until nothing falls.
    let values = [];
    for (let n = 1; n <= of; n += 1) values.push(stored(n));
    const known = new Map(all.map((o) => [o.key, o]));
    const allowed = (v, mine) => {
      const o = known.get(v);
      return Boolean(o) && (o.level || 0) <= lvl && (o.needs || []).every((k) => mine.includes(k));
    };
    for (let again = true; again;) {
      const next = values.map((v, i) => (allowed(v, values) && !take(pool).has(v)
        && (known.get(v).repeatable || values.indexOf(v) === i) ? v : null));
      again = next.some((v, i) => v !== values[i]);
      values = next;
    }
    const entries = values.map((value, i) => ({
      key: keyOf(i + 1),
      name: most > 1 ? `${e.name} ${i + 1}` : e.name,
      from: f.origin,
      value,
      options: [],
      group: base,
      groupName: e.name,
      slot: i + 1,
      of,
      atLevel: e.count?.find(([, n]) => n > i)?.[0] ?? f.level,
      ...(e.changes ? { changes: e.changes } : {}),
      ...(e.from === 'tools' ? { tool: true } : {}),
    }));
    asked.set(pool, (asked.get(pool) || 0) + entries.length);
    // An option that asks for something in turn is closed when every answer
    // to that is spoken for: a warlock has three cantrips that deal damage,
    // so Agonizing Blast can be taken three times.
    offer.push((holds, featSkills, tools) => {
      // Theirs already by way of a feat slot, or the Skilled feat, or a gift.
      const had = (x, key) => (/^(styles|origin feats)$/.test(x.from) && holds.has(key))
        || (x.from === 'skills' && featSkills.has(key)) || ((x.from === 'tools' || x.tools) && tools.has(key));
      const spent = (o) => (o.effects || []).some((x) => x.type === 'choice' && x.pool
        && (asked.get(x.pool) || 0) >= choiceOptions(x, f, ch, sources)
          .filter((y) => !had(x, y.key)).length);
      for (const c of entries) {
        // For setChoice: the class skills due, and what comes from elsewhere.
        if (e.ticked) {
          c.ticks = { ...skillsDue(ch, sources.classes), given: [...featSkills],
            keys: list.filter((x) => x.from_?.e.ticked).map((x) => x.key) };
        }
        c.options = all.filter((o) => allowed(o.key, values) && (o.key === c.value
          || ((o.repeatable || !take(pool).has(o.key)) && !spent(o) && !had(e, o.key))));
        // A pick from before is kept and said, not taken away: with the forge
        // closed nobody could put another in its place.
        if (c.value && e.from !== 'styles' && had(e, c.value)) {
          c.twice = known.get(c.value).label;
          c.problem = `${c.twice} is taken twice. It counts once.`;
        }
      }
    });
    for (const c of entries) {
      Object.defineProperty(c, 'from_', { value: { e, pool }, enumerable: false });
      list.push(c);
      if (!c.value) continue;
      take(pool).add(c.value);
      const got = known.get(c.value);
      if (/^(styles|origin feats)$/.test(e.from) && !features.some((x) => x.id === `feat:${c.value}`)) {
        features.push({ ...f, id: `feat:${c.value}`, name: got.label, text: got.text,
          effects: got.effects || [] });
      } else if (got.effects) {
        effects.set(f, [...(effects.get(f) || []), ...got.effects]);
      }
      for (const deeper of got.effects || []) {
        if (deeper.type === 'choice') visit(f, deeper, `${c.key}-`);
      }
    }
  };
  for (const f of [...features, ...quiet]) {
    for (const e of f.effects || []) if (e.type === 'choice') visit(f, e);
  }

  return {
    list,
    skills: [...take('skill')],
    /** Before settleExpertise: what may still be picked, once the feats are known. */
    settleOptions: (...known) => offer.forEach((fill) => fill(...known)),
    effectsOf: (f) => effects.get(f) || [],
    /** Is this a kind of weapon whose mastery they have practised? */
    masters: (name) => [...take('weapon-mastery')].some(
      (k) => `-${slug(name)}-`.includes(`-${k}-`)),    // so "Longsword +1" counts
    /**
     * Expertise waits until the skills are known, because it can only be
     * taken in one of them. Heroes from before it was asked for have theirs
     * in `expertise`: those fill the first empty places.
     */
    settleExpertise(skillProfs, expertise) {
      const slots = list.filter((c) => c.from_.e.from === 'expertise');
      const mine = new Set();
      const fits = (c, s) => s && skillProfs.has(s) && !mine.has(s)
        && (!c.from_.e.only || c.from_.e.only.includes(s));
      for (const c of slots) {
        const s = ch.choices?.[c.key];
        if (fits(c, s)) { c.value = s; mine.add(s); }
      }
      for (const c of slots) {
        if (c.value) continue;
        const s = [...expertise].find((x) => fits(c, x));
        if (s) { c.value = s; mine.add(s); }
      }
      for (const s of mine) expertise.add(s);
      for (const c of slots) {
        c.options = Object.keys(SKILLS)
          .filter((s) => s === c.value || (fits(c, s) && !expertise.has(s)))
          .map((s) => ({ key: s, label: capital(s) }));
      }
      // Nobody can answer a question that has no answers. It comes back when
      // there is one: expertise waits for a skill to be proficient in. The
      // skill of a species stays, and derive() says why.
      list.splice(0, list.length, ...list.filter((c) => c.value || c.options.length || c.ticks));
    },
  };
}

/** The options of one `choice` effect, as [{key, label, text?, effects?}]. */
function choiceOptions(e, f, ch, sources) {
  const overlay = sources.srdEffects || {};
  const classes = sources.classes || [];
  switch (e.from) {
    case undefined: return e.options || [];
    case 'expertise': return [];                  // settleExpertise fills these
    case 'skills': {
      const have = new Set((ch.skills || []).map((s) => s.toLowerCase()));
      // One ticked for the class may be the answer: the tick is free again then.
      return [...Object.keys(SKILLS)
        .filter((s) => (!e.only || e.only.includes(s)) && (e.ticked || !have.has(s)))
        .map((s) => ({ key: s, label: capital(s), ...(have.has(s) ? { note: 'already ticked',
          text: 'You ticked this for your class. Named here, that tick is free again, and another class skill may be due.' } : {}),
          effects: [{ type: 'proficiency', kind: 'skill', values: [s] }] })),
      ...(e.tools ? choiceOptions({ from: 'tools' }, f, ch, sources) : [])];
    }
    case 'tools': return toolNames(sources.equipment, e.kinds).map((n) => ({ key: slug(n), label: n,
      effects: [{ type: 'proficiency', kind: 'tool', values: [n] }] }));
    case 'styles': return [
      ...(sources.feats || []).filter((x) => x.category === 'Fighting Style')
        .map((x) => ({ key: x.id, label: x.name, text: x.text,
          effects: overlay.feats?.[x.id] || [] })),
      ...(e.options || [])];
    // "Choose a different Origin feat" each time, so not even one that repeats.
    case 'origin feats': return (sources.feats || []).filter((x) => x.category === 'Origin')
      .map((x) => ({ key: x.id, label: x.name, text: x.text }));
    case 'weapons': return (overlay.lists?.weapons || [])
      .filter((w) => !e.match || new RegExp(e.match, 'i').test(w.kind))
      .map((w) => ({ key: slug(w.name), label: `${w.name} (${w.mastery})` }));
    case 'languages': return (overlay.lists?.languages || [])
      .map((n) => ({ key: slug(n), label: n }));
    case 'class options': {
      // The compendium's own list, so its words and its prerequisites are
      // the rulebook's; the overlay adds only what an option does.
      const cls = classes.find((c) => c.id === e.class);
      return (cls?.options?.[e.list] || []).map((o) => {
        const need = o.prerequisite || '';
        return { key: o.id || slug(o.name), label: o.name,
          text: [o.cost, need, o.text].filter(Boolean).join('\n\n'),
          level: o.level || Number(/Level (\d+)\+/.exec(need)?.[1]) || 0,
          needs: [...need.matchAll(/, ([A-Z][A-Za-z' ]+) Invocation/g)].map((m) => slug(m[1])),
          repeatable: o.repeatable || /_Repeatable\._/.test(o.text),
          effects: o.effects || overlay.options?.[e.list]?.[o.name] || [] };
      });
    }
    case 'spells': {
      // From the class lists, which every screen has; not the spell texts.
      const top = Math.min(9, Math.ceil((f.classLevel || 1) / 2));
      const seen = new Map();
      for (const cls of classes) {
        if (e.lists && !e.lists.includes(cls.id)) continue;
        for (const s of cls.spellList || []) {
          if ((e.ritual && !s.ritual) || e.exclude?.includes(s.name)) continue;
          if (e.levels ? !e.levels.includes(s.level) : s.level > top) continue;
          seen.set(s.name, s);
        }
      }
      return [...seen.values()]
        .sort((a, b) => a.level - b.level || a.name.localeCompare(b.name))
        .map((s) => ({ key: slug(s.name),
          label: s.level ? `${s.name} (level ${s.level})` : `${s.name} (cantrip)`,
          effects: [{ type: 'always_prepared_spells', byLevel: { 1: [s.name] },
            ...(e.atWill ? { atWill: true } : {}), ...(e.usesPool ? { pool: e.usesPool } : {}) }] }));
    }
    default: return [];
  }
}

/** The ways of moving besides walking, as a sheet says them: ['fly 60', 'swim 30']. */
export const otherSpeeds = (d) => ['fly', 'climb', 'swim', 'burrow']
  .filter((mode) => mode in d.speeds).map((mode) => `${mode} ${d.speeds[mode]}`);

/**
 * Write one pick down, on the copy of the hero about to be saved.
 *
 * A pick the rules let you change on a rest is kept with the stances
 * (`toggles`), which are never frozen; the rest is part of who they are and
 * goes in `choices`. An empty value takes the pick back.
 */
export function setChoice(character, choice, value) {
  const was = character.choices?.[choice.key];      // another device may have answered since
  const [home, other] = choice.changes ? ['toggles', 'choices'] : ['choices', 'toggles'];
  for (const k of [home, other]) {
    if (character[k] && choice.key in character[k]) {
      character[k] = { ...character[k] };
      delete character[k][choice.key];
    }
  }
  if (value) character[home] = { ...(character[home] || {}), [choice.key]: value };
  // An expertise ticked before it was a choice moves out, or it would stay.
  if (choice.value && choice.value !== value && /expertise/.test(choice.key)
    && (character.expertise || []).length) {
    character.expertise = character.expertise.filter((s) => s.toLowerCase() !== choice.value);
  }
  // The skill of a species or of homebrew is given up. Was it ticked for the class too, it is
  // a class skill again as long as one is due; an answer only taken back ('',
  // not null) leaves the tick, and one too many is said (skillLines). Expertise
  // goes when nothing else gives the skill.
  if (choice.ticks && was && was !== value) {
    const { n, from, given, keys } = choice.ticks;
    const named = keys.map((k) => character.choices?.[k]);
    const ticks = new Set((character.skills || []).map((s) => s.toLowerCase()));
    const others = [...ticks].filter((s) => s !== was && !given.includes(s) && !named.includes(s)).length;
    const stays = ticks.has(was) && (!n || value === '' || (others < n && (!from.length || from.includes(was))));
    const without = (list) => (list || []).filter((s) => s.toLowerCase() !== was);
    if (!stays) character.skills = without(character.skills);
    if (!stays && !given.includes(was)) character.expertise = without(character.expertise);
  }
  return character;
}

const capital = (s) => s.replace(/^./, (m) => m.toUpperCase());

/** Heavy by its category; old saved armour without one, by its name. */
function isHeavy(item) {
  return /heavy/i.test(item.category || '')
    || /^(ring mail|chain mail|splint|plate)/i.test(item.base || item.name || '');
}

/**
 * A shield in the hand, by its name: "Shield", "Shield, +1", "Sentinel
 * Shield", "Shield of the Cavalier". Not a Brooch of Shielding, and not the
 * amulet of a Shield Guardian.
 */
function isShield(item) {
  const name = item.base || item.name || '';
  return /\bshield(?=$|,|\s*[+(]|\s+(of|with)\b)/i.test(name)
    && !/\b(amulet|brooch|potion|ring|scroll|spell|wand)\b/i.test(name);
}

/** The Strength heavy armour asks for. A pack keeps only the armour's name. */
function strengthNeeded(item) {
  if (hindersNobody(item)) return 0;
  const said = /(\d+)/.exec(item?.strength || '')?.[1];
  if (said) return Number(said);
  const name = item?.base || item?.name || '';
  return /^chain mail/i.test(name) ? 13 : /^(splint|plate)/i.test(name) ? 15 : 0;
}

/** Does it give disadvantage on Stealth? As the thing says, or by its name where the pack kept no more. */
function noisy(item) {
  if (!item || hindersNobody(item)) return false;
  if (item.stealth) return /disadvantage/i.test(item.stealth);
  return /^(padded|scale mail|half plate|ring mail|chain mail|splint|plate)/i.test(item.base || item.name || '');
}

/**
 * What this hero is trained to wield and to wear.
 *
 * The first class counts in full, and each later one for what the rules give
 * beside another class: trainingSaid(). A warning that is wrong is worse than
 * one that is missing, so a class, a weapon or an armour we know nothing about
 * is taken as fine, and so is what homebrew says only in words.
 */
function trainingOf(ch, sources, features, granted) {
  const classes = (ch.classes || []).map((c) => (sources.classes || [])
    .find((x) => x.id === String(c.class).toLowerCase()));
  const unknown = !classes.length || classes.some((c) => !c?.weaponProficiencies);
  const values = (kind) => granted.filter((e) => e.kind === kind)
    .flatMap((e) => e.values || []).join(', ');
  const prose = features.filter((f) => !f.bundled)
    .flatMap((f) => (f.text || '').match(/\b(proficien|train)[^.]*/gi) || []);
  const said = classes.map((c, i) => trainingSaid(c, i > 0));
  const arms = [...said.map((x) => x.weapons), values('weapon'), ...prose];
  const armour = [...said.map((x) => x.armour), values('armor'),
    ...prose.filter((t) => /armou?r|shield/i.test(t))].join('; ');
  const known = sources.srdEffects?.lists?.weapons || [];

  return {
    wields(item) {
      if (unknown) return true;
      const book = known.find((w) => new RegExp(`\\b${w.name}\\b`, 'i').test(item.base || item.name || ''));
      const kind = /simple|martial/i.test(item.category || '')
        ? `${item.category} ${item.properties || ''}` : book?.kind || '';
      const group = /simple|martial/i.exec(kind)?.[0];
      if (!group) return true;
      return arms.some((said) => {
        if (book && new RegExp(`\\b${book.name}s?\\b`, 'i').test(said)) return true;
        if (!new RegExp(`\\b${group}\\b`, 'i').test(said)) return false;
        // "Martial weapons that have the Finesse or Light property"
        const only = /martial/i.test(group) && /martial weapons that have the (.+?) propert/i.exec(said);
        return !only || only[1].split(/\W+or\W+|,\s*/).some((p) => new RegExp(`\\b${p}\\b`, 'i').test(kind));
      });
    },
    wears(item) {
      if (unknown) return true;
      const name = item.base || item.name || '';
      const kind = isShield(item) ? 'shield'
        : /\b(light|medium|heavy)\b/i.exec(item.category || '')?.[1]
          || (isHeavy(item) ? 'heavy'
            : /^(hide|chain shirt|scale|breastplate|half plate)/i.test(name) ? 'medium'
              : /^(padded|leather|studded)/i.test(name) ? 'light' : null);
      return !kind || new RegExp(`\\b${kind}s?\\b`, 'i').test(armour);
    },
  };
}

/**
 * Hit Dice by class: how many, of what size, and how many are left. `spent`
 * is kept by class. The bare `remaining` of an older save is not read: no
 * screen could spend a die then, and it stood still while the hero levelled.
 * The die of a class that is not among the rules here is null: it is not known,
 * so none is spent and what was spent stays written.
 */
function hitDicePools(ch, sources) {
  const pools = [];
  for (const entry of ch.classes || []) {
    const id = String(entry.class).toLowerCase();
    const max = Number(entry.level) || 0;
    if (max <= 0) continue;
    const cls = (sources.classes || []).find((c) => c.id === id);
    const twin = pools.find((p) => p.class === id);
    if (twin) twin.max += max;
    else pools.push({ class: id, name: cls?.name || capital(id), die: cls || !sources.classes?.length ? cls?.hitDie || 8 : null, max });
  }
  for (const p of pools) p.left = Math.max(0, p.max - Math.max(0, Number(ch.hitDice?.spent?.[p.class]) || 0));
  if (!pools.length) return { ...(ch.hitDice || {}), pools };
  const sum = (k) => pools.reduce((n, p) => n + p[k], 0);
  return { die: pools[0].die, max: sum('max'), remaining: sum('left'), pools };
}

/**
 * What a pool of points is called, by its name and its class. One of a class of
 * the table's own that something else of the hero has by the same name is
 * called after its class too, so that each keeps its own count: "Coils (Tinker)".
 * The bundled one keeps its name in whatever order the classes stand, and of two
 * of the table's own the first does.
 */
function poolNames(rules) {
  const pools = rules.filter((e) => e.type === 'resource' && !e.replaces);
  const other = new Set();
  pools.forEach((e, i) => {
    const mine = e._from;
    if (mine.columns && pools.some((x, k) => x.name === e.name && x._from.className !== mine.className
      && (!x._from.columns || k < i))) other.add(`${mine.className}|${e.name}`);
  });
  return (name, className) => (other.has(`${className}|${name}`) ? `${name} (${className})` : name);
}

/** A rule with the pool that it is, or pays from, under the name poolNames() gives it. */
function payingFrom(e, poolName) {
  if (!e._from.columns) return e;
  const called = (name) => poolName(name, e._from.className);
  return { ...e, ...(e.type === 'resource' ? { name: called(e.name) } : {}),
    ...(e.cost?.resource ? { cost: { ...e.cost, resource: called(e.cost.resource) } } : {}),
    ...(e.type === 'always_prepared_spells' && e.pool ? { pool: called(e.pool) } : {}),
    ...(e.gives?.pool ? { gives: { ...e.gives, pool: called(e.gives.pool) } } : {}) };
}

/** The better of two single-size dice expressions. */
function biggerDie(a, b) {
  const top = (x) => { const m = /^(\d+)d(\d+)$/.exec(x || ''); return m ? m[1] * m[2] : 0; };
  return top(b) > top(a) ? b : a;
}

/* ------------------------------------------------------------------ */
/* sources                                                             */
/* ------------------------------------------------------------------ */

function collectFeatures(ch, sources, worn = []) {
  const out = [];
  const overlay = sources.srdEffects || {};
  const push = (f, origin, level, extra = {}) => {
    if (!f) return;
    out.push({
      name: f.name, text: f.text || f.description || '',
      level: level ?? f.level ?? 1, origin,
      effects: f.effects || [], id: f.id || `${origin}:${f.name}`,
      ...extra,
    });
  };

  const species = (sources.species || []).find((s) => s.id === ch.species);
  if (species) {
    const traitEffects = overlay.species?.[species.id] || {};
    for (const t of species.traits || []) {
      push({ ...t, effects: skillTrait(species, t, t.effects?.length ? t.effects : traitEffects[t.name] || []) },
        `Species (${species.name})`, 1);
    }
  }

  const bg = (sources.backgrounds || []).find((b) => b.id === ch.background);
  if (bg) {
    const { skills } = backgroundGifts(bg);
    push({ name: bg.name, text: bg.text,
      effects: skills.length ? [{ type: 'proficiency', kind: 'skill', values: skills }] : [] }, 'Background', 1);
  }

  for (const entry of ch.classes || []) {
    const cls = (sources.classes || []).find(
      (c) => c.id === String(entry.class).toLowerCase(),
    );
    if (cls) {
      const classEffects = overlay[cls.id] || {};
      for (const [i, f] of (cls.features || []).entries()) {
        if (f.level > entry.level) continue;
        // SRD features carry no effects of their own; the overlay supplies the
        // mechanically load-bearing ones (resource pools, unarmored defense).
        push({ ...f, effects: cls.custom ? brewSkills(cls.id, cls.features, i, f.effects || []) : classEffects[f.name] || [] },
          `${cls.name} ${f.level}`, f.level,
          { classLevel: entry.level, className: cls.name, bundled: !cls.custom, columns: cls.columns });
      }
      // Subclass: homebrew FIRST, then bundled. On an id collision the
      // ingested version wins - the user (or the corpus harness) put it
      // there deliberately, and the bundled SRD copy carries thinner
      // mechanics. The old SRD-first order silently shadowed every corpus
      // brew whose id matched a bundled subclass, so the simulator measured
      // the compendium's empty effect lists while claiming to measure the
      // mapper's output.
      const brewed = (sources.homebrew || []).find((h) => h.id === entry.subclass && !NEW_KINDS.includes(h.kind));
      const sub = brewed || (cls.subclasses || []).find((s) => s.id === entry.subclass);
      if (sub) {
        for (const [i, f] of (sub.features || []).entries()) {
          if (f.level > entry.level) continue;
          // SRD SUBCLASS features need the overlay too. Applying it only to
          // class features left every SRD subclass mechanically inert - the
          // Open Hand monk had literally zero control, which made it useless
          // as a comparison baseline. Homebrew subclasses carry their own
          // effects from ingest, so this only fills in bundled content.
          push(
            { ...f, effects: brewed ? brewSkills(sub.id, sub.features, i, f.effects?.length ? f.effects : classEffects[f.name] || [])
              : (f.effects || []).length ? f.effects : (classEffects[f.name] || []) },
            `${sub.name} ${f.level}`, f.level,
            { classLevel: entry.level, className: cls.name, bundled: !brewed, columns: cls.columns },
          );
        }
      }
    }
  }

  // Feats, the hero's old `feats` list included, come from heroFeats().
  (ch.customFeatures || []).forEach((f, i, all) => push({ ...f, effects: brewSkills('own', all, i, f.effects || []) }, 'Custom', f.level));
  for (const w of worn) {
    if (w.counted) out.push({ id: `item:${w.key}`, name: w.name, origin: 'Item', level: 1, effects: w.effects, text: '' });
  }
  // `bundled`: the words of a table's rule are read for no training, as the bundled books' are not.
  for (const r of rulesOnSheet(sources.tableRules, ch.id, sources.ruleCounts)) push(r, 'Table rule', 1, { bundled: true });
  for (const r of grownThings(ch, sources.tableRules)) push(r, 'Item', 1, { bundled: true });

  // A Fighting Style works the same however it was come by, and once.
  const styles = new Set();
  for (const f of out) {
    const id = /^feat:(.+)$/.exec(f.id)?.[1];
    if (!id || !overlay.feats?.[id]) continue;
    f.effects = styles.has(id) ? [] : overlay.feats[id];
    styles.add(id);
  }
  return out;
}

/** Where notHere() looked for each. */
const LIST_WITH = { class: 'classes', subclass: 'homebrew', species: 'species', background: 'backgrounds', feat: 'feats' };

/**
 * Maximum hit points, derived rather than stored.
 *
 * This used to read ch.hp.max straight back out, which was set to 10 when the
 * character was created and never recalculated. Every character in the app had
 * 10 HP at every level, and no screen let you edit it - while the simulator
 * computed HP properly, so the two engines disagreed about the single most
 * important number on the sheet.
 *
 * Uses the 2024 fixed-value rule and the SAME arithmetic as the simulator's
 * makeCharacter(): maximum die at first level, the die's average (die/2 + 1)
 * for every level after, Constitution modifier on every level. Multiclassing
 * only gets the maximum-die bonus once, for the very first level taken.
 *
 * `ch.hp.override` wins if set, so a table that rolls for HP - or a DM handing
 * out a flat total - is not fought with. current/temp stay stored, because
 * those are play state and deriving them would undo every point of damage on
 * the next render.
 *
 * `less` is what bites take from it. It stays at 1 or more, and `under` is how
 * much of them was not taken for that: core/giving.js gives that much less back.
 */
export function hitPoints(ch, sources, conMod = 0, bonus = 0, more = 0, less = 0) {
  const kept = Number(ch.hp?.max || 0);
  const stored = {
    current: Number(ch.hp?.current ?? 0),
    temp: Number(ch.hp?.temp || 0),
  };
  const override = Number(ch.hp?.override || 0);

  let max = 0;
  let first = true;
  for (const entry of ch.classes || []) {
    const level = Number(entry.level) || 0;
    if (level <= 0) continue;
    const die = (sources.classes || []).find((c) => c.id === entry.class)?.hitDie || 8;
    const avg = Math.floor(die / 2) + 1;
    // First level of the FIRST class takes the whole die; everything else takes
    // the average. Con applies to every level, including levels from a second
    // class, which is why this is summed per entry rather than per character.
    max += (first ? die : avg) + conMod;
    max += (level - 1) * (avg + conMod);
    first = false;
  }
  // A negative Con on a low-level character must not produce 0 or less.
  // What Aid gives is on top of a maximum that was rolled as well.
  // With a class, a species or a feat that is not here the sum is a guess, so
  // the maximum that was saved stands, as app.js leaves it. A list nobody gave
  // is no list to miss a thing in.
  if (!override && kept > 0 && notHere(ch, sources, sources.homebrew).some((g) => sources[LIST_WITH[g.what]]?.length)) max = 0;
  const known = Boolean(override || max);
  const top = known ? (override || max + bonus) + more - less : Number(ch.hp?.max || 0);
  max = Math.max(1, top);
  const under = less > 0 ? (known ? 1 - top : Math.trunc(Number(ch.hp?.under))) || 0 : 0;

  // Current HP is play state, so it is taken as-is and only clamped to the
  // maximum. Nothing clever here on purpose: an earlier version tried to infer
  // "this character was at full health under its old maximum" by comparing
  // current against the STORED max, which is stale the moment HP becomes
  // derived - so a character on 27 of a stale max of 10 read as full and
  // healed itself on every render. Damage could never stick.
  //
  // Migrating a character whose stored maximum is out of date is a WRITE, and
  // writes belong in app.js where saving is allowed, not in a pure function.
  return {
    max,
    current: ch.hp?.current === undefined
      ? max
      : Math.max(0, Math.min(stored.current, max)),
    temp: stored.temp,
    derived: !override,
    ...(less > 0 ? { less } : {}),
    ...(under > 0 ? { under } : {}),
  };
}

/**
 * The hit points to save for a hero whose sheet says `now` (derive().hp), or
 * the very ones they have when those are right. Who was whole stays whole, and
 * who was hurt stays hurt: 1 of 1 under a bite that took the rest is hurt.
 */
export function hpInLine(ch, now) {
  const kept = ch.hp || {};
  const max = Number(kept.max || 0);
  if (max === now.max && (kept.under || 0) === (now.under || 0)) return ch.hp;
  const held = max === 1 && (now.less || kept.under);
  const whole = kept.current === undefined || (Number(kept.current) >= max && !held);
  const { under: _, ...rest } = kept;
  return { ...rest, max: now.max, current: whole ? now.max : Math.min(Number(kept.current), now.max), ...(now.under ? { under: now.under } : {}) };
}

/** Feet a turn, which the compendium has only in the species' own words. */
function speciesSpeed(ch, sources) {
  const species = (sources.species || []).find((s) => s.id === ch.species);
  return Number(/\*\*Speed:\*\*\s*(\d+)/.exec(species?.text || '')?.[1]) || 30;
}

/** Small or Medium carry alike, so whichever the text says first will do. */
function speciesSize(ch, sources) {
  const species = (sources.species || []).find((s) => s.id === ch.species);
  const said = /\*\*Size:\*\*\s*(\w+)/.exec(species?.text || '')?.[1];
  return SIZES.includes(said) ? said : 'Medium';
}

function classSaves(ch, sources) {
  const first = (ch.classes || [])[0];
  if (!first) return [];
  const cls = (sources.classes || []).find(
    (c) => c.id === String(first.class).toLowerCase(),
  );
  return cls?.savingThrows || [];
}

/** A class that asks for saves without casting: the ability its own words name. */
function featureAbility(features, className, id) {
  for (const f of features) {
    const said = f.className === className
      && /\b8 plus your (Str|Dex|Con|Int|Wis|Cha)\w* modifier and Proficiency Bonus/i.exec(f.text || '');
    if (said) return said[1].toLowerCase();
  }
  return id === 'monk' ? 'wis' : null;
}

/** Cantrip/prepared allowances summed across casting classes, or null. */
function spellBudgetFor(ch, sources) {
  let budget = null;
  for (const entry of ch.classes || []) {
    const def = (sources.classes || []).find(
      (x) => x.id === String(entry.class).toLowerCase());
    const b = def ? spellBudget(def, entry.level) : null;
    if (!b) continue;
    budget = budget || { cantrips: 0, prepared: 0 };
    budget.cantrips += b.cantrips;
    budget.prepared += b.prepared;
  }
  return budget;
}

/** What a magic weapon or armour adds, 0 to 3, once it is attuned to if it asks for that. */
function magicBonus(item) {
  if (item.attunement && !item.attuned) return 0;
  return Math.min(3, Math.max(0, Math.trunc(Number(item.bonus)) || 0));
}

function armorAc(item, dexMod) {
  const spec = String(item.ac || item.armorClass || '10');
  const base = parseInt(spec, 10) || 10;
  if (/\+\s*dex/i.test(spec)) {
    const cap = /max\s*(\d+)/i.exec(spec);
    const capped = cap ? Math.min(dexMod, parseInt(cap[1], 10)) : dexMod;
    return base + (/\(max 2\)/i.test(spec) ? Math.min(dexMod, 2) : capped);
  }
  return base;
}

function dedupe(list) {
  return [...new Set(list.map((s) => String(s).toLowerCase()))];
}
