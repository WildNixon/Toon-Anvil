/**
 * Homebrew that comes as JSON: our own exports, Open5e's records, and the
 * homebrew files of 5etools. Gives the same results as reader.js.
 *
 * A file is somebody else's: only the fields named here are taken from it, as
 * text and numbers, and a rule only when validateEffect() has nothing against it.
 */

import { rulesOn } from '../core/items.js';
import { plainBonus, splitCurse, plusUnder } from './parse-content.js';
import { slug } from '../core/rules2024.js';
import { validateEffect } from './effects.js';
import { fromMarkdown, plain, tidy } from './blocks.js';
import { CLASS_NAMES, feature, findEdition, firstLevel, idFor, understand } from './reader.js';
import { levelSaid } from './levels.js';

const str = (v) => (typeof v === 'string' || typeof v === 'number' ? tidy(String(v)) : '');
const list = (v) => (Array.isArray(v) ? v : []);
const obj = (v) => (v && typeof v === 'object' && !Array.isArray(v) ? v : {});
const num = (v) => (v !== null && v !== '' && Number.isFinite(Number(v)) ? Number(v) : null);
const level = (v) => { const n = Math.round(num(v) ?? num(/\d+/.exec(str(v))?.[0]) ?? 0); return n >= 1 && n <= 20 ? n : null; };
const classOf = (v) => CLASS_NAMES.find((c) => new RegExp(`\\b${c}`, 'i').test(str(v) || str(obj(v).name))) || null;
const upper = (s) => s.replace(/\b\w/g, (c) => c.toUpperCase());

/* ------------------------------------------------------------------ */
/* ours, and anything with a name and features                          */
/* ------------------------------------------------------------------ */

function rollTable(t) {
  const entries = list(t?.entries).map((e, i) => ({ n: i + 1, text: str(e?.text), tone: ['good', 'bad'].includes(e?.tone) ? e.tone : null }));
  return entries.length && entries.every((e) => e.text) ? { name: str(t.name) || 'Table', die: `d${entries.length}`, entries } : null;
}

function plainBrew(data, meta) {
  const name = str(data.name || data.title);
  const cls = classOf(data.class || data.className || data.parentClass || data.classes?.[0]);
  const told = `${JSON.stringify(data.ruleset || data.edition || data.system || '')}`;
  const all = list(data.features).map((f) => `${str(f?.name)}: ${str(f?.text)}`).join('\n');
  const ruleset = /2014|2024/.exec(told)?.[0] || findEdition(`${told}\n${all}`);
  const features = list(data.features).flatMap((raw) => {
    const f = typeof raw === 'string' ? { name: raw } : obj(raw);
    const title = str(f.name || f.title);
    const text = str(f.text ?? f.desc ?? f.description) || list(f.entries).map(entry).join('\n\n');
    if (!title && !text) return [];
    const at = level(f.level ?? f.lvl) || levelSaid(text);
    const out = feature(title, text, at || firstLevel(cls, ruleset), !at);
    const effects = list(f.effects).filter((e) => e && typeof e === 'object' && e.type !== 'narrative_only' && !validateEffect(e).length);
    return [{ ...out, id: slug(f.id || title), ...(effects.length ? { effects: structuredClone(effects) } : {}),
      ...(f.mappingStatus === 'hand' ? { mappingStatus: 'hand' } : {}) }];
  });
  const table = Object.entries(obj(obj(data.spellTable).byLevel)).map(([l, names]) => [level(l), list(names).map(str).filter(Boolean)]).filter(([l, n]) => l && n.length);
  return {
    id: idFor(data.id || name || 'Untitled homebrew'),
    name: name || 'Untitled homebrew',
    kind: 'subclass',
    class: cls,
    ruleset,
    accent: /^#[0-9a-f]{3,8}$/i.test(data.accent) ? data.accent : null,
    flavor: { eyebrow: str(data.flavor?.eyebrow), subtitle: str(data.flavor?.subtitle), quote: str(data.flavor?.quote),
      lede: [...list(data.flavor?.lede), data.description, data.desc].map(str).filter(Boolean).slice(0, 3) },
    features: features.sort((a, b) => a.level - b.level),
    spellTable: table.length ? { byLevel: Object.fromEntries(table), source: 'table' } : null,
    rollTables: list(data.rollTables).map(rollTable).filter(Boolean),
    designNotes: [],
    sourceFile: meta.filename || null,
    adapter: 'json',
    ingestedAt: new Date().toISOString(),
    mapped: false,
    _classSure: Boolean(cls),
    // An export of this app has its rules in it, and they are better than new guesses.
    ...(features.some((f) => f.effects.length) ? { _ownRules: true } : {}),
  };
}

/* ------------------------------------------------------------------ */
/* 5etools                                                             */
/* ------------------------------------------------------------------ */

/** "{@damage 2d6}" -> "2d6", "{@spell fireball|PHB}" -> "fireball". */
const untag = (s) => {
  let t = String(s);
  for (let i = 0; i < 4 && /\{@/.test(t); i += 1) {
    t = t.replace(/\{@(\w+) ?([^{}]*)\}/g, (_, tag, arg) => {
      const [first, , shown] = arg.split('|');
      const known = { hit: `+${first}`, dc: `DC ${first}`, h: 'Hit: ', atk: { mw: 'Melee Weapon Attack:', rw: 'Ranged Weapon Attack:', 'mw,rw': 'Melee or Ranged Weapon Attack:', ms: 'Melee Spell Attack:', rs: 'Ranged Spell Attack:' }[first],
        recharge: `(Recharge ${first || 6}${first && first < 6 ? '\u20136' : ''})`, b: first, i: first, bold: first, italic: first, note: first };
      return (tag in known ? known[tag] : null) ?? (shown || first);
    });
  }
  return t;
};

/** One of their entries as a text. */
function entry(e) {
  if (typeof e === 'string' || typeof e === 'number') return tidy(untag(e));
  const x = obj(e);
  const inner = () => [...list(x.entries), ...(x.entry ? [x.entry] : [])].map(entry).filter(Boolean).join('\n\n');
  if (x.type === 'list') return list(x.items).map((i) => `\u2022 ${typeof i === 'object' && i?.name ? `**${tidy(untag(i.name)).replace(/[.:]$/, '')}.** ` : ''}${typeof i === 'object' && i?.name ? entry({ ...i, name: null }) : entry(i)}`).join('\n');
  if (x.type === 'table') return [`**${list(x.colLabels).map(entry).join(' | ')}**`, ...list(x.rows).map((r) => list(Array.isArray(r) ? r : r?.row).map((c) => (typeof c === 'object' && c?.roll ? c.roll.exact ?? `${c.roll.min}-${c.roll.max}` : entry(c))).join(' | '))].join('\n');
  if (x.type === 'abilityDc') return `**Save DC** = 8 + your proficiency bonus + your ${list(x.attributes).join(' or ')} modifier`;
  if (x.type === 'abilityAttackMod') return `**Attack modifier** = your proficiency bonus + your ${list(x.attributes).join(' or ')} modifier`;
  if (/^ref|^image|^gallery/.test(x.type || '')) return '';
  return [x.name ? `**${tidy(untag(x.name)).replace(/[.:]$/, '')}.**` : '', inner()].filter(Boolean).join(' ');
}
const entries = (v) => list(v).map(entry).filter(Boolean).join('\n\n');

function toolsSubclass(sub, data, meta) {
  const mine = (f) => str(f.subclassShortName || f.subclassName).toLowerCase() === str(sub.shortName || sub.name).toLowerCase()
    && (!f.className || str(f.className).toLowerCase() === str(sub.className || sub.class).toLowerCase());
  const pool = list(data.subclassFeature).filter(mine);
  const refs = list(sub.subclassFeatures).flat().map((r) => (typeof r === 'string' ? r : str(r?.subclassFeature) || r));
  const features = [];
  const add = (name, text, at) => { if (name && !features.some((f) => f.name === name && f.level === at)) features.push(feature(name, text, at || firstLevel(classOf(sub.className), '2014'), !at)); };
  for (const f of pool) {
    const refersTo = JSON.stringify(f.entries || []).match(/refSubclassFeature/g);
    const text = entries(f.entries);
    // The first of them only introduces the subclass and points to the rest.
    if (refersTo && str(f.name).toLowerCase() === str(sub.name).toLowerCase()) continue;
    if (str(f.name).toLowerCase() === str(sub.name).toLowerCase() && pool.length > 1 && !/\byou (?:gain|can|have)\b/i.test(text)) continue;
    add(str(f.name), text, level(f.level));
  }
  // The older files have the features inside the subclass.
  for (const r of refs) {
    if (typeof r === 'object') for (const e of [r, ...list(r.entries)]) if (e?.name && e?.entries) add(str(e.name), entries(e.entries), level(e.level) || levelSaid(entries(e.entries)));
  }
  const intro = pool.find((f) => str(f.name).toLowerCase() === str(sub.name).toLowerCase());
  const all = features.map((f) => f.text).join('\n');
  const brew = plainBrew({ name: sub.name, class: sub.className || sub.class, description: intro ? tidy(untag(list(intro.entries).find((e) => typeof e === 'string') || '')) : '',
    ruleset: /XPHB|2024/.test(`${sub.classSource} ${sub.edition === 'one' ? '2024' : ''}`) ? '2024' : findEdition(all) }, meta);
  const spells = {};
  for (const given of list(sub.additionalSpells)) {
    for (const by of [obj(given?.prepared), obj(given?.expanded)]) {
      for (const [l, names] of Object.entries(by)) {
        const said = list(names).filter((x) => typeof x === 'string').map((x) => x.split(/[|#]/)[0].replace(/\b\w/g, (c) => c.toUpperCase()));
        const at = /^s(\d)$/.exec(l) ? Number(l.slice(1)) * 2 - 1 : level(l);
        if (at && said.length) spells[at] = [...new Set([...(spells[at] || []), ...said])];
      }
    }
  }
  return { ...brew, features: features.sort((a, b) => a.level - b.level), adapter: '5etools',
    spellTable: Object.keys(spells).length ? { byLevel: spells, source: 'table' } : null };
}

const SCHOOLS = { A: 'Abjuration', C: 'Conjuration', D: 'Divination', E: 'Enchantment', V: 'Evocation', I: 'Illusion', N: 'Necromancy', T: 'Transmutation' };
const span = (d) => list(d).map((x) => (x?.type === 'timed' ? `${x.concentration ? 'Concentration, up to ' : ''}${x.duration?.amount} ${x.duration?.type}${x.duration?.amount > 1 ? 's' : ''}`
  : { instant: 'Instantaneous', permanent: 'Until dispelled', special: 'Special' }[x?.type] || '')).filter(Boolean).join(' or ');

function toolsSpell(s) {
  const c = obj(s.components);
  const material = typeof c.m === 'string' ? c.m : str(obj(c.m).text);
  const far = obj(obj(s.range).distance);
  return { id: idFor(s.name), name: str(s.name), level: num(s.level) ?? 0, school: SCHOOLS[s.school] || null,
    classes: list(obj(s.classes).fromClassList).map((x) => str(x?.name)).filter(Boolean),
    castingTime: list(s.time).map((t) => `${t?.number ?? 1} ${t?.unit ?? 'action'}`).join(' or ') || null,
    range: far.amount ? `${far.amount} ${far.type}` : upper(str(far.type || obj(s.range).type)) || null,
    components: [c.v && 'V', c.s && 'S', c.m && 'M'].filter(Boolean).join(', ') || null, material: material || null,
    duration: span(s.duration) || null, concentration: list(s.duration).some((d) => d?.concentration), ritual: Boolean(obj(s.meta).ritual),
    text: entries(s.entries), higherLevel: entries(s.entriesHigherLevel) || null, source: str(s.source) || null, custom: true };
}

const ABILITIES = ['str', 'dex', 'con', 'int', 'wis', 'cha'];
const scores = (get, save = () => null) => Object.fromEntries(ABILITIES.map((k) => [k, num(get(k))]).filter(([, v]) => v !== null)
  .map(([k, score]) => { const mod = Math.floor((score - 10) / 2); return [k, { score, mod, save: num(save(k)) ?? mod }]; }));
const named = (v) => list(v).filter((x) => x?.name).map((x) => ({ name: tidy(untag(x.name)), text: entries(x.entries) || str(x.desc) }));
const words = (v) => list(v).map((x) => (typeof x === 'string' ? x : entry(x?.special || '') || words(x?.resist || x?.immune || x?.vulnerable || x?.conditionImmune))).filter(Boolean).join(', ') || null;
const crOf = (v) => { const m = /^(\d+)\s*\/\s*(\d+)/.exec(str(v)); return m ? m[1] / m[2] : num(str(v)); };

function toolsMonster(m) {
  const type = typeof m.type === 'string' ? m.type : str(obj(m.type).type);
  const cr = typeof m.cr === 'object' ? str(obj(m.cr).cr) : str(m.cr);
  const ac = list(m.ac)[0];
  return { id: idFor(m.name), name: str(m.name), size: { T: 'Tiny', S: 'Small', M: 'Medium', L: 'Large', H: 'Huge', G: 'Gargantuan' }[list(m.size)[0] || m.size] || null,
    type: type || null, tags: null, alignment: null, ac: num(ac) ?? num(obj(ac).ac), hp: num(obj(m.hp).average), hitDice: str(obj(m.hp).formula) || null,
    speed: Object.entries(obj(m.speed)).filter(([, v]) => num(v) !== null || num(obj(v).number) !== null).map(([k, v]) => `${k === 'walk' ? '' : `${upper(k)} `}${num(v) ?? obj(v).number} ft.`).join(', ') || null,
    abilities: scores((k) => m[k], (k) => obj(m.save)[k]), skills: Object.entries(obj(m.skill)).map(([k, v]) => `${upper(k)} ${v}`).join(', ') || null,
    senses: [...list(m.senses), ...(m.passive ? [`Passive Perception ${m.passive}`] : [])].map(str).join('; ') || null, languages: list(m.languages).map(str).join(', ') || null,
    resistances: words(m.resist), immunities: [words(m.immune), words(m.conditionImmune)].filter(Boolean).join('; ') || null, vulnerabilities: words(m.vulnerable), gear: null,
    cr: crOf(cr), crText: cr || null, xp: null, pb: null, traits: named(m.trait), actions: named(m.action), bonusActions: named(m.bonus),
    reactions: named(m.reaction), legendaryActions: named(m.legendary), source: str(m.source) || null, custom: true };
}

const RARE = { none: null, unknown: null, 'unknown (magic)': null };
function toolsItem(i) {
  const r = str(i.rarity);
  return plussed({ id: idFor(i.name), name: str(i.name), kind: i.wondrous ? 'Wondrous Item' : str(i.type).split('|')[0] === 'P' ? 'Potion' : i.weapon ? 'Weapon' : i.armor ? 'Armor' : i.staff ? 'Staff'
    : { RG: 'Ring', RD: 'Rod', WD: 'Wand', SC: 'Scroll', M: 'Weapon', R: 'Weapon', LA: 'Armor', MA: 'Armor', HA: 'Armor', S: 'Armor' }[str(i.type).split('|')[0]] || 'Wondrous Item',
  rarity: r in RARE ? RARE[r] : upper(r) || null, attunement: Boolean(i.reqAttune), attunementNote: typeof i.reqAttune === 'string' && i.reqAttune !== 'optional' ? tidy(untag(i.reqAttune)).replace(/^by /, '') : null,
  text: entries(i.entries), source: str(i.source) || null, custom: true });
}

/* ------------------------------------------------------------------ */
/* Open5e                                                              */
/* ------------------------------------------------------------------ */

const open5eMonster = (m) => ({ id: idFor(m.slug || m.name), name: str(m.name), size: str(obj(m.size).name || m.size) || null, type: str(obj(m.type).name || m.type).toLowerCase() || null, tags: str(m.subtype) || null,
  alignment: str(m.alignment) || null, ac: num(m.armor_class), hp: num(m.hit_points), hitDice: str(m.hit_dice) || null,
  speed: typeof m.speed === 'string' ? m.speed : Object.entries(obj(m.speed)).filter(([, v]) => num(v)).map(([k, v]) => `${k === 'walk' ? '' : `${upper(k)} `}${v} ft.`).join(', ') || null,
  abilities: scores((k) => { const long = { str: 'strength', dex: 'dexterity', con: 'constitution', int: 'intelligence', wis: 'wisdom', cha: 'charisma' }[k]; return m[long] ?? obj(m.ability_scores)[long]; },
    (k) => m[`${{ str: 'strength', dex: 'dexterity', con: 'constitution', int: 'intelligence', wis: 'wisdom', cha: 'charisma' }[k]}_save`]),
  skills: Object.entries(obj(m.skills)).map(([k, v]) => `${upper(k)} +${v}`).join(', ') || null, senses: str(m.senses) || null, languages: str(m.languages) || null,
  resistances: str(m.damage_resistances) || null, immunities: [str(m.damage_immunities), str(m.condition_immunities)].filter(Boolean).join('; ') || null, vulnerabilities: str(m.damage_vulnerabilities) || null, gear: null,
  cr: crOf(m.challenge_rating ?? m.cr), crText: str(m.challenge_rating ?? m.cr) || null, xp: null, pb: null, traits: named(m.special_abilities), actions: named(m.actions), bonusActions: named(m.bonus_actions),
  reactions: named(m.reactions), legendaryActions: named(m.legendary_actions), source: str(m.document__title) || null, custom: true });

const open5eSpell = (s) => ({ id: idFor(s.slug || s.name), name: str(s.name), level: num(s.level_int) ?? num(s.level) ?? num(/\d/.exec(str(s.level))?.[0]) ?? 0, school: upper(str(obj(s.school).name || s.school)) || null,
  classes: (Array.isArray(s.classes) ? s.classes.map((c) => str(c?.name || c)) : str(s.dnd_class).split(/,\s*/)).filter(Boolean), castingTime: str(s.casting_time) || null, range: str(s.range_text || s.range) || null,
  components: typeof s.components === 'string' ? s.components : [s.verbal && 'V', s.somatic && 'S', s.material && 'M'].filter(Boolean).join(', ') || null, material: str(s.material_specified || (typeof s.material === 'string' ? s.material : '')) || null,
  duration: str(s.duration) || null, concentration: s.concentration === true || /^yes/i.test(s.concentration), ritual: s.ritual === true || /^yes/i.test(s.ritual), text: str(s.desc), higherLevel: str(s.higher_level) || null, source: str(s.document__title) || null, custom: true });

/** A curse is the DM's to tell. A plus in the words is the weapon's own, unless it only counts sometimes. */
const plussed = (r) => {
  const { text, curse } = splitCurse(r.text);
  const bonus = plainBonus(r.kind, text) || (/^weapon\b/i.test(r.kind || '') && plusUnder(text) ? 0 : null);
  return { ...r, text, ...(curse ? { curse } : {}), ...(bonus === null ? {} : { bonus }) };
};

/** An item somebody kept from this app: its rules and its curse come along, to be looked over. */
const ownItem = (i, read = open5eItem(i)) => ({ ...read, attunement: i.attunement === true, attunementNote: str(i.attunementNote) || null, source: str(i.source) || null,
  ...(str(i.kind) ? { kind: str(i.kind) } : {}), ...(Number.isFinite(i.bonus) ? { bonus: i.bonus } : {}),
  ...(str(i.curse) ? { curse: [str(i.curse), read.curse].filter(Boolean).join('\n') } : {}), effects: rulesOn(i) });

/** The file for one item, which ownItem() reads back. Without `curse` nothing in it says that there is one. */
export const itemFile = (r, { curse = true } = {}) => ({ name: r.name, kind: r.kind, rarity: r.rarity, attunement: Boolean(r.attunement), attunementNote: r.attunementNote || null,
  ...(Number.isFinite(r.bonus) ? { bonus: r.bonus } : {}), text: curse ? r.text : splitCurse(r.text).text, ...(curse && r.curse ? { curse: r.curse } : {}), source: r.source || null,
  effects: (r.effects || []).filter((e) => curse || !e.curse) });

const open5eItem = (i) => plussed({ id: idFor(i.slug || i.name), name: str(i.name), kind: upper(str(i.type || i.kind || obj(i.category).name)) || 'Wondrous Item', rarity: upper(str(obj(i.rarity).name || i.rarity)) || null,
  attunement: i.requires_attunement === true || /requires/i.test(i.requires_attunement), attunementNote: null, text: str(i.desc || i.text), source: str(i.document__title) || null, custom: true });

/* ------------------------------------------------------------------ */

const content = (kind, record, needs) => {
  const missing = needs.filter((k) => record[k] === null || record[k] === undefined || record[k] === '');
  return { kind, name: record.name, record, missing, ok: Boolean(record.name) && missing.length < needs.length };
};
const NEEDS = { monster: ['ac', 'hp', 'speed', 'cr'], spell: ['school', 'castingTime', 'range', 'duration', 'text'], 'magic-item': ['rarity', 'text'] };

function one(data, meta) {
  const d = obj(data);
  if (list(d.features).length) return [{ kind: 'subclass', brew: plainBrew(d, meta) }];
  if (d.challenge_rating !== undefined || (d.armor_class !== undefined && d.hit_points !== undefined)) return [content('monster', open5eMonster(d), NEEDS.monster)];
  if (d.casting_time !== undefined) return [content('spell', open5eSpell(d), NEEDS.spell)];
  if (d.castingTime !== undefined && d.name) return [content('spell', { ...open5eSpell({ ...d, casting_time: d.castingTime, desc: d.text }) }, NEEDS.spell)];
  if (d.rarity !== undefined && d.name) return [content('magic-item', (Array.isArray(d.effects) ? ownItem : open5eItem)(d), NEEDS['magic-item'])];
  if (d.ac !== undefined && d.hp !== undefined && d.abilities) {
    return [content('monster', { ...toolsMonster({ ...d, ac: [d.ac], hp: { average: d.hp, formula: d.hitDice }, speed: {}, type: str(d.type), size: '' }), size: str(d.size) || null, speed: str(d.speed) || null,
      abilities: scores((k) => obj(d.abilities)[k]?.score, (k) => obj(d.abilities)[k]?.save), cr: num(d.cr), crText: str(d.crText ?? d.cr) || null, skills: str(d.skills) || null, senses: str(d.senses) || null, languages: str(d.languages) || null,
      ...Object.fromEntries(['traits', 'actions', 'bonusActions', 'reactions', 'legendaryActions'].map((k) => [k, list(d[k]).filter((x) => x?.name).map((x) => ({ name: str(x.name), text: str(x.text) }))])) }, NEEDS.monster)];
  }
  if (list(d.archetypes).length) return d.archetypes.flatMap((a) => one({ ...obj(a), class: d.name }, meta));
  if (d.name && str(d.desc || d.description || d.text).length > 60) {
    const cls = classOf(d.class || d.className);
    const text = String(d.desc || d.description || d.text).replace(/\s*\/n\s*/g, '\n').replace(/\\n/g, '\n');
    const got = understand([{ t: 'h', level: 0, text: plain(d.name) }, ...fromMarkdown(text)], { ...meta, titles: [plain(d.name)] });
    for (const r of got) {
      if (!r.brew) continue;
      if (got.length === 1) { r.brew.name = plain(d.name); r.brew.id = slug(d.id || d.slug || d.name); }
      if (cls) Object.assign(r.brew, { class: cls, _classSure: true });
    }
    return got;
  }
  return [];
}

const DEAD = { race: 'species', species: 'species', subrace: 'species', background: 'background', feat: 'feat', class: 'class' };

/** @returns {{ results: object[], why: string|null }} */
export function fromJson(text, meta = {}) {
  let data;
  try { data = JSON.parse(text); } catch (err) {
    return { results: [], why: `It should be JSON, but it is broken: a comma or a bracket is wrong or missing${/position (\d+)/.test(err.message) ? ` near letter ${/position (\d+)/.exec(err.message)[1]}` : ''}.` };
  }
  if (/^toon-?anvil|backup/i.test(str(data?.format))) {
    return { results: [], why: 'This is a backup or a hero of this app. Bring it in under Settings, or in the Lobby for a hero.' };
  }
  const results = [];
  const d = obj(data);
  const lists = { subclass: (x) => ({ kind: 'subclass', brew: toolsSubclass(x, d, meta) }), monster: (x) => content('monster', toolsMonster(x), NEEDS.monster),
    spell: (x) => content('spell', toolsSpell(x), NEEDS.spell), item: (x) => content('magic-item', toolsItem(x), NEEDS['magic-item']) };
  for (const [key, make] of Object.entries(lists)) if (Array.isArray(d[key])) results.push(...d[key].filter((x) => x?.name).map(make));
  for (const [key, kind] of Object.entries(DEAD)) if (Array.isArray(d[key])) results.push(...d[key].filter((x) => x?.name).map((x) => ({ kind, name: str(x.name) })));
  if (!results.length) {
    const many = Array.isArray(data) ? data : list(d.results).length ? d.results : list(d.homebrew).length ? d.homebrew : list(d.subclasses).length ? d.subclasses : [data];
    for (const x of many.slice(0, 500)) results.push(...one(x, meta));
  }
  const keys = Object.keys(Array.isArray(data) ? obj(data[0]) : d).filter((k) => !k.startsWith('_')).slice(0, 6);
  return { results: results.filter((r) => r.kind !== 'subclass' || r.brew.features.length), why: results.length ? null
    : `It is JSON, with ${keys.length ? `the parts ${keys.map((k) => `"${k}"`).join(', ')}` : 'nothing in it'}. None of them is a list of features, a monster, a spell or an item in a shape that is known here.` };
}
