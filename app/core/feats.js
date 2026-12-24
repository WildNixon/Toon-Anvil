/**
 * Feats, and what a background gives: which ones a hero is owed, what each may
 * be spent on, and what the ones already taken do.
 *
 * Every answer is one flat entry in the hero's `choices`, never the older
 * `feats` list or `abilityBonuses`. Those two are frozen once the forge closes,
 * while a blank in `choices` may be filled in at any time and then not changed
 * (may_write in tools/table.py) - which is exactly what a hero made before
 * this file existed needs.
 *
 *   background:increase            'str+2,con+1'
 *   feat:background                'alert'
 *   feat:species                   a human's extra origin feat
 *   feat:fighter:4                 'grappler'
 *   feat:fighter:4:increase        what that feat asks in turn
 *
 * An unmade choice does nothing and is listed as open. Nothing here changes a
 * hero's numbers until somebody chooses.
 */

import {
  ABILITIES, ABILITY_NAMES, SKILLS, slug, spellbookProblems,
} from './rules2024.js';
import { dataFile } from './db.js';

/**
 * The rules half of the feats. Fetched here rather than handed in by each of
 * derive()'s callers: one that forgot would show feats that do nothing.
 * Lost for good is empty, not an error: a throw here would stop app.js before
 * it can put a word on the screen. derive() asks rulesHere() and says it.
 */
export const RULES = await dataFile('feat-effects.json', {});

/** Without these rules a hero counts out weaker, and that would be saved. */
export function rulesHere() {
  if (!RULES.feats) throw new Error('The rules of the feats did not arrive (feat-effects.json).');
}

/** "It is in the numbers I typed": for heroes older than these choices. */
export const IN_SCORES = 'in-scores';

const title = (s) => s.replace(/\b[a-z]/g, (m) => m.toUpperCase()).replace(' Of ', ' of ');
const names = (list) => list.map((a) => ABILITY_NAMES[a]).join(' or ');

/** 'str+2,con+1' -> { str: 2, con: 1 } */
export function parseIncrease(value) {
  const out = {};
  for (const [, ab, n] of String(value || '').matchAll(/([a-z]{3})\+(\d)/g)) out[ab] = Number(n);
  return out;
}

/** Raise scores in place. A score already past the limit is left where it is. */
export function raise(scores, add, max) {
  for (const [ab, n] of Object.entries(add || {})) {
    scores[ab] = Math.max(scores[ab], Math.min(max, scores[ab] + n));
  }
  return scores;
}

/**
 * Every ability increase, lowest limit first, so a boon's 30 comes after the
 * feats. What a class gives at level 20 (to 25) is last of all: the boon was
 * level 19, and taken after the 25 it would lift a score past it.
 */
export function applyIncreases(scores, effects) {
  const when = (e) => (e._from?.level >= 20 ? Infinity : e.max);
  for (const e of [...effects].sort((a, b) => (when(a) > when(b)) - (when(a) < when(b)))) {
    raise(scores, e.add, e.max);
  }
  return scores;
}

/**
 * What a class adds at level 20 (Primal Champion, Body and Mind), for heroes
 * whose scores were typed: it may be in them already. A score over 20 says it
 * may well be, so then it waits for an answer; otherwise it is added, and Build
 * still lets them say it was there. An epic boon chosen here can pass 20 by
 * itself, so that is left out of the judging.
 */
export function capstones(ch, effects, scores) {
  const mine = (e) => Boolean(e._from?.className);
  if (!effects.some(mine) || !typedIn(ch)) return { effects, choices: [] };
  const before = applyIncreases({ ...scores }, effects.filter((e) => !mine(e) && e.max <= 20));
  const choices = [];
  const kept = effects.filter((e) => {
    if (!mine(e)) return true;
    const key = `capstone:${e._from.className.toLowerCase()}`;
    const all = Object.entries(e.add).map(([ab, n]) => `${ab}+${n}`).join(',');
    const stored = [all, IN_SCORES].find((v) => v === ch.choices?.[key]);
    const value = stored || (Object.keys(e.add).some((ab) => before[ab] > 20) ? null : all);
    choices.push({ key, name: e._from.name, value, panel: 'feats', from: e._from.origin,
      options: [increaseOption(before, all), { key: IN_SCORES, label: 'Already in my scores' }],
      assumed: Boolean(value) && !stored });
    return value === all;
  });
  return { effects: kept, choices };
}

function increaseOption(scores, value) {
  const add = parseIncrease(value);
  return { key: value,
    label: Object.entries(add).map(([ab, n]) => `${ABILITY_NAMES[ab]} +${n}`).join(', '),
    note: Object.keys(add).map((ab) => `${ABILITY_NAMES[ab]} is ${scores[ab]}`).join(', ') };
}

/** Scores that may already hold the increase, because somebody typed them. */
function typedIn(ch) {
  return Object.values(ch.abilityBonuses || {}).some(Boolean)
    || !['pointbuy', 'array'].includes(ch.abilityMethod)
    || ABILITIES.some((a) => Number(ch.abilities?.[a]) > 15);
}

/* ------------------------------------------------------------------ */
/* the background                                                      */
/* ------------------------------------------------------------------ */

/** What a background says about feats and abilities, read from its text. */
export function backgroundGifts(bg) {
  const m = /^(.+?)(?:\s*\((Cleric|Druid|Wizard)\))?\s*(?:\(see|$)/.exec(bg?.feat || '');
  const feat = m ? m[1].toLowerCase().replace(/\W+/g, '-') : null;
  const three = ABILITIES.filter((a) => String(bg?.abilityScores || '').includes(ABILITY_NAMES[a]));
  const spreads = three.flatMap((a) => three.filter((b) => b !== a).map((b) => `${a}+2,${b}+1`));
  if (three.length === 3) spreads.push(three.map((a) => `${a}+1`).join(','));
  return { feat, list: m?.[2] || null, spreads,
    skills: String(bg?.skillProficiencies || '').split(/\s+and\s+|,/)
      .map((s) => s.trim()).filter(Boolean) };
}

/** Said beside an increase chosen here, when the old text box holds some too. */
function typedToo(ch) {
  const list = Object.entries(ch.abilityBonuses || {}).filter(([, v]) => v)
    .map(([a, v]) => `${ABILITY_NAMES[a] || a} ${v < 0 ? '' : '+'}${v}`);
  return `Bonuses typed by hand also count: ${list.join(', ')}. Clear them if they are the same increase.`;
}

function backgroundIncrease(ch, bg, scores) {
  const { spreads } = backgroundGifts(bg);
  const hand = Object.entries(ch.abilityBonuses || {}).filter(([, v]) => v);
  const same = spreads.find((s) => {
    const add = parseIncrease(s);
    return hand.length === Object.keys(add).length && hand.every(([a, v]) => add[a] === Number(v));
  });
  const options = spreads.map((s) => increaseOption(scores, s));
  if (typedIn(ch)) {
    options.push({ key: IN_SCORES,
      label: same ? `${options.find((o) => o.key === same).label} (typed by hand)`
        : 'Already in my scores' });
  }
  const stored = ch.choices?.['background:increase'];
  // The old text box, holding exactly what this background allows, IS the
  // choice already made. Asking again would invite counting it twice.
  const value = options.some((o) => o.key === stored) ? stored : same ? IN_SCORES : null;
  const twice = value && value !== IN_SCORES && hand.length > 0;
  return {
    settled: twice || Boolean(value === IN_SCORES && same),
    choice: { key: 'background:increase', name: 'Background ability scores', options, value,
      panel: 'feats', from: `Background (${bg.name})`,
      clear: twice, problem: twice ? typedToo(ch) : null },
    effects: value && value !== IN_SCORES
      ? [{ type: 'ability_increase', add: parseIncrease(value), max: 20 }] : [],
  };
}

/* ------------------------------------------------------------------ */
/* tools                                                               */
/* ------------------------------------------------------------------ */

const NUMBERS = { one: 1, two: 2, three: 3 };
/** The kinds a pick is made from: the words that ask for it, and its name. */
const TOOL_KINDS = [[/artisan/i, 'artisan', "Artisan's tools"], [/instrument/i, 'instrument', 'Musical instrument'],
  [/gaming/i, 'game', 'Gaming set']];

/**
 * The names to pick from, out of the equipment list. A lute and a set of dice
 * are only words in the entries "Musical Instrument" and "Gaming Set" there.
 */
export function toolNames(equipment, kinds = []) {
  const gear = (equipment?.gear || []).filter((g) => g.category === 'Tools');
  const inside = (name) => (/\*\*Variants:\*\*\s*(.+)/.exec(gear.find((g) => g.name === name)?.text)?.[1] || '')
    .replace(/\s*\([^)]*\)/g, '').split(/,\s*/).filter(Boolean).map((s) => s[0].toUpperCase() + s.slice(1));
  const own = gear.map((g) => g.name).filter((n) => !/^(Gaming Set|Musical Instrument)$/.test(n));
  const by = { artisan: own.filter((n) => /(supplies|tools|utensils)$/i.test(n) && !/^(navigator|thieves)/i.test(n)),
    instrument: inside('Musical Instrument'), game: inside('Gaming Set') };
  return kinds.length ? kinds.flatMap((k) => by[k]) : [...own, ...by.instrument, ...by.game];
}

/** "Thieves' Tools" or "Choose 3 Musical Instruments (see Equipment)", as an effect; null for none. */
function toolEffect(key, text) {
  const said = String(text || '').replace(/_|\s*\([^)]*\)/g, '').trim();
  if (!said || /^(none|-+)\.?$/i.test(said)) return null;
  const kinds = TOOL_KINDS.filter(([word]) => word.test(said));
  if (!/\bchoose\b/i.test(said) || !kinds.length) {
    return { type: 'proficiency', kind: 'tool', values: said.split(/,\s*(?:and\s+)?|\s+and\s+/) };
  }
  const n = /choose\s+(\w+)/i.exec(said)[1].toLowerCase();
  return askTools(key, Number(n) || NUMBERS[n] || 1, kinds.map((k) => k[1]),
    kinds.map((k, i) => (i ? k[2].toLowerCase() : k[2])).join(' or '));
}

const askTools = (key, n, kinds, name) => ({ type: 'choice', from: 'tools', key: `tool-${key}`, name, kinds,
  count: [[1, n]], pool: 'tool' });

/**
 * Who gives this hero tools, each as a feature that is never listed as one:
 * the first class only (a second one brings none that the text here tells
 * of), the background, and homebrew that says "two tools" and not which.
 */
export function toolGrants(ch, sources, features) {
  const id = String(ch.classes?.[0]?.class).toLowerCase();
  const cls = (sources.classes || []).find((c) => c.id === id);
  const bg = (sources.backgrounds || []).find((b) => b.id === ch.background);
  const open = features.flatMap((f) => (f.effects || [])
    .filter((e) => e.type === 'proficiency' && e.kind === 'tool' && e.choose > 0 && !e.values?.length)
    .map((e) => [f.name, askTools(slug(f.name), e.choose, [], `Tool (${f.name})`)]));
  return [[cls?.name, toolEffect(id, cls?.toolProficiencies)],
    [`Background (${bg?.name})`, toolEffect(`background-${bg?.id}`, bg?.toolProficiency)], ...open]
    .filter(([, e]) => e).map(([origin, e]) => ({ id: `tools:${origin}`, name: origin, origin, level: 1, effects: [e] }));
}

/**
 * Every tool in these effects, once, with all that gave it. Homebrew files a
 * tool under skills when its text says "proficiency with Poisoner's Kit".
 */
export function toolsHeld(effects, equipment) {
  const known = new Map([...toolNames(equipment), ...(RULES.tools || [])].map((n) => [slug(n), n]));
  const out = new Map();
  for (const e of effects) {
    if (e.type !== 'proficiency' || !/^(tool|skill)$/.test(e.kind)) continue;
    for (const v of e.values || []) {
      const said = String(v).replace(/^(the|an?)\s+/i, '').trim();
      const key = slug(said);
      if (!key || (e.kind === 'skill' && !known.has(key))) continue;
      const had = out.get(key) || out.set(key, { name: known.get(key) || said, from: [] }).get(key);
      if (e._from?.name && !had.from.includes(e._from.name)) had.from.push(e._from.name);
    }
  }
  return [...out.values()];
}

/* ------------------------------------------------------------------ */
/* the slots                                                           */
/* ------------------------------------------------------------------ */

/**
 * The levels at which a class hands out a feat, from its level table. The
 * feature list names Ability Score Improvement once, at 4, and leaves the rest
 * - a fighter's 6 and 14, a rogue's 10 - to a sentence.
 */
export function featLevels(cls) {
  const [head = [], ...rows] = cls?.progression || [];
  const col = head.indexOf('Class Features');
  return rows.filter((r) => /Ability Score Improvement|Epic Boon/.test(r[col] || ''))
    .map((r) => ({ level: Number(r[0]), boon: /Epic Boon/.test(r[col]) }));
}

function featSlots(ch, sources, totalLevel) {
  const out = [];
  const bg = (sources.backgrounds || []).find((b) => b.id === ch.background);
  const gift = backgroundGifts(bg);
  if ((sources.feats || []).some((f) => f.id === gift.feat)) {
    out.push({ key: 'feat:background', name: `Origin feat from ${bg.name}`, fixed: gift.feat,
      list: gift.list, origin: `Background (${bg.name})`, level: 1, reach: 1, has: [] });
  }
  const species = (sources.species || []).find((s) => s.id === ch.species);
  if (species?.traits?.some((t) => /Origin feat of your choice/.test(t.text || ''))) {
    out.push({ key: 'feat:species', name: `Origin feat for a ${species.name}`, only: 'Origin',
      origin: `Species (${species.name})`, level: 1, reach: 1, has: [] });
  }
  const entries = (ch.classes || []).map((e) => ({ id: String(e.class).toLowerCase(),
    level: Number(e.level) || 0 }));
  const cls = (id) => (sources.classes || []).find((c) => c.id === id);
  const later = [];
  for (const e of entries.filter((x, i) => entries.findIndex((y) => y.id === x.id) === i)) {
    for (const { level, boon } of featLevels(cls(e.id)).filter((f) => f.level <= e.level)) {
      later.push({ key: `feat:${e.id}:${level}`, boon,
        name: `${cls(e.id).name} ${level} ${boon ? 'epic boon' : 'feat'}`,
        origin: `${cls(e.id).name} ${level}`, level,
        // The highest level the hero can have been on taking it: every level
        // in this class since then came after, the other classes' may not have.
        reach: totalLevel - (e.level - level),
        has: entries.flatMap((x) => (cls(x.id)?.features || [])
          .filter((f) => f.level <= (x.id === e.id ? level : x.level)).map((f) => f.name)) });
    }
  }
  return [...out, ...later.sort((a, b) => a.reach - b.reach || a.level - b.level)];
}

/** Why this hero may not take this feat here, or null. */
function barred(feat, slot, scores, taken) {
  const needs = RULES.feats?.[feat.id]?.needs || {};
  if (needs.level > slot.reach) return `needs level ${needs.level}`;
  if (needs.feature && !slot.has.includes(needs.feature)) return `needs the ${needs.feature} feature`;
  const any = Object.entries(needs.anyScore || {});
  if (any.length && !any.some(([a, n]) => scores[a] >= n)) {
    return `needs ${names(any.map(([a]) => a))} ${any[0][1]}`;
  }
  if (!feat.repeatable && taken.includes(feat.id)) return 'you already have it';
  return null;
}

/* ------------------------------------------------------------------ */
/* what one feat asks and does                                         */
/* ------------------------------------------------------------------ */

const plain = (list) => list.map((x) => ({ key: x, label: x }));

function askIncrease(ch, key, rule, scores, ask, state) {
  const { abilities, max, points = 1 } = rule;
  const free = abilities.filter((a) => scores[a] < max);
  const every = (list) => (points === 1 ? list.map((a) => `${a}+1`)
    : [...list.map((a) => `${a}+2`),
      ...list.flatMap((a, i) => list.slice(i + 1).map((b) => `${a}+1,${b}+1`))]);
  const options = every(free).map((v) => increaseOption(scores, v));
  const extra = typedIn(ch) ? [{ key: IN_SCORES, label: 'Already in my scores' }] : [];
  const stored = ch.choices?.[key];
  // Scores that moved later can leave an old answer with nothing to raise. It
  // is still the answer: said, not dropped.
  const spent = every(abilities).includes(stored) && !options.some((o) => o.key === stored);
  if (spent) options.push(increaseOption(scores, stored));
  const value = ask('increase', 'Ability increase', [...options, ...extra],
    spent ? `A score there is already ${max}, so part of this adds nothing.` : null);
  // Once is enough: the first increase chosen says it.
  if (value && value !== IN_SCORES && !state.settled && Object.values(ch.abilityBonuses || {}).some(Boolean)) {
    const c = state.choices.at(-1);
    Object.assign(c, { clear: true, problem: [c.problem, typedToo(ch)].filter(Boolean).join(' ') });
    state.settled = true;
  }
  return value && value !== IN_SCORES
    ? [{ type: 'ability_increase', add: parseIncrease(value), max }] : [];
}

/** Ask what a taken feat asks. Returns the effects and a line of what was picked. */
function takeFeat(ch, slot, feat, scores, state) {
  // Once however many roads led to it, unless the feat says it repeats.
  if (!feat.repeatable && state.applied.has(feat.id)) return { effects: [], picked: [] };
  state.applied.add(feat.id);
  const rule = RULES.feats?.[feat.id] || {};
  // A fighting style's rule lives with the class that teaches it.
  const style = state.styles[feat.id] || [];
  const effects = [...(rule.effects || []), ...style];
  const picked = [];
  const ask = (part, label, options, problem = null) => {
    const key = `${slot.key}:${part}`;
    const stored = ch.choices?.[key];
    const value = options.some((o) => o.key === stored) ? stored : null;
    if (!options.length) return null;     // Grappler, with both scores at 20
    state.choices.push({ key, name: `${feat.name}: ${label}`, options, value, panel: 'feats',
      parent: slot.key, from: slot.origin, problem });
    if (value) picked.push(options.find((o) => o.key === value).label);
    return value;
  };
  if (rule.increase) {
    effects.push(...askIncrease(ch, `${slot.key}:increase`, rule.increase, scores, ask, state));
  }

  if (rule.picks) {
    const parts = Array.from({ length: rule.picks }, (_, i) => `pick-${i + 1}`);
    const stored = (part) => ch.choices?.[`${slot.key}:${part}`];
    const had = new Set([...(ch.skills || []).map((s) => s.toLowerCase()), ...state.skills]);
    const all = [...Object.keys(SKILLS).map(title), ...(RULES.tools || [])];
    const got = parts.map((part, i) => {
      const gone = parts.filter((p) => p !== part).map(stored);
      return ask(part, `skill or tool ${i + 1}`, plain(all.filter((x) => x === stored(part)
        || (!gone.includes(x) && !had.has(x.toLowerCase())))));
    }).filter(Boolean);
    const skills = got.filter((v) => v.toLowerCase() in SKILLS);
    const tools = got.filter((v) => !skills.includes(v));
    skills.forEach((s) => { state.skills.add(s.toLowerCase()); state.given.add(s.toLowerCase()); });
    if (skills.length) effects.push({ type: 'proficiency', kind: 'skill', values: skills });
    if (tools.length) effects.push({ type: 'proficiency', kind: 'tool', values: tools });
  }

  let castWith = null;
  if (rule.spells) {
    // A different list each time, whichever of them is answered first.
    const others = state.magic.filter((k) => k !== slot.key).map((k) => ch.choices?.[`${k}:list`]);
    const lists = Object.keys(RULES.spellLists || {}).filter((l) => !state.lists.includes(l))
      .map((l) => ({ key: `list-${l.toLowerCase()}`, label: l }))
      .filter((o) => o.key === ch.choices?.[`${slot.key}:list`] || !others.includes(o.key));
    const list = slot.list || ask('list', 'spell list', lists)?.slice(5);
    const real = Object.keys(RULES.spellLists || {})
      .find((l) => l.toLowerCase() === String(list || '').toLowerCase());
    if (real) {
      state.lists.push(real);
      castWith = ask('ability', 'spellcasting ability',
        ['int', 'wis', 'cha'].map((a) => ({ key: a, label: ABILITY_NAMES[a] })));
      const { cantrips, level1 } = RULES.spellLists[real];
      const first = ask('cantrip-1', 'first cantrip', plain(cantrips));
      const second = ask('cantrip-2', 'second cantrip', plain(cantrips.filter((x) => x !== first)));
      const spell = ask('spell', 'level 1 spell', plain(level1));
      const known = [first, second].filter(Boolean);
      if (known.length) effects.push({ type: 'always_prepared_spells', byLevel: { 1: known } });
      if (spell) {
        const name = `${spell} without a slot (${real})`;
        effects.push({ type: 'always_prepared_spells', byLevel: { 1: [spell] }, pool: name },
          { type: 'resource', name, max: 1, recharge: 'long' });
      }
    }
  }
  return { effects, picked, castWith };
}

/**
 * Everything the background and the feats bring to one hero.
 *
 * Slots are walked in the order a hero reaches them, because a prerequisite and
 * the limit of 20 are both judged on the scores of that day.
 *
 * `held` is the features of feats that came by another road: a fighting style,
 * or the origin feat of a warlock's invocation. The second has questions too.
 * `skills` is what they picked for their class, and the tools they have, so
 * that Skilled does not offer them.
 *
 * `holds` in the answer is the feats that may not be taken again by another
 * road, and `skills` the ones that came with Skilled.
 *
 * @returns {{features: object[], choices: object[], holds: Set, skills: Set}}
 */
export function heroFeats(ch, sources, totalLevel, held = [], skills = []) {
  const feats = sources.feats || [];
  const byId = (id) => feats.find((f) => f.id === id);
  const features = [];
  const slots = featSlots(ch, sources, totalLevel);
  const answer = (slot) => {
    const id = ch.choices?.[slot.key];
    return byId(id) && (!slot.fixed || slot.fixed === id)
      && (!slot.only || byId(id).category === slot.only) ? id : null;
  };
  const listed = (ch.feats || []).filter((id) => byId(id));
  const chosen = [...listed, ...slots.map(answer)].filter(Boolean);
  const holds = new Set(chosen.filter((id) => !byId(id).repeatable));
  // A fighting style counts from the class. An origin feat counts from its
  // slot, and an invocation that brings it again is the one that is spare.
  const isStyle = (id) => byId(id)?.category === 'Fighting Style';
  const have = held.map((f) => f.id.slice(5)).filter((id) => isStyle(id) || !holds.has(id));
  const casts = (id) => Boolean(RULES.feats?.[id]?.spells);
  const allLists = Object.keys(RULES.spellLists || {}).length;
  for (const id of chosen) if (casts(id) && chosen.filter((x) => x === id).length >= allLists) holds.add(id);
  const state = { choices: [], skills: new Set(skills), given: new Set(), lists: [],
    applied: new Set(have.filter(isStyle)),
    magic: [...have.filter(casts).map((id) => `feat:held:${id}`),
      ...listed.flatMap((id, i) => (casts(id) ? [`feat:listed-${i + 1}`] : [])),
      ...slots.filter((s) => casts(answer(s))).map((s) => s.key)],
    styles: sources.srdEffects?.feats || {} };
  const scores = Object.fromEntries(ABILITIES.map((a) => [a,
    Number(ch.abilities?.[a] ?? 10) + Number(ch.abilityBonuses?.[a] ?? 0)]));
  const feature = (feat, slot, got) => {
    features.push({ name: feat.name, level: slot.level, origin: slot.origin, id: `feat:${feat.id}`,
      text: `${feat.text}\n\n${got.picked.length ? `You chose: ${got.picked.join(', ')}.` : ''}`.trim(),
      effects: got.effects, castWith: got.castWith || null });
    applyIncreases(scores, got.effects.filter((e) => e.type === 'ability_increase'));
  };

  const bg = (sources.backgrounds || []).find((b) => b.id === ch.background);
  // Magic Initiate takes another spell list each time, and the background's
  // is not a choice, so it is spoken for before anybody is asked.
  const gift = backgroundGifts(bg);
  if (gift.list && ch.choices?.['feat:background'] === gift.feat) state.lists.push(gift.list);
  if (bg && gift.spreads.length) {
    const { choice, effects, settled } = backgroundIncrease(ch, bg, scores);
    state.settled = settled;
    state.choices.push(choice);
    if (effects.length) {
      feature({ id: 'background-increase', name: 'Background ability scores', text: '' },
        { level: 1, origin: choice.from },
        { effects, picked: [choice.options.find((o) => o.key === choice.value).label] });
    }
  }

  for (const f of held) {
    const feat = byId(f.id.slice(5));
    if (!feat || isStyle(feat.id)) continue;
    if (!have.includes(feat.id)) { f.effects = []; continue; }
    const slot = { key: `feat:held:${feat.id}`, origin: f.origin, level: f.level };
    const { effects, castWith } = takeFeat(ch, slot, feat, scores, state);
    Object.assign(f, { effects, castWith });
  }

  // Written into the hero's old feat list by hand, before there was a picker.
  listed.forEach((id, i) => {
    const slot = { key: `feat:listed-${i + 1}`, origin: 'Feat', level: 1 };
    feature(byId(id), slot, takeFeat(ch, slot, byId(id), scores, state));
  });

  for (const slot of slots) {
    const value = answer(slot);
    const taken = [...have, ...listed, ...slots.filter((s) => s !== slot).map((s) => answer(s) || s.fixed)];
    const options = [];
    const blocked = [];
    for (const f of feats) {
      if (slot.fixed ? f.id !== slot.fixed : slot.only && f.category !== slot.only) continue;
      const why = slot.fixed ? null : barred(f, slot, scores, taken)
        || (casts(f.id) && taken.filter((id) => id === f.id).length >= allLists
          ? 'you already have every spell list' : null);
      if (!why || f.id === value) options.push({ key: f.id, label: f.name, group: f.category });
      if (why) blocked.push({ key: f.id, label: f.name, why });
    }
    const again = value && !byId(value).repeatable && state.applied.has(value);
    const wrong = value && blocked.find((b) => b.key === value
      && (again || b.why !== 'you already have it'));
    state.choices.push({ key: slot.key, name: slot.name, options, value, panel: 'feats',
      from: slot.origin, feat: true, blocked,
      // Flagged, never stripped: the same rule as an overfull spellbook.
      problem: again ? `${byId(value).name} is taken twice. It counts once.`
        : wrong ? `${wrong.label} ${wrong.why}.` : null });
    if (value) feature(byId(value), slot, takeFeat(ch, slot, byId(value), scores, state));
  }
  return { features, choices: state.choices, holds, skills: state.given };
}

/**
 * Magic Initiate's spells use the ability picked for THEM, which need not be
 * the class's - and a fighter has no class ability to fall back on.
 */
export function castingNote(ability, mods, pb) {
  const mod = mods[ability] + pb;
  return `\n\nThese spells use ${ABILITY_NAMES[ability]}: save DC ${8 + mod}, `
    + `${mod < 0 ? '' : '+'}${mod} to hit.`;
}

/** Answers that belonged to an answer being changed. */
export function forget(choices, key) {
  for (const k of Object.keys(choices)) if (k.startsWith(`${key}:`)) delete choices[k];
  return choices;
}

/** A background is picked with its feat: there is only the one it gives. */
export function pickBackground(ch, id, sources) {
  const next = { ...ch, background: id, choices: { ...(ch.choices || {}) } };
  delete next.choices['background:increase'];
  delete next.choices['feat:background'];
  forget(next.choices, 'feat:background');
  const { feat } = backgroundGifts((sources.backgrounds || []).find((b) => b.id === id));
  if (feat) next.choices['feat:background'] = feat;
  return next;
}

/* ------------------------------------------------------------------ */
/* the level-up guide                                                  */
/* ------------------------------------------------------------------ */

/** What moved between two derived sheets of the same hero. */
export function levelChanges(before, after) {
  const rows = [];
  const add = (name, a, b, show = String) => {
    if (a !== b) rows.push({ name, from: show(a ?? 0), to: show(b ?? 0) });
  };
  const plus = (n) => `+${n}`;
  add('Hit points', before.hp.max, after.hp.max);
  add('Proficiency', before.proficiencyBonus, after.proficiencyBonus, plus);
  const swings = (d) => Math.max(d.attacksPerAction, ...d.attacks.map((a) => a.perAction || 1));
  add('Attacks each turn', swings(before), swings(after));
  const [x, y] = [before.spellcasting, after.spellcasting];
  for (let i = 0; i < 9; i += 1) {
    add(`Level ${i + 1} spell slots`, x?.slots?.[i] || 0, y?.slots?.[i] || 0);
  }
  const pact = (s) => (s?.pact ? `${s.pact.n} at level ${s.pact.lvl}` : 'none');
  add('Pact Magic slots', pact(x), pact(y));
  add('Cantrips', x?.budget?.cantrips || 0, y?.budget?.cantrips || 0);
  add('Prepared spells', x?.budget?.prepared || 0, y?.budget?.prepared || 0);
  if (x && y) add('Spell save DC', x.saveDc, y.saveDc);
  for (const r of after.resources) {
    add(r.name, before.resources.find((o) => o.name === r.name)?.max || 0, r.max);
  }
  const key = (f) => `${f.origin}|${f.name}`;
  const had = new Set(before.features.map(key));
  return { from: before.level, to: after.level, rows,
    // "Fighter Subclass" and "Epic Boon" are headings over a choice, and the
    // choice is listed by itself.
    features: after.features.filter((f) => !had.has(key(f)) && (/^feat:/.test(f.id)
      || !/^(Ability Score Improvement|Epic Boon|\w+ Subclass)$/.test(f.name))) };
}

/**
 * Everything the rules ask of this hero that has no answer yet, as
 * { key, text }. `key` is where in Build the answer is given.
 */
export function openQuestions(ch, derived, compendium) {
  const out = [];
  if (!ch.species) out.push({ key: 'species', text: 'Species' });
  if (!ch.background) out.push({ key: 'background', text: 'Background' });
  (ch.classes || []).forEach((entry, i) => {
    const cls = (compendium.classes || []).find((c) => c.id === String(entry.class).toLowerCase());
    const at = Math.min(...(cls?.subclasses || []).flatMap((s) => s.features.map((f) => f.level)));
    if (cls && !entry.subclass && entry.level >= at) {
      out.push({ key: `subclass:${i}`, text: `${cls.name} subclass` });
    }
  });
  for (const c of derived?.choices || []) if (!c.value) out.push({ key: c.key, text: c.name });

  const skills = skillsOwed(ch, compendium);
  if (skills) out.push({ key: 'skills', text: skills });

  const book = spellbookProblems(ch, compendium.classes || [], compendium.spells || [],
    (derived?.grantedSpells || []).map((s) => s.name));
  if (book.caster) {
    const left = (n, one, many) => n > 0 && out.push({ key: 'spells', text: `${n} ${n === 1 ? one : many}` });
    left(book.budget.cantrips - book.count.cantrips, 'cantrip', 'cantrips');
    left(book.budget.prepared - book.count.prepared, 'prepared spell', 'prepared spells');
  }
  return out;
}

/** The skills a hero is short of, in words, or null when all are ticked. */
function skillsOwed(ch, compendium) {
  const has = new Set((ch.skills || []).map((s) => s.toLowerCase()));
  const bg = backgroundGifts((compendium.backgrounds || []).find((b) => b.id === ch.background)).skills;
  const missing = bg.filter((s) => !has.has(s.toLowerCase()));
  if (missing.length) return `Skills from your background: ${missing.join(' and ')}`;
  const cls = (compendium.classes || [])
    .find((c) => c.id === String(ch.classes?.[0]?.class).toLowerCase());
  const [, n = 0] = /choose\s+(?:any\s+)?(\d+)/i.exec(cls?.skillChoices || '') || [];
  const species = (compendium.species || []).find((s) => s.id === ch.species);
  const extra = (species?.traits || []).filter((t) => /^You (?:gain|have) proficiency in (?:one skill|the .* skill)/
    .test(t.text || '')).length;
  const short = bg.length + Number(n) + extra - has.size;
  return short > 0 ? `${short} more ${short === 1 ? 'skill' : 'skills'}` : null;
}
