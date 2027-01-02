/**
 * ADVENTURE - a published adventure, from the book on the shelf to the campaign.
 *
 * The server reads the PDF (tools/pdf_book.py) and leaves three lists: the
 * sections in reading order, each with the `parent` it stands in and its parts
 * (text, read, sidebar, table, and where a monster, an item or a map stands),
 * the stat blocks and the items, with `record` as the app keeps them. reviewOf() makes the list the DM looks over out of it,
 * and bringIn() saves what is ticked:
 *
 *   a page for the adventure, and one for each section (core/pages.js), with
 *     within      the id of the adventure's page
 *     order       its place in the book; `depth`, how far in it stands
 *     adventure   which import it came with, `book` which book
 *     holds       the sections it was made of, by their titles
 *     made        what it said when it came: see wasChanged()
 *     foes        the stat blocks printed with it
 *     boxOf       on a handout: the box to read aloud it was made of
 *   and on a part `as`: 'read' for a box to read aloud, 'side' for an aside
 *   custom-monsters, custom-items: with `dmOnly`, so that no player is sent
 *     them (redact_custom in tools/table.py), and `book`
 *   npcs: for a stat block with a name of its own, hidden
 *
 *   factions, regions on the campaign, with `adventure`, `book` and `made`: what
 *     core/book-world.js found and the DM ticked. A faction has `power`, which
 *     core/moves.js begins from, and a region `shown: false`: its name reaches
 *     the players when the party is there (region_hidden in tools/table.py)
 *   quests: pages of that kind, rumours, with whom they help and cross
 *
 * None of these fields is on the list of what a player is sent. Every page is
 * hidden and every part the DM's until they show it.
 *
 * EVERY ID IS WORKED OUT from the campaign, the book and the section, and all is
 * saved with db.add(). So a second time, a second screen, or an import that was
 * cut off half way finds what is there and writes nothing over it.
 */

import { changeRecord, compendium, compendiumWithCustom, db } from './db.js';
import { castOf, changeCampaign, changeMap, listMaps, newFaction, newRegion } from './campaign.js';
import { regionsOfParts, worldOf } from './book-world.js';
import { peopleFound, personLinker } from './people-found.js';
import { questStart, questWords } from './quests.js';
import { slug } from './rules2024.js';
import { inWords, linkTo } from './store.js';
import { changePage, hasPicture, isShownPage, longHash, newPage, partsOf } from './pages.js';
import { openTo, tell } from './reveal.js';
import { respell, speller, tidyFixes, unspell } from './spellings.js';
import { parseMagicItem, parseStatblock } from '../homebrew/parse-content.js';

const list = (x) => (Array.isArray(x) ? x : []);
const str = (x) => (typeof x === 'string' ? x : '');
const plain = (x) => str(x).trim().toLowerCase().replace(/\s+/g, ' ');

/** Which import: this book in this campaign. */
export const importOf = (campaign, book) => longHash(`${campaign.id}\n${book}`);
const rootId = (adv) => `pg-${longHash(`${adv}\nroot`)}`;
const pageId = (adv, key) => `pg-${longHash(`${adv}\n${key}`)}`;

/* ------------------------------------------------------------------ */
/* the list to look over                                               */
/* ------------------------------------------------------------------ */

const LACKS = { ac: 'AC', hp: 'hit points', cr: 'challenge', abilities: 'abilities', speed: 'speed' };

/** The stat blocks beside the book's own that its text may name: the rules', and the DM's. Not those of another book or made for another campaign. */
export async function beastsFor(campaign, book = null) {
  const all = await compendiumWithCustom('monsters').catch(() => compendium('monsters').catch(() => []));
  return all.filter((m) => !(m.book && m.book !== book) && !(m.madeFor && m.madeFor !== campaign?.id));
}

/** What the DM said of creatures without a stat block, tidied: [{ name, to }]. */
export const tidyStands = (stands) => [...new Map(list(stands).filter((s) => str(s?.name).trim()).map((s) => [plain(s.name), { name: str(s.name).trim().slice(0, 80), to: str(s.to) || null }])).values()].slice(0, 120);
const standing = (stands) => tidyStands(stands).filter((s) => s.to).map((s) => ({ id: s.to, name: s.name }));

/** One stat block as the bestiary keeps it, and what the book did not say. */
function foe(m, name) {
  const source = { document: name, page: m.page || null };
  const read = m.record && typeof m.record === 'object' ? m.record : parseStatblock(str(m.text), { name: m.title }).record;
  const record = { ...read, name: str(read.name).trim() || str(m.title).trim(), source, custom: true };
  // A card with "null" on it is a card nobody trusts.
  for (const k of ['size', 'type']) record[k] ||= '';
  record.crText = record.crText || (record.cr !== null && record.cr !== undefined ? String(record.cr) : '?');
  const has = { ...record, cr: record.crText === '?' ? null : 1, abilities: Object.keys(record.abilities || {}).length === 6 ? 1 : null };
  return { record, missing: Object.keys(LACKS).filter((k) => has[k] === null || has[k] === undefined || has[k] === '').map((k) => LACKS[k]) };
}

/** "Ellison Marsh, Bandit Captain" is somebody. "Swarm of Rats" is not. */
function personIn(name, kinds) {
  const [, who, what] = /^([^,]{2,60}), (?:the |an? )?(.+)$/.exec(name) || [];
  return who && kinds.has(plain(what)) ? who : null;
}

const KIND = { read: 'read', sidebar: 'side' };

/** One part of a section as a block of its page, or null. A map has no picture here, and an item stands with its words. */
function blockOf(p, items, page) {
  if (p.kind === 'map') return { kind: 'text', title: '', text: `The map is on page ${Number(p.page) || page} of the book.` };
  const item = p.kind === 'item' ? items.find((x) => x?.id === p.id) : null;
  const made = item?.record || {};
  const text = item ? [[made.category, made.rarity].filter(Boolean).join(', '), str(made.text) || str(item.text)].filter(Boolean).join('\n\n') : str(p.text).replace(/(?<=\p{L})_{4,}/gu, ' ').trim();
  if (!text || p.kind === 'monster') return null;
  return { kind: item ? 'side' : KIND[p.kind] || 'text', title: str(item ? made.name || item.title : p.title).trim(), text };
}

/**
 * The answer of getAdventure() as a list: rows in reading order, each with its
 * depth. A section is known by the id the reader makes of its titles, and by
 * the titles themselves where an old reading gave none.
 */
export async function reviewOf(read, { book, name }) {
  const srd = await compendium('monsters').catch(() => []);
  const rows = [];
  const seen = new Map();
  const times = new Map();
  const maps = [];
  let tables = 0;
  const stands = new Map();       // a stat block -> the row it is printed in
  for (const s of list(read.sections)) {
    if (!s || typeof s !== 'object') continue;
    const above = seen.get(s.parent) || null;
    const title = str(s.title).replace(/_{2,}/g, ' ').trim() || 'No title';     // a rule under a title is read as its letters
    const path = str(s.id) || plain(title);
    const n = (times.get(path) || 0) + 1;
    times.set(path, n);
    const parts = list(s.parts).filter((p) => p && typeof p === 'object');
    const row = { key: n > 1 ? `${path} #${n}` : path, title, depth: above ? above.depth + 1 : 0, page: Number(s.page) || null,
      // The reader says it of each. A title page that holds the whole book does not make the book front matter.
      front: typeof s.front === 'boolean' ? s.front : Boolean(above?.front), foes: [],
      blocks: parts.map((p) => blockOf(p, list(read.items), Number(s.page))).filter(Boolean) };
    row.holds = [row.key];
    row.on = !row.front;
    for (const p of parts) {
      if (p.kind === 'monster') stands.set(p.id, row);
      if (p.kind === 'table') tables += 1;
      if (p.kind === 'map') maps.push({ title: str(p.title).trim(), page: Number(p.page) || row.page });
    }
    if (s.id) seen.set(s.id, row);
    rows.push(row);
  }
  // A heading with nothing under it, and nothing inside it either, is no page to open.
  for (let i = 0; i < rows.length; i += 1) {
    if (rows.slice(i, i + span(rows, i)).some((r) => r.blocks.length || r.foes.length) || [...stands.values()].includes(rows[i])) continue;
    rows[i].on = false;
    rows[i].bare = true;
  }
  const kinds = new Set([...srd.map((m) => m.name), ...list(read.monsters).map((m) => m?.record?.name || m?.title)].map(plain));
  const taken = new Map();
  // The server takes 128 letters of an id, and a name can be a whole line that was read as one.
  const short = (name) => slug(name).slice(0, 80);
  const once = (what) => { const n = (taken.get(what) || 0) + 1; taken.set(what, n); return n > 1 ? `${what}-${n}` : what; };
  const at = longHash(book).slice(0, 8);
  const some = (x) => x && typeof x === 'object' && str(x.record?.name || x.title).trim();
  const monsters = list(read.monsters).filter(some).map((m) => {
    const { record, missing } = foe(m, name);
    const person = personIn(record.name, kinds);
    record.id = `adv-${at}-${once(short(record.name) || 'monster')}`;
    stands.get(m.id)?.foes.push(record.id);
    return { record, missing, page: Number(m.page) || null, person, on: true, asPerson: Boolean(person) };
  });
  const items = list(read.items).filter(some).map((x) => {
    const made = x.record && typeof x.record === 'object' ? x.record : parseMagicItem(str(x.text), { name: x.title }).record || {};
    const record = { ...made, name: str(made.name).trim() || str(x.title).trim(), custom: true, source: { document: name, page: x.page || null } };
    record.id = `adv-${at}-${once(`item-${short(record.name)}`)}`;
    return { record, page: Number(x.page) || null, on: true };
  });
  const named = (all) => all.map((x) => ({ ...x, key: x.name, sure: x.on }));
  const about = read.about || {};
  const texts = rows.map((r) => ({ ...r, text: r.blocks.map((b) => (b.title ? `${b.title}. ${b.text}` : b.text)).join('\n') }));
  const kindsOf = monsters.map((m) => ({ name: m.record.name, type: str(m.record.type) }));
  const beasts = monsters.filter((m) => !m.person).map((m) => ({ id: m.record.id, name: m.record.name }));
  // The groups and the places first: what is one of those is nobody. Then the people, and who of them asks for something.
  const first = worldOf(texts, kindsOf);
  const { people, more } = peopleFound(rows.map((r) => ({ ...r, text: r.blocks.map((b) => (b.title ? `${b.title}\n${b.text}` : b.text)).join('\n') })), {
    kinds: [...beasts, ...srd.filter((m) => !m.legacy && !beasts.some((b) => plain(b.name) === plain(m.name)))],
    not: [...first.factions, ...first.regions, ...items.map((x) => x.record)].map((x) => x.name), title: str(about.title) || name });
  const found = people.length ? worldOf(texts, kindsOf, undefined, people) : first;
  const world = { factions: named(found.factions), regions: named(found.regions), quests: named(found.quests) };
  const inside = regionsOfParts(texts, found.regions.filter((r) => r.on));
  for (const r of rows) if (inside.has(r.key)) r.region = inside.get(r.key);
  const [low, high] = list(about.levels).map(Number);
  return { book, title: str(about.title).trim() || name, levels: low ? (high && high !== low ? `Levels ${low} to ${high}` : `Level ${low}`) : '',
    places: Boolean(about.places), flat: Boolean(read.flat), ocr: Boolean(about.ocr), maps, tables, rows, monsters, items, world,
    people: people.map((p) => ({ ...p, on: p.sure })), morePeople: more };
}

/** "page 11" or "pages 11 and 12": where the maps are in the book. */
export const mapPages = (maps) => {
  const all = [...new Set(maps.map((m) => m.page).filter(Boolean))];
  return `${all.length === 1 ? 'page' : 'pages'} ${inWords(all.map(String))}`;
};

/** How many rows from `i` on are that row and what is inside it. */
export function span(rows, i) {
  let n = 1;
  while (i + n < rows.length && rows[i + n].depth > rows[i].depth) n += 1;
  return n;
}

/** The start of the one before or after at the same depth, or -1. */
function beside(rows, i, way) {
  if (way > 0) {
    const next = i + span(rows, i);
    return rows[next]?.depth === rows[i].depth ? next : -1;
  }
  for (let j = i - 1; j >= 0 && rows[j].depth >= rows[i].depth; j -= 1) if (rows[j].depth === rows[i].depth) return j;
  return -1;
}

/** Change places with the one before (-1) or after (1), each with all that is inside it. A new list, or null. */
export function moved(rows, i, way) {
  const j = beside(rows, i, way);
  if (j < 0) return null;
  const [a, b] = way > 0 ? [i, j] : [j, i];
  const end = b + span(rows, b);
  return [...rows.slice(0, a), ...rows.slice(b, end), ...rows.slice(a, b), ...rows.slice(end)];
}

/** Can it stand further in (1) or out (-1)? Inside is inside the one above. */
export const canStand = (rows, i, way) => (way < 0 ? rows[i].depth > 0 : i > 0 && rows[i].depth <= rows[i - 1].depth);

/** Into the one above it. A title that stood alone was the first half of a title over two lines. */
export function joined(rows, i) {
  const up = rows[i - 1];
  const it = rows[i];
  const one = up.blocks.length ? { ...up, blocks: [...up.blocks, { kind: 'text', title: '', text: `**${it.title}**` }, ...it.blocks] }
    : { ...up, title: `${up.title} ${it.title}`, blocks: it.blocks };
  return [...rows.slice(0, i - 1), { ...one, on: up.on || it.on, holds: [...up.holds, ...it.holds], foes: [...up.foes, ...it.foes] }, ...rows.slice(i + 1)];
}

/* ------------------------------------------------------------------ */
/* the names of monsters in a text                                     */
/* ------------------------------------------------------------------ */

const ONE = /^(?:Humanoid\b|Beast\b)/i;
export const NUMBERS = ['two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve'];
const safe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/['\u2019]/g, "['\u2019]").replace(/[-\s]+/g, '[-\\s]+');

/** A name and its plural, as the inside of a regular expression. */
export function forms(name) {
  const all = [`${safe(name)}(?:e?s)?`];
  if (/fe?$/i.test(name)) all.push(`${safe(name.replace(/fe?$/i, ''))}ves`);
  if (/[^aeiou]y$/i.test(name)) all.push(`${safe(name.slice(0, -1))}ies`);
  if (/man$/i.test(name)) all.push(`${safe(name.slice(0, -2))}en`);
  return all.join('|');
}

/**
 * A function that makes a link of each stat block's name in a text, once in
 * each paragraph. `own` are the ones of the book. One of the rules' own is
 * linked after a number: "two guards" are a fight, "he guards" is not. After
 * "a" it is linked when it is a monster, for "a guard" and "a cat" stand in any
 * text, and not when the words say it is a likeness or a dead one.
 */
export function linker(own, srd = []) {
  const mine = own.flatMap((m) => [m.name, m.person].filter(Boolean).map((n) => [n, m.id])).filter(([n]) => n.length > 2)
    .sort((a, b) => b[0].length - a[0].length);
  const names = new Set(mine.map(([n]) => plain(n)));
  const rest = srd.filter((m) => m.name.length > 2 && !names.has(plain(m.name))).sort((a, b) => b.name.length - a.name.length);
  const edge = (words, before = '') => new RegExp(`${before || '(?<![\\p{L}\\p{N}\\[/-])'}(${words})(?![\\p{L}\\p{N}\\]-])`, 'iu');
  const own_ = mine.length;
  const counted = `\\d{1,2}|${NUMBERS.join('|')}`;
  const single = (m) => m.custom || (!ONE.test(str(m.type)) && plain(m.name) !== 'shadow');
  const before = (m) => `(?<=\\b(?:${counted}${single(m) ? '|an?|one|another|single|lone' : ''})\\s)`;
  const finds = [...mine.map(([n, id]) => [edge(forms(n)), id]),
    ...rest.map((m) => [edge(forms(m.name), before(m)), m.id, true])];
  // One look at the whole paragraph, so that the three hundred are tried only where one of them stands.
  const counts = rest.length ? new RegExp(`(?<=\\b(?:${counted}|an?|one|another|single|lone)\\s)(?:${rest.map((m) => forms(m.name)).join('|')})(?![\\p{L}\\p{N}\\]-])`, 'iu') : /(?!)/;
  return (text) => text.split(/(\n{2,})/).map((para) => {
    // What is a link already stays one, whole: linkAgain() goes over a text that has some.
    const held = [];
    const had = new Set([...para.matchAll(/\]\(monsters\/([^()[\]\s]+)\)/g)].map((m) => m[1]));
    let out = para.replace(/\[[^[\]\n]*\]\([^()\n]*\)/g, (all) => `\u0002${held.push(all) - 1}\u0003`);
    const few = counts.test(para) ? finds.length : own_;
    for (const [re, id, rules] of finds.slice(0, few)) {
      if (had.has(id)) continue;
      out = out.replace(re, (words, ...rest_) => {
        const at = rest_.at(-2);
        return rules && onlyLikeness(out.slice(0, at), out.slice(at + words.length)) ? words : `\u0002${held.push(linkTo('monsters', id, words)) - 1}\u0003`;
      });
    }
    return out.replace(/\u0002(\d+)\u0003/g, (_, i) => held[i]);
  }).join('');
}

/** "A statue of an ogre", "as tall as an ogre", "a skeleton lies in the corner": the words on both sides of a name say nobody is there. */
const LIKE = /\b(?:like|as|than|resembl\w+|statues?|statuettes?|carvings?|paintings?|images?|murals?|figurines?|skulls?|bones|skeletons?|remains|corpses?|carcass(?:es)?|hides?|heads?|shape|form|size|height|illusions?|depict\w*|portray\w*)\s+(?:of\s+)?(?:an?|one|another)\s+(?:[\w-]+\s+)?$/i;
const DEAD = /^\s*(?:\w+\s+)?(?:lies\b(?! in wait)|slumps|hangs|is dead|was (?:killed|slain))/i;
const onlyLikeness = (before, after) => LIKE.test(before.slice(-80)) || DEAD.test(after);

const DICE = '\\(?\\d{1,2}d\\d{1,3}(?:\\s*[+\u2212\u2013-]\\s*\\d{1,2})?\\)?';
/** The two words before a link to a monster, or the dice; and its id. */
export const foeLinks = () => new RegExp(`((?:${DICE}\\s+|half\\s+a\\s+|(?:[\\w-]+\\s+)?)(?:[\\w-]+\\s+)?)\\[[^[\\]\\n]*\\]\\(monsters\\/([^()[\\] \\n]+)\\)`, 'g');
/** The dice in the words before a name, as they are rolled ("1d4+2"), or null. */
export const diceSaid = (words) => {
  const m = new RegExp(DICE).exec(String(words));
  return m ? m[0].replace(/[()\s]/g, '').replace(/[\u2212\u2013]/, '-') : null;
};
const middle = (dice) => {
  const [, n, d, more = 0] = /^(\d+)d(\d+)([+-]\d+)?$/.exec(dice);
  return Math.max(1, Math.min(20, Math.round((Number(n) * (Number(d) + 1)) / 2 + Number(more))));
};

const MORE = { dozen: 12, pair: 2, couple: 2, thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18, nineteen: 19, twenty: 20 };
/** How many the words before a name speak of, or 0: "three wary", "a dozen", "a pair of", and of dice the middle. At most 20. */
export function countSaid(words) {
  const dice = diceSaid(words);
  const all = (dice ? String(words).replace(new RegExp(DICE), ` ${middle(dice)} `) : String(words)).toLowerCase().trim().split(/\s+/);
  const one = (w, i) => (/^\d{1,2}$/.test(w) ? Number(w) : w === 'dozen' && /^half/.test(all.slice(Math.max(0, i - 2), i).join(' ')) ? 6 : w === 'dozen' && NUMBERS.includes(all[i - 1]) ? 20 : Object.hasOwn(MORE, w) ? MORE[w] : NUMBERS.indexOf(w) + 2);
  return Math.min(20, all.map(one).reverse().find((c) => c > 1) || 0);
}

// Who stands with the party, in the words of the book. "Their allies" are somebody else's.
const US = "(?:party|characters?|adventurers|heroes)(?:['\u2019]s?)?";
const BESIDE = new RegExp(`\\b(?:friendly (?:to|towards?) the ${US}|allied with the ${US}|all(?:y|ies) of the ${US}|(?:fights?|stands?|battles?) (?:alongside|beside|with|for) the ${US}|(?:joins?|helps?|aids?|assists?|accompan(?:y|ies)|escorts?) the ${US}|(?:to|comes? to) the (?:${US} )?aid of the ${US}|on the ${US} side|fight for them as allies)`, 'i');
const TURNS = /\b(?:not|never|no longer|isn['\u2019]t|aren['\u2019]t|pretend\w*|unless|if|until|may|might|could|attacks?)\b/i;
const sentenceAt = (text, at) => {
  const from = at - /[^\n]*$/.exec(text.slice(0, at))[0].split(/(?<=[.!?]\s)/).pop().length;
  const end = text.slice(at).search(/[.!?](?:\s|$)|\n/);
  return text.slice(from, end < 0 ? undefined : at + end + 1);
};
const unlinked = (t) => t.replace(/\[([^[\]\n]*)\]\([^()\n]*\)/g, '$1').replace(/[*_]{1,3}/g, '').trim();

/**
 * The stat blocks of a page, with how many the text speaks of: [{ id, count,
 * named, dice, with }]. `named` is true for one that is only spoken of: not printed with
 * the page, and with no number and no "a" before its name. "The bandit captain
 * fled to the coast" puts nobody into this fight, so it is offered and not sent.
 * The same of one that stands only in a table, where one row comes and not all
 * (tableFoes() has the rows), and of one who stands with the party: `with` is
 * the sentence that says so. `dice`: what the book rolls for the number.
 */
export function foesOn(page) {
  const printed = new Set(list(page.foes));
  const found = new Map([...printed].map((id) => [id, { id, count: 1 }]));
  const here = new Set();
  const beside = new Map();
  for (const part of partsOf(page)) {
    for (const m of part.text.matchAll(foeLinks())) {
      const [all, before, id] = m;
      const had = found.get(id) || { id, count: 1 };
      found.set(id, had);
      if (part.kind === 'table') continue;
      const said = countSaid(before);
      const one = /\b(?:an?|one|another|single|lone)\s+(?:[\w-]+\s+)?$/i.test(before) && !onlyLikeness(part.text.slice(0, m.index + before.length), part.text.slice(m.index + all.length));
      const line = sentenceAt(part.text, m.index + before.length);
      if (BESIDE.test(unlinked(line)) && !TURNS.test(unlinked(line))) {
        beside.set(id, unlinked(line).slice(0, 240));
        // A name is linked once in a paragraph, so others of them may stand in the same one without a link.
        const more = new RegExp(`((?:[\\w-]+\\s+){1,2})${safe(/\[([^\]]*)\]\($/.exec(all.slice(0, all.indexOf('](') + 2))[1])}\\b`, 'i').exec(unlinked(part.text.replace(line, '')));
        const n = more && countSaid(more[1]);
        if (n || (more && /\b(?:an?|one|another)\s/i.test(more[1]))) { here.add(id); had.count = Math.max(had.count, n || 1); }
        continue;
      }
      if (said || one || diceSaid(before)) here.add(id);
      if (said > had.count) { had.count = Math.min(said, 20); had.dice = diceSaid(before); } else if (said === had.count && !had.dice) had.dice = diceSaid(before);
    }
  }
  return [...found.values()].map(({ id, count, dice }) => {
    const ally = beside.has(id) && !here.has(id);
    return { id, count, ...(dice ? { dice } : {}), ...((here.has(id) || printed.has(id)) && !ally ? {} : { named: true }), ...(ally ? { with: beside.get(id) } : {}) };
  });
}

/** The rows of a page's tables that bring monsters: [{ key, text, foes: [{ id, count, dice }] }]. */
export function tableFoes(page) {
  return partsOf(page).filter((p) => p.kind === 'table').flatMap((part) => part.text.split('\n').map((row, i) => {
    const foes = new Map();
    for (const [, before, id] of row.matchAll(foeLinks())) {
      const [count, dice] = [countSaid(before) || 1, diceSaid(before)];
      if (!foes.has(id) || foes.get(id).count < count) foes.set(id, { id, count, ...(dice ? { dice } : {}) });
    }
    return { key: `${part.id}:${i}`, text: unlinked(row).replace(/^\||\|$/g, '').split('|').map((c) => c.trim()).filter(Boolean).join(' \u00b7 '), foes: [...foes.values()] };
  })).filter((r) => r.foes.length);
}

/* ------------------------------------------------------------------ */
/* saving it                                                           */
/* ------------------------------------------------------------------ */

const words = (page) => longHash(JSON.stringify([page.name, partsOf(page).map((p) => p.text)]));
// What bringIn() and showBox() write on a page, and then what showing it and moving it do.
const CAME = new Set(['id', 'campaignId', 'kind', 'name', 'parts', 'source', 'within', 'adventure', 'book', 'holds', 'made', 'foes', 'boxOf', 'bookPage',
  'createdAt', 'updatedAt', 'shown', 'names', 'given', 'tonight', 'pictureWho', 'order', 'depth',
  // What a model wrote and nobody kept (core/screen.js) is no work of the DM's.
  'drafts', 'draftOpens', 'ideas', 'noticed',
  // Which names were put right, and which are two (core/spellings.js).
  'spellings', 'twoNames',
  // What stands in for a creature without a stat block (core/lacking.js), the region the book put it in, and
  // where its rooms are, when the DM had said so before: that is kept with the book (core/book-answers.js).
  'stands', 'regionCame', 'runCame', 'found']);
const holdsSomething = (v) => (Array.isArray(v) ? v.length > 0 : v !== undefined && v !== null && v !== '' && v !== false);
/**
 * Has the DM done anything to it since it came? On a page that is its name and
 * its words, the kind it is, and whatever is on it that did not come with it:
 * steps, a reward, a picture, a region, a day. Who can read it and where it
 * stands is not work that would be lost with it.
 */
export const wasChanged = (rec) => (Array.isArray(rec.parts)
  ? rec.kind === 'quest' ? rec.made !== pageStamp(rec) || hasPicture(rec) : rec.made !== words(rec) || rec.kind !== (rec.boxOf ? 'handout' : 'lore') || Object.keys(rec).some((k) => !CAME.has(k) && !(k === 'regionId' && rec[k] === rec.regionCame) && !(k === 'run' && rec.runCame === longHash(JSON.stringify(rec.run))) && holdsSomething(rec[k])) || list(rec.noticed).some((x) => x?.kept)
  : rec.made !== stamp(rec) || Boolean(rec.portrait));
/** A quest is its state, its steps and its sides as well as its words. */
const pageStamp = (page) => (page.kind === 'quest' ? longHash(questWords(page)) : words(page));
const stamp = (rec) => {
  const { made, updatedAt, createdAt, portrait, custom, shadowed, ...rest } = rec;
  return longHash(JSON.stringify(Object.keys(rest).sort().map((k) => [k, rest[k]])));
};

function partsFrom(blocks, id, link) {
  const parts = [];
  for (const b of blocks) {
    const text = link(b.title ? `**${b.title}**\n\n${b.text}` : b.text);
    const last = parts.at(-1);
    if (b.kind === 'text' && last && !last.as) { last.text += `\n\n${text}`; continue; }
    parts.push({ id: `pt-${longHash(`${id}\n${parts.length}`)}`, text, who: 'dm', ...(b.kind === 'text' ? {} : { as: b.kind }) });
  }
  return parts;
}

/** What is in this campaign of that book already. */
export async function heldOf(campaign, book) {
  if (!campaign) return { root: null, keys: new Set(), pages: [] };
  const adv = importOf(campaign, book);
  const pages = (await db.list('pages')).filter((p) => p.adventure === adv);
  return { root: pages.find((p) => p.id === rootId(adv)) || null, keys: new Set(pages.flatMap((p) => list(p.holds))), pages };
}

/** Every five words of a text that stand together. Two readings of a book cut its sentences at other places, and its words are the same. */
const fivesIn = (text) => {
  const all = str(text).replace(/\[([^[\]\n]*)\]\([^()\n]*\)/g, '$1').toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
  return all.length < 5 ? [] : Array.from({ length: all.length - 4 }, (_, i) => all.slice(i, i + 5).join(' '));
};
/**
 * A better reader makes ten parts of what was one. What came in before holds their words all the same, so they are
 * there already, each inside a page with another key. Adds them to `held` and says where: held.inside, key -> page.
 */
export function settle(rows, held) {
  held.inside = new Map();
  if (!held.pages.length) return held;
  const at = new Map();
  // A quest tells its scene again and is not that scene. And a page whose own part still says about as much was not cut up: nothing else is on it.
  const size = (blocks) => list(blocks).reduce((n, b) => n + fivesIn(b.text).length, 0);
  const whole = (p) => { const row = rows.find((r) => r.holds.some((k) => list(p.holds).includes(k))); return row && size(partsOf(p)) <= size(row.blocks) * 1.3 + 10; };
  for (const p of held.pages.filter((x) => !x.boxOf && x.kind !== 'quest' && !whole(x))) for (const part of partsOf(p)) for (const s of fivesIn(part.text)) if (!at.has(s)) at.set(s, p);
  const keys = new Set(held.keys);
  const open_ = [];
  for (const row of rows.filter((r) => !r.holds.every((k) => keys.has(k)))) {
    const all = row.blocks.flatMap((b) => fivesIn(b.text));
    const met = new Map();
    for (const s of all) if (at.has(s)) met.set(at.get(s), (met.get(at.get(s)) || 0) + 1);
    const [page, n] = [...met].sort((a, b) => b[1] - a[1])[0] || [];
    // Most of it on one page, or nearly all of it on several that are one part now.
    const everywhere = [...met.values()].reduce((a, b) => a + b, 0);
    if (all.length && (n * 2 >= all.length || everywhere >= all.length * 0.8)) row.holds.forEach((k) => held.inside.set(k, page)); else if (!all.length) open_.push(row);
  }
  // A heading alone is there when all that stands under it is.
  for (const row of open_.reverse()) {
    const i = rows.indexOf(row);
    const under = rows.slice(i + 1, i + span(rows, i)).filter((r) => !open_.includes(r) || held.inside.has(r.key));
    const first = under[0] && (held.inside.get(under[0].holds[0]) || held.pages.find((p) => list(p.holds).includes(under[0].holds[0])));
    if (first && under.every((r) => r.holds.every((k) => keys.has(k) || held.inside.has(k)))) row.holds.forEach((k) => held.inside.set(k, first));
  }
  for (const k of held.inside.keys()) held.keys.add(k);
  return held;
}

/** All of them, a few at a time: one computer is answering. */
async function each(all, work) {
  let failed = null;
  for (let i = 0; i < all.length && !failed; i += 6) {
    // eslint-disable-next-line no-await-in-loop
    await Promise.all(all.slice(i, i + 6).map((x) => work(x).catch((err) => { failed = err; })));
  }
  if (failed) throw failed;
}

/** Is one of these out of the book, or one the DM had already by that name? */
const theOne = (all, id, name) => list(all).find((x) => x?.id === id) || list(all).find((x) => plain(x?.name) === plain(name));

/**
 * The factions and regions that are ticked, onto the campaign, in one change.
 * One of the same name is the DM's own and stays as it is. Resolves { saved,
 * made: how many of each, ids: { factions, regions } from the book's names }.
 */
async function bringWorld(world, campaign, mark) {
  const adv = mark.adventure;
  const idOf = (kind, x) => `${kind === 'factions' ? 'fac' : 'reg'}-${longHash(`${adv}\n${kind}\n${x.key}`)}`;
  const ticked = (kind) => list(world?.[kind]).filter((x) => x.on && str(x.name).trim());
  const out = { made: { factions: 0, regions: 0 }, before: 0, ids: { factions: new Map(), regions: new Map() }, saved: campaign };
  if (!ticked('factions').length && !ticked('regions').length) return out;
  out.saved = await changeCampaign(campaign, (c) => {
    // This may run twice.
    out.made = { factions: 0, regions: 0 };
    out.before = 0;
    const fresh = [];
    for (const kind of ['regions', 'factions']) {
      c[kind] = [...list(c[kind])];
      for (const x of ticked(kind)) {
        const had = theOne(c[kind], idOf(kind, x), x.name);
        out.ids[kind].set(x.key, had?.id || idOf(kind, x));
        if (had) { out.before += 1; continue; }
        const rec = kind === 'regions' ? { ...newRegion(x.name.trim(), x.terrain), note: str(x.note), shown: false }
          : { ...newFaction(x.name.trim(), c.factions.length), agenda: str(x.agenda), power: { aim: x.aim, folk: x.folk, strength: x.strength } };
        Object.assign(rec, { id: idOf(kind, x), ...mark });
        c[kind].push(rec);
        fresh.push([rec, x]);
        out.made[kind] += 1;
      }
    }
    for (const [rec, x] of fresh) {
      const ties = list(x.ties).filter((t) => out.ids.factions.has(t.to)).map((t) => ({ id: `tie-${longHash(`${rec.id}\n${t.to}`)}`,
        way: 'both', feeling: t.feeling, shown: false, words: t.words, to: { kind: 'factions', id: out.ids.factions.get(t.to) } }));
      if (ties.length) rec.ties = ties;
      rec.made = stamp(rec);
    }
  });
  return out;
}

/** What of the factions and regions the DM has in this campaign, by name. */
export const hasOf = (campaign, kind, name) => list(campaign?.[kind]).some((x) => plain(x?.name) === plain(name));

/** How much of each the book has, to be told beside what is in the campaign. */
const foundIn = (review) => ({ parts: review.rows.filter((r) => !r.front && r.blocks.length).length, monsters: review.monsters.length, maps: list(review.maps).length,
  people: new Set([...review.monsters.map((m) => m.person), ...list(review.people).filter((p) => p.sure || p.on).map((p) => p.name)].filter(Boolean).map(plain)).size,
  quests: list(review.world?.quests).length, regions: list(review.world?.regions).length });

/**
 * Save what is ticked. `step(done, of)` as it goes. Resolves { root, pages,
 * monsters, items, people, factions, regions, quests, before, campaign }: how many are new, and how many there were
 * already. Throws when something was not saved; pressed again, it goes on.
 */
export async function bringIn(review, campaign, step = () => {}) {
  const adv = importOf(campaign, review.book);
  const [held, beasts, everybody] = await Promise.all([heldOf(campaign, review.book).then((h) => settle(review.rows, h)), beastsFor(campaign, review.book), db.list('npcs')]);
  const mark = { adventure: adv, book: review.book };
  const foes = review.monsters.filter((m) => m.on);
  const own = new Set(review.monsters.map((m) => m.record.id));
  // Who they are is known before the pages are written, so that the pages lead to them.
  const known = new Map(castOf(everybody, campaign).map((p) => [plain(p.name), p.id]));
  const idOf = (name) => known.get(plain(name)) || `npc-${longHash(`${adv}\n${plain(name)}`)}`;
  const met = list(review.people).filter((p) => p.on && str(p.name).trim());
  const card = (name) => met.find((p) => plain(p.name) === plain(name));
  const toPeople = personLinker(met.map((p) => ({ id: idOf(p.name), names: [...new Set([p.name, ...p.names])] })));
  const toFoes = linker([...foes.map((m) => ({ id: m.record.id, name: m.record.name, person: m.person })), ...standing(review.stands)], beasts.filter((m) => !own.has(m.id)));
  const link = (text) => toPeople(toFoes(text));
  const got = { root: null, pages: 0, monsters: 0, items: 0, people: 0, factions: 0, regions: 0, quests: 0, before: 0 };
  const things = foes.length + review.items.filter((x) => x.on).length;
  const rows = [];
  // A row that is left out leaves what is inside it where the next one up is.
  const up = [];
  review.rows.forEach((row, i) => {
    while (up.length && up.at(-1) >= row.depth) up.pop();
    if (!row.on) return;
    rows.push({ row, order: (i + 1) * 10, depth: up.length + 1 });
    up.push(row.depth);
  });
  let done = 0;
  const quests = list(review.world?.quests).filter((q) => q.on && str(q.name).trim());
  const of = things + rows.length + quests.length + 1;
  const tick = (made, what) => { if (made) got[what] += 1; else got.before += 1; done += 1; step(done, of); };

  await each([...foes.map((m) => ['monsters', 'custom-monsters', m.record]),
    ...review.items.filter((x) => x.on).map((x) => ['items', 'custom-items', x.record])], async ([what, kind, record]) => {
    const rec = { ...record, dmOnly: true, book: review.book };
    const { made } = await db.add(kind, { ...rec, made: stamp(rec) })
      .catch((err) => { throw err.status === 400 || err.status === 413 ? new Error(`${record.name}: ${err.message}`) : err; });
    tick(made, what);
  });

  const id = rootId(adv);
  const page = (fields) => { const p = newPage({ campaignId: campaign.id, source: review.title, ...mark, ...fields }); return { ...p, made: words(p) }; };
  const about = [review.levels && `${review.levels}.`, review.maps.length && `Maps are on ${mapPages(review.maps)} of the book.`].filter(Boolean).join('\n\n');
  // The page of the adventure first: from then on there is one press that takes it all back.
  const names = { spellings: tidyFixes(review.spellings), twoNames: list(review.twoNames) };
  const stands = tidyStands(review.stands);
  const first = await db.add('pages', page({ id, name: review.title, order: 0, depth: 0, holds: [],
    parts: [{ id: `pt-${longHash(id)}`, text: about, who: 'dm' }], ...names, ...(stands.length ? { stands } : {}), found: foundIn(review) }));
  if (!first.made) { await noteNames(first.record, names); await noteStands(first.record, stands); }
  got.root = first.record;
  tick(first.made, 'pages');

  const world = await bringWorld(review.world, campaign, mark);
  await each(rows, async ({ row, order, depth }) => {
    if (row.holds.every((k) => held.keys.has(k))) { tick(false); return; }
    const mine = pageId(adv, row.holds.find((k) => !held.keys.has(k)));
    const region = world.ids.regions.get(row.region);
    tick((await db.add('pages', page({ id: mine, name: row.title, within: id, order, depth, holds: row.holds,
      ...(row.page ? { bookPage: row.page } : {}), ...(region ? { regionId: region, regionCame: region } : {}), ...(row.lay ? { run: { lay: row.lay }, runCame: longHash(JSON.stringify({ lay: row.lay })) } : {}), foes: row.foes.filter((f) => foes.some((m) => m.record.id === f)),
      parts: partsFrom(row.blocks, mine, link) }))).made, 'pages');
  });

  Object.assign(got, world.made, { campaign: world.saved });
  got.before += world.before;
  // Where in the World book the section stands that a quest was found in.
  const pageOf = (key) => {
    const old = held.inside.get(key) || held.pages.find((p) => list(p.holds).includes(key));
    const it = rows.find(({ row }) => row.holds.includes(key));
    return { id: old?.id || (it && pageId(adv, it.row.holds.find((k) => !held.keys.has(k)))) || null, name: old?.name || it?.row.title, order: old?.order ?? it?.order, depth: old?.depth ?? it?.depth };
  };
  await each(quests.map((q, i) => [q, i]), async ([q, i]) => {
    const mine = pageId(adv, `quest\n${q.key}`);
    const at = pageOf(q.from);
    const text = [link(q.text), at.id && `In the book: ${linkTo('pages', at.id, at.name)}`].filter(Boolean).join('\n\n');
    const side = (what, kind) => { const to = world.ids[kind].get(q[what]); return to ? { [{ helps: 'helpsId', crosses: 'crossesId', region: 'regionId' }[what]]: to } : {}; };
    const giver = ({ giver: who }) => { const p = who && met.find((x) => x.key === who); return p ? { giverId: idOf(p.name) } : {}; };
    const rec = newPage({ campaignId: campaign.id, kind: 'quest', source: review.title, ...mark, ...questStart(), state: 'rumour', id: mine, name: q.name.trim(), within: id,
      order: (at.order ?? (review.rows.length + 1) * 10) + 1 + i / 100, depth: at.id ? at.depth + 1 : 1, holds: [], reward: str(q.reward),
      ...side('helps', 'factions'), ...side('crosses', 'factions'), ...side('region', 'regions'), ...giver(q),
      parts: [{ id: `pt-${longHash(mine)}`, text, who: 'dm' }] });
    tick((await db.add('pages', { ...rec, id: mine, made: pageStamp(rec) })).made, 'quests');
  });

  // A stat block "Name, Creature" is one of them, with the card the text has for that name.
  const named = foes.filter((m) => m.person && m.asPerson).map((m) => ({ ...(card(m.person) || { names: [m.person], where: [], said: [] }), name: m.person, foe: { id: m.record.id, name: m.record.name } }));
  const everyone = [...named, ...met.filter((p) => !named.some((x) => plain(x.name) === plain(p.name)))].filter((p) => !known.has(plain(p.name)));
  await each(everyone, async (p) => {
    const at = list(p.where).map(pageOf).filter((x) => x.id);
    // `where` and `want` go to the players once they meet somebody, and a book's own sentence can hold the secret. So it is all in the notes.
    const notes = [p.role && `${p.role[0].toUpperCase()}${p.role.slice(1)}.`, p.want && !list(p.said).some((s) => s.text === p.want) && `Wants: ${p.want}`, ...list(p.said).map((s) => `${s.text}${s.page ? ` (page ${s.page})` : ''}`), at.length && `In the book: ${at.map((x) => linkTo('pages', x.id, x.name)).join(', ')}`, p.foe && `Stat block: ${linkTo('monsters', p.foe.id, p.foe.name)}`].filter(Boolean);
    const rec = { id: idOf(p.name), name: p.name.trim(), disposition: 0, shown: false, campaignId: campaign.id, ...(p.role ? { role: p.role } : {}), ...(at.length ? { at: at.map((x) => x.id) } : {}),
      ...(p.names.length > 1 || (p.names[0] && p.names[0] !== p.name) ? { called: p.names } : {}), notes, firstMet: new Date().toISOString(), ...mark };
    if ((await db.add('npcs', { ...rec, made: stamp(rec) })).made) got.people += 1;
  });
  // The pages that were there before know nothing of them yet.
  got.old = everyone.length > 0 && held.pages.length > 0;
  return got;
}

/* ---- names that were written in more than one way, in what came in already ---- */

/** Write on the adventure's page what was put right, and what is two names, beside what stands there. */
export const noteNames = (root, { spellings = [], twoNames = [] }) => {
  if (!spellings.length && !twoNames.length) return Promise.resolve(root);
  return changePage(root, (p) => ({ ...p, spellings: withFixes(p.spellings, spellings), twoNames: [...new Set([...list(p.twoNames), ...twoNames])] }));
};
/** And what stands in for whom. */
export const noteStands = (root, stands) => (stands.length ? changePage(root, (p) => ({ ...p, stands: tidyStands([...list(p.stands), ...stands]) })) : Promise.resolve(root));

/** The pages of one adventure, its own page first. */
const pagesOfAdventure = async (root) => (await db.list('pages')).filter((p) => p.adventure === root.adventure && !p._error && p.kind !== 'quest' && !p.boxOf);

/**
 * Link the creatures of an adventure that is in the campaign already: with the
 * stat blocks there are now, and with `stands`, what the DM said of those that
 * have none. Not a word is changed, only what can be pressed. A link that stood
 * there stays, but where the DM gives a name to another one. Resolves
 * { links, changed, undo, root }.
 */
export async function linkAgain(campaign, root, stands = []) {
  const all = tidyStands([...list(root.stands), ...stands]);
  const beasts = await beastsFor(campaign, root.book);
  const mine = (m) => m.custom && m.book === root.book;
  const persons = new Map((await db.list('npcs')).filter((p) => p.adventure === root.adventure).flatMap((p) => list(p.notes).map((n) => [/\(monsters\/([^()\s]+)\)/.exec(str(n))?.[1], p.name])));
  const cast = (await db.list('npcs')).filter((p) => p.adventure === root.adventure && !p._error);
  const toPeople = personLinker(cast.map((p) => ({ id: p.id, names: [...new Set([p.name, ...list(p.called)])] })));
  const toFoes = linker([...beasts.filter(mine).map((m) => ({ id: m.id, name: m.name, person: persons.get(m.id) })), ...standing(all)], beasts.filter((m) => !mine(m)));
  const link = (text) => toPeople(toFoes(text));
  const given = tidyStands(stands).map((s) => [new RegExp(`\\[(${forms(s.name)})\\]\\(monsters/([^()\\s]+)\\)`, 'gi'), s.to]);
  const put = (text) => link(given.reduce((t, [re, to]) => t.replace(re, (was, words, id) => (id === to ? was : to ? linkTo('monsters', to, words) : words)), text));
  const count = (text) => (text.match(/\]\((?:monsters|people)\//g) || []).length;
  const did = [];
  let links = 0;
  const undo = async () => {
    await each(did, async ({ id, parts }) => {
      const now = await db.get('pages', id);
      if (!now) return;
      await changePage(now, (p) => marked('pages', p, { ...p, parts: list(p.parts).map((x) => { const it = parts.get(x?.id); return it && x.text === it.now ? { ...x, text: it.was } : x; }) }));
    });
    return { changed: did.length };
  };
  try {
    await each((await pagesOfAdventure(root)).filter((p) => list(p.parts).some((x) => put(str(x?.text)) !== str(x?.text))), async (page) => {
      const parts = new Map();
      await changePage(page, (p) => {
        parts.clear();
        return marked('pages', p, { ...p, parts: list(p.parts).map((x) => {
          const now = put(str(x?.text));
          if (now === str(x?.text)) return x;
          parts.set(x.id, { was: x.text, now });
          return { ...x, text: now };
        }) });
      });
      did.push({ id: page.id, parts });
      for (const { was, now } of parts.values()) links += Math.max(0, count(now) - count(was));
    });
    const after = stands.length ? await noteStands(await freshest(root), tidyStands(stands)) : root;
    return { links, changed: did.length, undo, root: after };
  } catch (err) { if (did.length) err.undo = undo; throw err; }
}
/** The texts of an adventure that is in the campaign, for lackingIn(), and the names it has stat blocks for. */
export async function textsForLacking(campaign, root) {
  const [pages, beasts] = await Promise.all([pagesOfAdventure(root), beastsFor(campaign, root.book)]);
  return { texts: pages.flatMap((p) => partsOf(p).map((x) => ({ text: unlinked(x.text), at: p.id, page: p.bookPage || null }))), beasts };
}
const fixKey = (f) => `${f.from}\n${f.to}`;
/** The newest stand last, also one that was there: they are played in order, and the last word counts. */
function withFixes(had, more) {
  const fresh = tidyFixes(more);
  const keys = new Set(fresh.map(fixKey));
  return [...tidyFixes(had).filter((f) => !keys.has(fixKey(f))), ...fresh];
}

/** What a campaign has with names in it. The stat blocks and items are those of the books its pages came from. */
async function namedIn(campaign) {
  const [pages, people, monsters, items, maps] = await Promise.all([db.list('pages'), db.list('npcs'), db.list('custom-monsters'), db.list('custom-items'), listMaps(campaign)]);
  const mine = castOf(pages, campaign).filter((p) => !p._error);
  const books = new Set(mine.map((p) => p.book).filter(Boolean));
  const ofBook = (rows) => rows.filter((r) => r.book && books.has(r.book));
  // As they are listed, maps have no pins.
  const whole = (await Promise.all(maps.map((m) => db.get('maps', m.id)))).filter(Boolean);
  return { pages: mine, npcs: castOf(people, campaign).filter((p) => !p._error), 'custom-monsters': ofBook(monsters), 'custom-items': ofBook(items), maps: whole };
}

/** Everything of a campaign for alike() in core/spellings.js. */
export async function textsOfCampaign(campaign) {
  const all = await namedIn(campaign);
  const out = [];
  const title = (text, page = null) => { if (str(text)) out.push({ text, page, title: true }); };
  for (const p of all.pages) {
    title(p.name, p.bookPage || null);
    for (const part of partsOf(p)) out.push({ text: part.text, page: p.bookPage || null });
  }
  for (const k of ['npcs', 'custom-monsters', 'custom-items', 'maps']) for (const r of all[k]) title(r.name, r.source?.page || null);
  for (const m of all.maps) for (const p of list(m.pins)) title(p?.label);
  for (const f of list(campaign.factions)) { title(f.name); out.push({ text: str(f.agenda) }); }
  for (const r of list(campaign.regions)) title(r.name);
  return out;
}

/** What came and was not changed since stays so when only a name in it was put right: "Take it all back" still takes it. */
const stamped = (kind, was, now) => {
  if (now === was) return was;
  const mark = kind === 'pages' ? pageStamp : stamp;
  return was.made && was.made === mark(was) ? { ...now, made: mark(now) } : now;
};
const marked = (kind, rec, now) => {
  if (kind !== 'campaigns' || now === rec) return stamped(kind, rec, now);
  const out = { ...now };
  for (const k of ['factions', 'regions']) if (Array.isArray(now[k])) out[k] = now[k].map((x, i) => stamped(k, rec[k][i], x));
  return out;
};

/** The page as it is saved: the one in hand is from before the correction. */
const freshest = async (page) => await db.get('pages', page.id) || page;

/**
 * Put corrections, [{ from, to }], into all a campaign has. Resolves
 * { changed, campaign, undo }: how many records, the campaign as it is now, and
 * a function that writes the old words back wherever nobody has written since.
 * What was said and done at the table (the Story's own record) stays as it was.
 * Throws when something was not saved. Pressed again, it goes on, and the error
 * has an `undo` as well, for the half that was done.
 */
export async function correctCampaign(campaign, root, fixes) {
  const put = speller(fixes);
  const did = new Map();         // `kind/id` -> the record before and after
  let noted = null;              // the corrections on the adventure's page, before and after
  const undo = async (now) => {
    const back = new Map();
    const to = await through(now, (kind, rec) => {
      const it = did.get(`${kind}/${rec.id}`);
      return it ? unspell(it.was, it.after, rec, put) : rec;
    }, back);
    if (noted) {
      const [was, after] = noted.map((all) => JSON.stringify(all));
      const old = new Set(noted[0].map(fixKey));
      const mine = new Set(tidyFixes(fixes).map(fixKey).filter((k) => !old.has(k)));
      await changePage(await freshest(root), (p) => {
        const here = tidyFixes(p.spellings);
        return { ...p, spellings: JSON.stringify(here) === after ? JSON.parse(was) : here.filter((f) => !mine.has(fixKey(f))) };
      });
    }
    return { changed: back.size, campaign: to };
  };
  try {
    const now = await through(campaign, (kind, rec) => respell(kind, rec, put), did);
    if (root) {
      await changePage(await freshest(root), (p) => {
        noted = [tidyFixes(p.spellings), withFixes(p.spellings, fixes)];
        return { ...p, spellings: noted[1] };
      });
    }
    return { changed: did.size, campaign: now, undo };
  } catch (err) {
    if (did.size) err.undo = undo;
    throw err;
  }
}

/** Every record of a campaign through `to(kind, record)`. What changed goes into `did`. Resolves the campaign as it is then. */
async function through(campaign, to, did) {
  const all = await namedIn(campaign);
  const one = async (kind, rec, change) => {
    if (to(kind, rec) === rec) return null;
    // Somebody may have written since the list was read. What counts is the record this was worked out on.
    let was = rec;
    const after = await change((now) => { was = structuredClone(now); delete was.image; return marked(kind, now, to(kind, now)); });
    did.set(`${kind}/${rec.id}`, { was, after });
    return after;
  };
  await each(Object.entries(all).flatMap(([kind, rows]) => rows.map((r) => [kind, r])),
    ([kind, r]) => one(kind, r, (fn) => (kind === 'maps' ? changeMap(r.id, fn) : changeRecord(kind, r, fn))));
  return await one('campaigns', campaign, (fn) => changeCampaign(campaign, fn)) || campaign;
}

/** Does another campaign have pages of the same books? The stat blocks and items are those of the book, and the same in both. */
export async function booksShared(campaign) {
  const pages = (await db.list('pages')).filter((p) => p.book);
  const mine = new Set(castOf(pages, campaign).map((p) => p.book));
  return pages.some((p) => p.campaignId && p.campaignId !== campaign.id && mine.has(p.book));
}

/** Has the world that moves, or the DM on its screen, made something else of a faction? */
function playedOn(c, f) {
  const now = c.moves?.powers?.[f.id];
  return Boolean(now) && (['aim', 'folk', 'strength'].some((k) => now[k] !== f.power?.[k]) || now.plan > 0);
}

/**
 * Take an import back: all that came with it and the DM has not changed since.
 * The adventure's page goes last, so that a press that was cut off can be
 * pressed again. Resolves { gone, kept, needed }: how many went, and the names
 * of what stayed because it was changed or because a prepared fight needs it.
 */
export async function takeBack(root) {
  const [pages, people, monsters, items, campaigns] = await Promise.all(['pages', 'npcs', 'custom-monsters', 'custom-items', 'campaigns'].map((k) => db.list(k)));
  const mine = (all) => all.filter((r) => r.adventure === root.adventure && r.id !== root.id);
  const elsewhere = pages.some((p) => p.book === root.book && !p.within && p.adventure && p.adventure !== root.adventure);
  // A stat block the DM's own prepared fight needs stays with it.
  const used = new Set(campaigns.flatMap((c) => list(c.encounterTemplates)).flatMap((t) => list(t?.monsters).map((m) => m.monsterId)));
  const ofBook = (rows) => (elsewhere ? [] : rows.filter((r) => r.book === root.book && r.dmOnly));
  const all = [...mine(pages).map((r) => ['pages', r]), ...mine(people).map((r) => ['npcs', r]),
    ...ofBook(monsters).map((r) => ['custom-monsters', r]), ...ofBook(items).map((r) => ['custom-items', r])];
  const kept = all.filter(([, r]) => wasChanged(r));
  const keptOnes = kept.length;
  const needed = all.filter(([kind, r]) => kind === 'custom-monsters' && used.has(r.id) && !wasChanged(r));
  const go = all.filter((x) => !kept.includes(x) && !needed.includes(x));
  await each(go, ([kind, r]) => db.del(kind, r.id));
  const home = campaigns.find((c) => c.id === root.campaignId);
  let left = 0;
  if (home && ['factions', 'regions'].some((k) => list(home[k]).some((x) => x?.adventure === root.adventure))) {
    await changeCampaign(home, (c) => {
      left = 0;
      kept.length = keptOnes;
      for (const k of ['factions', 'regions']) {
        c[k] = list(c[k]).filter((x) => {
          if (x?.adventure !== root.adventure) return true;
          if (x.made !== stamp(x) || x.id === c.currentRegionId || playedOn(c, x)) { kept.push([k, x]); return true; }
          left += 1;
          return false;
        });
      }
    });
  }
  // As it is now: whoever asks may hold it as it came, and have written on it since.
  const top = pages.find((p) => p.id === root.id) || root;
  const keepRoot = wasChanged(top);
  if (!keepRoot) await db.del('pages', top.id);
  const names = (rows) => rows.map(([, r]) => r.name || 'No name');
  return { gone: go.length + left + (keepRoot ? 0 : 1), kept: [...(keepRoot ? [top.name || 'No name'] : []), ...names(kept)], needed: names(needed) };
}

/* ------------------------------------------------------------------ */
/* the pages of one, in the World book                                 */
/* ------------------------------------------------------------------ */

/** The adventure's page and all in it, in order. [] when it is gone. */
export function pagesIn(pages, id) {
  const root = pages.find((p) => p.id === id);
  return root ? [root, ...pages.filter((p) => p.within === id && !p._error).sort((a, b) => (a.order ?? 0) - (b.order ?? 0) || a.id.localeCompare(b.id))] : [];
}

/** Two places changed: only the numbers of those that moved are written. Resolves the pages as saved. */
export async function movePage(all, page, way) {
  const rows = all.slice(1);
  const next = moved(rows, rows.findIndex((p) => p.id === page.id), way);
  if (!next) return [];
  const orders = rows.map((p) => p.order ?? 0);
  const saved = [];
  await each(next.map((p, i) => [p, orders[i]]).filter(([p, order]) => p.order !== order), async ([p, order]) => {
    saved.push(await changePage(p, (now) => ({ ...now, order })));
  });
  return saved;
}
export const canMove = (all, page, way) => {
  const rows = all.slice(1);
  const i = rows.findIndex((p) => p.id === page.id);
  return i >= 0 && Boolean(moved(rows, i, way));
};

/** A part of a page that goes, for those who could read it there: on a page that was hidden, nobody. */
function readAs(page, { names, ...part }) {
  const now = openTo(page, part);
  const who = now === 'party' || now.length ? now : 'dm';
  return { ...part, who, ...(Array.isArray(who) && (names || page.names) ? { names: { ...page.names, ...names } } : {}) };
}

/** What joining does that nobody would guess: to what the players see, and to what is no text. '' when nothing. */
export function joinSays(above, page) {
  const out = [];
  const seen = partsOf(page).map((p) => [openTo(page, p), openTo(above, readAs(page, p))]);
  const less = ([was, now]) => now !== 'party' && (was === 'party' || was.some((h) => !now.includes(h)));
  const alone = partsOf(page).some((p) => openTo(page, p).length === 0);
  if (isShownPage(above) && !isShownPage(page)) {
    out.push(`Players can see ${above.name}, and ${page.name} is hidden from them. Its text goes in for you alone, so they will read there what they read now and no more.`);
  } else if (seen.some(less)) {
    out.push(`Players can read something on ${page.name} that they will not see any more, because ${above.name} is ${isShownPage(above) ? 'shown to fewer of them' : 'hidden from them'}.`);
  } else if (isShownPage(above)) {
    out.push(`Players can see both. What they can read on ${page.name} they will read on ${above.name}.${alone ? ' The rest of it stays yours alone.' : ''}`);
  } else if (partsOf(page).some((p) => p.who !== 'dm')) out.push('Its text goes in for you alone. Choose there again who can read it.');
  const lost = [hasPicture(page) && 'its picture', list(page.steps).length && 'its steps', page.reward && 'its reward',
    page.giverId && 'who gave it', (page.regionId || page.placeId) && 'its place', (page.helpsId || page.crossesId) && 'whom it helps or crosses', (page.day || page.year || page.when) && 'its day'].filter(Boolean);
  if (lost.length) out.push(`Only text comes along. This goes with the page: ${inWords(lost)}.`);
  return out.join('\n\n');
}

/** Its text to the end of the one before it, and the page is gone. Resolves the one before, as saved. */
export async function joinPages(above, asked) {
  // As it is now: another screen may have written in it, shown it or hidden it.
  const page = await db.get('pages', asked.id);
  if (!page) throw new Error('That was removed on another screen.');
  const title = { id: `pt-${longHash(`${page.id}\ntitle`)}`, text: `**${page.name}**`, who: 'dm' };
  const saved = await changePage(above, (now) => {
    if (partsOf(now).some((p) => p.id === title.id)) return now;
    const next = { ...now, parts: [...list(now.parts), title, ...partsOf(page).map((p) => readAs(page, p))], holds: [...list(now.holds), ...list(page.holds)],
      foes: [...new Set([...list(now.foes), ...list(page.foes)])] };
    // Joining alone is not writing in it.
    return wasChanged(now) || wasChanged(page) ? next : { ...next, made: pageStamp(next) };
  });
  await db.del('pages', page.id);
  return saved;
}

/* ---- a box to read aloud ---- */

const boxId = (page, part) => `pg-${longHash(`${page.id}\n${part.id}\nbox`)}`;
/** The handout a box was shown as, or null. By the part, because the page it was on may have been joined with another. */
export const boxShown = (pages, page, part) => pages.find((p) => p.boxOf === part.id && p.adventure === page.adventure) || null;

/**
 * Show a box to everybody, and nothing else: the page it is on has a name that
 * tells the story, so what the players get is a handout with these words only.
 * `shown` is what boxShown() found. Resolves what tell() does.
 */
export async function showBox(page, part, shown = null) {
  const id = shown?.id || boxId(page, part);
  const text = part.text;
  const fresh = newPage({ campaignId: page.campaignId, kind: 'handout', name: 'What you see', adventure: page.adventure, book: page.book,
    within: page.within || page.id, order: (page.order ?? 0) + 0.5, depth: (page.depth ?? 0) + 1, holds: [], boxOf: part.id });
  fresh.id = id;
  fresh.parts = [{ id: `pt-${longHash(id)}`, text, who: 'dm' }];
  fresh.made = words(fresh);
  let { record } = await db.add('pages', fresh);
  if (partsOf(record)[0]?.text !== text && !wasChanged(record)) {
    record = await changePage(record, (now) => { const next = { ...now, parts: [{ ...now.parts[0], text }] }; return { ...next, made: words(next) }; });
  }
  return tell(record, [partsOf(record)[0].id], 'party', { now: true });
}
