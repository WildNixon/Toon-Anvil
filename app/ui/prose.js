/**
 * PROSE - a text as a book prints it: paragraphs, lists, tables, and the light
 * Markdown and the links md() in core/store.js draws. Everything goes through
 * md(), which escapes it first, so words out of a stranger's PDF stay words.
 */

import { el, md } from '../core/store.js';

const cells = (line) => line.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
const inside = (text) => md(text).replace(/^<p>|<\/p>$/g, '');

function table(lines) {
  const rule = lines.length > 1 && /^[\s|:-]+$/.test(lines[1]);
  const row = (line, tag) => el('tr', {}, cells(line).map((c) => el(tag, { html: inside(c) })));
  return el('div', { class: 'prose-table' }, el('table', {}, rule ? el('thead', {}, row(lines[0], 'th')) : null,
    el('tbody', {}, lines.slice(rule ? 2 : 0).map((l) => row(l, 'td')))));
}

/** The nodes of a text. */
export function prose(text) {
  const out = [];
  for (const block of String(text ?? '').split(/\n{2,}/)) {
    const lines = block.split('\n').filter((l) => l.trim());
    if (!lines.length) continue;
    if (lines.every((l) => l.trim().startsWith('|'))) out.push(table(lines));
    else if (lines.every((l) => /^\s*- /.test(l))) out.push(el('ul', {}, lines.map((l) => el('li', { html: inside(l.replace(/^\s*- /, '')) }))));
    else out.push(el('p', { html: inside(lines.join('\n')) }));
  }
  return out;
}
