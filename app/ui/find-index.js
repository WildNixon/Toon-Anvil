/**
 * FIND, the part with no screen: entries in, the best matches out.
 *
 * An entry is { group, id, name, about?, text?, hidden?, small? }. `text` is a
 * string, or a function that gives it, so that nothing is joined before it is
 * asked for. A name that starts with what was typed comes first, then one that
 * holds it, then a text that does, and last, when nothing fits, names a small
 * slip away. `small` is an entry worth less than its neighbours: one roll of
 * the thousands in the record.
 */

/** As it is compared: no capitals, no accents, one kind of apostrophe. */
export function fold(s) {
  const low = String(s ?? '').toLowerCase();
  if (!/[^\x20-\x7e\s]/.test(low)) return low;
  return low.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[\u2018\u2019]/g, "'");
}

const LETTER = /[\p{L}\p{N}]/u;
const wordsOf = (s) => s.split(/[^\p{L}\p{N}']+/u).filter(Boolean);

/** Are they `most` slips apart or fewer? A slip is a letter wrong, missing, extra or swapped. */
export function near(a, b, most) {
  if (Math.abs(a.length - b.length) > most) return false;
  let before = null;
  let last = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i += 1) {
    const row = [i];
    let least = i;
    for (let j = 1; j <= b.length; j += 1) {
      let n = Math.min(last[j] + 1, row[j - 1] + 1, last[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) n = Math.min(n, before[j - 2] + 1);
      row.push(n);
      if (n < least) least = n;
    }
    if (least > most) return false;
    before = last;
    last = row;
  }
  return last[b.length] <= most;
}

/** A word being typed is near a name's word, or near the start of a longer one. */
function slip(typed, word) {
  if (typed.length < 4) return false;
  const most = typed.length < 8 ? 1 : 2;
  return near(typed, word, most) || (word.length > typed.length && near(typed, word.slice(0, typed.length), most));
}

const TEXT = 5;      // the scores below this are names; one more is the middle of a word
const SLIP = 7;
const nameFold = (e) => (e.nameFold ??= fold(e.name));
const textFold = (e) => (e.textFold ??= fold(typeof e.text === 'function' ? e.text() : e.text));

/** 0 is the very name; -1 is no match. */
function score(e, typed, words, names) {
  const name = nameFold(e);
  const at = name.indexOf(typed);
  if (at === 0) return name.length === typed.length ? 0 : 1;
  if (at > 0 && !LETTER.test(name[at - 1])) return 2;
  if (typed.length < 2) return -1;
  if (at > 0) return 3;
  if (names) return words.every((w) => name.includes(w)) ? 4 : -1;
  let fit = 4;
  for (const w of words) {
    if (name.includes(w)) continue;
    if (!e.text) return -1;
    const text = textFold(e);
    const i = text.indexOf(w);
    if (i < 0) return -1;
    fit = Math.max(fit, i === 0 || !LETTER.test(text[i - 1]) || text.includes(` ${w}`) ? TEXT : TEXT + 1);
  }
  return fit;
}

export function makeFinder(order) {
  const groups = new Map(order.map((g) => [g, []]));
  const loose = new Set();      // groups whose names are sentences: no slips there
  let vocabulary = null;        // word of a name -> the entries it is in

  function slips(words) {
    if (!vocabulary) {
      vocabulary = new Map();
      for (const [g, list] of groups) {
        if (loose.has(g)) continue;
        for (const e of list) for (const w of wordsOf(nameFold(e))) {
          if (!vocabulary.has(w)) vocabulary.set(w, new Set());
          vocabulary.get(w).add(e);
        }
      }
    }
    let left = null;
    for (const typed of words) {
      const fit = new Set();
      for (const [w, list] of vocabulary) {
        if (w.includes(typed) || slip(typed, w)) for (const e of list) if (!left || left.has(e)) fit.add(e);
      }
      left = fit;
      if (!left.size) break;
    }
    return left || new Set();
  }

  return {
    /** The entries of one group, best first where they are equally good. */
    set(group, entries, { sentences = false } = {}) {
      groups.set(group, entries);
      if (sentences) loose.add(group);
      else vocabulary = null;
    },
    of: (group) => groups.get(group) || [],
    /** Fold the texts before anybody types. `rest()` lets the screen go on. */
    async warm(rest) {
      let n = 0;
      for (const list of [...groups.values()]) {
        for (const e of list) {
          if (e.textFold !== undefined || !e.text) continue;
          n += textFold(e).length;
          // eslint-disable-next-line no-await-in-loop
          if (n > 200000) { n = 0; if (await rest() === false) return; }
        }
      }
    },
    /** { total, groups: [{ group, total, hits }] }, the best group first.
        `only` is the groups to look in, and then only in their names. */
    search(text, { most = 5, all = null, only = null } = {}) {
      const typed = fold(text).trim().replace(/\s+/g, ' ');
      if (!typed) return { total: 0, groups: [] };
      const words = typed.split(' ');
      const found = new Map();
      let any = false;
      for (const [group, list] of groups) {
        if (only && !only.includes(group)) continue;
        const piles = [];
        for (const e of list) {
          const s = score(e, typed, words, only);
          if (s < 0) continue;
          const at = 2 * s + (e.small ? 1 : 0);
          (piles[at] ??= []).push(e);
          if (!loose.has(group)) any = true;
        }
        if (piles.length) found.set(group, piles);
      }
      if (!any) {
        for (const e of slips(words)) {
          if (only && !only.includes(e.group)) continue;
          const piles = found.get(e.group) || [];
          (piles[2 * SLIP] ??= []).push(e);
          found.set(e.group, piles);
        }
      }
      const out = [...found].map(([group, piles]) => {
        const kept = piles.map((p, i) => [i, p]).filter(([, p]) => p);
        const room = all === group ? 100 : found.size === 1 ? 20 : most;
        const hits = [];
        for (const [i, pile] of kept) {
          if (hits.length >= room) break;
          // A short name is more of what was typed. Sentences come newest first.
          const sorted = i < 2 * TEXT && !loose.has(group)
            ? [...pile].sort((a, b) => a.name.length - b.name.length) : pile;
          hits.push(...sorted.slice(0, room - hits.length));
        }
        return { group, best: kept[0][0] >> 1, total: kept.reduce((n, [, p]) => n + p.length, 0), hits };
      });
      const place = [...groups.keys()];
      out.sort((a, b) => a.best - b.best || place.indexOf(a.group) - place.indexOf(b.group));
      return { total: out.reduce((n, g) => n + g.total, 0), groups: out };
    },
  };
}

/** The words of `text` around the first one typed: [before, hit, after], or null. */
export function around(text, typed, room = 40) {
  const all = String(text ?? '');
  const low = fold(all);
  if (low.length !== all.length) return null;       // the places are not the same
  const whole = fold(typed).trim();
  const w = [whole, ...whole.split(/\s+/)].find((x) => x && low.includes(x));
  if (!w) return null;
  const at = low.indexOf(w);
  let from = Math.max(0, at - room);
  if (from) from = Math.min(at, (all.slice(from, at).search(/\s/) + 1 || at - from) + from);      // from a whole word
  const flat = (s) => s.replace(/\s+/g, ' ');
  return [`${from ? '...' : ''}${flat(all.slice(from, at))}`, all.slice(at, at + w.length),
    flat(all.slice(at + w.length, at + w.length + room * 2))];
}
