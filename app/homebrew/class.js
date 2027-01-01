/**
 * A whole class of the table's own: read from a page, checked, and written in
 * the shape of a bundled one, so that derive() and Build read it unchanged.
 *
 * Three things a bundled class has by its name, one of the table's own says of
 * itself: its columns by level (`columns`), how it casts (`casting`), and at
 * which level its subclass is chosen (`subclassLevel`). What it can spend and
 * what it chooses from are two effects the engine has, `resource` and `choice`,
 * and finishClass() puts them on the feature that gives them.
 *
 * On the bench they lie apart, in `pools` and `lists`. An entry of a list is a
 * feature with `_list`, so that its rules are guessed and changed as any other.
 * No DOM here: class-review.js draws. It hangs into origin.js, which has the
 * bench, the save and the library line for all the kinds a hero picks in Build.
 */

import { getState, inWords, listsHere } from '../core/store.js';
import { ABILITIES, ABILITY_NAMES, SKILLS, atSteps, ownSlotsAt, parseStartingEquipment, slug, spellName, spellSlotsFor } from '../core/rules2024.js';
import { classSkills, featLevels } from '../core/feats.js';
import { fromBookPart, fromMarkdown, fromText, OF_MAGIC, plain, wordsOf } from './blocks.js';
import { digits, levelLine, levelSaid } from './levels.js';
import { choicesInOne, choiceWords, feature, featuresOf, findEdition, sectionsOf, withoutJunk } from './reader.js';
import { entries as toolsText, untag } from './read-json.js';
import { formulaProblem, isFormulaWord, validateEffect } from './effects.js';
import { acceptSuggestions } from './mapping.js';
import { abilitiesIn, benched, list, live, obj, part, quietOptions, skillsIn, title, useClass } from './origin.js';
import { mainAbilities } from '../sim/closest.js';
import { classReview } from './class-review.js';
import { reopen, stage } from './rules.js';

/** The seven a class may cast as. Pact Magic goes by the warlock's own levels and cannot be borrowed. */
export const CASTS_AS = ['bard', 'cleric', 'druid', 'paladin', 'ranger', 'sorcerer', 'wizard'];
export const MIND = { bard: 'cha', cleric: 'wis', druid: 'wis', paladin: 'cha', ranger: 'wis', sorcerer: 'cha', wizard: 'int' };
const LEVELS = Array.from({ length: 20 }, (_, i) => i + 1);
const FEATS = [4, 8, 12, 16];
/** The levels of the spells that are cast once a long rest, by a class with no slots for them. */
export const GREAT = [6, 7, 8, 9];
const ARMOUR = ['Light', 'Medium', 'Heavy'];

let fresh = 0;
const uid = () => `own-${fresh += 1}`;

/* ------------------------------------------------------------------ */
/* twenty values and their steps                                       */
/* ------------------------------------------------------------------ */

/** What one field of a column says: a number, a die as "1d6", '' for nothing. */
export function cell(value, kind) {
  const said = String(value ?? '').trim().toLowerCase();
  if (kind === 'die') { const m = /^(\d*)d(\d+)$/.exec(said); return m ? `${m[1] || 1}d${m[2]}` : ''; }
  const n = /^[+x\u00d7]?\s*(\d+)/.exec(said)?.[1];
  return n === undefined ? '' : Number(n);
}
/** Twenty values as the steps the engine reads: [[1, 2], [5, 3]]. An empty one is as the one before. */
export function stepsFrom(values, kind = 'number') {
  const out = [];
  values.forEach((v, i) => {
    const now = cell(v, kind);
    if (now !== '' && now !== (out.at(-1)?.[1] ?? (kind === 'die' ? '' : 0))) out.push([i + 1, now]);
  });
  return out;
}
export const valuesFrom = (steps) => LEVELS.map((l) => String(atSteps(steps, l) || ''));
const sameSteps = (a, b) => JSON.stringify(a) === JSON.stringify(b);

/** The word a formula knows a column by. */
export function keyOf(name) {
  const key = String(name || '').toLowerCase().replace(/[^a-z]+/g, '_').replace(/^_+|_+$/g, '');
  return !key || isFormulaWord(key) ? `${key || 'column'}_own` : key;
}
/** The columns as they are saved. */
export const columnsOn = (o) => o.columns.filter((c) => c.name.trim())
  .map((c) => ({ key: c.key || keyOf(c.name), name: c.name.trim(), kind: c.kind, steps: stepsFrom(c.values, c.kind) }));
const keyFor = (o, id) => { const c = o.columns.find((x) => x.uid === id); return c?.name.trim() ? c.key || keyOf(c.name) : null; };
const byKey = (o, key) => o.columns.find((c) => (c.key || keyOf(c.name)) === key)?.uid || '';

/* ------------------------------------------------------------------ */
/* the bench                                                           */
/* ------------------------------------------------------------------ */

const EMPTY = () => ({ id: '', kind: 'class', name: '', ruleset: '2024', sourceFile: null, custom: true, about: '', primaryAbility: '', hitDie: null, savingThrows: [],
  skills: { n: 2, from: [] }, armour: [], weaponProficiencies: '', toolProficiencies: '', startingEquipment: '', feats: [...FEATS], boon: true, subclassLevel: 3, basedOn: null,
  bookName: '', columns: [], pools: [], lists: [], style: '', great: {}, cast: { how: 'none', as: 'wizard', ability: '', pool: '', cost: null, most: '', slots: null }, spells: '' });

export const newColumn = (more = {}) => ({ uid: uid(), key: null, name: '', kind: 'number', values: LEVELS.map(() => ''), ...more });
export const newPool = (more = {}) => ({ uid: uid(), name: '', max: 'classlevel', recharge: 'long', back: 1, most: '', die: '', on: null, ...more });
export const newList = (more = {}) => ({ uid: uid(), key: null, name: '', count: '', values: LEVELS.map(() => ''), changes: 'never', on: null, ...more });
export const newEntry = (listId, more = {}) => ({ ...part('', ''), _list: listId, cost: '', needs: null, repeatable: false, prerequisite: '', suggestions: [], ...more });

/** A part of the page that was left out, with its guesses, as it goes onto the bench. */
export function benchedPart(o, f) {
  const [one] = stage({ id: 'x', name: o.name, class: null, ruleset: o.ruleset, pools: o.pools.map((p) => p.name), features: [{ ...part(f.name, f.text), level: f.level }] }).features;
  return one;
}

export const newFeature = (o) => ({ ...part('', ''), level: Math.max(1, ...o.features.filter((f) => !isEntry(f)).map((f) => Number(f.level) || 1)), suggestions: [], _edit: true });

const blank = () => ({ ...benched({ ...EMPTY(), _guess: {} }, [{ ...part('', ''), _edit: true }], (b) => stage(b)), _blank: true });

const isEntry = (f) => Boolean(f._list);
/** What an entry has on the bench beside the words and the rules of a feature. */
const entryParts = (listId, all) => all.map((e) => ({ ...part(String(e.name || ''), String(e.text || ''), e.effects ? live(e.effects) : null), _list: listId, _id: e.id || null,
  cost: String(e.cost || ''), needs: Number(e.level) > 1 ? Number(e.level) : null, repeatable: e.repeatable === true, prerequisite: String(e.prerequisite || '') }));

/** One of the library: the pools, lists and great spells are taken off the features that carry them. */
function open(saved) {
  const d = structuredClone(saved);
  const o = { ...EMPTY(), ...Object.fromEntries(['id', 'name', 'ruleset', 'sourceFile', 'about', 'primaryAbility', 'hitDie', 'savingThrows', 'weaponProficiencies', 'toolProficiencies',
    'startingEquipment', 'subclassLevel', 'basedOn', 'bookName', 'updatedAt'].filter((k) => d[k] !== undefined).map((k) => [k, d[k]])) };
  if (o.toolProficiencies === 'None') o.toolProficiencies = '';
  const skills = classSkills(d);
  o.skills = { n: skills.n, from: /choose any/i.test(d.skillChoices) ? Object.keys(SKILLS).map(title) : skills.from.map(title) };
  const worn = String(d.armorTraining || '');
  o.armour = [...ARMOUR, 'Shields'].filter((a) => new RegExp(a.replace(/s$/, ''), 'i').test(worn));
  const slots = featLevels(d);
  o.feats = slots.filter((x) => !x.boon).map((x) => x.level);
  o.boon = slots.some((x) => x.boon);
  o.columns = list(d.columns).map((c) => newColumn({ key: c.key, name: c.name, kind: c.kind, values: valuesFrom(c.steps) }));
  const entries = [];
  const features = list(d.features).map((f) => {
    const p = { ...part(f.name, f.text || ''), level: f.level };
    p.effects = live(f.effects).filter((e) => !takenUp(o, e, p, f, d, entries));
    return p;
  });
  o._lent = list(d.progression);
  o._had = list(d.columns).map((c) => ({ key: c.key, name: c.name }));
  const { castsAs, ability, points, slots: its } = obj(d.casting);
  o.cast = { ...o.cast, how: points ? 'points' : CASTS_AS.includes(castsAs) || ownSlotsAt(its, 1) ? 'as' : 'none', as: castsAs || (ownSlotsAt(its, 1) ? '' : 'wizard'), slots: ownSlotsAt(its, 1) ? slotLines(its) : null, ability: ability || '',
    pool: o.pools.find((p) => p.name === points?.pool)?.uid || '', cost: points?.cost && typeof points.cost === 'object' ? points.cost : null, most: byKey(o, points?.most) };
  const borrowed = o.cast.how === 'as' ? borrowedClass(castsAs)?.spellList : [];
  o.spells = sameNames(d.spellList, borrowed) ? '' : spellLines(d.spellList);
  const out = { ...benched(o, [...features, ...entries], (b) => reopen(b)), _saved: saved };
  return { ...out, _first: finish(out) };
}
const sameNames = (a, b) => list(a).map((s) => s.name).join('|') === list(b).map((s) => s.name).join('|');

/** An effect that the review has a place of its own for goes there. */
function takenUp(o, e, p, f, d, entries) {
  const greatLevel = GREAT.find((n) => e.key === `own:${d.id}:great-${n}` || (e.own && e.name === greatPool(n)));
  if (greatLevel) { if (e.key) { o.great[greatLevel] = String(e.count[0][0]); o._greatOn = p.id; } return true; }
  if (e.type === 'choice' && e.key === `fighting-style-${d.id}`) { o.style = String(f.level); return true; }
  if (e.type === 'resource' && e.own) {
    const pool = newPool({ name: e.name, max: e.max, recharge: e.shortRest ? 'one' : e.recharge, back: Number(e.shortRest) || 1, most: byKey(o, e.most), die: byKey(o, e.die), on: p.id });
    pool.max = byKey(o, e.max) || (typeof e.max === 'string' ? e.max : 'classlevel');
    o.pools.push(pool);
    return true;
  }
  if (e.type === 'choice' && e.from === 'class options' && String(e.key).startsWith(`own:${d.id}:`)) {
    const column = o.columns.find((c) => c.kind === 'number' && sameSteps(stepsFrom(c.values), e.count));
    const l = newList({ key: e.list, name: e.name, count: column?.uid || '', values: valuesFrom(e.count), changes: e.changes === 'rest' ? 'rest' : e.swap ? 'level' : 'never', on: p.id });
    o.lists.push(l);
    entries.push(...entryParts(l.uid, list(obj(d.options)[e.list])));
    return true;
  }
  return false;
}
const greatPool = (n) => `Great spell ${n}`;

/* ------------------------------------------------------------------ */
/* reading                                                             */
/* ------------------------------------------------------------------ */

const NUMBER = { a: 1, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6 };
const numberIn = (s) => NUMBER[String(s).toLowerCase()] ?? (Number(s) || 0);
const upper = (s) => String(s || '').trim().replace(/^[a-z]/, (c) => c.toUpperCase());
const singular = (s) => s.replace(/ies$/i, 'y').replace(/s$/i, '');
const escaped = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
/** A text cut at its full stops. One expression over all of it takes a minute where a page has none. */
const stopsOf = (text) => text.split('.');
/** Its sentences, without an end that has no full stop. */
const sentences = (text) => stopsOf(text).slice(0, -1).map((s) => `${s}.`);
/** So much of a sentence is looked through for several words at once. */
const LONGEST = 2000;

// "Armor: Light armor Weapons: Simple weapons": several facts that a book sets as one paragraph.
const RUN_ON = /\s(Hit Dice|Hit Points at \w+ Levels?|Armou?r|Weapons|Tools|Saving Throws|Skills):/g;

/** Every "label: value" of the page: a bold lead, a row of two cells, a line. */
function factsIn(blocks) {
  const out = [];
  // "Choose two from Arcana, History," and the rest of it in the next paragraph.
  const whole = (v, i) => (/(?:,|\b(?:and|or))$/i.test(v) && blocks[i + 1]?.t === 'p' && !blocks[i + 1].lead && !/^[^.\n]{0,40}:\s/.test(blocks[i + 1].text) ? `${v} ${plain(blocks[i + 1].text)}` : v);
  for (const [i, b] of blocks.entries()) {
    if (b.lead) out.push([plain(b.lead), whole(plain(b.rest || '').split(RUN_ON)[0].trim(), i)]);
    if (b.t === 'table') out.push(...b.rows.filter((r) => r.length === 2).map((r) => r.map((c) => plain(c))));
    if (b.t === 'p') {
      const lines = plain(b.text).replace(RUN_ON, '\n$1:').split('\n');
      lines.forEach((line, k) => { const m = /^([A-Z][\w' ]{2,40}?):\s+(\S.*)$/.exec(plain(line)); if (m) out.push([m[1], k === lines.length - 1 ? whole(m[2], i) : m[2]]); });
    }
  }
  return (re) => out.find(([k]) => re.test(k.trim().replace(/[:.]$/, '')))?.[1].trim().replace(/\.$/, '') || '';
}

const NOT_A_FEATURE = /^(?:hit points|proficienc(?:y|ies)|(?:starting )?equipment|class features|hit (?:point )?dic?e|quick build|creating an? .*|core .* traits|multiclass.*|becoming an? .*|as a (?:level|multiclass).*|the .* table|.* features(?: table)?|ability score (?:improvement|increase)s?|epic boon|feats?)$/i;
const DULL_COLUMN = /^(?:level|(?:class )?features?|prof(?:iciency|\.)?(?: ?bonus)?|pb|\d(?:st|nd|rd|th)?|spell slots?|slot level|[-\s]*(?:spell slots per.*)?|)$/i;

/** The level table of the page: { features: { level: [names] }, columns: [{ name, cells }], slots }. */
function levelTable(blocks) {
  for (const b of blocks) {
    if (b.t !== 'table') continue;
    let [head, ...rows] = b.rows.map((r) => r.map((c) => plain(String(c ?? '')).trim()));
    if (!head) continue;
    const lvl = head.findIndex((h) => /^(?:\w+ )?levels?$/i.test(h));
    const feat = head.findIndex((h) => /features?/i.test(h));
    if (lvl < 0 || feat < 0) continue;
    // A heading over several columns has their own names in the row below it.
    if (rows[0] && !/\d/.test(rows[0][lvl] || '')) { const under = rows[0]; head = Array.from({ length: Math.max(head.length, under.length) }, (_, i) => under[i] || head[i] || ''); rows = rows.slice(1); }
    const at = new Map(rows.map((r) => [Number(/\d+/.exec(r[lvl] || '')?.[0]), r]).filter(([n]) => n >= 1 && n <= 20));
    if (at.size < 3) continue;
    const features = Object.fromEntries([...at].map(([n, r]) => [n, (r[feat] || '').split(/,(?![^(]*\))|;|\n/).map((s) => s.trim()).filter((s) => /\w/.test(s))]));
    const columns = head.map((name, i) => ({ name, i })).filter(({ name, i }) => i !== lvl && i !== feat && !DULL_COLUMN.test(name))
      .map(({ name, i }) => ({ name: title(name.toLowerCase()).replace(/^\w/, (c) => c.toUpperCase()), cells: LEVELS.map((n) => at.get(n)?.[i] ?? ''), missing: LEVELS.filter((n) => !at.has(n)) }));
    dropBonus(head, columns);
    return { features, columns, ...slotsIn(head, at) };
  }
  return null;
}

/** The columns "1st", "2nd" ... of a table whose rows are `at`: { slots: the highest level of one, slotRows, missing }. */
function slotsIn(head, at) {
  const slotAt = head.map((h, i) => [Number(/^(\d)(?:st|nd|rd|th)?$/.exec(h)?.[1]) || 0, i]).filter(([n]) => n);
  const slotRows = LEVELS.map((l) => { const row = []; for (const [n, i] of slotAt) row[n - 1] = Number(/\d+/.exec(at.get(l)?.[i] ?? '')?.[0]) || 0; return Array.from(row, (n) => n || 0); });
  return { slots: Math.max(0, ...slotAt.map(([n]) => n)), slotRows, missing: LEVELS.filter((n) => !at.has(n)) };
}

/**
 * A table of spell slots that stands apart from the level table: a level in its first column, "1st", "2nd" ... over the others, and no features. A
 * subclass further down may have one too, so it is taken only from before the first feature, or from under the class's own
 * name: "Kettler Spell Slots". Null without one.
 */
function slotTable(all, name) {
  const words = (b) => String(b.lead || b.text || '').trim();
  const first = all.findIndex((b) => b.t !== 'table' && /^(?:level \d+\b|\d+(?:st|nd|rd|th)[- ]level)\s*[:.\u2013\u2014-]|\(level \d+\)$/i.test(words(b)));
  const titled = new RegExp(`^${escaped(String(name || '').trim())} spell slots?\\b`, 'i');
  const blocks = all.filter((b, i) => i < first || (name && (titled.test(words(b)) || (i && titled.test(words(all[i - 1]))))));
  const tables = blocks.filter((b) => b.t === 'table').map((b) => b.rows.map((r) => r.map((c) => plain(String(c ?? '')).trim())));
  // In plain text it is words in a row: "Level 1st 2nd 1 2 - 2 3 -".
  const loose = blocks.filter((b) => b.t !== 'table').map((b) => b.text || '').join(' ').trim().split(/\s+/);
  loose.forEach((w, at) => {
    if (!/^level$/i.test(w)) return;
    let wide = 1;
    while (/^\d(?:st|nd|rd|th)$/.test(loose[at + wide] || '')) wide += 1;
    const rows = [loose.slice(at, at + wide)];
    for (let i = at + wide, was = 0; wide > 1; i += wide) {
      const row = loose.slice(i, i + wide);
      if (row.length < wide || !row.every((c, n) => (n ? /^(?:\d{1,2}|[-\u2013\u2014])$/ : /^\d{1,2}(?:st|nd|rd|th)?$/).test(c)) || parseInt(row[0], 10) <= was) break;
      was = parseInt(row[0], 10);
      rows.push(row);
    }
    tables.push(rows);
  });
  for (const [head = [], ...rows] of tables) {
    if (!/^(?:\w+ )?levels?$/i.test(head[0] || '') || head.slice(1).some((h) => !/^\d(?:st|nd|rd|th)?$/.test(h)) || head.length < 2) continue;
    const at = new Map(rows.map((r) => [Number(/\d+/.exec(r[0] || '')?.[0]), r]).filter(([n]) => n >= 1 && n <= 20));
    if (at.size >= 3) return slotsIn(head, at);
  }
  return null;
}
/** Twenty rows of slots as lines to write in, "3: 4, 2" for level 3: a level that says the same as the one before it is left out. */
export const slotLines = (table) => LEVELS.map((l) => [l, ownSlotsAt(table, l).join(', ') || '0']).filter(([l, s], i, all) => !i || all[i - 1][1] !== s).map(([l, s]) => `${l}: ${s}`).join('\n');
/** Those lines as twenty rows, with `wrong` for a line that is none. A level that is not named has what the one before it has. */
export function slotsSaid(text) {
  const at = new Map();
  let wrong = null;
  for (const line of String(text || '').split('\n').map((l) => l.trim()).filter(Boolean)) {
    const m = /^(?:level\s*)?(\d{1,2})\s*:\s*(\d{1,2}(?:\s*[, ]\s*\d{1,2}){0,8})$/i.exec(line);
    if (!m || m[1] < 1 || m[1] > 20) { wrong ||= line; continue; }
    at.set(Number(m[1]), m[2].split(/[\s,]+/).map(Number));
  }
  let now = [];
  const rows = LEVELS.map((l) => { now = at.get(l) || now; return [...now]; });
  return { rows: LEVELS.map((l) => ownSlotsAt(rows, l)), wrong };
}

/** The proficiency bonus under half its name ("Bonus") or another one, where no column is headed as that. */
function dropBonus(head, columns) {
  if (head.some((h) => /^(?:prof|pb$)/i.test(h))) return;
  const at = columns.findIndex((c) => /^bonus$/i.test(c.name));
  const by = at >= 0 ? at : columns.findIndex((c) => c.cells.some((x) => /^\+/.test(x)) && c.cells.every((x, i) => !/\d/.test(x) || Number(/\d+/.exec(x)[0]) === 2 + Math.floor(i / 4)));
  if (by >= 0) columns.splice(by, 1);
}

/** An entry as a page writes it: "Glow (5 sparks)" with "Prerequisite: 5th level" before its text. */
function entryFrom(listId, name, text) {
  const cost = /\s*\(([^)]*\d[^)]*)\)\s*$/.exec(name);
  const need = /^\W*[Pp]re-?requisites?\s*:\s*([^\n.]+?)(?:[.\n*_]+\s*|\s(?=(?:You|Your|The|When|Whenever|While|As|This|Once)\b|An? [a-z]))/.exec(text) || /^\W*\(?pre-?requisites?\s*:\s*([^)]+)\)\s*/i.exec(text);
  const level = Number(/level (\d+)|(\d+)(?:st|nd|rd|th)[- ]level/i.exec(need?.[1] || '')?.slice(1).find(Boolean)) || null;
  const only = need && /^\W*(?:level \d+\+?|\d+(?:st|nd|rd|th)[- ]level(?: \w+){0,3})\W*$/i.test(need[1]);
  return newEntry(listId, { name: name.replace(cost?.[0] || '', '').trim(), text: need ? text.slice(need[0].length).trim() : text, cost: cost?.[1] || '',
    needs: level > 1 ? level : null, prerequisite: need && !only ? need[1].trim() : '', repeatable: /\b(?:more than once|multiple times)\b/i.test(text) && !/n[o']t .{0,30}more than once/i.test(text) });
}

/**
 * Of several lists the one that things under this title belong to: "Greater Runes"
 * are for "Greater Rune" and "Glass Runes" for "Rune". The longest name that is
 * all in the title comes first, then the one with the most of its last words.
 */
function listFor(under, stems) {
  const words = (s) => String(s || '').toLowerCase().replace(/(?: (?:options|list|descriptions))$/, '').split(/[^\p{L}\p{N}']+/u).filter(Boolean).map(singular);
  const [title, all] = [words(under), stems.map(words)];
  const rated = all.map((stem) => {
    let n = 0;
    while (n < stem.length && n < title.length && stem.at(-1 - n) === title.at(-1 - n)) n += 1;
    return n && n === stem.length ? 100 + n : n;
  });
  const most = Math.max(0, ...rated);
  return most ? stems[rated.indexOf(most)] : null;
}

/** The things to choose from under a name, or under several ("Loud Knacks", "Quiet Knacks"): headings below it, or the bold names in its text. `stems` are the names of all the lists there are. */
function entriesOf(sections, features, stem, listId, stems = [stem]) {
  const last = stem.split(' ').pop();
  const like = new RegExp(`^(?:[\\w']+ )?${escaped(last)}(?:s|es)?(?: (?:options|list|descriptions))?$`, 'i');
  const out = [];
  for (const [i, s] of sections.entries()) {
    if (!like.test(s.name) || listFor(s.name, stems) !== stem) continue;
    let end = i + 1;
    while (end < sections.length && sections[end].level > s.level) end += 1;
    const inside = sections.slice(i + 1, end);
    const top = Math.min(...inside.map((x) => x.level));
    const heads = inside.filter((x) => x.level === top);
    if (heads.length > 1) {
      out.push(...heads.map((h) => {
        const to = inside.slice(inside.indexOf(h) + 1).findIndex((x) => x.level === top);
        const own = inside.slice(inside.indexOf(h), to < 0 ? undefined : inside.indexOf(h) + 1 + to);
        return { ...entryFrom(listId, h.name, own.flatMap((x, k) => [...(k ? [`**${x.name}.**`] : []), ...x.body.map(wordsOf)]).join('\n\n')), _said: h.name, _under: s.name };
      }));
      continue;
    }
    const leads = s.body.filter((b) => b.lead);
    if (leads.length > 1) out.push(...leads.map((b) => ({ ...entryFrom(listId, plain(b.lead), String(b.rest || '')), _in: s.name })));
  }
  if (out.length || listFor(last, stems) !== stem) return out;
  // No heading over them, and each is named for what it is: "Knack of Glass", "Knack of Rain".
  const each = sections.filter((s) => new RegExp(`^${escaped(last)}(?: of |: )\\S`, 'i').test(s.name));
  return each.length < 3 ? [] : each.map((s) => ({ ...entryFrom(listId, s.name, s.body.map(wordsOf).join('\n\n')), _said: s.name }));
}

/**
 * What the splitter cut out of the class into a list of its own, under a title
 * such as "Emberwright Sigils", for the list of the column "Sigils Known".
 */
function fromTheBook(options, stem, listId, had, stems = [stem]) {
  const like = new RegExp(`\\b${escaped(stem.split(' ').pop())}(?:s|es)?$`, 'i');
  const here = new Set(had.map((e) => slug(e._said || e.name)));
  return options.filter((x) => like.test(String(x.of || '').trim()) && listFor(String(x.of).trim(), stems) === stem && !here.has(slug(x.title))).map((x) => ({ ...entryFrom(listId, x.title, String(x.text).trim()), _said: x.title }));
}
/** A feature's text of the splitter's as the bench has it. */
const inBlocks = (text) => fromMarkdown(text).map(wordsOf).join('\n\n').replace(/\n\n(?=\u2022 )/g, '\n').trim();

/** The features the splitter told by their titles and that were not found by reading the words again, and the levels it had where the words give none. */
function fromTheRecord(record, features) {
  const out = [...features];
  for (const r of list(record.features).filter((x) => x?.name && Number(x.level) >= 1 && !NOT_A_FEATURE.test(x.name))) {
    const f = out.find((x) => bareName(x.name) === bareName(r.name));
    if (f) { if (f._guess) { f.level = Number(r.level); delete f._guess; } continue; }
    const text = inBlocks(r.text || '');
    if (!text) continue;
    // "Cantrips" and its like are a part of Spellcasting, also where the splitter or the level table lists them.
    const magic = OF_MAGIC.test(r.name) && out.find((x) => MAGIC.test(x.name));
    if (magic) { if (!slug(magic.text).includes(slug(text))) magic.text = `${magic.text}\n\n**${r.name}.** ${text}`; continue; }
    // It was taken for a part of the one before it: there it goes, or it would count twice.
    for (const x of out) x.text = x.text.replace(`**${r.name}.** ${text}`, '').replace(`**${r.name}**\n\n${text}`, '').trim();
    out.push(feature(r.name, text, Number(r.level)));
  }
  return out.filter((f) => f.text.trim()).map((f, i) => ({ f, i })).sort((a, b) => a.f.level - b.f.level || a.i - b.i).map((x) => x.f);
}

/** The facts of the splitter's record, where the words gave none. */
function factsOfRecord(o, record) {
  o.hitDie ||= [6, 8, 10, 12].find((n) => String(n) === /\d+$/.exec(String(record.hitDie || ''))?.[0]) || null;
  if (!o.savingThrows.length) o.savingThrows = abilitiesIn(list(record.savingThrows).join(', ')).slice(0, 2);
  const skills = String(record.skillChoices || '');
  if (!o.skills.from.length && skillsIn(skills).length) {
    const n = numberIn(/\bchoose\s+(?:any\s+)?(\w+)/i.exec(skills)?.[1]);
    o.skills = { n: n || o.skills.n, from: skillsIn(skills) };
    if (n) delete o._guess.skills;
  }
  if (!o.armour.length) o.armour = armourIn(String(record.armorTraining || ''));
  for (const k of ['weaponProficiencies', 'toolProficiencies']) if (!o[k] && record[k] && !/^none$/i.test(record[k])) o[k] = upper(record[k]);
}

const MAGIC = /^(?:spell ?casting|pact magic)$/i;
/** "Cantrips" and "Spell Slots" under Spellcasting are parts of it. As titles of their own each would be a feature, by the levels of the spells in its words. */
function magicInOne(blocks) {
  let magic = false;
  let part = null;
  const out = [];
  for (const b of blocks) {
    if (b.t === 'h') {
      part = magic && OF_MAGIC.test(b.text) ? b.text : null;
      if (part) continue;
      magic = MAGIC.test(b.text.trim());
    }
    const lead = part && b.t === 'p' && !b.lead ? `${part}. ` : '';
    if (part && !lead) out.push({ t: 'p', text: part });
    part = null;
    out.push(lead ? { ...b, text: lead + b.text } : b);
  }
  return out;
}

/** What was found, on the bench: a page, a file of this app, a part of a PDF book, or a class of 5etools. */
function read(found) {
  const meta = found._part?.meta || found._meta || {};
  if (found._json?.kind === 'class') return readOurs(found._json, meta);
  if (found._json) return readTools(found, meta);
  const row = found._row && String(found._row.text || '');
  // Of a part of a PDF book: what the splitter made of it, and what lies beside it in the book.
  const record = obj(found._row?.record);
  const options = list(found._options).filter((x) => x?.title && x.text);
  const told = found._part ? null : fromBookPart(row, { names: list(record.features).map((f) => String(f?.name || '')), under: options.map((x) => String(x.title)) });
  const blocks = magicInOne(found._part?.blocks || told || (/\*\*|^#/m.test(row) ? fromMarkdown(row) : fromText(row)));
  const table = levelTable(blocks);
  // What the table or the splitter names as a feature is no choice of the one above it.
  const own = new Set([...Object.values(table?.features || {}).flat(), ...list(record.features).map((f) => f?.name || '')].map(bareName));
  const { list: sections, kept: choices } = choicesInOne(withoutJunk(sectionsOf(blocks)), { flat: Boolean(told), ends: (n) => NOT_A_FEATURE.test(n) || own.has(bareName(n)) });
  const all = blocks.map((b) => (b.t === 'h' ? b.text : plain(wordsOf(b)))).join('\n');
  // Its subclasses go on calling it what the book does (bookName), whatever the DM calls it here.
  const o = { ...EMPTY(), name: found.name || '', bookName: found.name || '', sourceFile: meta.filename || null, _guess: {}, _warn: [] };
  o.ruleset = /\bhit point die\b|\bcore .{2,30} traits\b/i.test(all) ? '2024' : findEdition(all);
  if (!table) o._warn.push(...choices.map(choiceWords));
  twoInOne(o, all);
  readFacts(o, factsIn(blocks), all, sections);
  factsOfRecord(o, record);
  readLevels(o, table, [...sections.map((s) => ({ name: s.name, level: s.said || levelLine(s.body[0]?.text || ''), text: s.body.map(wordsOf).join('\n') })), ...list(record.features)], found._begins);
  const { features } = featuresOf(sections, { cls: null, ruleset: o.ruleset, start: 1 });
  let kept = features.filter((f) => !NOT_A_FEATURE.test(f.name) && !/^spell ?casting ability$/i.test(f.name) && f.text.trim());
  kept = fromTheRecord(record, kept);
  o.pools = readPools(o, sections, kept, all);
  const entries = readLists(o, sections, kept, all, options);
  const names = new Set(entries.map((e) => slug(e._said || e.name)));
  // The heading over them, with nothing but them below it.
  const over = (f) => entries.filter((e) => e._under === f.name && f.text.includes(e.name)).length > 1;
  kept = kept.filter((f) => !names.has(slug(f.name)) && !over(f));
  for (const e of entries.filter((x) => x._in)) {
    const f = kept.find((x) => x.name === e._in);
    if (f) f.text = f.text.replace(new RegExp(`(?:\\n\\n)?(?:\\u2022 )?\\*{0,2}${escaped(e.name)}[^\\n]*?[.:]?\\*{0,2}[.:]?\\s*${escaped(e.text).slice(0, 4000)}`), '').trim();
  }
  o._left = [];
  o._read = true;
  if (found._subs) {
    const over = headOfSubclasses(o, sections, kept);
    if (over) { kept = kept.filter((f) => f !== over); o._left = [over]; }
  }
  const loose = options.filter((x) => !names.has(slug(x.title)) && !kept.some((f) => plain(f.text).includes(plain(x.title)) || bareName(f.name) === bareName(x.title)));
  if (loose.length) {
    const from = [...new Set(loose.map((x) => String(x.of || '')).filter(Boolean))];
    o._warn.push(`The book has ${loose.length} more to choose from${from.length ? ` under ${inWords(from.slice(0, 4))}` : ''}, and they are in no list here: ${inWords(loose.slice(0, 6).map((x) => x.title))}${loose.length > 6 ? ` and ${loose.length - 6} more` : ''}. Read them in the library, and add a list for them if a hero chooses.`);
  }
  if (table) {
    // The page of a class often goes on with its subclasses. The table says what is the class's own.
    const named = Object.values(table.features).flat();
    const exact = (f) => named.some((n) => bareName(n) === bareName(f.name));
    const its = kept.filter((f) => exact(f) || named.some((n) => alike(n, f.name) && !kept.some((x) => bareName(x.name) === bareName(n))));
    if (its.length > 2) { o._left.push(...kept.filter((f) => !its.includes(f))); kept = its; }
  }
  o._table = table?.features || null;
  readCasting(o, all, table?.slots ? table : { ...table, ...slotTable(blocks, found.name) });
  o._pools = o.pools.map((p) => p.name);
  const guessed = new Map(kept.map((f) => [f.name, f._guess]));
  const parts = [...kept.map((f) => ({ ...f, ...part(f.name, f.text), level: f.level, costs: f.costs })), ...entries];
  styleIn(o, kept);
  const out = benched(o, parts, (b) => stage(b));
  if (o.cast.how === 'none' && !o._warn.some((w) => /Pact Magic/.test(w)) && (o._mind || givesSpells(out))) out._guess.cast = true;
  for (const f of out.features) if (!isEntry(f) && guessed.get(f.name)) f._guess = true;
  return quietOptions(out, choices);
}
/**
 * The title over the subclasses stands last on the page of a class whose subclasses were cut out of it: "Lantern Oaths"
 * after a feature "Lantern Oath", "Soot Reaver Orders", "Guard Subclasses". It is no feature. Null when the last title is one.
 */
function headOfSubclasses(o, sections, kept) {
  const last = kept.find((f) => f.name === sections.at(-1)?.name);
  if (!last) return null;
  if (/\bsub-?classes\b/i.test(last.name)) return last;
  if (!last._guess) return null;
  const words = (s) => bareName(s).split('-');
  const many = words(last.name).filter((w) => /[^s]s$/.test(w)).map(singular);
  // The feature that sends a hero to them comes at the level of the subclass, and at 3 at the latest.
  const gives = /\byou (?:gain|can|have|learn)\b/i.test(last.text);
  const sends = kept.some((f) => f !== last && (f.level === o.subclassLevel || (f.level <= 3 && !gives)) && many.includes(words(f.name).at(-1)));
  const [mine, its] = [words(o.name), words(last.name)];
  const named = its.length === mine.length + 1 && mine.every((w, i) => w === its[i]) && many.includes(singular(its.at(-1)));
  return sends || (named && !gives) ? last : null;
}
/** The splitter cuts the classes of a book apart. Where it could not, their features are one list here, and that is said. */
function twoInOne(o, all) {
  const names = [...new Set([...all.matchAll(/\bhit (?:dice|die)\W{0,8}\d*d\d+ per ([\p{L}'\u2019 -]{2,30}?) levels?\b/giu)].map((m) => m[1].toLowerCase().replace(/^the /, '')))];
  const facts = (re) => (all.match(re) || []).length;
  if (names.length > 1 || (facts(/^\W*hit (?:dice|die)\W{0,3}[:.]/gim) > 1 && facts(/^\W*saving throws?\W{0,3}[:.]/gim) > 1)) {
    o._warn.unshift(`${names.length > 2 ? `${names.length} classes` : 'Two classes'} seem to stand in this text${names.length > 1 ? `: ${inWords(names.map((n) => title(n)))}` : ''}. The facts are those of the first, and the features of all are in one list. Take out what is not of this class.`);
  }
}
/** A feature that is called for it gives a fighting style, at its level. */
function styleIn(o, features) {
  const f = features.find((x) => /^fighting styles?$/i.test(x.name.trim()));
  if (f) o.style = String(f.level);
}
const givesSpells = (o) => o.features.some((f) => (f.suggestions || []).some((s) => s.effect?.type === 'always_prepared_spells'));
/** A table and its headings call one thing nearly the same: "Great Engine (6th level)" and "Great Engines". */
function alike(a, b) {
  const [x, y] = [a, b].map((n) => bareName(n).split('-').map(singular));
  return x.join() === y.join() || (x.length > 1 && y.length > 1 && x.slice(0, 2).join() === y.slice(0, 2).join());
}
const bareName = (name) => slug(String(name).replace(/\s*\([^)]*\)\s*$/, '').replace(/['\u2019]/g, ''));

const armourIn = (said) => [...ARMOUR, 'Shields'].filter((a) => new RegExp(a.replace(/s$/, ''), 'i').test(said) || (a !== 'Shields' && /\ball armou?r\b/i.test(said)));

function readFacts(o, fact, all, sections) {
  const text = (re) => fact(re);
  o.hitDie = Number(/hit (?:point )?(?:dice|die)\W{0,8}(?:1?d)(6|8|10|12)\b/i.exec(all)?.[1] || /\bd(6|8|10|12)\b/i.exec(text(/^hit (?:point )?dic?e$/i))?.[1]) || null;
  o.savingThrows = abilitiesIn(text(/^saving throws?(?: proficienc\w+)?$/i)).slice(0, 2);
  o.primaryAbility = text(/^primary abilit(?:y|ies)$/i);
  if (!o.primaryAbility) {
    // "Strength should be your highest ability score", of its quick build: said as advice, so it is marked as a guess.
    const advice = stopsOf(all).find((s) => /\bhighest (?:ability )?score\b/i.test(s)) || '';
    const best = abilitiesIn(advice.slice(0, advice.search(/\bhighest (?:ability )?score\b/i) + 1));
    if (best.length) { o.primaryAbility = best.map((a) => ABILITY_NAMES[a]).join(', ').replace(/, (\w+)$/, ' or $1'); o._guess.primaryAbility = true; }
  }
  const skills = text(/^skills?(?: proficienc\w+)?$/i);
  const n = numberIn(/\bchoose\s+(?:any\s+)?(\w+)/i.exec(skills)?.[1]);
  const from = skillsIn(skills);
  o.skills = { n: n || 2, from: from.length || !/\bany\b/i.test(skills) ? from : Object.keys(SKILLS).map(title) };
  if (!n) o._guess.skills = true;
  const armour = text(/^armou?r(?: training| proficienc\w+)?$/i);
  o.armour = armourIn(armour);
  const none = (s) => (/^none$/i.test(s) ? '' : upper(s));
  o.weaponProficiencies = none(text(/^weapons?(?: proficienc\w+| training)?$/i));
  o.toolProficiencies = none(text(/^tools?(?: proficienc\w+)?$/i));
  const kit = sections.find((s) => /^(?:starting )?equipment$/i.test(s.name));
  o.startingEquipment = text(/^(?:starting )?equipment$/i) || (kit ? kit.body.map((b) => plain(wordsOf(b))).join('\n').trim() : '');
}

const COUNTED = /\b(?:fourth|sixth|eighth|tenth|twelfth|fourteenth|sixteenth|eighteenth|nineteenth)\b/gi;
/** "At 4th, 8th, and 12th level", "levels 4, 8 and 12": two or more in a row. */
const ROW_OF_LEVELS = /\b\d{1,2}(?:st|nd|rd|th)(?:[- ]levels?)?(?:,|,? and) (?:\d{1,2}(?:st|nd|rd|th)(?:[- ]levels?)?(?:,|,? and) )*\d{1,2}(?:st|nd|rd|th)[- ]levels?\b|\blevels \d{1,2}(?:,|,? and) \d/i;
/**
 * "When you reach 4th level, and again at 8th, 12th, 16th and 19th level": the levels of the feats, from the
 * feature that gives them, as { levels, guess }. "You gain this feature again at levels 8, 12, and 16" counts
 * on from the level of the feature itself. Where nobody says that one, it is a guess.
 */
function featsSaid(parts) {
  // "Feat of Strength" gives none, and where a class has both titles, the higher scores say it.
  const called = (re) => parts.filter((p) => re.test(plain(String(p?.name || '')).replace(/\s*\([^)]*\)\s*$/, '')));
  const feats = [...called(/^ability score (?:improvement|increase)s?\b/i), ...called(/^feats?$/i)];
  for (const { name, level, text } of feats) {
    const said = digits(plain(String(text || '')).replace(COUNTED, (w) => digits(`${w} level`).split(' ')[0]));
    // The one sentence that counts them. "Above 20" and "by 2" are no levels, and neither is one level alone.
    const lines = said.split(/(?<=[.!?])\s/);
    const run = lines.find((s) => /\bagain\b/i.test(s) && /\blevels?\b/i.test(s)) || lines.find((s) => ROW_OF_LEVELS.test(s)) || '';
    const levels = [...run.matchAll(/\b(\d{1,2})(?:st|nd|rd|th)\b/g)].map((m) => Number(m[1]));
    const plainly = levels.length ? levels : [...(/\blevels? \d.*/i.exec(run)?.[0].matchAll(/(?<=\blevels? |, |\band |\bat )(\d{1,2})\b/g) || [])].map((m) => Number(m[1]));
    const sound = [...new Set(plainly)].filter((n) => n >= 1 && n <= 20).sort((a, b) => a - b);
    if (!sound.length) continue;
    const at = run.search(/\bagain\b/i);
    // "At 4th, 8th and 12th level" names them all.
    if (at < 0) return { levels: sound };
    const before = run.slice(0, at);
    if (/\blevels? \d|\b\d{1,2}(?:st|nd|rd|th)\b/i.test(before)) { if (sound.length > 1) return { levels: sound }; continue; }
    const same = (x) => bareName(x?.name) === bareName(name) && Number(x.level) >= 1;
    const first = [level, parts.find(same)?.level, levelSaid(said.slice(0, said.indexOf(run)))].map(Number).find((n) => n >= 1 && n < sound[0]);
    return { levels: [...new Set([first || FEATS[0], ...sound])].sort((a, b) => a - b), guess: !first };
  }
  return null;
}

/** `begins` is the lowest level at which a subclass of the same book gives something: a good guess, and marked as one. */
function readLevels(o, table, parts = [], begins = null) {
  const said = featsSaid(parts);
  if (begins >= 1 && begins <= 3) o.subclassLevel = begins;
  const tells = (re) => parts.some((p) => re.test(String(p?.name || '')));
  const asSaid = () => {
    if (!said || said.guess) o._guess.feats = true;
    // A class of 2014 has no boon that nobody told of.
    if (!said && o.ruleset === '2014') o.boon = tells(/^epic boon\b/i);
    // The rules of 2024 give a boon at 19, and say so under a title of its own.
    if (said) Object.assign(o, { feats: said.levels, boon: !said.levels.includes(19) && (o.ruleset === '2024' || tells(/^epic boon\b/i)) });
  };
  if (!table) {
    asSaid();
    o._guess.subclassLevel = true;
    return;
  }
  const rises = Object.entries(table.features).filter(([, names]) => names.some((n) => /ability score (?:improvement|increase)|^feat$/i.test(n))).map(([n]) => Number(n));
  if (rises.length) { o.feats = rises; o.boon = Object.values(table.features).flat().some((n) => /epic boon/i.test(n)); } else asSaid();
  const first = Object.entries(table.features).find(([, names]) => names.some((n) => /\bsubclass\b|\barchetype\b|\bspeciali[sz]ation\b/i.test(n) || /^(?!ability score).+ feature$/i.test(n)))?.[0];
  if (Number(first) <= 3) o.subclassLevel = Number(first); else o._guess.subclassLevel = true;
  for (const c of table.columns) {
    const said = c.cells.filter((x) => /\w/.test(x));
    const kind = said.length && said.every((x) => /^\d*d\d+$/i.test(x)) ? 'die' : 'number';
    if (!said.length) continue;
    if (!said.every((x) => cell(x, kind) !== '')) { o._warn.push(`The column "${c.name}" holds words and no numbers, so it is not counted.`); continue; }
    o.columns.push(newColumn({ key: keyOf(c.name), name: c.name, kind, values: c.cells.map((x) => String(cell(x, kind))), _read: true }));
    const gap = c.missing.find((n) => n > 1);
    if (gap) o._warn.push(`The table has no value of "${c.name}" for level ${gap}. The one before it is used.`);
  }
}

const LIMIT = /\b(?:limit|maximum|max|at once)\b/i;
const KNOWN = /\bknown$|^known\b/i;
const PREPARED = /^(?:prepared spells|spells prepared|spells known)$/i;
const SPELL_COLUMN = /^(?:cantrips(?: known)?|prepared spells|spells prepared|spells known)$/i;

const HOW_MANY = /\b(all|every|one|two|three|four|five|six|an? expended|(?<!level )\d+)\b|\b(short)\b|\blong\b/gi;
/** When a pool is full again, from the sentences about it that name a rest: one back on a short one and all on a long one is a way of its own. */
function comesBack(sentences) {
  let short = false;
  for (const s of sentences) {
    const said = [...s.matchAll(HOW_MANY)].map((m) => ({ n: m[1]?.toLowerCase(), short: Boolean(m[2]) }));
    const at = said.findIndex((x) => x.short);
    if (at < 0) continue;
    short = true;
    // "Regain one on a short rest, and all on a long one", or "after a short rest you regain one".
    const many = said[0].n ? said.slice(0, at).findLast((x) => x.n) : said[at + 1];
    const n = !many?.n || /^(?:all|every)$/.test(many.n) ? 0 : /^an? /.test(many.n) ? 1 : numberIn(many.n);
    if (n) return { recharge: 'one', back: n };
  }
  return { recharge: short ? 'short' : 'long' };
}

/** The columns that say how much there is to spend, each a pool with the rest its words name. */
function readPools(o, sections, features, all) {
  const out = [];
  const first = (s) => singular(s.toLowerCase().split(' ')[0]);
  for (const c of [...o.columns]) {
    if (c.kind !== 'number' || LIMIT.test(c.name) || KNOWN.test(c.name) || SPELL_COLUMN.test(c.name)) continue;
    const bare = singular(c.name.replace(/\s+(?:points?|dice|die|uses?)$/i, ''));
    const spent = new RegExp(`\\b(?:spend|expend|regain|spent|expended|uses?)\\b[^.]{0,80}\\b${escaped(bare)}`, 'i').test(all) || /\b(?:points?|dice|uses)$/i.test(c.name);
    if (!spent || (!/\b(?:points?|dice|uses)$/i.test(c.name) && entriesOf(sections, features, singular(c.name), '').length > 2)) continue;
    const steps = stepsFrom(c.values);
    const asLevel = steps.every(([l, n]) => l === n) && steps.length === 20;
    const back = sentences(all).filter((s) => /\brest\b/i.test(s)).filter((s) => new RegExp(`\\b${escaped(bare)}`, 'i').test(s));
    out.push(newPool({ name: c.name, max: asLevel ? 'classlevel' : c.uid, ...comesBack(back),
      most: o.columns.find((x) => LIMIT.test(x.name) && first(x.name) === first(c.name))?.uid || '', die: o.columns.find((x) => x.kind === 'die' && first(x.name) === first(c.name))?.uid || '', _read: back.length > 0 }));
    if (asLevel) o.columns = o.columns.filter((x) => x !== c);
  }
  return out;
}

/** The columns that say how many are known, each a list with what the page has under its name. */
function readLists(o, sections, features, all, options = []) {
  const out = [];
  const stemOf = (c) => singular(c.name.replace(/\s*\bknown\b\s*/i, '').trim());
  const numbers = o.columns.filter((c) => c.kind === 'number' && !SPELL_COLUMN.test(c.name));
  const known = numbers.filter((c) => KNOWN.test(c.name)).map(stemOf);
  // Without the word "known" it takes a part of the page by that name with things to choose from.
  const counts = (c) => {
    const [stem, beside] = [stemOf(c), [...known, stemOf(c)]];
    return !LIMIT.test(c.name) && !o.pools.some((p) => p.max === c.uid) && [...entriesOf(sections, features, stem, '', beside), ...fromTheBook(options, stem, '', [], beside)].length > 2;
  };
  const lists = numbers.filter((c) => KNOWN.test(c.name) || counts(c));
  const stems = lists.map(stemOf);
  for (const c of lists) {
    const stem = stemOf(c);
    const l = newList({ key: slug(c.name.replace(/\s*\bknown\b\s*/i, '')), name: stem, count: c.uid });
    const about = sentences(all).filter((s) => /\b(?:replace|swap)\b/i.test(s)).filter((s) => new RegExp(`\\b${escaped(stem)}`, 'i').test(s));
    l.changes = about.some((s) => /\blong rest\b/i.test(s)) ? 'rest' : about.some((s) => /\blevel\b/i.test(s)) ? 'level' : 'never';
    const onPage = entriesOf(sections, features, stem, l.uid, stems);
    const entries = [...onPage, ...fromTheBook(options, stem, l.uid, onPage, stems)];
    o.lists.push(l);
    out.push(...entries);
    if (!entries.length) o._warn.push(`Nothing was found to choose from for "${stem}". Add each one below.`);
    // "You learn two more at 6th level" beside a table that says something else.
    const f = features.find((x) => slug(x.name).startsWith(slug(stem)));
    for (const m of (f?.text || '').matchAll(/\b(\w+) (?:additional|more|new|other)\b[^.]{0,60}?\b(\d+)(?:st|nd|rd|th)[- ]level/gi)) {
      const [n, level] = [numberIn(m[1]), Number(m[2])];
      const now = atSteps(stepsFrom(c.values), level);
      if (n && level > 1 && now - atSteps(stepsFrom(c.values), level - 1) !== n) o._warn.push(`The table says ${now} for "${c.name}" at level ${level} and the words say ${n} more. The table is used.`);
    }
  }
  return out;
}

function readCasting(o, all, table) {
  const said = /\b(strength|dexterity|constitution|intelligence|wisdom|charisma)\b(?: modifier)? is your (?:[\w-]+ )*?(?:spell ?casting )?ability\b/i.exec(all)?.[1]
    || /\b8 \+ (?:your )?(?:proficiency bonus \+ (?:your )?(\w+) modifier|(\w+) modifier \+ (?:your )?proficiency bonus)/i.exec(all)?.slice(1).find(Boolean)
    || /\b(\w+) (?:modifier )?as (?:your|the) spell ?casting ability\b/i.exec(all)?.[1];
  o.cast.ability = ABILITIES.find((a) => ABILITY_NAMES[a].toLowerCase() === String(said || '').toLowerCase()) || '';
  // A save DC alone is no magic.
  if (/\bspell ?casting ability\b/i.test(all) && o.cast.ability) o._mind = o.cast.ability;
  if (/\bpact magic\b/i.test(all)) o._warn.push('The page speaks of Pact Magic. It is set to "It does not cast": choose another way, or leave it.');
  else if (table?.slots) {
    o.cast.how = 'as';
    o.cast.as = table.slots > 5 ? { wis: 'cleric', cha: 'bard' }[o.cast.ability] || 'wizard' : o.cast.ability === 'wis' ? 'ranger' : 'paladin';
    o._guess.cast = true;
    if (o.cast.ability === MIND[o.cast.as]) o.cast.ability = '';
    const theirs = LEVELS.map((level) => spellSlotsFor([{ class: o.cast.as, level }]));
    const differs = LEVELS.find((l) => !table.missing.includes(l) && table.slotRows[l - 1].some((n, i) => n !== (theirs[l - 1][i] || 0)));
    if (differs) {
      const say = (row) => row.map((n, i) => (n ? `${n} of level ${i + 1}` : '')).filter(Boolean).join(' and ') || 'none';
      let now = [];
      o.cast.slots = slotLines(LEVELS.map((l) => { now = table.missing.includes(l) ? now : table.slotRows[l - 1]; return now; }));
      o._warn.push(`Spell slots: at level ${differs} the page has ${say(table.slotRows[differs - 1])}, and the ${nameOf(o.cast.as)} has ${say(theirs[differs - 1])}. The page's are used. Look at them under "Magic".${
        table.missing.length ? ` The page says nothing for ${table.missing.length === 1 ? 'level' : 'levels'} ${inWords(table.missing.map(String))}: there it has what the level before has.` : ''}`);
    }
  } else {
    const pays = (p) => { const one = escaped(singular(p.name)); return new RegExp(`\\b(?:cast|casting)\\b[^.]*\\b(?:spend|expend|cost)\\w*\\b[^.]*\\b${one}|\\b(?:spend|expend)\\w*\\b[^.]*\\b${one}[^.]*\\b(?:cast|spell)`, 'i'); };
    const pool = o.pools.find((p) => p.most && /\bspells?\b/i.test(all) && stopsOf(all).some((s) => pays(p).test(s.slice(0, LONGEST))));
    if (pool) { Object.assign(o.cast, { how: 'points', pool: pool.uid, most: pool.most }); o._guess.cast = true; }
  }
}

/** A class of a 5etools file: its facts, and the features the file has beside it. */
function readTools(found, meta) {
  const d = obj(found._json);
  const o = { ...EMPTY(), name: found.name || String(d.name || ''), bookName: String(d.name || ''), sourceFile: meta.filename || null, _guess: { feats: true, subclassLevel: true }, _warn: [] };
  const start = obj(d.startingProficiencies);
  const text = (v) => list(v).filter((x) => typeof x === 'string').map((x) => plain(untag(x))).join(', ');
  o.hitDie = [6, 8, 10, 12].find((n) => n === Number(obj(d.hd).faces)) || null;
  o.savingThrows = list(d.proficiency).filter((a) => ABILITIES.includes(a)).slice(0, 2);
  const pick = obj(obj(list(start.skills)[0]).choose);
  o.skills = { n: Number(pick.count) || Number(obj(list(start.skills)[0]).any) || 2, from: skillsIn(list(pick.from).join(', ')) };
  o.armour = [...ARMOUR, 'Shields'].filter((a) => new RegExp(a.replace(/s$/, ''), 'i').test(text(start.armor)));
  Object.assign(o, { weaponProficiencies: upper(text(start.weapons)), toolProficiencies: upper(text(start.tools)) });
  o.cast.ability = ABILITIES.includes(d.spellcastingAbility) ? d.spellcastingAbility : '';
  const features = list(found._features).filter((f) => f?.name && f.className === d.name && !NOT_A_FEATURE.test(f.name)).map((f) => ({ ...feature(plain(untag(f.name)), toolsText(f.entries), Number(f.level) || 1) }));
  styleIn(o, features);
  return benched(o, features.map((f) => ({ ...f, ...part(f.name, f.text), level: f.level })), (b) => stage(b));
}

/** A record this app wrote, from somebody else's hand: text, numbers, and rules that are sound. */
function readOurs(d, meta) {
  const str = (v) => (typeof v === 'string' || typeof v === 'number' ? String(v).trim() : '');
  const steps = (v) => list(v).filter((r) => Array.isArray(r) && r[0] >= 1 && r[0] <= 20).map(([l, n]) => [Number(l), typeof n === 'number' ? n : str(n)]);
  const columns = list(d.columns).map((c) => ({ key: /^[a-z_]+$/.test(c?.key) && !isFormulaWord(c.key) ? c.key : keyOf(c?.name), name: str(c?.name), kind: c?.kind === 'die' ? 'die' : 'number', steps: steps(c?.steps) })).filter((c) => c.name);
  const sound = (effects) => live(effects).filter((e) => (e.type === 'choice' ? typeof e.key === 'string' && typeof e.from === 'string' && typeof e.name === 'string' && (!('count' in e) || steps(e.count).length)
    : !validateEffect(e, columns).length)).map((e) => ({ ...structuredClone(e), ...(e.count ? { count: steps(e.count) } : {}) }));
  const words = (v) => list(v).filter((x) => str(x?.name)).map((x) => ({ name: str(x.name), text: str(x.text), level: Math.min(20, Math.max(1, Number(x.level) || 1)), effects: sound(x.effects) }));
  const text = Object.fromEntries(['id', 'about', 'primaryAbility', 'skillChoices', 'weaponProficiencies', 'toolProficiencies', 'armorTraining', 'startingEquipment', 'bookName'].map((k) => [k, str(d[k])]));
  const casting = obj(d.casting);
  const points = obj(casting.points);
  const cost = obj(points.cost);
  const record = { ...text, kind: 'class', name: str(d.name), ruleset: /2014/.test(str(d.ruleset)) ? '2014' : '2024', sourceFile: meta.filename || str(d.sourceFile) || null,
    hitDie: [6, 8, 10, 12].find((n) => n === Number(d.hitDie)) || null, savingThrows: list(d.savingThrows).filter((a) => ABILITIES.includes(a)).slice(0, 2),
    progression: list(d.progression).filter(Array.isArray).map((r) => r.map(str)), subclassLevel: [1, 2, 3].find((n) => n === Number(d.subclassLevel)) || 3, basedOn: str(d.basedOn) || null, columns,
    casting: { castsAs: CASTS_AS.includes(casting.castsAs) ? casting.castsAs : null, ability: ABILITIES.includes(casting.ability) ? casting.ability : null,
      ...(ownSlotsAt(casting.slots, 1) ? { slots: LEVELS.map((l) => ownSlotsAt(casting.slots, l)) } : {}),
      points: str(points.pool) ? { pool: str(points.pool), cost: Object.keys(cost).length ? Object.fromEntries(Object.entries(cost).map(([k, v]) => [k, Number(v) || 0])) : 'level', most: str(points.most) || null } : null },
    spellList: list(d.spellList).filter((s) => str(s?.name)).map((s) => ({ ...s, name: str(s.name), level: Math.min(9, Math.max(0, Number(s.level) || 0)) })),
    options: Object.fromEntries(Object.entries(obj(d.options)).map(([k, v]) => [slug(k), list(v).filter((x) => str(x?.name)).map((x) => ({ ...words([x])[0], id: slug(x.id || x.name), cost: str(x.cost), prerequisite: str(x.prerequisite), repeatable: x.repeatable === true }))])),
    features: words(d.features) };
  const { _saved, ...out } = open(record);
  const lost = casting.castsAs === 'warlock' ? ['Pact Magic, the Warlock\'s way, cannot be borrowed. It is set to "It does not cast".'] : [];
  return { ...out, _warn: lost, _first: finish(out) };
}

/* ------------------------------------------------------------------ */
/* its spells                                                          */
/* ------------------------------------------------------------------ */

const borrowedClass = (id) => listsHere().classes.find((c) => c.id === id && !c.custom);
const spellLines = (spells) => [0, ...GREAT.map((n) => n - 5), 5, ...GREAT].map((n) => [n, list(spells).filter((s) => s.level === n).map((s) => s.name)])
  .filter(([, names]) => names.length).map(([n, names]) => `${n || 'Cantrips'}: ${names.join(', ')}`).join('\n');

/** "Cantrips: Light" and "3: Fly, Haste" on lines, as [{ name, level }], with `wrong` for a line that is neither. */
export function spellsSaid(text) {
  const out = [];
  let wrong = null;
  const known = new Map(listsHere().classes.flatMap((c) => c.spellList || []).map((s) => [s.name, s]));
  for (const line of String(text || '').split('\n').map((l) => l.trim()).filter(Boolean)) {
    const m = /^(cantrips?|(?:level\s*)?(\d)(?:st|nd|rd|th)?(?:[ -]level)?)\s*[:.-]\s*(\S.*)$/i.exec(line);
    if (!m) { wrong ||= line; continue; }
    for (const name of m[3].split(',').map((s) => spellName(s.trim())).filter(Boolean)) if (!out.some((s) => s.name === name)) out.push({ ...(known.get(name) || {}), name, level: Number(m[2]) || 0 });
  }
  return { spells: out, wrong };
}

/* ------------------------------------------------------------------ */
/* what is wrong with it                                               */
/* ------------------------------------------------------------------ */

/** What stops a save, beside the name: { say, at, part? } or null. */
function lacks(o) {
  const at = (key) => `[data-keep="origin:${o._uid}:${key}"]`;
  if (!o.hitDie) return { say: 'Choose the hit die.', at: at('hitDie') };
  if (new Set(o.savingThrows.filter(Boolean)).size !== 2) return { say: 'Choose two saving throws.', at: at('saves:0') };
  const keys = o.columns.map((c) => (c.name.trim() ? c.key || keyOf(c.name) : ''));
  const twice = keys.findIndex((k, i) => k && keys.indexOf(k) !== i);
  if (twice >= 0) return { say: 'Two columns have the same short name. Call one of them something else.', at: at(`${o.columns[twice].uid}:name`) };
  const nameless = o.pools.find((p) => !p.name.trim()) || o.lists.find((l) => !l.name.trim());
  if (nameless) return { say: o.pools.includes(nameless) ? 'One thing it can spend has no name yet.' : 'One list has no name yet.', at: at(`${nameless.uid}:name`) };
  const odd = o.pools.find((p) => poolProblem(o, p));
  if (odd) return { say: `${odd.name}: ${poolProblem(o, odd)}.`, at: at(`${odd.uid}:formula`) };
  if (o.cast.how === 'as' && !o.cast.as) {
    if (o.cast.slots === null) return { say: 'Choose the class whose spell slots it has.', at: at('cast:as') };
    if (!o.cast.ability) return { say: 'Choose the ability it casts with.', at: at('cast:ability') };
  }
  if (o.cast.how === 'points') {
    if (!o.pools.some((p) => p.uid === o.cast.pool)) return { say: 'The pool that pays for spells is not in the list of what it can spend.', at: at('cast:pool') };
    if (!o.cast.ability) return { say: 'Choose the ability it casts with.', at: at('cast:ability') };
  }
  const odder = o.cast.how === 'as' && o.cast.slots !== null && slotsSaid(o.cast.slots);
  if (odder && (odder.wrong || !odder.rows.some((r) => r.length))) return { say: odder.wrong ? `In its spell slots, "${odder.wrong.slice(0, 40)}" is no level with its slots, such as 3: 4, 2.` : 'Its own table of spell slots is empty.', at: at('cast:slots') };
  const { wrong } = spellsSaid(o.spells);
  if (wrong) return { say: `In the spell list, "${wrong.slice(0, 40)}" does not begin with a level, such as 3: Fly.`, at: at('spells') };
  const f = o.features.find((x) => !x.name.trim() && (x.text.trim() || live((x.suggestions || []).map((s) => s.effect)).length));
  if (f) return { say: isEntry(f) ? 'One thing to choose has no name yet.' : 'One feature has no name yet.', at: `[data-keep="origin:${o._uid}:${f.id}:name"]`, part: f };
  return null;
}
/** What is wrong with how many a pool holds, in words, or null. */
export const poolProblem = (o, p) => (p.max === 'classlevel' || o.columns.some((c) => c.uid === p.max) ? null : p.max ? formulaProblem(p.max, columnsOn(o)) : 'Say how many there are');

/** Does a rule name this column in one of its numbers or dice? Its words do not count. */
const WORDY = ['type', 'text', 'name', 'label', 'on', 'when', 'key', 'from'];
const names = (e, key) => (typeof e === 'string' ? new RegExp(`\\b${key}\\b`).test(e)
  : Boolean(e) && typeof e === 'object' && Object.entries(e).some(([k, v]) => !WORDY.includes(k) && names(v, key)));

/** The columns this class was saved with and has no more, each with the rules that go by it: its own, and those of its subclasses. */
function orphans(o) {
  const now = columnsOn(o).map((c) => c.key);
  const subs = (getState().homebrew || []).filter((h) => h?.kind === 'subclass' && !h._error && o._saved && h.class === o._saved.id);
  return list(o._had).filter((c) => !now.includes(c.key)).flatMap((c) => {
    const users = [...acceptSuggestions(o).features.filter((f) => live(f.effects).some((e) => names(e, c.key))).map((f) => f.name || 'A feature with no name'),
      ...subs.flatMap((s) => [...list(s.features).filter((f) => live(f?.effects).some((e) => names(e, c.key))).map((f) => `${f.name} of ${s.name}`),
        ...(obj(obj(s.casting).points).most === c.key ? [`the casting of ${s.name}`] : [])])];
    return users.length ? [`"${c.name}" is no longer a number of this class, and these use it: ${users.join('; ')}. Those rules count for nothing until they name something else.`] : [];
  });
}

/** The slots of a class of the rules, as lines to change. */
export const borrowedSlots = (id) => slotLines(LEVELS.map((level) => spellSlotsFor([{ class: id, level }])));
const nameOf = (id) => borrowedClass(id)?.name || upper(id);
/** What was not found, or does not fit: said, and never refused. */
export function classWarns(o, made = []) {
  const out = [...(o._warn || [])];
  const own = o.features.filter((f) => !isEntry(f) && f.name.trim());
  if (o._read && !own.length) out.unshift('No feature was found on this page. Saved like this, the class gives its heroes nothing. Add its features by hand, or read the page in the library.');
  if (o._read && !mainAbilities({ ...o, casting: { ability: o.cast.ability } }).length) out.push('The page does not name its main ability. Write it under "Primary ability", or no subclass of this class can be measured.');
  if (o._table) {
    const here = [...own.map((f) => f.name), ...o.lists.map((l) => l.name)];
    const lost = Object.entries(o._table).flatMap(([l, names]) => names.filter((n) => !NOT_A_FEATURE.test(n) && !(OF_MAGIC.test(n) && own.some((f) => MAGIC.test(f.name))) && !/\bsubclass\b|\barchetype\b| feature$|\bimprovement\b/i.test(n)
      && !here.some((h) => alike(n, h) || slug(h).startsWith(bareName(n)) || slug(h) === singular(bareName(n)))).map((n) => `${n} at level ${l}`));
    if (lost.length) out.push(`The table names what was not found on the page: ${inWords(lost)}.`);
  } else if (o._read) {
    const levels = new Set([...own.map((f) => Number(f.level)), ...o.feats, ...(o.boon ? [19] : [])]);
    const bare = LEVELS.filter((n) => !levels.has(n));
    if (own.length && bare.length) out.push(`No feature was found for ${bare.length === 1 ? 'level' : 'levels'} ${inWords(bare.map(String))}. A subclass may give one there.`);
  }
  if (o.cast.how === 'none' && o._guess?.cast) {
    out.push(`${o._mind ? `The page names ${ABILITY_NAMES[o._mind]} as its spellcasting ability` : 'Its features give it spells'}, and it is set to "It does not cast". Choose how it casts.`);
  }
  out.push(...orphans(o));
  if (o.cast.how === 'as' && !o.cast.as) out.push('It has spell slots of its own and borrows nothing. Its spell list is the one below. Beside another class with slots, its own are added.');
  else if (o.cast.how === 'as') {
    const as = nameOf(o.cast.as);
    const mind = ABILITY_NAMES[o.cast.ability || MIND[o.cast.as]];
    const spells = o.spells.trim() ? 'the list below' : `the ${as}'s`;
    if (o.cast.slots !== null) out.push(`It has spell slots of its own. How many spells it prepares is the ${as}'s where its table does not say it. Its spell list is ${spells}, and it casts with ${mind}. Beside another class with slots it counts as a ${as}, and never has fewer than its own table gives.`);
    else out.push(o.cast.ability || o.spells.trim() ? `It casts as a ${as}: its slots and how many spells it prepares are the ${as}'s. Its spell list is ${spells}, and it casts with ${mind}.`
      : `It casts as a ${as}: its slots, its spell list and ${mind} are the ${as}'s.${o.cast.as === 'sorcerer' ? ' Sorcery Points do not come with them.' : ''}`);
  }
  const picks = columnsOn(o).some((c) => PREPARED.test(c.name));
  const unsaid = o.cast.how === 'points' ? !picks : o.cast.how === 'as' && !o.cast.as && !picks && !o._lent?.[0]?.includes('Prepared Spells');
  if (o.spells.trim() && unsaid) out.push('It has a spell list, and nothing says how many of these spells a hero picks, so Build offers none. Add a number by level with the name "Prepared Spells".');
  if (o.cast.how === 'points' && !picks && !o.features.some((f) => (f.suggestions || []).some((s) => s.effect?.type === 'always_prepared_spells')) && !Object.values(o.great).some(Boolean)) {
    out.push('It pays for spells with points, and nothing here gives it a spell yet. Add the rule "Spells that are always prepared" to what gives them, here or in a subclass.');
  }
  if (Object.values(o.great).some(Boolean) && !spellsSaid(o.spells).spells.length && o.cast.how !== 'as') out.push('No spell list is here. The spells cast once a long rest are chosen from it.');
  const book = new Set([...(getState().compendium?.spells || []), ...listsHere().classes.filter((c) => !c.custom).flatMap((c) => c.spellList || [])].map((s) => slug(s.name)));
  const mine = new Map(made.map((s) => [slug(s.name), s]));
  const typed = spellsSaid(o.spells).spells.map((s) => s.name);
  const odd = book.size ? typed.filter((n) => !book.has(slug(n)) && !mine.has(slug(n))) : [];
  if (odd.length) out.push(`Not in the app's spells: ${inWords(odd.slice(0, 8))}${odd.length > 8 ? ` and ${odd.length - 8} more` : ''}. They work once they are among your own spells.`);
  // The server leaves them out for everybody but the DM (redact_homebrew in tools/table.py).
  const given = o.features.flatMap((f) => (f.suggestions || []).filter((s) => s.accepted).flatMap((s) => Object.values(s.effect?.byLevel || {}).flat()));
  const back = [...new Set([...typed, ...given])].filter((n) => !book.has(slug(n)) && mine.get(slug(n))?.dmOnly);
  if (back.length) {
    out.push(`The players do not see ${inWords(back.slice(0, 8))}${back.length > 8 ? ` and ${back.length - 8} more` : ''} yet, so what they are sent of this class does not name ${back.length > 1 ? 'them' : 'it'}. `
      + `Show the ${back.length > 1 ? 'spells' : 'spell'} to the players when it is time.`);
  }
  if (o.startingEquipment && !parseStartingEquipment(o.startingEquipment, getState().compendium?.equipment)) out.push('The starting equipment is not in the form "Choose A or B: (A) ...; or (B) ...", so Build offers none.');
  if (/increases? by 1|\+1\b/i.test(own.filter((f) => f.level === 1 && /ability score/i.test(f.text)).map((f) => f.text).join(' '))) out.push('This class raises an ability at level 1. In the 2024 rules the background does that, so it is not counted.');
  if (o.ruleset === '2014') out.push('A class of the 2014 rules gets its subclass at another level. Look at the levels.');
  return out;
}

/* ------------------------------------------------------------------ */
/* what is saved                                                       */
/* ------------------------------------------------------------------ */

/** On which feature a rule stands: the one it came from, the one of its name, or the first that has its level. */
function carrier(features, item, level, named) {
  const fits = (f) => f.level <= level;
  const got = features.find((f) => item.on && f._id === item.on) || features.find((f) => fits(f) && named.some((n) => n && slug(f.name).startsWith(slug(n))))
    || (item.make ? null : features.find((f) => fits(f) && new RegExp(`\\b${escaped(named[0] || '\u0000')}`, 'i').test(f.text)) || features.find(fits));
  if (got) return got;
  const made = { level, name: upper(item.make || named[0]), text: '', effects: [] };
  features.push(made);
  return made;
}

/** The record to write, with nothing of the bench in it. */
export function finish(o, on = null) {
  const parts = acceptSuggestions(o).features;
  const id = o._saved?.id || (o.name.trim() ? slug(o.name) : '');
  const columns = columnsOn(o);
  const features = parts.filter((f) => !isEntry(f) && (f.name.trim() || f.text.trim() || live(f.effects).length))
    .map((f) => ({ _id: f.id, level: Number(f.level) || 1, name: f.name.trim(), text: f.text.trim(), effects: live(f.effects) }));
  const stepsOfPool = (p) => columns.find((c) => c.key === keyFor(o, p.max))?.steps;
  for (const p of o.pools.filter((x) => x.name.trim())) {
    carrier(features, p, stepsOfPool(p)?.[0]?.[0] || 1, [p.name.trim(), singular(p.name.trim().replace(/\s+(?:points?|dice|die|uses?)$/i, ''))]).effects
      .push({ type: 'resource', own: true, name: p.name.trim(), max: keyFor(o, p.max) || p.max, recharge: p.recharge === 'one' ? 'long' : p.recharge,
        ...(p.recharge === 'one' ? { shortRest: p.back || 1 } : {}), ...(keyFor(o, p.most) ? { most: keyFor(o, p.most) } : {}), ...(keyFor(o, p.die) ? { die: keyFor(o, p.die) } : {}) });
  }
  const options = {};
  for (const l of o.lists.filter((x) => x.name.trim())) {
    const key = l.key || slug(l.name);
    const count = columns.find((c) => c.key === keyFor(o, l.count))?.steps || stepsFrom(l.values);
    const taken = new Set();
    options[key] = parts.filter((f) => f._list === l.uid && f.name.trim()).map((f) => {
      let own = f._id || slug(f.name);
      while (taken.has(own)) own += '-2';
      taken.add(own);
      return { id: own, name: f.name.trim(), cost: f.cost.trim(), level: Number(f.needs) || 1, repeatable: Boolean(f.repeatable),
        prerequisite: f.prerequisite.trim() || (Number(f.needs) > 1 ? `Level ${f.needs}+` : ''), text: f.text.trim(), effects: live(f.effects) };
    });
    if (!count.length) continue;
    carrier(features, l, count[0][0], [l.name.trim()]).effects.push({ type: 'choice', key: `own:${id}:${key}`, name: l.name.trim(), from: 'class options', class: id, list: key, count,
      ...(l.changes === 'rest' ? { changes: 'rest' } : l.changes === 'level' ? { swap: true } : {}) });
  }
  if (Number(o.style)) {
    carrier(features, { make: 'Fighting Style' }, Number(o.style), ['Fighting Style']).effects.push({ type: 'choice', key: `fighting-style-${id}`, name: 'Fighting style', from: 'styles', pool: 'fighting-style' });
  }
  for (const n of GREAT.filter((x) => Number(o.great[x]))) {
    const at = [[Number(o.great[n]), 1]];
    carrier(features, { on: o._greatOn, make: 'Great spells' }, at[0][0], ['Great spells']).effects.push({ type: 'resource', own: true, name: greatPool(n), max: at, recharge: 'long' },
      { type: 'choice', key: `own:${id}:great-${n}`, name: `Spell of level ${n}, once a Long Rest`, from: 'spells', lists: [id], levels: [n], count: at, usesPool: greatPool(n) });
  }
  for (const f of features) if (f.effects.some((e) => e.own || (e.type === 'choice' && /^(?:own:|fighting-style-)/.test(e.key)))) on?.add(f._id);
  const { how, as, ability, cost, slots } = o.cast;
  const typed = spellsSaid(o.spells).spells;
  const pool = o.pools.find((p) => p.uid === o.cast.pool);
  const all = o.skills.from.length === Object.keys(SKILLS).length;
  const names = all ? [] : o.skills.from;
  const worn = o.armour.filter((a) => a !== 'Shields');
  const armour = worn.length ? `${worn.length > 2 ? 'Light, Medium, and Heavy' : worn.join(' and ')} armor` : '';
  return {
    id, kind: 'class', name: o.name.trim(), ruleset: o.ruleset, sourceFile: o.sourceFile ?? null, custom: true, ...(o.updatedAt ? { updatedAt: o.updatedAt } : {}), about: String(o.about || '').trim(),
    primaryAbility: o.primaryAbility.trim(), hitDie: o.hitDie, savingThrows: o.savingThrows.filter(Boolean),
    skillChoices: !o.skills.n ? '' : all || !names.length ? `Choose any ${o.skills.n} skills` : `Choose ${o.skills.n}: ${names.length > 1 ? `${names.slice(0, -1).join(', ')}${names.length > 2 ? ',' : ''} or ${names.at(-1)}` : names.join('')}`,
    weaponProficiencies: o.weaponProficiencies.trim() || 'None', toolProficiencies: o.toolProficiencies.trim() || 'None',
    armorTraining: [armour, o.armour.includes('Shields') ? 'Shields' : ''].filter(Boolean).join(' and ') || 'None', startingEquipment: o.startingEquipment.trim(),
    subclassLevel: o.subclassLevel, columns, casting: { castsAs: how === 'as' ? as || null : null, ability: ability || null, ...(how === 'as' && slots !== null ? { slots: slotsSaid(slots).rows } : {}),
      points: how === 'points' && pool ? { pool: pool.name.trim(), cost: cost || 'level', most: keyFor(o, o.cast.most) } : null },
    spellList: typed.length ? typed : how === 'as' ? structuredClone(borrowedClass(as)?.spellList || []) : [],
    options, features: features.map(({ _id, ...f }) => f).sort((a, b) => a.level - b.level), subclasses: [], basedOn: o.basedOn || null, ...(o.bookName ? { bookName: o.bookName } : {}), progression: progressionOf(o, columns, features),
  };
}

/** Why a feature with no rule of its own counts all the same, as the review says it, or null. */
export function countedOn(o) {
  const on = new Set();
  finish(o, on);
  return (f) => (on.has(f.id) ? 'counted below' : /^(?:(?:two|three) )?extra attacks?\b/i.test(f.name.trim()) ? 'counted' : null);
}

/** The level table, as feats.js and spellBudget() read it: the feats, and how many spells are prepared. */
function progressionOf(o, columns, features) {
  const lent = o.cast.how === 'as' ? (o.cast.as ? borrowedClass(o.cast.as)?.progression : o._lent) || [] : [];
  // Where its own table has no slots yet, there is nothing to prepare a spell for.
  const own = o.cast.how === 'as' && o.cast.slots !== null ? slotsSaid(o.cast.slots).rows : null;
  const budget = (o.cast.how === 'none' ? [] : ['Cantrips', 'Prepared Spells']).map((name) => {
    const its = columns.find((c) => SPELL_COLUMN.test(c.name) && /cantrip/i.test(c.name) === (name === 'Cantrips'));
    const at = lent[0]?.indexOf(name) ?? -1;
    return its || at >= 0 ? { name, say: (l) => (its ? atSteps(its.steps, l) : own && name === 'Prepared Spells' && !own[l - 1].length ? '0' : lent.find((r) => r[0] === String(l))?.[at] ?? '') } : null;
  }).filter(Boolean);
  return [['Level', 'Proficiency Bonus', 'Class Features', ...budget.map((b) => b.name)], ...LEVELS.map((l) => [String(l), `+${2 + Math.floor((l - 1) / 4)}`,
    [...features.filter((f) => f.level === l).map((f) => f.name), l === o.subclassLevel ? `${o.name.trim()} Subclass` : '', o.feats.includes(l) ? 'Ability Score Improvement' : '',
      o.boon && l === 19 ? 'Epic Boon' : ''].filter(Boolean).join(', '), ...budget.map((b) => String(b.say(l)))])];
}

/** The line under its name in the library, but for where it came from. */
const line = (h) => {
  const n = (some, one, many = `${one}s`) => `${some} ${some === 1 ? one : many}`;
  const casts = obj(h.casting);
  return [`d${h.hitDie}`, n(list(h.features).length, 'feature'), n([...list(h.features), ...Object.values(obj(h.options)).flat()].flatMap((f) => live(f?.effects)).length, 'rule'),
    casts.points ? `casts with ${casts.points.pool}` : ownSlotsAt(casts.slots, 1) ? 'casts with its own slots' : casts.castsAs ? `casts as a ${nameOf(casts.castsAs)}` : 'does not cast'];
};

useClass({ blank, open, read, lacks, finish, line, review: (o, hooks) => classReview(o, hooks) });
