/**
 * What the blocks of a page say (import layer 1, the half that understands).
 *
 * `understand(blocks, meta)` gives one result for each thing it finds:
 *
 *   { kind: 'subclass', brew }                          for the review
 *   { kind: 'monster' | 'spell' | 'magic-item', record, name }
 *   { kind: 'species' | 'background' | 'feat' | 'class', name }   nothing in Build takes these yet
 *   { kind: 'nothing', why }                            in words, for the person who brought it
 *
 * Nobody writes homebrew to our conventions, so each part looks for several
 * signs and takes the strongest. What is a guess is marked as one. Pure: no DOM.
 */

import { slug } from '../core/rules2024.js';
import { inWords, listsHere } from '../core/store.js';
import { digits, headOf, inRange, levelLine, levelOpens, levelSaid, nameAndLevel, WORD } from './levels.js';
import { plain, wordsOf } from './blocks.js';
import { parseContent } from './parse-content.js';
import { sequentialEntries } from './ingest.js';

/** A name's id. One in letters that slug() drops still gets its own. */
export function idFor(name) {
  const id = slug(name).slice(0, 80);
  if (id) return id;
  let n = 7;
  for (const c of String(name)) n = (n * 31 + c.codePointAt(0)) % 2147483647;
  return `homebrew-${n.toString(36)}`;
}

export const CLASS_NAMES = ['barbarian', 'bard', 'cleric', 'druid', 'fighter', 'monk',
  'paladin', 'ranger', 'rogue', 'sorcerer', 'warlock', 'wizard'];
/** The level a subclass begins at, which is what a feature without a level most often has. */
const BEGINS = { 2014: { cleric: 1, sorcerer: 1, warlock: 1, druid: 2, wizard: 2 }, 2024: {} };
export const firstLevel = (cls, ruleset) => BEGINS[ruleset]?.[cls] || ownClasses().find((c) => c.id === cls)?.subclassLevel || 3;

/** The classes of the table's own, which a subclass may be for as well as for one of the twelve. */
export const ownClasses = () => listsHere().classes.filter((c) => c.custom);
/** One of them that this text names: "a Tinker subclass". */
const ownClassIn = (text) => ownClasses().find((c) => new RegExp(`\\b${c.name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}s?\\b`, 'i').test(text));

/* ------------------------------------------------------------------ */
/* the class                                                           */
/* ------------------------------------------------------------------ */

const ONE_OF = {
  barbarian: { family: /primal path|barbarian(?:'s)? path/i, title: /^path of\b/i, own: /\brage(?:s|ing)?\b/i, abroad: /barbar|b\u00e1rbaro/i },
  bard: { family: /bard(?:ic)? college/i, title: /^college of\b/i, own: /bardic inspiration/i, abroad: /\bbarde\b|\bbardo\b/i },
  cleric: { family: /divine domain|cleric domain/i, title: /\bdomain$|^domain of\b/i, own: /channel divinity|divine intervention/i, abroad: /kleriker|\bclerc\b|cl\u00e9rigo|chierico/i },
  druid: { family: /druid(?:ic)? circle/i, title: /^circle of\b/i, own: /wild shape/i, abroad: /druide|druida|druido/i },
  fighter: { family: /martial archetype/i, title: null, own: /action surge|second wind|superiority di(?:e|ce)/i, abroad: /k\u00e4mpfer|\bguerrier\b|guerrero|guerriero|guerreiro/i },
  monk: { family: /monastic tradition/i, title: /^(?:way|warrior) of\b/i, own: /\bki\b|focus points?|flurry of blows/i, abroad: /m\u00f6nch|\bmoine\b|\bmonje\b|\bmonaco\b|\bmonge\b/i },
  paladin: { family: /sacred oath/i, title: /^oath of\b/i, own: /lay on hands|divine smite/i, abroad: /palad\u00edn|paladino/i },
  ranger: { family: /ranger (?:archetype|conclave)/i, title: /\bconclave$/i, own: /favou?red enemy|hunter's mark|primeval awareness/i, abroad: /waldl\u00e4ufer|r\u00f4deur|explorador|\bguardaboschi\b/i },
  rogue: { family: /roguish archetype/i, title: null, own: /sneak attack|cunning action/i, abroad: /schurke|roublard|p\u00edcaro|\bladro\b|ladino/i },
  sorcerer: { family: /sorcerous origin/i, title: /\b(?:sorcery|bloodline|soul)$/i, own: /sorcery points?|metamagic/i, abroad: /zauberer|ensorceleur|hechicero|stregone|feiticeiro/i },
  warlock: { family: /otherworldly patron|warlock patron/i, title: /\bpatron$/i, own: /eldritch (?:blast|invocation)|pact magic|pact boon/i, abroad: /hexenmeister|occultiste|\bbrujo\b|\bbruxo\b/i },
  wizard: { family: /arcane tradition|wizard school/i, title: /^school of\b/i, own: /arcane recovery|spellbook/i, abroad: /magier|magicien|\bmago\b/i },
};
const KIND_WORDS = '(?:sub-?class|archetype?|domain|circle|college|oath|patron|tradition|path|school|conclave|origin|unterklasse|sous-classe|subclase|sottoclasse|subclasse)';
const OTHERS = /\b(artificer|blood hunter|mystic|psion|gunslinger|warden|shaman|witch)\b/i;

// "Reaver archetype", "for the Reaver class": a class called by its name, whichever it is.
const NAME = "\\p{Lu}[\\p{L}'\u2019-]+(?: (?:of |the )*\\p{Lu}[\\p{L}'\u2019-]+){0,2}";
const CALLED = [new RegExp(`\\b[Ff]or (?:[Tt]he|[Aa]n?) (${NAME}) [Cc]lass\\b`, 'u'), new RegExp(`(?<![\\p{L}'])(${NAME}) (?:[Aa]rchetype|[Ss]ub-?class|SUBCLASS)(?![\\p{L}])`, 'u')];
/** Words before "archetype" or "class" that say what sort it is, and name no class. */
const SORT = /^(?:the|an?|this|that|these|your|my|our|his|her|their|its|each|every|any|some|one|new|homebrew|custom|official|unofficial|original|optional|additional|alternate|alternative|expanded|revised|unearthed|arcana|playtest|player|character|hero|prestige|base|main|whole|same|other|another|martial|roguish|primal|sacred|divine|arcane|monastic|bardic|druidic|sorcerous|otherworldly|fifth|edition|dungeons?|dragons?|for|as|is|with|when|choose|and|or|in|at|by|from)$/i;
const TWELVE = new RegExp(`^(?:${CLASS_NAMES.join('|')}|${Object.values(ONE_OF).map((x) => x.abroad.source).join('|')})(?:'?s)?$`, 'i');
const close = (s) => String(s).toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');
/**
 * The class a page's head calls by a name that is none of the twelve: { name, sure }, or null.
 * "For the Reaver class" is sure of it, and so is a title such as "Ash Walk (Reaver Archetype)" or
 * a text that counts Reaver levels. "A Gothic Horror Archetype" may only say what sort it is. The
 * page's own title before "archetype", in whichever spelling, is no class.
 */
function classCalled(title, head, all) {
  let maybe = null;
  const own = [title, cleanTitle(title).name].map(close).filter((t) => t.length > 3);
  for (const [i, re] of CALLED.entries()) {
    for (const line of head.split('\n')) {
      const words = (re.exec(line)?.[1] || '').split(' ');
      while (words.length && SORT.test(words[0])) words.shift();
      const name = words.join(' ');
      if (!name || words.some((w) => TWELVE.test(w) || SORT.test(w))) continue;
      // "Gloomblade" or "The Gloomblade Archetype" is what the page is about; "Ash Walker (Reaver Archetype)" and "Reaver Archetype: Ash Walker" say whose it is.
      const apart = new RegExp(`(?:[(:|,\u2013\u2014]|\\s-)\\s*(?:the |an? )?${name}\\s+(?:archetype|sub-?class)|^${name}\\s+(?:archetype|sub-?class)\\s*[:|\u2013\u2014-]`, 'i').test(title);
      if (i && !apart && own.some((t) => t.includes(close(name)) || close(name).includes(t))) continue;
      const counted = new RegExp(`(?<![\\p{L}'])${name} levels?(?![\\p{L}])|\\blevel(?: \\d+)? ${name} feature`, 'iu').test(all);
      if (!i || apart || counted) return { name, sure: true };
      maybe ||= { name, sure: false };
    }
  }
  return maybe;
}

/** Every sign of a class, weighed: { class, sure, other, named }. `named` is what may be a class of the page's own, and may be none. */
export function findClass({ title = '', head = '', all = '', file = '' }) {
  const score = Object.fromEntries(CLASS_NAMES.map((c) => [c, 0]));
  const count = (re, s) => (s.match(new RegExp(re, 'gi')) || []).length;
  for (const c of CLASS_NAMES) {
    const { family, title: shape, own, abroad } = ONE_OF[c];
    const word = `(?:${c}|${abroad.source})`;
    const many = '(?:s|en|es|n)?\\b';
    if (new RegExp(`^${word}\\s*[:\\u2013\\u2014-]`, 'i').test(title)) score[c] += 60;
    if (new RegExp(`${word}`, 'i').test(title)) score[c] += 25;
    if (family.test(title)) score[c] += 40;
    if (shape?.test(title)) score[c] += 14;
    if (new RegExp(`\\bclass(?:e|es|name)?\\s*[:|]\\s*${word}|\\bklasse\\s*[:|]\\s*${word}`, 'i').test(head)) score[c] += 45;
    if (new RegExp(`${word}\\s+${KIND_WORDS}|${KIND_WORDS}\\s+(?:for|of|du|del|des|f\u00fcr|de)(?:\\s+(?:the|a|an|my|den|le|el))?\\s+${word}`, 'i').test(head)) score[c] += 35;
    if (family.test(head)) score[c] += 30;
    score[c] += Math.min(5, count(`${word}${many}`, head)) * 2;
    if (new RegExp(word, 'i').test(file)) score[c] += 12;
    // "paladin levels", "your monk level", "3rd-level Druid feature" are said of one's own class.
    score[c] += Math.min(6, count(`\\b${word}\\s+levels?\\b|level\\s+${word}\\b|\\bas an? ${word}\\b`, all)) * 5;
    score[c] += Math.min(3, count(own.source, all)) * (c === 'cleric' ? 2 : 4);
    score[c] += Math.min(4, count(`${word}${many}`, all));
  }
  const [[best, most], [, next]] = Object.entries(score).sort((a, b) => b[1] - a[1]);
  const other = OTHERS.exec(`${title}\n${head}`)?.[1]?.toLowerCase() || null;
  if (other && score[best] < 40) {
    // "Zinc Warden Subclass" is for the Zinc Warden. It may be a word for the sort, so the short name counts too.
    const whole = classCalled(title, head, all);
    const longer = whole && whole.name.toLowerCase() !== other && new RegExp(`\\b${other}\\b`, 'i').test(whole.name);
    return { class: null, sure: false, other: longer ? whole.name : other, ...(longer && !whole.sure ? { named: other } : {}) };
  }
  const sure = most >= 25 && most >= next * 1.5;
  // A class that is called by its name counts for more than one guessed by its words: "Reaver archetype" over "Second Wind".
  const called = sure ? null : classCalled(title, head, all);
  if (called?.sure) return { class: null, sure: false, other: called.name };
  const named = called?.name || null;
  if (most < 5 || most === next) return { class: null, sure: false, other, named };
  return { class: best, sure, other, named };
}

export function findEdition(all) {
  if (/\b(?:2024|5\.5e?|5e24|one d&d|5r)\b/i.test(all)) return '2024';
  if (/\b2014\b/.test(all)) return '2014';
  if ((all.match(/^\W*level \d+:/gim) || []).length >= 2 || /\bfocus points?\b|\bmagic action\b/i.test(all)) return '2024';
  return '2014';
}

/* ------------------------------------------------------------------ */
/* headings and what is under them                                     */
/* ------------------------------------------------------------------ */

// Parts of a page that are about the page.
const JUNK = new RegExp('^(?:(?:table of )?contents|index|licen[cs]e|credits?|art(?:ist)? credits?|attributions?|change ?-?log|version history|'
  + 'comments?(?: \\(\\d+\\))?|\\d+ comments?|see also|references|external links|navigation|navigation menu|categories|related(?: posts| articles| pages)?|share(?: this)?|'
  + 'discussion|sources?|legal(?: notice)?|disclaimer|open game licen[cs]e.*|about the author|leave a (?:reply|comment)|tags|search|menu|recent posts|archives|'
  + 'follow us|support me.*|patreon|you may also like.*|post navigation|footnotes?|inhalt(?:sverzeichnis)?|sommaire|\u00edndice|indice)$', 'i');
const NOTES = /^(?:design(?:er)?(?:'s)? notes?|balance(?: notes?)?|notes?(?: (?:&|and) suggestions)?|author'?s? notes?|dev(?:eloper)? notes?|for whoever.*|playtest notes?)$/i;
const SECTION = /^(?:(?:the |new )?(?:sub)?class(?: |-)?features?|features?|archetype features|.{2,40} features|at a glance|overview|summary|description|introduction|background|lore|flavou?r(?: text)?|rules|mechanics|sub-?class(?:es)?|merkmale|aptitudes|rasgos)$/i;
const LORE = /^(?:overview|summary|description|introduction|lore|history|flavou?r(?: text)?|quick build|playing an? .*|roleplaying.*|creating an? .*|building an? .*|becoming an? .*|appearance|personality|why .*|tenets of.*)$/i;
const MECHANIC = /\byou (?:gain|can|have|learn|know|become|are immune|add|regain|may|deal|choose)\b|\bsaving throw\b|\bbonus action\b|\bdu (?:erh\u00e4ltst|kannst|hast|bist)\b|\bvous (?:gagnez|pouvez|avez|apprenez)\b|\b(?:ganas|puedes|obtienes|tienes|puoi|ottieni|pode|ganha)\b/i;
const IMPROVES = /^(?:ability score (?:improvement|increase)|asi|\w+ archetype|subclass feature)$/i;
const same = (s) => slug(String(s).replace(/\([^)]*\)/g, '').replace(/\bimprovements?\b/gi, '')).replace(/-/g, '');

/** A table with a level, a name and a text in each row is a list of features. */
function featureRows(b) {
  const [head, ...rows] = b.rows;
  const col = (re) => head.findIndex((h) => re.test(h.trim()));
  const [lvl, name, text] = [col(new RegExp(WORD, 'i')), col(/^(?:name|feature|ability|title)$/i), col(/^(?:text|descriptions?|effects?|rules?|benefits?|details?)$/i)];
  if (lvl < 0 || name < 0 || text < 0 || lvl === name) return null;
  const out = rows.filter((r) => r[name] && r[text]).map((r) => ({ level: 7, name: r[name], raw: r[name], said: inRange(/\d+/.exec(r[lvl] || '')?.[0]), body: [{ t: 'p', text: r[text] }] }));
  return out.length && out.every((s) => s.said) ? out : null;
}

/** Headings as a list of sections, each with its own blocks and how deep it is. */
export function sectionsOf(blocks) {
  const out = [{ level: -1, name: '', body: [], said: null }];
  let rows = [];
  const after = () => { out.push(...rows); rows = []; };
  for (const [i, b] of blocks.entries()) {
    if (b.t === 'table') {
      const more = featureRows(b);
      if (more) { rows.push(...more); out.at(-1).body.push({ t: 'table', rows: [b.rows[0]] }); continue; }
    }
    if (b.t !== 'h') { out.at(-1).body.push(b); continue; }
    after();
    // "##### 3rd-level Ember feature" is about the heading above it.
    const only = levelLine(b.text);
    // "3rd Level" or "Third-level features" over the features themselves.
    const group = only && (blocks[i + 1]?.t === 'h' || blocks[i + 1]?.lead) && (!/\bfeature\s*$/i.test(b.text) || (blocks[i + 1].t === 'h' && blocks[i + 1].level > b.level));
    if (group) { out.push({ at: i, level: b.level, name: b.text, said: null, group: only, body: [], raw: b.text }); continue; }
    if (only && out.at(-1).name && !out.at(-1).body.length) { out.at(-1).body.push({ t: 'p', text: b.text }); continue; }
    const { name, level } = nameAndLevel(b.text);
    out.push({ at: i, level: b.level, name, said: level, body: [], raw: b.text });
  }
  after();
  return out;
}

export function withoutJunk(list) {
  const out = [];
  let until = null;
  for (const s of list) {
    if (until !== null && s.level > until) continue;
    until = null;
    // A feature may be called "Share" or "Index".
    if (JUNK.test(s.name) && !s.said && !(s.body[0]?.t === 'p' && (levelLine(s.body[0].text) || levelOpens(s.body[0].text)))) { until = s.level; continue; }
    out.push(s);
  }
  return out;
}

/** A body that is only links or crumbs says nothing. */
const CRUMBS = /\u2192|^back to\b|^(?:home|main page)\b|^\s*(?:posted|published|updated) (?:on|by)\b|^by [\w .]+$|^(?:share|tweet|like|reply|edit|view source|print|download)\b.{0,30}$|(?:\u00a9|\(c\)|all rights reserved|creative commons|open gaming license)/i;
const crumb = (b) => b.t === 'p' && b.text.length < 160 && CRUMBS.test(b.text) && !MECHANIC.test(b.text) && !levelSaid(b.text);
const said = (s) => s.body.filter((b) => !crumb(b));

/** The level a section gives itself, and its body without the line that says so. */
function ownLevel(s) {
  const body = said(s);
  if (s.said) return { level: s.said, body: levelLine(body[0]?.text || '') ? body.slice(1) : body };
  for (const [i, b] of body.slice(0, 2).entries()) {
    if (b.t !== 'p') continue;
    // "3rd-level feature. Your hand is stone."
    const opens = b.lead ? levelLine(b.lead) && { level: levelLine(b.lead), rest: b.rest } : levelOpens(b.text);
    if (opens) return { level: opens.level, body: [...body.slice(0, i), { t: 'p', text: opens.rest }, ...body.slice(i + 1)] };
    const [first, ...rest] = b.lead ? [''] : b.text.split('\n');
    const level = levelLine(first);
    if (level) return { level, body: [...body.slice(0, i), ...(rest.length ? [{ ...b, text: rest.join('\n').trim() }] : []), ...body.slice(i + 1)] };
  }
  const prose = body.find((b) => b.t === 'p');
  return { level: prose ? levelSaid(prose.lead ? prose.rest : prose.text) : null, body };
}

/* ------------------------------------------------------------------ */
/* what a hero picks one of                                            */
/* ------------------------------------------------------------------ */

const SOME = '(?:one|two|three|four|five|\\d)';
const THESE = '(?:option|choice|style|benefit|path|form|effect|feature|power|boon|gift|legac(?:y|ie)|lineage|ancestr(?:y|ie)|trait|technique|discipline)s?';
const OFFER = new RegExp([`\\b${SOME} (?:[\\w'-]+ ){0,3}?(?:of|from|among|between) the following\\b[^:]*`, '\\b(?:choose|pick|select|adopt)\\b[^:]*\\b(?:(?:of|from|among|between) the following|the following [\\w\'-]+s|that follow)\\b[^:]*',
  `\\b(?:choose|pick|select|adopt)\\b[^:]*\\b(?:below|(?:listed|given|described|shown|presented|found) below\\b[^:]*)`, `\\b${SOME} of these(?: ${THESE})?(?: of your choice)?`,
  `\\b(?:choose|pick|select) ${SOME}(?: ${THESE})?`].map((x) => `${x}[:.]?$`).join('|'), 'i');
const ELSEWHERE = /\bat the end of\b|\blater in\b|\bchapter\b|\bappendix\b|\bpage \d|\btable\b/i;
/** "The oils are listed below.", "from those below:" */
const BELOW = /\b(?:(?:listed|given|described|shown|presented|found|detailed|explained|printed|named) below|(?:those|these|options?|list|ones) below|are below|see below)[:.]?$/i;
const PICKED = new RegExp(`\\bof your choice\\b|\\b(?:choose|pick|select|adopt) (?:${SOME}|an?|any|your|from|among|between|which)\\b`, 'i');
const LEARNT = /\b(?:learn|know|master)\b/i;
/** "two oils": how many a hero gets. A distance or a time is none of it. */
const HOW_MANY = /\b(one|two|three|four|five|six|[1-9])\s+(?!(?:feet|foot|miles?|hours?|minutes?|rounds?|days?|levels?|more|times?|of)\b)[\p{L}'-]+/iu;
const COUNT = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6 };
/** "two hexes of your choice", "choose a stance": the thing that is picked. */
const PICKS = [new RegExp(`\\b(?:${SOME}|an?|another) (?:[\\p{L}'-]+ ){0,2}?([\\p{L}'-]+) of your choice\\b`, 'iu'), new RegExp(`\\b(?:choose|pick|select|adopt) (?:${SOME}|an?|your)(?: of (?:these|those|the))? (?:[\\p{L}'-]+ )?([\\p{L}'-]+)[.:]?$`, 'iu')];
const oneOf = (w) => w.toLowerCase().replace(/ies$/, 'y').replace(/(?<=x|ch|sh|ss)es$/, '').replace(/s$/, '');

/** The last sentences of a text. "When you choose this order, you gain the gifts described below" picks nothing, so its first half is left out. */
const lastOf = (text) => text.replace(/\s+/g, ' ').trim().split(/(?<=[.!?])\s+/).slice(-3).map((s) => s.slice(-300).replace(/\b(?:when|whenever|once|if|after) you (?:choose|pick|select|adopt)\b[^,]*,\s*/i, ''));

/** How many titles have to stand below a text for them to be what it lets a hero choose from, or 0. */
function offers(text) {
  const last = plain(text).split(/\n{2,}/).slice(-2);
  for (const [i, p] of last.entries()) {
    if (/^\u2022|\|/m.test(p) || ELSEWHERE.test(last.slice(i).join(' ')) || (last[i + 1] || '').length > 200 || /^\u2022|\|/m.test(last[i + 1] || '')) continue;
    // "You can't take one more than once" may come after it.
    const ends = lastOf(p);
    if (ends.some((s) => OFFER.test(s) && /\b(?:following|follow|below)\b/i.test(s))) return 1;
    // After a bare "you must choose one." one title is no choice: it is the next feature.
    if (ends.some((s) => OFFER.test(s) || (PICKED.test(s) && ((/:$/.test(s) && !/\b(?:the following|these)\b/i.test(s)) || BELOW.test(s))))) return 2;
    if (!ends.some((s) => BELOW.test(s))) continue;
    const near = ends.join(' ');
    if (PICKED.test(near) || LEARNT.test(near)) return 2;
    // "You gain two gifts, described below" over two titles gives both.
    const n = HOW_MANY.exec(near)?.[1].toLowerCase();
    if (n) return (COUNT[n] || Number(n)) + 1;
  }
  return 0;
}

/**
 * How many of the titles right below a text are what it sends a hero to choose from: all of them after "Choose one of
 * the following options.", and after "two hexes of your choice." those that are called a hex, or after "pick a bent: Tin or
 * Wire." those that it names. One that names things of another kind has none.
 */
export function optionsBelow(text, names) {
  const least = offers(text);
  if (least) return names.length >= least ? names.length : 0;
  const ends = lastOf(plain(text));
  for (const thing of ends.flatMap((s) => PICKS.map((re) => re.exec(s)?.[1]).filter(Boolean)).map(oneOf)) {
    // "Hex of Rust" and "Cold Stance", and not "Order Spells".
    const is = (name) => { const w = name.split(' ').map(oneOf); return w.at(-1) === thing || (w[0] === thing && (w.length === 1 || /^(?:of|the)$/.test(w[1]))); };
    const n = names.findIndex((name) => !is(name));
    const run = n < 0 ? names.length : n;
    if (run > 1) return run;
  }
  const near = ends.join(' ').toLowerCase();
  const told = names.findIndex((name) => !new RegExp(`(?<![\\p{L}\\p{N}])${name.toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?![\\p{L}\\p{N}])`, 'u').test(near));
  const those = told < 0 ? names.length : told;
  return those > 1 && PICKED.test(near) && names.slice(0, those).some((name) => near.includes(` or ${name.toLowerCase()}`)) ? those : 0;
}

/**
 * Titles of one height give no sign that some are only what a feature lets a
 * hero choose from. After "choose one of the following" those below go into that
 * feature, up to one that says a level of its own or that `ends` knows. A rule
 * that counts for every hero by mistake is worse than one long feature.
 * Gives { list, kept: [{ name, under: [names] }] }.
 */
export function choicesInOne(sections, { flat = false, ends = () => false } = {}) {
  const list = [];
  const kept = [];
  // "At 5th level, ..." opens a feature. In a later sentence it tells how a thing to choose grows.
  const opening = (t) => String(t || '').split(/(?<=[.!?])\s/)[0].slice(0, 90);
  for (let i = 0; i < sections.length; i += 1) {
    const s = sections[i];
    list.push(s);
    if (!s.name || s.group || !(flat || s.level >= 7) || s.body.some((b) => b.lead || b.t === 'table')) continue;
    const closes = (x) => x.level < s.level || (x.level === s.level && (x.said || x.group || SECTION.test(x.name) || ends(x.name)
      || ownLevel({ ...x, body: x.body.slice(0, 1).map((b) => ({ ...b, text: opening(b.text), rest: opening(b.rest) })) }).level));
    let end = i + 1;
    // With titles of a lower height below it, it has its own already.
    if (sections[end]?.level > s.level) continue;
    while (end < sections.length && !closes(sections[end])) end += 1;
    const some = optionsBelow(s.body.map(wordsOf).join('\n\n'), sections.slice(i + 1, end).map((x) => x.name));
    if (!some) continue;
    end = i + 1 + some;
    const below = sections.slice(i + 1, end);
    const own = ownLevel(s);
    list[list.length - 1] = { ...s, said: own.level, body: [...own.body, ...below.flatMap(asLead)] };
    kept.push({ name: s.name, under: below.map((x) => x.name) });
    i = end - 1;
  }
  return { list, kept };
}
/** A section as a part of the one above it. */
function asLead({ name, body }) {
  const [first, ...rest] = body;
  return first?.t === 'p' && !first.lead ? [{ t: 'p', lead: name, rest: first.text, text: `${name}. ${first.text}` }, ...rest] : [{ t: 'h', level: 7, text: name }, ...body];
}
/** What the review says of them, where nothing told how far the choice goes. */
export const choiceWords = ({ name, under }) => `"${name}" lets a hero choose, so what the page has below it is kept inside it and is given to nobody by itself: ${inWords(under)}. `
  + `The page does not say where the choices end. If ${under.length > 1 ? 'one of these' : 'this'} is a part of its own, take it out and add it.`;

/* ------------------------------------------------------------------ */
/* monsters, items, spells                                             */
/* ------------------------------------------------------------------ */

const RARITY = '(?:common|uncommon|rare|very rare|legendary|artifact|unique|rarity varies|varies)';
const ITEM = new RegExp(`^(?:wondrous item|weapon|armou?r|ring|potion|rod|staff|wand|scroll|shield|ammunition|instrument|adventuring gear|tattoo)\\b[^.]{0,60}\\b${RARITY}\\b|^${RARITY}\\s+(?:wondrous item|weapon|armou?r|ring|potion|rod|staff|wand|scroll)`, 'i');
const SCHOOL = '(?:abjuration|conjuration|divination|enchantment|evocation|illusion|necromancy|transmutation)';
const SPELL = new RegExp(`^(?:\\d(?:st|nd|rd|th)[- ]level ${SCHOOL}|${SCHOOL} cantrip|level \\d ${SCHOOL}|\\d(?:st|nd|rd|th)[- ]level (?:spell )?\\(?${SCHOOL})`, 'i');
const CREATURE = /^(?:tiny|small|medium|large|huge|gargantuan)\b(?: or \w+)? [\w' -]+(?:\([^)]*\))?,/i;
const STAT_PART = /^(?:traits|actions|bonus actions|reactions|legendary actions|lair actions|mythic actions|regional effects)$/i;

/** What kind of thing one section is by the line under its name. */
function contentKind(s) {
  const near = said(s).slice(0, 4).map((b) => b.text || '').join('\n');
  const lines = near.split('\n').map((l) => l.trim());
  if (lines.slice(0, 3).some((l) => SPELL.test(l)) && /casting time/i.test(said(s).map(wordsOf).join('\n'))) return 'spell';
  if (lines.slice(0, 3).some((l) => ITEM.test(l))) return 'magic-item';
  if (lines.slice(0, 2).some((l) => CREATURE.test(l)) && /armou?r class|\bAC\b/i.test(said(s).map(wordsOf).join('\n'))) return 'monster';
  return null;
}

/** Lines as parse-content.js wants them: a label and its value on one, a trait as "Name. Text". */
function linesOf(body, monster) {
  const out = [];
  let traits = !monster;
  for (const b of body) {
    if (b.t === 'h') { out.push(b.text); traits = true; continue; }
    if (b.t === 'table') { for (const r of b.rows) out.push(r.join(' ')); continue; }
    const label = b.lead && (b.dl || /^(?:armou?r class|ac|hit points|hp|speed|skills|senses|languages|challenge|cr|proficiency bonus|saving throws|gear|initiative|(?:damage|condition) \w+|casting time|range|components?|duration|classes)\b/i.test(b.lead));
    if (b.lead && !label && !traits) { out.push('Traits'); traits = true; }
    out.push(b.lead ? `${b.lead}${label ? '' : '.'} ${b.rest}` : b.text);
  }
  return out.join('\n').replace(/Armour Class/g, 'Armor Class').replace(/^Casting Time (?!:)/gm, 'Casting Time: ')
    .replace(new RegExp(`^Level (\\d) (${SCHOOL})`, 'gim'), '$1th-level $2').replace(/^\u2022 /gm, '');
}

function content(kind, name, body, meta) {
  const text = `${name}\n${linesOf(body, kind === 'monster')}`;
  const got = parseContent(kind, text, { name, source: meta.filename ? { document: meta.filename } : null });
  if (kind === 'spell' && got.record) {
    const list = /^classes:?\s*(.+)$/im.exec(text)?.[1] || /\(([^)]*)\)/.exec(text.split('\n')[1] || '')?.[1] || '';
    const classes = CLASS_NAMES.filter((c) => new RegExp(c, 'i').test(list)).map((c) => c[0].toUpperCase() + c.slice(1));
    if (classes.length) got.record.classes = classes;
  }
  return got.record ? { kind, name, record: got.record, missing: got.missing, ok: got.ok } : null;
}

/* ------------------------------------------------------------------ */
/* a subclass                                                          */
/* ------------------------------------------------------------------ */

const FAMILY = Object.values(ONE_OF).map((x) => x.family.source).join('|');
const CLASS_LINE = new RegExp(`\\b(?:${CLASS_NAMES.join('|')}|${Object.values(ONE_OF).map((x) => x.abroad.source).join('|')})\\b[^.\\n]{0,24}\\b${KIND_WORDS}\\b|${FAMILY}|\\bsub-?class\\b`, 'i');
const SHAPE = Object.values(ONE_OF).map((x) => x.title).filter(Boolean);

/** How much a heading looks like the name of a subclass. */
function titleScore(s) {
  const t = plain(s.raw || s.name);
  if (SECTION.test(t) || LORE.test(t) || JUNK.test(t)) return 0;
  let n = 0;
  if (SHAPE.some((re) => re.test(cleanTitle(t).name))) n += 3;
  if (new RegExp(`^(?:${CLASS_NAMES.join('|')})\\s*[:\\u2013\\u2014-]\\s*\\S`, 'i').test(t) || new RegExp(`(?:${FAMILY}|sub-?class|archetype)\\s*[:\\u2013\\u2014-]\\s*\\S`, 'i').test(t)) n += 4;
  if (CLASS_LINE.test(t)) n += 2;
  const under = said(s).slice(0, 2).map((b) => b.text || '').filter((x) => x.length < 90 && !levelLine(x)).join('\n');
  if (CLASS_LINE.test(under)) n += 3;
  return n;
}

const SITE = /\s*(?:[|\u2013\u2014\u00b7-]|\s-)\s*(?:the homebrewery|homebrewery|gm ?binder|d&d wiki|dungeons? (?:&|and) dragons wiki|dandwiki|google docs|notion|reddit|r\/\w+|.*\bwiki\b.*|.*fandom.*|.*\.(?:com|net|org).*|world ?anvil)\s*$/i;
/** "Monk: Way of the Ember (5e Subclass)" -> { name: 'Way of the Ember' }. */
export function cleanTitle(text) {
  let t = plain(text).replace(/\s+/g, ' ').replace(SITE, '').trim();
  t = t.replace(/\s*[([][^)\]]*(?:5e|2014|2024|sub-?class|archetype|homebrew|variant|v\d|version|unearthed|\bclass)[^)\]]*[)\]]\s*/gi, ' ').trim();
  t = t.replace(new RegExp(`\\s*[([][^)\\]]*\\b(?:${CLASS_NAMES.join('|')}|${KIND_WORDS})\\b[^)\\]]*[)\\]]$`, 'i'), '');
  t = t.replace(new RegExp(`\\s*(?:[(]|[-\\u2013\\u2014,|]\\s+)(?:${CLASS_NAMES.join('|')})\\)?$`, 'i'), '').replace(/^(?:background|feat|species|race|spell|monster|magic item)\s*:\s*/i, '');
  t = t.replace(/\s+v?\d+\.\d+(?:\.\d+)?$/i, '');
  const word = `(?:new |homebrew |a |5e )*(?:${CLASS_NAMES.join('|')})?\\s*(?:${FAMILY}|sub-?class|archetype|domain|circle|college|oath|patron|tradition|path)?`;
  const cut = new RegExp(`^${word}\\s*[:\\u2013\\u2014]\\s*(\\S.+)$|^(?:${CLASS_NAMES.join('|')}|${FAMILY}|sub-?class)\\s+-\\s+(\\S.+)$`, 'i').exec(t);
  if (cut) t = cut[1] || cut[2];
  const tail = new RegExp(`^(.{3,}?)\\s*(?:[,:\\u2013\\u2014-])\\s*(?:an? |new |homebrew )*(?:${CLASS_NAMES.join('|')})?\\s*(?:${KIND_WORDS}|${FAMILY})(?:\\s+for\\s.*)?$`, 'i').exec(t);
  if (tail) [, t] = tail;
  return { name: t.trim() };
}
const DULL = /^(?:untitled.*|document\d*|my (?:document|homebrew|brew).*|homebrew(?: (?:sub)?class(?:es)?)?|new page|page \d+|home|index|main page|subclass(?:es)?|the homebrewery.*)$/i;

/** "3rd | Ember Fist, Banked Coals": the level of each feature that a table names. */
function tableLevels(sections) {
  const out = new Map();
  for (const b of sections.flatMap((s) => s.body)) {
    if (b.t !== 'table') continue;
    const [head, ...rows] = b.rows;
    const lvl = head.findIndex((h) => new RegExp(WORD, 'i').test(h));
    const feat = head.findIndex((h) => /feature|merkmal|aptitude|rasgo|privileg|abilit/i.test(h));
    if (lvl < 0 || feat < 0) continue;
    for (const r of rows) {
      const level = inRange(/\d+/.exec(r[lvl] || '')?.[0]);
      if (!level) continue;
      for (const name of (r[feat] || '').split(/,(?![^(]*\))|;|\n/)) {
        const key = same(name);
        if (key && !IMPROVES.test(name.trim()) && !out.has(key)) out.set(key, level);
      }
    }
  }
  return out;
}

const lowest = (table) => Math.min(...Object.keys(table.byLevel).map(Number));

function spellTable(sections) {
  for (const s of sections) {
    for (const b of s.body) {
      if (b.t !== 'table') continue;
      const [head, ...rows] = b.rows;
      const lvl = head.findIndex((h) => new RegExp(WORD, 'i').test(h));
      const col = head.findIndex((h, i) => i !== lvl && /spell|zauber|sort|hechizo|conjuro|incantesim|magia/i.test(h));
      if (lvl < 0 || col < 0 || /slot|known|cantrip/i.test(head[col])) continue;
      const byLevel = {};
      for (const r of rows) {
        const n = inRange(/\d+/.exec(r[lvl] || '')?.[0]);
        const list = (r[col] || '').split(/\s*[,;]\s*/).map((x) => x.replace(/\*/g, '').trim()).filter(Boolean);
        if (n && list.length) byLevel[n] = list;
      }
      if (Object.keys(byLevel).length) return { table: { byLevel, source: 'table', ...(s.name ? { heading: s.name } : {}) }, section: s };
    }
  }
  return null;
}

const COST = /\b(?:expend(?:ing)?|spend(?:ing)?)\s+(\d+|one|two|three|four|five)\s+([A-Za-z ]{2,24}?)\s*(points?|dice|die|uses?)\b/i;
const NUMBER = { one: 1, two: 2, three: 3, four: 4, five: 5 };

/** A feature as the rest of the app knows it. `_guess` marks a level nobody wrote down. */
export function feature(name, body, level, guess = false) {
  const blocks = typeof body === 'string' ? [{ t: 'p', text: body }] : body;
  const text = typeof body === 'string' ? body.trim() : blocks.map(wordsOf).join('\n\n').replace(/\n\n(?=\u2022 )/g, '\n').trim();
  const cost = COST.exec(text);
  return {
    id: slug(name) || 'feature',
    level,
    name,
    text,
    html: '',
    terms: blocks.filter((b) => b.lead).map((b) => ({ name: b.lead, text: b.rest })),
    costs: cost ? [{ raw: cost[0], amount: NUMBER[cost[1].toLowerCase()] ?? Number(cost[1]), variable: false,
      resource: `${cost[2]} ${/point/i.test(cost[3]) ? 'Points' : ''}`.trim().replace(/\b\w/g, (c) => c.toUpperCase()) }] : [],
    effects: [],
    mappingStatus: 'unmapped',
    ...(guess ? { _guess: true } : {}),
  };
}

/** The features under a title. `start` is the level of those before the first that says one. */
export function featuresOf(list, { cls, ruleset, start = firstLevel(cls, ruleset) }) {
  const levels = tableLevels(list);
  const lede = [];
  let over = null;
  const rows = list.map((s, i) => {
    if (s.group || (over && s.level <= over.level)) over = s.group ? s : null;
    const own = ownLevel(s);
    const spells = /spell|zauber|sort|hechizo|incantesim/i.test(s.name) ? spellTable([s]) : null;
    const known = levels.get(same(s.name)) || (spells && lowest(spells.table)) || null;
    // Everything deeper, up to the next heading of this height.
    let end = i + 1;
    while (end < list.length && list[end].level > s.level) end += 1;
    return { s, i, end, body: own.body, group: over?.group || null, level: s.group ? null : s.said || known || own.level || over?.group || null, sure: !s.group && Boolean(s.said || known || over || levelLine(said(s)[0]?.text || '')) };
  });

  // Bold names with levels of their own, where the heading above has none: "**Ember Fist.** At 3rd level ..."
  const leads = (r) => {
    const from = r.body.map((b, at) => ({ b, at })).filter(({ b }) => b.lead && (!b.item || nameAndLevel(b.lead).level || levelSaid(b.rest.slice(0, 160))));
    const own = r.s.said || levels.has(same(r.s.name));
    const got = from.map(({ b, at }) => {
      const { name, level } = nameAndLevel(b.lead);
      return { at, name, b, level: level || levels.get(same(name)) || levelSaid(b.rest.slice(0, 160)) || levelLine(b.rest.split('\n')[0]) || levelOpens(b.rest)?.level };
    });
    // Under a feature with a level only what names one of its own is another feature.
    if (own) {
      const more = got.filter((x) => nameAndLevel(x.b.lead).level);
      return more.length ? more : null;
    }
    if (r.s.group) return got.length ? got.map((x) => ({ ...x, level: x.level || r.s.group })) : null;
    const with_ = got.filter((x) => x.level).length;
    return with_ >= 2 || (with_ && got.length === 1 && (SECTION.test(r.s.name) || r.i === 0)) ? got : null;
  };

  const out = [];
  const taken = new Set();
  let last = null;
  const add = (name, body, level) => {
    const f = feature(name, body, level || last || start, !level);
    if (level) last = level;
    if (!out.some((x) => x.id === f.id && x.level === f.level && x.text === f.text)) out.push(f);
  };
  const anyLevel = rows.some((r) => r.level && r.i > 0);
  for (const r of rows) {
    if (taken.has(r.i)) continue;
    const inside = rows.slice(r.i + 1, r.end);
    const kids = inside.filter((x) => x.level && x.level !== r.level);
    const run = leads(r);
    if (run) {
      if (r.s.said) add(r.s.name, r.body.slice(0, run[0].at), r.level);
      else lede.push(...r.body.slice(0, run[0].at));
      run.forEach((x, k) => {
        const end = run[k + 1]?.at ?? r.body.length;
        add(x.name, [{ t: 'p', text: x.b.rest }, ...r.body.slice(x.at + 1, end)], x.level);
      });
      continue;
    }
    if (r.i === 0) { lede.push(...r.body); continue; }        // the title itself
    const empty = !r.body.length || r.body.every((b) => b.t === 'table' && levels.size && !/spell/i.test(r.s.name));
    if (NOTES.test(r.s.name)) { inside.forEach((x) => taken.add(x.i)); continue; }
    if (empty && !inside.length && !r.sure) continue;
    const mechanics = MECHANIC.test(r.body.map(wordsOf).join('\n'));
    // A heading over the features, and the pages of story before them.
    const above = !r.sure && inside.length && (kids.length || SECTION.test(r.s.name) || (empty && !r.level));
    if (r.s.group || above || SECTION.test(r.s.name) || (LORE.test(r.s.name) && !r.sure)
      || (anyLevel && !r.level && !out.length && !mechanics && !/spell/i.test(r.s.name))) {
      lede.push(...r.body.filter((b) => b.t === 'p'));
      continue;
    }
    // Headings below a feature are parts of it, unless they have a level of their own.
    const body = [...r.body];
    for (const x of inside) {
      if (kids.some((k) => k.i === x.i || (x.i > k.i && x.i < k.end))) continue;
      taken.add(x.i);
      body.push(...asLead({ name: x.s.name, body: x.body }));
    }
    add(r.s.name, body, r.level);
  }
  // A table is the last word on a feature the text puts elsewhere.
  return { features: out.map((f, i) => ({ f, i })).sort((a, b) => a.f.level - b.f.level || a.i - b.i).map((x) => x.f), lede };
}

function rollTables(list) {
  const out = [];
  for (const s of list) {
    for (const b of s.body) {
      if (b.t !== 'table') continue;
      const rows = b.rows.filter((r) => /^\d+$/.test(r[0]));
      const entries = sequentialEntries(rows.map((r) => ({ n: r[0], text: r.slice(1).join(' ').trim() })));
      if (entries) out.push({ name: s.name || `d${entries.length} table`, die: `d${entries.length}`, entries });
    }
  }
  return out;
}

/** One title and what stands under it, as a record for the review. */
function subclass(list, meta, wide = '') {
  const [top] = list;
  const all = list.map((s) => [s.raw || '', ...s.body.map((b) => plain(wordsOf(b)))].join('\n')).join('\n');
  const words = said(top).filter((b) => b.t === 'p').map((b) => b.text);
  const names = [top.raw, ...(meta.titles || [])].filter(Boolean);
  const name = names.map((t) => cleanTitle(t).name).find((t) => t && !DULL.test(t)) || fileName(meta.filename) || 'Untitled homebrew';
  // "Class | Warlock": what a page says of itself in a small table at its top.
  const facts = top.body.filter((b) => b.t === 'table').flatMap((b) => b.rows.filter((r) => r.length === 2).map((r) => r.join(': '))).slice(0, 8);
  // "Otherworldly Patron" may look like a heading of its own, with nothing below it.
  facts.push(...list.slice(1, 3).filter((s) => !s.body.length && s.raw && CLASS_LINE.test(s.raw)).map((s) => s.raw));
  const head = [...names, ...facts, ...words.filter((w) => w.length < 160).slice(0, 4), ...words.slice(0, 2).map((w) => w.slice(0, 300)), wide.slice(0, 600)].join('\n');
  const read = findClass({ title: plain(top.raw || names[0] || ''), head, all, file: meta.filename || '' });
  const mine = !read.sure && ownClassIn(head);
  const got = mine ? { class: mine.id, sure: true } : read;
  const ruleset = findEdition(`${head}\n${all}`);
  const { features, lede } = featuresOf(list, { cls: got.class, ruleset });
  const spells = spellTable(list);
  if (spells) {
    const host = features.find((f) => f.name === spells.section.name);
    if (host?._guess) { host.level = lowest(spells.table); delete host._guess; }
  }
  const quote = lede.find((b) => b.quote)?.text || '';
  return {
    id: idFor(name),
    name,
    kind: 'subclass',
    class: got.class,
    ruleset,
    accent: null,
    flavor: { eyebrow: words.find((w) => w.length < 90 && CLASS_LINE.test(w)) || '', subtitle: '', quote,
      lede: lede.filter((b) => b.t === 'p' && b.text !== quote && b.text.length > 18 && !(b.text.length < 90 && CLASS_LINE.test(b.text))).map((b) => b.text).slice(0, 3) },
    features,
    spellTable: spells?.table || null,
    rollTables: rollTables(list),
    designNotes: [],
    sourceFile: meta.filename || null,
    adapter: meta.adapter || null,
    ingestedAt: new Date().toISOString(),
    mapped: false,
    _classSure: got.sure,
    ...(got.other && !got.class ? { _otherClass: got.other } : {}),
    ...(got.named ? { _named: got.named } : {}),
  };
}

const fileName = (f) => plain(String(f || '').replace(/^.*[\\/]/, '').replace(/\.\w{1,8}$/, '').replace(/[_-]+/g, ' ')).replace(/^\w/, (c) => c.toUpperCase());

/* ------------------------------------------------------------------ */
/* the whole page                                                      */
/* ------------------------------------------------------------------ */

/** What a page is that is no subclass, by the names of its parts. */
function otherKind(list, titles) {
  const leads = list.flatMap((s) => s.body.filter((b) => b.lead).map((b) => b.lead));
  const names = [...list.map((s) => s.name), ...leads].map((n) => n.toLowerCase().replace(/[.:]$/, ''));
  const has = (re) => names.some((n) => re.test(n));
  const text = list.flatMap((s) => s.body.map((b) => plain(wordsOf(b)))).join('\n');
  const head = `${titles.join('\n')}\n${list[0]?.name}\n${text.slice(0, 400)}`;
  if (new RegExp(CLASS_LINE.source, 'i').test(head) && !/\bhit (?:dice|die)\b/i.test(text)) return null;
  // The two facts every class has, each on a line of its own.
  if (/^\W*hit (?:point )?(?:dice|die)\W*[:.|]/im.test(text) && /^\W*saving throws?(?: proficienc\w+)?\W*[:.|]/im.test(text)) return 'class';
  if (/\bhit (?:dice|die)\s*:|\bhit points at 1st level\b|hit point die/i.test(text) && (has(/^(hit points|proficiencies|equipment|class features|hit dice)/) || /saving throws/i.test(text))) return 'class';
  const race = [/^ability score (increase|improvement)s?$/, /^age$/, /^size$/, /^speed$/, /^languages?$/, /^creature type$/, /^alignment$/, /^darkvision$/].filter(has).length;
  if (race >= 2 || (race && /\b(?:species|race|ancestry|lineage)\b/i.test(head))) return 'species';
  const facts = [/^skill proficienc/, /^tool proficienc/, /^equipment$/, /^languages?$/, /^ability scores?$/, /^feat$/, /^feature\b/].filter(has).length;
  if (/skill proficienc/i.test(text) && (/\bbackground\b/i.test(head) || facts >= 3 || has(/^feature\b|^suggested characteristics|^equipment$|^tool proficienc/))) return 'background';
  if (/\b(?:origin|general|epic boon|fighting style|homebrew|new)?\s*feat\b/i.test(head) && !/\bfeature\b/i.test(head.slice(0, 200))
    && (/^prerequisites?\b/im.test(text) || /\bfeat\b/i.test(titles.join(' ')) || /^\W*(?:\w+ )?feat\b/im.test(text))) return 'feat';
  // As in the books of 2014, which never say the word.
  if (/\bgain(?:ing)? the following benefits\b/i.test(text) && (/^\W*prerequisites?\b/im.test(text) || /\bscore by 1, to a maximum of 20\b/i.test(text))
    && !list.some((s) => s.said || s.group || ownLevel(s).level)) return 'feat';
  return null;
}

/**
 * The subclasses that stand on the page of their class, under titles of their own with their features below them,
 * and the page without them: { subs, left }. What is for no other class is for this one.
 */
function subclassesIn(rest, blocks, first, name, meta) {
  const subs = [];
  const away = new Set();
  rest.forEach((s, i) => {
    if (!i || s === first || !s.name || s.said || s.at === undefined || away.has(s.at) || titleScore(s) < 3) return;
    const next = rest.findIndex((x, k) => k > i && x.level <= s.level);
    const part = rest.slice(i, next < 0 ? undefined : next);
    if (part.some((x) => /\bhit (?:point )?(?:dice|die)\b/i.test(`${x.name} ${x.body.map(wordsOf).join(' ')}`))) return;
    const brew = subclass(part, { ...meta, titles: [] });
    if (brew.features.length < 2 || !brew.features.some((f) => !f._guess)) return;
    if (!brew._classSure) { Object.assign(brew, { class: null, _otherClass: name }); delete brew._named; }
    subs.push({ kind: 'subclass', brew: { ...brew, _part: { blocks: part.flatMap(back), meta } } });
    let end = s.at + 1;
    while (end < blocks.length && !(blocks[end].t === 'h' && blocks[end].level <= s.level)) end += 1;
    for (let k = s.at; k < end; k += 1) away.add(k);
  });
  return { subs, left: blocks.filter((_, k) => !away.has(k)) };
}

/** Why nothing came of it, in one or two sentences. */
export function whyNothing(blocks, meta) {
  const words = blocks.map((b) => plain(wordsOf(b))).join(' ').split(/\s+/).filter(Boolean).length;
  const heads = blocks.filter((b) => b.t === 'h').length;
  if (!words) return meta.empty || 'There are no words in it. A page that is built by its own site when you open it, or a picture of a page, cannot be read this way.';
  const short = blocks.filter((b) => b.t === 'p').filter((b) => b.text.length < 60).length;
  const read = `${words} ${words === 1 ? 'word' : 'words'} and ${heads || 'no'} ${heads === 1 ? 'heading' : 'headings'} were read`;
  if (blocks.length > 4 && short / blocks.length > 0.8) return `${read}. It looks like a list of names or links, and not like the rules themselves.`;
  const levels = levelsIn(blocks);
  if (levels.length) return `${read}. Level ${levels.join(', ')} ${levels.length === 1 ? 'is' : 'are'} named, but nothing reads as a feature with its name and its text.`;
  return `${read}. No feature in them says at what level a hero gets it, and nothing names a class, a monster, an item or a spell.`;
}

/**
 * @param {object[]} blocks  from blocks.js
 * @param {object} meta      { filename, titles: [what the page calls itself], adapter, as: a kind to read it as }
 */
export function understand(blocks, meta = {}) {
  const list = withoutJunk(sectionsOf(blocks));
  const results = [];
  const titles = (meta.titles || []).filter(Boolean);
  const every = sectionsOf(blocks);

  // Monsters, items and spells first, wherever they stand.
  const used = new Set();
  if (!meta.as || ['monster', 'magic-item', 'spell'].includes(meta.as)) {
    list.forEach((s, i) => {
      if (used.has(i) || !(s.name || meta.as)) return;
      let kind = meta.as || contentKind(s);
      let { body } = s;
      let end = i + 1;
      // A title over the only thing on the page, and that thing's name below it.
      if (!kind) return;
      if (meta.as) end = list.length;
      else while (end < list.length && !contentKind(list[end]) && (list[end].level > s.level || (kind === 'monster' && STAT_PART.test(list[end].name)))) end += 1;
      body = [...said(s), ...list.slice(i + 1, end).flatMap((x) => [{ t: 'h', text: x.name }, ...said(x)])];
      const name = nameAndLevel(s.raw || s.name || titles[0] || '').name || fileName(meta.filename);
      const got = content(kind, cleanTitle(name).name || name, body, meta);
      if (!got) return;
      for (let k = i; k < end; k += 1) used.add(k);
      results.push({ ...got, _part: { blocks: [{ t: 'h', level: 1, text: name }, ...body], meta } });
    });
  }
  const rest = list.filter((_, i) => !used.has(i));
  if (meta.as && meta.as !== 'subclass') return results;

  const text = rest.map((s) => `${s.raw || ''}\n${s.body.map((b) => plain(wordsOf(b))).join('\n')}`).join('\n');
  const other = meta.as ? null : otherKind(rest, titles);
  if (other) {
    const first = rest.find((s) => s.name && !SECTION.test(s.name) && !DULL.test(s.name));
    const name = cleanTitle(first?.raw || titles[0] || '').name || fileName(meta.filename);
    const { subs, left } = other === 'class' ? subclassesIn(rest, blocks, first, name, meta) : { subs: [], left: blocks };
    results.push({ kind: other, name, _part: { blocks: left, meta }, ...(subs.length ? { _subs: subs.length } : {}) }, ...subs);
    return results;
  }

  // Titles of subclasses: several at one height are several subclasses.
  const scored = rest.map((s, i) => ({ s, i, score: s.name ? titleScore(s) : 0 })).filter((x) => x.score >= 3);
  let parts = [];
  if (scored.length > 1) {
    const height = Math.min(...scored.map((x) => x.s.level));
    const heads = scored.filter((x) => x.s.level === height || !scored.some((y) => y.i < x.i && y.s.level < x.s.level && !rest.slice(y.i + 1, x.i).some((z) => z.level <= y.s.level)));
    parts = heads.map((x, k) => rest.slice(x.i, heads[k + 1]?.i ?? rest.length)).filter((p) => p.length > 1 || p[0].body.some((b) => b.lead));
  }
  const good = parts.map((p) => subclass(p, { ...meta, titles: [] }, text.slice(0, 200))).filter((b) => b.features.length);
  if (good.length > 1) {
    const left = leftOver(rest, every, good, meta);
    good.forEach((brew, k) => results.push({ kind: 'subclass', brew: { ...brew, ...(k ? {} : { _left: left }), _part: { blocks: parts[k].flatMap(back), meta } } }));
    return results;
  }

  // One subclass: the best title before the features, or the first heading there is.
  const best = scored.sort((a, b) => b.score - a.score || a.i - b.i)[0]?.i;
  const from = best ?? rest.findIndex((s) => s.name);
  if (from < 0 && !rest[0]?.body.length) return results;
  let part = rest.slice(Math.max(0, from));
  // The first heading is a feature already when it has a level and the page has a name of its own.
  if (best === undefined && part[0] && (ownLevel(part[0]).level || part.length === 1) && titles.length + (meta.filename ? 1 : 0)) {
    part = [{ level: -1, name: '', body: rest[0].name ? [] : rest[0].body, raw: '' }, ...rest.slice(rest[0].name ? 0 : 1)];
  }
  const before = rest.slice(0, Math.max(0, from)).flatMap((s) => [s.raw, ...s.body.map((b) => plain(wordsOf(b)))]).filter(Boolean).join('\n');
  const brew = subclass(part, meta, before);
  const levelled = brew.features.filter((f) => !f._guess);
  const signs = titleScore(part[0]) >= 3 || titles.some((t) => titleScore({ raw: t, name: t, body: [] }) >= 3) || CLASS_LINE.test(text.slice(0, 1200));
  const mechanics = brew.features.filter((f) => MECHANIC.test(f.text)).length;
  if (brew.features.length && (meta.as || (signs ? levelled.length || mechanics : levelled.length > 1 || (levelled.length && brew.class && mechanics)))) {
    results.push({ kind: 'subclass', brew: { ...brew, _left: leftOver(rest, every, [brew], meta), _part: { blocks, meta } } });
  } else if (!results.length && levelsIn(blocks).length > 1 && mechanicsIn(blocks) && signs) {
    // The levels are there and the names are not. Which text is which feature, a person says.
    results.push({ kind: 'subclass', brew: { ...brew, features: [], _left: leftOver(rest, every, [{ ...brew, features: [], flavor: {} }], meta), _part: { blocks, meta } } });
  }
  return results;
}

const mechanicsIn = (blocks) => blocks.some((b) => MECHANIC.test(plain(wordsOf(b))));
const levelsIn = (blocks) => [...new Set(blocks.flatMap((b) => plain(wordsOf(b)).split('\n')).map((l) => levelLine(l) || levelSaid(l) || levelOpens(l)?.level || headOf(l)?.level).filter(Boolean))].sort((a, b) => a - b);

/* ------------------------------------------------------------------ */
/* what came to nothing                                                */
/* ------------------------------------------------------------------ */

const letters = (s) => plain(s).toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');

/**
 * The parts of a page that are in no feature, no table and no introduction:
 * [{ name, level, text }]. A reader that drops something says so.
 */
function leftOver(list, every, brews, meta) {
  const kept = letters(brews.flatMap((b) => [b.name, b.flavor?.eyebrow, b.flavor?.quote, ...(b.flavor?.lede || []).filter((t) => !levelSaid(t)),
    ...b.features.flatMap((f) => [f.name, f.text]), ...Object.values(b.spellTable?.byLevel || {}).flat(), ...(b.rollTables || []).flatMap((t) => t.entries.map((e) => e.text))]).join('\n'));
  const names = new Set(brews.flatMap((b) => b.features.map((f) => same(f.name))));
  const isKept = (t) => { const l = letters(t); return !l || kept.includes(l); };
  const out = [];
  const add = (name, level, text) => { if (!out.some((x) => x.text === text)) out.push({ name, level: level || null, text }); };
  for (const s of every) {
    // Of the parts about the page only what sounds like a rule.
    const about = !list.some((x) => x.at === s.at && x.name === s.name);
    const body = s.body.filter((b) => {
      if (b.t === 'table') {
        const [head, ...rows] = b.rows;
        // "Class | Warlock" was read for the head of it.
        if (b.rows.every((r) => r.length === 2) && b.rows.some((r) => /^(?:sub)?class$/i.test(r[0]))) return false;
        // A table of levels has given its levels, one of spells its spells.
        if (rows.length && new RegExp(WORD, 'i').test(head.join(' ')) && rows.every((r) => r.slice(1).every((c) => c.split(/,(?![^(]*\))|;/).every((n) => names.has(same(n)) || IMPROVES.test(n.trim()) || !/[\p{L}]{3}/u.test(n) || isKept(n))))) return false;
        return !rows.every((r) => isKept(r.slice(1).join(' '))) && !isKept(wordsOf(b).replace(/\|/g, ' '));
      }
      const t = plain(b.text);
      if (isKept(t) || (b.lead && isKept(b.rest) && isKept(nameAndLevel(b.lead).name)) || levelLine(t) || (levelOpens(t) && isKept(levelOpens(t).rest))) return false;
      const rule = MECHANIC.test(t) || levelSaid(t);
      if (t.length < 90 && CLASS_LINE.test(t) && !rule) return false;
      return about || crumb(b) ? rule : t.length > 24 || rule;
    });
    const level = s.said || (body[0] && ownLevel({ ...s, body }).level);
    if (!body.length) {
      // A name with a level and nothing under it.
      const alone = !every.some((x) => x.at > s.at && x.level > s.level && !every.some((y) => y.at > s.at && y.at < x.at && y.level <= s.level));
      if (s.name && (s.said || (alone && !about && !s.body.length && !SECTION.test(s.name) && !CLASS_LINE.test(s.raw))) && !names.has(same(s.name)) && !isKept(cleanTitle(s.raw).name) && !s.group) add(s.name, s.said, '');
      continue;
    }
    const name = !s.name || SECTION.test(s.name) || brews.some((b) => same(b.name) === same(cleanTitle(s.raw || s.name).name)) ? '' : s.name;
    if (brews.every((b) => b.features.length)) add(name, level, body.map((b) => (b.t === 'table' || b.lead ? wordsOf(b) : b.text)).join('\n\n'));
    else for (const b of body) add(name, levelSaid(b.text || ''), b.t === 'table' || b.lead ? wordsOf(b) : b.text);
  }
  for (const t of meta.off || []) if (MECHANIC.test(t) && levelSaid(t) && !isKept(t)) add('', levelSaid(t), t);
  return out.sort((a, b) => (a.level ? 0 : 1) - (b.level ? 0 : 1)).slice(0, 60);
}

/**
 * Levels a text names as the level of a feature that no feature has:
 * [{ level, at: index of the feature it stands in, words }]. "At 17th level the
 * bonus rises" is not one.
 */
export function levelGaps(brew) {
  const have = new Set((brew.features || []).map((f) => f.level));
  const out = [];
  (brew.features || []).forEach((f, at) => {
    for (const line of plain(f.text || '').split('\n')) {
      const marks = [headOf(line)?.level, levelLine(line), levelOpens(line)?.level,
        ...[...digits(line).matchAll(/[([]\s*(?:at\s+)?(?:(\d{1,2})(?:st|nd|rd|th)[- ]level|level (\d{1,2}))\s*[)\]]|\b(\d{1,2})(?:st|nd|rd|th)[- ]level (?:[\p{L}' ]{0,40} )?feature\b/giu)].map((m) => inRange(m[1] || m[2] || m[3]))];
      const start = levelSaid(line.slice(0, 40));
      if (start && MECHANIC.test(line) && !/\b(?:increases?|rises?|grows?|becomes?|instead|again|extra|additional|improves?|more|range|d\d+)\b/i.test(line)) marks.push(start);
      for (const level of marks) if (level && !have.has(level) && !out.some((g) => g.level === level)) out.push({ level, at, words: line.slice(0, 120) });
    }
  });
  return out.sort((a, b) => a.level - b.level);
}

const back = (s) => [...(s.raw ? [{ t: 'h', level: Math.max(1, s.level), text: s.raw }] : []), ...s.body];
