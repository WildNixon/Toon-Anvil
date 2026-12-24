/**
 * NOTES MEET WHAT IS HERE - which fields of an entry a file of ours changes.
 *
 * THE PROMISE: what was edited in the file changes here, and nothing else.
 * Taking a copy out writes, in each note, a short mark of every field as it
 * was then: `was` in its front matter, made by marksOf(). Coming back:
 *
 *   the file still says what it said    nothing to do, whatever is here now
 *   it was edited, and this is as then  the file's
 *   both were changed since             both wordings of a text; of anything
 *                                       else, a number or a state, what is here
 *   the file does not say               what is here
 *
 * Parts, steps and ties are looked at one by one, by their ids, and the notes
 * on a person each by itself. One that is gone from the file is removed here
 * only when it is still as it was then. A file without marks can prove nothing
 * and replaces nothing: it adds, and both wordings stay.
 *
 * WHO MAY READ is never taken unless the DM asked for that. Otherwise words
 * that came from a file are hidden: the one part, step or tie they are in, or
 * the entry when a field of its own changed that players could see.
 *
 * mergeNote() says what it did in `took`, `both`, `kept`, `gone` and `hid`, so
 * that the DM reads it before anything is saved.
 */

import { bothWordings } from './store.js';
import { longHash } from './pages.js';

const isObject = (v) => Boolean(v) && typeof v === 'object' && !Array.isArray(v);
const isTexts = (v) => Array.isArray(v) && v.every((t) => typeof t === 'string');
const isEntries = (v) => Array.isArray(v) && v.every((x) => isObject(x) && typeof x.id === 'string' && x.id)
  && new Set(v.map((x) => x.id)).size === v.length;

export const plain = (v) => (Array.isArray(v) ? v.map(plain) : isObject(v)
  ? Object.fromEntries(Object.keys(v).filter((k) => v[k] !== undefined).sort().map((k) => [k, plain(v[k])])) : v);
export const same = (a, b) => JSON.stringify(plain(a)) === JSON.stringify(plain(b));

/* ------------------------------------------------------------------ */
/* the marks                                                           */
/* ------------------------------------------------------------------ */

const NONE = 'none';
// An editor may write Windows line ends for ours, and leave an empty line where
// a text was taken out. Neither is an edit.
export const markOf = (v) => (v === undefined ? NONE
  : longHash(JSON.stringify(typeof v === 'string' ? v.trimEnd() : plain(v)).replace(/\\r\\n/g, '\\n')));

/** What it was here, and after a dot what the file says, where links differ. */
const leaf = (here, file) => { const [a, b] = [markOf(here), markOf(file)]; return a === b ? a : `${a}.${b}`; };

/** The marks of a record, `file` being the same one as its note reads. */
export function marksOf(rec, file) {
  const out = {};
  for (const [k, v] of Object.entries(rec)) {
    const f = file[k];
    if (v === undefined || SKIP.has(k)) continue;
    if (isEntries(v) && v.length && isEntries(f) && f.length === v.length) {
      out[k] = v.map((x, i) => [x.id, Object.fromEntries(Object.keys(x).filter((n) => n !== 'id').map((n) => [n, leaf(x[n], f[i][n])]))]);
    } else if (isTexts(v) && v.length && isTexts(f) && f.length === v.length) out[k] = v.map((t, i) => leaf(t, f[i]));
    else out[k] = leaf(v, f);
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* who may read                                                        */
/* ------------------------------------------------------------------ */

const SKIP = new Set(['id', 'campaignId', 'createdAt', 'updatedAt', 'given']);
export const isAccess = (k) => k === 'who' || /[a-z]Who$/.test(k) || ['shown', 'public', 'revealed', 'told', 'given'].includes(k);

/** Nobody but the DM, whatever it says, however deep, in fields of any version. */
export function hideAll(v) {
  if (Array.isArray(v)) return v.map(hideAll);
  if (!isObject(v)) return v;
  const out = {};
  for (const [k, x] of Object.entries(v)) if (k !== 'given') out[k] = isAccess(k) ? shut(k) : hideAll(x);
  return out;
}
const shut = (k) => (k === 'told' ? [] : k === 'who' || k.endsWith('Who') ? 'dm' : false);
const shutOwn = (rec) => Object.fromEntries(Object.entries(rec).map(([k, x]) => [k, isAccess(k) && k !== 'given' ? shut(k) : x]));

export const HIDDEN = { people: { shown: false }, pages: { shown: false }, places: {}, factions: { public: false } };
/** Fields of an entry that no player is ever sent. */
const DMS = { people: ['notes'], pages: [], places: ['note'], factions: ['agenda'] };

/* ------------------------------------------------------------------ */
/* the meeting                                                         */
/* ------------------------------------------------------------------ */

const LONG = new Set(['text', 'want', 'note', 'agenda', 'reward']);
const SHORT = new Set(['name', 'where']);
const LISTS = new Set(['parts', 'steps', 'ties', 'notes']);
const list = (v) => (Array.isArray(v) ? v : []);

/**
 * `now` is the entry as it is here. `raw` is the note as it was read and `rec`
 * the same with its links and ids made ours: the first says what was edited,
 * the second is what is saved. `texts` are the fields that stand under a
 * heading of their own: without the heading, the text was taken out.
 *
 * { rec, took, both, kept, gone, asks, hid }: names of fields, `asks` those
 * that come only with who can read what.
 */
export function mergeNote({ group, now, raw, rec, was = null, readers = false, texts = [] }) {
  const out = { ...now };
  const said = { took: new Set(), both: new Set(), kept: new Set(), gone: new Set(), asks: new Set() };
  let hid = false;
  const cover = (v) => (readers ? v : hideAll(v));

  /** One value: what stays here. `mark` is null when the file has none. */
  function one(k, here, file, mine, mark, name = k) {
    const theirs = cover(mine);
    if (same(here, mine) || same(here, theirs)) return here;
    const [a, b = a] = mark === null ? [] : String(mark).split('.');
    if (mark !== null && markOf(file) === b) return here;
    if (mark !== null && markOf(here) === a) { said.took.add(name); return theirs; }
    if ((LONG.has(k) || SHORT.has(k)) && typeof mine === 'string' && (here === undefined || typeof here === 'string')) {
      const both = bothWordings(here, null, mine, SHORT.has(k));
      if (both === (here ?? '')) return here;
      said[here ? 'both' : 'took'].add(name);
      return both;
    }
    said.kept.add(name);
    return here;
  }

  /** Parts, steps, ties: each by its id. */
  function entries(k, here, file, mine, marks) {
    const then = new Map(marks || []);
    const held = new Map(here.map((x) => [x.id, x]));
    const next = new Map();
    file.forEach((f, i) => {
      const old = held.get(f.id);
      const mark = marks ? then.get(f.id) : null;
      if (!old) {
        // Removed here since: it comes back only with words written after that.
        const edited = !isObject(mark) || Object.keys(f).some((n) => n !== 'id' && markOf(f[n]) !== String(mark[n] ?? NONE).split('.').at(-1));
        if (edited) { next.set(f.id, cover(mine[i])); said.took.add(k); }
        return;
      }
      const got = { ...old };
      let changed = false;
      for (const n of Object.keys(f)) {
        if (n === 'id' || n === 'given') continue;
        const open = isAccess(n);
        if (open && !readers) continue;
        const v = one(n, old[n], f[n], mine[i][n], isObject(mark) ? mark[n] ?? NONE : null, open ? n : k);
        if (!same(v, old[n])) { got[n] = v; changed ||= !open; }
      }
      const kept = changed && !readers ? shutOwn(got) : got;
      if (!same(kept, got)) hid = true;
      next.set(f.id, changed || readers ? kept : old);
    });
    for (const x of here) {
      if (next.has(x.id)) continue;
      const mark = then.get(x.id);
      const untouched = isObject(mark) && Object.keys({ ...x, ...mark }).every((n) => n === 'id' || markOf(x[n]) === String(mark[n] ?? NONE).split('.')[0]);
      if (untouched) said.gone.add(k); else { if (mark) said.kept.add(k); next.set(x.id, x); }
    }
    // The order is the file's when only the file changed it, else what is here.
    const ids = (l) => l.map((x) => x.id);
    const common = (l, other) => l.filter((id) => other.includes(id)).join('\n');
    const base = [...then.keys()];
    const moved = marks && common(ids(here), base) === common(base, ids(here)) && common(ids(file), base) !== common(base, ids(file));
    const [first, second] = moved ? [ids(file), ids(here)] : [ids(here), ids(file)];
    const order = first.filter((id) => next.has(id));
    second.forEach((id, i) => {
      if (!next.has(id) || order.includes(id)) return;
      const before = second.slice(0, i).reverse().find((x) => order.includes(x));
      order.splice(before ? order.indexOf(before) + 1 : 0, 0, id);
    });
    if (moved && order.join('\n') !== ids(here).join('\n')) said.took.add(k);
    return order.map((id) => next.get(id));
  }

  /** Notes on a person, which have no ids: each is known by its words. */
  function notes(k, here, file, mine, marks) {
    const then = (marks || []).map((m) => { const [a, b = a] = String(m).split('.'); return { a, b }; });
    const there = file.map(markOf);
    const got = [...here];
    const at = (mark) => got.findIndex((t) => markOf(t) === mark);
    const replaced = new Set();
    file.forEach((t, i) => {
      if (then.some((m) => m.b === there[i]) || got.includes(mine[i])) return;
      const old = then[i] && !there.includes(then[i].b) ? then[i] : null;
      if (old) replaced.add(i);
      const spot = old ? at(old.a) : -1;
      if (spot >= 0) got[spot] = mine[i]; else got.push(mine[i]);
      said[old && spot < 0 ? 'both' : 'took'].add(k);
    });
    then.forEach((m, i) => {
      if (replaced.has(i) || there.includes(m.b)) return;
      const spot = at(m.a);
      // Its new words may be here from the last time the file came in.
      if (spot >= 0) { got.splice(spot, 1); said.gone.add(k); }
    });
    return got;
  }

  const keys = new Set([...Object.keys(raw), ...texts.filter((k) => was && was[k] !== undefined)]);
  for (const k of keys) {
    if (SKIP.has(k)) continue;
    const absent = raw[k] === undefined;
    const empty = isTexts(now[k]) || Array.isArray(was?.[k]) ? [] : '';
    const [here, file, mine] = [now[k], absent ? empty : raw[k], absent ? empty : rec[k]];
    const mark = was ? was[k] ?? NONE : null;
    const known = (is) => (Array.isArray(mark) && mark.every(is) ? mark : mark === null ? null : []);
    let v;
    if (isAccess(k)) {
      if (!readers) continue;
      v = one(k, here, file, mine, mark);
    } else if (group === 'places' && !readers && !DMS.places.includes(k)) {
      if (!same(here, mine) && (mark === null || markOf(file) !== String(mark).split('.').at(-1))) said.asks.add(k);
      continue;
    } else if (LISTS.has(k) && list(here).length + list(file).length && isTexts(list(here)) && isTexts(list(file))) {
      v = notes(k, list(here), file, mine, known((m) => typeof m === 'string'));
    } else if (LISTS.has(k) && list(here).length + list(file).length && isEntries(list(here)) && isEntries(list(file))) {
      v = entries(k, list(here), file, mine, known((m) => Array.isArray(m) && isObject(m[1])));
    } else v = one(k, here, file, mine, mark);
    if (!same(v, here)) out[k] = v;
  }
  const seen = Object.keys(out).some((k) => !isAccess(k) && !LISTS.has(k) && !DMS[group].includes(k) && !same(out[k], now[k]));
  if (seen && !readers) {
    const covered = { ...shutOwn(out), ...HIDDEN[group] };
    // A person from before there was a choice has no `shown`, and players see them.
    if (group === 'people' ? now.shown !== false : group === 'factions' ? now.public === true : now.shown === true || list(now.shown).length) hid = true;
    Object.assign(out, covered);
  }
  return { rec: out, ...Object.fromEntries(Object.entries(said).map(([k, s]) => [k, [...s]])), hid };
}

const WORDS = { name: 'the name', parts: 'the text', where: 'where they are', want: 'what they want', notes: 'the notes', note: 'the note', agenda: 'the agenda',
  disposition: 'how they feel', standing: 'the standing', state: 'how it stands', steps: 'the steps', reward: 'the reward', picture: 'the picture', portrait: 'the picture',
  ties: 'the ties', kind: 'what kind it is', giverId: 'who gave it', regionId: 'the region', placeId: 'the place', tags: 'the tags' };
/** Fields as the DM would call them. */
export const wordsFor = (keys) => [...new Set(keys.map((k) => (isAccess(k) ? 'who can read it' : WORDS[k] || 'other details')))];
