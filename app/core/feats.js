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
  ABILITIES, ABILITY_NAMES, SKILLS, slug, trainingSaid,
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

/** What a kind of feat always needs. The DM may add to it for one of their own, and not take from it. */
export const KIND_NEEDS = { Origin: {}, General: { level: 4 }, 'Fighting Style': { feature: 'Fighting Style' }, 'Epic Boon': { level: 19 } };

/** The rule of a feat: the book's by its id, and for one of the table's own the one in its record. */
export function ruleOf(feat) {
  if (!feat) return {};
  if (RULES.feats?.[feat.id]) return RULES.feats[feat.id];
  const { feature, level = 0 } = KIND_NEEDS[feat.category] || KIND_NEEDS.General;
  const more = feat.rule?.needs || {};
  const at = Math.max(level, Number(more.level) || 0);
  return { ...feat.rule, needs: { ...more, ...(at ? { level: at } : {}), ...(feature ? { feature } : {}) } };
}

/** "It is in the numbers I typed": for heroes older than these choices. */
export const IN_SCORES = 'in-scores';

/** "sleight of hand" as the book writes it: Sleight of Hand. */
export const title = (s) => s.replace(/\b[a-z]/g, (m) => m.toUpperCase()).replace(' Of ', ' of ');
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
  const feat = m ? bg.featId || slug(m[1]) : null;
  const three = ABILITIES.filter((a) => String(bg?.abilityScores || '').includes(ABILITY_NAMES[a]));
  const spreads = three.flatMap((a) => three.filter((b) => b !== a).map((b) => `${a}+2,${b}+1`));
  if (three.length === 3) spreads.push(three.map((a) => `${a}+1`).join(','));
  return { feat, list: m?.[2] || null, spreads,
    skills: String(bg?.skillProficiencies || '').split(/\s+and\s+|,/)
      .map((s) => s.trim()).filter(Boolean) };
}

/* ------------------------------------------------------------------ */
/* skills                                                              */
/* ------------------------------------------------------------------ */

const skillsIn = (text) => Object.keys(SKILLS).filter((s) => new RegExp(`\\b${s}\\b`, 'i').test(text));
const COUNT = { one: 1, two: 2, three: 3, four: 4, five: 5 };
const NUMBER = 'one|two|three|four|five|\\d+';

/** "Choose 2: Arcana, History, or Religion" as { n, from }. `from` is empty when any will do. */
export function classSkills(cls) {
  const said = cls?.skillChoices || '';
  return { n: Number(/choose\s+(?:any\s+)?(\d+)/i.exec(said)?.[1]) || 0, from: skillsIn(said.split(':')[1] || '') };
}

/**
 * The class skills due to a hero, as { n, from }. A second class brings one of
 * its own when it is a bard, a ranger or a rogue. `n` is 0 when nobody knows.
 */
export function skillsDue(ch, classes) {
  const [first, ...more] = (ch.classes || []).map((e) => (classes || []).find((c) => c.id === String(e.class).toLowerCase()));
  const own = classSkills(first);
  const extra = more.filter((c) => /^(bard|ranger|rogue)$/.test(c?.id)).map(classSkills);
  const lists = [own, ...extra].map((x) => x.from);
  return { n: own.n && own.n + extra.length, from: lists.every((l) => l.length) ? lists.flat() : [] };
}

/**
 * What is wrong with the skills, as { key, text }: a pick that is held twice,
 * and class skills short or too many. Only said, for nothing is taken away.
 * A tick that the background, the species or a feat gives as well is not a
 * class skill: by the rules another is picked in its place, and so it is said
 * for a homebrew subclass. What the species or homebrew lets them choose is a
 * question by itself.
 */
export function skillLines(ch, derived, classes) {
  const { n, held, over } = skillRoom(ch, derived, classes);
  const off = held < n ? n - held : over;
  const word = off === 1 ? 'skill' : 'skills';
  return [
    ...(derived?.choices || []).filter((c) => c.twice).map((c) => ({ key: c.key, text: `${c.twice} is taken twice (${c.name})` })),
    ...(n && off ? [{ key: 'skills', text: held < n ? `${off} more ${word}` : `${off} class ${word} too many` }] : []),
  ];
}

/**
 * How many class skills there may be and are: { n, held, over, room, from }.
 * `room` is how many more may be ticked, and Infinity when nobody can count it.
 * `from` names those to pick from, and is empty when any will do.
 */
export function skillRoom(ch, derived, classes) {
  const given = new Set([
    ...(derived?.choices || []).filter((c) => c.ticks).map((c) => c.value),
    ...(derived?.features || []).flatMap((f) => (f.effects || []).filter((e) => e.type === 'proficiency' && e.kind === 'skill'))
      .flatMap((e) => (e.values || []).map((s) => s.toLowerCase()))]);
  const own = new Set((ch.skills || []).map((s) => s.toLowerCase()).filter((s) => s in SKILLS && !given.has(s)));
  const { n, from } = skillsDue(ch, classes);
  // A tick may be the answer that homebrew still waits for, and nobody can
  // count what it says in words only.
  const open = (derived?.choices || []).filter((c) => c.ticks && !c.value && /^brew:/.test(c.key)).length;
  const vague = !n || (derived?.features || []).some(saysMore);
  return { n, held: own.size, over: vague ? 0 : Math.max(0, own.size - n - open),
    room: vague ? Infinity : Math.max(0, n + open - own.size), from: vague || open ? [] : from };
}

const isSkill = (e) => (e.type === 'proficiency' && e.kind === 'skill') || (e.type === 'choice' && e.from === 'skills');
const askSkills = (key, name, n, only, more = {}) => ({ type: 'choice', from: 'skills', key, name, count: [[1, n]], pool: 'skill', ticked: true,
  ...more, ...(only.length ? { only } : {}) });

/**
 * The effects of the homebrew feature `f` = all[at]: "two skills", and not
 * which, is a question. Names that come to the same key get a number.
 */
export function brewSkills(whose, all, at, effects) {
  const f = all[at];
  const nth = all.slice(0, at + 1).filter((x) => slug(x.name) === slug(f.name)).length;
  const key = `brew:${whose}:${slug(f.name)}${nth > 1 ? `.${nth}` : ''}`;
  const tools = /\bskills? or (?:one )?tools?\b/i.test(f.text || '');
  return effects.map((e, i) => (isSkill(e) && e.choose > 0 ? askSkills(`${key}${i ? `:${i + 1}` : ''}`, `Skill${tools ? ' or tool' : ''} from ${f.name}`,
    Math.min(Math.ceil(e.choose), Object.keys(SKILLS).length), (e.values || []).map((v) => v.toLowerCase()).filter((v) => v in SKILLS),
    { ...(tools ? { tools } : {}), ...(e.minLevel > 1 ? { count: [[e.minLevel, Math.min(Math.ceil(e.choose), Object.keys(SKILLS).length)]] } : {}) }) : e));   // not asked before its level
}

/** Homebrew whose words give more skills, or may, than its rules do. */
function saysMore(f) {
  const text = f.text || '';
  if (!isBrew(f) || !/proficien(?!cy bonus)/i.test(text) || !(/\bskills?\b/i.test(text) || skillsIn(text).length)) return false;
  const count = (effects) => effects.filter(isSkill).reduce((n, e) => n + (e.count?.[0][1] ?? (e.values || []).length), 0);
  const ruled = count(f.effects || []);
  return !ruled || /\balready\b/i.test(text) || count(skillTrait({ name: '' }, f, [])) > ruled;
}
const isBrew = (f) => f.bundled === false || f.origin === 'Custom';

/**
 * The effects of a species trait, with the skill it gives or lets them choose.
 * Read from its words ("You gain proficiency in one skill of your choice"),
 * as the origin feat is, so that it holds for every species. An effect that
 * says it already, or says how many and not which, goes before the words.
 */
export function skillTrait(species, trait, effects) {
  const ask = (n, only, i = 0, tools = false) => askSkills(`species:${slug(trait.name)}${i ? `:${i + 1}` : ''}`,
    `Skill${tools ? ' or tool' : ''} from ${species.name}`, n, only, tools ? { tools } : {});
  if (effects.some(isSkill)) {
    return effects.map((e, i) => (isSkill(e) && e.choose > 0 ? ask(e.choose, (e.values || []).map((v) => v.toLowerCase()), i) : e));
  }
  const out = [...effects];
  // Two other ways to write it, said the usual way first.
  const text = (trait.text || '')
    .replace(new RegExp(`\\bChoose (${NUMBER}) ([^.]*\\bskills?\\b[^.]*)\\. You (?:gain|have) proficiency (?:in|with) (?:that|those|the chosen) skills?`, 'gi'), 'You gain proficiency in $1 $2')
    .replace(new RegExp(`\\bYou (gain|have) (${NUMBER}) skill proficienc(?:y|ies)\\b`, 'gi'), 'You $1 proficiency in $2 skills');
  // Only a reason may stand before it: "while raging" is not for good.
  for (const [, said] of text
    .matchAll(/(?:^|[.!:][*_]*\s+|\n)[*_]*(?:(?:(?:(?:Thanks|Owing|Due) to|Because of|In addition)[^.,]*, )?You (?:also )?(?:(?:gain|have) proficiency|are proficient)|(?:Your|This|These) [^.,]*?\b(?:gives?|grants?) you proficiency) (?:in|with) ([^.]+)/gi)) {
    const many = new RegExp(`\\b(${NUMBER}) (?:(?:additional|extra|other|more|of the following) )*skills?\\b( or (?:one )?tools?\\b)?`, 'i').exec(said);
    const given = skillsIn(many ? said.slice(0, many.index) : said);
    if (many) out.push(ask(COUNT[many[1].toLowerCase()] || Number(many[1]), skillsIn(said.slice(many.index)), out.length, Boolean(many[2])));
    if (!many && given.length > 1 && /\bor\b/i.test(said)) out.push(ask(1, given, out.length));
    else if (given.length) out.push({ type: 'proficiency', kind: 'skill', values: given });
  }
  return out;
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

const TOOL_KINDS = ["Artisan's tools", 'Musical instrument', 'Gaming set'];

/** The names to pick from. A lute is only a word in the entry "Musical Instrument". */
export function toolNames(equipment, kinds = []) {
  const gear = (equipment?.gear || []).filter((g) => g.category === 'Tools');
  const inside = (kind) => variantsOf(gear.find((g) => isKind(g.name, kind)));
  const own = gear.map((g) => g.name).filter((n) => !TOOL_KINDS.some((k) => isKind(n, k)));
  const craft = own.filter((n) => /(supplies|tools|utensils)$/i.test(n) && !/^(navigator|thieves)/i.test(n));
  return kinds.length ? kinds.flatMap((k) => (k === TOOL_KINDS[0] ? craft : inside(k)))
    : [...own, ...TOOL_KINDS.flatMap(inside)];
}
const isKind = (said, kind) => said.toLowerCase().includes(kind.toLowerCase());
/** A line of a tool's entry, by its name: "**Craft:** Jug, Lamp". */
const entryLine = (entry, name) => (new RegExp(`\\*\\*${name}:\\*\\*(.+)`).exec(entry?.text)?.[1] || '').trim();
const variantsOf = (entry) => entryLine(entry, 'Variants').replace(/\s*\([^)]*\)/g, '').split(',')
  .map((s) => s.trim().replace(/^./, (m) => m.toUpperCase())).filter(Boolean);

/**
 * What the book says of a tool: { name, ability, tasks: [{ what, dc }], crafts:
 * [name] }, or null when it has no such tool. A lute has the facts of the
 * entry "Musical Instrument", under its own name.
 */
export function toolFacts(name, equipment) {
  const key = slug(name);
  let own = null;
  const entry = (equipment?.gear || []).find((g) => {
    if (g.category !== 'Tools') return false;
    own = [g.name, ...variantsOf(g)].find((n) => slug(n) === key);
    return Boolean(own);
  });
  if (!entry) return null;
  const long = /^\w+/.exec(entryLine(entry, 'Ability'))?.[0];
  return { name: own,
    ability: ABILITIES.find((a) => ABILITY_NAMES[a] === long) || null,
    // "Detect poisoned drink (DC 15), or identify alcohol (DC 10)"
    tasks: [...entryLine(entry, 'Utilize').matchAll(/(.+?)\s*\(DC (\d+)\)(?:,\s*)?(?:or\s+)?/g)]
      .map(([, what, dc]) => ({ what: what.replace(/^./, (m) => m.toUpperCase()), dc: Number(dc) })),
    // A comma inside brackets belongs to the name: "(except Pistol, Musket, and Sling)".
    crafts: entryLine(entry, 'Craft').replace(/_/g, '').split(/,\s*(?![^(]*\))/).filter(Boolean) };
}

/** The purchase cost of one entry, or of the bundle that it is sold in: twenty arrows, not one. */
function asMade(name, thing) {
  const costCp = thing?.bundle?.costCp ?? thing?.costCp;
  if (!(costCp > 0)) return { name, note: 'The book gives no price for it' };
  const many = /\((\d+)\)$/.exec(thing.bundle?.name || '')?.[1];
  // Half the price in materials, rounded down, and a day for each 10 GP or part of it.
  return { name, id: thing.id, costCp, materialsCp: Math.floor(costCp / 2), days: Math.ceil(costCp / 1000),
    ...(many ? { note: `Makes ${many}` } : {}) };
}

/** "Lantern, Hooded" and "Hooded Lantern", "Arrow" and "Arrows", are one thing. */
const plainName = (s) => slug(s.replace(/^([^,(]+), ([^,(]+)$/, '$2 $1')).replace(/s$/, '');

/**
 * What can be made with a tool, by the rules for crafting: [{ name, id, costCp,
 * materialsCp, days, note }]. The days are one person's; two halve them. What
 * has no price of its own has a note and no numbers.
 */
export function craftsOf(name, equipment) {
  const { weapons = [], armor = [], gear = [] } = equipment || {};
  const all = [...weapons, ...armor, ...gear];
  return (toolFacts(name, equipment)?.crafts || []).flatMap((said) => {
    // Named by its class: "Medium armor (except Hide)".
    const kind = /^(?:Any )?(Melee|Ranged|Light|Medium|Heavy) (weapon|armor)s?(?: \(except (.+)\))?$/.exec(said);
    if (kind) {
      const not = (kind[3] || '').split(/,\s*(?:and\s+)?|\s+and\s+/);
      return (kind[2] === 'weapon' ? weapons : armor)
        .filter((x) => x.category?.includes(`${kind[1]} ${kind[2] === 'weapon' ? 'W' : 'A'}`)
          && !not.includes(x.name.replace(/ Armor$/, '')))
        .map((x) => asMade(x.name, x));
    }
    // This one has its own rule, and it is quicker than its price says.
    if (said === 'Potion of Healing') return [{ ...asMade(said, all.find((x) => x.name === said)), days: 1 }];
    if (said === 'Spell Scroll') return [{ name: said, note: 'Its cost and its days go by the level of the spell' }];
    const thing = all.find((x) => plainName(x.name) === plainName(said));
    // An Arcane Focus "varies": it is a crystal, an orb, a rod, each with its price.
    const forms = thing?.costCp ? [] : all.filter((x) => x.name.startsWith(`${said} (`));
    return forms.length ? forms.map((x) => asMade(x.name, x)) : [asMade(said, thing)];
  });
}

/** "Thieves' Tools" or "Choose 3 Musical Instruments", as an effect. */
function toolEffect(key, text) {
  const said = String(text || '').replace(/_|\s*\([^)]*\)/g, '').trim();
  if (!said || /^(none|-+)\.?$/i.test(said)) return null;
  const kinds = TOOL_KINDS.filter((k) => isKind(said, k));
  if (!/\bchoose\b/i.test(said) || !kinds.length) {
    return { type: 'proficiency', kind: 'tool', values: said.split(/,\s*(?:and\s+)?|\s+and\s+/) };
  }
  return askTools(key, Number(/\d/.exec(said)) || 1, kinds,
    kinds.map((k, i) => (i ? k.toLowerCase() : k)).join(' or '));
}

const askTools = (key, n, kinds, name) => ({ type: 'choice', from: 'tools', key: `tool-${key}`, name, kinds,
  count: [[1, n]], pool: 'tool' });

/**
 * Who gives this hero tools, as features that are never listed: the first
 * class, a later one for the few it brings (trainingSaid), the background, and homebrew that says "two tools", not which.
 */
export function toolGrants(ch, sources, features) {
  const ids = [...new Set((ch.classes || []).map((c) => String(c.class).toLowerCase()))];
  const taught = ids.map((id, i) => { const cls = (sources.classes || []).find((c) => c.id === id); return [cls?.name, toolEffect(id, trainingSaid(cls, i > 0).tools)]; });
  const bg = (sources.backgrounds || []).find((b) => b.id === ch.background);
  const open = features.flatMap((f) => (f.effects || [])
    .filter((e) => e.type === 'proficiency' && e.kind === 'tool' && e.choose > 0 && !e.values?.length)
    .map((e) => [f.name, askTools(slug(f.name), e.choose, [], `Tool (${f.name})`)]));
  return [...taught,
    [`Background (${bg?.name})`, toolEffect(`background-${bg?.id}`, bg?.toolProficiency)], ...open]
    .filter(([, e]) => e).map(([origin, e]) => ({ id: `tools:${origin}`, name: origin, origin, level: 1, effects: [e] }));
}

/** The tools of the book by their key. The book is read once and never changes, and every sheet asks. */
const toolsOfBook = new WeakMap();
function toolsKnown(equipment) {
  const read = () => new Map([...toolNames(equipment), ...(RULES.tools || [])].map((n) => [slug(n), n]));
  if (!equipment) return read();
  if (!toolsOfBook.has(equipment)) toolsOfBook.set(equipment, read());
  return toolsOfBook.get(equipment);
}

/** Every tool in these effects, once, with its sources. Homebrew files some under skills. */
export function toolsHeld(effects, equipment) {
  const known = toolsKnown(equipment);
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
  const needs = ruleOf(feat).needs || {};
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
  const rule = ruleOf(feat);
  // A fighting style's rule lives with the class that teaches it.
  const style = state.styles[feat.id] || [];
  const effects = [...(rule.effects || []), ...style];
  const picked = [];
  const ask = (part, label, options, problem = null, twice = null) => {
    const key = `${slot.key}:${part}`;
    const stored = ch.choices?.[key];
    const value = options.some((o) => o.key === stored) ? stored : null;
    if (!options.length) return null;     // Grappler, with both scores at 20
    state.choices.push({ key, name: `${feat.name}: ${label}`, options, value, panel: 'feats',
      parent: slot.key, from: slot.origin, problem: twice ? `${twice} is taken twice. It counts once.` : problem, ...(twice ? { twice } : {}) });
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
        || (!gone.includes(x) && !had.has(x.toLowerCase())))), null,
      // Kept and said when something that is no pick, or an earlier one, gives it too.
      all.includes(stored(part)) && (state.fixed.has(stored(part).toLowerCase())
        || parts.slice(0, i).some((p) => stored(p) === stored(part))) ? stored(part) : null);
    }).filter(Boolean);
    for (const v of got) for (const list of [state.skills, state.fixed]) list.add(v.toLowerCase());
    const skills = got.filter((v) => v.toLowerCase() in SKILLS);
    const tools = got.filter((v) => !skills.includes(v));
    skills.forEach((s) => state.given.add(s.toLowerCase()));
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
 * `skills` is what they have already, tools too, so Skilled does not offer it.
 * `fixed` is the part of it that nobody picked: Skilled says when it is that.
 *
 * `holds` in the answer is the feats that may not be taken again by another
 * road, and `skills` the ones that came with Skilled.
 *
 * @returns {{features: object[], choices: object[], holds: Set, skills: Set}}
 */
export function heroFeats(ch, sources, totalLevel, held = [], skills = [], fixed = []) {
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
  // One of the table's own has its rule in its record, and is counted like any feat.
  const isStyle = (id) => byId(id)?.category === 'Fighting Style' && Boolean(RULES.feats?.[id]);
  const have = held.map((f) => f.id.slice(5)).filter((id) => isStyle(id) || !holds.has(id));
  const casts = (id) => Boolean(ruleOf(byId(id)).spells);
  const allLists = Object.keys(RULES.spellLists || {}).length;
  for (const id of chosen) if (casts(id) && chosen.filter((x) => x === id).length >= allLists) holds.add(id);
  const state = { choices: [], skills: new Set([...skills, ...fixed]), fixed: new Set(fixed), given: new Set(), lists: [],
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
      from: slot.origin, feat: true, blocked, ...(again ? { twice: byId(value).name } : {}),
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
