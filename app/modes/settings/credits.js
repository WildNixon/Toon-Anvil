/**
 * CREDITS - whose work ships with the app, and on what terms.
 *
 * The words are the ones of ATTRIBUTION.md, NOTICE and LICENSE beside the app,
 * read when somebody opens this, so there is one text and not two. The notice
 * the rules' own licence asks for stands here as well: it has to be seen with
 * no server too, and tests/test_holes.py holds it to the file.
 */

import { el } from '../../core/store.js';
import { serverBase } from '../../core/db.js';

export const RULES_NOTICE = 'This work includes material from the System Reference Document 5.2.1 ("SRD 5.2.1") '
  + 'by Wizards of the Coast LLC, available at <https://www.dndbeyond.com/srd>. '
  + 'The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at '
  + '<https://creativecommons.org/licenses/by/4.0/legalcode>.';

const FILES = ['ATTRIBUTION.md', 'NOTICE', 'LICENSE'];
const INLINE = /`([^`]+)`|\*\*([\s\S]+?)\*\*|\*([^*\n]+)\*|\[([^\]]+)\]\(([^)\s]+)\)|<(https?:\/\/[^>\s]+)>/g;

const away = (url, name) => el('a', { href: url, target: '_blank', rel: 'noopener noreferrer' }, name);

/** The nodes of a line: bold, slanted, code, and the links that lead out of the app. */
function inline(text) {
  const out = [];
  let at = 0;
  for (const m of text.matchAll(INLINE)) {
    out.push(text.slice(at, m.index));
    at = m.index + m[0].length;
    if (m[1]) out.push(el('code', {}, m[1]));
    else if (m[2]) out.push(el('strong', {}, ...inline(m[2])));
    else if (m[3]) out.push(el('em', {}, m[3]));
    else if (m[6]) out.push(away(m[6], m[6]));
    else out.push(/^https?:/.test(m[5]) ? away(m[5], m[4]) : m[4]);
  }
  return [...out, text.slice(at)].filter((x) => x !== '');
}

const cells = (line) => line.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());

/** The Markdown of ATTRIBUTION.md as nodes: headings, tables, lists, quotes and paragraphs. */
export function nodesOf(text) {
  const joined = (lines) => lines.map((l) => l.trim()).join(' ');
  return String(text).replace(/\r/g, '').split(/\n{2,}/).map((block) => block.split('\n').filter((l) => l.trim())).filter((lines) => lines.length)
    .map((lines) => {
      const head = /^(#+) (.*)$/.exec(lines[0]);
      if (head) return el(head[1].length > 2 ? 'h5' : 'h4', {}, ...inline(head[2]));
      if (lines[0].startsWith('|')) {
        const row = (line, tag) => el('tr', {}, cells(line).map((c) => el(tag, {}, ...inline(c))));
        return el('div', { class: 'prose-table' }, el('table', {}, el('thead', {}, row(lines[0], 'th')), el('tbody', {}, lines.slice(2).map((l) => row(l, 'td')))));
      }
      if (lines[0].startsWith('>')) return el('blockquote', {}, ...inline(joined(lines.map((l) => l.replace(/^>\s?/, '')))));
      if (lines[0].startsWith('- ')) {
        const items = [];
        for (const l of lines) { if (l.startsWith('- ')) items.push([l.slice(2)]); else items.at(-1).push(l); }
        return el('ul', {}, items.map((i) => el('li', {}, ...inline(joined(i)))));
      }
      return el('p', {}, ...inline(joined(lines)));
    });
}

const read = async (name) => {
  const res = await fetch(`${serverBase()}/${name}`);
  if (!res.ok || /html/.test(res.headers.get('Content-Type') || '')) throw new Error(name);
  return res.text();
};

let open = false;
let texts = null;          // once read: they change with the app, and never while it is open

export function creditsPanel() {
  const panel = el('div', { class: 'panel rivets', id: 'credits' }, el('span', { class: 'lvl' }, 'Credits'),
    el('h3', {}, 'Whose work this is'), el('p', { class: 'credits-rules' }, ...inline(RULES_NOTICE)));
  const more = el('details', { class: 'more', open }, el('summary', {}, 'Every licence and every maker'));
  const fill = async () => {
    open = more.open;
    if (!open || (texts && more.children.length > 1)) return;
    more.querySelector('.credits-text')?.remove();      // it could not be read the last time
    const box = el('div', { class: 'credits-text', role: 'status' }, texts ? '' : 'Reading...');
    more.append(box);
    try {
      texts ||= await Promise.all(FILES.map(read));
      const [credits, notice, licence] = texts;
      box.replaceChildren(...nodesOf(credits), el('h4', {}, 'Notice'), el('pre', {}, notice.trim()),
        el('details', { class: 'more' }, el('summary', {}, 'The licence of the code, whole'), el('pre', {}, licence.trimEnd())));
    } catch {
      box.textContent = 'The list could not be read just now. It is also in the app\'s folder, in ATTRIBUTION.md.';
    }
    box.removeAttribute('role');
  };
  more.addEventListener('toggle', fill);
  if (open) fill();
  panel.append(more);
  return panel;
}
