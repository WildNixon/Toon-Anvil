/**
 * A page a browser can read in a blink. Tags inside tags by the thousand make
 * the browser's own parser take minutes, so the letters are looked at first.
 */

const TAG = /<(\/?)([a-z][\w:-]*)[^<>]*>/gi;
// These close themselves, or are left open on half the old pages there are.
const FLAT = new Set(('area base br col embed hr img input link meta param source track wbr p li dt dd tr td th thead tbody tfoot option optgroup rt rp '
  + 'html head body path use circle rect line polygon polyline').split(' '));
const MOST = 1000;

/** How deep the tags stand in each other, by the letters alone. */
export function depthOf(html) {
  let deep = 0;
  let most = 0;
  for (const [all, close, name] of html.matchAll(TAG)) {
    if (FLAT.has(name.toLowerCase()) || all.endsWith('/>')) continue;
    deep = close ? Math.max(0, deep - 1) : deep + 1;
    if (deep > most) most = deep;
  }
  return most;
}

const KEEP = /^(?:h[1-6]|p|br|hr|li|dt|dd|tr|td|th|table|b|strong|i|em)$/i;
const BREAKS = /^(?:div|section|article|blockquote|main|center|details|summary|ul|ol|dl)$/i;

/**
 * The page as it is, or with only its headings, texts and tables when it is too
 * deep. Null when there is no reading it even so.
 */
export function shallow(html) {
  if (depthOf(html) <= MOST) return html;
  const off = /<(script|style)\b/gi;
  let out = '';
  let from = 0;
  for (let m = off.exec(html); m; m = off.exec(html)) {
    out += html.slice(from, m.index);
    const end = html.indexOf(`</${m[1]}`, m.index);
    from = end < 0 ? html.length : end;
    off.lastIndex = from;
    if (end < 0) break;
  }
  out += html.slice(from);
  out = out.replace(TAG, (all, close, name) => (KEEP.test(name) ? `<${close}${name}>` : BREAKS.test(name) ? '<br>' : ''));
  return depthOf(out) <= MOST ? out : null;
}
