/**
 * Making a magic item, saying how strong one is, and changing its numbers.
 *
 * A made item is written first and then read by item-rules.js, like one that
 * was brought in. So its words and its rules cannot say two different things.
 * Changing a number changes it in both: in the words and in the rules.
 */

import { seededRng } from '../core/rng.js';
import { slug } from '../core/rules2024.js';
import { describeEffect } from './effects.js';
import { suggestForItem } from './item-rules.js';
import { plainBonus } from './parse-content.js';
import { MODEL, sentences, strength } from './item-weights.js';

export const RARITIES = ['Common', 'Uncommon', 'Rare', 'Very Rare', 'Legendary'];
const clone = (x) => structuredClone(x);
const clamp = (n, lo, hi) => Math.max(lo, Math.min(hi, n));

/* ------------------------------------------------------------------ */
/* dice                                                                */
/* ------------------------------------------------------------------ */

const SIDES = [4, 6, 8, 10, 12];
const partsOf = (dice) => /^(\d+)d(\d+)(?:([+-]\d+))?$/.exec(String(dice).replace(/\s+/g, '')) || null;
export const average = (dice) => { const m = partsOf(dice); return m ? m[1] * (Number(m[2]) + 1) / 2 + Number(m[3] || 0) : 0; };
/** The next dice up or down: 1d4, 1d6 ... 1d12, 2d8. Never below 1d4. */
export function nextDice(dice, step) {
  const m = partsOf(dice);
  if (!m) return dice;
  const [n, at, more] = [Number(m[1]), SIDES.indexOf(Number(m[2])), m[3] || ''];
  if (at < 0) return dice;
  if (step > 0) return at < 4 ? `${n}d${SIDES[at + 1]}${more}` : `${n + 1}d8${more}`;
  return at > 0 ? `${n}d${SIDES[at - 1]}${more}` : n > 1 ? `${n - 1}d8${more}` : dice;
}

/* ------------------------------------------------------------------ */
/* the numbers of an item                                              */
/* ------------------------------------------------------------------ */

const DAMAGE = '(?:acid|bludgeoning|cold|fire|force|lightning|necrotic|piercing|poison|psychic|radiant|slashing|thunder)';
/** What "+1 bonus to ..." is called in the words, for each rule that is such a bonus. */
const NAMED = { ac_bonus: '(?:AC|armou?r class)', save_bonus: 'saving throws', check_bonus: 'ability checks', initiative_bonus: 'initiative', spell_dc: '(?:the )?spell save DC', spell_attack: 'spell attack(?: roll)?s' };
const allRules = (effects) => (effects || []).flatMap((e) => [e, ...(e.lays?.effects || [])]);

/**
 * Every number on it that can be turned: {key, label, value, kind, min, max}.
 * `kind` 'dice' is turned with nextDice(), the others by one.
 */
export function knobs(record) {
  const out = [];
  const add = (k) => { if (!out.some((x) => x.key === k.key)) out.push(k); };
  if (record.bonus) add({ key: 'bonus', label: 'Bonus', kind: 'plus', value: record.bonus, min: 1, max: 3 });
  const rules = allRules(record.effects);
  for (const e of rules) {
    if (e.type in NAMED && typeof e.value === 'number' && e.value > 0) {
      add({ key: `value:${e.type}`, label: { ac_bonus: 'To armour class', save_bonus: 'To saving throws', check_bonus: 'To ability checks', initiative_bonus: 'To initiative', spell_dc: 'To spell save DC', spell_attack: 'To spell attacks' }[e.type],
        kind: 'plus', value: e.value, min: 1, max: 5 });
    }
    if (e.type === 'resource' && Number(e.max) > 1) {
      add({ key: `max:${e.name}`, label: e.name, kind: 'number', value: Number(e.max), min: 1, max: 30 });
      if (partsOf(e.regain)) add({ key: `regain:${e.name}`, label: `${e.name} back at dawn`, kind: 'dice', value: e.regain.replace(/\s+/g, '') });
    }
  }
  const words = `${record.text || ''}\n${record.curse || ''}`;
  const dcs = [...words.matchAll(/\bDC (?:of )?(\d+)\b/g)].map((m) => Number(m[1])).concat(rules.flatMap((e) => [e.dc, e.save?.dc]).filter((n) => typeof n === 'number'));
  const many = new Set(dcs).size > 1;
  for (const dc of new Set(dcs)) add({ key: `dc:${dc}`, label: many ? `Save DC (${dc})` : 'Save DC', kind: 'number', value: dc, min: 8, max: 25 });
  const dice = [...words.matchAll(new RegExp(`\\b(\\d+d\\d+)(?= (?:magical )?(?:(${DAMAGE})(?: or [^.]*?)? )?damage)`, 'gi'))].map((m) => m[1])
    .concat(rules.filter((e) => ['damage_rider', 'weapon_change'].includes(e.type) && !/^more if /.test(e.when || '')).map((e) => e.dice), rules.map((e) => e.die)).filter(partsOf);
  for (const d of new Set(dice)) add({ key: `dice:${d}`, label: `Damage (${d})`, kind: 'dice', value: d });
  return out;
}

/** Each "+1 bonus to this and that", up to the next such. */
const phrases = (n) => new RegExp(`\\+${n}((?: magical)? bonus to (?:(?!\\+\\d)[^.;])*)`, 'gi');
const PLUS = { ...Object.fromEntries(Object.entries(NAMED).map(([type, words]) => [`value:${type}`, new RegExp(`\\b${words}\\b`, 'i')])),
  'bonus:weapon': /^(?: magical)? bonus to (?:the )?attack/i, 'bonus:armour': /^(?: magical)? bonus to (?:your )?(?:AC|armou?r class)/i };
const ownPlus = (record) => (/^armou?r\b/i.test(record.kind || '') ? 'bonus:armour' : 'bonus:weapon');

/** One number for two rules, "+1 bonus to AC and saving throws", turns for both. */
function tied(record, key, from) {
  const plain = ownPlus(record);
  const has = Object.keys(PLUS).filter((k) => (k.startsWith('bonus') ? k === plain && record.bonus === from
    : allRules(record.effects).some((e) => `value:${e.type}` === k && e.value === from)
      // On armour its plus is not a second rule for armour class.
      && !(k === 'value:ac_bonus' && plain === 'bonus:armour' && record.bonus === from && key !== k)));
  const all = new Set([key === 'bonus' ? plain : key]);
  const said = [...`${record.text || ''}\n${record.curse || ''}`.matchAll(phrases(from))].map((m) => has.filter((k) => PLUS[k].test(m[1])));
  for (let n = -1; n !== all.size;) { n = all.size; for (const together of said) if (together.some((k) => all.has(k))) together.forEach((k) => all.add(k)); }
  return all;
}

/** The same change made to a piece of words. */
function inWords(text, key, from, to) {
  if (!text) return text;
  const [what] = key.split(':');
  if (what === 'bonus' || what === 'value') return text.replace(phrases(from), (all, rest) => (key.split('&').some((k) => PLUS[k].test(rest)) ? `+${to}${rest}` : all));
  if (what === 'dc') return text.replace(new RegExp(`\\bDC (of )?${from}\\b`, 'g'), `DC $1${to}`);
  if (what === 'dice') {
    // "1d8 damage, or 2d8 if the target is a wall": the second goes along with the first.
    const [, had, side] = partsOf(from);
    const [, now, newSide] = partsOf(to);
    return text.replace(new RegExp(`\\b${from}((?:(?:,? (?:or )?${DAMAGE})+|(?: [\\w,]+){0,4}?),? damage)(, or (\\d+)d${side}\\b)?`, 'g'),
      (_, rest, or, n) => `${to}${rest.replaceAll(from, to)}${or ? `, or ${n - had + Number(now)}d${newSide}` : ''}`)
      .replace(new RegExp(`(\\bdamage to )${from}\\b`, 'g'), `$1${to}`)
      .replace(new RegExp(`(\\bextra damage (?:increases to|becomes) )(\\d+)d${side}\\b`, 'gi'), (_, lead, n) => `${lead}${n - had + Number(now)}d${newSide}`);
  }
  if (what === 'max') return text.replace(new RegExp(`\\b${from}(?= (?:magical )?(?:charges?|uses?)\\b)`), String(to));
  // "regains 1d6 + 2 expended charges"
  const spaced = String(from).replace(/([+-])/, '\\s*\\$1\\s*');
  return text.replace(new RegExp(`(\\b(?:regains?|recharges?|recovers?) )${spaced}(?!\\d)`, 'gi'), `$1${to}`);
}

function inRule(e, key, from, to) {
  const at = key.slice(key.indexOf(':') + 1);
  const [what] = key.split(':');
  const x = { ...e };
  if (x.text) x.text = inWords(x.text, key, from, to);
  if (what === 'value' && key.split('&').includes(`value:${x.type}`) && x.value === from) x.value = to;
  if (what === 'max' && x.type === 'resource' && x.name === at) {
    x.max = to;
    // "Regains 1 charge" of one charge is all of them.
    if (Number(/^(\d+)d1$/.exec(x.regain || '')?.[1]) >= to) delete x.regain;
  }
  if (what === 'regain' && x.type === 'resource' && x.name === at) x.regain = to;
  if (what === 'dice') {
    if (/^more if /.test(x.when || '')) { if (partsOf(x.dice)?.[2] === partsOf(from)[2]) x.dice = `${partsOf(x.dice)[1]}d${partsOf(to)[2]}`; }
    else if (['damage_rider', 'weapon_change'].includes(x.type) && x.dice === from) x.dice = to;
    if (x.type === 'unarmed_strike' && x.die === from) x.die = to;
  }
  if (what === 'dc') {
    if (x.dc === from) x.dc = to;
    if (x.save?.dc === from) x.save = { ...x.save, dc: to };
    if (x.when) x.when = inWords(x.when, key, from, to);
  }
  if (x.lays) x.lays = { ...x.lays, effects: x.lays.effects.map((l) => inRule(l, key, from, to)) };
  return x;
}

/** The item with one number changed, in its words and in its rules. */
export function turn(record, key, to) {
  const knob = knobs(record).find((k) => k.key === key);
  if (!knob) return record;
  const plus = key === 'bonus' || key.startsWith('value:');
  const all = plus ? [...tied(record, key, knob.value)] : [key];
  const most = all.includes(ownPlus(record)) ? 3 : knob.max;
  const value = knob.kind === 'dice' ? to : clamp(Math.trunc(Number(to)) || knob.min, knob.min, most);
  if (value === knob.value || (knob.kind === 'dice' && !partsOf(value))) return record;
  const next = clone(record);
  // The kind of change is the first word: "value" for all that are pluses.
  const change = plus ? all.sort((a, b) => b.localeCompare(a)).join('&') : key;
  next.text = inWords(next.text, change, knob.value, value);
  if (next.curse) next.curse = inWords(next.curse, change, knob.value, value);
  if (all.includes(ownPlus(record)) || key === 'bonus') next.bonus = value;
  if (next.effects) next.effects = next.effects.map((e) => inRule(e, change, knob.value, value));
  return next;
}

const notch = (k, step) => (k.kind === 'dice' ? nextDice(k.value, step) : k.value + step);

/** All its numbers one step up or down, but for a curse's. */
export function shift(record, step) {
  let out = record;
  const all = knobs(record);
  // From the far end, so that 13 -> 14 does not then meet the 14 that was there.
  const order = all.sort((a, b) => (step > 0 ? -1 : 1) * ((a.kind === 'dice' ? average(a.value) : a.value) - (b.kind === 'dice' ? average(b.value) : b.value)));
  for (const k of order) {
    // One that shares its number with another has gone along with that one.
    const plus = k.key === 'bonus' || k.key.startsWith('value:');
    if (plus && knobs(out).find((x) => x.key === k.key)?.value !== k.value) continue;
    out = turn(out, k.key, notch(k, step));
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* how strong                                                          */
/* ------------------------------------------------------------------ */

/**
 * How strong it is, for its rarity: {score, fits, verdict: 'fits'|'strong'|'light'|'words'}.
 * `score` is in steps of rarity. One step off is as near as anybody can say,
 * so only two or more are 'strong' or 'light'. 'words': nothing on it has a size.
 */
export function weigh(record) {
  const { score, rarity, sizes } = strength(record);
  const at = RARITIES.findIndex((r) => r.toLowerCase() === String(record.rarity || '').toLowerCase());
  const nothing = !Object.entries(sizes).some(([k, v]) => v && !['bound', 'spent', 'curse'].includes(k));
  const verdict = nothing ? 'words' : at < 0 || Math.abs(rarity - at) < 2 ? 'fits' : rarity > at ? 'strong' : 'light';
  return { score, fits: RARITIES[rarity], verdict };
}

const inShort = (list, n) => [...list.slice(0, n), ...(list.length > n ? [`and ${list.length - n} more`] : [])].join('; ');
const canon = (e) => JSON.stringify(Object.keys(e).sort().map((k) => [k, e[k]]));

/** A rule as the tally says it. An action by its own words: its name is only that of the item. */
function said(e) {
  const words = e.type === 'action_option' && String(e.text || '').replace(/^As an? (?:bonus )?action, you can call on its power\.\s*/i, '').trim();
  if (!words) return describeEffect(e);
  return (words.length <= 170 ? words : `${words.slice(0, 170).replace(/\s+\S*$/, '')}...`).replace(/[^.]\.$/, (x) => x[0]);
}

/** What the weight holds and what it does not: {counted: words[], not: words[]}. */
export function tally(record) {
  const effects = record.effects || [];
  const [counted, not] = [record.bonus ? [`+${record.bonus} from the ${/^armou?r\b/i.test(record.kind || '') ? 'armour' : 'weapon'} itself`] : [], []];
  // A rule counts when it alone would change the score. So does a sentence.
  const bare = { kind: record.kind, name: record.name };
  const sized = (more) => Math.abs(strength({ ...bare, ...more }).score - strength(bare).score) > 0.001;
  for (const e of effects) {
    if (['resource', 'toggle'].includes(e.type)) continue;
    (sized({ effects: [e] }) ? counted : not).push(said(e));
  }
  const on = new Set(effects.map(canon));
  const { rules, words } = suggestForItem(record);
  // A rule that is not ticked is a sentence like any other.
  const left = rules.filter((r) => !on.has(canon(r.effect)) && !['resource', 'toggle'].includes(r.effect.type)).map((r) => r.evidence);
  // What the reader passed over in silence is said too, after what looks like a rule.
  const flat = (x) => x.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  const known = flat([...rules.flatMap((r) => [r.evidence, r.effect.text]), ...effects.map((e) => e.text), ...words].filter(Boolean).join(' '));
  const silent = sentences(record.text).filter((x) => !known.includes(flat(x)));
  // The plus is said already.
  const plus = (x) => Boolean(record.bonus) && plainBonus(record.kind, x) === record.bonus;
  for (const line of new Set([...left, ...words, ...silent].filter((x) => !plus(x)).map((x) => x.replace(/[.;]$/, '')))) (sized({ text: line }) ? counted : not).push(line);
  return { counted: [...new Set(counted)], not: [...new Set(not)] };
}

/** Said about its strength, a line each. */
export function verdictWords(record, w = weigh(record)) {
  const { counted, not } = tally(record);
  return [w.verdict === 'words' ? 'Nothing on it can be weighed.' : `About ${w.fits.toLowerCase()}, give or take one.`,
    w.verdict === 'strong' ? `Strong for ${String(record.rarity).toLowerCase()}.` : '',
    counted.length ? `Counted: ${inShort(counted, 5)}.` : '',
    not.length ? `Not counted: ${inShort(not, 3)}.` : counted.length ? 'Everything in its words is counted.' : ''].filter(Boolean);
}

/** The same item as another rarity: the usual bonus and DC of that rarity, the rest a step for each. */
export function asRarity(record, rarity) {
  const from = RARITIES.indexOf(record.rarity);
  const to = RARITIES.indexOf(rarity);
  if (to < 0 || from === to) return { ...clone(record), rarity };
  let out = { ...clone(record), rarity };
  for (let n = Math.abs(to - Math.max(0, from)); n > 0; n -= 1) out = shift(out, to > from ? 1 : -1);
  if (out.bonus) out = turn(out, 'bonus', BONUS[to] || 1);
  const dc = knobs(out).filter((k) => k.key.startsWith('dc:'));
  if (dc.length === 1) out = turn(out, dc[0].key, DC[to]);
  return out;
}

const BONUS = [0, 1, 1, 2, 3];
const DC = [11, 13, 15, 16, 18];

/* ------------------------------------------------------------------ */
/* making one                                                          */
/* ------------------------------------------------------------------ */

const THEMES = {
  fire: { label: 'Fire', type: 'fire', names: ['Ember', 'Cinder', 'Hearth', 'Kiln'], look: 'It is warm to the touch, and sparks crawl along its edges when it is angry.',
    save: 'Dexterity', fail: 'catch fire until the end of its next turn, shedding bright light and unable to hide', spells: [['burning hands', 1], ['scorching ray', 2], ['fireball', 3], ['wall of fire', 4]] },
  frost: { label: 'Frost', type: 'cold', names: ['Rime', 'Hoarfrost', 'Winter', 'Icicle'], look: 'Frost gathers on it at night, in patterns that are never the same twice.',
    save: 'Constitution', fail: 'have its speed reduced to 0 until the end of its next turn', spells: [['fog cloud', 1], ['gust of wind', 2], ['sleet storm', 3], ['ice storm', 4]] },
  storm: { label: 'Storm', type: 'lightning', names: ['Thunderhead', 'Gale', 'Squall', 'Stormglass'], look: 'It hums before rain, and small hairs rise on the arm that holds it.',
    save: 'Constitution', fail: 'be unable to take reactions until the end of its next turn', spells: [['thunderwave', 1], ['shatter', 2], ['lightning bolt', 3], ['ice storm', 4]] },
  shadow: { label: 'Shadow', type: 'necrotic', names: ['Gloam', 'Dusk', 'Umbral', 'Nightfall'], look: 'It throws a shadow a little larger than it should, and a little late.',
    save: 'Wisdom', fail: 'be frightened of you until the end of its next turn', spells: [['inflict wounds', 1], ['darkness', 2], ['bestow curse', 3], ['blight', 4]] },
  mind: { label: 'Mind', type: 'psychic', names: ['Whisper', 'Reverie', 'Riddle', 'Mindspun'], look: 'Those who look at it for long feel that it has just finished a sentence.',
    save: 'Intelligence', fail: 'have disadvantage on the next attack roll it makes before the end of its next turn', spells: [['charm person', 1], ['suggestion', 2], ['fear', 3], ['confusion', 4]] },
  venom: { label: 'Venom', type: 'poison', names: ['Adder', 'Nettle', 'Viper', 'Hemlock'], look: 'A green sheen moves under its surface, away from every finger that comes near.',
    save: 'Constitution', fail: 'be poisoned until the end of its next turn', spells: [['ray of sickness', 1], ['web', 2], ['stinking cloud', 3], ['blight', 4]] },
  light: { label: 'Light', type: 'radiant', names: ['Dawn', 'Beacon', 'Halo', 'Sunlit'], look: 'It is never quite in the dark, even at the bottom of a sack.',
    save: 'Constitution', fail: 'be blinded until the end of its next turn', spells: [['guiding bolt', 1], ['lesser restoration', 2], ['daylight', 3], ['guardian of faith', 4]] },
  stone: { label: 'Earth', type: 'thunder', names: ['Bedrock', 'Boulder', 'Quarry', 'Deepstone'], look: 'It weighs what it should, and yet the ground seems glad to have it.',
    save: 'Strength', fail: 'be knocked prone', spells: [['entangle', 1], ['spike growth', 2], ['meld into stone', 3], ['stone shape', 4]] },
};
export const THEME_NAMES = Object.fromEntries(Object.entries(THEMES).map(([k, t]) => [k, t.label]));

const FORMS = {
  weapon: { label: 'Weapon', bases: ['Longsword', 'Shortsword', 'Greatsword', 'Rapier', 'Dagger', 'Battleaxe', 'Warhammer', 'Mace', 'Spear', 'Whip', 'Longbow', 'Shortbow', 'Light Crossbow', 'Quarterstaff'] },
  armour: { label: 'Armour', bases: ['Studded Leather', 'Chain Shirt', 'Breastplate', 'Half Plate', 'Chain Mail', 'Plate'] },
  shield: { label: 'Shield', bases: ['Shield'] },
  ring: { label: 'Ring', bases: ['Ring', 'Band', 'Signet'], kind: 'Ring' },
  worn: { label: 'Something worn', bases: ['Cloak', 'Amulet', 'Boots', 'Gloves', 'Circlet', 'Belt'], kind: 'Wondrous item' },
  staff: { label: 'Staff', bases: ['Staff'], kind: 'Staff' },
  wand: { label: 'Wand', bases: ['Wand'], kind: 'Wand' },
  eaten: { label: 'Eaten or drunk', bases: ['Cordial', 'Cake', 'Berry', 'Broth'], kind: 'Wondrous item' },
};
export const FORM_NAMES = Object.fromEntries(Object.entries(FORMS).map(([k, f]) => [k, f.label]));

const THIS = { weapon: 'this magic weapon', armour: 'this armor', shield: 'this shield', ring: 'this ring', worn: 'it', staff: 'this staff', wand: 'this wand' };

/** Each writes sentences from the numbers of a rarity. `r` is 0 for common up to 4. */
const POWERS = {
  dice: { on: ['weapon'], from: 1, write: (t, r) => `This weapon deals an extra ${['1d4', '1d4', '1d4', '1d6', '1d8'][r]} ${t.type} damage to any target it hits.` },
  turned: { on: ['weapon'], from: 0, write: (t) => `Attacks made with this weapon deal ${t.type} damage instead of the weapon's normal damage type.` },
  twenty: { on: ['weapon'], from: 1, write: (t, r) => `When you roll a 20 on an attack roll made with this weapon, the target must succeed on a DC ${DC[r]} ${t.save} saving throw or ${t.fail}.` },
  burst: { on: ['weapon'], from: 1, charges: true, write: (t, r) => `${holds('weapon', r)} When you hit a creature with this weapon, you can expend 1 charge to deal an extra ${['1d6', '1d6', '2d6', '3d6', '4d6'][r]} ${t.type} damage to the target.` },
  ward: { on: ['armour', 'shield', 'ring', 'worn'], from: 2, write: (t, r, f) => `You have resistance to ${t.type} damage while wearing ${THIS[f]}.` },
  guard: { on: ['ring', 'worn'], from: 2, write: (t, r, f) => `You gain a +${[1, 1, 1, 1, 2][r]} bonus to AC and saving throws while wearing ${THIS[f]}.` },
  steady: { on: ['ring', 'worn', 'armour', 'shield'], from: 1, write: (t, r, f) => `You have advantage on ${t.save} saving throws while wearing ${THIS[f]}.` },
  quick: { on: ['worn', 'ring'], from: 1, write: (t, r, f) => `Your speed increases by ${[5, 10, 10, 15, 20][r]} feet while wearing ${THIS[f]}.` },
  answer: { on: ['armour', 'shield'], from: 1, charges: true, write: (t, r, f) => `${holds(f === 'armour' ? 'armor' : 'shield', r)} When a creature you can see hits you with a melee attack, you can expend 1 charge as a reaction to deal ${['1d6', '1d6', '2d6', '3d6', '4d6'][r]} ${t.type} damage to the attacker.` },
  blast: { on: ['weapon', 'ring', 'worn', 'staff', 'wand', 'shield'], from: 1, write: (t, r) => `As an action, you can call on its power. Each creature of your choice within 10 feet of you must make a DC ${DC[r]} ${t.save} saving throw. On a failure, a creature takes ${['1d6', '2d6', '3d6', '4d6', '6d6'][r]} ${t.type} damage, or half as much on a success. Once this property has been used, it can't be used again until the following dawn.` },
  spells: { on: ['staff', 'wand', 'ring', 'worn'], from: 1, charges: true, write: (t, r, f) => {
    const list = t.spells.slice(0, clamp(r + (f === 'staff' ? 1 : 0), 1, 4)).map(([n, c]) => `${n} (${c} charge${c > 1 ? 's' : ''})`);
    return `${holds(f === 'worn' ? 'item' : f, r + (f === 'staff' ? 1 : 0))} While holding or wearing it, you can expend 1 or more of its charges to cast one of the following spells from it (save DC ${DC[r]}): ${list.length > 1 ? `${list.slice(0, -1).join(', ')} or ${list.at(-1)}` : list[0]}.`;
  } },
  trick: { on: ['weapon', 'armour', 'shield', 'ring', 'worn', 'staff', 'wand'], from: 0, to: 0, write: (t) => `As a bonus action, you can make it show a harmless sign of its nature for 1 minute, such as a glow, a scent or a small sound.` },
  hardy: { on: ['armour', 'ring', 'worn'], from: 1, write: (t, r, f) => `Your hit point maximum increases by ${[5, 5, 10, 15, 20][r]} while wearing ${THIS[f]}.` },
  soar: { on: ['ring', 'worn'], from: 3, group: 'move', write: (t, r, f) => `You have a flying speed of ${r > 3 ? 60 : 30} feet while wearing ${THIS[f]}.` },
  climb: { on: ['ring', 'worn', 'armour'], from: 1, group: 'move', write: (t, r, f) => `You have a climbing speed of 30 feet while wearing ${THIS[f]}.` },
  swim: { on: ['ring', 'worn', 'armour'], from: 1, group: 'move', write: (t, r, f) => `You have a swimming speed of 40 feet while wearing ${THIS[f]}.` },
  hush: { on: ['ring', 'worn'], from: 1, write: (t, r, f) => `You have advantage on Dexterity (Stealth) checks while wearing ${THIS[f]}.` },
  tongue: { on: ['ring', 'worn'], from: 1, write: (t, r, f) => `You gain a +${[1, 1, 2, 3, 4][r]} bonus to Persuasion checks while wearing ${THIS[f]}.` },
  focus: { on: ['staff', 'wand', 'ring'], from: 1, write: (t, r, f) => `You gain a +${[1, 1, 1, 2, 3][r]} bonus to your spell save DC and spell attack rolls while ${f === 'ring' ? 'wearing' : 'holding'} ${THIS[f]}.` },
  calm: { on: ['armour', 'shield', 'ring', 'worn'], from: 2, write: (t, r, f) => `You can't be frightened while ${f === 'shield' ? 'holding' : 'wearing'} ${THIS[f]}.` },
  might: { on: ['ring', 'worn'], from: 2, write: (t, r, f) => `Your ${t.save} score is ${[0, 17, 19, 21, 23][r]} while wearing ${THIS[f]}.` },
  mend: { on: ['weapon', 'armour', 'shield', 'ring', 'worn', 'staff', 'wand'], from: 1, group: 'daily', write: (t, r) => `As a bonus action, you can regain ${['1d8', '2d8', '4d8', '6d8', '8d8'][r]} hit points. ${ONCE}` },
  step: { on: ['weapon', 'armour', 'shield', 'ring', 'worn', 'staff', 'wand'], from: 2, group: 'daily', write: (t, r) => `As a bonus action, you can teleport up to ${[0, 0, 30, 60, 120][r]} feet to an unoccupied space you can see. ${ONCE}` },
  veil: { on: ['armour', 'ring', 'worn', 'staff', 'wand'], from: 2, group: 'daily', write: () => `As a bonus action, you can become invisible until the end of your next turn. ${ONCE}` },
  bane: { on: ['weapon'], from: 1, group: 'dice', write: (t, r) => `When you hit an undead with this weapon, the undead takes an extra ${['1d6', '1d6', '2d6', '3d6', '4d6'][r]} ${t.type} damage.` },
  keen: { on: ['weapon'], from: 3, group: 'twenty', write: () => 'This weapon scores a critical hit on a roll of 19 or 20.' },
  alert: { on: ['weapon', 'shield', 'ring', 'worn'], from: 1, write: (t, r, f) => `You have a +${[1, 1, 2, 3, 4][r]} bonus to initiative while ${f === 'weapon' || f === 'shield' ? 'holding' : 'wearing'} ${THIS[f]}.` },
  seize: { on: ['staff', 'wand', 'ring', 'weapon', 'shield'], from: 1, charges: true, write: (t, r, f) => `${holds(f, r)} As an action, you can expend 1 charge to seize a creature you can see within 60 feet of you, which must succeed on a DC ${DC[r]} Strength saving throw or be restrained until the end of your next turn.` },
  meal: { on: ['eaten'], from: 0, write: (t, r) => (r < 1 ? `Eating it gives you advantage on ${t.save} saving throws for 1 hour.`
    : `When you eat it, you gain resistance to ${t.type} damage for ${['1 hour', '1 hour', '4 hours', '8 hours', '24 hours'][r]}.${r > 1 ? ` You also have advantage on ${t.save} saving throws and a +${r > 3 ? 2 : 1} bonus to AC and saving throws during that time.` : ''}${r > 2 ? ' While it lasts, you have a flying speed of 30 feet.' : ''}`) },
  cure: { on: ['eaten'], from: 0, write: (t, r) => `When you eat it, you regain ${['2d4+2', '4d4+4', '8d4+8', '10d4+20', '20d4+20'][r]} hit points.` },
  wings: { on: ['eaten'], from: 1, write: (t, r) => `When you eat it, you gain a flying speed of ${[0, 30, 30, 60, 60][r]} feet for ${['', '10 minutes', '1 hour', '1 hour', '8 hours'][r]}.` },
  brawn: { on: ['eaten'], from: 1, write: (t, r) => `When you eat it, your ${t.save} score becomes ${[0, 21, 23, 25, 29][r]} for 1 hour.` },
  heart: { on: ['eaten'], from: 1, write: (t, r) => `When you eat it, you gain ${[0, 10, 20, 30, 50][r]} temporary hit points.` },
  shell: { on: ['eaten'], from: 1, write: (t, r) => `When you eat it, you gain a +${[0, 1, 1, 2, 3][r]} bonus to AC and saving throws for ${['', '10 minutes', '1 hour', '1 hour', '8 hours'][r]}.` },
};
const ONCE = "Once this property has been used, it can't be used again until the following dawn.";
const POOL = [[2, '1d2'], [3, '1d3'], [5, '1d4+1'], [7, '1d6+1'], [10, '1d8+2'], [12, '1d10+2']];
const holds = (what, r) => `The ${what} has ${POOL[clamp(r, 0, 5)][0]} charges and regains ${POOL[clamp(r, 0, 5)][1]} expended charges each day at dawn.`;

/** How many powers of its own an item gets, besides a plain bonus. */
const MANY = [1, 1, 2, 2, 3];

/** Powers that are never together: two of one group, two that spend charges, and these. */
const group = (k) => POWERS[k].group || { dice: 'dice', burst: 'dice', twenty: 'twenty', quick: 'move', blast: 'daily', guard: 'guard', hush: 'skill', tongue: 'skill', ward: 'ward' }[k] || k;
const clash = (a, b) => group(a) === group(b) || Boolean(POWERS[a].charges && POWERS[b].charges);

/** Where in its rarity an item is wanted. In steps of rarity, from the middle. */
export const AIMS = { light: 'On the light side', usual: 'As usual', strong: 'On the strong side' };
const AIM = { light: -0.35, usual: 0, strong: 0.35 };
/** The score in the middle of a rarity. */
const middle = (r) => (r === 0 ? MODEL.cuts[0] - 0.3 : r === 4 ? MODEL.cuts[3] + 0.4 : (MODEL.cuts[r - 1] + MODEL.cuts[r]) / 2);
/** The kinds that can be asked for so: 80 in 100 and more come out near the aim, at every rarity from uncommon. */
export const CAN_AIM = ['weapon', 'ring', 'worn'];
export const aimed = (rarity, aim) => middle(RARITIES.indexOf(rarity)) + AIM[aim];

/**
 * A new magic item, as the reader would have found it: the same seed and
 * choices, the same item. Anything not chosen is drawn.
 * @returns {object} a record for the library, with its rules on it
 */
export function makeItem({ seed = 1, form = null, rarity = null, theme = null, aim: asked = null } = {}) {
  const rng = seededRng(`item ${seed}`, 'item');
  const { pick } = rng;
  const aim = asked in AIM && rarity !== 'Common' && (!FORMS[form] || CAN_AIM.includes(form)) ? asked : null;
  const f = FORMS[form] ? form : pick(aim ? CAN_AIM : Object.keys(FORMS));
  const r = RARITIES.includes(rarity) ? RARITIES.indexOf(rarity) : pick(aim ? [1, 1, 2, 2, 3, 4] : [0, 1, 1, 2, 2, 3, 4]);
  const t = THEMES[THEMES[theme] ? theme : pick(Object.keys(THEMES))];
  let record = null;
  let off = Infinity;
  // Drawn again when it came out too strong, or as words alone. With an aim, the nearest of many.
  for (let n = 0; n < (aim ? 60 : 12) && off > 0.1; n += 1) {
    const next = once(rng, f, r, t, aim);
    const w = weigh(next);
    const far = !['fits', r ? '' : 'words'].includes(w.verdict) ? 100 : aim ? Math.abs(w.score - aimed(RARITIES[r], aim)) : 0;
    if (!record || far < off) { record = next; off = far; }
  }
  const { powers, ...rest } = record;
  return { ...rest, made: { seed, form: f, theme: Object.keys(THEMES).find((k) => THEMES[k] === t), powers, ...(aim ? { aim } : {}) } };
}

/** `many` items of the same wish that differ in what they can do, as far as there are so many. */
export function makeSeveral(wish, many = 6) {
  const out = new Map();
  for (let n = 0; n < many * 20 && out.size < many; n += 1) {
    const item = makeItem({ ...wish, seed: (wish.seed ?? 1) + n });
    const key = [...item.made.powers].sort().join();
    if (!out.has(key)) out.set(key, item);
  }
  return [...out.values()];
}

function once(rng, f, r, t, aim) {
  const { pick } = rng;
  const base = pick(FORMS[f].bases);
  const kind = FORMS[f].kind || (f === 'weapon' ? `Weapon (${base.toLowerCase()})` : `Armor (${base.toLowerCase()})`);
  // Each number may be a step below or above the usual when it is to be light or strong.
  const at = (lo, hi) => clamp(r + (aim === 'light' ? pick([-1, 0]) : aim === 'strong' ? pick([0, 1]) : 0), lo, hi);

  const said = [];
  const powers = [];
  const plain = f === 'weapon' || f === 'armour' || f === 'shield' ? BONUS[at(0, 4)] - (r === 1 && rng.float() < 0.4 ? 1 : 0) : 0;
  const bonus = Math.max(0, plain);
  if (bonus && f === 'weapon') said.push(`You gain a +${bonus} bonus to attack and damage rolls made with this magic weapon.`);
  else if (bonus) said.push(`You have a +${bonus} bonus to AC while ${f === 'shield' ? 'holding' : 'wearing'} ${THIS[f]}.`);

  let left = Object.entries(POWERS).filter(([, p]) => p.on.includes(f) && r >= p.from && r <= (p.to ?? 4));
  // A staff and a wand are for spells, or for one thing done from afar.
  const first = (f === 'staff' || f === 'wand') ? (r ? ['spells', 'spells', 'seize', 'focus'] : ['trick']) : null;
  const most = f === 'eaten' ? Math.min(2, MANY[r]) : MANY[r];
  // A small staff has room for one thing more, and needs it to be more than a wand.
  const room = first && r === 1 ? 2 : most;
  const want = aim === 'light' ? Math.max(1, room - 1) : room;
  for (let n = 0; n < want && left.length; n += 1) {
    const [key, p] = !n && first ? [pick(first)].map((k) => [k, POWERS[k]])[0] : pick(left);
    said.push(p.write(t, p.to === 0 ? 0 : at(p.from, p.to ?? 4), f));
    powers.push(key);
    left = left.filter(([k]) => !clash(k, key));
  }
  const name = f === 'eaten' ? `${pick(t.names)} ${base}` : rng.float() < 0.5 ? `${pick(t.names)} ${base}` : `${base} of the ${pick(t.names)}`;
  const text = [t.look, ...said].join('\n');
  const record = {
    id: slug(name), name, kind, rarity: RARITIES[r], attunement: f !== 'eaten' && r >= 2, attunementNote: null, text,
    source: null, custom: true,
    ...(plainBonus(kind, text) ? { bonus: plainBonus(kind, text) } : {}),
  };
  record.effects = suggestForItem(record).rules.map((x) => x.effect);
  return { ...record, powers };
}
