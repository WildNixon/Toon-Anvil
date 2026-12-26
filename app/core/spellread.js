/**
 * Reading a spell out of pasted words.
 *
 * readMechanics() is tools/spell_extract.py for the page: the same patterns, in
 * the same order, so a spell typed in at the table is read as the book's were.
 * tests/test_spell_craft.py holds it to spell-mechanics.json. A change to one is
 * a change to the other.
 *
 * readSpell() takes a whole block, title and all, in the manner of the 2014 or
 * the 2024 book, and gives the maker's form with a list of what to look over.
 * copyForm() gives the form from a spell that is there already.
 * Pure: nothing here reads, shows or saves anything.
 */

import { ABILITY_NAMES, CONDITIONS } from './rules2024.js';
import { DAMAGE_TYPES } from './engine.js';
import { halfInWords, putRight } from './spellcast.js';
import { CASTERS, SCHOOLS, SHAPES, blankForm, formOf, howFrom, intoForm } from './spellwork.js';
import { isObject } from './store.js';

const ABILITY = Object.fromEntries(Object.entries(ABILITY_NAMES).map(([k, v]) => [v.toLowerCase(), k]));
const ABILITY_RE = Object.values(ABILITY_NAMES).join('|');
const TYPES = DAMAGE_TYPES.join('|');
const NUMBERS = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10 };
const STATES = CONDITIONS.filter((c) => c !== 'Exhaustion');
const re = (source) => new RegExp(source, 'i');
const tight = (s) => s.replace(/\s+/g, '');
const count = (raw) => NUMBERS[raw.toLowerCase()] ?? (/^\d+$/.test(raw) ? Number(raw) : null);

function damageIn(text) {
  let m = re(`(\\d+d\\d+)(?:\\s*\\+\\s*(\\d+))?\\s+(${TYPES})\\s+damage`).exec(text);
  if (m) return [m[1], m[2], m[3].toLowerCase()];
  m = re(`(${TYPES})\\s+damage equal to\\s+(\\d+d\\d+)(?:\\s*\\+\\s*(\\d+))?`).exec(text);
  if (m) return [m[2], m[3], m[1].toLowerCase()];
  m = re(`(\\d+d\\d+)\\s+((?:${TYPES})(?:\\s*,\\s*(?:${TYPES}))*(?:\\s*,?\\s*or\\s+(?:${TYPES}))?)\\s+damage`).exec(text);
  if (m) return [m[1], null, re(TYPES).exec(m[2])[0].toLowerCase()];
  m = /(\d+d\d+)\s+damage of (?:the|a)\s+(?:chosen|spell'?s?|same|type)/i.exec(text) || /base damage is\s+(\d+d\d+)/i.exec(text);
  return m ? [m[1], null, null] : [null, null, null];
}

function tempIn(text) {
  const m = /gains?\s+(\d+d\d+(?:\s*\+\s*\d+)?|\d+)\s+Temporary Hit Points/i.exec(text)
    || /Temporary Hit Points equal to\s+(\d+d\d+(?:\s*\+\s*\d+)?|\d+)/i.exec(text);
  if (m) return tight(m[1]);
  return /Temporary Hit Points equal to your\s+\w+/i.test(text) ? 'mod' : null;
}

function healingIn(text) {
  if (/regains all (?:its|their) Hit Points/i.test(text)) return ['999', false];
  for (const way of [/regains?\s+(?:a number of\s+)?Hit Points equal to\s+(\d+d\d+(?:\s*\+\s*\d+)?|\d+)/i, /regains?\s+(\d+d\d+(?:\s*\+\s*\d+)?)\s+Hit Points/i,
    /regains?\s+(\d+)\s+Hit Points/i, /restor(?:es?|ing)\s+(?:up to\s+)?(\d+d\d+(?:\s*\+\s*\d+)?|\d+)\s+Hit Points?/i]) {
    const m = way.exec(text);
    if (m) {
      const after = m.index + m[0].length;
      return [tight(m[1]), /plus your spellcasting ability modifier/i.test(text.slice(after, after + 80))];
    }
  }
  return [null, false];
}

function conditionIn(text) {
  const found = [];
  for (const m of text.matchAll(new RegExp(`ha(?:s|ve) the ((?:${STATES.join('|')})(?:\\s+or\\s+(?:${STATES.join('|')}))?)\\s+condition`, 'gi'))) {
    for (const part of m[1].split(/\s+or\s+/i)) {
      const name = STATES.find((c) => c.toLowerCase() === part.trim().toLowerCase());
      if (name && !found.includes(name)) found.push(name);
    }
  }
  return found.length ? found : null;
}

function modifierIn(text) {
  let m = /adds?\s+(\d+d\d+)\s+to\s+the\s+attack roll(?:\s+or\s+(?:the\s+)?sav\w+)?/i.exec(text);
  if (m) return { dice: m[1], sign: 1, applies: 'attack_and_save' };
  m = /adds?\s+(\d+d\d+)\s+to\s+(?:any|the)\s+ability check/i.exec(text);
  if (m) return { dice: m[1], sign: 1, applies: 'ability_check' };
  m = /reduces? the total damage taken by\s+(\d+d\d+)/i.exec(text);
  if (m) return { dice: m[1], sign: -1, applies: 'damage_taken' };
  m = /subtracts?\s+(\d+d\d+)\s+from\s+the\s+(?:attack roll|d20 Test)(?:\s+or\s+(?:the\s+)?sav\w+)?/i.exec(text);
  if (m) return { dice: m[1], sign: -1, applies: 'attack_and_save' };
  m = /Hit Points? (?:maximum|maximums).{0,60}?increase by (\d+)/i.exec(text);
  return m ? { flat: Number(m[1]), sign: 1, applies: 'hp_max' } : null;
}

function upcastIn(higher) {
  let m = /(damage|healing)\s+increases by\s+(\d+d\d+)/i.exec(higher || '');
  if (m) return { kind: m[1].toLowerCase(), perLevel: m[2] };
  m = /(?:creates|create)\s+(one|two|\d+)\s+more\s+(\w+)/i.exec(higher || '');
  if (m) return { kind: 'projectiles', perLevel: count(m[1]) ?? 1 };
  m = /targets?\s+(one|two|\d+)\s+additional/i.exec(higher || '');
  return m ? { kind: 'targets', perLevel: NUMBERS[m[1].toLowerCase()] || 1 } : null;
}

/** What the words of a spell say in numbers: an entry of spell-mechanics.json. */
export function readMechanics(spell) {
  const text = String(spell.text || '').replace(/\s+/g, ' ').trim();
  const [damage, flat, damageType] = damageIn(text);
  const [healing, healingAddsMod] = healingIn(text);
  const saveM = re(`(${ABILITY_RE})\\s+saving throw`).exec(text);
  const save = saveM ? { ability: ABILITY[saveM[1].toLowerCase()] } : null;
  const attackM = /(ranged|melee)\s+spell attack/i.exec(text);
  const areaM = re(`(\\d+)-foot(?:-radius|-wide|-long|-tall)?\\s+(${SHAPES.join('|')})`).exec(text);
  const raysM = damage && /\b(one|two|three|four|five|six|seven|eight|nine|ten|\d+)\s+(?:glowing\s+)?(darts?|bolts?|rays?|beams?|missiles?)\b/i.exec(text);
  const condition = conditionIn(text);
  const modifier = modifierIn(text);
  const tempHp = tempIn(text);
  const riderM = re(`deals?\\s+an extra\\s+(\\d+d\\d+)\\s+(?:(${TYPES})\\s+)?damage`).exec(text);
  const rider = riderM ? { dice: riderM[1], damageType: (riderM[2] || '').toLowerCase() || null } : null;
  const steps = [...String(spell.cantripUpgrade || '').matchAll(/(\d+)\s*\((\d+d\d+)\)/g)].map((m) => [Number(m[1]), m[2]]);
  return { kind: damage ? 'damage' : healing || tempHp ? 'healing' : rider ? 'rider' : condition ? 'condition' : modifier ? 'buff' : 'utility',
    modifier, tempHp, rider, id: spell.id, name: spell.name, level: spell.level,
    executable: Boolean(damage || healing || tempHp || rider || modifier || (save && condition)),
    damage, damageFlat: flat ? Number(flat) : null, damageType, projectiles: raysM ? count(raysM[1]) : null, save,
    halfOnSave: Boolean(save) && /half as much damage on a success|half as much damage on a successful|takes half damage/i.test(text),
    attackRoll: attackM ? attackM[1].toLowerCase() : /spell attack roll/i.test(text) ? 'ranged' : null,
    healing, healingAddsMod, area: areaM ? { size: Number(areaM[1]), shape: areaM[2].toLowerCase() } : null, condition,
    concentration: Boolean(spell.concentration), ritual: Boolean(spell.ritual), upcast: upcastIn(spell.higherLevel), cantripScaling: steps.length ? steps : null };
}

/* ------------------------------------------------------------------ */
/* a spell that is there                                               */
/* ------------------------------------------------------------------ */

/**
 * The form of a new spell like this one, without its name. For one of the book
 * `numbers` is spell-mechanics.json's part of that name, `effects` that of
 * effects.json and `materials` what materialsFor() says it asks for; what the
 * app knows of its numbers is to be looked over.
 */
export function copyForm(spell, { numbers, effects, materials = [] } = {}) {
  if (spell.custom) return { ...formOf(spell), name: '', dmOnly: false, look: [] };
  // What says no more than the material itself does is left out, so that it follows a change of that.
  const parts = materials.map(({ gem, n, what, ...part }) => ({ ...part, ...(gem ? { gem } : {}), ...(n > 1 ? { n } : {}), ...(materials.length > 1 ? { what } : {}) }));
  const form = formOf({ ...spell, materials: parts });
  const mech = putRight(numbers?.[spell.id], spell);
  const lays = Object.values(effects || {}).find((e) => e.spell === spell.id && !e.hidden) || null;
  intoForm(form, mech ? howFrom(mech, lays) : { words: true });
  return { ...form, name: '', dmOnly: false, look: ['how', 'lays', 'up'] };
}

/* ------------------------------------------------------------------ */
/* a whole block                                                       */
/* ------------------------------------------------------------------ */

const SCHOOL = SCHOOLS.join('|');
const LABELS = { castingTime: 'Casting Time', range: 'Range(?:/Area)?', components: 'Components?', duration: 'Duration' };
const ANY = Object.values(LABELS).join('|');
const plain = (s) => String(s || '').replace(/\*\*|__|^#+\s*/g, '').replace(/[ \t]+/g, ' ').trim();

/**
 * Pasted words as the maker's form: { form, look }. `look` names the parts that
 * the app filled in from the words, or found nothing for, and that somebody
 * still has to look at. `was` is the form as it stood: what the words do not
 * say stays as it was typed.
 */
export function readSpell(raw, was = blankForm()) {
  const lines = String(raw || '').replace(/\r/g, '').split('\n').map(plain);
  const kind = lines.findIndex((l) => re(`^(?:level \\d (?:${SCHOOL})|(?:${SCHOOL}) cantrip|\\d(?:st|nd|rd|th)[- ]level (?:${SCHOOL}))`).test(l));
  const body = lines.join('\n');
  // A duration is one line. The others may run on, in a narrow column of a book.
  const label = (name) => (name === 'duration' ? /(?:^|\n)\s*Duration\s*:\s*([^\n]*)/i : new RegExp(`(?:^|\\n)\\s*(?:${LABELS[name]})\\s*:\\s*([\\s\\S]*?)(?=\\n\\s*(?:${ANY})\\s*:|\\n\\s*\\n|\\n(?=[A-Z][^:\\n]{40,})|$)`, 'i')).exec(body);
  const parts = Object.fromEntries(Object.keys(LABELS).map((k) => [k, label(k)]));
  const found = Object.values(parts).filter(Boolean);
  const look = [];

  const rec = {};
  if (kind >= 0) {
    const head = lines[kind];
    const level = /(\d)/.exec(head);
    rec.level = /cantrip/i.test(head) ? 0 : Number(level[1]);
    rec.school = SCHOOLS.find((s) => re(`\\b${s}\\b`).test(head));
    rec.classes = CASTERS.filter((c) => re(`\\b${c}\\b`).test(head));
    rec.ritual = /\britual\b/i.test(head);
    rec.name = lines.slice(0, kind).filter(Boolean).at(-1) || '';
  } else if (found.length && lines.findIndex(Boolean) >= 0 && !new RegExp(`^(?:${ANY})\\s*:`, 'i').test(lines.find(Boolean))) rec.name = lines.find(Boolean);
  for (const [k, m] of Object.entries(parts)) if (m) rec[k] = m[1].replace(/\s+/g, ' ').trim();
  const end = Math.max(0, ...found.map((m) => m.index + m[0].length), kind >= 0 ? lines.slice(0, kind + 1).join('\n').length : 0);
  let text = body.slice(end).trim();
  const more = /(?:^|\n)\s*(Using a Higher-Level Spell Slot|At Higher Levels|Cantrip Upgrade)\s*[.:]?\s*([\s\S]*)$/i.exec(text);
  if (more) {
    text = text.slice(0, more.index).trim();
    if (/cantrip/i.test(more[1]) || rec.level === 0) rec.cantripUpgrade = more[2].replace(/\s+/g, ' ').trim();
    else rec.higherLevel = more[2].replace(/\s+/g, ' ').trim();
  }
  if (rec.level === 0 && !rec.cantripUpgrade) {
    // The 2014 book says it among the words: "... increases by 1d10 when you reach 5th level (2d10), ..."
    const grows = /(?:^|\s)(?:This|The) (?:spell|cantrip)['\u2019]s damage increases by \d+d\d+ when you reach [^.]*\([^.]*\)\.?/i.exec(text);
    if (grows) {
      text = `${text.slice(0, grows.index)}${/^\s*/.exec(grows[0])[0]}${text.slice(grows.index + grows[0].length).trimStart()}`.trim();
      rec.cantripUpgrade = grows[0].replace(/\s+/g, ' ').trim();
    }
  }
  // One line of the page is not one line of the text.
  rec.text = text.split(/\n\s*\n/).map((p) => p.replace(/\s*\n\s*/g, ' ').trim()).filter(Boolean).join('\n\n');
  if (rec.duration) rec.concentration = /concentration/i.test(rec.duration);
  if (/\britual\b/i.test(rec.castingTime || '')) rec.ritual = true;

  const read = formOf({ ...rec, level: rec.level ?? 1, components: rec.components || '', castingTime: rec.castingTime || 'Action', range: rec.range || '', duration: rec.duration || 'Instantaneous' });
  const form = { ...was, grow: { ...was.grow }, growRays: { ...was.growRays } };
  const take = (at, keys, there) => {
    if (there) for (const k of keys) form[k] = read[k];
    look.push(at);
  };
  take('name', ['name'], rec.name);
  take('level', ['level'], rec.level !== undefined);
  take('school', ['school'], rec.school);
  take('classes', ['classes'], rec.classes?.length);
  take('time', ['time', 'timeN', 'trigger', 'timeWords', 'ritual'], rec.castingTime || rec.ritual);
  take('range', ['range', 'feet', 'rangeWords'], rec.range);
  take('components', ['v', 's', 'm', 'material'], rec.components);
  const gp = /([\d,]+)\+? ?GP\b/i.exec(form.m ? form.material : '');
  if (gp) { form.part = null; form.otherParts = []; form.cost = gp[1].replace(/,/g, ''); form.used = /consumes?/i.test(form.material); form.costName = priced(form.material); }
  take('duration', ['lasts', 'lastsN', 'lastsWords', 'concentration'], rec.duration);
  take('text', ['text'], rec.text);
  if (rec.higherLevel) form.higherLevel = rec.higherLevel;
  if (rec.cantripUpgrade) form.cantripUpgrade = rec.cantripUpgrade;
  if (rec.text) look.push(...worksFromWords(form, rec.text));
  form.look = look;
  return { form, look };
}

/** How it works, read out of its words into the form. The parts somebody has to look over after that. */
function worksFromWords(form, text) {
  const mech = readMechanics({ level: Number(form.level), text, higherLevel: form.higherLevel, cantripUpgrade: form.cantripUpgrade.replace(/(\d+)(?:st|nd|rd|th) level \(/gi, '$1 (') });
  const how = howFrom({ ...mech, halfOnSave: Boolean(mech.save) && (mech.halfOnSave || halfInWords(text)) });
  intoForm(form, how);
  laid(form, text);
  if (!how.words && how.damage && /plus your spellcasting ability modifier/i.test(text)) form.addsMod = true;
  return form.who ? ['how', 'up', 'lays'] : ['how', 'up'];
}

/** Where a record of a book says it is from, in a line: the reader of PDFs gives the book and the page. */
export const sourceLine = (source) => (isObject(source) ? [source.document, source.page && `page ${source.page}`].filter(Boolean).join(', ') : String(source ?? '').trim());

/**
 * The maker's form from the record a reader of PDFs made of a spell (`row.record`
 * of the book's spell list). What the page gave stays as the reader took it:
 * its name, level, school, classes, material and the rest are not read a second
 * time out of words. How it works stands on no page, so that alone is read from
 * the text, and marked to be looked over together with what the page did not give.
 */
export function recordForm(record, missing = []) {
  const form = formOf({ ...record, source: sourceLine(record.source), custom: true });
  const gp = /([\d,]+)\+? ?GP\b/i.exec(form.m && !form.part ? form.material : '');
  if (gp) Object.assign(form, { cost: gp[1].replace(/,/g, ''), used: /consumes?/i.test(form.material), costName: priced(form.material) });
  const AT = { school: 'school', castingTime: 'time', range: 'range', components: 'components', duration: 'duration', text: 'text', classes: 'classes', level: 'level' };
  const look = (missing || []).map((k) => AT[k]).filter(Boolean);
  if (!isObject(record.how) && String(record.text || '').trim()) look.push(...worksFromWords(form, form.text));
  else if (!isObject(record.how)) look.push('how');
  return { ...form, dmOnly: false, look: [...new Set(look)] };
}

/** "a diamond worth 300+ GP, which the spell consumes" is "diamond" in a pack. */
const priced = (material) => (/(?:an?|one|the)?\s*([^,;(]*?)\s*(?:worth|costing)\b/i.exec(material)?.[1] || material).replace(/^(?:and |an? |one |the |some )+/i, '').split(' ').slice(-2).join(' ').trim();

/** The bonuses and ends that the old patterns, made for a simulator, pass over. */
function laid(form, text) {
  const ac = /\+(\d) bonus to (?:its |your |their )?(?:AC|Armor Class)/i.exec(text);
  const speed = /speed (?:increases|is increased) by (\d+) feet/i.exec(text);
  const resist = re(`resistance to (${TYPES}) damage`).exec(text);
  if (ac || speed || resist) {
    form.way ||= 'sure';
    if (form.way === 'words') form.way = 'sure';
    form.who ||= /\b(?:you|your)\b[^.]*(?:bonus to|speed|resistance)/i.test(text) && form.range === 'self' ? 'self' : 'friend';
    if (ac) [, form.ac] = ac;
    if (speed) [, form.speed] = speed;
    if (resist) form.resist = resist[1].toLowerCase();
  }
  if (!form.who) return;
  if (/repeats? the sav(?:e|ing throw)[^.]*at the end of (?:each of )?its turns|at the end of each of its turns[^.]*(?:repeats?|sav)/i.test(text)) form.ends = 'save';
  else if (/until the start of your next turn/i.test(text)) form.ends = 'start';
  else if (/until the end of your next turn/i.test(text)) form.ends = 'end';
  else if (/until the end of its next turn/i.test(text)) form.ends = 'its-end';
}
