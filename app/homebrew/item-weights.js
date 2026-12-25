/**
 * How strong an item is, from the size of its powers.
 *
 * Every power is sized first: its spell level, damage, how many it reaches, what
 * it does to them, for how long, and how hard the saving throw is. The sizes
 * are then weighed with a few numbers that anybody can read. The numbers were
 * set by tools/item_scale.mjs on the official items, and tested there only on
 * items that they were not set from. Rarity is a loose label: one step off is
 * as near as this comes.
 */

import { rulesOn } from '../core/items.js';
import { plainBonus } from './parse-content.js';

/** Names of the official spells, one row for each level from 0. */
const SPELLS = [
  'acid splash, chill touch, dancing lights, druidcraft, eldritch blast, elementalism, fire bolt, guidance, light, mage hand, '
    + 'mending, message, minor illusion, poison spray, prestidigitation, produce flame, ray of frost, resistance, sacred flame, '
    + 'shillelagh, shocking grasp, sorcerous burst, spare the dying, starry wisp, thaumaturgy, true strike, vicious mockery',
  'alarm, animal friendship, bane, bless, burning hands, charm person, chromatic orb, color spray, command, comprehend languages, '
    + 'create or destroy water, cure wounds, detect evil and good, detect magic, detect poison and disease, disguise self, dissonant '
    + 'whispers, divine favor, divine smite, ensnaring strike, entangle, expeditious retreat, faerie fire, false life, feather fall, find '
    + 'familiar, floating disk, fog cloud, goodberry, grease, guiding bolt, healing word, hellish rebuke, heroism, hex, hideous laughter, '
    + 'hunter\'s mark, ice knife, identify, illusory script, inflict wounds, jump, longstrider, mage armor, magic missile, protection from '
    + 'evil and good, purify food and drink, ray of sickness, sanctuary, searing smite, shield, shield of faith, silent image, sleep, '
    + 'speak with animals, thunderwave, unseen servant',
  'acid arrow, aid, alter self, animal messenger, arcane lock, arcanist\'s magic aura, augury, barkskin, blindness/deafness, blur, '
    + 'calm emotions, continual flame, darkness, darkvision, detect thoughts, dragon\'s breath, enhance ability, enlarge/reduce, enthrall, '
    + 'find steed, find traps, flame blade, flaming sphere, gentle repose, gust of wind, heat metal, hold person, invisibility, knock, '
    + 'lesser restoration, levitate, locate animals or plants, locate object, magic mouth, magic weapon, mind spike, mirror image, misty '
    + 'step, moonbeam, pass without trace, phantasmal force, prayer of healing, protection from poison, ray of enfeeblement, rope trick, '
    + 'scorching ray, see invisibility, shatter, shining smite, silence, spider climb, spike growth, spiritual weapon, suggestion, '
    + 'warding bond, web, zone of truth',
  'animate dead, beacon of hope, bestow curse, blink, call lightning, clairvoyance, conjure animals, counterspell, create food and '
    + 'water, daylight, dispel magic, fear, fireball, fly, gaseous form, glyph of warding, haste, hypnotic pattern, lightning bolt, magic '
    + 'circle, major image, mass healing word, meld into stone, nondetection, phantom steed, plant growth, protection from energy, remove '
    + 'curse, revivify, sending, sleet storm, slow, speak with dead, speak with plants, spirit guardians, stinking cloud, tiny hut, '
    + 'tongues, vampiric touch, water breathing, water walk, wind wall',
  'arcane eye, aura of life, banishment, black tentacles, blight, charm monster, compulsion, confusion, conjure minor elementals, '
    + 'conjure woodland beings, control water, death ward, dimension door, divination, dominate beast, fabricate, faithful hound, fire '
    + 'shield, freedom of movement, giant insect, greater invisibility, guardian of faith, hallucinatory terrain, ice storm, locate '
    + 'creature, phantasmal killer, polymorph, private sanctum, resilient sphere, secret chest, stone shape, stoneskin, vitriolic sphere, '
    + 'wall of fire',
  'animate objects, antilife shell, arcane hand, awaken, cloudkill, commune, commune with nature, cone of cold, conjure elemental, '
    + 'contact other plane, contagion, creation, dispel evil and good, dominate person, dream, flame strike, geas, greater restoration, '
    + 'hallow, hold monster, insect plague, legend lore, mass cure wounds, mislead, modify memory, passwall, planar binding, raise dead, '
    + 'reincarnate, scrying, seeming, summon dragon, telekinesis, telepathic bond, teleportation circle, tree stride, wall of force, wall '
    + 'of stone',
  'blade barrier, chain lightning, circle of death, conjure fey, contingency, create undead, disintegrate, eyebite, find the path, '
    + 'flesh to stone, forbiddance, freezing sphere, globe of invulnerability, guards and wards, harm, heal, heroes\' feast, instant '
    + 'summons, irresistible dance, magic jar, mass suggestion, move earth, planar ally, programmed illusion, sunbeam, transport via '
    + 'plants, true seeing, wall of ice, wall of thorns, wind walk, word of recall',
  'arcane sword, conjure celestial, delayed blast fireball, divine word, etherealness, finger of death, fire storm, forcecage, '
    + 'magnificent mansion, mirage arcane, plane shift, prismatic spray, project image, regenerate, resurrection, reverse gravity, '
    + 'sequester, simulacrum, symbol, teleport',
  'animal shapes, antimagic field, antipathy/sympathy, befuddlement, clone, control weather, demiplane, dominate monster, earthquake, '
    + 'glibness, holy aura, incendiary cloud, maze, mind blank, power word stun, sunburst, tsunami',
  'astral projection, foresight, gate, imprisonment, mass heal, meteor swarm, power word heal, power word kill, prismatic wall, '
    + 'shapechange, storm of vengeance, time stop, true polymorph, true resurrection, weird, wish',
];
const LEVEL = new Map(SPELLS.flatMap((row, level) => row.split(', ').map((name) => [name, level])));

const mean = (dice) => { const m = /(\d+)d(\d+)(?:\s*\+\s*(\d+))?/.exec(dice || ''); return m ? m[1] * (Number(m[2]) + 1) / 2 + Number(m[3] || 0) : 0; };
const most = (list) => Math.max(0, ...list);
const all = (text, re) => [...text.matchAll(re)];

/** A tenth of all but the first of a list that goes down. */
const tail = (list) => 0.1 * list.slice(1).reduce((a, b) => a + b, 0);

/** What is done to a creature: 3 takes it out of the fight, 2 half of it, 1 is a nuisance. */
const DONE = [
  [3, /\b(?:dies?\b|paraly[sz]ed|petrified|stunned|unconscious|incapacitated|dominat|banish|under your control|swallowed|obliterated|drops? to 0|reduced? to 0 hit)/i],
  [2, /\b(?:charmed|frightened|restrained|blinded|poisoned|speed (?:is|becomes|reduced to) 0|grappled|can't (?:act|cast)|turned to|exhaustion)/i],
  [1, /\b(?:prone|deafened|disadvantage|can't take reactions|unable to|slowed|speed (?:is )?(?:halved|reduced)|pushed|catch fire|burning)/i],
];

/** How long it lasts, in steps: 0 a turn or at once, 1 a minute, 2 an hour, 3 longer. */
function lasts(text) {
  const each = all(text, /(\d+|an?|one) (round|minute|hour|day|week|month|year)s?\b/gi).map(([, n, unit]) => {
    const minutes = (Number(n) || 1) * { round: 0.1, minute: 1, hour: 60, day: 1440, week: 1e4, month: 4e4, year: 5e5 }[unit.toLowerCase()];
    return minutes >= 480 ? 3 : minutes >= 30 ? 2 : minutes >= 1 ? 1 : 0;
  });
  return Math.max(most(each), /\b(?:permanent|until (?:it is )?(?:dispelled|removed)|forever)/i.test(text) ? 3 : 0);
}

/**
 * The size of one power: {level, damage, heals, many, does, lasts, dc}.
 * `level` is null for what is no spell; `many` 0 one target, 1 a few, 2 a crowd.
 */
export function sizeOf(e) {
  const text = `${e.text || ''}`;
  const spell = /^Cast (.+?)(?: \(level (\d)\))?$/i.exec(e.name || '');
  const level = spell && LEVEL.has(spell[1].toLowerCase()) ? Number(spell[2]) || LEVEL.get(spell[1].toLowerCase()) : null;
  const dice = [...all(text, /(\d+d\d+(?:\s*\+\s*\d+)?)(?=[^.]{0,30}damage)/gi).map((m) => mean(m[1])), ...all(text, /\bextra (\d+)(?= \w+ damage)/gi).map((m) => Number(m[1]))].sort((a, b) => b - a);
  const harm = (dice[0] || 0) + tail(dice);
  const dc = Number(e.save?.dc ?? e.dc) || Number(/\bDC (\d+)/.exec(text)?.[1]) || 0;
  return {
    level, damage: harm, heals: mean(e.heals) || Number(e.heals) || mean(e.temp) || Number(e.temp) || most(all(text, /regains? (\d+d\d+(?:\s*\+\s*\d+)?) hit points/gi).map((m) => mean(m[1]))),
    many: /\b(?:each|every|all|any) (?:other )?(?:creatures?|enem|target)|\b(?:cone|line|sphere|emanation|cube|cylinder|radius)\b/i.test(text) ? 2 : /\b(?:two|three|four|up to \w+) (?:other )?(?:creatures|targets)/i.test(text) ? 1 : 0,
    does: e.save || e.type === 'hit_save' || e.nat ? DONE.find(([, re]) => re.test(text))?.[0] || 0 : 0,
    lasts: lasts(text), dc,
  };
}

/** What words alone say of a power, as the level of a spell that does it. */
const SAID = [
  [9, /\bwish\b|\braises? the dead|\breturn(?:s|ed)? to life|\bimmune to all damage|\bresistance to all damage/i],
  [7, /\bother planes? of existence|\bplane shift|\bto another plane|\bportal to/i],
  [5, /\b(?:score|strength|dexterity|constitution|intelligence|wisdom|charisma) increases? by|\bethereal|\bsummon|\bunder your (?:control|command)|\bobeys? (?:you|your)|\bfriendly to you|\bcancels? (?:a|the) spell|\btakes? no damage/i],
  [4, /\bteleport|\bcritical hit against you|\bspells? (?:has|have) no effect/i],
  [3, /\b(?:fly|flying) speed|\binvisib|\bimmunity to|\bspeed is doubled|\bextra action|\btruesight/i],
  [2, /\bblindsight|\bresistance to|\badvantage on (?:all )?attack|\bclimb speed|\bread (?:the )?(?:surface )?thoughts/i],
];

/** One number for a power that is used: about the level of the spell that does as much. */
export function power(e) {
  const s = sizeOf(e);
  if (s.level !== null) return Math.max(0.5, s.level);
  const said = /\(level (\d)\)/i.exec(e.name || '');
  if (said) return Number(said[1]);
  const harm = s.damage / 5 + (s.damage ? s.many * 0.6 : 0);
  const does = s.does ? s.does * (0.8 + 0.25 * s.lasts) + s.many * 0.5 : 0;
  const lays = (e.lays?.effects || []).reduce((n, x) => n + laid(x), 0) * (0.7 + 0.15 * Math.min(3, Math.log10(1 + (e.lays?.minutes || 1))));
  return Math.min(12, Math.max(0.5, harm + 0.5 * does, does + 0.5 * harm, s.heals / 7, lays, SAID.find(([, re]) => re.test(e.text || ''))?.[0] || 0));
}

/** The same for what a power lays on somebody. */
function laid(e) {
  const v = Math.abs(val(e));
  switch (e.type) {
    case 'speed_grant': return e.mode === 'fly' ? 3 : 1;
    case 'ability_set': return Math.max(0, (v - 18) / 1.2);
    case 'ac_bonus': case 'save_bonus': return v;
    case 'resistance': return Math.min(5, 0.6 + 0.6 * (e.types || []).length);
    case 'immunity': return 2 * (e.types || []).length;
    case 'condition_immunity': case 'advantage_rule': case 'damage_rider': return 1;
    default: return 0.5;
  }
}

/** The strongest thing that a sentence says, for what is in the words and in no rule. */
export function inWords(sentence) {
  const spells = /\bcast|\bspell/i.test(sentence) ? all(sentence, /_([A-Z][^_]+)_|\bcast (?:the )?([a-z' ]+?)(?= spell| from| \(|[,.;]| as | at | on )/g).map(([, a, b]) => LEVEL.get((a || b).toLowerCase()) ?? 0) : [];
  const p = power({ text: sentence, save: /saving throw/i.test(sentence) });
  return Math.max(p > 0.5 ? p : 0, most(spells));
}
export const sentences = (text) => String(text || '').split(/(?<=[.!?:])\s+|\n+/).filter((x) => /\w/.test(x));

const val = (e) => (typeof e.value === 'number' ? e.value : 2);

/** The sizes that are weighed. Each is a plain count, and more is stronger. */
export const FEATURES = {
  plus: 'the plus of a weapon or ammunition', armour: 'the plus of armour or a shield', guard: 'to armour class and saves',
  magic: 'to spell save DC and spell attacks', dice: 'extra damage on a hit', onHit: 'what follows a hit',
  score: 'ability scores', ward: 'resistances and immunities', edge: 'advantage and skills',
  power: 'its strongest power, and a tenth of the others', single: 'the same for what is used up', free: 'the strongest power that costs nothing', dc: 'the saving throw against it',
  bound: 'attunement', spent: 'gone once it is used', curse: 'its curse',
};

export function features(record) {
  const rules = rulesOn({ effects: record.effects || [] });
  const [good, bad] = [rules.filter((e) => !e.curse), rules.filter((e) => e.curse)];
  // What a power lays on somebody for a time is part of the size of that power.
  const sum = (types, of) => good.reduce((n, e) => (types.includes(e.type) ? n + of(e) : n), 0);
  const armour = /^armou?r|shield/i.test(record.kind || '');
  // The plus of a wand is for spells, and is counted there.
  const plus = /^wand/i.test(record.kind || '') ? 0 : Number(record.bonus) || 0;
  const used = good.filter((e) => ['action_option', 'reaction_option'].includes(e.type));
  const real = used.filter((e) => sizeOf(e).level !== null || e.save || e.cost || e.consumes || e.lays || e.heals || power(e) > 1);
  const sizes = real.map(power).sort((a, b) => b - a);
  const passive = good.filter((e) => e.type === 'speed_grant' || e.type === 'speed_bonus').map((e) => (e.mode === 'fly' ? 3 : Math.min(2, 0.5 + Math.max(0, val(e)) / 30)));
  const top = Math.max(sizes[0] || 0, most(passive), most(sentences(record.text).map(inWords))) + tail(sizes);
  const once = good.some((e) => e.consumes) || /potion|scroll|ammunition|\boil\b/i.test(`${record.kind || ''} ${record.name || ''}`);
  const dcs = [...used, ...good.filter((e) => e.type === 'hit_save')].map((e) => sizeOf(e).dc);
  // A save that is in the words alone counts as well.
  const more = [...new Set(sentences(record.text).flatMap((x) => all(x, /\bDC (\d+)\b[^.]*\bsav(?:e|ing throw)\b/g).map((m) => Number(m[1]))))].filter((n) => !dcs.includes(n));
  const hard = [0, ...[...dcs, ...more].map((dc) => Math.max(0, (dc - 7) / 5))].sort((a, b) => b - a);
  return {
    plus: armour ? 0 : plus, armour: armour ? plus : 0,
    guard: sum(['ac_bonus'], val) + sum(['save_bonus'], (e) => val(e) * (e.abilities ? 0.4 : 1)),
    magic: sum(['spell_dc'], val) + sum(['spell_attack', 'check_bonus'], (e) => val(e) * 0.6),
    dice: Math.min(8, sum(['damage_rider'], (e) => mean(e.dice) * (e.requiresToggle ? 0.5 : e.cost ? 0.4 : e.when ? 0.5 : 1) / 3.5) + sum(['crit_range'], (e) => (20 - e.range) * 0.6)),
    onHit: Math.min(8, sum(['hit_save'], (e) => (e.nat ? 0.5 : 1.2) * (0.6 + 0.5 * sizeOf(e).does + sizeOf(e).damage / 10))),
    score: sum(['ability_set'], (e) => Math.max(0, (val(e) - 17) / 2)) + sum(['ability_change'], (e) => Math.max(0, val(e) / 2)) + sum(['hp_max'], (e) => val(e) / 10),
    ward: Math.min(4, sum(['resistance'], (e) => Math.min(3, (e.types || []).length)) + sum(['immunity'], (e) => 2 * (e.types || []).length) + sum(['condition_immunity'], (e) => 0.7 * (e.conditions || []).length)),
    edge: Math.min(3, sum(['advantage_rule'], (e) => (e.mode === 'disadvantage' ? 0 : 1)) + sum(['skill_bonus', 'initiative_bonus'], (e) => val(e) * 0.4) + sum(['proficiency'], () => 0.5)),
    power: once ? 0 : top / 3, single: once ? top / 3 : 0,
    free: most(real.filter((e) => !e.cost && !e.consumes).map(power)) / 3,
    dc: hard[0] + tail(hard),
    bound: record.attunement ? 1 : 0, spent: once ? 1 : 0, curse: bad.length || record.curse ? 1 : 0,
  };
}

/** What tools/item_scale.mjs found. `cuts` lie between the rarities, from common to legendary. */
export const MODEL = {
  start: 1.36,
  cuts: [1.36, 1.98, 2.5, 3.17],
  weights: { plus: 0.43, armour: 0.66, guard: 0.09, magic: 0.48, dice: 0.15, onHit: 0.09, score: 0.37, ward: 0.1, edge: 0.04, power: 0.4, single: 0.4, free: 0.18, dc: 0.1, bound: 0.31, spent: -0.01, curse: -0.12 },
};

/** {score, rarity, sizes}: `score` in steps of rarity, `rarity` 0 for common up to 4, `sizes` what was counted. */
export function strength(record) {
  const sizes = features(record);
  const score = MODEL.start + Object.entries(sizes).reduce((n, [k, v]) => n + v * (MODEL.weights[k] || 0), 0);
  return { score, rarity: MODEL.cuts.filter((c) => score > c).length, sizes };
}

/** How it is used, so that a potion stands beside potions. */
const sort = (r) => (/potion|scroll|ammunition|\boil\b/i.test(`${r.kind} ${r.name}`) || (r.effects || []).some((e) => e.consumes) ? 'used up' : /^weapon/i.test(r.kind || '') ? 'weapon' : /^armou?r/i.test(r.kind || '') ? 'armour' : /^(?:wand|staff|rod)/i.test(r.kind || '') ? 'wand' : 'worn');

/** The `n` of `books` that are most like it, by what is weighed. One of a family, such as the Ioun Stones. */
export function alike(record, books, n = 3) {
  const { sizes: mine, score } = strength(record);
  const far = (b) => { const s = strength(b); return Object.keys(FEATURES).reduce((t, k) => t + Math.abs(mine[k] - s.sizes[k]) * (0.15 + Math.abs(MODEL.weights[k] || 0)), Math.abs(score - s.score)); };
  const seen = new Set();
  return books.filter((b) => sort(b) === sort(record) && b.name !== record.name && /^(?:common|uncommon|rare|very rare|legendary)$/i.test(b.rarity || ''))
    .map((b) => ({ b, d: far({ ...b, bonus: b.bonus || plainBonus(b.kind, b.text) }) })).sort((x, y) => x.d - y.d)
    .filter(({ b }) => { const f = b.name.replace(/\s*[(,+].*/, ''); return !seen.has(f) && seen.add(f); })
    .slice(0, n).map(({ b }) => b);
}
