/**
 * MISREAD - ordinary words that are not spelled right: "tbe" for "the".
 *
 * A reading program that takes one letter for another does so in every word,
 * and a line end can join two. This looks up each word of a text in a list of
 * English words (data/words.json) and says what a wrong one was meant to be.
 * Names are the work of core/spellings.js, and stay out of this.
 *
 * misread(texts, right) answers [{ from, to, n, pages, says, sure }], the
 * commonest first. A word that is not in the list and is like none that is in
 * the book is left alone: an adventure makes up words of its own. `sure` is
 * true where the way it differs is a known one, the right word is met much
 * more often, and no other word is as near. A word that has a capital wherever
 * it stands may be a name ("Toby" is not "To by"), so that is asked about.
 */

import { SMALL, linesOf } from './spellings.js';

export const MOST_WORDS = 400;

/* What is read for what, both ways. */
const PAIRS = [['h', 'b'], ['e', 'c'], ['h', 'li'], ['m', 'rn'], ['d', 'cl'], ['i', 'l'], ['l', 't'], ['i', 't'], ['n', 'u'], ['w', 'vv'], ['u', 'ii'],
  ['h', 'n'], ['o', 'c'], ['f', 't'], ['m', 'in'], ['g', 'q'], ['y', 'v'], ['t', 'r'], ['l', '1'], ['i', '1'], ['o', '0'], ['l', '|'], ['s', '5'], ['ff', 'f'], ['fi', 'f'], ['fl', 'f'], ['ll', 'u']];
const UNITS = 'ft gp sp cp ep pp lb lbs hp ac dc xp cr npc npcs pc pcs dm str dex con int wis cha arcana lt al st mr mrs ms dr sr jr'.split(' ');
/* No name begins like this: "Tbe", "Tliat", "Wben". Any other word that always has a capital may be somebody. */
const NO_NAME = /^(?:tb|tli|tii|wb|wli|wii|vv)|[\d|]/;
const LETTERS = 'abcdefghijklmnopqrstuvwxyz';
const WORD = /[\p{L}\p{N}|]+(?:['\u2019]\p{L}+)?/gu;

const DICE = new Set([2, 3, 4, 6, 8, 10, 12, 20, 100]);
/** What "ld4", "Id6" or "2dlO" is, or null. A letter that stands for a one or a nought is misread so all through a book. */
function diceOf(w) {
  const to = w.replace(/[lI|i]/g, '1').replace(/[oO]/g, '0');
  const m = to !== w && (/\d/.test(w) || w.length > 3) && /^([1-9]\d?)?d(\d+)$/.exec(to);
  return m && DICE.has(Number(m[2])) ? to : null;
}

/** The words `w` may have been, each with how far it is: 0 a known misreading, 1 a slip of the pen, 2 any other letter. */
function nearTo(w, there) {
  const found = new Map();
  const add = (word, far) => { if (word !== w && there(word) && !(found.get(word) <= far)) found.set(word, far); };
  for (const [a, b] of PAIRS) {
    for (const [x, y] of [[a, b], [b, a]]) {
      if (w.length < 4 && y.length > 1 && y[0] === 'f') continue;
      for (let i = w.indexOf(x); i >= 0; i = w.indexOf(x, i + 1)) {
        const once = w.slice(0, i) + y + w.slice(i + x.length);
        add(once, 0);
        // The same letter is misread twice in a word: "tliat's wliat".
        const again = once.indexOf(x, i + y.length);
        if (again > 0) add(once.slice(0, again) + y + once.slice(again + x.length), 0);
      }
    }
  }
  if (/[\d|]/.test(w)) return found;
  for (let i = 0; i < w.length; i += 1) {
    if (i + 1 < w.length) add(w.slice(0, i) + w[i + 1] + w[i] + w.slice(i + 2), 1);
    if (w[i] === w[i + 1]) add(w.slice(0, i) + w.slice(i + 1), 1);
    add(w.slice(0, i) + w[i] + w.slice(i), 1);
  }
  if (w.length < 5) return found;
  for (let i = 0; i <= w.length; i += 1) {
    if (i < w.length) add(w.slice(0, i) + w.slice(i + 1), 2);
    for (const c of LETTERS) {
      add(w.slice(0, i) + c + w.slice(i), 2);
      if (i < w.length) add(w.slice(0, i) + c + w.slice(i + 1), 2);
    }
  }
  return found;
}

const cased = (like, word) => (like.length > 1 && like === like.toUpperCase() ? word.toUpperCase() : /^\p{Lu}/u.test(like) ? word[0].toUpperCase() + word.slice(1) : word);

/**
 * `texts` is [{ text, page }]. `right` is a Set of the words that are spelled
 * right, in small letters, `known` are names of the rules, and `not` the words the DM said
 * are right.
 */
export function misread(texts, right, { not = [], known = [] } = {}) {
  const met = new Map();        // in small letters -> { n, forms: written -> { n, pages, says }, low, inside }
  const mine = new Set([...not, ...UNITS, ...known.flatMap((name) => name.toLowerCase().split(/[^a-z]+/).flatMap((w) => [w, `${w}s`]))]);
  const heads = new Set();      // the words of titles: a monster or a person has one
  let odd = 0;
  for (const { said, page, title } of linesOf(texts)) {
    const found = [...said.matchAll(WORD)];
    if (title) { for (const [w] of found) heads.add(w.toLowerCase()); continue; }
    found.forEach((m, i) => {
      const [text] = m;
      const low = text.toLowerCase();
      if (!/\p{L}/u.test(low)) return;
      const it = met.get(low) || { n: 0, forms: new Map(), small: 0, inside: 0 };
      met.set(low, it);
      it.n += 1;
      if (/^\p{Ll}/u.test(text)) it.small += 1; else if (i) it.inside += 1;
      const form = it.forms.get(text) || { n: 0, pages: new Set(), says: said.slice(Math.max(0, m.index - 34), m.index + text.length + 34).trim() };
      it.forms.set(text, form);
      form.n += 1;
      if (page) form.pages.add(page);
    });
  }
  const count = (w) => met.get(w)?.n || 0;
  // Only what the book itself says somewhere, or one of the smallest words, is offered.
  const there = (w) => right.has(w) && (count(w) > 0 || SMALL.has(w));
  const out = [];
  for (const [low, it] of met) {
    // "Dl2" with a capital may be a room.
    if (!mine.has(low) && !right.has(low) && diceOf(low) && [...it.forms.keys()].every((w) => w.includes('d'))) {
      const dice = diceOf(low);
      for (const [from, f] of it.forms) out.push({ from, to: dice, n: f.n, pages: [...f.pages].sort((a, b) => a - b), says: f.says, sure: true, word: true });
      continue;
    }
    if (right.has(low) || mine.has(low) || /['\u2019]/.test(low) || low.length < 2 || /[^a-z\d|]/.test(low)) continue;
    if (/[\d|]/.test(low) && (!/[a-z].*[a-z]|[a-z][01|]$|^[01|][a-z]$/.test(low) || /^\d*d\d+$|^\d+(?:st|nd|rd|th|d|ft|gp|sp|cp|ep|pp|lb|lbs|am|pm|[a-c]|x|s|h|k)$|^[a-z]\d+[a-z]?$/.test(low))) continue;
    const name = !it.small;
    if (it.small) odd += 1;
    // With a capital inside a sentence it is a name.
    if (name && (it.inside || (heads.has(low) && !NO_NAME.test(low)))) continue;
    const near = [...nearTo(low, there)].filter(([w]) => !name || SMALL.has(w))
      .sort((a, b) => a[1] - b[1] || count(b[0]) - count(a[0]) || a[0].localeCompare(b[0]));
    let to = '';
    let sure = false;
    if (near.length && !(near[0][1] === 2 && it.n * 3 > count(near[0][0]))) {
      const [[word, far], next] = near;
      to = word;
      sure = far < 2 && (count(word) >= Math.max(3, it.n * 3) || (far === 0 && SMALL.has(word) && count(word) >= it.n)) && (!next || next[1] > far || count(next[0]) * 3 <= count(word)) && (SMALL.has(word) || low.length > (far ? 3 : 2));
      if (name && !NO_NAME.test(low)) sure = false;
      // A word that is there again and again, and only near another, is one of the book's own.
      if (!sure && it.n > 2) continue;
    } else if (low.length > 3 && !/[\d|]/.test(low) && !(name && it.n > 2)) {
      for (let i = 1; i < low.length && !to; i += 1) {
        const [a, b] = [low.slice(0, i), low.slice(i)];
        if (SMALL.has(a) && SMALL.has(b) && (a.length > 1 || b.length > 2) && b.length > 1) { to = `${a} ${b}`; sure = !name; }
      }
    }
    if (!to) continue;
    for (const [from, f] of it.forms) out.push({ from, to: cased(from, to), n: f.n, pages: [...f.pages].sort((a, b) => a - b), says: f.says, sure, word: true });
  }
  // More than a third of its words unknown: the book is in another language, and nothing can be said of it.
  if (met.size > 60 && odd * 3 > met.size) return [];
  return out.sort((a, b) => Number(b.sure) - Number(a.sure) || b.n - a.n || a.from.localeCompare(b.from)).slice(0, MOST_WORDS);
}
