/**
 * How strong is a spell? A measure for whoever makes one: advice beside the
 * form, and never a reason not to keep it.
 *
 *   spellPower(spell)          a spell with its numbers under `how`, as the maker keeps it
 *   spellPower(spell, mech)    or with an entry of spell-mechanics.json beside it
 *   spellPowers(list, mechOf)  a whole list, the way "Balance all" looks at subclasses
 *
 * What it measures is damage and healing: how much of it lands on the usual foe
 * at the level such a slot arrives, on how many, and whether it comes again. The
 * weights were fitted on the spells of the SRD by tools/spell_power_fit.mjs,
 * which holds a third of them back and says how far off it is on those. It
 * writes spell-power-numbers.js; nobody writes there by hand, and no weight
 * comes out of another book.
 *
 * What it cannot judge it says: conditions by themselves, bonuses, summons, what
 * stands only in the words. A spell with some of that is "at least" as strong,
 * and is never called too weak. The words are read by patterns: what they miss is
 * missed. Whoever makes the spell may settle one thing outright: `how.again`,
 * true or false, says whether its damage comes back on later turns.
 *
 * Pure: nothing here reads, shows or saves anything, and one spell takes less
 * than a millisecond, so it can be asked at every key press.
 */

import { parse } from '../core/dice.js';
import { ABILITY_NAMES } from '../core/rules2024.js';
import { inWords, isObject } from '../core/store.js';
import NUMBERS from './spell-power-numbers.js';

const line = (v) => String(v ?? '').replace(/\s+/g, ' ').replace(/\u2019/g, '\'').trim();
const clamp = (v, low, high) => Math.min(high, Math.max(low, v));
const levelWord = (n) => (n === 0 ? 'a cantrip' : `level ${n}`);

/* ------------------------------------------------------------------ */
/* what is in it                                                       */
/* ------------------------------------------------------------------ */

/** An entry of spell-mechanics.json as the maker's `how`, as far as it is measured here. */
function howOfMech(m) {
  const how = {};
  if (m.kind === 'damage' && m.damage) {
    how.damage = [{ dice: `${m.damage}${m.damageFlat ? `+${m.damageFlat}` : ''}`, type: m.damageType },
      ...(m.also ? [{ dice: m.also.damage, type: m.also.type }] : [])];
    how.addsMod = Boolean(m.addsMod);
    const first = m.beamsByLevel?.[0]?.[1];
    if ((first ?? m.projectiles) > 1) how.rays = first ?? m.projectiles;
  } else if (m.healing) how.healing = { dice: m.healing, addsMod: Boolean(m.healingAddsMod) };
  else if (m.tempHp) how.tempHp = m.tempHp === 'mod' ? { dice: '0', addsMod: true } : { dice: m.tempHp, addsMod: Boolean(m.healingAddsMod) };
  if (m.attackRoll) how.attack = m.attackRoll;
  else if (m.save) { how.save = m.save.ability; how.half = Boolean(m.halfOnSave); }
  if (m.area) how.area = m.area;
  if (m.targets > 1) how.targets = m.targets;
  const kind = { damage: 'damage', healing: 'healing', projectiles: 'rays', targets: 'targets' }[m.upcast?.kind];
  if (kind) how.up = { [kind]: m.upcast.perLevel };
  else if (m.upFlat) how.up = { flat: m.upFlat };
  if (m.beamsByLevel) how.grows = { rays: m.beamsByLevel.slice(1) };
  else if (/^\d+d\d+$/.test(m.cantripScaling?.[0]?.[1] || '')) how.grows = { dice: m.cantripScaling };
  const rules = [...(m.condition || []).slice(0, 1).map((condition) => ({ type: 'condition', condition })), ...(m.modifier ? [{ type: 'roll_die' }] : [])];
  if (rules.length) how.lays = { who: m.save || m.attackRoll ? 'foe' : 'friend', rules };
  if (m.rider) how.rider = true;
  return how;
}

/* Words that say the damage comes again on a later turn. Each is asked of one sentence, and the sentence has to speak of harm (or of healing) as well,
   unless it tells of a place that hurts whoever comes in or stays. */
const HARM = /\b(?:damag\w*|sav(?:e|es|ing)|attacks?|strikes?|hurls?|burns?|lash(?:es)?|blasts?|explodes?|exhales?|targeting)\b|\bhits?\b(?! points?)|\btakes? (?:it|this|that|the same)\b|\b(?:new|another) (?:cone|cube|cylinder|emanation|line|ray|sphere|bolt)\b/i;
const HEALS = /\b(?:heal(?:s|ed|ing)?|regains?|restores?|gains?)\b/i;
const PLACE = new RegExp(['\\b(?:starts?|ends?|starting|ending) (?:its|it|their|his or her) turns?\\b', '\\bwhen(?:ever)? (?:a|the|any|that) creature [^.]*\\b(?:moves|enters)\\b', '\\bfirst time\\b[^.]*\\bturn\\b'].join('|'), 'i');
const TURNS = new RegExp(['\\bagain\\b', '\\blater turns\\b', '\\b(?:each|any|every) (?:one )?of (?:its|your|their|the [a-z]+\'s) (?:later )?turns\\b', '\\bany turn\\b',
  '\\bat the (?:start|end) of (?:its|your|their|each|every|the [a-z]+\'s|a [a-z]+\'s) turns?\\b',
  '\\bonce per turn\\b', '\\b(?:every|each) (?:turn|round)\\b',
  '\\brepeat (?:the|this|that) attack\\b'].join('|'), 'i');
const EVERY_TIME = /\b(?:whenever|every time|each time)\b/i;
const ACTION = /\b(?:magic|bonus) action\b|\b(?:as|use|uses|using|with|take|takes) (?:an|your|its|their) action\b/i;
/** An action that gets rid of the spell, or a save that does. */
const RID = /\b(?:end(?:s|ing)? (?:the|it|its|this|that)|free|frees|escapes?|put out|puts out|douses?|extinguish(?:es)?|clear(?:s|ed)?|remove[sd]?|break free|checks?)\b/i;
const SAVES_OUT = /\brepeats?\b[^.]*\bsav|\bsav(?:e|ing throw)\b[^.]*\bat the end of (?:each|every one) of (?:its|their|the [a-z]+'s) turns\b/i;
const DICE = '\\d*d\\d+';
const EACH_HIT = new RegExp([`\\b(?:extra|additional) ${DICE}\\b[^.]*\\b(?:whenever|each time|every time)\\b`, '\\b(?:whenever|each time|every time)\\b[^.]*\\bhits?\\b[^.]*\\b(?:extra|additional)\\b',
  '\\b(?:your|its|their|whose|weapon|melee|ranged) (?:[a-z]+ )?attacks\\b[^.]*\\b(?:extra|additional)\\b', '\\battacks (?:you|it|they|the target) makes?\\b[^.]*\\b(?:extra|additional)\\b',
  '\\b(?:each|every) (?:[a-z]+ )?(?:attack|hit|strike)\\b[^.]*\\b(?:does|do|deals?)\\b[^.]*\\b(?:extra|additional)\\b'].join('|'), 'i');

const SEVERAL = /\b(?:each|every) (?:other )?(?:creature|target|foe|enemy)\b|\ball (?:the |other |of the )?(?:[a-z]+ )?(?:creatures|targets|foes|enemies)\b|\bup to (?:two|three|four|five|six|seven|eight|nine|ten|\d+) (?:[a-z]+ )?(?:creatures|targets|foes|allies)\b/i;

/* Strength that words may name and numbers may lack: [what it is called, how it is known, the kinds of rule that hold it]. */
const STEMS = { Blinded: 'blind(?:s|ed)', Charmed: 'charm(?:s|ed)', Deafened: 'deafen(?:s|ed)', Frightened: 'frighten(?:s|ed)', Grappled: 'grappl(?:es|ed)', Incapacitated: 'incapacitate[sd]?',
  Invisible: 'invisible', Paralyzed: 'paraly[sz]e[sd]?', Petrified: 'petrif(?:y|ies|ied)', Poisoned: 'poisoned', Prone: 'prone', Restrained: 'restrain(?:s|ed)?', Stunned: 'stun(?:s|ned)?', Unconscious: 'unconscious' };
const STATES = Object.entries(STEMS).map(([name, stem]) => [name, new RegExp(`\\b${stem}\\b`, 'i')]);
const NAMED = [
  ['dying or dropping to 0 Hit Points', /\b(?:dies|slain|slays)\b|\b(?:is|are) killed\b|\bkills? (?:it|them|the|a|that)\b|\b(?:or|will|must|they|creatures|targets) die\b(?! roll)|\b0 hit points\b/i],
  ['Exhaustion', /\bexhaust(?:ion|ed)\b/i],
  ['Resistance', /\bresistan(?:ce|t)\b/i, ['resistance']],
  ['Immunity', /\bimmun(?:e|ity|ities)\b/i, ['immunity']],
  ['Vulnerability', /\bvulnerab(?:le|ility)\b/i, ['vulnerability']],
  ['AC', /\bAC\b|\b[Aa]rmou?r [Cc]lass\b/, ['ac_bonus']],
  ['Advantage', /\badvantage\b(?! on (?:this|that|the) sav)/i, ['advantage_rule']],
  ['Disadvantage', /\bdisadvantage\b/i, ['advantage_rule']],
  ['Speed', /\b(?:its|their|your|walking|fly|flying|swim|climb|[a-z]+'s) speed\b|\bspeed (?:is|of \d|becomes|drops|increases|decreases)\b|\bdifficult terrain\b|\bcan(?:'t|not) (?:move|take (?:an )?(?:actions?|reactions?))\b/i, ['speed_bonus', 'speed_times']],
  ['moving a creature', /\b(?:pushed|pushes|pulled|pulls|teleports?|teleported)\b/i],
  ['stopping healing', /\b(?:can't|cannot) regain\b/i],
  ['healing', /(?<!\b(?:can't|cannot) )\bregains? (?:[^.]* )?hit points?\b|\bheals? (?:it|you|a|the|for)\b/i],
  ['temporary hit points', /\btemporary hit points?\b/i],
];
/** These lie on many of the spells the weights were learned from. They keep one from being called too weak, and no more than that. */
const SMALL = new Set(['Advantage', 'Disadvantage', 'Speed', 'moving a creature', 'stopping healing', 'the Invisible condition']);
/** The sentence that tells when a spell is over is no strength of it. */
const OVER = /\b(?:spell|effect|duration)\b[^.]*\bends?\b|\buntil\b[^.]*\b(?:dies|die|0 hit points)\b/i;

const lasts = (spell) => /\b(?:\d+ (?:minute|hour|day)s?|(?:[2-9]|\d\d+) rounds|until dispelled)\b/i.test(String(spell.duration || '').split('\n')[0]);
const sentences = (spell) => line(spell.text).split(/(?<=[.!?]) /);
const comesAgain = (spell, kind) => lasts(spell) && sentences(spell).some((s, i, all) => {
  const hurts = /\bdamage\b/i.test(s);
  if (SAVES_OUT.test(s) && !hurts) return /\bdamage\b/i.test(all[i + 1] || '') && /\bfail/i.test(all[i + 1]);
  if (PLACE.test(s)) return true;
  if (!(kind === 'healing' ? HEALS : HARM).test(s)) return false;
  if (TURNS.test(s)) return true;
  if (EVERY_TIME.test(s)) return (hurts || kind === 'healing') && !/\bincreases? by\b/i.test(s);
  return ACTION.test(s) && !RID.test(s);
});

/** What the words name of strength that is not among the numbers. */
function namedIn(t) {
  const text = t.said.filter((s) => !OVER.test(s)).join(' ');
  const has = new Set(t.laid.map((r) => r.type));
  const skip = { healing: Boolean(t.how.healing), 'temporary hit points': Boolean(t.how.tempHp) };
  const states = STATES.filter(([name, re]) => !t.states.includes(name) && re.test(text)).map(([name]) => `the ${name} condition`);
  return [...states, ...NAMED.filter(([name, re, rules = []]) => !skip[name] && !rules.some((r) => has.has(r)) && !t.states.includes(name) && re.test(text)).map(([name]) => name)];
}

const squaresOf = ({ size, shape }) => ({ cone: (size ** 2) / 2, cube: size ** 2, line: size * 5 }[shape] ?? Math.PI * size ** 2) / 25;
const HUGE = squaresOf({ size: 60, shape: 'sphere' });
/** How many foes such an area holds. A bigger one holds more, and never more than a fight has. */
const foesIn = (area, n) => 1 + (n.most - 1) * (1 - Math.exp(-squaresOf(area) / n.squares));

const isAmount = (v) => /^(?:\d{1,3}d\d{1,3}(?:[+-]\d{1,3})?|\d{1,4})$/.test(line(v).replace(/ /g, ''));

/** Everything of a spell that is looked at, or { none } with the reason there is nothing to measure. */
export function traitsOf(spell, mech = null) {
  const how = isObject(spell?.how) ? spell.how : mech ? howOfMech(mech) : null;
  if (!how) return { none: 'How it works is not filled in yet.' };
  if (how.words) return { none: how.summons ? 'What it brings stands in its words, and words cannot be measured.' : 'It is only words, and words cannot be measured.' };
  const list = Array.isArray(how.damage) ? how.damage.filter((d) => isObject(d) && isAmount(d.dice)) : [];
  const heals = how.healing || how.tempHp;
  const kind = list.length ? 'damage' : isObject(heals) && isAmount(heals.dice) ? 'healing' : null;
  const laid = (how.lays?.rules || []).filter(isObject);
  const states = laid.filter((r) => r.type === 'condition').map((r) => r.condition);
  if (!kind) {
    return { none: how.damage?.length || heals ? 'Its dice cannot be read yet.' : how.lays?.who === 'foe' && states.length ? 'A condition by itself cannot be measured.'
      : laid.length ? 'A bonus or a penalty cannot be measured: it is worth what the table makes of it.' : how.summons ? 'What it brings cannot be measured.'
        : 'There is no damage and no healing in it to measure.', state: how.lays?.who === 'foe' ? states[0] : null };
  }
  const text = line(spell.text);
  if (kind === 'damage' && (how.rider || EACH_HIT.test(text))) return { none: 'It adds damage to other hits, and how many hits there are is not known.' };
  const time = line(spell.castingTime);
  if (kind === 'damage' && /\b(?:minute|hour)s?\b/i.test(time.replace(/^(?:bonus action|reaction).*/i, ''))) return { none: 'It takes a minute or more to cast, so it is no spell for a fight.' };
  const area = isObject(how.area) && how.area.size > 0 ? how.area : null;
  const range = line(spell.range);
  const feet = Number(/^(\d+) (?:feet|foot|ft)/i.exec(range)?.[1] ?? NaN);
  const t = {
    kind, how, area, states, laid, amounts: kind === 'damage' ? list.map((d) => ({ dice: line(d.dice).replace(/ /g, ''), type: d.type || null })) : [{ dice: line(heals.dice).replace(/ /g, ''), type: null }],
    temp: kind === 'healing' && !how.healing, addsMod: Boolean(kind === 'damage' ? how.addsMod : heals.addsMod),
    attack: kind === 'damage' ? how.attack || null : null, save: kind === 'damage' && !how.attack ? how.save || null : null, half: Boolean(how.half),
    rays: kind === 'damage' && how.rays > 1 ? how.rays : 1, targets: how.targets > 1 ? how.targets : 1,
    again: typeof how.again === 'boolean' ? how.again : comesAgain(spell, kind), told: typeof how.again === 'boolean', lasting: lasts(spell), holds: Boolean(spell.concentration),
    near: (/^(?:touch|self)\b/i.test(range) || feet <= 10) && !(area?.size > 30),
    time: /^(?:1 )?bonus/i.test(time) ? 'bonus action' : /^(?:1 )?reaction/i.test(time) ? 'reaction' : 'action', text, said: sentences(spell),
  };
  return landing(t, spell.level ?? 3, NUMBERS).whole > 0 ? t : { none: 'It rolls nothing yet.' };
}

/* ------------------------------------------------------------------ */
/* the measure                                                         */
/* ------------------------------------------------------------------ */

/** A row of ten numbers, one for each slot level, read between two of them. */
const at = (row, level) => { const x = clamp(level, 0, 9); const i = Math.floor(x); return row[i] + ((row[i + 1] ?? row[i]) - row[i]) * (x - i); };

/** What lands on one creature, and on how many: { whole, each, foes, chance }. `whole` is all that is rolled for it. */
function landing(t, level, n) {
  let whole = 0;
  let dice = 0;
  t.amounts.forEach((a, i) => {
    const { dice: groups, flat } = parse(a.dice);
    const rolled = groups.reduce((sum, g) => sum + g.sign * g.n * (g.sides + 1) / 2, 0);
    const gets = t.kind === 'damage' ? n.lands[a.type] ?? 1 : 1;
    whole += gets * (rolled + flat + (i === 0 && t.addsMod ? at(n.mods, level) : 0));
    dice += gets * rolled;
  });
  const foes = clamp(t.targets > 1 ? t.targets : t.area ? foesIn(t.area, n) : 1, 1, n.most);
  const chance = t.attack ? at(n.hits, level) : t.save ? at(n.fails[t.save], level) : 1;
  // A critical hit, one attack in twenty, rolls the dice once more.
  const each = t.rays * (t.attack ? chance * whole + dice / 20 : chance * whole + (1 - chance) * (t.half ? whole / 2 : 0));
  return { whole, each: Math.max(0, each), foes, chance };
}

/** The columns the weights belong to. The first is always 1. */
export function columnsOf(t, level, n) {
  const { each, foes } = landing(t, level, n);
  return t.kind === 'healing' ? [1, each ** n.bend, Math.log2(foes)]
    : [1, each ** n.bend, Math.log2(foes), t.again ? 1 : 0, t.states.some((s) => n.states.includes(s)) ? 1 : 0, t.near ? 1 : 0];
}

/** The level it plays like, as a number between levels. The save DC rises with the level, so it is asked until it stands still. */
export function levelOf(t, n = NUMBERS) {
  let level = 3;
  for (let i = 0; i < 5; i += 1) {
    const row = columnsOf(t, level, n);
    level = n.weights[t.kind].reduce((sum, w, k) => sum + w * row[k], 0);
  }
  return level;
}

/** How far off it may be there, up or down. High levels have few spells to learn from. */
export const spreadAt = (level, kind, n = NUMBERS) => n.spread[kind] * (1 + clamp(level, 0, 9) / 5);

/**
 * The whole levels it may be: 10 stands for more than any slot gives. One slot
 * level alone looks surer than it is, so the nearer neighbour is always named too.
 */
export function bandOf(level, kind, n = NUMBERS) {
  const by = Math.max(0.5, spreadAt(level, kind, n));
  const low = clamp(Math.ceil(level - by), 0, 10);
  const high = clamp(Math.floor(level + by), 0, 10);
  if (low !== high || low === 0 || low === 10) return { low, high };
  return level >= low ? { low, high: high + 1 } : { low: low - 1, high };
}

const bandWords = ({ low, high }) => (low > 9 ? 'more than level 9' : high > 9 ? `level ${low} or more` : low === high ? levelWord(low)
  : low === 0 ? `a cantrip ${high === 1 ? 'or' : 'to'} level ${high}` : `level ${low} to ${high}`);

/* ------------------------------------------------------------------ */
/* other dice, and a bigger slot                                       */
/* ------------------------------------------------------------------ */

/** The same amounts with `n` dice of the first kind, or `n` points where it has no dice; the second kind keeps its share, and with `flats` so does what is added. */
function scaled(amounts, n, flats = false) {
  const first = parse(amounts[0].dice);
  const times = n / (first.dice[0]?.n || first.flat || 1);
  return amounts.map((a, i) => {
    const { dice: [g], flat } = parse(a.dice);
    const more = i ? Math.max(1, Math.round((g?.n || flat) * times)) : n;
    const adds = flats ? Math.round(flat * times) : flat;
    return { ...a, dice: g ? `${more}d${g.sides}${adds ? `${adds > 0 ? '+' : ''}${adds}` : ''}` : String(more) };
  });
}
const amountWords = (list) => list.map((a) => a.dice).join(' and ');

/** What to roll so that it plays like `wish`: { from, to, say }, or { say } where dice alone do not do it. */
function diceFor(t, wish, now) {
  const { dice: rolled, flat } = parse(t.amounts[0].dice);
  const less = now > wish;
  const has = amountWords(t.amounts);
  // Whatever the answer would call fitting is looked for, first with what is added left alone.
  const search = (flats) => {
    const fits = [];
    for (let n = 1; n <= (rolled.length ? 99 : 500); n += 1) {
      const amounts = scaled(t.amounts, n, flats);
      const level = levelOf({ ...t, amounts });
      const { low, high } = bandOf(level, t.kind);
      if (low > wish) break;
      if (high >= wish) fits.push({ amounts, level });
    }
    return fits;
  };
  let fits = search(false);
  if (!fits.length && rolled.length && flat) fits = search(true);
  if (!fits.length) {
    const other = less ? [t.area && 'a smaller area', t.targets > 1 && 'fewer creatures', t.rays > 1 && 'fewer rays', t.again && 'damage that comes only once',
      t.half && 'no damage on a made save', t.states.length && 'no condition'].filter(Boolean) : [];
    const alone = rolled.length ? `${less ? 'Fewer' : 'More'} dice alone do` : `A ${less ? 'smaller' : 'bigger'} amount alone does`;
    return { from: null, to: null, say: `${alone} not bring it to ${levelWord(wish)}.${other.length ? ` ${other.length > 1 ? 'These help too' : 'This helps too'}: ${inWords(other)}.` : ''}` };
  }
  const near = fits.filter(({ level }) => (level > wish - 0.5 || wish === 0) && level <= wish + 0.5);
  const list = near.length ? near : fits;
  // One end is enough: the one that is nearest to what it has.
  const from = amountWords(list[0].amounts);
  const to = amountWords(list.at(-1).amounts);
  const amount = wish === 0 && less ? `${to} or less` : `about ${from === to ? from : `${from} to ${to}`}`;
  return { from, to, say: `To play like ${levelWord(wish)} it would ${rolled.length ? 'roll' : t.kind === 'healing' ? 'give' : 'do'} ${amount} instead of ${has}${t.rays > 1 ? ' with each ray' : ''}.`, best: less ? to : from };
}

/** What a bigger slot makes of it. */
function raised(t, by) {
  const { up = {} } = t.how;
  const more = up[t.kind === 'damage' ? 'damage' : 'healing'];
  const amounts = t.amounts.map((a, i) => {
    if (i) return a;
    const { dice: [g], flat } = parse(a.dice);
    const add = more ? parse(more).dice[0] : null;
    const sum = flat + (up.flat || 0) * by;
    const n = (g?.n || 0) + (add?.n || 0) * by;
    return { ...a, dice: g || add ? `${n}d${(g || add).sides}${sum ? `${sum > 0 ? '+' : ''}${sum}` : ''}` : String(sum) };
  });
  return { ...t, amounts, rays: t.rays + (Number(up.rays) || 0) * by, targets: t.targets + (Number(up.targets) || 0) * by };
}

/** Upcasting, judged apart: { each, verdict, say }, or null for a spell that a bigger slot does nothing for. */
function upOf(t, level) {
  const { up, grows } = t.how;
  if (level === 0) {
    if (!grows) return t.kind === 'damage' ? { each: null, verdict: 'none', say: 'It does not grow with the caster. The cantrips of the rules do, at levels 5, 11 and 17.' } : null;
    const base = parse(t.amounts[0].dice).dice[0]?.n || 1;
    const usual = (from) => (from >= 17 ? 4 : from >= 11 ? 3 : from >= 5 ? 2 : 1);
    const steps = (grows.dice || []).map(([from, d]) => [from, (parse(d).dice[0]?.n || 0) / base]).concat((grows.rays || []).map(([from, n]) => [from, n / t.rays]));
    const off = steps.find(([from, times]) => times > usual(from));
    const slow = steps.find(([from, times]) => times < usual(from));
    return off ? { each: null, verdict: 'steep', say: `From level ${off[0]} it does ${Math.round(off[1] * 10) / 10} times its first damage. A cantrip of the rules does ${usual(off[0])} times.` }
      : slow ? { each: null, verdict: 'flat', say: 'It grows more slowly than the cantrips of the rules.' } : { each: null, verdict: 'usual', say: 'It grows as the cantrips of the rules do.' };
  }
  if (!up || level > 8 || !Object.values(up).some(Boolean)) return null;
  // Creatures past the sixth are not counted, so only the slots before that are looked at.
  const room = up.targets > 0 ? Math.floor((NUMBERS.most - t.targets) / up.targets) : 9;
  if (room < 1) return { each: null, verdict: 'none', say: `A higher slot adds creatures, and more than ${NUMBERS.most} are not counted.` };
  const top = Math.min(9, level + Math.min(3, room));
  const each = Math.round(((levelOf(raised(t, top - level)) - levelOf(t)) / (top - level)) * 10) / 10;
  const [low, high] = NUMBERS.slots;
  const verdict = each > high ? 'steep' : each < low ? 'flat' : 'usual';
  return { each, verdict, say: verdict === 'steep' ? `Each higher slot makes it about ${each} levels stronger, which is more than any spell of the rules it was measured on gains.`
    : verdict === 'flat' ? 'A higher slot adds less than it does with the spells of the rules.' : 'A higher slot adds about what it does with the spells of the rules.' };
}

/* ------------------------------------------------------------------ */
/* the answer                                                          */
/* ------------------------------------------------------------------ */

/** How much a part adds or takes, no finer than half a level: the weights are not known better than that. */
const about = (x) => { const n = Math.round(Math.abs(x) * 2) / 2; return n === 0 ? 'a little' : n === 0.5 ? 'about half a level' : n === 1 ? 'about a level' : `about ${n} levels`; };
const outOf = (p) => `${Math.round(p * 100)} times in 100`;

/** The conditions on top that the weight for one stands for. */
const counted = (t) => t.states.filter((s) => NUMBERS.states.includes(s));

/** What the number is made of, in plain words. */
function partsOf(t, level) {
  const { each, foes, chance } = landing(t, level, NUMBERS);
  const w = NUMBERS.weights[t.kind];
  const out = [];
  const all = `${amountWords(t.amounts)}${t.addsMod ? ' and the spellcasting modifier' : ''}${t.rays > 1 ? `, ${t.rays} times` : ''}`;
  const lots = Math.round(each);
  if (t.kind === 'healing') out.push({ what: 'amount', say: `${all} ${t.temp ? 'gives' : 'heals'} about ${lots}${t.temp ? ' temporary hit points' : ''}.` });
  else {
    const lands = t.attack ? `An attack at that level hits the usual foe ${outOf(chance)}` : t.save ? `The usual foe fails a ${ABILITY_NAMES[t.save]} save ${outOf(chance)}${t.half ? ' and takes half on a made one' : ''}` : 'Nothing can make it miss';
    out.push({ what: 'amount', say: `${all}: ${lands}. That comes to about ${lots} damage on a foe.` });
  }
  if (foes >= 1.15) {
    const who = t.kind === 'healing' ? 'creatures' : 'foes';
    const more = about(w[2] * Math.log2(foes));
    out.push({ what: 'area', say: t.targets > 1 ? `${t.targets} creatures add ${more}.` : `A ${t.area.size}-foot ${t.area.shape} catches ${foes < 1.5 ? `a little more than one ${t.kind === 'healing' ? 'creature' : 'foe'}` : `about ${Math.round(foes)} ${who}`}, and that adds ${more}.` });
  }
  if (t.kind === 'damage') {
    if (t.again) out.push({ what: 'again', say: `${t.told ? 'The' : 'By its words, the'} damage comes again on later turns: that adds ${about(w[3])}.` });
    const states = counted(t);
    if (states.length) out.push({ what: 'condition', say: `The ${inWords(states)} condition${states.length > 1 ? 's' : ''} on top add${states.length > 1 ? '' : 's'} ${about(w[4])}. Only a few spells of the rules tell how much.` });
    if (t.near) out.push({ what: 'range', say: `The caster has to be close: that takes ${about(w[5])} off.` });
  }
  return out;
}

/** What is in it and not in the measure: [{ say, more, small }]. With `more` it is stronger than was measured, with `small` only by what is usual. */
function cannotOf(t) {
  const out = [];
  const not = (say, more = false, small = false) => { out.push({ say, more, ...(small ? { small } : {}) }); };
  const odd = t.states.filter((s) => t.kind === 'healing' || !NUMBERS.states.includes(s));
  if (odd.length) not(`The ${inWords(odd)} condition${odd.length > 1 ? 's are' : ' is'} not in this number.`, true);
  if (t.kind === 'damage' && counted(t).length > 1) not('Only one of its conditions is counted.', true);
  if (t.kind === 'damage' && t.how.healing) not('The healing in it is not in this number.', true);
  if (!t.temp && t.how.tempHp) not('The temporary hit points in it are not in this number.', true);
  if (t.targets > NUMBERS.most || (t.targets === 1 && t.area && squaresOf(t.area) > HUGE)) not(`It reaches more than a usual fight holds. Only ${NUMBERS.most} are counted.`, true);
  if (t.laid.some((r) => r.type !== 'condition')) not('The bonus or penalty that it leaves is not in this number.', true);
  if (t.how.summons) not('What it brings is not in this number.', true);
  if (t.time !== 'action') not(`That it takes only a ${t.time} is not counted: the spells of the rules show no clear price for it.`);
  if (t.holds && !t.again) not('Concentration is not counted.');
  if (t.kind === 'healing' && t.temp) not('Temporary hit points are measured like healing, for want of enough spells that give them.');
  if (t.kind === 'healing') not('There are few healing spells to measure by, so this is rough.');
  if (t.kind === 'damage' && t.lasting && !t.again && !t.told) not('Nothing was found in its words that brings the damage back on later turns, so it is counted once.', true);
  // Where the words say more than the numbers do, the numbers were read or filled in short.
  if (t.kind === 'healing' && t.again) not('Its words say that it comes again on later turns, and it is counted once.', true);
  if (t.targets === 1 && !t.area && SEVERAL.test(t.text)) not('Its words reach several creatures, and its numbers one.', true);
  const named = namedIn(t);
  if (named.length) not(`Its words name ${inWords(named)}. That is not in this number.`, true, named.every((x) => SMALL.has(x)));
  if (!t.addsMod && /\bplus your spellcasting (?:ability )?modifier\b/i.test(t.text)) not('Its words add the spellcasting modifier, and its numbers do not.', true);
  if (t.save && !t.half && /\bhalf (?:as much|the (?:initial )?)\s*damage\b/i.test(t.text)) not('Its words give half damage on a made save, and its numbers none.', true);
  const own = JSON.stringify(t.how).match(/\d+d\d+/g) || [];
  const lost = [...new Set(t.text.match(/\b\d+d\d+\b/g) || [])].filter((d) => !own.includes(d));
  if (lost.length) not(`Its words name ${inWords(lost)}, and its numbers do not.`, true);
  return out;
}

const NOTHING = { judged: false, kind: null, middle: null, low: null, high: null, atLeast: false, verdict: 'none', parts: [], cannot: [], change: null, up: null };

/**
 * The level a spell plays like. `wish` is the level it should be, its own unless said.
 *
 *   judged    false when there is nothing here that can be measured; `say` tells why
 *   kind      'damage' or 'healing'
 *   low, high the band, whole levels: 0 a cantrip, 10 more than any slot gives
 *   middle    where in it, for sorting. Not for a screen: it looks more exact than it is
 *   atLeast   part of it was not measured and makes it stronger than this
 *   verdict   'over' plays higher than its level, 'under' lower, 'level' in the band,
 *             'part' not over, but a part of it was not measured (a small part, as many spells have it,
 *             only keeps it from 'under'), 'none' nothing to compare
 *   say       "Plays like level 3 to 4. You set it to 2."
 *   parts     [{ what, say }] what it is made of
 *   cannot    [{ say, more, small }] what is not in it
 *   change    { from, to, best, say } dice that would bring it to `wish`, when it is over or under
 *   up        { each, verdict, say } what a bigger slot does, or null
 */
export function spellPower(spell, mech = null, { wish = spell?.level } = {}) {
  const t = traitsOf(spell, mech);
  if (t.none) {
    const seen = NUMBERS.alone[t.state] || [];
    const alike = seen.length ? ` To compare: of the rules' own with ${t.state}, ${inWords(seen.map(([name, level]) => `${name} is level ${level}`))}.` : '';
    return { ...NOTHING, say: `Not judged. ${t.none}${alike}` };
  }
  const middle = levelOf(t);
  const band = bandOf(middle, t.kind);
  const cannot = cannotOf(t);
  const atLeast = cannot.some((c) => c.more);
  const set = Number.isInteger(wish) && wish >= 0 && wish <= 9;
  const verdict = !set ? 'none' : wish < band.low ? 'over' : (wish > band.high ? atLeast : cannot.some((c) => c.more && !c.small)) ? 'part' : wish > band.high ? 'under' : 'level';
  const off = verdict === 'over' || verdict === 'under';
  const its = !set ? '' : verdict === 'level' ? ` That fits ${wish ? `level ${wish}` : 'a cantrip'}.`
    : ` You set it to ${wish || 'a cantrip'}.${verdict !== 'part' ? '' : wish > band.high ? ' The part that is not measured may make up for that.' : ' The part that is not measured may come on top.'}`;
  return { judged: true, kind: t.kind, middle, ...band, atLeast, verdict, say: `${atLeast ? 'What can be measured plays' : 'Plays'} like ${bandWords(band)}.${its}`,
    parts: partsOf(t, middle), cannot, change: off ? diceFor(t, wish, middle) : null, up: set ? upOf(t, wish) : null };
}

/* ------------------------------------------------------------------ */
/* a whole list                                                        */
/* ------------------------------------------------------------------ */

/** The groups of a list, in the order they are read: [key, title]. */
export const GROUPS = [['over', 'Stronger than their level'], ['under', 'Weaker than their level'], ['part', 'Only a part could be measured'],
  ['level', 'At their level'], ['none', 'Not judged']];

/**
 * Many at once, such as a pack that was just read. `mechOf(spell)` gives the
 * numbers of one that has no `how` of its own. The furthest off come first.
 * { rows: [{ spell, power }], groups: { over: [...], ... }, say, note }
 * `note` belongs above the list: what to do first where a machine read the numbers.
 */
export function spellPowers(list, mechOf = () => null) {
  const rows = (list || []).filter((s) => isObject(s) && !s._error && !s.sameAs).map((spell) => ({ spell, power: spellPower(spell, isObject(spell.how) ? null : mechOf(spell)) }));
  const off = ({ spell, power }) => (power.judged ? Math.abs(power.middle - (spell.level ?? power.middle)) : 0);
  rows.sort((a, b) => off(b) - off(a) || String(a.spell.name || '').localeCompare(String(b.spell.name || '')));
  const groups = Object.fromEntries(GROUPS.map(([key]) => [key, rows.filter((r) => r.power.verdict === key)]));
  const n = rows.filter((r) => r.power.judged).length;
  const said = [['over', 'stronger than'], ['under', 'weaker than'], ['level', 'at']].filter(([k]) => groups[k].length).map(([k, words]) => `${groups[k].length} ${words} ${groups[k].length === 1 ? 'its' : 'their'} level`);
  const read = rows.some(({ spell, power }) => power.judged && (!isObject(spell.how) || spell.look?.length));
  return { rows, groups, note: read ? 'Some numbers were read out of the words by a machine. Look them over before you change a spell.' : null, say: !rows.length ? 'There is no spell to measure.' : `${n} of ${rows.length} could be measured${said.length ? `: ${inWords(said)}` : ''}.` };
}

/** How good the measure is, for the line under a list. */
export const HOW_GOOD = NUMBERS.say;
