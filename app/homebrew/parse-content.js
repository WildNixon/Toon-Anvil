/**
 * Parsers for the content kinds that are not subclasses.
 *
 * tools/split_pdf.py already pulls monsters, magic items and spells out of a
 * dropped PDF, but it emits raw {title, text} blocks and nothing consumed
 * them. These turn that text into records shaped exactly like the compendium's
 * own, so everything downstream - the bestiary, the encounter runner, the
 * simulator - needs no idea where a record came from.
 *
 * A statblock is far more tractable than subclass prose: it carries fixed
 * labels (Armor Class, Hit Points, Challenge) in a conventional order. So
 * unlike the subclass mapper, which guesses at meaning, this is genuine
 * parsing - and it is testable against the 330 monsters already bundled by
 * rendering one to text and reading it back.
 *
 * Every parser returns { ok, record, coverage, parsed, missing, warnings }.
 * `coverage` is the fraction of expected fields actually found, and `missing`
 * names them. A parser that quietly returns a half-empty record is worse than
 * one that refuses, because the gap only surfaces mid-session.
 */

import { slug } from '../core/rules2024.js';
import { cap } from '../core/store.js';

const ABILITY_KEYS = ['str', 'dex', 'con', 'int', 'wis', 'cha'];

const clean = (s) => String(s || '').replace(/\r/g, '').replace(/[ \t]+/g, ' ').trim();

/** "1/4" -> 0.25, "5" -> 5, "—" -> null. */
export function parseCr(raw) {
  const s = clean(raw).replace(/^cr\s*/i, '');
  if (!s || /^[-—–]$/.test(s)) return null;
  const frac = /^(\d+)\s*\/\s*(\d+)/.exec(s);
  if (frac) return Number(frac[1]) / Number(frac[2]);
  const n = /^(\d+(?:\.\d+)?)/.exec(s);
  return n ? Number(n[1]) : null;
}

/** Number out of "15 (natural armor)" or "AC 15". */
const firstInt = (s) => {
  const m = /-?\d+/.exec(String(s ?? ''));
  return m ? Number(m[0]) : null;
};

/**
 * Find a labelled line's value.
 *
 * Statblocks put the label at the start of a line, but PDF extraction often
 * runs several onto one line, so this deliberately does not anchor to line
 * starts - it stops at the next known label instead.
 */
const LABELS = [
  'armor class', 'ac', 'hit points', 'hp', 'speed', 'initiative',
  'skills', 'senses', 'languages', 'challenge', 'cr', 'proficiency bonus', 'pb',
  'damage resistances', 'resistances', 'damage immunities', 'immunities',
  'damage vulnerabilities', 'vulnerabilities', 'condition immunities',
  'saving throws', 'saves', 'gear', 'traits', 'actions', 'bonus actions',
  'reactions', 'legendary actions',
];

function labelled(text, ...names) {
  const others = LABELS.filter((l) => !names.includes(l))
    .map((l) => l.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
    .sort((a, b) => b.length - a.length)
    .join('|');
  for (const name of names) {
    const esc = name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const re = new RegExp(
      `\\b${esc}\\b\\s*:?\\s*([\\s\\S]*?)(?=\\n\\s*(?:${others})\\b|\\n\\s*\\n|$)`,
      'i',
    );
    const m = re.exec(text);
    if (m && clean(m[1])) return clean(m[1]).split('\n')[0].trim();
  }
  return null;
}

/* ------------------------------------------------------------------ */
/* monsters                                                            */
/* ------------------------------------------------------------------ */

const SECTIONS = [
  ['traits', /^\s*traits\s*$/im],
  ['actions', /^\s*actions\s*$/im],
  ['bonusActions', /^\s*bonus actions\s*$/im],
  ['reactions', /^\s*reactions\s*$/im],
  ['legendaryActions', /^\s*legendary actions\s*$/im],
];

/**
 * Does this read as an action NAME rather than the first sentence of one?
 *
 * Word count is the obvious test and the wrong one: it rejected "Hand Crossbow
 * (Humanoid or Hybrid Form Only)" at seven words while happily accepting "The
 * target is cursed" at four. Title Case is the real signal - action names are
 * capitalised, sentences are not. Parenthesised qualifiers are ignored, and a
 * short list of connectives is allowed to stay lowercase.
 */
const CONNECTIVES = new Set(['or', 'and', 'of', 'the', 'a', 'an', 'in', 'on',
  'to', 'by', 'with', 'for', 'form', 'only']);

function looksLikeEntryName(s) {
  const bare = s.replace(/\([^)]*\)/g, ' ').trim();
  if (!bare || bare.length > 60) return false;
  const words = bare.split(/\s+/).filter(Boolean);
  if (!words.length || words.length > 8) return false;
  return words.every((w) => CONNECTIVES.has(w.toLowerCase()) || /^[A-Z0-9]/.test(w));
}

/** Split "Name. Text" entries out of a section body. */
function parseEntries(body) {
  const out = [];
  const lines = clean(body).split('\n').map((l) => l.trim()).filter(Boolean);
  let current = null;
  for (const line of lines) {
    const m = /^([A-Z][^.]{0,58})\.\s*(.*)$/.exec(line);
    if (m && looksLikeEntryName(m[1])) {
      if (current) out.push(current);
      current = { name: m[1].trim(), text: m[2].trim() };
    } else if (current) {
      // A wrapped line belongs to the entry above it.
      current.text = `${current.text} ${line}`.trim();
    }
  }
  if (current) out.push(current);
  return out;
}

export function parseStatblock(text, meta = {}) {
  const src = String(text || '').replace(/\r/g, '');
  const warnings = [];
  const missing = [];

  // Name: the caller usually has a better one (the block title) than the text.
  const firstLine = src.split('\n').map((l) => l.trim()).find(Boolean) || '';
  const name = clean(meta.name || firstLine) || 'Unnamed creature';

  const ac = firstInt(labelled(src, 'armor class', 'ac'));
  const hpRaw = labelled(src, 'hit points', 'hp');
  const hp = firstInt(hpRaw);
  const hitDice = hpRaw ? (/\(([^)]*d[^)]*)\)/.exec(hpRaw)?.[1] || null) : null;
  const speed = labelled(src, 'speed');

  // Abilities come in two shapes and both are common.
  //
  //   inline  "STR 8 -1 -1"           - one line per ability (2024 layout)
  //   grid    "STR DEX CON INT WIS CHA"
  //           "19 (+4) 10 (+0) 17 (+3) 12 (+1) 11 (+0) 15 (+2)"
  //
  // The grid is what a real Monster Manual gives you, and handling only the
  // inline form found one ability out of six across 72 real statblocks.
  const abilities = {};
  const grid = /\bSTR\b\s+DEX\s+CON\s+INT\s+WIS\s+CHA\b[^\n]*\n([^\n]+)/i.exec(src);
  if (grid) {
    // "19 (+4) 10 (+0) ..." - the parenthesised modifier is authoritative
    // where present, because a printed score and modifier can disagree and
    // the modifier is what gets rolled.
    const pairs = [...grid[1].matchAll(/(\d{1,2})\s*\(\s*([+-]?\s*\d+)\s*\)/g)];
    const bare = pairs.length ? [] : [...grid[1].matchAll(/(-?\d{1,2})/g)];
    ABILITY_KEYS.forEach((k, i) => {
      if (pairs[i]) {
        const score = Number(pairs[i][1]);
        abilities[k] = {
          score,
          mod: Number(String(pairs[i][2]).replace(/\s+/g, '')),
          save: Number(String(pairs[i][2]).replace(/\s+/g, '')),
        };
      } else if (bare[i]) {
        const score = Number(bare[i][1]);
        abilities[k] = { score, mod: Math.floor((score - 10) / 2),
          save: Math.floor((score - 10) / 2) };
      }
    });
  }

  if (Object.keys(abilities).length < 6) {
    for (const k of ABILITY_KEYS) {
      if (abilities[k]) continue;
      const re = new RegExp(
        `\\b${k}\\b[^\\dA-Za-z+-]{0,4}(\\d{1,2})\\s*([+-]\\s*\\d+)?\\s*([+-]\\s*\\d+)?`, 'i');
      const m = re.exec(src);
      if (!m) continue;
      const score = Number(m[1]);
      const mod = m[2] !== undefined && m[2] !== null
        ? Number(String(m[2]).replace(/\s+/g, ''))
        : Math.floor((score - 10) / 2);
      const save = m[3] !== undefined && m[3] !== null
        ? Number(String(m[3]).replace(/\s+/g, '')) : mod;
      abilities[k] = { score, mod, save };
    }
  }
  const gotAbilities = Object.keys(abilities).length;
  if (gotAbilities && gotAbilities < 6) {
    warnings.push(`only ${gotAbilities} of 6 ability scores were found`);
  }

  const crText = labelled(src, 'challenge', 'cr');
  const cr = parseCr(crText);
  const xp = crText ? firstInt(/([\d,]+)\s*XP\b/i.exec(crText)?.[1]?.replace(/,/g, '')
    ?? /XP\s*([\d,]+)/i.exec(crText)?.[1]?.replace(/,/g, '')) : null;
  const pbMatch = crText ? /PB\s*\+?(\d+)/i.exec(crText) : null;

  const typeLine = src.split('\n')[1] || '';
  const typeMatch = /(tiny|small|medium|large|huge|gargantuan)\s+([a-z]+)/i.exec(typeLine);

  // "Saving Throws Dex +5, Wis +3" is a line of its own in the older form.
  for (const [, k, n] of (labelled(src, 'saving throws', 'saves') || '').matchAll(/\b(str|dex|con|int|wis|cha)\w*\s*([+-]\s*\d+)/gi)) {
    if (abilities[k.toLowerCase()]) abilities[k.toLowerCase()].save = Number(n.replace(/\s+/g, ''));
  }

  const record = {
    id: slug(name),
    name,
    size: typeMatch ? cap(typeMatch[1]) : null,
    type: typeMatch ? typeMatch[2].toLowerCase() : null,
    tags: /\(([^)]+)\)/.exec(typeLine)?.[1] || null,
    alignment: /,\s*([A-Za-z ]+)$/.exec(clean(typeLine))?.[1] || null,
    ac,
    hp,
    hitDice,
    speed,
    abilities,
    skills: labelled(src, 'skills'),
    senses: labelled(src, 'senses'),
    languages: labelled(src, 'languages'),
    resistances: labelled(src, 'damage resistances', 'resistances'),
    immunities: labelled(src, 'damage immunities', 'immunities'),
    vulnerabilities: labelled(src, 'damage vulnerabilities', 'vulnerabilities'),
    gear: labelled(src, 'gear'),
    cr,
    crText: crText ? clean(crText).split(/\s*\(/)[0] : null,
    xp,
    pb: pbMatch ? Number(pbMatch[1]) : null,
    traits: [], actions: [], bonusActions: [], reactions: [], legendaryActions: [],
    source: meta.source || null,
    custom: true,
  };

  // Sections, in the order they appear.
  const found = SECTIONS
    .map(([key, re]) => ({ key, at: re.exec(src)?.index ?? -1, re }))
    .filter((s) => s.at >= 0)
    .sort((a, b) => a.at - b.at);
  for (const [i, s] of found.entries()) {
    const start = s.at + (s.re.exec(src)?.[0].length || 0);
    const end = i + 1 < found.length ? found[i + 1].at : src.length;
    record[s.key] = parseEntries(src.slice(start, end));
  }
  if (!found.some((s) => s.key === 'traits')) {
    // The older form has no word over them: they stand between the challenge and the actions.
    const top = /^[ \t]*(?:challenge(?: rating)?|cr)\b[^\n]*\n/im.exec(src);
    if (top) record.traits = parseEntries(src.slice(top.index + top[0].length, found.find((s) => s.at > top.index)?.at ?? src.length));
  }

  // Coverage: the fields that make a statblock usable, not every field.
  const REQUIRED = { ac, hp, speed, cr, abilities: gotAbilities === 6 ? 1 : null };
  for (const [k, v] of Object.entries(REQUIRED)) {
    if (v === null || v === undefined) missing.push(k);
  }
  const coverage = (Object.keys(REQUIRED).length - missing.length)
    / Object.keys(REQUIRED).length;

  return {
    ok: ac !== null && hp !== null && gotAbilities >= 4,
    kind: 'monster',
    record,
    coverage,
    missing,
    warnings,
  };
}


/* ------------------------------------------------------------------ */
/* magic items                                                         */
/* ------------------------------------------------------------------ */

const RARITIES = ['common', 'uncommon', 'rare', 'very rare', 'legendary', 'artifact'];

export function parseMagicItem(text, meta = {}) {
  const src = String(text || '').replace(/\r/g, '');
  const lines = src.split('\n').map((l) => l.trim()).filter(Boolean);
  const name = clean(meta.name || lines[0] || 'Unnamed item');
  const missing = [];

  // The type line: "Wondrous item, rare (requires attunement by a wizard)".
  const typeLine = lines.slice(0, 4)
    .find((l) => RARITIES.some((r) => l.toLowerCase().includes(r))) || '';

  const rarity = RARITIES
    .slice()
    .sort((a, b) => b.length - a.length)
    .find((r) => typeLine.toLowerCase().includes(r)) || null;

  const attuneMatch = /requires attunement(?:\s+by\s+([^)]+))?/i.exec(src);

  const kind = typeLine
    ? cap(clean(typeLine.split(',')[0])) : null;

  if (!rarity) missing.push('rarity');
  if (!kind) missing.push('kind');

  const body = lines.slice(typeLine ? lines.indexOf(typeLine) + 1 : 1).join('\n');
  if (!clean(body)) missing.push('description');

  const required = 3;
  return {
    ok: Boolean(rarity || kind) && Boolean(clean(body)),
    kind: 'magic-item',
    record: {
      id: slug(name),
      name,
      kind,
      rarity: rarity ? rarity.replace(/\b\w/g, (ch) => ch.toUpperCase()) : null,
      attunement: Boolean(attuneMatch),
      attunementNote: attuneMatch?.[1] ? clean(attuneMatch[1]) : null,
      text: clean(body),
      source: meta.source || null,
      custom: true,
    },
    coverage: (required - missing.length) / required,
    missing,
    warnings: [],
  };
}

/* ------------------------------------------------------------------ */
/* spells                                                              */
/* ------------------------------------------------------------------ */

const SCHOOLS = ['abjuration', 'conjuration', 'divination', 'enchantment',
  'evocation', 'illusion', 'necromancy', 'transmutation'];

export function parseSpell(text, meta = {}) {
  const src = String(text || '').replace(/\r/g, '');
  const lines = src.split('\n').map((l) => l.trim()).filter(Boolean);
  const name = clean(meta.name || lines[0] || 'Unnamed spell');
  const missing = [];

  // "3rd-level evocation" or "Evocation cantrip" - both orders appear, and
  // the cantrip form puts the school first, which is what tripped the SRD
  // converter once already.
  let level = null;
  let school = null;
  const levelled = /(\d+)(?:st|nd|rd|th)[-\s]level\s+(\w+)/i.exec(src);
  const cantrip = new RegExp(`(${SCHOOLS.join('|')})\\s+cantrip`, 'i').exec(src);
  if (levelled) {
    level = Number(levelled[1]);
    school = levelled[2].toLowerCase();
  } else if (cantrip) {
    level = 0;
    school = cantrip[1].toLowerCase();
  }
  if (level === null) missing.push('level');
  if (!school || !SCHOOLS.includes(school)) {
    school = SCHOOLS.find((s) => src.toLowerCase().includes(s)) || null;
    if (!school) missing.push('school');
  }

  const castingTime = labelledSpell(src, 'Casting Time');
  const range = labelledSpell(src, 'Range');
  const components = labelledSpell(src, 'Components');
  const duration = labelledSpell(src, 'Duration');
  for (const [k, v] of Object.entries({ castingTime, range, components, duration })) {
    if (!v) missing.push(k);
  }

  const bodyStart = /Duration:?[^\n]*\n/i.exec(src);
  const body = bodyStart
    ? src.slice(bodyStart.index + bodyStart[0].length)
    : lines.slice(2).join('\n');

  const required = 6;
  return {
    ok: level !== null && Boolean(castingTime || range),
    kind: 'spell',
    record: {
      id: slug(name),
      name,
      level,
      school,
      castingTime,
      range,
      components,
      duration,
      concentration: /concentration/i.test(duration || ''),
      ritual: /\britual\b/i.test(src),
      text: clean(body),
      source: meta.source || null,
      custom: true,
    },
    coverage: (required - missing.length) / required,
    missing,
    warnings: [],
  };
}

function labelledSpell(src, label) {
  // At the head of a line first: "Range" is also the beginning of "Ranger".
  const m = new RegExp(`^[ \\t*_-]*${label}\\b[ \\t]*:?\\s*([^\\n]+)`, 'im').exec(src)
    || new RegExp(`\\b${label}\\b\\s*:?\\s*([^\\n]+)`, 'i').exec(src);
  return m ? clean(m[1]) : null;
}

/* ------------------------------------------------------------------ */

/* ------------------------------------------------------------------ */
/* sanity                                                              */
/* ------------------------------------------------------------------ */

/**
 * Is this block a CONTAINER rather than a record?
 *
 * The failure this exists to stop: a block titled "Spell Descriptions" holding
 * five spells parsed happily as one spell with 100% coverage, because the
 * fields of the first spell inside it were right there to be found. Full marks
 * for entirely the wrong thing, which is worse than a clean refusal.
 *
 * Two tells: a title that is a heading or a fragment, and a body containing
 * the same anchor label more than once.
 */
const HEADING_TITLE = new RegExp(
  '^\\s*(?:'
  + '(?:spell|tattoo|item|monster|creature|feat|trait|action)s?\\s+'
  + '(?:descriptions?|list|table|options?)'
  + '|new\\s+(?:spell|item|monster|feat|species)s?'
  + '|actions?|reactions?|bonus actions?|legendary actions?|traits?'
  // A statblock or spell LABEL captured as a title.
  + '|(?:armor class|hit points|speed|challenge|casting time|components?'
  + '|duration|range|prerequisite|target|classes|saving throw|hit)\\b.*'
  + '|(?:str|dex|con|int|wis|cha)(?:\\s+(?:str|dex|con|int|wis|cha)){2,}'
  // A phrase left hanging on a conjunction is mid-sentence.
  + '|.*\\b(?:and|or|of|the|with|for|to|by|in|that|which)\\s*'
  + ')\\s*$', 'i',
);

const ANCHORS = {
  monster: /Armor Class\s*\d+/gi,
  spell: /Casting Time\s*:/gi,
  'magic-item': /requires attunement/gi,
};

export function containerCheck(kind, text, name) {
  const title = clean(name || '');
  // A title that runs into prose, or is long enough to be a sentence, is a
  // captured line rather than the name of a thing.
  if (!title || title.length < 3 || title.length > 60
      || /\.\s+[A-Z]/.test(title) || HEADING_TITLE.test(title)) {
    return `"${title}" is a section heading or a fragment, not the name of a `
      + `${kind}. Whatever is inside it should be picked up separately.`;
  }
  const anchor = ANCHORS[kind];
  if (anchor) {
    const hits = String(text || '').match(anchor);
    if (hits && hits.length > 1) {
      return `this block contains ${hits.length} ${kind}s, not one. Splitting `
        + 'them apart is a separate job; parsing the first and calling it the '
        + 'whole block would be wrong.';
    }
  }
  return null;
}

/**
 * What the reader of PDFs made of an entry, when it did.
 *
 * It has the page before it: which words are bold, and where a column ends. Its
 * text, read once more here, loses what only the looks said. A creature is of use
 * with its armour and hit points; all that the page did not give is named.
 */
function fromReader(kind, block, meta) {
  const r = block?.record;
  if (!r || !clean(r.name)) return null;
  const has = {
    monster: r.ac !== null && r.ac !== undefined && r.hp !== null && r.hp !== undefined && Array.isArray(r.actions),
    'magic-item': Boolean(clean(r.text)) && Boolean(r.rarity || r.kind),
    spell: typeof r.level === 'number' && Boolean(r.castingTime || r.range),
  }[kind];
  if (!has) return null;
  const missing = block.missing || [];
  return {
    ok: true, kind, record: { ...r, source: meta.source || r.source || null, custom: true },
    coverage: missing.length ? Math.max(0, 1 - missing.length / 6) : 1, missing, warnings: [],
  };
}

/** One entry of a book that was read: {title, text, page, record?, missing?}. */
export function parseBlock(kind, block, meta = {}) {
  const norm = String(kind || '').replace(/_/g, '-');
  return fromReader(norm, block, meta) || parseContent(kind, block.text, { name: block.title, ...meta });
}

/** Route a block to the right parser. */
export function parseContent(kind, text, meta = {}) {
  const norm = kind === 'magic_item' ? 'magic-item' : kind;

  // Refuse containers BEFORE parsing, so a heading can never come back with
  // high coverage borrowed from the records inside it.
  const container = containerCheck(norm, text, meta.name);
  if (container) {
    return {
      ok: false, kind: norm, record: null, coverage: 0,
      missing: ['a single record'], warnings: [container], container: true,
    };
  }

  switch (norm) {
    case 'monster': return parseStatblock(text, meta);
    case 'magic-item': return parseMagicItem(text, meta);
    case 'spell': return parseSpell(text, meta);
    default:
      return {
        ok: false, kind: norm, record: null, coverage: 0,
        missing: ['parser'], warnings: [`no parser for "${kind}"`],
      };
  }
}
