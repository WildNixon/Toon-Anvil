/**
 * How a spell works, in the shape the rest of the app casts from.
 *
 * A spell of the book has its numbers in spell-mechanics.json, by its id. A
 * spell somebody made has them in its own record, under `how`. howItWorks() is
 * the one place that knows which of the two to ask, and everything that casts,
 * simulates or explains a spell asks it.
 *
 *   how: { words: true }                       only words: nothing is rolled
 *   how: {
 *     attack: 'ranged' | 'melee',   or   save: 'dex', half: true
 *     damage: [{ dice: '8d6', type: 'fire' | null }], addsMod: true   up to two; null: the caster chooses
 *     healing: { dice: '2d8', addsMod: true },  tempHp: { dice: '1d4+4', addsMod: true }
 *     area: { size: 20, shape: 'sphere' },  targets: 1,  rays: 3,  summons: 'words'
 *     up:    { damage: '1d6', also: '1d6', healing: '2d8', flat: 5, targets: 1, rays: 1 }     for each slot level above its own; `also` is for the second damage
 *     grows: { dice: [[5, '2d10'], [11, '3d10'], [17, '4d10']] }  or  { rays: [[5, 2], [11, 3], [17, 4]] }
 *     lays:  { who: 'self' | 'friend' | 'foe', ends, time, says, rules: [...] }
 *     again: true | false          whoever made it says whether its damage or healing comes again on later turns;
 *                                  left out, homebrew/spell-power.js reads it from the words. Nothing casts by it.
 *   }
 *
 * `ends` is one of ENDS: 'spell', 'save', 'start', 'end', 'its-end', 'minute', 'hour' or 'day'.
 * `lays` is what it leaves on somebody while it lasts: a condition, a bonus, a
 * penalty. Its rules are the ones a DM may make up by hand (OWN in
 * tools/giving.py), and the server holds them to the same bounds: spell_effect()
 * there and effectOf() here are given the same cases by tests/test_spell_craft.py.
 *
 * Pure: nothing here reads, shows or saves anything.
 */

import { ABILITIES, ABILITY_NAMES, CONDITIONS, slug } from './rules2024.js';
import { DAMAGE_TYPES } from './engine.js';
import { inWords, isObject, sign } from './store.js';

export const SCHOOLS = ['Abjuration', 'Conjuration', 'Divination', 'Enchantment', 'Evocation', 'Illusion', 'Necromancy', 'Transmutation'];
export const CASTERS = ['Bard', 'Cleric', 'Druid', 'Paladin', 'Ranger', 'Sorcerer', 'Warlock', 'Wizard'];
export const SHAPES = ['sphere', 'cube', 'cone', 'line', 'cylinder', 'emanation'];
export const ROLLS = ['attack rolls', 'saving throws', 'ability checks', 'attack rolls and saving throws', 'D20 Tests'];
/** When what it lays on somebody is over: [key, words]. */
export const ENDS = [['spell', 'When the spell ends'], ['save', 'On a save at the end of each of its turns'],
  ['start', 'At the start of the caster\'s next turn'], ['end', 'At the end of the caster\'s next turn'], ['its-end', 'At the end of its own next turn'],
  ['minute', 'After a minute'], ['hour', 'After an hour'], ['day', 'After a day']];
const STAYS = { minute: { rounds: 10 }, hour: { minutes: 60 }, day: { minutes: 1440 } };

const DICE = /^\d{1,2}d(4|6|8|10|12|20)$/;
const AMOUNT = /^(?:\d{1,2}d(?:4|6|8|10|12|20)(?:[+-]\d{1,3})?|\d{1,3})$/;
const squeeze = (v) => String(v ?? '').replace(/\s+/g, '').toLowerCase();
const oneLine = (v) => String(v ?? '').replace(/\s+/g, ' ').trim();
const whole = (v, low, high) => Number.isInteger(v) && v >= low && v <= high;
const some = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const sidesOf = (dice) => /d(\d+)/.exec(dice || '')?.[1] || null;
const DIFFERENT = 'A bigger casting adds the same kind of dice as the spell rolls.';

/* ------------------------------------------------------------------ */
/* the one answer                                                      */
/* ------------------------------------------------------------------ */

/** A made spell's numbers, in the shape of an entry of spell-mechanics.json. */
export function mechanicsOf(spell) {
  const h = isObject(spell.how) && !spell.how.words ? spell.how : {};
  const [first, second] = h.damage || [];
  const kind = first ? 'damage' : h.healing || h.tempHp ? 'healing'
    : h.lays?.rules?.some((r) => r.type === 'condition') ? 'condition' : h.lays?.rules?.length ? 'buff' : 'utility';
  const up = h.up || {};
  const die = h.lays?.rules?.find((r) => r.type === 'roll_die');
  return {
    id: spell.id, name: spell.name, level: spell.level, source: 'made', confidence: 1, kind,
    executable: Boolean(first || h.healing || h.tempHp || h.save || die),
    damage: first?.dice || null, damageFlat: null, damageType: first?.type || null, addsMod: Boolean(h.addsMod),
    ...(second ? { also: { damage: second.dice, type: second.type || null, ...(up.also ? { per: up.also } : {}) } } : {}),
    projectiles: h.rays > 1 || up.rays ? h.rays || 1 : null, ...(h.grows?.rays ? { beamsByLevel: [[1, h.rays || 1], ...h.grows.rays] } : {}),
    save: h.save ? { ability: h.save } : null, halfOnSave: Boolean(h.save && h.half), attackRoll: h.attack || null,
    auto: Boolean(first && !h.attack && !h.save),
    healing: h.healing?.dice || null, healingAddsMod: Boolean((h.healing || h.tempHp)?.addsMod), tempHp: h.tempHp?.dice || null, upFlat: up.flat || 0,
    area: h.area || null, targets: h.targets || 1, condition: h.lays?.rules?.filter((r) => r.type === 'condition').map((r) => r.condition) || null,
    rider: null, modifier: die ? { dice: die.dice, sign: die.less ? -1 : 1, applies: die.on === 'ability checks' ? 'ability_check' : 'attack_and_save' } : null,
    concentration: Boolean(spell.concentration), ritual: Boolean(spell.ritual),
    upcast: up.damage ? { kind: 'damage', perLevel: up.damage } : up.healing ? { kind: 'healing', perLevel: up.healing }
      : up.rays ? { kind: 'projectiles', perLevel: up.rays } : up.targets ? { kind: 'targets', perLevel: up.targets } : null,
    cantripScaling: h.grows?.dice || null, classes: spell.classes || [],
    leaves: h.lays && h.lays.who === 'foe' ? h.lays.says : '',
  };
}

/** How this spell works, whoever wrote it. `numbers` is spell-mechanics.json's part of that name. Null: it is cast as its words. */
export const howItWorks = (spell, numbers) => (spell?.custom ? (isObject(spell.how) ? mechanicsOf(spell) : null) : numbers?.[spell?.id] || null);

/** Does the app know how it works, or has the DM said that it is only words? */
export const isWorkedOut = (spell) => isObject(spell?.how);

/* ------------------------------------------------------------------ */
/* what it leaves on somebody                                          */
/* ------------------------------------------------------------------ */

const between = (low, high) => (v) => whole(v, low, high);
const said = (v) => typeof v === 'string' && v.length > 0 && v.length <= 80;
/** OWN of tools/giving.py, field by field. */
const OWN = {
  ac_bonus: { value: between(-10, 10) }, attack_bonus: { value: between(-10, 10) }, damage_bonus: { value: between(-20, 20) },
  save_bonus: { value: between(-10, 10), abilities: (v) => v === undefined || (Array.isArray(v) && v.length > 0 && v.length <= 6 && v.every((a) => ABILITIES.includes(a))) }, check_bonus: { value: between(-10, 10) }, speed_bonus: { value: between(-120, 120) },
  speed_times: { value: (v) => [0, 0.5, 2].includes(v) }, hp_max: { value: between(1, 200) }, hp_less: { value: between(1, 999) }, temp_hp: { value: between(1, 500) },
  roll_die: { dice: (v) => /^[1-4]d(4|6|8|10|12)$/.test(v), on: said, less: (v) => v === undefined || typeof v === 'boolean' },
  advantage_rule: { mode: (v) => v === 'advantage' || v === 'disadvantage', on: said },
  resistance: { types: (v) => Array.isArray(v) && v.length > 0 && v.length <= 13 && v.every((t) => DAMAGE_TYPES.includes(t)) },
  condition: { condition: (v) => CONDITIONS.includes(v) && v !== 'Exhaustion' },
};
const ruleFits = (r) => isObject(r) && Object.hasOwn(OWN, r.type) && Object.entries(OWN[r.type]).every(([k, ok]) => ok(r[k]));

const TIME = [['rounds', 100], ['minutes', 527040]];
/** plain_time() of tools/giving.py: the time itself, or null when it is not one. */
function timeFits(t) {
  if (t === undefined || t === null) return {};
  if (!isObject(t)) return null;
  const keys = Object.keys(t);
  if (!keys.length) return {};
  if (keys.length === 1 && TIME.some(([k, most]) => k === keys[0] && whole(t[k], 1, most))) return { ...t };
  if (keys.length === 1 && ['short', 'long'].includes(t.rest)) return { ...t };
  return keys.length === 2 && ['start', 'end'].includes(t.turn) && ['giver', 'bearer', 'this'].includes(t.of) ? { ...t } : null;
}

/** The effect a made spell lays on somebody, as an entry of effects.json; null when it lays none, or one the app must not count. */
export function effectOf(spell) {
  const lays = isObject(spell?.how) && !spell.how.words && isObject(spell.how.lays) ? spell.how.lays : null;
  if (!lays || !['self', 'friend', 'foe'].includes(lays.who) || !Array.isArray(lays.rules) || !lays.rules.length || lays.rules.length > 12
    || !lays.rules.every(ruleFits) || !whole(spell.level, 0, 9) || !oneLine(spell.name) || oneLine(spell.name).length > 60) return null;
  const time = timeFits(lays.time);
  if (!time) return null;
  const { targets = 1, up } = spell.how;
  const more = up?.targets ?? 0;
  if (!whole(targets, 1, 60) || !whole(more, 0, 10) || String(lays.says || '').length > 400) return null;
  return { name: oneLine(spell.name), spell: spell.id, ...(spell.level ? { level: spell.level } : {}), targets,
    ...(more ? { perSlot: more } : {}), ...(spell.concentration === true ? { concentration: true } : {}), time,
    ...(lays.who === 'foe' ? { harm: true } : lays.who === 'self' ? { self: true } : {}), says: String(lays.says || ''),
    rules: lays.rules.map((r) => Object.fromEntries(['type', ...Object.keys(OWN[r.type])].filter((k) => k in r).map((k) => [k, r[k]]))) };
}

/** Those of all these spells, by the key the server knows them by: "spell:" and the id the record is kept under. */
export const effectsOf = (spells) => Object.fromEntries((spells || []).filter((s) => s?.custom && !s._error)
  .map((s) => [`spell:${s.shadowed || s.id}`, effectOf(s)]).filter(([, e]) => e));

/* ------------------------------------------------------------------ */
/* its words                                                           */
/* ------------------------------------------------------------------ */

const plainOn = (on) => (on === 'D20 Tests' ? 'every d20 roll' : on);
const RULE_WORDS = {
  ac_bonus: (r) => `${sign(r.value)} AC`, attack_bonus: (r) => `${sign(r.value)} to hit`, damage_bonus: (r) => `${sign(r.value)} damage`,
  save_bonus: (r) => `${sign(r.value)} to saves`, check_bonus: (r) => `${sign(r.value)} to checks`, speed_bonus: (r) => `${sign(r.value)} feet of speed`,
  speed_times: (r) => ({ 0: 'no speed', 0.5: 'half speed', 2: 'double speed' }[r.value]), hp_max: (r) => `${sign(r.value)} maximum hit points`, hp_less: (r) => `most hit points ${r.value} lower`,
  temp_hp: (r) => `${r.value} temporary hit points`, roll_die: (r) => `${r.less ? 'subtract' : 'add'} ${r.dice} ${r.less ? 'from' : 'to'} ${plainOn(r.on)}`,
  advantage_rule: (r) => `${r.mode} on ${plainOn(r.on)}`, resistance: (r) => `resistance to ${inWords(r.types)} damage`,
  condition: (r) => `the ${r.condition} condition`,
};
const rulesWords = (rules) => inWords((rules || []).map((r) => RULE_WORDS[r.type]?.(r)).filter(Boolean));
const endWords = (ends) => ({ save: 'A save at the end of each of your turns ends it.', start: 'Until the start of the caster\'s next turn.',
  end: 'Until the end of the caster\'s next turn.', 'its-end': 'Until the end of your next turn.',
  minute: 'For a minute.', hour: 'For an hour.', day: 'For a day.' }[ends] || '');
const capital = (s) => s.replace(/^./, (c) => c.toUpperCase());

/** How long the words of a spell say it lasts, as a time of an effect: {} for one without an end the app can count, null for one that is over at once. */
export function timeOf(duration) {
  const line = String(duration || '').split('\n')[0];
  if (!line || /^instant/i.test(line)) return null;
  const m = /(\d+)\s*(round|minute|hour|day)s?\b/i.exec(line);
  if (!m) return {};
  const n = Number(m[1]);
  const unit = m[2].toLowerCase();
  if (unit === 'round') return { rounds: n };
  if (unit === 'minute' && n === 1) return { rounds: 10 };
  return { minutes: n * { minute: 1, hour: 60, day: 1440 }[unit] };
}
const endTime = (ends, duration) => ({ start: { turn: 'start', of: 'giver' }, end: { turn: 'end', of: 'giver' }, 'its-end': { turn: 'end', of: 'bearer' }, ...STAYS }[ends]
  // A spell that is over at once and leaves something a save ends leaves it for a minute, as the book's do.
  || timeOf(duration) || (ends === 'save' ? STAYS.minute : null));

const damageWords = (h) => `${h.damage.map((d) => `${d.dice}${d.type ? ` ${d.type}` : ''}`).join(' and ')} damage${h.damage.some((d) => !d.type) ? ' of the type you choose' : ''}${h.addsMod ? ', plus your spellcasting modifier' : ''}`;

/** What a casting will do, in plain sentences: the DM reads them before it is kept. */
export function sayCast(spell) {
  const h = spell.how;
  const cost = spell.level ? `It takes a level ${spell.level} slot${spell.ritual ? ', or none as a Ritual' : ''}.` : 'It is a cantrip and takes no slot.';
  const holds = spell.concentration ? 'The caster has to concentrate on it.' : '';
  if (!h) return `${cost} The app does not know how it works, so it is cast as its words. ${holds}`.trim();
  const out = [cost];
  if (h.words) out.push('The app rolls nothing: the table plays it from its words.');
  const many = (h.targets || 1) > 1 ? `Up to ${h.targets} creatures` : 'One creature';
  const who = h.area ? `Everyone in a ${h.area.size}-foot ${h.area.shape}` : many;
  const dmg = h.damage?.length ? damageWords(h) : '';
  if (h.attack) {
    out.push(`The caster rolls ${h.rays > 1 ? `${h.rays} ${h.attack} spell attacks, and each hit` : `a ${h.attack} spell attack, and a hit`} does ${dmg}.`);
  } else if (h.save) {
    out.push(`${who} ${who === many && (h.targets || 1) > 1 ? 'make' : 'makes'} a ${ABILITY_NAMES[h.save]} save, and in a fight the DM is asked for it.${
      dmg ? ` A failed save takes ${dmg}, a made one ${h.half ? 'half' : 'none'}.` : ''}`);
  } else if (dmg) out.push(`${h.rays > 1 ? `${h.rays} times it does` : 'It does'} ${dmg}. No roll to hit and no save.`);
  if (h.healing) out.push(`It heals ${h.healing.dice}${h.healing.addsMod ? ' plus the spellcasting modifier' : ''}.`);
  if (h.tempHp) out.push(`It gives ${h.tempHp.dice}${h.tempHp.addsMod ? ' plus the spellcasting modifier in' : ''} temporary hit points.`);
  if (h.lays?.rules?.length) {
    const on = { self: 'The caster has', friend: `Whoever the caster chooses${(h.targets || 1) > 1 ? `, up to ${h.targets},` : ''} has`,
      foe: h.attack ? 'Whoever is hit has' : h.save ? 'Whoever fails has' : 'The foe has' }[h.lays.who];
    const until = { spell: spell.concentration ? 'as long as the caster concentrates' : 'as long as the spell lasts', save: 'until it saves at the end of a turn of its own',
      start: 'until the start of the caster\'s next turn', end: 'until the end of the caster\'s next turn', 'its-end': 'until the end of its own next turn',
      minute: 'for a minute', hour: 'for an hour', day: 'for a day' }[h.lays.ends] || 'while it lasts';
    out.push(`${on} ${rulesWords(h.lays.rules)} ${until}.`);
  }
  if (h.summons) out.push(`It brings ${h.summons.replace(/\.$/, '')}. The DM puts that into the fight by hand.`);
  if (h.up) {
    const more = [h.up.also ? `${damageWords({ damage: [{ dice: h.up.damage, type: h.damage[0].type }, { dice: h.up.also, type: h.damage[1]?.type }].filter((d) => d.dice) }).replace(/ damage\b/, ' more damage')}`
      : h.up.damage && `${h.up.damage} more damage`, h.up.healing && `${h.up.healing} more healing`,
      h.up.flat && `${h.up.flat} more`, h.up.rays && some(h.up.rays, 'more ray'), h.up.targets && some(h.up.targets, 'more creature')].filter(Boolean);
    if (more.length) out.push(`Each slot level above ${spell.level} adds ${inWords(more)}.`);
  }
  if (h.grows?.dice) out.push(`It grows with the caster: ${h.grows.dice.map(([at, d]) => `${d} from level ${at}`).join(', ')}.`);
  if (h.grows?.rays) out.push(`It grows with the caster: ${h.grows.rays.map(([at, n]) => `${n} rays from level ${at}`).join(', ')}.`);
  if (holds) out.push(holds);
  return out.join(' ');
}

/* ------------------------------------------------------------------ */
/* is it right?                                                        */
/* ------------------------------------------------------------------ */

const KEYS = ['id', 'name', 'level', 'school', 'classes', 'castingTime', 'range', 'components', 'material', 'materials', 'duration', 'concentration',
  'ritual', 'text', 'higherLevel', 'cantripUpgrade', 'source', 'dmOnly', 'how', 'look', 'custom'];
/** The parts of the form that can be marked "Look this over". */
const PARTS = ['name', 'level', 'school', 'classes', 'time', 'range', 'components', 'duration', 'text', 'how', 'lays', 'up'];
const marks = (look) => (Array.isArray(look) ? look.filter((at) => PARTS.includes(at)) : []);
/** The record with what a spell has and nothing else: a pack may come from anywhere. */
export const tidySpell = (r) => ({ ...Object.fromEntries(KEYS.filter((k) => r[k] !== undefined && !(k === 'dmOnly' && r[k] !== true) && !(k === 'look' && !marks(r.look).length))
  .map((k) => [k, k === 'look' ? marks(r.look) : r[k]])), custom: true });

/**
 * What stops this record, as [{at, say}]: `at` is the part of the form, `say`
 * the words. None: it can be kept, and everything that casts can read it.
 */
export function spellProblems(rec) {
  const out = [];
  const bad = (at, say) => { out.push({ at, say }); };
  const text = (v, most) => typeof v === 'string' && v.length <= most;
  if (!text(rec.name, 1e4) || !oneLine(rec.name)) bad('name', 'Give it a name.');
  else if (oneLine(rec.name).length > 60) bad('name', 'Its name is too long: 60 letters at most.');
  if (!whole(rec.level, 0, 9)) bad('level', 'Choose its level, from cantrip to 9.');
  if (!SCHOOLS.includes(rec.school)) bad('school', 'Choose its school.');
  if (rec.classes !== undefined && !(Array.isArray(rec.classes) && rec.classes.length <= 40 && rec.classes.every((c) => text(c, 60)))) bad('classes', 'Its classes cannot be read.');
  if (!text(rec.castingTime, 300) || !rec.castingTime.trim()) bad('time', 'Say how long it takes to cast.');
  else if (/^reaction\W*$/i.test(rec.castingTime.replace(/ or ritual$/i, ''))) bad('time', 'Say what the reaction waits for.');
  if (!text(rec.range, 200) || !rec.range.trim()) bad('range', 'Say how far it reaches.');
  if (!/^(V|S|M)(, (S|M)){0,2}$/.test(rec.components || '')) bad('components', 'Tick what casting it asks for: words, a gesture or a material.');
  else if (rec.material != null && !text(rec.material, 1000)) bad('components', 'Its material cannot be read.');
  else if (/M/.test(rec.components) && !oneLine(rec.material)) bad('components', 'Say which material it asks for.');
  if (rec.materials !== undefined && !(Array.isArray(rec.materials) && rec.materials.length <= 8 && rec.materials.every((p) => isObject(p)
    && Array.isArray(p.names) && p.names.length && p.names.every((n) => text(n, 80) && n.trim()) && Number.isFinite(p.gp) && p.gp >= 0 && p.gp <= 1e6
    && (p.n === undefined || whole(p.n, 1, 1000)) && (p.what === undefined || text(p.what, 300))))) {
    bad('components', 'The price of its material has to be a number of gold pieces, with a name for the thing in a pack.');
  }
  if (!text(rec.duration, 200) || !rec.duration.trim()) bad('duration', 'Say how long it lasts.');
  else if (rec.concentration && timeOf(rec.duration) === null) bad('duration', 'A spell that is over at once needs no Concentration.');
  if (!text(rec.text, 40000) || !rec.text.trim()) bad('text', 'Write what it does: the players read these words.');
  for (const k of ['higherLevel', 'cantripUpgrade']) if (rec[k] != null && !text(rec[k], 4000)) bad('up', 'What a bigger casting adds cannot be read.');
  if (rec.source != null && !text(rec.source, 1000)) bad('name', 'Where it is from cannot be read.');
  if (rec.how !== undefined) howProblems(rec, bad);
  return out;
}

function howProblems(rec, bad) {
  const h = rec.how;
  if (!isObject(h)) { bad('how', 'How it works cannot be read.'); return; }
  if (h.words) { if (Object.keys(h).some((k) => !['words', 'summons'].includes(k))) bad('how', 'It is only words, and has numbers all the same.'); return; }
  const list = (v) => Array.isArray(v) && v.length > 0;
  if (h.attack && !['ranged', 'melee'].includes(h.attack)) bad('how', 'An attack is ranged or melee.');
  if (h.save && !ABILITIES.includes(h.save)) bad('how', 'Choose the ability that saves.');
  if (h.attack && h.save) bad('how', 'It is an attack roll or a save, not both. Write the other one in its words.');
  if (h.damage !== undefined && !(list(h.damage) && h.damage.length <= 2 && h.damage.every((d) => isObject(d)))) bad('damage', 'Its damage cannot be read.');
  const damage = list(h.damage) ? h.damage.filter(isObject) : [];
  for (const d of damage) {
    if (!AMOUNT.test(d.dice || '')) bad('damage', 'Write the damage as dice: 8d6, or 1d4+1.');
    if (d.type != null && !DAMAGE_TYPES.includes(d.type)) bad('damage', 'Choose one of the damage types.');
  }
  if (h.attack && !damage.length) bad('damage', 'An attack is rolled together with its damage. Say how much, or make it a save.');
  const heals = [['healing', h.healing], ['temp', h.tempHp]].filter(([, x]) => x !== undefined);
  for (const [at, x] of heals) {
    if (!isObject(x) || !AMOUNT.test(x.dice || '')) bad(at, 'Write it as dice or a number: 2d8, 2d4+4, or 70.');
  }
  if (heals.length && h.save) bad('how', 'Healing and temporary hit points are for a spell that just works. Write the save in its words.');
  if (heals.length + (damage.length ? 1 : 0) > 1) bad('how', 'One casting rolls damage, healing or temporary hit points. Keep one, and write the others in its words.');
  if (h.area && !(isObject(h.area) && whole(h.area.size, 5, 1000) && SHAPES.includes(h.area.shape))) bad('area', 'An area has a size in feet, from 5 on, and a shape.');
  if (h.targets !== undefined && !whole(h.targets, 1, 60)) bad('targets', 'It reaches from 1 to 60 creatures.');
  if (h.rays !== undefined && !whole(h.rays, 1, 20)) bad('targets', 'It has from 1 to 20 rays.');
  if (h.rays > 1 && (h.save || !damage.length)) bad('targets', 'Rays are for an attack roll, or for damage that always hits.');
  upProblems(rec, h, damage, bad);
  if (h.lays !== undefined) {
    const { lays } = h;
    if (!isObject(lays) || !['self', 'friend', 'foe'].includes(lays.who)) bad('lays', 'Say who it is laid on.');
    else if (!list(lays.rules)) bad('lays', 'Say what it lays on them: a condition, a bonus or a penalty.');
    else if (lays.ends !== undefined && !ENDS.some(([k]) => k === lays.ends)) bad('lays', 'When it ends cannot be read.');
    else if (!lays.rules.every(ruleFits)) bad('lays', 'One of the numbers it lays on somebody cannot be that.');
    else if (timeOf(rec.duration) === null && (!lays.ends || lays.ends === 'spell')) bad('lays', 'The spell is over at once, so say when this ends.');
    else if (!effectOf(rec) && oneLine(rec.name) && oneLine(rec.name).length <= 60 && whole(rec.level, 0, 9)) bad('lays', 'How long it stays on them is not clear.');
    if (isObject(lays) && lays.says !== undefined && typeof lays.says !== 'string') bad('lays', 'What it says on their phone cannot be read.');
    if (lays?.who === 'self' && h.targets > 1) bad('lays', 'It is for the caster alone, and reaches more than one.');
  }
  if (h.again !== undefined && typeof h.again !== 'boolean') bad('how', 'Whether it comes again on later turns is yes or no.');
  if (h.summons !== undefined && !(typeof h.summons === 'string' && h.summons.trim() && h.summons.length <= 300)) bad('how', 'Say in a line what it brings.');
  if (!h.attack && !h.save && !damage.length && !heals.length && !h.lays && !h.summons) bad('how', 'Say how it works, or choose "Only words".');
}

function upProblems(rec, h, damage, bad) {
  const { up, grows } = h;
  if (up !== undefined) {
    if (!isObject(up)) { bad('up', 'What a bigger slot adds cannot be read.'); return; }
    if (!rec.level && Object.keys(up).length) bad('up', 'A cantrip has no slot. Say what it does at levels 5, 11 and 17.');
    for (const [k, base] of [['damage', damage[0]?.dice], ['also', damage[1]?.dice], ['healing', h.healing?.dice]]) {
      if (up[k] === undefined) continue;
      if (!DICE.test(up[k])) bad('up', 'Write what a bigger slot adds as dice: 1d6.');
      else if (!base) bad('up', k === 'also' ? 'A bigger slot adds to a second kind of damage, and the spell has none.' : `A bigger slot adds ${k}, and the spell has none.`);
      else if (sidesOf(base) !== sidesOf(up[k])) bad('up', DIFFERENT);
    }
    if (up.flat !== undefined && !(whole(up.flat, 1, 200) && (h.healing || h.tempHp))) bad('up', 'A plain number more is for healing and temporary hit points.');
    if (up.targets !== undefined && !whole(up.targets, 1, 10)) bad('up', 'A bigger slot reaches from 1 to 10 more creatures.');
    if (up.rays !== undefined && !(whole(up.rays, 1, 10) && damage.length && !h.save)) bad('up', 'More rays are for an attack roll, or for damage that always hits.');
    if (up.damage && up.rays) bad('up', 'A bigger slot adds dice or rays, not both.');
  }
  if (grows !== undefined) {
    const steps = grows?.dice || grows?.rays;
    if (!isObject(grows) || !Array.isArray(steps) || !steps.length || steps.length > 6 || !steps.every((s) => Array.isArray(s) && s.length === 2 && whole(s[0], 2, 20))) {
      bad('up', 'How the cantrip grows cannot be read.');
    } else if (rec.level) bad('up', 'Only a cantrip grows with the level of its caster.');
    else if (!damage.length) bad('up', 'A cantrip grows in its damage, and this one has none.');
    else if (grows.dice && grows.rays) bad('up', 'It grows in dice or in rays, not both.');
    else if (grows.dice && !steps.every(([, d]) => DICE.test(d))) bad('up', 'Write how the cantrip grows as dice: 2d10.');
    else if (grows.dice && !steps.every(([, d]) => sidesOf(d) === sidesOf(damage[0].dice))) bad('up', DIFFERENT);
    else if (grows.rays && (h.save || !steps.every(([, n]) => whole(n, 1, 20)))) bad('up', 'It grows from 1 to 20 rays, and rays are not for a save.');
  }
}

/* ------------------------------------------------------------------ */
/* the form                                                            */
/* ------------------------------------------------------------------ */

const LAID = [['ac', 'ac_bonus'], ['hit', 'attack_bonus'], ['harm', 'damage_bonus'], ['saves', 'save_bonus'], ['checks', 'check_bonus'], ['speed', 'speed_bonus'], ['hpMax', 'hp_max']];

export const blankForm = () => ({
  name: '', level: '1', school: '', classes: [], source: '', dmOnly: false,
  time: 'action', timeN: '10', trigger: '', timeWords: '', ritual: false,
  range: 'feet', feet: '60', rangeWords: '',
  v: true, s: true, m: false, material: '', cost: '', costName: '', used: false, part: null, otherParts: [],
  lasts: 'now', lastsN: '1', lastsWords: '', concentration: false,
  text: '', higherLevel: '', cantripUpgrade: '',
  way: '', attack: 'ranged', save: 'dex', half: true,
  damage: '', type: '', damage2: '', type2: '', addsMod: false,
  heals: '', healsMod: true, temp: '', tempMod: false, area: '', shape: 'sphere', targets: '1', rays: '1', summons: '', again: '',
  upDamage: '', upDamage2: '', upHeals: '', upFlat: '', upTargets: '', upRays: '', grow: { 5: '', 11: '', 17: '' }, growRays: { 5: '', 11: '', 17: '' },
  who: '', ends: 'spell', condition: '', ac: '', hit: '', harm: '', saves: '', checks: '', speed: '', hpMax: '', times: '',
  die: '', dieOn: ROLLS[3], dieLess: false, lean: '', leanOn: ROLLS[0], resist: '', says: '', otherRules: [], look: [],
});

const LENGTHS = { minutes: 'minute', hours: 'hour', rounds: 'round', days: 'day' };
const number = (v) => { const n = Number(squeeze(v)); return squeeze(v) === '' ? undefined : n; };
const drop = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined && v !== '' && v !== false && v !== null));

/** The range of a spell on the caster, with its area. */
const selfOf = (f) => (number(f.area) && f.way !== 'words' ? `Self (${number(f.area)}-foot ${f.shape})` : 'Self');

/** The priced parts of its material: the one in the boxes, then the others. What the boxes do not ask about it (another name, a heap) stays while it is the same thing. */
function partsOf(f) {
  if (!f.m) return [];
  const gp = number(f.cost);
  const name = oneLine(f.costName) || oneLine(f.material);
  const same = f.part && f.part.names[0] === name;
  return [...(gp !== undefined ? [{ names: [name], gp, used: Boolean(f.used), stuff: false, ...(same ? { ...f.part, gp, used: Boolean(f.used) } : {}) }] : []), ...(f.otherParts || [])];
}

/** What was filled in, as the record that is kept. A box that is not shown does not count; of the others, what cannot be is said by spellProblems(). */
export function recordOf(f, id = null) {
  const level = number(f.level);
  const time = { action: 'Action', bonus: 'Bonus Action', reaction: `Reaction, which you take when ${oneLine(f.trigger).replace(/^,?\s*(which you take )?when\s+/i, '')}`,
    minutes: some(number(f.timeN), 'minute'), hours: some(number(f.timeN), 'hour'), other: oneLine(f.timeWords) }[f.time] || '';
  const castingTime = `${f.time === 'reaction' && !oneLine(f.trigger) ? 'Reaction' : ['minutes', 'hours'].includes(f.time) && !(number(f.timeN) > 0) ? '' : time}`;
  const range = { feet: number(f.feet) > 0 ? `${number(f.feet)} feet` : '', self: selfOf(f), touch: 'Touch',
    sight: 'Sight', unlimited: 'Unlimited', other: oneLine(f.rangeWords) }[f.range] || '';
  const span = LENGTHS[f.lasts] ? (number(f.lastsN) > 0 ? some(number(f.lastsN), LENGTHS[f.lasts]) : '')
    : { now: 'Instantaneous', dispelled: 'Until dispelled', other: oneLine(f.lastsWords) }[f.lasts] || '';
  const duration = f.concentration && span && f.lasts !== 'now' ? `Concentration, up to ${span.replace(/^(concentration,?\s*)?(up to )?/i, '')}` : span;
  const how = howOf(f, level, duration);
  const parts = partsOf(f);
  const asks = ['v', 's', 'm'].filter((k) => f[k]).map((k) => k.toUpperCase()).join(', ');
  const more = String((level ? f.higherLevel : f.cantripUpgrade) || '').trim();
  return { ...(id ? { id } : {}), name: oneLine(f.name), level: level ?? null, school: f.school || null, classes: [...f.classes],
    castingTime: castingTime ? `${castingTime}${f.ritual ? ' or Ritual' : ''}` : null, range: range || null, components: asks || null,
    material: f.m ? oneLine(f.material) || null : null,
    ...(parts.length ? { materials: parts } : {}),
    duration: duration || null, concentration: Boolean(f.concentration), ritual: Boolean(f.ritual), text: String(f.text || '').trim(),
    higherLevel: level ? more || upWords(how, level) || null : null, cantripUpgrade: level === 0 ? more || growWords(how) || null : null,
    source: oneLine(f.source) || null, ...(f.dmOnly ? { dmOnly: true } : {}), ...(how ? { how } : {}),
    ...(f.look?.length ? { look: [...f.look] } : {}), custom: true };
}

function howOf(f, level, duration) {
  if (!f.way) return undefined;
  const summons = oneLine(f.summons);
  if (f.way === 'words') return { words: true, ...(summons ? { summons } : {}) };
  // Only what the form shows for this way of landing: what was typed for another one is not part of the spell.
  const damage = squeeze(f.damage) ? [[f.damage, f.type], [f.damage2, f.type2]].filter(([d]) => squeeze(d)).map(([d, type]) => ({ dice: squeeze(d), type: type || null })) : [];
  const heals = f.way === 'sure' ? squeeze(f.heals) : '';
  const temp = f.way === 'sure' ? squeeze(f.temp) : '';
  const beams = f.way !== 'save' && damage.length > 0;
  const targets = number(f.targets);
  const rays = beams ? number(f.rays) : undefined;
  const up = level ? drop({ damage: damage.length > 0 && squeeze(f.upDamage), also: damage.length > 1 && squeeze(f.upDamage2), healing: heals && squeeze(f.upHeals),
    flat: heals || temp ? number(f.upFlat) : '', targets: number(f.upTargets), rays: beams ? number(f.upRays) : '' }) : {};
  const steps = (o, read) => Object.entries(o || {}).filter(([, v]) => squeeze(v)).map(([at, v]) => [Number(at), read(v)]);
  const dice = level === 0 && damage.length ? steps(f.grow, squeeze) : [];
  const more = level === 0 && beams ? steps(f.growRays, number) : [];
  const lays = laysOf(f, duration);
  // Asked only of what rolls and lasts: a spell that is over at once comes once.
  const again = (damage.length || heals) && f.lasts !== 'now' ? { yes: true, no: false }[f.again] : undefined;
  return { ...(f.way === 'attack' ? { attack: f.attack } : {}), ...(f.way === 'save' ? { save: f.save, ...(f.half && damage.length ? { half: true } : {}) } : {}),
    ...(damage.length ? { damage, ...(f.addsMod ? { addsMod: true } : {}) } : {}),
    ...(heals ? { healing: { dice: heals, ...(f.healsMod ? { addsMod: true } : {}) } } : {}),
    ...(temp ? { tempHp: { dice: temp, ...(f.tempMod ? { addsMod: true } : {}) } } : {}),
    ...(number(f.area) !== undefined ? { area: { size: number(f.area), shape: f.shape } } : {}),
    ...(targets !== undefined && targets !== 1 ? { targets } : {}), ...(rays !== undefined && rays !== 1 ? { rays } : {}),
    ...(summons ? { summons } : {}), ...(Object.keys(up).length ? { up } : {}),
    ...(dice.length || more.length ? { grows: { ...(dice.length ? { dice } : {}), ...(more.length ? { rays: more } : {}) } } : {}),
    ...(lays ? { lays } : {}), ...(again !== undefined ? { again } : {}) };
}

function laysOf(f, duration) {
  if (!f.who) return null;
  const rules = LAID.flatMap(([at, type]) => (number(f[at]) ? [{ type, value: number(f[at]) }] : []));
  if (f.condition) rules.unshift({ type: 'condition', condition: f.condition });
  if (f.times !== '' && f.times !== undefined) rules.push({ type: 'speed_times', value: Number(f.times) });
  if (f.die) rules.push({ type: 'roll_die', dice: f.die, on: f.dieOn, ...(f.dieLess ? { less: true } : {}) });
  if (f.lean) rules.push({ type: 'advantage_rule', mode: f.lean, on: f.leanOn });
  if (f.resist) rules.push({ type: 'resistance', types: [f.resist] });
  rules.push(...(f.otherRules || []));
  const ends = f.ends || 'spell';
  return { who: f.who, ends, time: endTime(ends, duration) || {},
    says: oneLine(f.says) || [capital(rulesWords(rules)).replace(/$/, '.'), endWords(ends)].filter((x) => x && x !== '.').join(' '), rules };
}

/** What a bigger slot adds, in the words a book uses. */
function upWords(how, level) {
  const up = how?.up;
  if (!up) return '';
  const each = `for each spell slot level above ${level}.`;
  const [one, two] = (how.damage || []).map((d) => d.type || 'chosen');
  return [up.damage && `The ${up.also ? `${one} ` : ''}damage increases by ${up.damage} ${each}`, up.also && `The ${two} damage increases by ${up.also} ${each}`, (up.healing || up.flat) && `${how.tempHp ? 'The temporary hit points increase' : 'The healing increases'} by ${up.healing || up.flat} ${each}`,
    up.rays && `It makes ${some(up.rays, 'more ray')} ${each}`,
    up.targets && `You can target ${up.targets === 1 ? 'one additional creature' : `${up.targets} additional creatures`} ${each}`].filter(Boolean).join(' ');
}
function growWords(how) {
  const { dice, rays } = how?.grows || {};
  if (dice) return `The damage is ${inWords(dice.map(([at, d]) => `${d} from level ${at}`))}.`;
  return rays ? `It has ${inWords(rays.map(([at, n]) => `${n} rays from level ${at}`))}.` : '';
}

const own = (v) => (v === undefined || v === null ? '' : String(v));

/** A kept record back in the form, to be changed or copied. What the form has no box for is kept beside it, as it was. */
export function formOf(rec) {
  const f = blankForm();
  Object.assign(f, { name: own(rec.name), level: rec.level === null || rec.level === undefined ? '' : String(rec.level), school: capital(own(rec.school)), classes: [...(rec.classes || [])],
    source: own(rec.source), dmOnly: rec.dmOnly === true, look: marks(rec.look) });
  if (!SCHOOLS.includes(f.school)) f.school = '';

  const time = own(rec.castingTime).trim();
  f.ritual = Boolean(rec.ritual);
  const cast = time.replace(/\s*(?:,?\s*or |\()ritual\)?$/i, '');
  const long = /^(\d+)\s*(minute|hour)s?$/i.exec(cast);
  if (/^(1 )?(magic )?action$/i.test(cast)) f.time = 'action';
  else if (/^(1 )?bonus action$/i.test(cast)) f.time = 'bonus';
  else if (/^(1 )?reaction\b/i.test(cast)) {
    f.time = 'reaction';
    f.trigger = cast.replace(/^(1 )?reaction\W*/i, '').replace(/^which you (take|can take)\s+(when\s+)?/i, '');
  } else if (long) { f.time = `${long[2].toLowerCase()}s`; f.timeN = long[1]; } else { f.time = 'other'; f.timeWords = cast; }

  const range = own(rec.range).trim();
  const feet = /^(\d+)[ -](?:feet|foot|ft\.?)$/i.exec(range);
  if (feet) { f.range = 'feet'; f.feet = feet[1]; } else if (/^self\b/i.test(range)) f.range = 'self';
  else if (/^(touch|sight|unlimited)$/i.test(range)) f.range = range.toLowerCase(); else { f.range = 'other'; f.rangeWords = range; }

  const asks = own(rec.components).toUpperCase().replace(/\(.*/, '');
  for (const k of ['v', 's', 'm']) f[k] = new RegExp(`\\b${k}\\b`, 'i').test(asks);
  f.material = own(rec.material) || own(/\((.*)\)/s.exec(own(rec.components))?.[1]);
  const [part, ...others] = Array.isArray(rec.materials) ? rec.materials : [];
  if (part) Object.assign(f, { part, otherParts: others, cost: own(part.gp), used: Boolean(part.used), costName: own(part.names?.[0]) });

  // A few of the book's lines have the first words of the text behind them.
  const [span, ...lost] = own(rec.duration).split('\n');
  f.concentration = Boolean(rec.concentration);
  const line = span.trim().replace(/^concentration,?\s*(up to )?/i, '');
  const n = /^(\d+)\s*(round|minute|hour|day)s?$/i.exec(line);
  if (/^instant/i.test(line)) f.lasts = 'now';
  else if (n) { f.lasts = `${n[2].toLowerCase()}s`; f.lastsN = n[1]; } else if (/^until dispelled$/i.test(line)) f.lasts = 'dispelled';
  else { f.lasts = 'other'; f.lastsWords = line; }
  f.text = [...lost, own(rec.text)].join('\n').trim();
  f.higherLevel = own(rec.higherLevel);
  f.cantripUpgrade = own(rec.cantripUpgrade);
  if (isObject(rec.how)) intoForm(f, rec.how);
  if (rec.custom && f.range === 'self' && selfOf(f) !== range) Object.assign(f, { range: 'other', rangeWords: range });
  return f;
}

/** How it works, into the form's boxes. */
export function intoForm(f, h) {
  f.way = h.words ? 'words' : h.attack ? 'attack' : h.save ? 'save' : 'sure';
  if (h.attack) f.attack = h.attack;
  if (h.save) { f.save = h.save; f.half = Boolean(h.half) || !h.damage; }
  const [one, two] = h.damage || [];
  Object.assign(f, { damage: own(one?.dice), type: own(one?.type), damage2: own(two?.dice), type2: own(two?.type), addsMod: Boolean(h.addsMod),
    heals: own(h.healing?.dice), healsMod: h.healing ? Boolean(h.healing.addsMod) : true, temp: own(h.tempHp?.dice), tempMod: Boolean(h.tempHp?.addsMod),
    area: own(h.area?.size), shape: h.area?.shape || 'sphere', targets: own(h.targets ?? 1), rays: own(h.rays ?? 1), summons: own(h.summons),
    again: h.again === true ? 'yes' : h.again === false ? 'no' : '',
    upDamage: own(h.up?.damage), upDamage2: own(h.up?.also), upHeals: own(h.up?.healing), upFlat: own(h.up?.flat), upTargets: own(h.up?.targets), upRays: own(h.up?.rays) });
  for (const [box, steps] of [['grow', h.grows?.dice], ['growRays', h.grows?.rays]]) f[box] = { 5: '', 11: '', 17: '', ...Object.fromEntries((steps || []).map(([at, v]) => [at, String(v)])) };
  if (h.lays) {
    Object.assign(f, { who: h.lays.who, ends: h.lays.ends || 'spell', says: own(h.lays.says), otherRules: [] });
    const taken = new Set();
    for (const r of h.lays.rules || []) {
      const at = LAID.find(([, type]) => type === r.type)?.[0];
      if (taken.has(r.type) || (r.type === 'resistance' && r.types.length !== 1) || (['roll_die', 'advantage_rule'].includes(r.type) && !ROLLS.includes(r.on))) f.otherRules.push(r);
      else if (at) f[at] = String(r.value);
      else if (r.type === 'condition') f.condition = r.condition;
      else if (r.type === 'speed_times') f.times = String(r.value);
      else if (r.type === 'roll_die') Object.assign(f, { die: r.dice, dieOn: r.on, dieLess: Boolean(r.less) });
      else if (r.type === 'advantage_rule') Object.assign(f, { lean: r.mode, leanOn: r.on });
      else if (r.type === 'resistance') [f.resist] = r.types;
      else f.otherRules.push(r);
      taken.add(r.type);
    }
    // Words the app made by itself are made again when a number changes.
    const made = laysOf({ ...f, says: '' }, '')?.says;
    if (made === f.says) f.says = '';
    // What the book leaves behind from a spell that is over at once has a time of its own, or is not a thing to count.
    if (f.lasts === 'now' && f.ends === 'spell') {
      const t = JSON.stringify(h.lays.time || {});
      f.ends = Object.keys(STAYS).find((k) => JSON.stringify(STAYS[k]) === t) || 'spell';
      if (f.ends === 'spell') f.who = '';
      if (!f.who && f.way === 'sure' && !f.damage && !f.heals && !f.temp && !f.summons) f.way = 'words';
    }
  }
  return f;
}

/**
 * What the numbers of a spell of the book, or of words that were read, come to
 * as `how`. `mech` is an entry of spell-mechanics.json, `spec` one of
 * effects.json. A guess to start from: whoever keeps it looks it over first.
 */
export function howFrom(mech, spec = null) {
  const m = mech || {};
  const lays = spec && !spec.choices ? specLays(spec) : null;
  const how = {};
  const damage = m.kind === 'damage' && m.damage ? [{ dice: `${m.damage}${m.damageFlat ? `+${m.damageFlat}` : ''}`, type: m.damageType || null },
    ...(m.also ? [{ dice: m.also.damage, type: m.also.type || null }] : [])] : [];
  if (m.attackRoll && damage.length) how.attack = m.attackRoll;
  else if (m.save && (damage.length || m.condition?.length || lays?.who === 'foe' || m.asks)) { how.save = m.save.ability; if (m.halfOnSave && damage.length) how.half = true; }
  if (damage.length) Object.assign(how, { damage, ...(m.addsMod ? { addsMod: true } : {}) });
  else if (m.healing) how.healing = { dice: m.healing, ...(m.healingAddsMod ? { addsMod: true } : {}) };
  else if (m.tempHp) how.tempHp = m.tempHp === 'mod' ? { dice: '0', addsMod: true } : { dice: m.tempHp };
  if (m.area && (damage.length || how.save)) how.area = { ...m.area };
  // A cantrip whose rays grow has them counted by level: what it has at first is the first of those, and not the number the words name.
  const rays = m.beamsByLevel?.find(([at]) => at <= 1)?.[1] ?? m.projectiles;
  if (rays > 1 && damage.length && !how.save) how.rays = rays;
  const up = m.upcast;
  if (m.level) {
    const same = up && sidesOf(up.perLevel) === sidesOf(damage[0]?.dice || how.healing?.dice);
    const adds = up && { damage: damage.length && same && { damage: up.perLevel }, healing: how.healing && same && { healing: up.perLevel },
      projectiles: damage.length && !how.save && { rays: Number(up.perLevel) || 1 }, targets: { targets: Number(up.perLevel) || 1 } }[up.kind];
    if (adds) how.up = adds;
    if (adds?.damage && m.also?.per) how.up.also = m.also.per;
    else if (m.upFlat && (how.healing || how.tempHp)) how.up = { flat: m.upFlat };
  } else if (damage.length && !how.save && m.beamsByLevel) how.grows = { rays: m.beamsByLevel.filter(([at]) => at > 1) };
  else if (damage.length && m.cantripScaling?.every(([, d]) => DICE.test(d))) how.grows = { dice: m.cantripScaling };
  if (lays) {
    how.lays = lays;
    if (whole(spec.targets, 2, 60)) how.targets = spec.targets;
  } else if (m.condition?.length) {
    const condition = m.condition.find((c) => CONDITIONS.includes(c));
    const who = condition === 'Invisible' ? 'friend' : 'foe';
    how.lays = { who, ends: 'spell', time: {}, says: '', rules: [{ type: 'condition', condition }] };
  } else if (m.modifier?.dice && m.modifier.applies !== 'damage_taken') {
    how.lays = { who: m.modifier.sign < 0 ? 'foe' : 'friend', ends: 'spell', time: {}, says: '',
      rules: [{ type: 'roll_die', dice: m.modifier.dice, on: m.modifier.applies === 'ability_check' ? 'ability checks' : 'attack rolls and saving throws', ...(m.modifier.sign < 0 ? { less: true } : {}) }] };
  }
  return Object.keys(how).length && (how.damage || how.healing || how.tempHp || how.save || how.lays) ? how : { words: true };
}

function specLays(spec) {
  const rules = (spec.rules || []).map((r) => (Array.isArray(r.value) ? { ...r, value: r.value[0][1] } : r))
    .map((r) => Object.fromEntries(Object.entries(r).filter(([k]) => k === 'type' || Object.hasOwn(OWN[r.type] || {}, k)))).filter(ruleFits);
  if (!rules.length) return null;
  const { turn, of } = spec.time || {};
  const ends = turn ? (of === 'bearer' ? 'its-end' : turn) : /save again/i.test(spec.says || '') ? 'save' : 'spell';
  return { who: spec.harm ? 'foe' : spec.self ? 'self' : 'friend', ends, time: spec.time || {}, says: spec.says || '', rules };
}

/** The id a new spell is kept under. A name of no Latin letters has one too. */
export function spellId(name) {
  const id = slug(name).slice(0, 80);
  if (id) return id;
  let n = 7;
  for (const c of String(name)) n = (n * 31 + c.codePointAt(0)) % 2147483647;
  return `homebrew-${n.toString(36)}`;
}
