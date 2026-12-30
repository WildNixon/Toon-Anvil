/**
 * Any page, Markdown or text, as one plain list of blocks (import layer 1).
 *
 *   { t: 'h', level, text }            a heading: 1 to 6, or 7 for a line that only looks like one
 *   { t: 'p', text, lead?, rest? }     a paragraph; lead is a bold name it runs in with
 *   { t: 'table', rows }               cells as text, the heading row first
 *
 * What the blocks mean is reader.js. Nothing of the page's own markup goes any
 * further than this file: a text is words, line ends and **names** in bold.
 */

import { headOf, levelLine, levelSaid, looksLikeName } from './levels.js';

const squash = (s) => mend(String(s || '').replace(/[\u00a0\u2000-\u200a\u202f]/g, ' ').replace(/[\u200b-\u200d\ufeff\u00ad]/g, '')
  .replace(/[\u2018\u2019\u201b]/g, "'").replace(/[\u201c\u201d]/g, '"').replace(/[ \t]+/g, ' '));
/** What a scanner makes of a page's words, where there is no doubt what stood there. */
const mend = (s) => s.replace(/\b[lI](\d)th(?=[ -]level)/gi, '1$1th').replace(/\b(?:ll|[lI1][lI]|[lI]1)th(?=[ -]level)/g, '11th').replace(/\b1[oO]th(?=[ -]level)/g, '10th')
  .replace(/\bleveL(?=\s+(?:you|your|the|when|whenever|as|if|a|an)\b)/g, 'level,').replace(/\bleveL\b/g, 'level').replace(/\bO(?= hit points?\b)/g, '0');
export const tidy = (s) => squash(s).replace(/ *\n */g, '\n').replace(/\n{3,}/g, '\n\n').trim();
/** Bold and italic marks off. */
export const plain = (s) => tidy(String(s || '').replace(/\*\*|__/g, '').replace(/(^|[\s("])[*_](?=\S)|(\S)[*_](?=[\s).,:;"!?]|$)/g, '$1$2'));

/* ------------------------------------------------------------------ */
/* bytes                                                               */
/* ------------------------------------------------------------------ */

/** A file's letters. Old tools save windows-1252, some save UTF-16, and few say so. */
export function decode(buffer) {
  const bytes = new Uint8Array(buffer);
  const as = (name) => new TextDecoder(name).decode(bytes).replace(/^\ufeff/, '');
  if (bytes[0] === 0xff && bytes[1] === 0xfe) return as('utf-16le');
  if (bytes[0] === 0xfe && bytes[1] === 0xff) return as('utf-16be');
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  } catch {
    const head = new TextDecoder('windows-1252').decode(bytes.subarray(0, 2048));
    const said = /charset\s*=\s*["']?([\w-]+)/i.exec(head)?.[1];
    try { if (said && !/^utf-?8$/i.test(said)) return as(said); } catch { /* no such charset */ }
    return as('windows-1252');
  }
}

/* ------------------------------------------------------------------ */
/* a page                                                              */
/* ------------------------------------------------------------------ */

const SKIP = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'NAV', 'FOOTER', 'FORM', 'BUTTON', 'SELECT', 'TEXTAREA',
  'IFRAME', 'SVG', 'CANVAS', 'VIDEO', 'AUDIO', 'OBJECT', 'IMG', 'HEAD', 'TITLE', 'LINK', 'META']);
// What a site puts round the text. One word of a class or an id, never a part of a longer one.
const ROUND = new RegExp('^(?:toc|toctitle|tableofcontents|table-of-contents|nav|navbar|navbox|navigation|menu|breadcrumbs?|footer|'
  + 'site-footer|page-footer|comments?|comment-list|comments-area|sidebar|widget|widget-area|catlinks|mw-editsection|editsection|'
  + 'mw-jump-link|siteSub|contentSub|printfooter|mw-indicators|references|reflist|cookie-banner|cookies|share|sharing|social|'
  + 'pagination|licen[cs]e|copyright|advert|ad|ads|pageNumber|footnote|pagenumber|screen-reader-text|visually-hidden|sr-only|'
  + 'global-navigation|page-header__contribution|page-side-tools|fandom-sticky-header)$', 'i');
const BLOCK = new Set(['ADDRESS', 'ARTICLE', 'ASIDE', 'BLOCKQUOTE', 'BODY', 'CENTER', 'DETAILS', 'DIV', 'DL', 'DT', 'DD', 'FIGURE',
  'FIGCAPTION', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'HEADER', 'HR', 'LI', 'MAIN', 'OL', 'P', 'PRE', 'SECTION', 'SUMMARY',
  'TABLE', 'UL', 'HTML']);

const skipped = (n) => SKIP.has(n.tagName.toUpperCase()) || n.hidden || /display\s*:\s*none/i.test(n.getAttribute('style') || '')
  || /^(navigation|contentinfo|complementary|search)$/.test(n.getAttribute('role') || '')
  || [...n.classList, n.id].some((c) => ROUND.test(c));

/** Google Docs and Word say what is bold in a style sheet: class -> { bold, italic }. */
function looks(doc) {
  const out = {};
  for (const sheet of doc.querySelectorAll('style')) {
    for (const [, names, rules] of sheet.textContent.slice(0, 200000).matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
      const bold = /font-weight\s*:\s*(?:bold|[6-9]00)/i.test(rules);
      const italic = /font-style\s*:\s*italic/i.test(rules);
      if (!bold && !italic) continue;
      for (const name of names.split(',')) {
        const cls = /^\s*(?:span|p)?\.([\w-]+)\s*$/.exec(name)?.[1];
        if (cls) out[cls] = { bold: bold || out[cls]?.bold, italic: italic || out[cls]?.italic };
      }
    }
  }
  return out;
}

/** The words of a node with **bold** and _italic_ on them. */
function inline(node, css) {
  let out = '';
  for (const n of node.childNodes) {
    if (n.nodeType === 3) { out += n.textContent.replace(/\s+/g, ' ').replace(/\*/g, '\u2217'); continue; }
    if (n.nodeType !== 1 || skipped(n)) continue;
    const tag = n.tagName.toUpperCase();
    if (tag === 'BR') { out += '\n'; continue; }
    // Footnote numbers are no part of a name.
    if (tag === 'SUP' && /^\s*\[?\w{1,2}\]?\s*$/.test(n.textContent) && !/^(st|nd|rd|th)$/i.test(n.textContent.trim())) continue;
    const words = inline(n, css);
    const style = n.getAttribute('style') || '';
    const cls = [...n.classList].map((c) => css[c]).filter(Boolean);
    // Google Docs puts all it copies in a <b> that is not bold.
    const bold = (/^(B|STRONG)$/.test(tag) && !/font-weight\s*:\s*(?:normal|[1-4]00)/i.test(style)) || /font-weight\s*:\s*(?:bold|[6-9]00)/i.test(style) || cls.some((c) => c.bold) || n.classList.contains('term');
    const italic = /^(I|EM|CITE)$/.test(tag) || /font-style\s*:\s*italic/i.test(style) || cls.some((c) => c.italic);
    const mark = (s, m) => s.replace(/^(\s*)([\s\S]*?)(\s*)$/, (_, a, b, c) => (b ? `${a}${m}${b}${m}${c}` : a + c));
    const said = italic ? mark(words.replace(/_/g, ''), '_') : words;
    out += bold ? mark(said.replace(/\*\*/g, ''), '**') : said;
    if (BLOCK.has(tag)) out += '\n';
  }
  // Word cuts one bold name into three.
  return out.replace(/\*\*(\s*)\*\*/g, '$1').replace(/_(\s*)_(?=\S)/g, '$1');
}

/** A document as blocks. */
export function fromPage(doc) {
  const css = looks(doc);
  const out = [];
  // What a site puts round the text is left out. Words in it that sound like rules are told of (reader.js).
  out.off = [...doc.querySelectorAll('[class], [id]')].filter((n) => n.textContent.length < 4000 && !SKIP.has(n.tagName.toUpperCase()) && [...n.classList, n.id].some((c) => ROUND.test(c)))
    .map((n) => tidy(n.textContent)).filter((t) => t.length > 40 && /level/i.test(t) && /\byou\b/i.test(t)).slice(0, 20);
  // Which nodes have a block somewhere in them: asked once for all, or a deep page takes minutes.
  const holding = new WeakSet();
  for (const n of doc.querySelectorAll(HOLDS)) for (let up = n.parentNode; up && !holding.has(up); up = up.parentNode) holding.add(up);
  const text = (s, extra = {}) => { const words = tidy(s); if (words) out.push(...paragraph(words, { ...extra, spells: underSpells(out) })); };
  const walk = (node) => {
    let run = null;                        // loose words between the blocks of a div
    const flush = () => { if (run) { text(inline(run, css)); run = null; } };
    for (const n of [...node.childNodes]) {
      if (n.nodeType === 3) {
        if (n.textContent.trim() || run) { run ||= doc.createElement('span'); run.append(n.cloneNode()); }
        continue;
      }
      if (n.nodeType !== 1 || skipped(n)) continue;
      const tag = n.tagName.toUpperCase();
      const holds = holding.has(n);
      if (!BLOCK.has(tag) && !holds) { run ||= doc.createElement('span'); run.append(n.cloneNode(true)); continue; }
      flush();
      const word = /^(?:Mso)?(Title|Heading\s?([1-6]))$/i.exec([...n.classList].find((c) => /^(Mso)?(Title|Heading)/i.test(c)) || '');
      if (/^H[1-6]$/.test(tag) || (tag === 'P' && word)) {
        const said = tidy([...n.childNodes].map((c) => (c.nodeType === 3 ? c.textContent
          : c.nodeType === 1 && !skipped(c) ? ` ${inline(c, css)} ` : '')).join('').replace(/\s+/g, ' '));
        const level = tag === 'P' ? Number(word[2] || 1) : Number(tag[1]);
        if (plain(said)) out.push({ t: 'h', level, text: plain(said).replace(/\s+([,.:;)])/g, '$1') });
      } else if (tag === 'TABLE') {
        table(n, css, out, walk);
      } else if (tag === 'DL') {
        let name = null;
        for (const c of n.querySelectorAll('dt, dd')) {
          const said = tidy(inline(c, css));
          if (c.tagName === 'DT') { if (name) text(`**${name}**`); name = plain(said).replace(/[.:]+$/, ''); } else if (said) {
            if (name) out.push(term(name, plain(said.replace(/^:+\s*/, '')))); else text(said);
            name = null;
          }
        }
        if (name) text(`**${name}**`);
      } else if (tag === 'SUMMARY') {
        const said = plain(inline(n, css));
        if (said) out.push({ t: 'h', level: 6, text: said });
      } else if (tag === 'LI' && !holds) {
        text(`\u2022 ${tidy(inline(n, css))}`);
      } else if (tag === 'PRE') {
        text(n.textContent);
      } else if (holds) {
        walk(n);
      } else {
        text(inline(n, css), { quote: tag === 'BLOCKQUOTE' });
      }
    }
    flush();
  };
  walk(doc.body || doc);
  return out;
}
const HOLDS = [...BLOCK].filter((t) => t !== 'HTML' && t !== 'BODY').map((t) => t.toLowerCase()).join(', ');
const underSpells = (out) => /spell/i.test(out.findLast((b) => b.t === 'h')?.text || '');

function table(node, css, out, walk) {
  const rows = [...node.querySelectorAll('tr')].filter((tr) => tr.closest('table') === node)
    .map((tr) => [...tr.children].filter((c) => /^T[DH]$/.test(c.tagName)));
  // Old sites lay a whole page out in one table.
  if (node.querySelector('h1, h2, h3, h4, table') || (rows.length === 1 && rows[0].length <= 2) || rows.every((r) => r.length < 2)) {
    for (const cell of rows.flat()) walk(cell);
    return;
  }
  const said = rows.map((r) => r.map((c) => plain(inline(c, css)).replace(/\n+/g, ' '))).filter((r) => r.some(Boolean));
  if (said.length) out.push({ t: 'table', rows: said });
}

/* ------------------------------------------------------------------ */
/* a paragraph                                                         */
/* ------------------------------------------------------------------ */

/** A term and its definition. */
const term = (lead, rest) => ({ t: 'p', lead, rest, text: `${lead}. ${rest}`, dl: true });
const RUN_IN = /^(?:\u2022 |\d{1,2}[.)] )?\*\*_?([^*\n]{2,70}?)_?\*\*[ ]?(?:[:.]\s*)?(\S[\s\S]*)$/;

// The same in italics, but not "Melee Weapon Attack: +5" of a monster.
const LEANS = /^(?:\u2022 )?_((?!(?:melee|ranged|hit|prerequisite|note|\d))[^_\n]{2,70}?[.:])_ (\S[\s\S]*)$/i;

/** Words with marks on them as one block or more: a name in bold on its own line looks like a heading. */
function paragraph(words, extra = {}) {
  // "Whistle (7th level)" is a name with its level, wherever it stands in the lines.
  const lines = words.split('\n');
  const heads = lines.map((l) => headOf(l, extra));
  if (heads.some(Boolean)) {
    const out = [];
    let from = 0;
    const plainly = (to) => { const some = tidy(lines.slice(from, to).join('\n')); if (some) out.push(...paragraph(some, extra)); };
    heads.forEach((h, i) => {
      if (!h) return;
      plainly(i);
      from = i + 1;
      const called = `${h.name} (Level ${h.level})`;
      if (!h.rest) { out.push({ t: 'h', level: 7, text: called }); return; }
      while (from < lines.length && !heads[from]) from += 1;
      const rest = tidy([h.rest, ...lines.slice(i + 1, from)].join('\n'));
      out.push({ t: 'p', lead: called, rest: plain(rest), text: `${called}. ${plain(rest)}`, ...(words[0] === '\u2022' ? { item: true } : {}) });
    });
    plainly(lines.length);
    return out;
  }
  const alone = /^\*\*_?([^*\n]{2,70}?)_?\*\*(?:\n([\s\S]+))?$/.exec(words);
  if (alone && !/[.!?,;]$/.test(alone[1].trim())) {
    return [{ t: 'h', level: 7, text: plain(alone[1]) }, ...(alone[2] ? paragraph(tidy(alone[2])) : [])];
  }
  // "**The Clock Saint** - Cleric Domain": a name and a word on it.
  const told = /^\*\*_?([^*\n]{2,70}?)_?\*\*\s*(?:[-\u2013\u2014|]\s*([^.\n]{3,60})|\(([^().\n]{3,60})\))$/.exec(words);
  if (told) return [{ t: 'h', level: 7, text: plain(told[1]) }, { t: 'p', text: plain(told[2] || told[3]) }];
  const run = RUN_IN.exec(words) || LEANS.exec(words);
  // A name ends in a full stop or a colon: "**Ember Fist.** At 3rd level". Bold words in a sentence do not.
  if (run && (/[.:!?]\s*$/.test(run[1]) || /^[.:]/.test(words.slice(words.indexOf('**', 3) + 2).replace(/^[_*]+/, '')))) {
    const lead = plain(run[1]).replace(/[.:]+$/, '');
    if (lead) return [{ t: 'p', lead, rest: plain(run[2].replace(/^[.:]\s*/, '')), text: plain(words), ...(words[0] === '\u2022' ? { item: true } : {}) }];
  }
  return [{ t: 'p', text: plain(words), ...(extra.quote ? { quote: true } : {}),
    ...(/^_[^_]+_$/.test(words) || /^\*[^*]+\*$/.test(words) ? { italic: true } : {}) }];
}

/** The words of a block, the name in bold, for a text somebody will read. */
export function wordsOf(b) {
  if (b.t === 'h') return `**${b.text}**`;
  if (b.t === 'table') return b.rows.map((r, i) => (i ? r.join(' | ') : `**${r.join(' | ')}**`)).join('\n');
  return b.lead ? `${b.item ? '\u2022 ' : ''}**${b.lead}.** ${b.rest}` : b.text;
}

/* ------------------------------------------------------------------ */
/* Markdown                                                            */
/* ------------------------------------------------------------------ */

/** Markdown as it is written on Homebrewery, GM Binder, Reddit and in notes. */
export function fromMarkdown(source) {
  let src = String(source).replace(/\r\n?/g, '\n');
  const out = [];
  // What stands before the text: a title in the front matter or in Homebrewery's metadata.
  const front = /^\s*(?:---\n([\s\S]*?)\n---|```metadata\n([\s\S]*?)\n```)\s*\n/.exec(src);
  if (front) {
    const said = front[1] ?? front[2];
    const title = /^title\s*:\s*['"]?(.+?)['"]?\s*$/m.exec(said)?.[1];
    if (title) out.push({ t: 'h', level: 0, text: plain(title) });
    for (const [, key, value] of said.matchAll(/^(class|subclass|type|kind|system|edition|level)\s*:\s*(.+)$/gmi)) {
      out.push({ t: 'p', text: `${key}: ${plain(value)}` });
    }
    src = src.slice(front[0].length);
  }
  src = src.replace(/^```(?:css|metadata|js)\n[\s\S]*?\n```\s*$/gm, '').replace(/<style[\s\S]*?<\/style>/gi, '').replace(/<script[\s\S]*?<\/script>/gi, '')
    .replace(/<!--[\s\S]*?-->/g, '').replace(/^```\w*\s*$/gm, '')
    .replace(/!\[[^\]]*\]\([^)]*\)(?:\{[^}]*\})?/g, '').replace(/\[([^\]]+)\]\([^)\s]*(?:\s"[^"]*")?\)/g, '$1')
    .replace(/\{\{(?:pageNumber|footnote|imageMask\w*|watermark|toc)[^{}]*\}\}/gi, '')
    .replace(/<br\s*\/?>/gi, '\n').replace(/<\/?[a-z][^<>]*>/gi, '')
    .replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&#39;|&rsquo;/g, "'").replace(/&quot;/g, '"');

  let para = [];
  let rows = [];
  const flush = () => {
    if (rows.length) out.push({ t: 'table', rows });
    rows = [];
    if (para.length) out.push(...paragraph(tidy(para.join('\n').replace(/([^\n:|])\n(?=[^\n\u2022*_|])/g, '$1 ')), { spells: underSpells(out) }));
    para = [];
  };
  const bold = (s) => s.replace(/\\([*_#\\-])/g, '$1').replace(/__([^_\n]+)__/g, '**$1**')
    .replace(/(^|\s)(?:\*\*\*|_\*\*|\*\*_)([^*_\n]+?)(?:\*\*\*|\*\*_|_\*\*)/g, '$1**$2**');
  const lines = src.split('\n');
  for (let i = 0; i < lines.length; i += 1) {
    let line = lines[i].replace(/^\s*(?:>\s?)+/, '').replace(/\s+$/, '');
    // Homebrewery's own marks: a block opens, closes, or is styled.
    line = line.replace(/^\s*\{\{[\w,:;.#%='"() -]*$/, '').replace(/^\s*\}\}\s*$/, '')
      .replace(/\{\{[\w,:;.#%='"()-]*\s([^{}]*)\}\}/g, '$1').replace(/(\S)\s*\{[\w,:;.#%='" -]*\}\s*$/, '$1');
    if (/^\s*(?:\\(?:page|column|pagebreak(?:Num)?|columnbreak)\b.*|:+|\{[^}]*\}|_{3,}|-{3,}|\*{3,}|={3,})\s*$/.test(line)) { flush(); continue; }
    if (!line.trim()) { flush(); continue; }
    const head = /^\s{0,3}(#{1,6})\s*(\S.*?)\s*#*$/.exec(line);
    if (head && (head[1].length > 1 || /^\s{0,3}#\s/.test(line))) {
      flush();
      out.push({ t: 'h', level: head[1].length, text: plain(bold(head[2])) });
      continue;
    }
    if (/^\s*(=+|-+)\s*$/.test(lines[i + 1] || '') && !para.length && line.length < 80 && !/\|/.test(line)) {
      out.push({ t: 'h', level: /=/.test(lines[i + 1]) ? 1 : 2, text: plain(bold(line)) });
      i += 1;
      continue;
    }
    if (/\|/.test(line) && (/^\s*\|/.test(line) || rows.length || /^[\s|:-]+$/.test(lines[i + 1] || ''))) {
      if (para.length) flush();
      if (!/^[\s|:-]+$/.test(line)) {
        rows.push(line.trim().replace(/^\||\|$/g, '').split('|').map((c) => plain(bold(c))));
      }
      continue;
    }
    if (rows.length) flush();
    const pair = /^(\S.{1,60}?)\s*::\s*(\S.*)$/.exec(line);
    if (pair) {
      flush();
      out.push(term(plain(bold(pair[1])).replace(/[.:]+$/, ''), plain(bold(pair[2]))));
      continue;
    }
    const item = /^\s*(?:[-*+]|\u2022)\s+(.*)$/.exec(line);
    if (item) { flush(); para.push(`\u2022 ${bold(item[1])}`); continue; }
    if (/^\s*\d{1,2}[.)]\s+\S/.test(line)) flush();
    const said = bold(line.trim());
    const named = headOf(said, { spells: underSpells(out) });
    const only = levelLine(said) !== null;
    if (named || only) flush();
    if (/^\*\*[^*]+\*\*/.test(said) && para.length) flush();
    // "*3rd-level feature*" is a line of its own, blank line or none.
    if (para.length === 1 && /^[*_][^*_]+[*_]$/.test(para[0])) flush();
    if (/^\*\*[^*]+\*\*$/.test(said) && !para.length) { para.push(said); flush(); continue; }
    para.push(said.replace(/^\*([^*]+)\*(?=\s|$)/, '_$1_'));
    if (only || (named && !named.rest)) flush();
  }
  flush();
  return out;
}

/* ------------------------------------------------------------------ */
/* a part of a PDF book                                                */
/* ------------------------------------------------------------------ */

/** The parts every class has, which a book sets as titles and nobody lists. */
const STOCK = /^(?:class features|hit points|proficiencies|(?:starting )?equipment|quick build|spell ?casting|pact magic)$/i;
/** What a class says of its magic, title by title: parts of Spellcasting, and no features. */
export const OF_MAGIC = /^(?:cantrips?(?: known)?|spell slots|spells? known\b.*|spells known of .*|prepar(?:ing|ed)\b.*spells?\b.*|spell ?casting (?:ability|focus)|ritual casting|(?:your )?spellbook|learning spells\b.*)$/i;
const flat = (s) => plain(s).toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();

/**
 * The words of a book's part as the splitter writes them: a title is a line of
 * its own over its text, or a line between two blank ones, and has no mark on
 * it. `names` are titles the splitter told by itself, `under` those that stand
 * below another one. Null when it has marks of its own, or no title was found.
 */
export function fromBookPart(source, { names = [], under = [] } = {}) {
  const src = String(source).replace(/\r\n?/g, '\n');
  if (/^#{1,6}\s/m.test(src)) return null;
  const [known, below] = [names, under].map((l) => new Set(l.map(flat).filter(Boolean)));
  const told = (l) => l.length <= 80 && (known.has(flat(l)) || below.has(flat(l)) || STOCK.test(l) || OF_MAGIC.test(l));
  // "Insight, Nature, and Survival", "Armor: none" and "Spell save DC = 8" have capitals too, and are no names.
  const isTitle = (l) => !/^[-*\u2022(|]|[|=]|:\s|\*\*/.test(l) && (told(l) || (looksLikeName(l) && levelLine(l) === null && !/,|:$/.test(l)));
  const chunks = src.split(/\n[^\S\n]*(?:\n[^\S\n]*)+/).map((c) => c.trim()).filter(Boolean);
  const alone = (c) => Boolean(c) && !c.includes('\n') && isTitle(c);
  const long = (c) => Boolean(c) && !alone(c) && (c.length > 40 || c.includes('\n'));
  let found = 0;
  const title = (l) => { found += 1; return `${below.has(flat(l)) && !known.has(flat(l)) ? '###' : '##'} ${l}`; };
  const out = chunks.map((c, i) => {
    const [first, rest] = [c.split('\n')[0].trim(), c.slice(c.split('\n')[0].length).trim()];
    // A text that goes on in small letters is a sentence broken over its lines.
    if (rest) return isTitle(first) && !/^\p{Ll}/u.test(rest) ? `${title(first)}\n\n${rest}` : c;
    // One that nobody told is a title over a text, or over the title of that text.
    return alone(c) && (told(c) || long(chunks[i + 1]) || (alone(chunks[i + 1]) && long(chunks[i + 2]))) ? title(c) : c;
  });
  return found ? fromMarkdown(out.join('\n\n')) : null;
}

/* ------------------------------------------------------------------ */
/* text                                                                */
/* ------------------------------------------------------------------ */

// The lines of a stat block and of a spell.
const LABEL = /^(?:Armou?r Class|AC|Hit Points|HP|Speed|Challenge|CR|Senses|Languages|Skills|Casting Time|Range|Components|Duration|Saving Throws|Gear|Damage \w+|Condition \w+)\b/;

// Lines that say a fact of a feat or a background, each by itself.
const FACT = /^(?:(?:(?:origin|general|epic boon|fighting style|racial|homebrew)\s+)?feat(?:\s*\(.*\))?$|(?:prerequisites?|skill proficienc(?:y|ies)|tool proficienc(?:y|ies)|languages?|equipment|ability scores?|feat)\s*:)/i;
const LEVEL_HEAD = /^(?:\p{L}+ )?levels?\b/iu;
const cellsOf = (line) => line.trim().replace(/^\||\|$/g, '').split(/\t+| {2,}|\s*\|\s*/).map((c) => squash(c).trim());

/** "Level  Features" and the lines "3rd  Steam, Whistle" below it. Null when it is no such table. */
function levelTable(lines, at) {
  if (!LEVEL_HEAD.test(lines[at].trim().replace(/^\|\s*/, ''))) return null;
  let head = cellsOf(lines[at]);
  if (head.length < 2) head = /^(.*?levels?)\s+(features?|abilit(?:y|ies)|spells?|name)$/i.exec(squash(lines[at]).trim())?.slice(1);
  if (!head) return null;
  const rows = [head];
  let end = at + 1;
  for (; end < lines.length; end += 1) {
    const line = lines[end].trim();
    if (!line || /^[\s|:+=-]+$/.test(line)) continue;
    const row = /^\|?\s*(\d{1,2})(?:st|nd|rd|th)?(?:\s*level)?[\s|:.\u2013\u2014-]+(\S.*)$/i.exec(line);
    if (!row) break;
    const cells = cellsOf(line);
    rows.push(cells.length > 1 ? cells : [row[1], squash(row[2])]);
  }
  return rows.length > 2 ? { rows, end } : null;
}

/** Text with nothing to tell a heading but its looks, and a level near it. */
export function fromText(source) {
  const whole = String(source).replace(/\r\n?/g, '\n').replace(/\f/g, '\n\n').split('\n');
  const lines = whole.map((l) => squash(l).trim());
  const isLevel = (l) => levelLine(l) !== null;
  const isStart = (l) => levelSaid(l.slice(0, 48)) !== null;
  const out = [];
  let para = [];
  const flush = () => {
    if (!para.length) return;
    const words = para.join(' ').replace(/(\p{L})- (?=\p{Ll})/gu, '$1');
    para = [];
    if (headOf(words)) { out.push(...paragraph(words)); return; }
    const run = /^(\u2022 )?((?:\p{Lu}|\d)[^.:!?()\n]{2,48})[.:]\s+(\S[\s\S]*)$/u.exec(words);
    out.push(run && looksLikeName(run[2]) && run[2].split(' ').length <= 6
      ? { t: 'p', lead: run[2], rest: run[3], text: words, ...(run[1] ? { item: true } : {}) } : { t: 'p', text: words });
  };
  let first = true;
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i].replace(/^(?:[-*\u2022\u25cf\u25aa]|\u2013)\s+/, '\u2022 ');
    if (!line || /^[-=_*~]{3,}$/.test(line)) { flush(); continue; }
    const table = levelTable(whole, i);
    if (table) { flush(); out.push({ t: 'table', rows: table.rows }); i = table.end - 1; first = false; continue; }
    if (isLevel(line)) { flush(); out.push({ t: 'p', text: line }); continue; }
    const named = headOf(line, { spells: underSpells(out) });
    if (named) {
      flush();
      para.push(line);
      if (!named.rest) flush();
      first = false;
      continue;
    }
    if (FACT.test(line)) {
      flush();
      const [, lead, rest] = /^([^:(]+):\s*(\S.*)$/.exec(line) || [];
      out.push(lead ? term(lead, rest) : { t: 'p', text: line });
      continue;
    }
    const next = lines.slice(i + 1).find(Boolean) || '';
    const fresh = !para.length || /[.!?:)]$/.test(para.at(-1));
    const caps = /\p{Lu}{3}/u.test(line) && line === line.toUpperCase();
    if (!line.startsWith('\u2022') && fresh && next && whole[i].trim().split(/\t| {3,}/).length < 3
      && (looksLikeName(line) || (line.length < 50 && /^\p{Lu}[^.,;:!?]*$/u.test(line) && (isStart(next) || isLevel(next))))
      && (isLevel(next) || caps || first || !lines[i - 1] || !para.length || next.length > 40)
      && !LABEL.test(line) && !/^(?:STR|DEX)\b.*\b(?:CON|INT)\b/.test(line) && !/^\d+$/.test(line)) {
      flush();
      const name = caps ? line.toLowerCase().replace(/(^|[\s-])(\p{L})/gu, (_, a, b) => a + b.toUpperCase()).replace(/ (Of|The|And|A|In|To|With|For)(?= )/g, (m) => m.toLowerCase()) : line;
      out.push({ t: 'h', level: first ? 1 : caps ? 6 : 7, text: name });
      first = false;
      continue;
    }
    first = false;
    if (line.startsWith('\u2022')) flush();
    para.push(line);
    // In a stat block or a spell each line is one of its own.
    if (LABEL.test(line)
      || (line.length < 48 && /^(?:STR\b|\d+ \([+-])/.test(line)) || (out.at(-1)?.t === 'h' && para.length === 1 && line.length < 90 && /^(?:Tiny|Small|Medium|Large|Huge|Gargantuan|Wondrous|Weapon|Arm|Ring|Potion|Rod|Staff|Wand|\d\w\w-level|Level \d)/i.test(line))) flush();
  }
  flush();
  return out;
}
