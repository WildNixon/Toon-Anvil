/**
 * The one way in for everything a person brings (dropped, chosen, pasted, or
 * found in the inbox): letters in, results out. A page runs only in the
 * sandbox of scraper.js.
 */

import { cardsIn } from './item-cards.js';
import { parseMagicItem } from './parse-content.js';
import { decode, fromMarkdown, fromPage, fromText, plain } from './blocks.js';
import { findClass, understand, whyNothing } from './reader.js';
import { fromJson } from './read-json.js';
import { extract } from './ingest.js';
import { scrape } from './scraper.js';
import { shallow } from './shallow.js';

export const READS = /\.(html?|xhtml|md|markdown|mdown|txt|text|json|pdf)$/i;
export const ACCEPT = '.html,.htm,.xhtml,.md,.markdown,.txt,.json,.pdf';

/** What to do with a file that is not read here. */
const INSTEAD = {
  doc: 'In Word choose Save As, then "Web Page, Filtered" or PDF', docx: 'In Word choose Save As, then "Web Page, Filtered" or PDF', odt: 'Save it as HTML or PDF first', rtf: 'Save it as HTML or PDF first',
  pages: 'Export it as PDF first', epub: 'Save it as PDF first', mht: 'Save the page as "Web page, complete" instead', mhtml: 'Save the page as "Web page, complete" instead',
  zip: 'Unpack it first, then choose the folder', rar: 'Unpack it first, then choose the folder', '7z': 'Unpack it first, then choose the folder',
  png: 'A picture has no words to read. Copy the text and paste it', jpg: 'A picture has no words to read. Copy the text and paste it', jpeg: 'A picture has no words to read. Copy the text and paste it', webp: 'A picture has no words to read. Copy the text and paste it',
};
export const insteadOf = (name) => INSTEAD[/\.(\w+)$/.exec(name)?.[1]?.toLowerCase()] || null;

/** By what is in it. The name is only a hint: people save a page as .txt and Markdown as .html. */
export function kindOfText(name, text) {
  const head = String(text).slice(0, 4000).trim();
  if (/^[[{]/.test(head) && !/^\{\{/.test(head) && (/\.json$/i.test(name) || /^[[{]\s*["{[\]}]/.test(head))) return 'json';
  if (/\.json$/i.test(name)) return 'json';
  const tags = (head.match(/<\/?(?:html|body|head|p|h[1-6]|table|ul|ol|li|br|article|section|b|strong|span|dl|dt|meta|!doctype)\b[^>]*>/gi) || []).length;
  const marks = (text.slice(0, 20000).match(/^\s{0,3}(?:>\s*)?#{1,6}\s*\S|^\s*\*{2,3}[^*\n]+\*{2,3}|^\\page|^\{\{|^\|.*\|\s*$/gm) || []).length;
  if (/<!doctype html|<html|<body/i.test(head)) return 'html';
  if (marks >= 2 || /\.(md|markdown|mdown)$/i.test(name)) return 'markdown';
  if (tags >= 2) return 'html';
  return marks ? 'markdown' : /\.x?html?$/i.test(name) ? 'html' : 'text';
}

const MOST = 12e6;

/** How well a reading went, to choose between two of the same page. */
const worth = (results) => results.reduce((n, r) => n + (r.brew ? r.brew.features.length * 2 + r.brew.features.filter((f) => !f._guess).length : 3), 0);

async function readPage(raw, meta) {
  const inert = new DOMParser().parseFromString(raw, 'text/html');
  const said = (doc, title) => [plain(doc.querySelector('meta[property="og:title"]')?.getAttribute('content') || ''), plain(title || doc.title || '')];
  const read = (doc, title) => {
    const blocks = fromPage(doc);
    return { blocks, results: understand(blocks, { ...meta, off: blocks.off, titles: said(inert, title) }) };
  };
  const still = read(inert);
  // A page may build itself with a script. One with none need not wait for it.
  if (!/<script\b/i.test(raw)) return still;
  const ran = await scrape(raw);
  // Pages made in our own shape say more than any guess: a badge for the level, a class on each part.
  if (ran.doc.querySelector('.lvl, .lvl-badge')) {
    const boxed = extract(ran.doc, { filename: meta.filename, title: ran.title, raw });
    if (boxed.features.length) return { blocks: still.blocks, results: [ours(boxed, ran.doc)] };
  }
  const live = ran.ranScripts ? read(ran.doc, ran.title) : still;
  const best = worth(live.results) > worth(still.results) ? live : still;
  return ran.ranScripts ? best : { ...best, slow: true };
}

/** A page in our own shape, with the class found in all of it when its badges do not say. */
function ours(brew, doc) {
  const text = plain(doc.body?.textContent || '');
  const got = brew.class ? { class: brew.class, sure: true } : findClass({ title: brew.name, head: text.slice(0, 900), all: text, file: brew.sourceFile || '' });
  return { kind: 'subclass', brew: { ...brew, kind: 'subclass', class: got.class, adapter: 'html', _classSure: got.sure } };
}

/** One card as understand() gives a found thing, with its text to read again as another kind. */
function itemOf(card, meta) {
  const text = [card.name, card.typeLine, ...card.body].join('\n');
  const { record, missing, ok } = parseMagicItem(text, { name: card.name, source: meta.filename ? { document: meta.filename } : null });
  return { kind: 'magic-item', name: record.name, record, missing, ok, _part: { blocks: fromText(text), meta } };
}

/**
 * @param {string} name  the file's name, or '' for pasted words
 * @param {string|ArrayBuffer} content
 * @returns {Promise<{ name, results: object[], why: string|null, note: string|null }>}
 */
export async function readBrought(name, content) {
  // Pictures inside a saved page are most of its letters, and none of its words.
  let raw = (typeof content === 'string' ? content : decode(content)).replace(/data:[\w/+.-]+;base64,[A-Za-z0-9+/=]{200,}/g, 'data:,');
  const meta = { filename: name || null };
  if (!raw.trim()) return { name, results: [], why: 'It is empty.', note: null };
  if (/^%PDF-/.test(raw)) return { name, results: [], why: 'It is a PDF with another name. Give it the ending .pdf and bring it again.', note: null };
  if (/[\u0000-\u0008]/.test(raw.slice(0, 2000))) {
    return { name, results: [], why: `It is not a text. ${insteadOf(name) || 'Open it in the program it was made with and save it as HTML, text or PDF'}.`, note: null };
  }
  if (raw.length > MOST) return { name, results: [], why: 'It has more than 12 million letters, which is more than a whole shelf of books. Take out the part you want and bring that.', note: null };
  const kind = kindOfText(name || '', raw);
  meta.adapter = kind;
  let got;
  if (kind === 'html') {
    raw = shallow(raw);
    if (raw === null) return { name, results: [], why: 'Its parts stand in each other thousands deep, and a browser cannot read that. Copy the text and paste it.', note: null };
  }
  if (kind === 'json') got = fromJson(raw, meta);
  else if (kind === 'html') {
    got = await readPage(raw, meta);
    // Badges and boxes without a script are in our own shape too.
    if (!/<script\b/i.test(raw)) {
      const doc = new DOMParser().parseFromString(raw, 'text/html');
      const boxed = doc.querySelector('.lvl, .lvl-badge') ? extract(doc, { filename: name, title: doc.title, raw }) : null;
      if (boxed?.features.length) got = { ...got, results: [ours(boxed, doc)] };
    }
  } else {
    const { cards, before } = kind === 'text' ? cardsIn(raw) : { cards: [], before: raw };
    const blocks = !before ? [] : kind === 'markdown' ? fromMarkdown(before) : fromText(before);
    got = { blocks, results: [...(blocks.length && (!cards.length || before.length > 400) ? understand(blocks, meta) : []), ...cards.map((c) => itemOf(c, meta))] };
  }
  const results = got.results || [];
  for (const r of results) if (r.brew && !r.brew.sourceFile) r.brew.sourceFile = name || 'pasted text';
  return { name, results, why: results.length ? null : got.why || whyNothing(got.blocks || [], meta),
    note: got.slow ? 'The page has scripts that did not finish in time, so what they build may be missing.' : null };
}

