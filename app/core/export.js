/**
 * Turning the log into something that leaves the app.
 *
 * Both record screens export: a player's Chronicle hands the DM a list of
 * hooks, and the DM's Story keeps the whole campaign. The words differ; how
 * they become a file is here once.
 */

import { el, esc, toast } from './store.js';

/** A quoted passage, however many lines it was written on. */
export const quote = (text) => String(text || '').split('\n').map((l) => `> ${l}`).join('\n');

/** Minimal markdown renderer, sufficient for the exports we generate. */
export function mdToHtml(mdText) {
  return esc(mdText)
    .replace(/^### (.*)$/gm, '<h3>$1</h3>')
    .replace(/^## (.*)$/gm, '<h2>$1</h2>')
    .replace(/^# (.*)$/gm, '<h1>$1</h1>')
    .replace(/^&gt; (.*)$/gm, '<blockquote>$1</blockquote>')
    .replace(/^- (.*)$/gm, '<li>$1</li>')
    .replace(/(<li>[\s\S]*?<\/li>)(?!\s*<li>)/g, '<ul>$1</ul>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[\s(])_(.+?)_(?=$|[\s).,])/gm, '$1<em>$2</em>')
    .replace(/`(.+?)`/g, '<code>$1</code>')
    .replace(/^---$/gm, '<hr>')
    .replace(/\n{2,}/g, '\n<p></p>\n');
}

const page = (title, md) => `<!doctype html><html><head><meta charset="utf-8">
<title>${esc(title)}</title>
<style>
 body{font-family:Georgia,serif;max-width:760px;margin:40px auto;padding:0 20px;
      line-height:1.6;color:#1c2124}
 h1,h2,h3{font-family:'Arial Black',Impact,sans-serif;text-transform:uppercase;
          letter-spacing:-.01em}
 h1{border-bottom:6px solid #1c2124;padding-bottom:8px}
 h2{color:#b84a16;margin-top:32px}
 blockquote{border-left:3px solid #b84a16;margin:0;padding-left:16px;font-style:italic}
 code{font-family:Consolas,monospace;font-size:.85em;color:#3a4247}
 li{margin-bottom:.35em}
 @media print{body{margin:0}}
</style></head><body>
${mdToHtml(md)}
</body></html>`;

/**
 * Save a record as a file: 'md', 'html' (printable) or 'json'.
 * `markdown` and `data` are functions, so only the one asked for is built.
 */
export function saveRecord(format, { title, name, markdown, data }) {
  const [type, text] = {
    json: () => ['application/json', JSON.stringify(data(), null, 2)],
    html: () => ['text/html', page(title, markdown())],
    md: () => ['text/markdown', markdown()],
  }[format]();
  const base = String(name || 'record').replace(/[^\p{L}\p{N}]+/gu, '-')
    .replace(/^-|-$/g, '').toLowerCase() || 'record';
  const filename = `${base}.${format}`;
  const a = el('a', { href: URL.createObjectURL(new Blob([text], { type })), download: filename });
  a.click();
  URL.revokeObjectURL(a.href);
  toast(`Exported ${filename}`, 'ok');
}
