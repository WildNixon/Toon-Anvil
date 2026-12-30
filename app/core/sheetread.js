/**
 * A hero out of a character sheet's PDF: what its boxes say, in this app's words.
 *
 * The server only hands over the boxes and the words (tools/handin.py). Which
 * box is which is worked out here, by its name or by what it holds, and every
 * number is worked out anew by derive(). What the sheet says and the app does
 * not is told, never taken: the player looks first and the DM decides.
 *
 * Every maker of sheets names the boxes in their own way. Names are compared
 * without spaces and signs, and a proficiency is told by its bonus, so a sheet
 * with ticks nobody can read is read all the same.
 *
 * A PDF with no boxes, or what its boxes leave open, is read out of its words:
 * sheetwords.js.
 */

import { derive } from './derive.js';
import { ABILITIES, ABILITY_NAMES, abilityMod, POINT_BUY_COST, proficiencyBonus, SKILLS } from './rules2024.js';
import { answer, pickBackground, pickSpecies } from './levelup.js';
import { readBoth } from './sheetplaces.js';
import { readWords, storyCut } from './sheetwords.js';
import { blankHero } from './transfer.js';

export const flat = (s) => String(s ?? '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]/g, '');

const NAMES = {
  name: ['charactername', 'charname', 'name', 'heroname'],
  classes: ['classlevel', 'classandlevel', 'classeslevel', 'classlevels', 'classes', 'class', 'characterclass'],
  level: ['level', 'characterlevel', 'totallevel', 'lvl'],
  subclass: ['subclass', 'archetype'],
  species: ['race', 'species', 'speciesrace', 'ancestry'],
  background: ['background'],
  hp: ['hpmax', 'maxhp', 'hitpointmaximum', 'hpmaximum', 'maxhitpoints', 'hitpointsmax', 'maximumhitpoints'],
  ac: ['ac', 'armorclass', 'armourclass'],
  speed: ['speed', 'walkingspeed', 'walkspeed'],
  initiative: ['initiative', 'init', 'initiativebonus'],
  prof: ['profbonus', 'proficiencybonus', 'proficiency'],
  dc: ['spellsavedc', 'spelldc', 'savedc', 'abilitysavedc', 'spellcastingsavedc'],
};
const COINS = { cp: ['cp', 'copper'], sp: ['sp', 'silver'], ep: ['ep', 'electrum'], gp: ['gp', 'gold'], pp: ['pp', 'platinum'] };

/** A whole number out of "+3", "30 ft." or "17 ", or null. */
export function numberIn(v) {
  const m = /[+\-\u2212]?\s*\d{1,7}/.exec(String(v ?? '').replace(/,(?=\d{3})/g, ''));
  return m ? Number(m[0].replace(/\s/g, '').replace('\u2212', '-').replace('+', '')) : null;
}

/** The boxes by their flat names; the first of a name that holds something stays. A page's own number at the end is let go. */
function byName(boxes) {
  const all = new Map();
  for (const [k, v] of Object.entries(boxes || {})) {
    const own = flat(k.split('.').at(-1)) || flat(k);
    for (const name of [own, own.replace(/\d{1,4}$/, '')]) if (name && !all.has(name)) all.set(name, String(v).trim());
  }
  return all;
}
const first = (all, names) => { for (const n of names) if (all.get(n)) return all.get(n); return ''; };

/** The score of an ability. Many people write the modifier in the big box, and some sheets have the two the other way round. */
function scoreOf(all, ab) {
  const word = flat(ABILITY_NAMES[ab]);
  const one = first(all, [ab, word, `${ab}score`, `${word}score`]);
  const two = first(all, [`${ab}mod`, `${word}mod`, `${ab}modifier`, `${word}modifier`, `${ab}bonus`]);
  const [a, b] = [numberIn(one), numberIn(two)];
  const fits = (score, mod) => score !== null && mod !== null && !/^[+\-\u2212]/.test(String(score)) && score >= 1 && score <= 30 && abilityMod(score) === mod;
  if (fits(a, b)) return a;
  if (fits(b, a)) return b;
  const bare = [[one, a], [two, b]].find(([w, n]) => n !== null && n >= 3 && n <= 30 && !/^\s*[+\-\u2212]/.test(w));
  return bare ? bare[1] : null;
}

/** A name in this list that the words are, or hold as whole words: the longest one. */
function known(list, words) {
  const all = ` ${String(words || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()} `;
  const own = (x) => ` ${String(x.name).toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()} `;
  return list.filter((x) => x.name && own(x).length > 4 && all.includes(own(x))).sort((a, b) => b.name.length - a.name.length)[0] || null;
}

/** "Wizard 3 / Fighter (Champion) 2" as [{ class, level, subclass }]. `more` is a box of its own for the level or the subclass. */
export function classesIn(words, lists, more = {}) {
  const out = [];
  const text = String(words || '');
  const found = lists.classes.map((c) => ({ c, at: text.toLowerCase().search(new RegExp(`\\b${c.name.toLowerCase().replace(/[^a-z0-9 ]/g, '.')}\\b`)) }))
    .filter((x) => x.at >= 0).sort((a, b) => a.at - b.at);
  // One that only stands inside the name of another ("Blood Hunter" and "Hunter") is not there twice.
  const own = found.filter((x) => !found.some((y) => y !== x && y.at <= x.at && y.at + y.c.name.length >= x.at + x.c.name.length && y.c.name.length > x.c.name.length));
  own.forEach(({ c, at }, i) => {
    const part = text.slice(at, own[i + 1]?.at ?? undefined);
    const level = numberIn(part.replace(/\([^)]*\)/g, ' ')) ?? numberIn(text.slice(0, at).split(/[/,;]/).at(-1)) ?? (own.length === 1 ? numberIn(more.level) : null);
    const subs = [...(c.subclasses || []), ...(lists.homebrew || []).filter((h) => h.kind === 'subclass' && h.class === c.id)];
    const sub = known(subs, `${part} ${own.length === 1 ? more.subclass || '' : ''}`) || known(subs, more.words || '');
    const good = level && level >= 1 && level <= 20 ? level : 1;
    out.push({ class: c.id, subclass: sub && good >= 3 ? sub.id : null, level: good, ...(level ? {} : { unsure: true }) });
  });
  return out;
}

/** What a line of a pack says: { name, qty }. */
function lineOf(line) {
  let words = line.replace(/^[\s\-*\u2022]+/, '').replace(/\s*\(?\d+(\.\d+)?\s*(lb|lbs|pounds?)\.?\)?\s*$/i, '').trim();
  let qty = 1;
  for (const re of [/^(\d{1,3})\s*[x\u00d7]?\s+/i, /\s*\(\s*[x\u00d7]?\s*(\d{1,3})\s*\)\s*$/i, /\s+[x\u00d7]\s*(\d{1,3})\s*$/i]) {
    const m = re.exec(words);
    if (m) { qty = Number(m[1]) || 1; words = words.replace(re, '').trim(); break; }
  }
  return { name: words, qty };
}

/**
 * The spells of a sheet: { spells, gifts: [{ spell, from }] }. Where every spell has a row with what it comes from,
 * those of a class are the hero's own, those of a feat answer that feat, and what a staff casts is the staff's.
 */
function spellsIn(boxes, words, classes, lists, find) {
  const rows = Object.entries(boxes).map(([k, v]) => [/^spell ?names?\s*(\d+)$/i.exec(k)?.[1], v]).filter(([n]) => n !== undefined)
    .map(([n, v]) => ({ spell: find(String(v)), from: String(boxes[`spellSource${n}`] || ''), ready: /^p/i.test(boxes[`spellPrepared${n}`] || '') })).filter((r) => r.spell);
  const lines = rows.length ? [] : [...new Set(words.split(/\n|\t/).map((v) => v.trim()).filter(Boolean))];
  const mine = classes.map((c) => lists.classes.find((x) => x.id === c.class)?.name);
  const own = rows.length ? rows.filter((r) => !r.from || mine.includes(r.from)) : lines.flatMap((l) => [l, ...l.split(/[,;]/)]).map(find).filter(Boolean).map((spell) => ({ spell }));
  const once = [...new Map(own.map((r) => [r.spell.id, r])).values()];
  // A wizard's sheet has the whole book. What is prepared stands first, and then some of each level in turn, the highest first.
  const nth = new Map();
  const turn = new Map(once.map((r) => { const n = nth.get(r.spell.level) || 0; nth.set(r.spell.level, n + 1); return [r, n]; }));
  once.sort((a, b) => Boolean(b.ready) - Boolean(a.ready) || turn.get(a) - turn.get(b) || b.spell.level - a.spell.level);
  return { spells: once.map((r) => r.spell), gifts: rows.filter((r) => r.from && !mine.includes(r.from)).map((r) => ({ spell: r.spell.name, from: r.from })) };
}

/** What stands in the boxes for a story, with the name of each before it. */
const STORY_BOX = /backstory|biography|personality|ideals?$|bonds?$|flaws?$|appearance|allies|characterhistory|characterstory|storynotes|additionalnotes|^notes?$/;
function storyIn(boxes) {
  const out = [];
  for (const [k, v] of Object.entries(boxes)) {
    const own = flat(k.split('.').at(-1)).replace(/\d{1,3}$/, '');
    if (!STORY_BOX.test(own) || String(v).trim().length < 12) continue;
    const label = k.split('.').at(-1).replace(/[_\d]+/g, ' ').replace(/([a-z])([A-Z])/g, '$1 $2').trim();
    out.push(/story|biography|history/.test(own) ? String(v).trim() : `${label}: ${String(v).trim()}`);
  }
  return out.join('\n\n');
}

/**
 * What a PDF says: { name, classes, species, background, scores, skills, expertise, spells, items, coins,
 * said, words, story, likely, missing, strange }. `likely` has what was not filled in because the words only hint at it
 * or say two things (see readWords). `laid` is the text with its columns kept apart. `lists` is what the app knows: { classes, species, backgrounds, spells, items, homebrew }.
 */
export function readSheet({ boxes = {}, text = '', laid = '', places = [] }, lists) {
  const all = byName(boxes);
  const filled = Object.keys(boxes).length > 5;
  const told = filled ? storyIn(boxes) : '';
  // With boxes, only what the player wrote as a story is read as words: the page itself is full of printed labels.
  const w = filled ? told && readWords(told, lists) : readBoth(text, laid, lists, places);
  const words = filled ? Object.values(boxes).join('\n')
    // "Wisdom" on a sheet is a score, and no answer to "which ability".
    : w.sure.replace(new RegExp(`\\b(?:${Object.values(ABILITY_NAMES).join('|')})\\b`, 'gi'), ' ');
  const likely = {};
  const hint = (key) => { if (w?.likely?.[key]) likely[key] = w.likely[key]; };
  const missing = [];
  const strange = [];

  const level = first(all, NAMES.level);
  const subclass = first(all, NAMES.subclass);
  const row = first(all, NAMES.classes);
  const classes = row || !w ? classesIn(row, lists, { level, subclass, words }) : w.classes;
  if (!classes.length) { missing.push('class'); hint('classes'); }
  if (row && !classes.length) strange.push(`Class: ${row}`);
  if (classes.some((c) => c.unsure)) { missing.push('level'); if (!row) hint('level'); }

  const pick = (list, kind, label) => {
    const said = first(all, NAMES[kind]);
    const hit = known(list, said) || (!said && w ? list.find((x) => x.id === w[kind]) : null);
    if (!hit) {
      missing.push(kind);
      hint(kind);
      // A box that says something nobody knows here is not put right by a story: the story is only shown.
      if (said && w?.[kind]) likely[kind] = [{ value: w[kind], quote: w.quotes?.[kind] || '' }];
    }
    if (!hit && said) strange.push(`${label}: ${said}`);
    return hit?.id || null;
  };
  const species = pick(lists.species, 'species', 'Species');
  const background = pick(lists.backgrounds, 'background', 'Background');

  const scores = {};
  for (const ab of ABILITIES) {
    const n = scoreOf(all, ab);
    if (n !== null) scores[ab] = n;
    else if (!filled && w.scores[ab] !== undefined) scores[ab] = w.scores[ab];
  }
  if (Object.keys(scores).length < 6) { missing.push('scores'); if (!filled) hint('scores'); }

  const total = classes.reduce((n, c) => n + c.level, 0) || 1;
  const bonus = proficiencyBonus(total);
  const skills = [];
  const expertise = [];
  let heard = 0;
  for (const [id, ability] of Object.entries(SKILLS)) {
    const label = flat(id);
    const n = numberIn(first(all, [label, `${label}mod`, `${label}bonus`, ...(label === 'animalhandling' ? ['animal'] : [])]));
    if (n === null || scores[ability] === undefined) continue;
    heard += 1;
    const over = n - abilityMod(scores[ability]);
    if (over >= 2 * bonus) { skills.push(id); expertise.push(id); } else if (over >= bonus) skills.push(id);
  }
  if (!heard && !filled && w.heard) { heard = 1; skills.push(...w.skills); expertise.push(...w.expertise); }
  if (!heard) missing.push('skills');
  if (!filled) hint('skills');

  const bare = (t) => flat(t.replace(/\s*[([][^)\]]{0,24}[)\]]\s*$/, '').replace(/\s*[*\u2020]+\s*$/, ''));
  const spellBy = new Map(lists.spells.map((x) => [flat(x.name), x]));
  const { spells, gifts } = filled ? spellsIn(boxes, words, classes, lists, (t) => spellBy.get(bare(t)))
    : { spells: w.spells.map((id) => lists.spells.find((x) => x.id === id)).filter(Boolean), gifts: w.gifts || [] };

  const itemBy = new Map(lists.items.map((i) => [flat(i.name), i]));
  const find = (name) => [name, name.replace(/s$/i, ''), name.replace(/es$/i, ''), name.replace(/\s*\([^)]*\)\s*$/, ''), /\(/.test(name) ? name.split(',')[0] : ''].map((n) => itemBy.get(flat(n))).find(Boolean);
  const attuned = new Set(Object.entries(boxes).filter(([k]) => /^attunedname/.test(flat(k))).map(([, v]) => flat(v)));
  const items = new Map();
  const loose = new Map();
  const skip = (k) => /(qty|quantity|weight|dmg|damage|atk|bonus|cost|note)/.test(flat(k));
  const row1 = (k) => /name/i.test(k);
  // A box for one thing holds one, commas and all: "Longsword, +1".
  const packed = (re) => Object.entries(boxes).filter(([k]) => re.test(flat(k)) && !skip(k))
    .flatMap(([k, v]) => (row1(k) ? [String(v)] : String(v).split(/\n|;|,(?!\s*\+\d)(?![^(]*\))/)).map((l) => ({ ...lineOf(l), box: k })));
  const put = ({ name, qty, box }, more) => {
    if (!name || name.length < 3) return;
    const beside = row1(box) ? numberIn(boxes[box.replace(/name/i, 'Qty')] ?? '') : null;
    const plus = /^(.*?),?\s*\+([1-3])$/.exec(name);
    const base = plus && !find(name) ? find(plus[1]) : null;
    const magic = base && { weapon: itemBy.get(`weapon${plus[2]}`), armor: itemBy.get(`armor${plus[2]}`) }[base.kind];
    const hit = magic ? base : find(name);
    const key = flat(name);
    const into = hit ? items : loose;
    const at = hit && !magic ? hit.id : key;
    const had = into.get(at);
    if (had && !more) return;
    const n = (beside || qty) + (had?.qty || 0);
    if (hit) items.set(at, { item: hit, qty: n, ...(magic ? { magic } : {}), ...(attuned.has(key) ? { attuned: true } : {}) });
    else if (name.length <= 60) loose.set(at, { name, qty: n });
  };
  for (const x of packed(/^(eq|equip|gear|inventory|item)/)) put(x, true);
  // What is swung stands in the pack as well, or only here. A spell or a fist is no thing.
  for (const x of packed(/^(wpnname|weaponname|weapon)/)) if (find(x.name) || /, \+\d$/.test(x.name)) put(x, false);
  if (!filled) for (const x of w.things) put({ ...x, box: '' }, true);
  const coins = {};
  for (const [k, names] of Object.entries(COINS)) { const n = numberIn(first(all, names)) ?? (filled ? 0 : w.coins[k]); if (n > 0) coins[k] = n; }

  const said = {};
  for (const k of ['hp', 'ac', 'speed', 'initiative', 'prof', 'dc']) { const n = numberIn(first(all, NAMES[k])); if (n !== null) said[k] = n; else if (!filled && w.said[k] !== undefined) said[k] = w.said[k]; else if (!filled) hint(k); }
  const name = first(all, NAMES.name) || w?.name || '';
  if (!name) { missing.push('name'); hint('name'); }
  if (!filled) strange.push(...w.strange.filter((x) => !strange.includes(x)));
  const story = filled ? storyCut(told) : w.story;
  return { filled, name, classes: classes.map(({ unsure, ...c }) => c), species, background, scores, skills, expertise, spells: spells.map((x) => x.id), gifts,
    items: [...items.values()], loose: [...loose.values()].slice(0, 60), coins, said, words, story, likely, missing, strange };
}

/* ------------------------------------------------------------------ */
/* the hero it makes                                                   */
/* ------------------------------------------------------------------ */

/** The scores as the sheet has them: what background, feats and species add is in those already, so the first ones are that much lower. */
export function settleScores(hero, scores, sources) {
  let next = { ...hero, abilityMethod: 'manual', abilities: { ...hero.abilities } };
  for (let turn = 0; turn < 3; turn += 1) {
    const { abilities } = derive(next, sources);
    const off = ABILITIES.filter((a) => scores[a] !== undefined && abilities[a] !== scores[a]);
    if (!off.length) break;
    const now = { ...next.abilities };
    for (const a of off) now[a] = Math.max(1, Math.min(30, now[a] + scores[a] - abilities[a]));
    next = { ...next, abilities: now };
  }
  return next;
}

const says = (words, label) => { const w = flat(label); return w.length > 3 && new RegExp(`(^|[^a-z])${label.toLowerCase().replace(/[^a-z0-9]+/g, '[^a-z0-9]+')}([^a-z]|$)`).test(words); };

/** Answer what the sheet answers: a question with one answer that it names. Returns { hero, guessed: [words] }. */
export function answerFrom(hero, read, sources) {
  const caster = Boolean(derive(hero, sources).spellcasting);
  let next = hero;
  const guessed = [];
  const asked = new Set();
  const words = String(read.words || '').toLowerCase();
  for (let turn = 0; turn < 40; turn += 1) {
    const c = derive(next, sources).choices.find((x) => !x.value && !asked.has(x.key));
    if (!c) break;
    asked.add(c.key);
    const taken = new Set([...Object.values(next.choices || {})]);
    const skill = c.options.length && c.options.every((o) => o.key in SKILLS);
    let hits = c.options.filter((o) => (skill ? (/expertise/i.test(c.key) ? read.expertise : read.skills).includes(o.key) : says(words, o.label || '')) && !taken.has(o.key));
    if (skill && hits.length > 1) hits = hits.slice(0, 1);
    const feat = c.name.split(':')[0].toLowerCase();
    const given = /cantrip-\d$|:spell$/.test(c.key) && (read.gifts || []).filter((g) => g.from.toLowerCase().startsWith(feat)).map((g) => g.spell);
    if (given?.length) hits = c.options.filter((o) => given.includes(o.label) && !taken.has(o.key)).slice(0, 1);
    // A caster's spells stand in one list on a sheet, and nobody can tell which of them a feat gave.
    if (hits.length !== 1 || /increase$/.test(c.key) || (caster && !given?.length && /cantrip-\d$|:spell$/.test(c.key))) continue;
    next = answer(structuredClone(next), c, hits[0].key);
    guessed.push(`${c.name}: ${hits[0].label || hits[0].key}`);
  }
  return { hero: next, guessed };
}

/** The hero that a sheet makes, before anybody looked: { hero, guessed }. `carry` makes a thing of the pack out of one of read.items. */
export function heroFrom(read, sources, lists, carry) {
  let hero = { ...blankHero(), name: read.name.slice(0, 120) || 'New Character', classes: read.classes.length ? read.classes : [{ class: 'fighter', subclass: null, level: 1 }],
    ...(read.story ? { story: read.story } : {}), currency: read.coins, startingEquipment: 'skipped', startingEquipmentBg: 'skipped', abilityMethod: 'manual' };
  if (read.background) hero = pickBackground(hero, read.background, lists);
  if (read.species) hero = pickSpecies(hero, read.species, null);
  hero.abilities = { ...hero.abilities, ...read.scores };
  const spells = read.spells.map((id) => lists.spells.find((s) => s.id === id)).filter(Boolean);
  const caster = Boolean(derive(hero, sources).spellcasting);
  hero.spells = { known: caster ? spells.filter((s) => s.level === 0).map((s) => s.id) : [], prepared: caster ? spells.filter((s) => s.level > 0).map((s) => s.id) : [] };
  hero.inventory = [...read.items.map((i) => ({ ...carry(i), qty: i.qty, ...(i.attuned ? { attuned: true, equipped: true } : {}) })), ...read.loose.map((l) => ({ name: l.name, qty: l.qty }))];
  const out = answerFrom(hero, read, sources);
  hero = withSkills(out.hero, read, sources);
  // Gauntlets that make a score 19 hide the hero's own, and the sheet only has the 19.
  const hidden = ABILITIES.filter((a) => read.scores[a] > 8 && derive({ ...hero, abilities: { ...hero.abilities, [a]: 3 } }, sources).abilities[a] === read.scores[a]);
  hero.abilities = { ...hero.abilities, ...Object.fromEntries(hidden.map((a) => [a, 10])) };
  hero = raised(hero, read.scores, sources);
  const gifts = new Set((derive(hero, sources).grantedSpells || []).map((s) => s.name));
  const own = (id) => !gifts.has(lists.spells.find((s) => s.id === id)?.name);
  hero.spells = { known: hero.spells.known.filter(own), prepared: hero.spells.prepared.filter(own) };
  return { hero: dressed(hero, read.said.ac, sources), guessed: out.guessed, hidden };
}

/** What the first scores would cost, by points. Above 15 nothing can be bought, so each point there counts as three. */
const costOf = (abilities) => ABILITIES.reduce((n, a) => n + (POINT_BUY_COST[Math.max(8, Math.min(15, abilities[a]))] || 0) + 3 * Math.max(0, abilities[a] - 15), 0);

/**
 * Which scores the background and each "Ability Score Improvement" raised no sheet says, and the scores are the same
 * either way: each is answered with what leaves the plainest first scores.
 */
export function raised(hero, scores, sources) {
  if (Object.keys(scores).length < 6) return settleScores(hero, scores, sources);
  // More than 20 is no score these can lead to, so the choice is made as if it were 20.
  const most = Object.fromEntries(Object.entries(scores).map(([a, v]) => [a, Math.min(20, v)]));
  let next = hero;
  for (let turn = 0; turn < 12; turn += 1) {
    const c = derive(next, sources).choices.find((x) => /increase$/.test(x.key) && !x.value && x.options.length);
    if (!c) break;
    const all = c.options.map((o) => settleScores(answer(structuredClone(next), c, o.key), most, sources));
    next = all.sort((a, b) => costOf(a.abilities) - costOf(b.abilities))[0];
  }
  return settleScores(next, scores, sources);
}

/** Wear what makes the Armor Class of the sheet, or else the first armour in the pack. */
function dressed(hero, ac, sources) {
  const at = (test) => hero.inventory.map((i, n) => (i.kind === 'armor' && test(/shield/i.test(i.name)) ? n : -1)).filter((n) => n >= 0);
  const [suits, shields] = [at((s) => !s), at((s) => s)];
  const wear = (...on) => ({ ...hero, inventory: hero.inventory.map((i, n) => (on.includes(n) ? { ...i, equipped: true } : i)) });
  const ways = [...suits, -1].flatMap((a) => [...shields.slice(0, 1), -1].map((b) => wear(a, b)));
  return ways.find((w) => derive(w, sources).ac === ac) || wear(suits[0] ?? -1, shields[0] ?? -1);
}

/** The skills of the sheet that nothing else gives are the class's. */
export function withSkills(hero, read, sources) {
  const none = { ...hero, skills: [], expertise: [] };
  const given = new Set(Object.entries(derive(none, sources).skills).filter(([, s]) => s.proficient).map(([k]) => k));
  return { ...hero, skills: read.skills.filter((s) => !given.has(s)), expertise: read.expertise.filter((s) => !Object.entries(hero.choices || {}).some(([k, v]) => /expertise/i.test(k) && v === s)) };
}

const ROWS = [['hp', 'Hit points', (d) => d.hp.max], ['ac', 'Armor Class', (d) => d.ac], ['speed', 'Speed', (d) => d.speeds.walk],
  ['initiative', 'Initiative', (d) => d.initiative], ['prof', 'Proficiency', (d) => d.proficiencyBonus], ['dc', 'Spell DC', (d) => d.spellcasting?.saveDc ?? null]];

/** What the sheet says beside what the app works out: [{ key, name, pdf, app, same }]. */
export function compare(said, derived) {
  return ROWS.filter(([k, , of]) => said?.[k] !== undefined && of(derived) !== null)
    .map(([key, name, of]) => ({ key, name, pdf: said[key], app: of(derived), same: said[key] === of(derived) }));
}
