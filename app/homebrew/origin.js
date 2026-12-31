/**
 * A species, a background and a feat of the table's own: read from a page, put
 * right by the DM, and written in the shape the bundled ones have, so that what
 * reads those reads these unchanged.
 *
 * On the bench a trait or a benefit is a feature like a subclass's, in
 * `features`, so that its rules are guessed, changed and added in the same way
 * (rules.js, rule-form.js). What only the bench needs begins with `_`; `_guess`
 * names each field that the page did not say. finishedOrigin() is what is saved.
 *
 * Reading, checking and finishing need no DOM. originReview() draws.
 */

import { cap, el, inWords, md, NEW_KINDS } from '../core/store.js';
import { KIND_NEEDS, toolNames } from '../core/feats.js';
import { ABILITIES, ABILITY_NAMES, SIZES, SKILLS, slug } from '../core/rules2024.js';
import { fromBookPart, fromMarkdown, fromText, plain, wordsOf } from './blocks.js';
import { choiceWords, cleanTitle, findEdition, idFor, optionsBelow } from './reader.js';
import { entries, entry, untag } from './read-json.js';
import { validateEffect } from './effects.js';
import { acceptSuggestions, isOn } from './mapping.js';
import { afterPress, field, select, typed } from './correct.js';
import { reguess, reopen, same, stage } from './rules.js';

/** The kinds a hero picks one of in Build. A whole class has its own file (class.js), which puts itself in here. */
export const ORIGINS = ['species', 'background', 'feat', 'class'];
let wholeClass = null;
export const useClass = (how) => { wholeClass = how; };
export const isOrigin = (h) => ORIGINS.includes(h?.kind);
const LISTS = { species: 'species', background: 'backgrounds', feat: 'feats', class: 'classes' };
/** Where a hero picks it in Build. */
export const PICKED_AT = { species: 'Species', background: 'Background', feat: 'Feats', class: 'Class' };
const PARTS = { species: ['trait', 'Traits'], feat: ['benefit', 'What it gives'] };
const CATEGORIES = Object.keys(KIND_NEEDS);
const COUNTS = ['none', 'one', 'two', 'three', 'four', 'five', 'six'];

const an = (name) => (/^[aeiou]/i.test(name) ? 'an' : 'a');
export const list = (v) => (Array.isArray(v) ? v : []);
export const obj = (v) => (v && typeof v === 'object' && !Array.isArray(v) ? v : {});
export const live = (effects) => list(effects).filter((e) => e && typeof e === 'object' && e.type !== 'narrative_only');
const joined = (some) => some.map((s) => String(s || '').trim()).filter(Boolean).join('\n\n');
export const title = (s) => String(s).replace(/\b[a-z]/g, (c) => c.toUpperCase()).replace(/ Of /g, ' of ').replace(/'S\b/g, "'s");

/* ------------------------------------------------------------------ */
/* the bench                                                           */
/* ------------------------------------------------------------------ */

let fresh = 0;
export const part = (name, text, effects = null) => ({ id: `part-${fresh += 1}`, level: 1, name, text, ...(effects ? { effects } : {}) });

/** Onto the bench: the parts get their guesses, or the rules they came with. */
export function benched(record, parts, how) {
  const { features } = how({ id: `origin-${fresh += 1}`, name: record.name, class: null, ruleset: record.ruleset, pools: record._pools, features: parts });
  const out = { ...record, _uid: `origin-${fresh}`, _guess: record._guess || {}, features };
  return { ...out, _first: finishedOrigin(out) };
}

/**
 * What a hero only may choose counts for nobody: the rules that come from the words of an option are off, and those of
 * the feature that offers them stay. `choices` is [{ name, under: [names] }], as choicesInOne() gives them.
 */
export function quietOptions(o, choices) {
  for (const { name, under: options } of choices) {
    const f = o.features.find((x) => x.name === name && !x._list);
    const at = f ? f.text.indexOf(`**${options[0]}`) : -1;
    if (at < 0) continue;
    const alone = stage({ id: 'x', name: o.name, class: null, ruleset: o.ruleset, pools: o._pools, features: [{ ...part(name, f.text.slice(0, at)), level: f.level }] }).features[0];
    const its = new Set(alone.suggestions.filter((s) => isOn(s)).map((s) => JSON.stringify(s.effect)));
    f.suggestions = f.suggestions.map(({ opened, ...s }) => (!isOn(s) ? s : its.has(JSON.stringify(s.effect)) ? { ...s, opened } : { ...s, confidence: Math.min(s.confidence, 0.5) }));
  }
  if (choices.length) o._first = finishedOrigin(o);
  return o;
}

const EMPTY = {
  species: { creatureType: 'Humanoid', size: 'Medium', speed: 30 },
  background: { abilityScores: '', feat: '', skillProficiencies: '', toolProficiency: '', equipment: '' },
  feat: { category: 'General', prerequisite: null, repeatable: false, rule: { needs: {}, effects: [] } },
};
const empty = (kind, more = {}) => ({ id: '', kind, name: '', ruleset: '2024', sourceFile: null, custom: true, about: '', ...structuredClone(EMPTY[kind]), ...more });

/** One with nothing in it but what a person writes. */
export function blankOrigin(kind) {
  if (kind === 'class') return wholeClass.blank();
  const parts = PARTS[kind] ? [{ ...part('', ''), _edit: true }] : [];
  return { ...benched(empty(kind), parts, (b) => stage(b)), _blank: true };
}

/** One of the library, with its own rules and not with new guesses. */
export function openOrigin(saved) {
  if (saved.kind === 'class') return wholeClass.open(saved);
  const { traits, benefits, ...head } = structuredClone(saved);
  let parts = [];
  if (saved.kind === 'species') parts = list(traits).map((t) => part(t.name || '', t.text || '', t.effects || []));
  if (saved.kind === 'feat') {
    // `rules` says how many of the feat's rules, in their order, are of that benefit.
    const all = live(saved.rule?.effects);
    parts = list(benefits).map((b) => part(b.name || '', b.text || '', all.splice(0, b.rules || 0)));
    if (all.length && !parts.length) parts.push(part('', '', []));
    if (all.length) parts.at(-1).effects.push(...all);
  }
  const record = { ...empty(saved.kind), ...head, about: head.about ?? aboutOf(saved) };
  // Words made of the fields are made again on saving.
  if (saved.kind === 'feat' && record.prerequisite === needsWords(record)) record.prerequisite = null;
  const out = { ...benched(record, parts, (b) => reopen(b)), _saved: saved };
  return { ...out, _first: finishedOrigin(out) };
}

/** The words of a record that has them in its text only: a file from another hand. */
function aboutOf(saved) {
  const said = list(saved.benefits).map((b) => benefitWords(b));
  return String(saved.text || '').split('\n\n').filter((p) => !said.includes(p))
    .map((p) => p.split('\n').filter((l) => !/^(?:\*\*|_)(?:Creature Type|Size|Speed|Ability Scores|Feat|Skill Proficiencies|Tool Proficiency|Equipment|Prerequisite):(?:\*\*|_)/.test(l)).join('\n')).filter(Boolean).join('\n\n');
}
const benefitWords = (b) => (b.name ? `_${b.name}._ ${b.text}` : b.text);

/** Was anything changed here since it was opened? */
export const originTouched = (o) => !same(finishedOrigin(o), o._first);

/* ------------------------------------------------------------------ */
/* reading                                                             */
/* ------------------------------------------------------------------ */

const LABEL = /^(ability scores?(?: (?:increases?|improvements?))?|feats?|skill proficienc(?:y|ies)|tool proficienc(?:y|ies)|equipment|languages?|creature type|size|speed|age|alignment|prerequisites?)$/i;
const LINE = /^((?:ability scores?|feat|skill proficienc(?:y|ies)|tool proficienc(?:y|ies)|equipment|languages?|creature type|size|speed|prerequisites?)) ?[:.] +(\S.*)$/i;
const KIND_LINE = /^(?:(?:homebrew|new|origin|general|fighting style|epic boon|2014|2024|5e) )*(?:species|race|ancestry|lineage|background|feat)$/i;
/** Several names in one run of text, as a PDF gives them. */
const RUN_ON = /(?:^|[.\n] *)(?:Age|Size|Speed|Languages|Ability Score Increase)\. /;
const NAMED = /(?<=^|[.!:] |\n)((?:[A-Z][\w'-]*)(?: (?:[A-Z][\w'-]*|of|the|and|with|in|to|a|an|for)){0,5})[.:] +(?=[A-Z"])/g;

/** "Snore. Nobody can sleep. Damp. You ..." as the text before the first name, and each name with its text. */
function splitNames(text) {
  const found = [...text.matchAll(NAMED)];
  const parts = [];
  found.forEach((m, i) => {
    const words = text.slice(m.index + m[0].length, found[i + 1]?.index).trim();
    // "Size. Small. Speed. 25 feet.": Small is what the size is, and no name.
    if (parts.length && !parts.at(-1).text) parts.at(-1).text = `${m[1]}. ${words}`.trim();
    else parts.push({ name: m[1], text: words });
  });
  return { before: text.slice(0, found[0]?.index ?? text.length).trim(), parts };
}

const TRAITS = /\btraits?$/i;
/** The page as { intro: [text], parts: [{ name, text, head }] }: names with what stands under each. */
function sectionsOf(blocks, name, kind) {
  const intro = [];
  const parts = [];
  let cur = null;
  const open = (p) => { cur = p; parts.push(p); };
  const text = (words) => {
    if (kind === 'feat' && !cur && /following benefits\W*$/i.test(intro.at(-1) || '')) open({ name: '', text: words });
    else if (cur && !(cur.lead && LABEL.test(cur.name))) cur.text = joined([cur.text, words]);
    else { cur = null; intro.push(words); }
  };
  for (const b of blocks) {
    if (b.t === 'h') {
      const said = cleanTitle(b.text).name;
      if (said !== name && !KIND_LINE.test(said)) open({ name: plain(b.text), text: '', head: true });
      else cur = null;
    } else if (b.lead && RUN_ON.test(b.rest || '')) splitNames(`${b.lead}. ${b.rest}`).parts.forEach((p) => open({ ...p, lead: true }));
    else if (b.lead) open({ name: b.lead, text: b.rest || '', lead: true });
    else if (b.t === 'table') text(wordsOf(b));
    else if (kind === 'feat' && /^\u2022 /.test(b.text) && !(cur?.name && !LABEL.test(cur.name))) open({ name: '', text: b.text.slice(2) });
    else if (RUN_ON.test(b.text) || (kind === 'feat' && /following benefits[.:] /i.test(b.text))) {
      const at = kind === 'feat' ? /^[\s\S]*?following benefits[.:] /i.exec(b.text)?.[0] || '' : '';
      const got = splitNames(b.text.slice(at.length));
      if (at) text(at.trim());
      if (got.before) { if (at) open({ name: '', text: got.before }); else text(got.before); }
      got.parts.forEach((p) => open({ ...p, lead: true }));
    } else {
      const loose = [];
      for (const line of b.text.split('\n')) {
        const m = LINE.exec(line);
        if (m) { if (loose.length) text(loose.splice(0).join('\n')); open({ name: m[1], text: m[2], lead: true }); }
        else if (!KIND_LINE.test(line.trim())) loose.push(line);
      }
      if (loose.length) text(loose.join('\n'));
    }
  }
  return { intro, parts: parts.filter((p) => p.text.trim() || TRAITS.test(p.name)) };
}

export const abilitiesIn = (text) => ABILITIES.filter((a) => new RegExp(`\\b${ABILITY_NAMES[a]}\\b`, 'i').test(text));
export const skillsIn = (text) => Object.keys(SKILLS).map((s) => [text.toLowerCase().search(new RegExp(`\\b${s}\\b`)), s]).filter(([at]) => at >= 0)
  .sort((a, b) => a[0] - b[0]).map(([, s]) => title(s));

/**
 * What was read, on the bench. `found` is { kind, name } with one of
 *   _part  { blocks, meta }        a page (reader.js)
 *   _json  an entry of a JSON file (read-json.js), ours or 5etools'
 *   _row   { name, text, page }    an entry of a PDF book, `_meta` beside it
 */
export function readOrigin(found, kind = found.kind) {
  if (kind === 'class') return wholeClass.read(found);
  const meta = found._part?.meta || found._meta || {};
  if (found._json?.kind === kind) return readOurs(found._json, meta);
  const row = found._row && String(found._row.text || '');
  const blocks = found._part?.blocks || (found._json ? toolsBlocks(found._json, kind)
    : /\*\*|^#/m.test(row) ? fromBookPart(row) || fromMarkdown(row) : fromText(row));
  const name = (found.name || '').replace(kind === 'species' ? / traits$/i : /$^/, '');
  const all = [name, ...blocks.map((b) => (b.t === 'h' ? b.text : plain(wordsOf(b))))].join('\n');
  const sections = sectionsOf(blocks, name, kind);
  const record = empty(kind, { name, sourceFile: meta.filename || null, _guess: {} });
  const parts = { species: readSpecies, background: readBackground, feat: readFeat }[kind](record, sections, all);
  const out = benched(record, parts.map((p) => part(p.name, p.text)), (b) => stage(b));
  return quietOptions(out, record._choices || []);
}

/** The first part of that name, taken out of the page. */
function take(sections, re) {
  const at = sections.parts.findIndex((p) => re.test(p.name));
  return at < 0 ? null : sections.parts.splice(at, 1)[0].text;
}
const under = (p) => `**${p.name.replace(/[.:]$/, '')}.** ${p.text}`;

function readSpecies(record, sections, all) {
  const { parts, intro } = sections;
  // What stands before the traits tells about them: where they live, what they look like.
  const at = parts.findIndex((p) => !p.head || LABEL.test(p.name) || TRAITS.test(p.name));
  if (at > 0) intro.push(...parts.splice(0, at).map(under));
  for (const p of parts.filter((x) => TRAITS.test(x.name))) { intro.push(p.text); parts.splice(parts.indexOf(p), 1); }
  const type = take(sections, /^creature type$/i);
  const size = take(sections, /^size$/i);
  const speed = take(sections, /^speed$/i);
  record.creatureType = plain(type || '').split(/[.,\n]/)[0].trim() || 'Humanoid';
  if (!type) record._guess.creatureType = true;
  const sized = SIZES.find((s) => s === new RegExp(`\\b(${SIZES.join('|')})\\b`).exec(size || '')?.[1]);
  record.size = sized || 'Medium';
  if (!sized) record._guess.size = true;
  else if (size.length > 30) intro.push(`**Size.** ${size}`);
  const feet = Number(/(\d+)[ -]?(?:feet|foot|ft)/i.exec(speed || '')?.[1]);
  record.speed = feet || 30;
  if (!feet) record._guess.speed = true;
  record._raises = parts.some((p) => /^ability score (?:increase|improvement)s?$/i.test(p.name));
  record.ruleset = type ? '2024' : record._raises ? '2014' : findEdition(all);
  // Nothing here counts an age or a language: they are words about the people.
  for (const p of parts.filter((x) => /^(?:age|alignment|languages?)$/i.test(x.name))) intro.push(under(p));
  record.about = joined(intro);
  const traits = pickedFrom(record, parts.filter((p) => !/^(?:age|alignment|languages?)$/i.test(p.name)));
  // "30 feet, and you can swim as fast" is more than a number.
  if (/\b(?:fly|swim|climb|burrow)/i.test(speed || '')) traits.unshift({ name: 'Speed', text: speed });
  return traits;
}

/** "Choose one of the following legacies": those below are no traits of everybody. They go into that one, and the review says so. */
function pickedFrom(record, parts) {
  record._choices = [];
  const out = [];
  for (let i = 0; i < parts.length; i += 1) {
    const p = parts[i];
    out.push(p);
    if (!parts[i + 1]) continue;
    let end = i + 2;
    while (end < parts.length && Boolean(parts[end].head) === Boolean(parts[i + 1].head)) end += 1;
    const some = optionsBelow(p.text, parts.slice(i + 1, end).map((x) => x.name));
    if (!some) continue;
    end = i + 1 + some;
    const below = parts.slice(i + 1, end);
    out[out.length - 1] = { ...p, text: joined([p.text, ...below.map(under)]) };
    record._choices.push({ name: p.name, under: below.map((x) => x.name) });
    (record._warn ||= []).push(choiceWords(record._choices.at(-1)));
    i = end - 1;
  }
  return out;
}

function readBackground(record, sections, all) {
  const text = (re) => plain(take(sections, re) || '').replace(/\.$/, '').trim();
  const scores = text(/^ability scores?$/i);
  const feat = text(/^feats?$/i);
  const skills = text(/^skill proficienc/i);
  record.abilityScores = abilitiesIn(scores).map((a) => ABILITY_NAMES[a]).join(', ');
  record.feat = feat.replace(/\s*\(see\b.*$/i, '').trim();
  const named = skillsIn(skills);
  record.skillProficiencies = named.slice(0, 2).join(' and ');
  if (named.length > 2 || /\bchoose\b/i.test(skills)) {
    if (named.length) record._guess.skillProficiencies = true;
    sections.intro.push(`**Skill Proficiencies.** ${skills}`);
  }
  record.toolProficiency = text(/^tool proficienc/i);
  record.equipment = text(/^equipment$/i);
  record.ruleset = scores || feat ? '2024' : findEdition(all);
  record.about = joined([...sections.intro, ...sections.parts.map(under)]);
  return [];
}

const PREREQUISITE = /[Pp]rerequisites?\s*:\s*(.+?)(?=\s*\)|\n|\.(?:\s|$)|\s(?=(?:You|Your|The|When|Whenever|While|As|This)\b)|$)/;

function readFeat(record, sections, all) {
  const { parts, intro } = sections;
  const told = take(sections, /^prerequisites?$/i);
  const needs = PREREQUISITE.exec(told ? `Prerequisite: ${told}` : all)?.[1] || '';
  // In a book's page the text of the feat runs on in the same line.
  if (told && told.length > needs.length + 1) intro.unshift(told.slice(needs.length).replace(/^[.\s]+/, ''));
  // The line that said what it is and what it needs is in the fields now.
  const head = /^\W*(?:(?:origin|general|epic boon|fighting style) )?(?:feat\b)?\W*(?:prerequisites?\s*:.*?\)?)?\W*$/i;
  const words = intro.map((t) => (needs ? t.replace(new RegExp(`^[(\\W]*prerequisites?\\s*:\\s*${needs.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\)?\\s*`, 'i'), '') : t)).filter((t) => !head.test(t));
  const kind = /\b(origin|general|fighting style|epic boon)\s+feat\b/i.exec(all.slice(0, 600))?.[1];
  record.category = CATEGORIES.find((c) => c.toLowerCase() === kind?.toLowerCase()) || 'General';
  if (!kind) record._guess.category = true;
  record.prerequisite = plain(needs).replace(/\.$/, '').trim() || null;
  const level = Number(/\blevel (\d+)|\b(\d+)(?:st|nd|rd|th)[- ]level/i.exec(needs)?.slice(1).find(Boolean)) || 0;
  const score = Number(/\b(1\d|20)\b(?!(?:st|nd|rd|th))/.exec(needs.replace(/level \d+/i, ''))?.[1]) || 0;
  const by = abilitiesIn(needs);
  record.rule = { needs: { ...(level > (KIND_NEEDS[record.category].level || 0) ? { level } : {}),
    ...(score && by.length ? { anyScore: Object.fromEntries(by.map((a) => [a, score])) } : {}) }, effects: [] };
  record.repeatable = /\brepeatable\b|\btake this feat (?:more than once|multiple times|again)\b/i.test(all) && !/can(?:'t|not) take this feat (?:more than once|again)/i.test(all);
  record.ruleset = kind || /\blevel \d+\+/i.test(needs) ? '2024' : findEdition(all);
  const rise = /\bincrease (?:your|one|an|two|either|strength|dexterity|constitution|intelligence|wisdom|charisma)\b([^.]*?)\bby (\d)\b/i.exec(all);
  if (rise) {
    const named = abilitiesIn(rise[0]);
    record.rule.increase = { type: 'ability_increase', abilities: named.length ? named : [...ABILITIES], max: 20,
      ...(Number(rise[2]) === 2 ? { points: 2 } : {}) };
  }
  // A feat that is one run of words is one benefit, so that a rule can be put to it.
  if (!parts.length && words.length) parts.push({ name: '', text: joined(words.splice(0)) });
  record.about = joined(words);
  return parts;
}

/** A record this app wrote. A file is somebody else's hand all the same: text, numbers, and rules that are sound. */
function readOurs(d, meta) {
  const str = (v) => (typeof v === 'string' || typeof v === 'number' ? String(v).trim() : '');
  const sound = (effects) => live(effects).filter((e) => !validateEffect(e).length || (e.type === 'ability_increase' && obj(e.add)));
  const words = (v) => list(v).map((x) => ({ name: str(x?.name), text: str(x?.text), effects: sound(x?.effects), rules: Number(x?.rules) || 0 })).filter((x) => x.name || x.text);
  const record = { ...empty(d.kind), name: str(d.name), ruleset: /2014/.test(str(d.ruleset)) ? '2014' : '2024', sourceFile: meta.filename || str(d.sourceFile) || null, text: str(d.text),
    ...(typeof d.about === 'string' ? { about: d.about } : { about: undefined }) };
  if (d.kind === 'species') {
    Object.assign(record, { creatureType: str(d.creatureType) || 'Humanoid', size: SIZES.includes(d.size) ? d.size : 'Medium', speed: Number(d.speed) || 30, traits: words(d.traits) });
  } else if (d.kind === 'background') {
    for (const k of Object.keys(EMPTY.background)) record[k] = str(d[k]);
  } else {
    const rule = obj(d.rule);
    const up = list(obj(rule.increase).abilities).filter((a) => ABILITIES.includes(a));
    const { level, feature, anyScore } = obj(rule.needs);
    Object.assign(record, { category: CATEGORIES.includes(d.category) ? d.category : 'General', prerequisite: str(d.prerequisite) || null, repeatable: d.repeatable === true, benefits: words(d.benefits),
      rule: { needs: { ...(Number(level) > 0 ? { level: Number(level) } : {}), ...(str(feature) ? { feature: str(feature) } : {}),
        ...(isScores(anyScore) ? { anyScore: { ...anyScore } } : {}) },
      ...(up.length ? { increase: { type: 'ability_increase', abilities: up, max: Number(rule.increase.max) || 20, ...(Number(rule.increase.points) === 2 ? { points: 2 } : {}) } } : {}), effects: sound(rule.effects) } });
  }
  const { _saved, _first, ...out } = openOrigin(record);
  delete out.text;
  return { ...out, _first: finishedOrigin(out) };
}
const isScores = (v) => Object.keys(obj(v)).length > 0 && Object.entries(v).every(([a, n]) => ABILITIES.includes(a) && Number.isFinite(n));

/** An entry of a 5etools file as the blocks of a page. */
function toolsBlocks(d, kind) {
  const out = [{ t: 'h', level: 1, text: String(d.name) }];
  const add = (lead, rest) => { if (rest) out.push({ t: 'p', lead, rest: plain(rest), text: `${lead}. ${plain(rest)}` }); };
  const keys = (v) => list(v).flatMap((x) => Object.entries(obj(x)).filter(([, on]) => on === true || typeof on === 'number').map(([k]) => title(untag(k).split('|')[0])));
  const from = (v) => list(v).flatMap((x) => obj(obj(x).choose).from || obj(obj(obj(x).choose).weighted).from || Object.keys(obj(x)).filter((k) => ABILITIES.includes(k)))
    .filter((a, i, l) => ABILITY_NAMES[a] && l.indexOf(a) === i).map((a) => ABILITY_NAMES[a]);
  if (kind === 'species') {
    add('Creature Type', list(d.creatureTypes).filter((x) => typeof x === 'string').map(cap).join(', '));
    add('Size', list(typeof d.size === 'string' ? [d.size] : d.size).map((s) => SIZES.find((x) => x[0] === s)).filter(Boolean).join(' or '));
    const s = typeof d.speed === 'number' ? { walk: d.speed } : obj(d.speed);
    add('Speed', [s.walk ? `${s.walk} feet` : '', ...Object.entries(s).filter(([k, v]) => k !== 'walk' && v).map(([k, v]) => `you have a ${k} speed of ${v === true ? s.walk || 30 : v} feet`)].filter(Boolean).join(', '));
    const up = list(d.ability).flatMap((x) => Object.entries(obj(x)).filter(([k, n]) => ABILITY_NAMES[k] && typeof n === 'number').map(([k, n]) => `Your ${ABILITY_NAMES[k]} score increases by ${n}.`)).join(' ');
    add('Ability Score Increase', up || (list(d.ability).length ? 'You raise ability scores of your choice.' : ''));
  } else if (kind === 'background') {
    add('Ability Scores', from(d.ability).join(', '));
    add('Feat', keys(d.feats)[0]?.replace(/;\s*(\w+)$/, (_, l) => ` (${cap(l)})`));
    add('Skill Proficiencies', keys(d.skillProficiencies).join(' and '));
    add('Tool Proficiency', keys(d.toolProficiencies).join(', '));
  } else {
    const called = { O: 'Origin', G: 'General', FS: 'Fighting Style', EB: 'Epic Boon' }[String(d.category || '').split(':')[0]];
    if (called) out.push({ t: 'p', text: `${called} Feat` });
    add('Prerequisite', list(d.prerequisite).slice(0, 1).flatMap((p) => [p.level ? `Level ${obj(p.level).level || p.level}+` : '',
      list(p.ability).flatMap((a) => Object.entries(obj(a)).map(([k, n]) => `${ABILITY_NAMES[k] || k} ${n}+`)).join(' or '), p.other ? untag(p.other) : '']).filter(Boolean).join(', '));
    const up = from(d.ability);
    if (up.length) add('Ability Score Increase', `Increase your ${up.join(' or ')} score by ${list(d.ability).map((a) => obj(obj(a).choose).amount).find(Boolean) || 1}, to a maximum of 20.`);
    if (d.repeatable) add('Repeatable', 'You can take this feat more than once.');
  }
  const had = new Set(out.map((b) => b.lead?.toLowerCase()).filter(Boolean));
  const named = (e) => { const lead = plain(untag(e.name)).replace(/[.:]$/, ''); if (!had.has(lead.toLowerCase())) add(lead, e.entry ? entry(e.entry) : entries(e.entries || e.items)); };
  for (const e of list(d.entries)) {
    if (e?.type === 'list' && list(e.items).some((i) => i?.name)) list(e.items).forEach((i) => (i?.name ? named(i) : out.push({ t: 'p', text: entry(i) })));
    else if (e?.type === 'list') out.push(...list(e.items).map((i) => ({ t: 'p', text: `\u2022 ${plain(entry(i))}` })));
    else if (e?.name) named(e);
    else { const text = plain(entry(e)); if (text) out.push({ t: 'p', text }); }
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* what is wrong with it                                               */
/* ------------------------------------------------------------------ */

const whatIs = (h) => (h.kind === 'class' ? 'a class' : isOrigin(h) ? `a ${h.kind}` : 'a subclass');
/** One of the library stands where this one would go. */
export const takenWords = (h) => `You have "${h.name || h.id}" already, and it is ${whatIs(h)}. Give this one another name.`;
/** A page of a subclass, and the library has one of the new kinds by that id. */
export const otherKindThere = (h) => Boolean(h) && NEW_KINDS.includes(h.kind);

/**
 * What stops a save, as { say, at, part? }, or null. An id never means two
 * things: a hero's subclass is looked up among all homebrew by its id.
 * `subclasses` is the bundled ones, as [{ id, name }].
 */
export function originLacks(record, lists, homebrew, subclasses) {
  const at = '.hb-name';
  const id = record.name.trim() ? idFor(record.name) : '';
  if (!id) return { say: 'Give it a name.', at };
  const named = (x) => x.id === id || idFor(x.name || '') === id;
  const book = (lists[LISTS[record.kind]] || []).find((x) => !NEW_KINDS.includes(x.kind) && named(x));
  if (book) return { say: `The rules have ${an(book.name)} ${book.name} already. Give yours another name.`, at, rules: true };
  const sub = subclasses.find(named);
  if (sub) return { say: `The rules have a subclass called ${sub.name}. Give yours another name.`, at };
  const other = (homebrew || []).find((h) => h.id !== record._saved?.id && named(h));
  if (other) return { say: takenWords(other), at };
  if (record.kind === 'class') return wholeClass.lacks(record);
  if (record.kind === 'species') {
    const nameless = record.features.find((f) => !f.name.trim() && (f.text.trim() || (f.suggestions || []).length));
    if (nameless) return { say: 'One trait has no name yet.', at: `[data-keep="${placeOf(record, nameless)}:name"]`, part: nameless };
  }
  return null;
}

/** What is not by the rules for making one (SRD 5.2.1, "Creating a Background"), or was not found: said, and never refused. */
export function originWarns(record, lists) {
  const out = [...(record._warn || [])];
  const g = record._guess || {};
  if (record.kind === 'species') {
    if (g.speed) out.push(`No speed was found, so it says ${record.speed} feet. Put it right if it is another.`);
    if (g.size) out.push(`No size was found, so it says ${record.size}. Put it right if it is another.`);
    if (record.features.some((f) => /^ability score (?:increase|improvement)s?$/i.test(f.name))) {
      out.push('In the 2024 rules a species raises no score; the background does. This line is kept as words.');
    }
    for (const f of acceptSuggestions(record).features) {
      const level = /\b(?:at|reach|from) (?:level (\d+)|(\d+)(?:st|nd|rd|th) level)/i.exec(f.text)?.slice(1).find(Boolean);
      if (level > 1 && live(f.effects).length) out.push(`"${f.name}" names level ${level}. Its rules count from level 1, for a species has no levels.`);
    }
  }
  if (record.kind === 'background') {
    const scores = abilitiesIn(record.abilityScores);
    const old = record.ruleset === '2014' && !scores.length && !record.feat;
    if (old) out.push('This is a background of the 2014 rules: it names no abilities and no feat. Choose them here, or a hero who takes it gets neither.');
    else if (scores.length !== 3) out.push(`A background gives three abilities. This one names ${COUNTS[scores.length]}.`);
    if (!record.feat && !old) out.push('No feat was found. A background gives one Origin feat.');
    if (record.feat) {
      const feat = featCalled(record.feat, lists.feats);
      if (!feat) out.push(`There is no feat called ${record.feat} here. Add it first, or choose another.`);
      else if (feat.category !== 'Origin') out.push(`${feat.name} is ${an(feat.category)} ${feat.category} feat. The rules give a background an Origin feat.`);
    }
    const skills = skillsIn(record.skillProficiencies);
    if (skills.length !== 2) out.push(`A background gives two skills. This one names ${COUNTS[skills.length]}.`);
    if (!record.toolProficiency.trim()) out.push('A background gives one tool. This one names none.');
  }
  if (record.kind === 'feat' && g.category) out.push('No kind was found, so it says General. A General feat needs level 4.');
  return out;
}

const bare = (name) => String(name || '').replace(/\s*\((?:Cleric|Druid|Wizard)\)\s*$/i, '').trim();
const featCalled = (name, feats) => (feats || []).find((f) => slug(f.name) === slug(bare(name)) || f.id === slug(bare(name)));

/* ------------------------------------------------------------------ */
/* what is saved                                                       */
/* ------------------------------------------------------------------ */

const headLines = (rows) => rows.filter(([, v]) => v).map(([k, v]) => `**${k}:** ${v}`).join('\n');

/** The record to write: the shape of a bundled one, with nothing of the bench in it. */
export function finishedOrigin(record, lists = null) {
  if (record.kind === 'class') return wholeClass.finish(record);
  const { features, traits, benefits, text, ...rest } = record;
  const out = Object.fromEntries(Object.entries(rest).filter(([k, v]) => !k.startsWith('_') && v !== undefined));
  const parts = acceptSuggestions(record).features.filter((f) => f.name.trim() || f.text.trim() || live(f.effects).length)
    .map((f) => ({ name: f.name.trim(), text: f.text.trim(), effects: live(f.effects) }));
  Object.assign(out, { id: record._saved?.id || idFor(record.name), name: record.name.trim(), custom: true, about: String(record.about || '').trim() });
  if (record.kind === 'species') {
    // derive.js reads the size and the speed out of the text, as it does for the bundled ones.
    out.text = joined([headLines([['Creature Type', out.creatureType], ['Size', out.size], ['Speed', `${out.speed} feet`]]), out.about]);
    out.traits = parts;
  } else if (record.kind === 'background') {
    out.text = joined([headLines([['Ability Scores', out.abilityScores], ['Feat', out.feat], ['Skill Proficiencies', out.skillProficiencies],
      ['Tool Proficiency', out.toolProficiency], ['Equipment', out.equipment]]), out.about]);
    // A feat whose id is not made of its name (renamed, or in other letters) is found by its id.
    if (lists) {
      const feat = featCalled(out.feat, lists.feats);
      delete out.featId;
      if (feat && feat.id !== slug(bare(out.feat))) out.featId = feat.id;
    }
  } else {
    const { needs = {}, increase, ...rule } = record.rule || {};
    out.prerequisite = record.prerequisite || needsWords(record);
    out.benefits = parts.map(({ name, text: said, effects }) => ({ name, text: said, ...(effects.length ? { rules: effects.length } : {}) }));
    out.text = joined([record.prerequisite ? `_Prerequisite:_ ${record.prerequisite}` : '', out.about, ...parts.map(benefitWords)]);
    // The server looks for `type` to know that a rule of this table can move a save DC.
    const most = record.category === 'Epic Boon' ? 30 : 20;
    out.rule = { ...rule, needs, ...(increase?.abilities?.length ? { increase: { ...increase, type: 'ability_increase',
      max: [20, 30, undefined].includes(increase.max) ? most : increase.max } } : {}), effects: parts.flatMap((p) => p.effects) };
  }
  return out;
}

/** What a feat needs, in words, by its kind and its fields. */
function needsWords({ category, rule }) {
  const { level = 0, feature, anyScore } = rule?.needs || {};
  const kind = KIND_NEEDS[category] || KIND_NEEDS.General;
  const at = Math.max(level, kind.level || 0);
  const named = kind.feature || feature;
  return [at ? `Level ${at}+` : '', named ? `${named} feature` : '',
    anyScore ? Object.entries(anyScore).map(([a, n]) => `${ABILITY_NAMES[a]} ${n}+`).join(' or ') : ''].filter(Boolean).join('; ') || null;
}

/** The line under its name in the library. */
export function originLine(h) {
  const n = (some, one, many = `${one}s`) => `${some} ${some === 1 ? one : many}`;
  const from = h.sourceFile || 'by hand';
  if (h.kind === 'class') return [...wholeClass.line(h), from].join(' \u00b7 ');
  if (h.kind === 'species') return [n(list(h.traits).length, 'trait'), n(list(h.traits).flatMap((t) => live(t.effects)).length, 'rule'), from].join(' \u00b7 ');
  if (h.kind === 'background') return [n(abilitiesIn(String(h.abilityScores || '')).length, 'ability', 'abilities'), h.feat || 'no feat', n(skillsIn(String(h.skillProficiencies || '')).length, 'skill'), from].join(' \u00b7 ');
  const level = Math.max(KIND_NEEDS[h.category]?.level || 0, Number(h.rule?.needs?.level) || 0);
  return [h.category || 'General', level ? `needs level ${level}` : h.category === 'Fighting Style' ? 'needs the Fighting Style feature' : null, n(live(h.rule?.effects).length, 'rule'), from].filter(Boolean).join(' \u00b7 ');
}

/** Who has it, by name. A feat is held in a slot of `choices` or in the old list. */
export const holdersOf = (h, characters) => (characters || []).filter((c) => (h.kind === 'class' ? list(c.classes).some((e) => String(e.class).toLowerCase() === h.id)
  : h.kind === 'feat'
  ? list(c.feats).includes(h.id) || Object.values(c.choices || {}).includes(h.id) : c[h.kind] === h.id)).map((c) => c.name || 'A hero without a name');

export function removeWords(h, characters) {
  const names = holdersOf(h, characters);
  if (!names.length) return `Remove ${h.name}? No hero has it.`;
  const said = names.length > 4 ? `${names.slice(0, 3).join(', ')} and ${names.length - 3} more` : inWords(names);
  const one = names.length === 1;
  const lost = { species: 'its traits', background: 'its skills and its feat', feat: 'what it gives', class: 'its features, and no hit points are counted' }[h.kind];
  return `Remove ${h.name}? ${said} ${one ? 'has' : 'have'} it, and ${one ? 'the sheet loses' : 'their sheets lose'} ${lost}.`;
}

/* ------------------------------------------------------------------ */
/* the review                                                          */
/* ------------------------------------------------------------------ */

export const placeOf = (o, f) => `origin:${o._uid}:${f.id}`;
export const small = (label, onClick, extra = {}) => el('button', { type: 'button', class: 'act ghost small', onClick, ...extra }, label);

/**
 * The review of one on the bench, drawn anew each time.
 * @param hooks { draw, redrawAt(at), save(), discard(), lists, tools: [name], rules(f, id) -> nodes }
 */
export function originReview(o, hooks) {
  if (o.kind === 'class') return wholeClass.review(o, hooks);
  const { draw, lists } = hooks;
  const at = `origin:${o._uid}`;
  const set = (key, value, later = false) => { o[key] = value; delete o._guess[key]; if (later) afterPress(draw); else draw(); };
  /** A labelled field, and the word that says nobody wrote this down. */
  const say = (label, input, key = null, wide = false) => {
    const box = field(label, input, wide);
    if (key && o._guess[key]) box.append(el('small', { class: 'is-warn hb-guess' }, 'A guess'));
    return box;
  };
  const line = (label, key, more = {}) => say(label, el('input', { type: 'text', value: o[key] ?? '', maxlength: '200', autocomplete: 'off', 'data-keep': `${at}:${key}`, ...more,
    onInput: typed((e) => { o[key] = e.target.value; delete o._guess[key]; }), onChange: () => afterPress(draw) }), key);
  const area = (label, key, rows, hint = null) => {
    const box = say(label, el('textarea', { rows, 'data-keep': `${at}:${key}`, onInput: typed((e) => { o[key] = e.target.value; }), onChange: () => afterPress(draw) }, o[key] || ''), key, true);
    if (hint) box.append(el('small', { class: 'muted' }, hint));
    return box;
  };

  const panel = el('div', { class: 'panel rivets hb-review hb-origin', 'data-brew': o._uid },
    el('h3', { tabindex: '-1' }, o.name || `A new ${o.kind}`),
    el('p', { class: 'muted' }, `${o.kind} \u00b7 ${o.ruleset}`));
  if (o._saved) panel.append(el('p', { class: 'muted' }, 'This is in your library. Saving changes it for every hero who has it.'));
  const name = line('Name', 'name', { class: 'hb-name', maxlength: '120' });
  panel.append(el('div', { class: 'hb-head' }, name,
    say('Edition', select([['2014', '2014'], ['2024', '2024']], o.ruleset, (v) => set('ruleset', v), `${at}:ruleset`)),
    ...{ species: speciesFields, background: backgroundFields, feat: featFields }[o.kind](o, { at, set, say, line, area, draw, lists, tools: hooks.tools })));

  const [one, heading] = PARTS[o.kind] || [];
  if (one) {
    panel.append(el('h4', {}, heading));
    o.features.forEach((f, i) => panel.append(partRow(o, f, i, one, hooks)));
    const row = el('div', { class: 'btnrow' }, small(`Add a ${one}`, () => {
      const f = { ...part('', ''), suggestions: [], _edit: true };
      o.features.push(f);
      hooks.redrawAt(`${placeOf(o, f)}:name`);
    }, { class: 'act ghost small hb-add' }));
    if (o._taken) row.append(small(`Put ${o._taken.f.name || `the ${one}`} back`, () => { o.features.splice(o._taken.i, 0, o._taken.f); o._taken = null; draw(); }, { class: 'act ghost small hb-undo' }));
    panel.append(row);
  }
  const warns = originWarns(o, lists);
  if (warns.length) panel.append(el('div', { class: 'hb-left', role: 'status' }, warns.map((w) => el('p', { class: 'is-warn' }, w))));
  panel.append(el('div', { class: 'btnrow' },
    el('button', { type: 'button', class: 'act', onClick: hooks.save }, 'Save'),
    el('button', { type: 'button', class: 'act ghost', onClick: hooks.discard }, o._saved ? 'Close' : 'Discard')));
  return panel;
}

const pairs = (names) => names.map((n) => [n, n]);
/** What it says now stays in the list, also when nobody here knows it. */
const withNow = (options, now) => (!now || options.some(([v]) => v === now) ? options : [...options, [now, `${now} (not here)`]]);

function speciesFields(o, { at, set, say, line, area }) {
  const speed = el('input', { type: 'number', min: '0', max: '200', step: '5', value: String(o.speed), 'data-keep': `${at}:speed`,
    onInput: typed((e) => { o.speed = Math.max(0, Math.round(Number(e.target.value)) || 0); }), onChange: () => set('speed', o.speed || 30, true) });
  return [line('Creature type', 'creatureType'), say('Size', select(pairs(SIZES), o.size, (v) => set('size', v), `${at}:size`), 'size'),
    say('Speed, in feet', speed, 'speed'), area('About them, in words', 'about', '4')];
}

function backgroundFields(o, { at, set, say, area, line, lists, tools }) {
  const three = abilitiesIn(o.abilityScores).map((a) => ABILITY_NAMES[a]);
  const two = skillsIn(o.skillProficiencies);
  const pick = (label, key, all, now, i, join) => {
    const box = select([['', 'Choose one'], ...pairs(all.filter((x) => x === now[i] || !now.includes(x)))], now[i] || '', (v) => {
      const next = [...now];
      next[i] = v;
      set(key, next.filter(Boolean).join(join));
    }, `${at}:${key}:${i}`);
    box.setAttribute('aria-label', `${label}, ${i + 1}`);
    return box;
  };
  const group = (label, key, n, all, now, join) => el('fieldset', { class: 'field is-wide rule-checks hb-picks' }, el('legend', {}, label),
    el('div', {}, Array.from({ length: Math.max(n, now.length) }, (_, i) => pick(label, key, all, now, i, join))),
    o._guess[key] ? el('small', { class: 'is-warn hb-guess' }, 'A guess') : null);
  const feats = (lists.feats || []).filter((f) => f.category === 'Origin').flatMap((f) => (f.id === 'magic-initiate' ? ['Cleric', 'Druid', 'Wizard'].map((l) => [`${f.name} (${l})`, `${f.name} (${l})`])
    : [[f.name, NEW_KINDS.includes(f.kind) ? `${f.name} (homebrew)` : f.name]]));
  const other = featCalled(o.feat, lists.feats);
  const now = feats.find(([v]) => slug(v) === slug(o.feat))?.[0] || o.feat;
  const tool = line('Tool', 'toolProficiency', { list: `${at}:tools` });
  tool.append(el('datalist', { id: `${at}:tools` }, (tools || []).map((t) => el('option', { value: t }))));
  return [group('Three abilities', 'abilityScores', 3, ABILITIES.map((a) => ABILITY_NAMES[a]), three, ', '),
    say('Feat', select([['', 'Choose one'], ...(other && now && !feats.some(([v]) => v === now) ? [...feats, [now, `${now} (${other.category} feat)`]] : withNow(feats, now))], now, (v) => set('feat', v), `${at}:feat`), 'feat'),
    group('Two skills', 'skillProficiencies', 2, Object.keys(SKILLS).map(title), two, ' and '), tool,
    area('Equipment', 'equipment', '3', 'Choose A or B: (A) ..., 8 GP; or (B) 50 GP'), area('About it, in words', 'about', '4')];
}

const NEEDS_SAY = { General: 'A General feat needs level 4.', 'Epic Boon': 'An epic boon needs level 19.', 'Fighting Style': 'A Fighting Style feat needs the Fighting Style feature.' };

function featFields(o, { at, set, say, area, draw }) {
  const { needs = {}, increase } = o.rule;
  const change = (patch) => { o.rule = { ...o.rule, ...patch }; };
  const needing = (more, later) => {
    const next = Object.fromEntries(Object.entries({ ...needs, ...more }).filter(([, v]) => v));
    change({ needs: next });
    if (later) afterPress(draw); else draw();
  };
  const scores = Object.entries(needs.anyScore || {});
  const whose = scores.map(([a]) => a).join(',');
  const least = scores[0]?.[1] || 13;
  const whom = (key) => key.split(',').map((a) => ABILITY_NAMES[a]).join(' or ');
  const abilities = ABILITIES.map((a) => [a, ABILITY_NAMES[a]]);
  const level = el('input', { type: 'number', min: '1', max: '20', value: needs.level ? String(needs.level) : '', 'data-keep': `${at}:level`,
    onChange: (e) => { e.target.defaultValue = e.target.value; needing({ level: Math.min(20, Math.max(0, Math.round(Number(e.target.value)) || 0)) }, true); } });
  const number = el('input', { type: 'number', min: '1', max: '30', value: whose ? String(least) : '', disabled: !whose, 'data-keep': `${at}:least`,
    onChange: (e) => { e.target.defaultValue = e.target.value; const n = Math.min(30, Math.max(1, Math.round(Number(e.target.value)) || 13)); needing({ anyScore: Object.fromEntries(scores.map(([a]) => [a, n])) }, true); } });
  const up = increase?.abilities || [];
  const tick = (label, on, onPick, key) => el('label', { class: 'rule-check' }, el('input', { type: 'checkbox', checked: on, 'data-keep': `${at}:${key}`, onChange: (e) => onPick(e.target.checked) }), label);
  return [say('Kind', select(pairs(CATEGORIES), o.category, (v) => set('category', v), `${at}:category`), 'category'),
    el('fieldset', { class: 'field is-wide rule-checks' }, el('legend', {}, 'It needs'),
      NEEDS_SAY[o.category] ? el('p', {}, NEEDS_SAY[o.category]) : null,
      o.prerequisite ? el('div', { class: 'hb-found' }, el('span', { class: 'hb-info muted' }, `The page says: "${o.prerequisite}". Only the fields here are counted. The words go into its text.`),
        small('Leave these words out', () => { o.prerequisite = null; draw(); })) : null,
      needs.feature && needs.feature !== KIND_NEEDS[o.category].feature ? el('p', {}, `It also needs the ${needs.feature} feature.`) : null,
      el('div', { class: 'hb-head' }, field('Also: Level', level),
        field('A score of at least', select([['', 'None'], ...(whose && !abilities.some(([a]) => a === whose) ? [...abilities, [whose, whom(whose)]] : abilities)], whose,
          (v) => needing({ anyScore: v ? Object.fromEntries(v.split(',').map((a) => [a, least])) : null }), `${at}:score`)),
        field('How high', number))),
    el('div', { class: 'field is-wide' }, tick('It can be taken more than once', Boolean(o.repeatable), (on) => set('repeatable', on), 'repeatable')),
    el('fieldset', { class: 'field is-wide rule-checks' }, el('legend', {}, `It raises a score by ${increase?.points || 1}, up to ${o.category === 'Epic Boon' ? 30 : 20}. The hero picks one of these`),
      el('div', {}, abilities.map(([a, label]) => tick(label, up.includes(a), (on) => {
        const next = ABILITIES.filter((x) => (x === a ? on : up.includes(x)));
        change({ increase: next.length ? { type: 'ability_increase', max: 20, ...increase, abilities: next } : undefined });
        draw();
      }, `up:${a}`)))),
    area('About it, in words', 'about', '3')];
}

/**
 * One trait or benefit: its words, the form to change them, and its rules. A
 * class has many, so they are `shut`, and each has a `lead` before its name and
 * `more` fields beside it.
 */
export function partRow(o, f, i, one, { draw, redrawAt, rules }, { shut = false, lead = null, more = [], counted = null } = {}) {
  const at = placeOf(o, f);
  const called = f.name || `${one} ${i + 1}`;
  const on = live(acceptSuggestions({ features: [f] }).features[0].effects).length;
  const open = !shut || Boolean(f._edit);
  const box = el('details', { class: 'hb-feature', 'data-keep': at, open, 'data-opened': String(open) },
    el('summary', {}, lead, lead ? ' ' : '', el('strong', {}, f.name || cap(`${one} ${i + 1}`)), ' ', el('span', { class: `chip ${on || counted ? 'ok' : ''}` }, on ? `${on} live` : counted || 'text only')));
  const body = el('div', { class: 'hb-body' });
  if (f._edit) {
    body.append(el('div', { class: 'hb-words-form' }, el('div', { class: 'hb-head' },
      field(`Name of the ${one}`, el('input', { type: 'text', value: f.name, maxlength: '120', 'data-keep': `${at}:name`, onInput: typed((e) => { f.name = e.target.value; }) })), ...more,
      field('Text', el('textarea', { rows: '5', 'data-keep': `${at}:text`, onInput: typed((e) => { f.text = e.target.value; f._typed = true; }),
        onChange: () => { if (f._typed) { f._typed = false; reguess(o, f); afterPress(draw); } } }, f.text), true)),
    el('div', { class: 'btnrow' },
      small('Done', () => { if (f._typed) reguess(o, f); Object.assign(f, { _edit: false, _typed: false }); redrawAt(`${at}:edit`); }, { class: 'act small', 'aria-label': `Done with ${called}` }),
      small('Remove', () => { o.features.splice(i, 1); o._taken = { f, i }; draw(); document.querySelector('.hb-undo')?.focus(); }, { 'aria-label': `Remove ${called}` }))));
  } else {
    body.append(el('div', { html: md(f.text || ''), style: 'font-size:14px' }),
      el('div', { class: 'btnrow hb-words' }, small('Change the words', () => { f._edit = true; redrawAt(`${at}:name`); }, { 'data-at': `${at}:edit`, 'aria-label': `Change the words of ${called}` })));
  }
  body.append(...rules(f, `${o._uid}:${f.id}`));
  box.append(body);
  return box;
}

/** The bundled subclasses, whose ids nothing of the table's own may have. */
export const bundledSubclasses = (classes) => (classes || []).flatMap((c) => c.subclasses || []);
/** Every tool there is a name for. */
export const toolsHere = (equipment) => (equipment ? toolNames(equipment) : []);
