/**
 * CROSSREFS - where a book speaks of another part of itself.
 *
 *   crossrefs(pages).find(text, page)
 *     [{ start, end, to: { page, part, title, table } }]
 *
 * `pages` are those of one adventure in the order of the book. Found are
 *
 *   by number   "area 14", "areas 5 and 7", "chapter 3", "Appendix B"
 *   by name     "the Mill Finds table", 'see "The Weir"', "the Eel Tunnels section",
 *               and a name of two words or more, written as the title is
 *
 * NOTHING OF IT IS SAVED. It is worked out from the pages as they are now, when
 * a text is drawn. So it is there for every adventure brought in before, a
 * renamed part is found by its new name, and what players are sent is untouched.
 *
 * Every chapter can have an area 5 and a "Random Encounters". The nearest one is
 * meant: beside this page first, then in its chapter, then in the book. Where two
 * are as near, there is no link: a wrong one is worse than none.
 */

import { partsOf } from './pages.js';

const WORDS = ['one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen', 'twenty'];
const ROMAN = { i: 1, v: 5, x: 10 };
const SMALL = new Set(['a', 'an', 'the', 'of', 'and', 'or', 'in', 'on', 'at', 'to', 'for', 'from', 'with', 'by']);
// Titles that are also words of the rules: they need "see" or "the ... section".
const RULES = new Set(['hit points', 'temporary hit points', 'armor class', 'ability checks', 'ability check', 'saving throws', 'saving throw', 'long rest', 'short rest', 'dungeon master',
  'player characters', 'player character', 'bonus action', 'bonus actions', 'legendary actions', 'lair actions', 'challenge rating', 'experience points', 'difficulty class', 'proficiency bonus', 'magic items', 'magic item']);
const AREAS = new Set(['area', 'room', 'location', 'section', 'encounter']);

const TOKEN = /[\p{L}\p{N}]+(?:['\u2019][\p{L}\p{N}]+)*/gu;
const low = (w) => w.toLowerCase().replace(/\u2019/g, "'");
const tokens = (text) => [...String(text).matchAll(TOKEN)].map((m) => ({ word: low(m[0]), raw: m[0], start: m.index, end: m.index + m[0].length }));
const lean = (words) => { let i = 0; while (i < words.length - 1 && SMALL.has(words[i])) i += 1; return words.slice(i); };
/** A title as it is compared: "The Mill Finds" and "mill finds" are one. */
export const titleKey = (title) => lean(tokens(title).map((t) => t.word)).join(' ');

const one = (kind) => ({ appendices: 'appendix', appendix: 'appendix' }[kind] || kind.replace(/s$/, ''));
/** "3", "three" and "III" as one, "2B" as "2b". */
function number(kind, id) {
  const s = low(id);
  if (WORDS.includes(s)) return String(WORDS.indexOf(s) + 1);
  if (!AREAS.has(kind) && kind !== 'appendix' && /^[ivx]+$/.test(s)) {
    const n = [...s].map((c) => ROMAN[c]);
    return String(n.reduce((sum, x, i) => sum + (x < (n[i + 1] || 0) ? -x : x), 0));
  }
  return s.replace(/^0+(?=\d)/, '');
}

const HEADED = new RegExp(`^\\W*(chapter|part|appendix|episode|act|area|room|location|encounter)\\s+([a-z]{0,2}\\d{1,3}[a-z]?|[a-z]|[ivx]{1,5}|${WORDS.join('|')})\\b[\\s:.,\\u2013\\u2014-]*(.*)$`, 'i');
const NUMBERED = /^\W*([A-Z]{0,2}\d{1,3}[A-Za-z]?)(?:\s*[.:)\u2013\u2014-]\s*|\s+(?=[A-Z]))(.*)$/;

/** { kind, n, name } of a title: "14. The Weir" is area 14 and is called The Weir. */
function readTitle(title) {
  const head = HEADED.exec(title);
  if (head) {
    const kind = low(head[1]);
    return { kind: AREAS.has(kind) ? 'area' : kind, n: number(kind, head[2]), name: head[3].trim() };
  }
  const plain = NUMBERED.exec(title);
  return plain ? { kind: 'area', n: number('area', plain[1]), name: plain[2].trim() } : { name: String(title) };
}

/** The tables and the boxes with a title in the text of a part. */
function titledIn(part) {
  const out = [];
  const blocks = String(part.text || '').split(/\n{2,}/);
  blocks.forEach((block, i) => {
    const bold = /^\*\*([^*\n]{2,80})\*\*$/.exec(block.trim());
    const next = blocks[i + 1]?.trim() || '';
    if (bold) { out.push({ title: bold[1], table: next.startsWith('|') }); return; }
    // The title of a table that the reader took for a line of text.
    if (next.startsWith('|') && block.length < 70 && !/[.|:!?]\s*$/.test(block) && !block.includes('\n')) out.push({ title: block.trim(), table: true });
  });
  return out;
}

const ID = `(?:[A-Za-z]{0,2}\\d{1,3}[A-Za-z]?|[A-Z]|[IVX]{1,5}|${WORDS.map((w) => `[${w[0]}${w[0].toUpperCase()}]${w.slice(1)}`).join('|')})(?![\\p{L}\\p{N}])`;
const KINDS = '[Cc]hapters?|CHAPTERS?|[Pp]arts?|PARTS?|[Aa]ppendix|[Aa]ppendices|APPENDIX|[Ee]pisodes?|[Aa]cts?|[Aa]reas?|AREAS?|[Rr]ooms?|[Ll]ocations?|[Ss]ections?|Encounters?';
const NUMBERS = new RegExp(`(?<![\\p{L}\\p{N}])(${KINDS})\\s+(${ID})((?:(?:\\s*,\\s*(?:and\\s+|or\\s+)?|\\s*[&\\u2013\\u2014-]\\s*|\\s+(?:and|or|through|to)\\s+)${ID})*)`, 'gu');
const MORE_OF_ONE = new RegExp(`^(?:(?:\\s*[\\u2013\\u2014-]\\s*|\\s+(?:or|through|to)\\s+)${ID})*`, 'u');
const MEASURE = /^[\s-]*(?:feet|foot|ft\b|miles?\b|yards?\b|inch|squares?\b|percent|%|by\b|d\d|\+|x\b|\u00d7|gp\b|sp\b|cp\b|hours?\b|minutes?\b|days?\b|rounds?\b|times\b)/i;
const OTHER = "(?:dungeon\\s*master|player\\s*['\u2019]?s|monster\\s*manual|basic\\s+rules|system\\s+reference|core\\s+rule)";
// "in chapter 5 of the Dungeon Master's Guide" is a page of another book.
const ELSEWHERE = new RegExp(`^[\\s,)"\\u201d'\\u2019]*(?:(?:table|section|sidebar)s?\\W+)?(?:(?:in|of|from)\\s+(?:chapter|part|appendix)\\s+\\w+\\s*,?\\s*)?(?:["\u201c'\u2018(][^"\u201d.]{2,50}["\u201d'\u2019)]*,?["\u201d'\u2019]*\\s*)?(?:of|in|from)\\s*(?:the\\s*)?${OTHER}`, 'i');
const OF_A_NAME = /^\s*,?\s+(?:of|in|from)\s+(?!(?:The\s+)?(?:Chapter|Part|Appendix|Act|Episode)\b)(?:the\s+)?[A-Z]/;
const BEFORE = /(?:guide|handbook|manual)["\u201d*_]*\s*,?\s*\(?\s*(?:see\s+)?$/i;
const INSIDE = new RegExp(`^\\s*(?:,|\\(|,?\\s*(?:in|of))\\s*(?:the\\s+)?(chapter|part|appendix|episode|act)\\s+(${ID})`, 'iu');
const SAYS_KIND = /^["\u201d'\u2019]*\s+(tables?|sections?|sidebars?|chapters?|appendix|encounters?|episodes?|handouts?|entry|heading|area)(?![\p{L}])/iu;
const POINTS = /(?:\bsee(?:\s+also)?|\brefer(?:s|ring)?\s+to|\b(?:described|detailed|given|explained|found|listed|outlined|presented)\s+(?:in|under|on)|\bconsult|\broll\s+on)\s+(?:the\s+)?$/i;

export function crossrefs(pages) {
  const spots = new Map();             // page id -> its place in the list
  const list = pages.map((page, i) => {
    spots.set(page.id, i);
    const parts = partsOf(page);
    return { page, i, up: -1, depth: page.depth || 0, end: 0, size: parts.reduce((n, p) => n + (p.text || '').length, 0), parts, ...readTitle(page.name || '') };
  });
  const open = [];
  for (const it of list) {
    while (open.length && open.at(-1).depth >= it.depth) open.pop().end = it.i;
    it.up = open.length ? open.at(-1).i : -1;
    open.push(it);
  }
  while (open.length) open.pop().end = list.length;
  const weight = (it) => list.slice(it.i, it.end).reduce((n, x) => n + x.size, 0);

  const byNumber = new Map();          // "area 14" -> [target]
  const byWord = new Map();            // the first word of a title -> [{ words, targets }]
  const byTitle = new Map();
  const called = (title, target) => {
    const words = lean(tokens(title).map((t) => t.word));
    // "Mill Finds Table" is spoken of as the Mill Finds table.
    if (target.table && words.length > 1 && words.at(-1) === 'table') words.pop();
    const key = words.join(' ');
    if (!words.length || words.length > 12 || key.length < 3) return;
    if (!byTitle.has(key)) {
      const entry = { key, words, targets: [] };
      byTitle.set(key, entry);
      byWord.set(words[0], [...(byWord.get(words[0]) || []), entry]);
    }
    byTitle.get(key).targets.push(target);
  };
  for (const it of list) {
    if (it.n) { const key = `${it.kind} ${it.n}`; byNumber.set(key, [...(byNumber.get(key) || []), { it }]); }
    called(it.name || it.page.name || '', { it });
    for (const part of it.parts) for (const t of titledIn(part)) called(t.title, { it, part: part.id, title: t.title, table: t.table });
  }
  for (const all of byWord.values()) all.sort((a, b) => b.words.length - a.words.length);

  /** The same title twice is often the list of contents and the chapter: the one with more in it is meant. */
  function same(targets) {
    if (targets.length < 2) return targets[0] || null;
    const [first] = targets;
    if (first.part || !targets.every((t) => !t.part && t.it.page.name === first.it.page.name && t.it.depth === first.it.depth)) return null;
    const sizes = targets.map((t) => weight(t.it));
    const most = Math.max(...sizes);
    return sizes.filter((s) => s * 5 > most).length === 1 ? targets[sizes.indexOf(most)] : null;
  }
  const heads = list.filter((it) => ['chapter', 'part', 'appendix', 'episode', 'act'].includes(it.kind)).map((it) => it.i);
  function nearest(targets, at) {
    if (targets.length < 2 || at === undefined) return same(targets);
    for (let i = at; i >= 0; i = list[i].up) {
      if (list[i].up < 0) break;       // the whole book, which is looked at last
      const near = targets.filter((t) => t.it.i >= i && t.it.i < list[i].end);
      if (near.length) return same(near);
    }
    // A book whose parts all came at one depth: from this chapter's heading to the next.
    const from = heads.filter((h) => h <= at).at(-1) ?? 0;
    const to = heads.find((h) => h > at) ?? list.length;
    const near = targets.filter((t) => t.it.i >= from && t.it.i < to);
    return near.length ? same(near) : same(targets);
  }

  const goal = (t) => ({ page: t.it.page.id, name: t.it.page.name || 'No name', ...(t.part ? { part: t.part, title: t.title } : {}), ...(t.table ? { table: true } : {}) });

  function numbered(text, at, put) {
    for (const m of text.matchAll(NUMBERS)) {
      const kind = one(low(m[1]));
      // "In area 5, 2 guards wait": after one area, only "4-6" and "4 or 5" go on.
      const more = low(m[1]) === kind ? MORE_OF_ONE.exec(m[3])[0] : m[3];
      const first = m.index + m[0].length - m[3].length;
      const after = text.slice(first + more.length, first + more.length + 90);
      const end = m.index + m[0].length;
      const both = [after, text.slice(end, end + 90)];      // "chapter 1 and 2 of the Player's Handbook" says it after them all
      const isArea = AREAS.has(kind);
      // The head of a table of what is met: "d20 Encounter 1-2 ...".
      if (kind === 'encounter' && /d\d+\s*$/.test(text.slice(Math.max(0, m.index - 6), m.index))) continue;
      if (MEASURE.test(after) || both.some((x) => ELSEWHERE.test(x)) || BEFORE.test(text.slice(Math.max(0, m.index - 40), m.index)) || (!isArea && both.some((x) => OF_A_NAME.test(x)))) continue;
      const scope = isArea ? INSIDE.exec(after) || INSIDE.exec(both[1]) : null;
      const home = scope && same(byNumber.get(`${low(scope[1])} ${number(low(scope[1]), scope[2])}`) || []);
      if (scope && !home) continue;
      const ids = [{ id: m[2], start: m.index, end: first },
        ...[...more.matchAll(new RegExp(`(?<![\\p{L}\\p{N}])${ID}`, 'gu'))].map((x) => ({ id: x[0], start: first + x.index, end: first + x.index + x[0].length }))];
      for (const x of ids) {
        // "area I" and "part a" are words. An appendix has a letter, everything else a number.
        if (kind === 'appendix' ? !/^(?:[A-Z]|\d+)$/.test(x.id) : isArea ? !/\d/.test(x.id) : !/^(?:\d+|[IVX]+|[a-z]{3,}|[A-Z][a-z]{2,})$/.test(x.id)) continue;
        // "For the most part one guard sleeps."
        if ((m[1] === 'part' || m[1] === 'act') && /^[a-z]{3,}$/.test(x.id)) continue;
        const all = byNumber.get(`${isArea ? 'area' : kind} ${number(kind, x.id)}`) || [];
        const t = home ? same(all.filter((y) => y.it.i >= home.it.i && y.it.i < home.it.end)) : isArea ? nearest(all, at) : same(all);
        if (t) put(x.start, x.end, t);
      }
    }
  }

  function byName(text, at, put, taken, lead) {
    const all = tokens(text);
    const whole = titleKey(text);
    for (let i = 0; i < all.length; i += 1) {
      const from = all[i];
      if (taken(from.start, from.end)) continue;
      for (const { key, words, targets } of byWord.get(from.word) || []) {
        const last = all[i + words.length - 1];
        if (!last || key === whole || !words.every((w, k) => all[i + k].word === w || (k === words.length - 1 && words.length > 1 && all[i + k].word === `${w}'s`))) continue;
        const between = words.slice(1).every((_, k) => /^[\s,&\u2013\u2014'\u2019"\u201c\u201d-]{1,4}$/.test(text.slice(all[i + k].end, all[i + k + 1].start)));
        if (!between || taken(from.start, last.end)) continue;
        const big = all.slice(i, i + words.length).filter((t) => !SMALL.has(t.word));
        if (!big.every((t) => /^[\p{Lu}\p{N}]/u.test(t.raw))) continue;
        const before = text.slice(Math.max(0, from.start - 40), from.start);
        const after = text.slice(last.end, last.end + 90);
        if (ELSEWHERE.test(after)) continue;
        const kind = SAYS_KIND.exec(after);
        const quoted = /["\u201c\u2018']\s*(?:The\s+)?$/i.test(before) && /^[,.]?["\u201d\u2019']/.test(after);
        const tables = targets.filter((t) => t.table);
        const own = targets.filter((t) => !t.part);
        if (!kind && !quoted && !POINTS.test(before)) {
          if (big.length < 2 || RULES.has(key) || (!own.length && !tables.length)) continue;
          // What the words under it are called: "Active Elements. The blades..." or THE EEL TUNNELS.
          if (last.end <= lead || (from.start < 5 && /^[.:]/.test(after)) || big.every((t) => t.raw.length > 1 && t.raw === t.raw.toUpperCase() && /\p{L}/u.test(t.raw))) continue;
        }
        const wantsTable = /^table/i.test(kind?.[1] || '') || (/\broll\s+on\s+(?:the\s+)?$/i.test(before) && tables.length);
        const picked = wantsTable ? (tables.length ? tables : own) : own.length ? own : targets;
        let t = nearest(picked, at);
        if (t && wantsTable && !t.table) t = { ...t, table: true };
        if (t && put(from.start, last.end, t)) { i += words.length - 1; break; }
      }
    }
  }

  /** `lead`: how many letters at its start are a title, in bold. */
  return { find(text, page, lead = 0) {
    const at = spots.get(page);
    const found = [];
    const told = new Set();
    const taken = (a, b) => found.some((f) => a < f.end && b > f.start);
    const put = (start, end, t) => {
      const to = goal(t);
      const key = `${to.page} ${to.part || ''} ${to.title || ''}`;
      if (taken(start, end) || (to.page === page && !to.part && !to.table)) return false;
      if (told.has(key)) return true;  // once in each paragraph
      told.add(key);
      found.push({ start, end, to });
      return true;
    };
    const s = String(text ?? '');
    numbered(s, at, put);
    byName(s, at, put, taken, lead);
    return found.sort((a, b) => a.start - b.start);
  } };
}

/** The pages of an adventure that a text can speak of, in the order of the book. */
export const bookOf = (pages, page) => pages.filter((p) => p.adventure && p.adventure === page.adventure && !p.boxOf && p.kind !== 'quest').sort((a, b) => (a.order || 0) - (b.order || 0));
