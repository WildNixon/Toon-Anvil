/**
 * THE RULES A BOOK BRINGS OF ITS OWN, on their way to the table. The reader of
 * PDFs files them (tools/pdf_rules.py), and none is ever switched on by that.
 *
 * What the DM said of one is in their own record, `rules-dm`, which no player
 * is sent or told of:
 *
 *   books   { <key>: { did: 'app' | 'own' | 'not', rule, title, page, book } }
 *
 *   app   it is a rule the app has: that one names the book, and nothing is switched
 *   own   the DM made a rule out of it
 *   not   it is no rule for this table, and is not asked about again
 *
 * Nothing here draws, and no words of a book are kept here: they are read from
 * the book when somebody asks for them.
 */

const words = (s) => String(s || '').toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[\u2018\u2019']s\b/g, '').replace(/[\u2018\u2019']/g, '')
  .split(/[^a-z0-9]+/).filter(Boolean);
/** One word however many there are of it: "attacks" is "attack". */
const one = (w) => (w.length > 3 && /[^s]s$/.test(w) ? w.slice(0, -1) : w);
const SMALL = new Set(['a', 'an', 'and', 'or', 'the', 'of', 'to', 'in', 'on', 'at', 'for', 'with', 'by', 'as', 'your', 'their', 'its', 'new', 'optional', 'option',
  'variant', 'alternate', 'alternative', 'house', 'homebrew', 'rule', 'ruling', 'system', 'mechanic', 'additional', 'special', 'expanded', 'revised', 'using', 'more', 'general', 'basic']);
const bare = (s) => words(s).map(one).filter((w) => !SMALL.has(w));

/** The words a rule of the app is known by. `also` holds loose ones for the search ("good", "draw"): a short one is no name. */
const callsOf = new WeakMap();
function calls(rule) {
  if (!callsOf.has(rule)) callsOf.set(rule, { name: bare(rule.name), also: (Array.isArray(rule.also) ? rule.also : []).map(bare).filter((w) => w.length > 1 || (w[0] || '').length > 6) });
  return callsOf.get(rule);
}
const holds = (title, name) => name.length > 0 && name.every((w) => title.includes(w));

/**
 * The rule of the app that a title most likely means, or null. The title has to
 * be little more than its name ("Flanking", "Instant Madness"), or one of its
 * other names and nothing else. A wrong guess is worse than none: the DM picks
 * from the whole list. It is a question to them and decides nothing.
 */
export function looksLike(title, rules) {
  const said = bare(title);
  if (!said.length || (said.includes('condition') && said.length > 1)) return null;     // "New Condition: Frostbound" is one more, and not the rule about them
  let best = null;
  for (const r of rules) {
    if (r.own || r.lock === 'always') continue;
    const { name, also } = calls(r);
    const over = said.length - name.length;
    const at = holds(said, name) && over <= (name.length > 1 ? 2 : 1) ? 10 - over
      : also.some((w) => w.length === said.length && holds(said, w)) ? 6 + (name.some((w) => said.includes(w)) ? 1 : 0) : 0;
    if (at > (best?.at || 0)) best = { at, rule: r };
  }
  return best?.rule || null;
}

/** The first `most` letters, and never half of one: a sign outside the common ones is two in a row, and no server takes one of them alone. */
export const cut = (s, most) => String(s).slice(0, most).replace(/[\ud800-\udbff]$/, '');

/** A name for one rule of one book that a second reading of the book does not change. */
export const keysOf = (book, rows) => {
  const seen = new Map();
  return rows.map((r) => {
    const name = cut(`${book}|${r.page ?? ''}|${words(r.title).join(' ')}`, 200);
    const n = (seen.get(name) || 0) + 1;
    seen.set(name, n);
    return n > 1 ? `${name}|${n}` : name;
  });
};

/** The books on the shelf that bring rules: [{ book, name, n }]. `shelf` is what GET /api/shelf says. */
export const booksWithRules = (shelf) => Object.values(shelf?.categories || {}).flat()
  .filter((b) => b?.document && Number(b.written?.rule) > 0)
  .map((b) => ({ book: b.document, name: String(b.name || b.document).replace(/\.pdf$/i, ''), n: Number(b.written.rule) }))
  .sort((a, b) => a.name.localeCompare(b.name));

/** The text of one as it stands in the book, without the marks of the reader, for the form. Cut at the end of a sentence. */
export function wordsFor(text, most) {
  const all = String(text || '').replace(/\*\*|__/g, '').replace(/[ \t]+/g, ' ').replace(/\n{3,}/g, '\n\n').trim();
  if (all.length <= most) return all;
  const at = cut(all, most);
  const end = Math.max(...['. ', '.\n', '! ', '? '].map((x) => at.lastIndexOf(x)));
  return (end > most / 2 ? at.slice(0, end + 1) : at).trim();
}
